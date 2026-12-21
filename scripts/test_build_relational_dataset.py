"""data/ altındaki 4 ilişkisel CSV'nin ve uygulamanın stok görünümünün (agent_stock.csv) doğrulama testleri.

Ham Kaggle dosyası (newdataset/Back_order_test.csv) varsa gerçek değerlerle birebir karşılaştırır
ve scriptin aynı dosyaları yeniden ürettiğini kontrol eder; yoksa bu iki test atlanır.
Repo kök klasöründen:  .venv/bin/python -m unittest scripts.test_build_relational_dataset -v
"""
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from scripts import build_relational_dataset as build

DATA = build.ROOT / "data"
COLUMNS = {
    "products": ["sku", "product_name", "category"],
    "inventory": ["sku", "national_inv", "min_bank", "max_stock", "in_transit_qty",
                  "forecast_3_month", "went_on_backorder"],
    "suppliers": ["sku", "supplier_id", "supplier_name", "lead_time", "perf_6_month_avg",
                  "pieces_past_due", "unit_cost"],
    "sales": ["sku", "date", "quantity_sold", "unit_price"],
}
REAL = {  # dosya → ham veriden olduğu gibi alınan sütunlar
    "inventory": ["national_inv", "min_bank", "in_transit_qty", "forecast_3_month", "went_on_backorder"],
    "suppliers": ["lead_time", "perf_6_month_avg", "pieces_past_due"],
}


class TestRelationalDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = {name: pd.read_csv(DATA / f"{name}.csv", dtype={"sku": str}) for name in COLUMNS}

    def test_columns_and_row_counts(self):
        for name, columns in COLUMNS.items():
            with self.subTest(file=name):
                self.assertEqual(list(self.t[name].columns), columns)
        for name in ["products", "inventory", "suppliers"]:
            self.assertEqual(len(self.t[name]), 250)
        self.assertEqual(len(self.t["sales"]), 250 * build.MONTHS)

    def test_sku_keys_match(self):
        skus = self.t["products"]["sku"]
        self.assertTrue(skus.is_unique)
        self.assertTrue(skus.str.fullmatch(r"\d+").all())
        for name in ["inventory", "suppliers"]:
            with self.subTest(file=name):
                self.assertTrue(self.t[name]["sku"].is_unique)
                self.assertEqual(set(self.t[name]["sku"]), set(skus))
        sales = self.t["sales"]
        self.assertEqual(set(sales["sku"]), set(skus))
        self.assertFalse(sales.duplicated(["sku", "date"]).any())
        months = {(build.LAST_MONTH - i).to_timestamp().strftime("%Y-%m-%d") for i in range(build.MONTHS)}
        self.assertEqual(set(sales["date"]), months)  # tekrar yok + ürün başına 9 satır → her ürünün 9 ayı da var
        self.assertTrue((sales.groupby("sku").size() == build.MONTHS).all())

    def test_no_missing_or_broken_values(self):
        for name, table in self.t.items():
            for column in table.columns:
                if (name, column) == ("suppliers", "perf_6_month_avg"):
                    continue
                with self.subTest(file=name, column=column):
                    self.assertFalse(table[column].isna().any())
        suppliers = self.t["suppliers"]
        perf = suppliers["perf_6_month_avg"]
        self.assertFalse((perf == -99).any())
        self.assertTrue(perf.dropna().between(0, 1).all())
        # Boş performans yalnızca "geçmişi olmayan" tedarikçide olabilir (ham veride -99 idi).
        self.assertTrue((suppliers.loc[perf.isna(), "supplier_id"] == build.NEW_SUPPLIER[0]).all())
        self.assertLessEqual(perf.isna().sum(), 5)

    def test_business_rules(self):
        inv, sup, sales, prod = self.t["inventory"], self.t["suppliers"], self.t["sales"], self.t["products"]
        self.assertTrue((inv["max_stock"] > inv["min_bank"]).all())
        self.assertTrue((inv["min_bank"] > 0).all() and (inv["forecast_3_month"] > 0).all())
        self.assertTrue(inv["went_on_backorder"].isin(["Yes", "No"]).all())
        prices = sales.groupby("sku")["unit_price"]
        self.assertTrue((prices.nunique() == 1).all())  # ürünün fiyatı aylar arasında sabit
        joined = sup.set_index("sku").join(prices.first())
        self.assertTrue((joined["unit_cost"] > 0).all())
        self.assertTrue((joined["unit_cost"] < joined["unit_price"]).all())
        self.assertTrue((sales["quantity_sold"] >= 0).all())
        self.assertTrue((sup["lead_time"] >= 0).all())
        self.assertTrue(8 <= sup["supplier_id"].nunique() <= 10)
        self.assertEqual(sup.groupby("supplier_id")["supplier_name"].nunique().max(), 1)
        for _, row in sup.dropna(subset=["perf_6_month_avg"]).iterrows():
            band = next(options for _, floor, options in build.SUPPLIERS if row["perf_6_month_avg"] >= floor)
            self.assertIn((row["supplier_id"], row["supplier_name"]), band)
        self.assertTrue(prod["product_name"].is_unique)
        self.assertFalse(prod["product_name"].str.contains(r"\d").any())  # rakam, kural katmanında adet sanılır
        self.assertTrue(prod["category"].isin(build.CATALOG).all())

    def test_subset_balance(self):
        inv = self.t["inventory"]
        risky = (inv["national_inv"] <= inv["min_bank"]) | (inv["went_on_backorder"] == "Yes")
        self.assertTrue(60 <= risky.sum() <= 70, risky.sum())
        self.assertTrue(180 <= (~risky).sum() <= 190)
        self.assertTrue((inv["national_inv"] == 0).any() and (inv["national_inv"] < 0).any())
        self.assertTrue((inv["national_inv"] > inv["max_stock"]).any())  # aşırı stoklu ürünler

    def test_agent_stock_view(self):
        """Uygulamanın okuduğu stok dosyası inventory + products ile birebir tutarlı olmalı."""
        from agents.data_agent import SAMPLE, inventory

        view = pd.read_csv(DATA / "agent_stock.csv", dtype={"product_id": str})
        self.assertEqual(list(view.columns), ["product_id", "product_name", "current_stock", "min_stock"])
        inv = self.t["inventory"].merge(self.t["products"], on="sku")
        self.assertEqual(list(view["product_id"]), list(inv["sku"]))
        self.assertEqual(list(view["product_name"]), list(inv["product_name"]))
        self.assertEqual(list(view["current_stock"]), list(inv["national_inv"].clip(lower=0)))
        self.assertEqual(list(view["min_stock"]), list(inv["min_bank"]))
        self.assertEqual(SAMPLE, DATA / "agent_stock.csv")  # agent'ın varsayılan stok dosyası
        self.assertEqual(len(inventory(SAMPLE)), 250)  # Arif'in stok okuyucusu dosyayı kabul ediyor

    def test_monthly_split_keeps_window_totals(self):
        row = {"sales_1_month": 60, "sales_3_month": 170, "sales_6_month": 356, "sales_9_month": 538}
        months = build.monthly_sales(row)
        self.assertEqual([sum(months[:w]) for w in build.SALES_WINDOWS], [60, 170, 356, 538])
        # Tutarsız kümülatif (3 ay < 1 ay) negatif satış üretmez.
        broken = build.monthly_sales({"sales_1_month": 50, "sales_3_month": 40, "sales_6_month": 90, "sales_9_month": 90})
        self.assertTrue(all(m >= 0 for m in broken))
        self.assertEqual(sum(broken[:1]), 50)
        self.assertEqual(sum(broken), 90)


RAW = build.RAW


@unittest.skipUnless(RAW.is_file(), "Kaggle ham dosyası yok (newdataset/Back_order_test.csv)")
class TestAgainstRawData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = build.load_raw(RAW).set_index("sku")

    def test_real_values_untouched(self):
        for name, columns in REAL.items():
            table = pd.read_csv(DATA / f"{name}.csv", dtype={"sku": str}).set_index("sku")
            source = self.raw.loc[table.index, columns]
            for column in columns:
                with self.subTest(file=name, column=column):
                    pd.testing.assert_series_equal(table[column], source[column], check_dtype=False,
                                                   check_names=False)

    def test_sales_totals_match_raw(self):
        sales = pd.read_csv(DATA / "sales.csv", dtype={"sku": str}).sort_values(["sku", "date"], ascending=[True, False])
        for sku, group in sales.groupby("sku"):
            months = list(group["quantity_sold"])
            for window in build.SALES_WINDOWS:
                with self.subTest(sku=sku, window=window):
                    self.assertEqual(sum(months[:window]), self.raw.loc[sku, f"sales_{window}_month"])

    def test_script_is_reproducible(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            build.main(["--raw", str(RAW), "--out", folder])
            for name in [*COLUMNS, "agent_stock"]:
                with self.subTest(file=name):
                    self.assertEqual((Path(folder) / f"{name}.csv").read_bytes(), (DATA / f"{name}.csv").read_bytes())


if __name__ == "__main__":
    unittest.main()
