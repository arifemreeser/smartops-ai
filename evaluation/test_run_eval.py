"""Prompt kütüphanesinin ve değerlendirme scriptinin testleri. İnternet ve Ollama gerekmez.

Repo kök klasöründen:  python3 -m unittest -v
"""
import csv
import io
import json
import re
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from agent import TOOL, TOOLS
from evaluation import run_eval
from prompts.build_prompt import CURRENT, PROMPTS, ROOT, STRATEGIES, build_prompt

HAS_LANGGRAPH = find_spec("langgraph") is not None
HOLDOUT = Path(run_eval.__file__).parent / "holdout_dataset.json"
HOLDOUT_V2 = Path(run_eval.__file__).parent / "holdout_v2_dataset.json"  # yazıldı 22.12.2026, kural düzeltmelerinden önce
HOLDOUT_V3 = Path(run_eval.__file__).parent / "holdout_v3_dataset.json"  # v2 ölçüldükten sonra, v2 düzeltmelerinden önce
SMALL_STOCK = ("product_id,product_name,current_stock,min_stock\n"
               "3291636,Su Terazisi Pro,0,1\n3288848,Tornavida Seti Yeşil,86,19\n")


def project_products():
    with open(run_eval.DATA / "products.csv", encoding="utf-8") as file:
        return {row["sku"]: row["product_name"] for row in csv.DictReader(file)}


def dataset_text():
    """Golden ve kontrol setlerindeki bütün sorular ve senaryoya özel stok verileri."""
    items = (run_eval.load_dataset() + run_eval.load_dataset(HOLDOUT) + run_eval.load_dataset(HOLDOUT_V2)
             + run_eval.load_dataset(HOLDOUT_V3))
    return items, " ".join(s["question"] + " " + s.get("stock_csv", "") for s in items)
GOOD = {"tool": TOOL, "answer": "USB kablo (P03) — 0 adet, eşik 8",
        "data": [dict(product_id="P03", product_name="USB kablo", current_stock=0, min_stock=8)]}
SALES = {"tool": "analyze_sales", "answer": "23843 • PAPER CRAFT — 80995 adet",
         "data": [dict(stock_code="23843", description="PAPER CRAFT", quantity=80995, period="2010-12-01 – 2011-12-09")]}


class FakeModel:
    """Gelen promptu kaydeden sahte model.

    'geçersiz' geçen soruda bozuk (sözlük olmayan) argümanla çağrı yapar, 'kritik' geçen soruda kritik
    stok aracını, 'satış' geçen soruda satış aracını doğru çağırır; diğerlerinde araç çağırmaz
    ama metne uydurma bir sayı yazar.
    """

    def __init__(self):
        self.prompts = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.prompts.append(messages[0][1])
        question = messages[-1][1].lower()
        if "geçersiz" in question:
            return SimpleNamespace(tool_calls=[dict(name=TOOL, args=None)], content="")
        if "kritik" in question:
            return SimpleNamespace(tool_calls=[dict(name=TOOL, args={})], content="")
        if "satış" in question:
            return SimpleNamespace(tool_calls=[dict(name="analyze_sales", args={})], content="")
        return SimpleNamespace(tool_calls=[], content="Depoda 42 ürün var.")


def scenario(**changes):
    return {**dict(id="T1", category="normal", question="Kritik stoklar?", expected_tool=TOOL,
                   expected_products=["P03"]), **changes}


class TestPrompts(unittest.TestCase):
    def test_strategies(self):
        zero, few = build_prompt("v5_zero_shot"), build_prompt("v5_few_shot")
        self.assertTrue(few.startswith(zero))
        self.assertIn("# Örnek kararlar", few)
        self.assertNotIn("# Örnek kararlar", zero)
        self.assertIn("# Karar adımları", zero)
        # baseline, agent.py'nin modele gönderdiği metnin birebir aynısı olmalı.
        self.assertEqual(build_prompt("baseline"), (ROOT / "prompt.txt").read_text(encoding="utf-8"))
        self.assertEqual(CURRENT[0], "baseline")
        for strategy in STRATEGIES:
            self.assertIn(TOOL, build_prompt(strategy))
        for strategy in CURRENT:  # bugünkü stratejiler agent'taki bütün araçları tanıtmalı
            for tool in TOOLS:
                with self.subTest(strategy=strategy, tool=tool):
                    self.assertIn(tool, build_prompt(strategy))
        with self.assertRaises(ValueError):
            build_prompt("olmayan")

    def test_prompts_do_not_leak_test_questions(self):
        # Test soruları promptlara sızarsa skor yapay olarak yükselir.
        # Soru, bir örnek satırının ("Soru: ...") ya da prompt.txt'deki "soru → araç" satırının
        # tamamıysa sızıntıdır; başka bir cümlenin parçası olması sayılmaz. Noktalama önemsiz.
        questions = [s["question"].casefold().rstrip("?.! ") for s in run_eval.load_dataset() + run_eval.load_dataset(HOLDOUT)
                     + run_eval.load_dataset(HOLDOUT_V2) + run_eval.load_dataset(HOLDOUT_V3)]
        # Bizim parçalarımız + baseline (prompt.txt) + Arif'in örneksiz promptu.
        for path in [*sorted(PROMPTS.glob("*.md")), ROOT / "prompt.txt", ROOT / "evaluation" / "zero.txt"]:
            text = path.read_text(encoding="utf-8").casefold()
            for question in questions:
                with self.subTest(file=path.name, question=question):
                    line = r"(?m)(?:^|soru:\s*)" + re.escape(question) + r"[?.!]*\s*(?:$|→)"
                    self.assertIsNone(re.search(line, text))

    def test_prompt_examples_use_other_products(self):
        # Bugünkü promptlardaki ürün kodları ve adları test setlerinde geçmemeli.
        _, tests = dataset_text()
        names = project_products().values()
        for strategy in CURRENT:
            prompt = build_prompt(strategy)
            used = re.findall(r"\b\d{7}\b", prompt) + [name for name in names if name in prompt]
            for item in used:
                with self.subTest(strategy=strategy, item=item):
                    self.assertNotIn(item, tests)


class TestDataset(unittest.TestCase):
    def test_golden_dataset(self):
        scenarios = run_eval.load_dataset()
        self.assertGreaterEqual(len(scenarios), 15)
        categories = {s["category"] for s in scenarios}
        for needed in ["normal", "stok sıfır", "aşırı stok", "belirsiz", "eksik veri", "kapsam dışı"]:
            self.assertIn(needed, categories)
        # agent'taki her araç en az bir senaryoda beklenmeli.
        self.assertEqual({s["expected_tool"] for s in scenarios} - {None}, set(TOOLS))

    def test_scenario_products_exist(self):
        # Sorulardaki ürün kodları proje veri setinde olmalı; "bilinmeyen ürün" senaryosu hariç.
        products = project_products()
        items, _ = dataset_text()
        for item in items:
            codes = re.findall(r"\b\d{7}\b", item["question"] + " " + item.get("stock_csv", ""))
            for code in codes + item.get("expected_products", []):
                with self.subTest(id=item["id"], code=code):
                    if item["category"] == "bilinmeyen ürün":
                        self.assertNotIn(code, products)
                    else:
                        self.assertIn(code, products)

    def test_default_stock_is_project_data(self):
        # stock_csv yoksa agent'ın proje stok dosyası kullanılır (içeriği scripts/ testlerinde doğrulanır).
        with TemporaryDirectory() as folder:
            self.assertEqual(run_eval.stock_path({"id": "X"}, folder), run_eval.DATA / "agent_stock.csv")
            own = run_eval.stock_path({"id": "Y", "stock_csv": SMALL_STOCK}, folder)
            self.assertEqual(own.read_text(encoding="utf-8"), SMALL_STOCK)

    def test_holdout_is_separate(self):
        golden = {s["question"].casefold() for s in run_eval.load_dataset()}
        seen = set(golden)
        for path in (HOLDOUT, HOLDOUT_V2, HOLDOUT_V3):
            holdout = run_eval.load_dataset(path)
            questions = {s["question"].casefold() for s in holdout}
            self.assertGreaterEqual(len(holdout), 10)
            self.assertFalse(seen & questions, path.name)
            self.assertGreaterEqual(len({s["expected_tool"] for s in holdout} - {None}), 4)
            seen |= questions

    def test_invalid_dataset(self):
        duplicate = dict(id="A", category="c", question="q", expected_tool=None)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "dataset.json"
            for data in [[{"id": "X"}], [duplicate, duplicate],
                         [{**duplicate, "expect_error": True, "expected_products": ["P01"]}],
                         [{**duplicate, "expected_tool": "olmayan_arac"}]]:
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(data=data), self.assertRaises(ValueError):
                    run_eval.load_dataset(path)


class TestScoring(unittest.TestCase):
    def test_format(self):
        self.assertEqual(run_eval.format_problems(GOOD), [])
        row = GOOD["data"][0]
        for bad in [None, {"tool": TOOL}, {**GOOD, "answer": " "}, {**GOOD, "data": "P03"},
                    {**GOOD, "data": [{"product_id": "P03"}]},
                    {**GOOD, "data": [{**row, "current_stock": "0"}]}]:
            with self.subTest(result=bad):
                self.assertTrue(run_eval.format_problems(bad))

    def test_format_per_tool(self):
        self.assertEqual(run_eval.format_problems(SALES), [])
        traced = {**SALES, "agents": ["Data"]}  # araç çalıştıysa rol listesi de gelir
        self.assertEqual(run_eval.format_problems(traced), [])
        self.assertTrue(run_eval.format_problems({**SALES, "agents": "Data"}))
        self.assertTrue(run_eval.format_problems({**SALES, "extra": 1}))
        for tool in run_eval.ROW_KEYS:  # agent'taki her aracın satır kontrolü tanımlı olmalı
            self.assertIn(tool, TOOLS)
        self.assertEqual(set(run_eval.ROW_KEYS), set(TOOLS))
        unknown = {"tool": "forecast_demand", "answer": "12345Z için satış bulunamadı.",
                   "data": [{"stock_code": "12345Z", "error": "No completed-month sales found"}]}
        self.assertEqual(run_eval.format_problems(unknown), [])  # veride olmayan kod: hata satırı geçerli
        self.assertEqual(run_eval.format_problems({"tool": None, "answer": "Yardım", "data": []}), [])
        for bad in [{**SALES, "data": [{"stock_code": "23843"}]},  # satış satırında alan eksik
                    {**SALES, "tool": "yeni_arac"},  # değerlendirmenin bilmediği araç
                    {**SALES, "tool": "evaluate_stock_risk"}]:  # satış satırı risk aracına uymaz
            with self.subTest(result=bad):
                self.assertTrue(run_eval.format_problems(bad))

    def test_values_and_messages(self):
        sales = scenario(expected_tool="analyze_sales", expected_products=["23843"],
                         expected_values=[{"quantity": 80995}])
        self.assertTrue(run_eval.evaluate(sales, SALES)["passed"])
        wrong = run_eval.evaluate({**sales, "expected_values": [{"quantity": 1}]}, SALES)
        self.assertFalse(wrong["checks"]["data"])
        self.assertTrue(any("quantity" in reason for reason in wrong["reasons"]))
        helped = {"tool": None, "answer": "Stok negatif olamaz.", "data": []}
        message = scenario(expected_tool=None, expected_products=[], answer_contains="NEGATİF")
        self.assertTrue(run_eval.evaluate(message, helped)["checks"]["message"])  # büyük/küçük harf fark etmez
        other = run_eval.evaluate({**message, "answer_contains": "ayraçsız"}, helped)
        self.assertFalse(other["passed"])
        self.assertTrue(other["checks"]["tool"])  # araç kararı doğru, yalnızca mesaj yanlış
        self.assertIsNone(run_eval.evaluate(scenario(), GOOD)["checks"]["message"])

    def test_long_report_lists_first_50(self):
        # Advisor raporu metinde ilk 50 ürünü yazar; gerisi yalnızca data'da olur.
        rows = [dict(stock_code=f"{3000000 + i}", description="X", forecast_month="2026-12", window_used=3,
                     forecast_next_month_qty=5, current_stock=0, risk_level="High",
                     recommended_order_qty=6, days_left=0) for i in range(60)]
        ids = [row["stock_code"] for row in rows]
        report = {"tool": "recommend_orders", "data": rows, "agents": ["Data", "Forecast", "Advisor"],
                  "answer": "\n".join(ids[:50]) + "\nİlk 50 ürün gösteriliyor."}
        case = scenario(expected_tool="recommend_orders", expected_products=ids)
        self.assertTrue(run_eval.evaluate(case, report)["passed"])
        short = {**report, "answer": "\n".join(ids[:49])}  # 50. ürün metinde yok
        self.assertFalse(run_eval.evaluate(case, short)["checks"]["data"])

    def test_pending_data_check(self):
        # Araç henüz yeni veriyi okumuyorsa yalnızca araç seçimi, format ve mesaj ölçülür.
        pending = {**scenario(expected_tool="analyze_sales", check_data=False)}
        del pending["expected_products"]
        result = run_eval.evaluate(pending, SALES)
        self.assertTrue(result["passed"])
        self.assertIsNone(result["checks"]["data"])
        self.assertTrue(result["data_pending"])
        self.assertFalse(run_eval.evaluate(pending, {**SALES, "tool": TOOL})["passed"])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "dataset.json"
            path.write_text(json.dumps([{**pending, "expected_products": ["1"]}]), encoding="utf-8")
            with self.assertRaises(ValueError):
                run_eval.load_dataset(path)

    def test_evaluate(self):
        self.assertTrue(run_eval.evaluate(scenario(), GOOD)["passed"])
        wrong_tool = run_eval.evaluate(scenario(expected_tool=None, expected_products=[]), GOOD)
        self.assertFalse(wrong_tool["checks"]["tool"])
        self.assertFalse(run_eval.evaluate(scenario(expected_products=["P01"]), GOOD)["checks"]["data"])
        silent = run_eval.evaluate(scenario(), {**GOOD, "answer": "Kritik ürünler var."})
        self.assertFalse(silent["checks"]["data"])  # cevap metni ürünü anmıyor

    def test_errors(self):
        broken = scenario(expect_error=True, expected_products=[])
        self.assertTrue(run_eval.evaluate(broken, error=ValueError("eksik sütun"))["passed"])
        self.assertFalse(run_eval.evaluate(broken, GOOD)["passed"])
        crash = run_eval.evaluate(scenario(), error=ConnectionError("Ollama kapalı"))
        self.assertFalse(crash["passed"])
        self.assertFalse(crash["checks"]["tool"])


class TestRun(unittest.TestCase):
    def test_demo_mode(self):
        scenarios = run_eval.load_dataset()
        results = run_eval.run_scenarios(scenarios, run_eval.make_runner(None))
        self.assertEqual(len(results), len(scenarios))
        by_id = {r["id"]: r for r in results}
        self.assertTrue(by_id["S01"]["passed"])
        for item in scenarios:
            if item.get("expect_error"):
                self.assertTrue(by_id[item["id"]]["checks"]["error"], item["id"])

    def test_cli_writes_reports(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as output:
            run_eval.main(["--mode", "demo", "--out", folder])
            report = (Path(folder) / "demo_rapor.md").read_text(encoding="utf-8")
            saved = json.loads((Path(folder) / "demo_sonuclar.json").read_text(encoding="utf-8"))
        self.assertIn("Genel başarı", output.getvalue())
        self.assertIn("## Senaryolar", report)
        self.assertEqual(len(saved["results"]), len(run_eval.load_dataset()))

    @unittest.skipUnless(HAS_LANGGRAPH, "LangGraph kurulu değil")
    def test_mock_mode_uses_real_graph(self):
        scenarios = run_eval.load_dataset()
        model = run_eval.make_model("mock", scenarios)
        results = run_eval.run_scenarios(scenarios, run_eval.make_runner(model))
        # Kusursuz model aracı gereksiz yere hiç çağırmaz: araçsız senaryolarda araç kararı doğru olmalı.
        for item, result in zip(scenarios, results):
            if item["expected_tool"] is None:
                self.assertTrue(result["checks"]["tool"], result)

    def test_text_choice(self):
        # Canlı ölçümde Qwen bazen aracı çağırmak yerine adını düz metne yazdı.
        for text, tool in [("recommend_orders()", "recommend_orders"), ("evaluate_stock_risk{}", "evaluate_stock_risk"),
                           ("forecast_demand 3393525", "forecast_demand"), ("  check_stock_risk", TOOL),
                           ("Kritik stok, eşiğin altındaki stoktur.", None), ("check_stock_riskx", None), ("", None)]:
            self.assertEqual(run_eval.text_choice(text), tool, text)
        self.assertEqual(run_eval.decision([], "recommend_orders()"), "recommend_orders")
        self.assertEqual(run_eval.decision([dict(name="analyze_sales", args={"top": 5})], ""), "analyze_sales")
        self.assertIsNone(run_eval.decision([dict(name="olmayan_arac", args={})], ""))

    @unittest.skipUnless(HAS_LANGGRAPH, "LangGraph kurulu değil")
    def test_compare_prompts(self):
        scenarios = [scenario(id="A", question="Kritik stoklar?"),
                     scenario(id="B", question="Merhaba", expected_tool=None),
                     scenario(id="C", question="geçersiz kritik çağrı"),
                     scenario(id="D", question="85123A satış adedi", expected_tool="analyze_sales"),
                     # Kural katmanı bu soruyu modele hiç sormaz; tek başına ölçümde atlanır.
                     scenario(id="E", question="85123A stok riski", expected_tool=None, prompt_layer=False)]
        model = FakeModel()
        table = run_eval.compare_prompts(model, scenarios)
        self.assertEqual(list(table), CURRENT)
        self.assertEqual([t["function"]["name"] for t in model.tools], list(TOOLS))  # agent.py'deki şemalar
        self.assertEqual(set(model.prompts), {build_prompt(s) for s in CURRENT})
        self.assertEqual([r["id"] for r in table["v5_few_shot"]], ["A", "B", "C", "D"])
        self.assertEqual(table["v5_few_shot"][3]["got"], "analyze_sales")
        summary = run_eval.prompt_summary(table["v5_few_shot"])
        self.assertEqual((summary["correct"], summary["total"], summary["invalid"], summary["invented"]),
                         (3, 4, 1, 1))
        # C'deki bozuk çağrı biçim hatasıdır ama karar (kritik stok aracı) doğrudur.
        self.assertEqual((summary["decided"], summary["format_errors"]), (4, 1))
        self.assertEqual((table["v5_few_shot"][2]["decision"], table["v5_few_shot"][2]["format_error"]),
                         (TOOL, True))
        self.assertGreaterEqual(summary["median_seconds"], 0)
        logged = []
        run_eval.compare_prompts(FakeModel(), scenarios[:1], ["v5_zero_shot"], log=logged.append)
        self.assertEqual(len(logged), 1)  # canlı ölçümde her cevaptan sonra ilerleme satırı
        with TemporaryDirectory() as folder:
            md, _ = run_eval.write_report("live", [], table, folder, "sahte-model")
            report = md.read_text(encoding="utf-8")
        self.assertIn("## Prompt stratejileri", report)
        self.assertIn("Ortanca süre", report)

    @unittest.skipUnless(HAS_LANGGRAPH, "LangGraph kurulu değil")
    def test_prompt_swap_through_agent_graph(self):
        scenarios = [scenario(id="A", question="Kritik stoklar?", expected_products=["3291636"],
                              stock_csv=SMALL_STOCK),
                     scenario(id="B", question="Merhaba", expected_tool=None, expected_products=[])]
        # Arif'in grafiği prompt.txt gönderse de modele seçilen strateji gitmeli.
        model = FakeModel()
        system = run_eval.system_with_prompts(model, scenarios, ["v5_zero_shot"], {})
        self.assertEqual(model.prompts, [build_prompt("v5_zero_shot")])  # "Merhaba" filtreye takıldı
        self.assertTrue(all(r["passed"] for r in system["v5_zero_shot"]))
        # compare_prompts'tan sonra filtreli akış modele yeni soru sormaz; cevaplar cache'ten gelir.
        model, cache = FakeModel(), {}
        run_eval.compare_prompts(model, scenarios, ["v5_few_shot"], cache=cache)
        asked = len(model.prompts)
        run_eval.system_with_prompts(model, scenarios, ["v5_few_shot"], cache)
        self.assertEqual(len(model.prompts), asked)
        with TemporaryDirectory() as folder:
            md, js = run_eval.write_report("live", system["v5_zero_shot"], {"v5_zero_shot": []}, folder,
                                           system_table=system, name="live_holdout", dataset=HOLDOUT)
            self.assertEqual(md.name, "live_holdout_rapor.md")
            self.assertIn("holdout_dataset.json", md.read_text(encoding="utf-8"))
            self.assertEqual(json.loads(js.read_text(encoding="utf-8"))["with_filter"]["v5_zero_shot"]["failed"], [])


if __name__ == "__main__":
    unittest.main()
