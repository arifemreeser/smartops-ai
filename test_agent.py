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
        for q in ["Sipariş ver", "Önümüzdeki ay stok riski nedir?", "Merhaba"]:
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
        self.assertEqual(router.invoke.call_count, 2)

class TestRetail(unittest.TestCase):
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

    def test_all_routes(self):
        import json
        for question, tool in [
            ("En çok satılan 5 ürün hangisi?", "analyze_sales"),
            ("85123A kaç adet satıldı?", "analyze_sales"),
            ("85123A talep tahmini", "forecast_demand"),
            ("85123A stok 1000 risk nedir?", "evaluate_stock_risk"),
            ("85123A:1000, 85099B:15000", "get_batch_stock_report"),
        ]:
            with self.subTest(q=question):
                result = chat(question, demo=True)
                self.assertEqual(result["tool"], tool)
                self.assertTrue(result["data"])
                json.dumps(result, allow_nan=False)
        top = chat("En çok satılan 5 ürün hangisi?", demo=True)["data"]
        self.assertEqual(len(top), 5)
        self.assertEqual((top[0]["stock_code"], top[0]["quantity"]), ("23843", 80995))
        self.assertEqual(chat("85123A talep tahmini", demo=True)["data"][0]["forecast_month"], "2011-12")

    def test_missing_invalid_and_unknown(self):
        for q in ["85123A risk?", "85123A stok -10 risk?", "85123A sipariş ver",
                  "En çok satılan 99 ürün", "85123A:10, 85123A:15", "85123A stok 1.000 risk"]:
            self.assertIsNone(chat(q, demo=True)["tool"], q)
        self.assertIn("error", chat("999999X talep tahmini", demo=True)["data"][0])

    def test_months_and_cache(self):
        from agent import load_retail_monthly_sales, forecast_demand
        with TemporaryDirectory() as folder:
            p = Path(folder) / "sample.csv"
            p.write_text("StockCode,Description,Quantity,InvoiceDate,UnitPrice\n"
                         "00123,A,4,1/1/11 8:00,1\n00123,B,2,1/2/11 8:00,1\n"
                         "00123,B,-1,1/2/11 8:00,1\n00123,B,100,1/2/11 8:00,0\n"
                         "00123,B,3,3/31/11 8:00,1\n00123,B,90,4/21/11 8:00,1\n")
            def forecast():
                return forecast_demand(load_retail_monthly_sales(p), "00123")
            self.assertEqual(forecast()["forecast_next_month_qty"], 3)
            p.write_text(p.read_text().replace(",4,1/1", ",10,1/1"))
            self.assertEqual(forecast()["forecast_next_month_qty"], 5)

    def test_graph_routes_and_fallback(self):
        model = Mock()
        graph = build_graph(model=model)
        router = model.bind_tools.return_value
        for q in ["Kritik stoklar?", "En çok satılan 5 ürün hangisi?",
                  "85123A talep tahmini", "85123A stok 1000 risk nedir?",
                  "85123A:1000,85099B:15000"]:
            expected = chat(q, demo=True)
            self.assertIsNotNone(expected["tool"])
            router.invoke.return_value.tool_calls = [dict(name=expected["tool"], args={})]
            self.assertEqual(graph.invoke({"question": q})["result"], expected)
        router.invoke.side_effect = ConnectionError()
        result = graph.invoke({"question": "85123A talep tahmini"})["result"]
        self.assertIn("Kurallı mod", result["answer"])
        self.assertEqual(result["data"][0]["forecast_next_month_qty"], 3023)
