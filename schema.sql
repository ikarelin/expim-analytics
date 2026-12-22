PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT 'шт',
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS marketplaces (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS marketplace_listings (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    external_sku TEXT NOT NULL,
    UNIQUE(marketplace_id, external_sku),
    UNIQUE(product_id, marketplace_id)
);

CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_cost INTEGER NOT NULL CHECK(unit_cost >= 0),
    supplier TEXT NOT NULL DEFAULT '',
    source_event_id TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price INTEGER NOT NULL CHECK(unit_price >= 0),
    external_id TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS sale_expenses (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL UNIQUE REFERENCES sales(id) ON DELETE CASCADE,
    commission INTEGER NOT NULL DEFAULT 0 CHECK(commission >= 0),
    logistics INTEGER NOT NULL DEFAULT 0 CHECK(logistics >= 0),
    advertising INTEGER NOT NULL DEFAULT 0 CHECK(advertising >= 0)
);

CREATE TABLE IF NOT EXISTS fifo_allocations (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_cost INTEGER NOT NULL CHECK(unit_cost >= 0)
);

-- Integration inbox: external events are stored before normalization.
CREATE TABLE IF NOT EXISTS source_events (
    id INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    external_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    source_updated_at TEXT,
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TEXT,
    UNIQUE(marketplace_id, external_id)
);

CREATE TABLE IF NOT EXISTS sync_state (
    id INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    entity_type TEXT NOT NULL,
    cursor_value TEXT,
    last_success_at TEXT,
    UNIQUE(marketplace_id, entity_type)
);

CREATE TABLE IF NOT EXISTS returns (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    date TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    condition TEXT NOT NULL DEFAULT 'resellable',
    restock_receipt_id INTEGER REFERENCES receipts(id)
);

CREATE INDEX IF NOT EXISTS idx_receipts_product_date ON receipts(product_id, date, id);
CREATE INDEX IF NOT EXISTS idx_sales_product_date ON sales(product_id, date, id);
CREATE INDEX IF NOT EXISTS idx_sales_marketplace_date ON sales(marketplace_id, date);
CREATE INDEX IF NOT EXISTS idx_source_events_marketplace_updated ON source_events(marketplace_id, source_updated_at);
CREATE INDEX IF NOT EXISTS idx_fifo_sale ON fifo_allocations(sale_id);
CREATE INDEX IF NOT EXISTS idx_fifo_receipt ON fifo_allocations(receipt_id);
