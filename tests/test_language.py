import unittest
from agent import chat, parse_request
from evaluate import CASES


class TestLanguage(unittest.TestCase):
    def test_same_data(self):
        for i, question, marker in [
            (0, "Which products are low in stock?", "threshold"),
            (3, "What are the top 5 best-selling products?", "Sales"),
            (4, "How many units of 3393525 were sold?", "Sales"),
            (6, "Forecast demand for 3393525 next month", "forecast"),
            (9, "Stock risk for 3393525 with 1000 units", "recommended order"),
            (12, "Batch report: 3393525:1000, 3333332:15000", "Product analysis"),
            (14, "Which products will run out of stock in the next 30 days?", "30 days"),
            (16, "Which products should I reorder?", "Reorder"),
            (18, "Inventory forecast", "Inventory forecast"),
        ]:
            with self.subTest(question=question):
                tr = chat(CASES[i][0], demo=True)
                en = chat(question, demo=True)
                self.assertEqual(en["tool"], CASES[i][1])
                self.assertIn(marker, en["answer"])
                self.assertEqual(en["data"], tr["data"])

    def test_limits(self):
        for q in ("Delete low stock products", "Place an order", "Top 51 products",
                  "Sales for 3393525 last month", "Stock risk for 3393525 with -5 units",
                  "Which products will run out in 60 days?", "What is the weather?"):
            self.assertIsNone(parse_request(q)[0], q)
