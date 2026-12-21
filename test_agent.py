import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from importlib.util import find_spec
from unittest.mock import Mock
from agent import TOOL, build_graph, chat, check_stock_risk, valid_call

HEADER = "product_id,product_name,current_stock,min_stock\n"


class TestAgent(unittest.TestCase):
    def test_demo(self):
        result = chat("Hangi ürünlerin stoğu kritik?", demo=True)
        self.assertEqual(result["tool"], TOOL)
        self.assertEqual([r["product_id"] for r in result["data"]], ["P03","P04","P01"])

    def test_unsupported(self):
        for q in ["En çok satılan 5 ürün hangisi?", "Önümüzdeki ay stok riski nedir?", "Merhaba"]:
            self.assertIsNone(chat(q, "missing.csv", demo=True)["tool"])

    def test_blank(self):
        with self.assertRaises(ValueError):
            chat(" ", demo=True)

    def test_csv(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            for data in ["", HEADER, "product_id\n1", HEADER+"1,A,-1,5", HEADER+"1,A,x,5",
                         HEADER+"1,A,2,5\n1,B,2,3"]:
                path.write_text(data)
                with self.subTest(data=data), self.assertRaises(ValueError):
                    check_stock_risk(path)
            path.write_text(HEADER+"1,A,6,5")
            self.assertEqual(check_stock_risk(path), [])

    def test_tool_validation(self):
        call = dict(name=TOOL, args={})
        self.assertTrue(valid_call([call]))
        for calls in [[], [call,call], [dict(name="other",args={})], [dict(name=TOOL,args={"path":"x"})]]:
            self.assertFalse(valid_call(calls))

    @unittest.skipUnless(find_spec("langgraph"), "LangGraph kurulu değil")
    def test_graph_with_fake_model(self):
        model = Mock()
        graph = build_graph(model=model)
        for calls, expected in [([],None), ([dict(name=TOOL,args={})],TOOL)]:
            model.bind_tools.return_value.invoke.return_value.tool_calls = calls
            self.assertEqual(graph.invoke({"question":"Kritik stoklar?"})["result"]["tool"], expected)

    @unittest.skipUnless(find_spec("langgraph"), "LangGraph kurulu değil")
    def test_sales_does_not_read_stock(self):
        # Reproduce a model that requests the stock tool for every question.
        model = Mock()
        router = model.bind_tools.return_value
        router.invoke.return_value.tool_calls = [dict(name=TOOL, args={})]
        graph = build_graph(model=model)
        result = graph.invoke({"question": "Hangi ürünlerin stoğu kritik?"})["result"]
        self.assertEqual(result["tool"], TOOL)
        self.assertEqual(result["data"], check_stock_risk())
        for question in ["En çok satılan 5 ürün hangisi?", "Kritik stokların satışları nasıl?",
                         "En çok satılan ürünlerin stokları kritik mi?", "Merhaba"]:
            with self.subTest(question=question):
                result = graph.invoke({"question": question})["result"]
                self.assertIsNone(result["tool"])
                self.assertEqual(result["data"], [])
        router.invoke.assert_called_once()

def test_retail_analytics_integration(self):
    from agent import evaluate_retail_stock_risk, get_retail_batch_report

    single = evaluate_retail_stock_risk("85123A", current_stock=1000, lead_time_months=1.0)
    self.assertIn("risk_level", single)
    self.assertEqual(single["recommended_order_qty"], 2628)

    batch = get_retail_batch_report([
        {"stock_code": "85123A", "current_stock": 1000, "lead_time_months": 1.0},
        {"stock_code": "85099B", "current_stock": 15000, "lead_time_months": 1.0},
    ])
    self.assertEqual(batch[0]["risk_level"], "High")