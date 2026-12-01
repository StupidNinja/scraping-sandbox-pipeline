import argparse
import asyncio
import json
import logging
import sqlite3
from collections import deque
from contextlib import closing
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from playwright.async_api import async_playwright

SITE = "https://scrapingsandbox.com"
CATALOG = f"{SITE}/infinite-scroll"
CARD = 'a.product-card[href^="/product/"]'
MIN_PRODUCTS = 200
DEFAULT_LIMIT = 240
ROOT = Path(__file__).resolve().parent
DEFAULT_DATABASE = ROOT / "data" / "products.sqlite3"
LOGGER = logging.getLogger(__name__)


async def collect_links(page, limit):
    response = await page.goto(CATALOG, wait_until="domcontentloaded")
    if response is None or not response.ok:
        raise RuntimeError(f"Catalog request failed: {response.status if response else 'no response'}")
    cards = page.locator(CARD)
    await cards.first.wait_for()
    while (count := await cards.count()) < limit:
        await cards.last.scroll_into_view_if_needed()
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_function(
            "([selector, count]) => document.querySelectorAll(selector).length > count",
            arg=[CARD, count],
            timeout=20_000,
        )
    links = await cards.evaluate_all("(cards) => cards.map((card) => card.href)")
    links = list(dict.fromkeys(links))
    if len(links) < limit:
        raise RuntimeError(f"Expected {limit} distinct product links, found {len(links)}")
    LOGGER.info("Found %d product links", len(links))
    return links[:limit]


async def load_document_only(route):
    if route.request.resource_type == "document":
        await route.continue_()
    else:
        await route.abort()


async def read_details(context, pending):
    page = await context.new_page()
    await page.route("**/*", load_document_only)
    products = []
    try:
        while pending:
            url = pending.popleft()
            response = await page.goto(url, wait_until="domcontentloaded")
            if response is None or not response.ok:
                raise RuntimeError(f"Product request failed for {url}: {response.status if response else 'no response'}")
            product = json.loads(await page.locator("pre").inner_text(timeout=15_000))
            product["source_url"] = url
            products.append(product)
    finally:
        await page.close()
    return products


async def scrape_products(limit=DEFAULT_LIMIT):
    if not MIN_PRODUCTS <= limit <= 500:
        raise ValueError(f"Limit must be between {MIN_PRODUCTS} and 500")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            context = await browser.new_context()
            catalog = await context.new_page()
            pending = deque(await collect_links(catalog, limit))
            await catalog.close()
            async with asyncio.TaskGroup() as group:
                workers = [group.create_task(read_details(context, pending)) for _ in range(3)]
            products = [product for worker in workers for product in worker.result()]
        finally:
            await browser.close()
    LOGGER.info("Scraped %d product cards", len(products))
    return products


def normalized_text(value):
    if not isinstance(value, str) or not (text := " ".join(value.split())):
        raise ValueError("Expected nonempty text")
    return text


def cents(value):
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError("Expected a nonnegative price")
    return int((100 * amount).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def clean_products(products):
    unique = {}
    for product in products:
        try:
            sku = normalized_text(product["sku"])
            price = cents(product["price"])
            comparison = product.get("compareAtPrice")
            previous = None if comparison is None else cents(comparison)
            discount = None
            if previous is not None and previous > price:
                percent = Decimal(100 * (previous - price)) / previous
                discount = int(percent.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            rating = float(product["rating"])
            reviews = Decimal(str(product["reviewCount"]))
            in_stock = product["inStock"]
            if not (0 <= rating <= 5 and reviews.is_finite() and reviews >= 0
                    and reviews == int(reviews) and isinstance(in_stock, bool)):
                raise ValueError("Invalid rating, review count, or stock status")
            unique[sku] = {
                "sku": sku,
                "title": normalized_text(product["title"]),
                "vendor": normalized_text(product["vendor"]),
                "category": normalized_text(product["category"]),
                "price_cents": price,
                "compare_at_price_cents": previous,
                "discount_percent": discount,
                "rating": rating,
                "review_count": int(reviews),
                "in_stock": int(in_stock),
                "source_url": normalized_text(product["source_url"]),
            }
        except (KeyError, ValueError, TypeError, InvalidOperation) as error:
            LOGGER.warning("Dropped a malformed product: %s", error)
    LOGGER.info("Cleaned %d records into %d unique products", len(products), len(unique))
    return [unique[sku] for sku in sorted(unique)]


def load_products(database, products):
    if len({product["sku"] for product in products}) < MIN_PRODUCTS:
        raise ValueError(f"At least {MIN_PRODUCTS} unique products are required before loading")
    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=30)) as connection, connection:
        connection.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
        connection.executemany("""
            INSERT INTO products (
                sku, title, vendor, category, price_cents, compare_at_price_cents,
                discount_percent, rating, review_count, in_stock, source_url
            ) VALUES (
                :sku, :title, :vendor, :category, :price_cents, :compare_at_price_cents,
                :discount_percent, :rating, :review_count, :in_stock, :source_url
            )
            ON CONFLICT(sku) DO UPDATE SET
                title = excluded.title,
                vendor = excluded.vendor,
                category = excluded.category,
                price_cents = excluded.price_cents,
                compare_at_price_cents = excluded.compare_at_price_cents,
                discount_percent = excluded.discount_percent,
                rating = excluded.rating,
                review_count = excluded.review_count,
                in_stock = excluded.in_stock,
                source_url = excluded.source_url
        """, products)
        count, = connection.execute("SELECT COUNT(*) FROM products").fetchone()
    LOGGER.info("Loaded %d records into %s. Database now contains %d products", len(products), database, count)
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect the Scraping Sandbox catalog into SQLite.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_products(args.database, clean_products(asyncio.run(scrape_products(args.limit))))
