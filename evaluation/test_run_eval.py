"""Prompt kütüphanesinin ve değerlendirme scriptinin testleri. İnternet ve Ollama gerekmez.

Repo kök klasöründen:  python3 -m unittest -v
"""
import io
import json
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from agent import TOOL
from evaluation import run_eval
from prompts.build_prompt import PROMPTS, ROOT, STRATEGIES, build_prompt

HAS_LANGGRAPH = find_spec("langgraph") is not None
HOLDOUT = Path(run_eval.__file__).parent / "holdout_dataset.json"
ALL_CRITICAL = ["P03", "P04", "P01"]  # stock.csv'deki kritik ürünler
GOOD = {"tool": TOOL, "answer": "USB kablo (P03) — 0 adet, eşik 8",
        "data": [dict(product_id="P03", product_name="USB kablo", current_stock=0, min_stock=8)]}


class FakeModel:
    """Gelen promptu kaydeden sahte model.

    'geçersiz' geçen soruda parametreli (geçersiz) çağrı yapar, 'kritik' geçen soruda aracı
    doğru çağırır, diğerlerinde aracı çağırmaz ama metne uydurma bir sayı yazar.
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
            return SimpleNamespace(tool_calls=[dict(name=TOOL, args={"path": "x"})], content="")
        if "kritik" in question:
            return SimpleNamespace(tool_calls=[dict(name=TOOL, args={})], content="")
        return SimpleNamespace(tool_calls=[], content="Depoda 42 ürün var.")


def scenario(**changes):
    return {**dict(id="T1", category="normal", question="Kritik stoklar?", expected_tool=TOOL,
                   expected_products=["P03"]), **changes}


class TestPrompts(unittest.TestCase):
    def test_strategies(self):
        zero, few = build_prompt("zero_shot"), build_prompt("few_shot")
        self.assertTrue(few.startswith(zero))
        self.assertIn("# Örnek kararlar", few)
        self.assertNotIn("# Örnek kararlar", zero)
        self.assertIn("# Karar adımları", build_prompt("v2"))
        # baseline, agent.py'nin modele gönderdiği metnin birebir aynısı olmalı.
        self.assertEqual(build_prompt("baseline"), (ROOT / "prompt.txt").read_text(encoding="utf-8"))
        for strategy in STRATEGIES:
            self.assertIn(TOOL, build_prompt(strategy))
        with self.assertRaises(ValueError):
            build_prompt("olmayan")

    def test_examples_do_not_leak_test_questions(self):
        # Test soruları örneklere sızarsa skor yapay olarak yükselir.
        questions = [s["question"] for s in run_eval.load_dataset() + run_eval.load_dataset(HOLDOUT)]
        for name in ["examples.md", "examples_v2.md"]:
            examples = (PROMPTS / name).read_text(encoding="utf-8").casefold()
            for question in questions:
                with self.subTest(file=name, question=question):
                    self.assertNotIn(question.casefold(), examples)


class TestDataset(unittest.TestCase):
    def test_golden_dataset(self):
        scenarios = run_eval.load_dataset()
        self.assertGreaterEqual(len(scenarios), 15)
        categories = {s["category"] for s in scenarios}
        for needed in ["normal", "stok sıfır", "aşırı stok", "belirsiz", "eksik veri", "kapsam dışı"]:
            self.assertIn(needed, categories)

    def test_holdout_is_separate(self):
        golden = {s["question"].casefold() for s in run_eval.load_dataset()}
        holdout = run_eval.load_dataset(HOLDOUT)
        self.assertGreaterEqual(len(holdout), 10)
        self.assertFalse(golden & {s["question"].casefold() for s in holdout})

    def test_invalid_dataset(self):
        duplicate = dict(id="A", category="c", question="q", expected_tool=None)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "dataset.json"
            for data in [[{"id": "X"}], [duplicate, duplicate],
                         [{**duplicate, "expect_error": True, "expected_products": ["P01"]}]]:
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
        # Kusursuz model aracı gereksiz yere hiç çağırmaz: araçsız senaryoların hepsi geçmeli.
        for item, result in zip(scenarios, results):
            if item["expected_tool"] is None:
                self.assertTrue(result["passed"], result)

    @unittest.skipUnless(HAS_LANGGRAPH, "LangGraph kurulu değil")
    def test_compare_prompts(self):
        scenarios = [scenario(id="A", question="Kritik stoklar?"),
                     scenario(id="B", question="Merhaba", expected_tool=None),
                     scenario(id="C", question="geçersiz kritik çağrı")]
        model = FakeModel()
        table = run_eval.compare_prompts(model, scenarios)
        self.assertEqual(list(table), list(STRATEGIES))
        self.assertEqual(model.tools[0]["function"]["name"], TOOL)  # agent.py'deki şema yakalandı
        self.assertEqual(set(model.prompts), {build_prompt(s) for s in STRATEGIES})
        summary = run_eval.prompt_summary(table["few_shot"])
        self.assertEqual((summary["correct"], summary["total"], summary["invalid"], summary["invented"]),
                         (2, 3, 1, 1))
        self.assertGreaterEqual(summary["median_seconds"], 0)
        logged = []
        run_eval.compare_prompts(FakeModel(), scenarios[:1], ["zero_shot"], log=logged.append)
        self.assertEqual(len(logged), 1)  # canlı ölçümde her cevaptan sonra ilerleme satırı
        with TemporaryDirectory() as folder:
            md, _ = run_eval.write_report("live", [], table, folder, "sahte-model")
            report = md.read_text(encoding="utf-8")
        self.assertIn("## Prompt stratejileri", report)
        self.assertIn("Ortanca süre", report)

    @unittest.skipUnless(HAS_LANGGRAPH, "LangGraph kurulu değil")
    def test_prompt_swap_through_agent_graph(self):
        scenarios = [scenario(id="A", question="Kritik stoklar?", expected_products=ALL_CRITICAL),
                     scenario(id="B", question="Merhaba", expected_tool=None, expected_products=[])]
        # Arif'in grafiği prompt.txt gönderse de modele seçilen strateji gitmeli.
        model = FakeModel()
        system = run_eval.system_with_prompts(model, scenarios, ["zero_shot"], {})
        self.assertEqual(model.prompts, [build_prompt("zero_shot")])  # "Merhaba" filtreye takıldı
        self.assertTrue(all(r["passed"] for r in system["zero_shot"]))
        # compare_prompts'tan sonra filtreli akış modele yeni soru sormaz; cevaplar cache'ten gelir.
        model, cache = FakeModel(), {}
        run_eval.compare_prompts(model, scenarios, ["v2"], cache=cache)
        asked = len(model.prompts)
        run_eval.system_with_prompts(model, scenarios, ["v2"], cache)
        self.assertEqual(len(model.prompts), asked)
        with TemporaryDirectory() as folder:
            md, js = run_eval.write_report("live", system["zero_shot"], {"zero_shot": []}, folder,
                                           system_table=system, name="live_holdout", dataset=HOLDOUT)
            self.assertEqual(md.name, "live_holdout_rapor.md")
            self.assertIn("holdout_dataset.json", md.read_text(encoding="utf-8"))
            self.assertEqual(json.loads(js.read_text(encoding="utf-8"))["with_filter"]["zero_shot"]["failed"], [])


if __name__ == "__main__":
    unittest.main()
