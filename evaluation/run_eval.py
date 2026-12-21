"""SmartOps AI değerlendirme scripti (Sıla • Prompt Engineering & Evaluation).

Golden dataset'teki her senaryoyu Arif'in agent'ında çalıştırır ve dört şeyi kontrol eder:
  1. Doğru araç seçildi mi?
  2. Yanıt {tool, answer, data} formatına uyuyor mu?
  3. Ürün listesi beklenenle aynı mı, cevap metni bu ürünleri anıyor mu?
  4. Bozuk veride sistem çökmeden anlaşılır hata (ValueError) veriyor mu?
Live modda ayrıca üç prompt stratejisi, kelime filtresi olmadan doğrudan modelde karşılaştırılır.

Repo kök klasöründen çalıştır:
    python3 -m evaluation.run_eval --mode demo           # model yok, yalnızca Arif'in kelime filtresi
    python3 -m evaluation.run_eval --mode mock           # sahte "kusursuz" model + gerçek LangGraph akışı
    .venv/bin/python -m evaluation.run_eval --mode live  # gerçek Ollama modeli
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:  # "python3 evaluation/run_eval.py" biçiminde de çalışsın
    sys.path.insert(0, str(ROOT))

from agent import STOCK, TOOL, build_graph, chat, valid_call  # noqa: E402  Arif'in kodu, değiştirilmez
from prompts.build_prompt import STRATEGIES, build_prompt  # noqa: E402

DATASET = HERE / "golden_dataset.json"
REPORTS = HERE / "reports"
OLLAMA = "http://127.0.0.1:11434"
ANSWER_KEYS = {"tool", "answer", "data"}
ROW_KEYS = {"product_id", "product_name", "current_stock", "min_stock"}
MODES = {
    "demo": "Model yok; yalnızca Arif'in kelime filtresi (kurallı demo).",
    "mock": "Sahte 'kusursuz' model + gerçek LangGraph akışı. Kalan hatalar modelden değil koddan gelir.",
    "live": "Gerçek Ollama modeli + prompt.txt; Arif'in agent'ı olduğu gibi.",
}
CHECKS = {
    "tool": "Doğru araç seçimi",
    "format": "Format uyumu",
    "data": "Veri doğruluğu ve tutarlılık",
    "error": "Hata yönetimi",
}


# ---------------------------------------------------------------- veri seti

def load_dataset(path=DATASET):
    """Golden dataset'i okur ve her senaryonun gerekli alanlarını kontrol eder."""
    scenarios = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for scenario in scenarios:
        missing = {"id", "category", "question", "expected_tool"} - set(scenario)
        if missing:
            raise ValueError(f"{scenario.get('id', '?')}: eksik alan {sorted(missing)}")
        if scenario["id"] in seen:
            raise ValueError(f"{scenario['id']}: tekrarlı id")
        seen.add(scenario["id"])
        if scenario.get("expect_error") and scenario.get("expected_products"):
            raise ValueError(f"{scenario['id']}: hata beklenen senaryoda ürün listesi olmaz")
    return scenarios


def stock_path(scenario, folder):
    """Senaryonun kendi stok verisi varsa geçici CSV'ye yazar, yoksa stock.csv'yi kullanır."""
    if "stock_csv" not in scenario:
        return STOCK
    path = Path(folder) / f"{scenario['id']}.csv"
    path.write_text(scenario["stock_csv"], encoding="utf-8")
    return path


# ---------------------------------------------------------------- modeller

class OracleModel:
    """Sahte "kusursuz" model. Promptu okumaz, golden dataset'teki beklenen kararı döndürür.

    Ollama olmadan LangGraph akışını uçtan uca çalıştırmaya yarar. Bu modda kalan
    hatalar modelden değil, koddan (ör. kelime filtresi) kaynaklanır.
    """

    def __init__(self, scenarios):
        self.answers = {s["question"]: s["expected_tool"] for s in scenarios}

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        tool = self.answers.get(messages[-1][1])
        return SimpleNamespace(tool_calls=[dict(name=tool, args={})] if tool else [], content="")


def ollama_model():
    """agent.py ile aynı ayarlarla gerçek modeli hazırlar. Ollama hazır değilse anlaşılır mesaj verir."""
    name = os.getenv("SMARTOPS_MODEL", "qwen2.5:7b")
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=3) as response:
            models = {m["name"] for m in json.load(response).get("models", [])}
    except OSError:
        raise SystemExit("Ollama çalışmıyor. SmartOps.command ile kur ve başlat ya da 'ollama serve' çalıştır.") from None
    if name not in models and f"{name}:latest" not in models:
        raise SystemExit(f"{name} modeli yok. Önce 'ollama pull {name}' çalıştır.")
    from langchain_ollama import ChatOllama
    return ChatOllama(model=name, base_url=OLLAMA, temperature=0)


def make_model(mode, scenarios):
    """demo: model yok · mock: sahte kusursuz model · live: gerçek Ollama modeli."""
    if mode == "demo":
        return None
    import langgraph  # noqa: F401  eksikse en başta anlaşılır hata versin
    return OracleModel(scenarios) if mode == "mock" else ollama_model()


def make_runner(model):
    """'soru + stok dosyası → yanıt' fonksiyonu döndürür. Model yoksa Arif'in kurallı demosu çalışır."""
    if model is None:
        return lambda question, path: chat(question, path, demo=True)
    # build_graph stok dosyasını kurulurken aldığı için her senaryoda yeniden kurulur.
    return lambda question, path: build_graph(path, model=model).invoke({"question": question})["result"]


# ---------------------------------------------------------------- puanlama

def describe(error):
    return f"{type(error).__name__}: {error}" if error is not None else ""


def format_problems(result):
    """Yanıtın Ebrar'ın API'siyle anlaşılan {tool, answer, data} formatına uyup uymadığına bakar."""
    if not isinstance(result, dict) or set(result) != ANSWER_KEYS:
        return ["Yanıt yalnızca tool, answer ve data alanlarından oluşmalı."]
    problems = []
    if result["tool"] is not None and not isinstance(result["tool"], str):
        problems.append("tool bir araç adı ya da null olmalı.")
    if not isinstance(result["answer"], str) or not result["answer"].strip():
        problems.append("answer boş olmayan bir metin olmalı.")
    data = result["data"]
    if not isinstance(data, list):
        problems.append("data bir liste olmalı.")
    elif any(not isinstance(row, dict) or set(row) != ROW_KEYS for row in data):
        problems.append("data satırları stock.csv başlıklarıyla aynı dört anahtara sahip olmalı.")
    elif any(not isinstance(row["current_stock"], int) or not isinstance(row["min_stock"], int) for row in data):
        problems.append("current_stock ve min_stock tam sayı olmalı.")
    return problems


def evaluate(scenario, result=None, error=None):
    """Bir senaryonun yanıtını puanlar. Uygulanmayan kontroller None kalır."""
    checks = dict.fromkeys(CHECKS)
    reasons = []
    got_tool = result.get("tool") if isinstance(result, dict) else None
    if scenario.get("expect_error"):
        checks["error"] = isinstance(error, ValueError)
        if not checks["error"]:
            reasons.append("Bozuk veride anlaşılır hata (ValueError) bekleniyordu; gelen: "
                           f"{describe(error) or 'normal yanıt'}.")
    elif error is not None:
        checks.update(tool=False, format=False, data=False, error=False)
        reasons.append(f"Beklenmeyen hata: {describe(error)}")
    else:
        problems = format_problems(result)
        checks["format"] = not problems
        reasons += problems
        checks["tool"] = got_tool == scenario["expected_tool"]
        if not checks["tool"]:
            reasons.append(f"Beklenen araç: {scenario['expected_tool'] or 'yok'}; seçilen: {got_tool or 'yok'}.")
        checks["data"] = False
        if not problems:
            ids = [row["product_id"] for row in result["data"]]
            expected = scenario.get("expected_products", [])
            unmentioned = [pid for pid in ids if pid not in result["answer"]]
            checks["data"] = ids == expected and not unmentioned
            if checks["tool"] and ids != expected:
                reasons.append(f"Beklenen ürünler: {', '.join(expected) or 'yok'}; gelen: {', '.join(ids) or 'yok'}.")
            if unmentioned:
                reasons.append(f"Cevap metni şu ürünleri anmıyor: {', '.join(unmentioned)}.")
    applied = [value for value in checks.values() if value is not None]
    return dict(id=scenario["id"], category=scenario["category"], question=scenario["question"],
                expected_tool=scenario["expected_tool"], expect_error=bool(scenario.get("expect_error")),
                got_tool=got_tool, passed=all(applied), checks=checks, reasons=reasons,
                answer=result.get("answer") if isinstance(result, dict) else None, error=describe(error))


def run_scenarios(scenarios, runner, log=None):
    """Her senaryoyu çalıştırır ve puanlar. Bir senaryodaki hata diğerlerini durdurmaz.

    log verilirse her senaryodan sonra ilerleme satırı yazılır (canlı modelde uzun sürer).
    """
    results = []
    with TemporaryDirectory() as folder:
        for scenario in scenarios:
            try:
                result, error = runner(scenario["question"], stock_path(scenario, folder)), None
            except Exception as exc:  # hatayı kaydet, sonraki senaryoya geç
                result, error = None, exc
            results.append(evaluate(scenario, result, error))
            if log:
                log(f"  uçtan uca  {scenario['id']} {'✓' if results[-1]['passed'] else '✗'}")
    return results


def summarize(results):
    """Ölçüt adı → (geçen, toplam)."""
    summary = {"Genel başarı": (sum(r["passed"] for r in results), len(results))}
    for key, label in CHECKS.items():
        values = [r["checks"][key] for r in results if r["checks"][key] is not None]
        summary[label] = (sum(values), len(values))
    return summary


def by_category(results):
    groups = defaultdict(lambda: [0, 0])
    for r in results:
        groups[r["category"]][0] += r["passed"]
        groups[r["category"]][1] += 1
    return {category: tuple(counts) for category, counts in groups.items()}


def pct(passed, total):
    return f"{passed}/{total} (%{round(100 * passed / total)})" if total else "—"


# ---------------------------------------------------------------- prompt karşılaştırması

def agent_tool_schemas():
    """agent.py'nin modele verdiği araç tanımlarını, kodu kopyalamadan yakalar."""
    class Recorder:
        def bind_tools(self, tools):
            self.tools = tools
            return self

    recorder = Recorder()
    build_graph(model=recorder)
    return recorder.tools


def invented_numbers(question, text):
    """Modelin yazdığı metinde soruda geçmeyen sayılar var mı? (veri uydurma şüphesi)"""
    return sorted(set(re.findall(r"\d+", str(text))) - set(re.findall(r"\d+", question)))


class PromptSwap:
    """Arif'in agent'ını başka bir promptla çalıştırır, agent.py'ye dokunmadan.

    build_graph modele her zaman prompt.txt'yi gönderir. Bu sarmalayıcı, modele giden system
    mesajını seçilen stratejinin promptuyla değiştirir. Aynı (prompt, soru) çifti için modeli
    tekrar çağırmamak üzere cevabı ve süresini cache'te tutar.
    """

    def __init__(self, model, prompt, cache):
        self.model, self.prompt, self.cache = model, prompt, cache

    def bind_tools(self, tools):
        self.router = self.model.bind_tools(tools)
        return self

    def invoke(self, messages):
        key = (self.prompt, messages[-1][1])
        if key not in self.cache:
            start = time.perf_counter()
            message = self.router.invoke([("system", self.prompt), *messages[1:]])
            self.cache[key] = (message, round(time.perf_counter() - start, 1))
        return self.cache[key][0]


def compare_prompts(model, scenarios, strategies=tuple(STRATEGIES), log=None, cache=None):
    """Her prompt stratejisini kelime filtresi olmadan doğrudan modelde dener.

    Böylece yalnızca promptun etkisi ölçülür. Bozuk veri senaryolarında da doğru karar
    'aracı çağır'dır; hata, araç çalıştıktan sonra gelir. Her cevabın süresi de kaydedilir.
    """
    cache = {} if cache is None else cache
    tools = agent_tool_schemas()
    table = {}
    for strategy in strategies:
        prompt = build_prompt(strategy)
        router = PromptSwap(model, prompt, cache).bind_tools(tools)
        rows = []
        for scenario in scenarios:
            message = router.invoke([("system", prompt), ("human", scenario["question"])])
            seconds = cache[(prompt, scenario["question"])][1]
            calls = list(getattr(message, "tool_calls", None) or [])
            got = TOOL if valid_call(calls) else None
            rows.append(dict(id=scenario["id"], category=scenario["category"],
                             expected=scenario["expected_tool"], got=got, ok=got == scenario["expected_tool"],
                             invalid_call=bool(calls) and got is None, seconds=seconds,
                             invented_numbers=invented_numbers(scenario["question"],
                                                               getattr(message, "content", ""))))
            if log:
                log(f"  {strategy:<10} {scenario['id']} {'✓' if rows[-1]['ok'] else '✗'} {seconds} sn")
        table[strategy] = rows
    return table


def system_with_prompts(model, scenarios, strategies, cache):
    """Her stratejiyi Arif'in kelime filtresi ve LangGraph akışıyla birlikte (uçtan uca) çalıştırır.

    compare_prompts'tan sonra çağrılırsa modele yeni soru gitmez; cevaplar cache'ten gelir.
    """
    return {strategy: run_scenarios(scenarios, make_runner(PromptSwap(model, build_prompt(strategy), cache)))
            for strategy in strategies}


def prompt_summary(rows):
    # Süre için ortanca kullanılır: ilk çağrı promptu ilk kez işlediği için çok yavaştır ve ortalamayı bozar.
    return dict(correct=sum(r["ok"] for r in rows), total=len(rows),
                invalid=sum(r["invalid_call"] for r in rows),
                invented=sum(bool(r["invented_numbers"]) for r in rows),
                median_seconds=round(statistics.median(r.get("seconds", 0) for r in rows), 1) if rows else 0)


# ---------------------------------------------------------------- rapor

def prompt_lines(prompt_table, system_table=None):
    strategies = list(prompt_table)
    system_table = system_table or {}
    lines = ["", "## Prompt stratejileri", "",
             "- **Tek başına:** soru kelime filtresi olmadan doğrudan modele sorulur; yalnızca promptun etkisi.",
             "- **Filtreyle birlikte:** strateji Arif'in agent'ında (kelime filtresi + LangGraph + araç) "
             "uçtan uca çalışır; genel başarı.", "",
             "| Strateji | Tek başına: doğru araç | Filtreyle birlikte | Geçersiz araç çağrısı | "
             "Sayı uydurma şüphesi | Ortanca süre | Prompt uzunluğu |", "|---|---|---|---|---|---|---|"]
    for strategy in strategies:
        s = prompt_summary(prompt_table[strategy])
        system = system_table.get(strategy)
        combined = pct(*summarize(system)["Genel başarı"]) if system else "—"
        lines.append(f"| {strategy} | {pct(s['correct'], s['total'])} | {combined} | {s['invalid']} | "
                     f"{s['invented']} | {s['median_seconds']} sn | {len(build_prompt(strategy))} karakter |")
    if system_table:
        lines += ["", "Filtreyle birlikte kaybedilen senaryolar:", ""]
        lines += [f"- {strategy}: {', '.join(r['id'] for r in results if not r['passed']) or 'yok'}"
                  for strategy, results in system_table.items()]
    lines += ["", "Tek başına kararlar:", "", "| ID | Kategori | Beklenen | " + " | ".join(strategies) + " |",
              "|---|---|---|" + "---|" * len(strategies)]
    for rows in zip(*prompt_table.values()):
        cells = [f"{'✓' if r['ok'] else '✗'} {r['got'] or 'yok'}" for r in rows]
        lines.append(f"| {rows[0]['id']} | {rows[0]['category']} | {rows[0]['expected'] or 'yok'} | "
                     + " | ".join(cells) + " |")
    return lines


def write_report(mode, results, prompt_table=None, out=REPORTS, model_name=None, system_table=None,
                 name=None, dataset=DATASET):
    """Markdown raporu ve ayrıntılı JSON sonuçlarını yazar; iki dosyanın yolunu döndürür.

    name verilmezse dosya adı moddan gelir: demo_rapor.md, live_rapor.md ...
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    name = name or mode
    summary = summarize(results)
    lines = [f"# SmartOps değerlendirme raporu — {mode} modu", "",
             f"- Tarih: {date.today().isoformat()}",
             f"- Veri seti: {Path(dataset).name} ({len(results)} senaryo)",
             f"- Mod: {MODES[mode]}"]
    if model_name:
        lines.append(f"- Model: {model_name}")
    lines += ["", "## Özet: sistem bugünkü haliyle", "", "| Ölçüt | Sonuç |", "|---|---|"]
    lines += [f"| {label} | {pct(*value)} |" for label, value in summary.items()]
    lines += ["", "## Kategorilere göre", "", "| Kategori | Geçen |", "|---|---|"]
    lines += [f"| {category} | {pct(*value)} |" for category, value in by_category(results).items()]
    lines += ["", "## Senaryolar", "", "| ID | Kategori | Soru | Beklenen | Gelen | Sonuç |",
              "|---|---|---|---|---|---|"]
    for r in results:
        expected = "hata" if r["expect_error"] else (r["expected_tool"] or "yok")
        got = "hata" if r["error"] else (r["got_tool"] or "yok")
        lines.append(f"| {r['id']} | {r['category']} | {r['question']} | {expected} | {got} | "
                     f"{'✓' if r['passed'] else '✗'} |")
    failed = [r for r in results if not r["passed"]]
    lines += ["", "## Başarısız senaryolar ve nedenleri", ""]
    lines += [f"- **{r['id']}** ({r['category']}) “{r['question']}” — {' '.join(r['reasons'])}"
              for r in failed] or ["Yok."]
    if prompt_table:
        lines += prompt_lines(prompt_table, system_table)
    md = out / f"{name}_rapor.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    systems = {strategy: dict(summary=summarize(rs), failed=[r["id"] for r in rs if not r["passed"]])
               for strategy, rs in (system_table or {}).items()}
    js = out / f"{name}_sonuclar.json"
    js.write_text(json.dumps(dict(mode=mode, date=date.today().isoformat(), dataset=Path(dataset).name,
                                  model=model_name, summary=summary, results=results, prompts=prompt_table,
                                  with_filter=systems or None),
                             ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return md, js


def print_results(mode, results, prompt_table=None, system_table=None):
    print(f"SmartOps değerlendirme • {mode} modu: {MODES[mode]}\n")
    for r in results:
        print(f"{'✓' if r['passed'] else '✗'} {r['id']}  {r['category']:<12} {r['question']}")
        for reason in r["reasons"]:
            print(f"      → {reason}")
    print()
    for label, value in summarize(results).items():
        print(f"{label:<30} {pct(*value)}")
    if prompt_table:
        print("\nPrompt stratejileri:")
        for strategy, rows in prompt_table.items():
            s = prompt_summary(rows)
            system = (system_table or {}).get(strategy)
            combined = pct(*summarize(system)["Genel başarı"]) if system else "—"
            print(f"  {strategy:<10} tek başına {pct(s['correct'], s['total'])} · filtreyle birlikte {combined} · "
                  f"geçersiz çağrı {s['invalid']} · sayı uydurma şüphesi {s['invented']} · "
                  f"ortanca {s['median_seconds']} sn")


def main(argv=None):
    parser = argparse.ArgumentParser(description="SmartOps AI değerlendirmesi (golden dataset)")
    parser.add_argument("--mode", choices=list(MODES), default="demo", help="demo, mock veya live")
    parser.add_argument("--dataset", default=DATASET, help="Senaryo dosyası (JSON)")
    parser.add_argument("--out", default=REPORTS, help="Raporların yazılacağı klasör")
    args = parser.parse_args(argv)
    scenarios = load_dataset(args.dataset)
    # Varsayılan dışındaki veri setleri ayrı dosyaya yazılır: live_holdout_dataset_rapor.md gibi.
    name = args.mode if Path(args.dataset).resolve() == DATASET else f"{args.mode}_{Path(args.dataset).stem}"
    log = (lambda message: print(message, flush=True)) if args.mode == "live" else None
    prompt_table = system_table = None
    try:
        model = make_model(args.mode, scenarios)
        if args.mode == "live":
            log(f"Canlı ölçüm: {len(STRATEGIES)} prompt stratejisi × {len(scenarios)} senaryo, "
                "sonra aynı cevaplarla filtreli uçtan uca akış.")
            cache = {}
            prompt_table = compare_prompts(model, scenarios, log=log, cache=cache)
            system_table = system_with_prompts(model, scenarios, STRATEGIES, cache)
            results = system_table["baseline"]  # sistem bugünkü haliyle: Arif'in prompt.txt'si
        else:
            results = run_scenarios(scenarios, make_runner(model))
    except ImportError as exc:
        parser.exit(1, f"{exc} — .venv içinde requirements.txt paketlerini kur ya da --mode demo kullan.\n")
    print_results(args.mode, results, prompt_table, system_table)
    model_name = os.getenv("SMARTOPS_MODEL", "qwen2.5:7b") if args.mode == "live" else None
    md, js = write_report(args.mode, results, prompt_table, args.out, model_name, system_table, name,
                          args.dataset)
    print(f"\nRapor: {md}\nAyrıntılı sonuçlar: {js}")
    return results


if __name__ == "__main__":
    main()
