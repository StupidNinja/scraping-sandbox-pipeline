import sqlite3
import tempfile
import unittest
from pathlib import Path

from pipeline import clean_products, load_products


def product(sku, price=155.62, previous=None):
    return {
        "sku": sku,
        "title": "  Desk   Lamp ",
        "vendor": "Study Store",
        "category": " Lighting ",
        "price": price,
        "compareAtPrice": previous,
        "rating": 4.5,
        "reviewCount": 12,
        "inStock": True,
        "source_url": "https://scrapingsandbox.com/product/1",
    }


class ProductPipelineTest(unittest.TestCase):
    def test_normalizes_prices_and_deduplicates_by_sku(self):
        rows = clean_products([
            product(" SKU-1 ", previous=206.69),
            product("SKU-1", previous=206.69),
            product("SKU-2"),
        ])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["sku"], "SKU-1")
        self.assertEqual(rows[0]["title"], "Desk Lamp")
        self.assertEqual(rows[0]["price_cents"], 15562)
        self.assertEqual(rows[0]["discount_percent"], 25)
        self.assertIsNone(rows[1]["compare_at_price_cents"])
        self.assertIsNone(rows[1]["discount_percent"])

    def test_small_batch_does_not_modify_the_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "products.sqlite3"
            with self.assertRaisesRegex(ValueError, "200"):
                load_products(database, clean_products([product("SKU-1")]))
            self.assertFalse(database.exists())

    def test_replay_updates_prices_without_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "products.sqlite3"
            raw = [product(f"SKU-{index}") for index in range(200)]
            load_products(database, clean_products(raw))
            raw[0]["price"] = 12.34
            load_products(database, clean_products(raw))
            with sqlite3.connect(database) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone(), (200,))
                self.assertEqual(connection.execute(
                    "SELECT price_cents FROM products WHERE sku = ?", ("SKU-0",)
                ).fetchone(), (1234,))
