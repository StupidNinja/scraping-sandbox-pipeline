CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    vendor TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    compare_at_price_cents INTEGER CHECK (compare_at_price_cents >= 0),
    discount_percent INTEGER CHECK (discount_percent BETWEEN 0 AND 100),
    rating REAL NOT NULL CHECK (rating BETWEEN 0 AND 5),
    review_count INTEGER NOT NULL CHECK (review_count >= 0),
    in_stock INTEGER NOT NULL CHECK (in_stock IN (0, 1)),
    source_url TEXT NOT NULL
) STRICT;
