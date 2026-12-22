"""SmartOps AI değerlendirme scripti (Sıla • Prompt Engineering & Evaluation).

Golden dataset'teki her senaryoyu Arif'in agent'ında çalıştırır ve beş şeyi kontrol eder:
  1. Agent'taki araçlardan doğru olanı mı seçildi (ya da hiç araç çağrılmaması mı gerekiyordu)?
  2. Yanıt {tool, answer, data} (+ isteğe bağlı agents) formatına, data satırları o aracın alanlarına uyuyor mu?
  3. Ürünler ve önemli sayılar (adet, tahmin, risk, gün) beklenenle aynı mı, cevap metni ürünleri anıyor mu?
  4. Hatalı girişte kullanıcıya doğru yönlendirme mesajı gösteriliyor mu?
  5. Bozuk stok dosyasında sistem çökmeden anlaşılır hata (ValueError) veriyor mu?
Live modda ayrıca prompt stratejileri hem tek başına hem Arif'in kural katmanıyla birlikte karşılaştırılır.

Repo kök klasöründen çalıştır:
    .venv/bin/python -m evaluation.run_eval --mode demo   # model yok, yalnızca Arif'in kural katmanı
    .venv/bin/python -m evaluation.run_eval --mode mock   # sahte "kusursuz" model + gerçek LangGraph akışı
    .venv/bin/python -m evaluation.run_eval --mode live   # gerçek Ollama modeli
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

from agent import STOCK, TOOL, TOOLS, build_graph, chat, valid_call  # noqa: E402  Arif'in agent'ı
from prompts.build_prompt import CURRENT, STRATEGIES, build_prompt  # noqa: E402

DATASET = HERE / "golden_dataset.json"
REPORTS = HERE / "reports"
# Proje veri seti: Kaggle Product Backorder'dan 4 ilişkisel CSV (scripts/build_relational_dataset.py).
# Senaryoda stock_csv yoksa agent'ın stok dosyası (data/agent_stock.csv) kullanılır.
DATA = ROOT / "data"
OLLAMA = "http://127.0.0.1:11434"
ANSWER_KEYS = {"tool", "answer", "data"}
OPTIONAL_KEYS = {"agents"}  # araç çalıştıysa hangi rollerin (Data, Forecast, Advisor) çalıştığı
STOCK_ROW = {"product_id", "product_name", "current_stock", "min_stock"}
FORECAST_ROW = {"stock_code", "description", "forecast_month", "window_used", "forecast_next_month_qty"}
ADVICE_ROW = FORECAST_ROW | {"current_stock", "risk_level", "recommended_order_qty", "days_left"}
ROW_KEYS = {  # araç → her data satırında bulunması gereken alanlar
    "check_stock_risk": STOCK_ROW,
    "analyze_sales": {"stock_code", "description", "quantity", "period"},
    "forecast_demand": FORECAST_ROW,
    "evaluate_stock_risk": ADVICE_ROW,
    "get_batch_stock_report": ADVICE_ROW,
    "stockout_30d": ADVICE_ROW,
    "recommend_orders": ADVICE_ROW,
    "inventory_forecast": ADVICE_ROW,
}
ERROR_ROW = {"stock_code", "error"}  # veride bulunmayan ürün kodu için dönen satır
# Advisor raporu cevap metninde en fazla 50 ürün yazar ("İlk 50 ürün gösteriliyor."); tamamı data'dadır.
SHOWN = 50
REPORT_TOOLS = {tool for tool, keys in ROW_KEYS.items() if keys == ADVICE_ROW}
MODES = {
    "demo": "Model yok; yalnızca Arif'in kural katmanı (kurallı demo).",
    "mock": "Sahte 'kusursuz' model + gerçek LangGraph akışı. Kalan hatalar modelden değil kurallardan gelir.",
    "live": "Gerçek Ollama modeli; Arif'in agent'ı olduğu gibi (prompt.txt).",
}
CHECKS = {
    "tool": "Doğru araç seçimi",
    "format": "Format uyumu",
    "data": "Veri doğruluğu ve tutarlılık",
    "message": "Doğru yönlendirme mesajı",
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
        if scenario["expected_tool"] is not None and scenario["expected_tool"] not in TOOLS:
            raise ValueError(f"{scenario['id']}: agent'ta olmayan araç {scenario['expected_tool']}")
        if scenario.get("check_data") is False and (scenario.get("expected_products") or scenario.get("expected_values")):
            raise ValueError(f"{scenario['id']}: veri kontrolü kapalı senaryoda beklenen ürün veya değer olmaz")
    return scenarios


def stock_path(scenario, folder):
    """Senaryonun kendi stok verisini geçici CSV'ye yazar; yoksa agent'ın proje stok dosyasını verir.

    Proje stok dosyası data/agent_stock.csv'dir (inventory + products; eksi stok 0 yazılır).
    """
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
    return ChatOllama(model=name, base_url=OLLAMA, temperature=0, client_kwargs={"trust_env": False})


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
    """Yanıtın Ebrar'ın API'sinin döndürdüğü {tool, answer, data} formatına uyup uymadığına bakar.

    Araç çalıştıysa agents alanı da gelir (ör. ["Data", "Forecast"]). data satırlarının alanları
    araca göre değişir (ROW_KEYS). Kritik stok satırları stok CSV başlıklarıyla birebir aynı
    olmalı; diğer araçlarda gerekli alanların bulunması yeterlidir.
    """
    if not isinstance(result, dict) or not ANSWER_KEYS <= set(result) <= ANSWER_KEYS | OPTIONAL_KEYS:
        return ["Yanıt tool, answer, data (ve isteğe bağlı agents) alanlarından oluşmalı."]
    problems = []
    if "agents" in result and (not isinstance(result["agents"], list)
                               or not all(isinstance(a, str) for a in result["agents"])):
        problems.append("agents rol adlarından oluşan bir liste olmalı.")
    tool, data = result["tool"], result["data"]
    if tool is not None and tool not in ROW_KEYS:
        problems.append(f"Bilinmeyen araç: {tool}. Değerlendirmenin ROW_KEYS listesi güncellenmeli.")
    if not isinstance(result["answer"], str) or not result["answer"].strip():
        problems.append("answer boş olmayan bir metin olmalı.")
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        problems.append("data sözlüklerden oluşan bir liste olmalı.")
    elif tool == TOOL:
        if any(set(row) != STOCK_ROW for row in data):
            problems.append("check_stock_risk satırları stok CSV başlıklarıyla aynı dört anahtara sahip olmalı.")
        elif any(not isinstance(row["current_stock"], int) or not isinstance(row["min_stock"], int) for row in data):
            problems.append("current_stock ve min_stock tam sayı olmalı.")
    elif tool in ROW_KEYS:
        broken = [row for row in data if not (ROW_KEYS[tool] <= set(row) or ERROR_ROW <= set(row))]
        if broken:
            problems.append(f"{tool} satırında eksik alan: {', '.join(sorted(ROW_KEYS[tool] - set(broken[0])))}.")
    return problems


def fold(text):
    """Büyük/küçük harf farkını kaldırır. "İ".casefold() fazladan nokta işareti üretir; o da silinir."""
    return str(text).casefold().replace("\u0307", "")


def row_id(row):
    """Kritik stok satırında product_id, satış verisi satırlarında stock_code."""
    return str(row.get("product_id", row.get("stock_code")))


def value_problems(rows, expected_values):
    """expected_values: sırayla her satırda kontrol edilecek alanlar, ör. [{"quantity": 80995}]."""
    problems = []
    for index, expected in enumerate(expected_values):
        row = rows[index] if index < len(rows) else {}
        for key, value in expected.items():
            if row.get(key) != value:
                problems.append(f"{index + 1}. satırda {key}: beklenen {value}, gelen {row.get(key)}.")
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
        if scenario.get("check_data") is False:
            # Araç henüz yeni veri setini okumuyor (ör. satış ve tahmin eski retail dosyasından);
            # yalnızca araç seçimi, format ve mesaj ölçülür.
            checks["data"] = None
        elif not problems:
            ids = [row_id(row) for row in result["data"]]
            expected = scenario.get("expected_products", [])
            listed = ids[:SHOWN] if got_tool in REPORT_TOOLS else ids
            unmentioned = [pid for pid in listed if pid not in result["answer"]]
            wrong_values = value_problems(result["data"], scenario.get("expected_values", []))
            checks["data"] = ids == expected and not unmentioned and not wrong_values
            if checks["tool"] and ids != expected:
                reasons.append(f"Beklenen ürünler: {', '.join(expected) or 'yok'}; gelen: {', '.join(ids) or 'yok'}.")
            if checks["tool"]:
                reasons += wrong_values
            if unmentioned:
                reasons.append(f"Cevap metni şu ürünleri anmıyor: {', '.join(unmentioned)}.")
        if scenario.get("answer_contains"):
            answer = result.get("answer") if isinstance(result, dict) else ""
            checks["message"] = fold(scenario["answer_contains"]) in fold(answer)
            if not checks["message"]:
                reasons.append(f"Cevapta “{scenario['answer_contains']}” bekleniyordu; gelen: “{answer}”.")
    applied = [value for value in checks.values() if value is not None]
    return dict(id=scenario["id"], category=scenario["category"], question=scenario["question"],
                expected_tool=scenario["expected_tool"], expect_error=bool(scenario.get("expect_error")),
                got_tool=got_tool, passed=all(applied), checks=checks, reasons=reasons,
                data_pending=scenario.get("check_data") is False,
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


def model_choice(calls):
    """Modelin seçtiği araç: tek ve agent'ta tanımlı çağrı (argümanlar yok sayılır); değilse None."""
    name = calls[0].get("name") if len(calls) == 1 and isinstance(calls[0], dict) else None
    return name if name and valid_call(calls, name) else None


TOOL_TEXT = re.compile(r"^\W*(" + "|".join(sorted(TOOLS, key=len, reverse=True)) + r")\b")


def text_choice(text):
    """Model aracı çağırmak yerine adını düz metne yazdıysa (ör. 'recommend_orders()') o araç; değilse None."""
    match = TOOL_TEXT.match(str(text or ""))
    return match.group(1) if match else None


def decision(calls, text):
    """Modelin biçimden bağımsız kararı: geçerli çağrı, argümanlı çağrı ya da metne yazılan araç adı."""
    if len(calls) == 1 and isinstance(calls[0], dict) and calls[0].get("name") in TOOLS:
        return calls[0]["name"]
    return None if calls else text_choice(text)


def compare_prompts(model, scenarios, strategies=tuple(CURRENT), log=None, cache=None):
    """Her prompt stratejisini Arif'in kural katmanı olmadan doğrudan modelde dener.

    Böylece yalnızca promptun etkisi ölçülür: model araçlardan doğru olanı mı seçiyor, yoksa
    araç gerekmeyen soruda çağrı yapmıyor mu? Bozuk veri senaryolarında da doğru karar aracı
    çağırmaktır; hata, araç çalıştıktan sonra gelir. prompt_layer: false olan senaryoları kural
    katmanı modele hiç sormaz (ör. eksik stok miktarı); bunlar burada atlanır.
    """
    cache = {} if cache is None else cache
    tools = agent_tool_schemas()
    asked = [s for s in scenarios if s.get("prompt_layer", True)]
    table = {}
    for strategy in strategies:
        prompt = build_prompt(strategy)
        router = PromptSwap(model, prompt, cache).bind_tools(tools)
        rows = []
        for scenario in asked:
            message = router.invoke([("system", prompt), ("human", scenario["question"])])
            seconds = cache[(prompt, scenario["question"])][1]
            calls = list(getattr(message, "tool_calls", None) or [])
            got = model_choice(calls)
            chose = decision(calls, getattr(message, "content", ""))
            rows.append(dict(id=scenario["id"], category=scenario["category"],
                             expected=scenario["expected_tool"], got=got, ok=got == scenario["expected_tool"],
                             decision=chose, decision_ok=chose == scenario["expected_tool"],
                             format_error=chose is not None and got is None,
                             invalid_call=bool(calls) and got is None, seconds=seconds,
                             invented_numbers=invented_numbers(scenario["question"],
                                                               getattr(message, "content", ""))))
            if log:
                log(f"  {strategy:<13} {scenario['id']} {'✓' if rows[-1]['ok'] else '✗'} "
                    f"{got or 'yok'} {seconds} sn")
        table[strategy] = rows
    return table


def system_with_prompts(model, scenarios, strategies, cache):
    """Her stratejiyi Arif'in kural katmanı ve LangGraph akışıyla birlikte (uçtan uca) çalıştırır.

    compare_prompts'tan sonra çağrılırsa modele yeni soru gitmez; cevaplar cache'ten gelir.
    """
    return {strategy: run_scenarios(scenarios, make_runner(PromptSwap(model, build_prompt(strategy), cache)))
            for strategy in strategies}


def prompt_summary(rows):
    # Süre için ortanca kullanılır: ilk çağrı promptu ilk kez işlediği için çok yavaştır ve ortalamayı bozar.
    return dict(correct=sum(r["ok"] for r in rows), total=len(rows),
                decided=sum(r.get("decision_ok", r["ok"]) for r in rows),
                format_errors=sum(r.get("format_error", False) for r in rows),
                invalid=sum(r["invalid_call"] for r in rows),
                invented=sum(bool(r["invented_numbers"]) for r in rows),
                median_seconds=round(statistics.median(r.get("seconds", 0) for r in rows), 1) if rows else 0)


# ---------------------------------------------------------------- rapor

def prompt_lines(prompt_table, system_table=None):
    strategies = list(prompt_table)
    system_table = system_table or {}
    lines = ["", "## Prompt stratejileri", "",
             "- **Tek başına:** soru Arif'in kural katmanı (filtre) olmadan doğrudan modele sorulur; "
             "yalnızca promptun etkisi. Kural katmanının modele hiç sormadığı senaryolar "
             "(prompt_layer: false) burada yoktur.",
             "- **Filtreyle birlikte:** strateji Arif'in agent'ında (kural katmanı + LangGraph + araç) "
             "uçtan uca çalışır; genel başarı.",
             "- **Karar (biçim hariç):** model aracı çağırmak yerine adını düz metne yazdıysa "
             "(ör. `recommend_orders()`) o araç kararı sayılır. Agent bu cevapları kabul etmez; bu sütun "
             "yalnızca kararın mı biçimin mi yanlış olduğunu ayırır.",
             "- **Biçim hatası:** model bir araç seçti ama geçerli (tek) çağrı üretmedi. 22.12.2026 akşamından "
             "beri modelin eklediği argümanlar yok sayılır; daha önceki raporlarda argümanlı çağrı da biçim "
             "hatasıydı.", "",
             "| Strateji | Tek başına: doğru araç | Karar (biçim hariç) | Biçim hatası | Filtreyle birlikte | "
             "Sayı uydurma şüphesi | Ortanca süre | Prompt uzunluğu |", "|---|---|---|---|---|---|---|---|"]
    for strategy in strategies:
        s = prompt_summary(prompt_table[strategy])
        system = system_table.get(strategy)
        combined = pct(*summarize(system)["Genel başarı"]) if system else "—"
        lines.append(f"| {strategy} | {pct(s['correct'], s['total'])} | {pct(s['decided'], s['total'])} | "
                     f"{s['format_errors']} | {combined} | {s['invented']} | {s['median_seconds']} sn | "
                     f"{len(build_prompt(strategy))} karakter |")
    if system_table:
        lines += ["", "Filtreyle birlikte kaybedilen senaryolar:", ""]
        lines += [f"- {strategy}: {', '.join(r['id'] for r in results if not r['passed']) or 'yok'}"
                  for strategy, results in system_table.items()]
    lines += ["", "Tek başına kararlar:", "", "| ID | Kategori | Beklenen | " + " | ".join(strategies) + " |",
              "|---|---|---|" + "---|" * len(strategies)]
    for rows in zip(*prompt_table.values()):
        cells = [f"{'✓' if r['ok'] else '✗'} {r['got'] or 'yok'}"
                 + (f" (biçim hatası: {r['decision']})" if r.get("format_error") else "") for r in rows]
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
    pending = [r["id"] for r in results if r.get("data_pending")]
    if pending:
        lines += ["", "## Veri kontrolü bekleyen senaryolar", "",
                  "Bu araçlar henüz yeni veri setini okumuyor (satış ve tahmin eski retail dosyasından geliyor). "
                  "Şimdilik yalnızca araç seçimi, format ve mesaj ölçülüyor: " + ", ".join(pending) + "."]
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
            print(f"  {strategy:<13} tek başına {pct(s['correct'], s['total'])} · filtreyle birlikte {combined} · "
                  f"geçersiz çağrı {s['invalid']} · sayı uydurma şüphesi {s['invented']} · "
                  f"ortanca {s['median_seconds']} sn")


def main(argv=None):
    parser = argparse.ArgumentParser(description="SmartOps AI değerlendirmesi (golden dataset)")
    parser.add_argument("--mode", choices=list(MODES), default="demo", help="demo, mock veya live")
    parser.add_argument("--dataset", default=DATASET, help="Senaryo dosyası (JSON)")
    parser.add_argument("--out", default=REPORTS, help="Raporların yazılacağı klasör")
    parser.add_argument("--strategies", nargs="+", choices=list(STRATEGIES), default=CURRENT,
                        help="Canlı modda denenecek promptlar (baseline her zaman eklenir)")
    args = parser.parse_args(argv)
    scenarios = load_dataset(args.dataset)
    strategies = ["baseline"] + [s for s in dict.fromkeys(args.strategies) if s != "baseline"]
    # Varsayılan dışındaki veri setleri ayrı dosyaya yazılır: live_holdout_dataset_rapor.md gibi.
    name = args.mode if Path(args.dataset).resolve() == DATASET else f"{args.mode}_{Path(args.dataset).stem}"
    log = (lambda message: print(message, flush=True)) if args.mode == "live" else None
    prompt_table = system_table = None
    try:
        model = make_model(args.mode, scenarios)
        if args.mode == "live":
            log(f"Canlı ölçüm: {', '.join(strategies)} × {len(scenarios)} senaryo, "
                "sonra aynı cevaplarla filtreli uçtan uca akış.")
            cache = {}
            prompt_table = compare_prompts(model, scenarios, strategies, log=log, cache=cache)
            system_table = system_with_prompts(model, scenarios, strategies, cache)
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
