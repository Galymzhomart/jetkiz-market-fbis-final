-- Jetkiz Market: one shared SQLite database for ERP, process, supply chain, CRM, e-commerce, BI and AI.
-- All data is SYNTHETIC. Re-creating the schema drops old tables (used by generate_data.py).
PRAGMA foreign_keys = OFF;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS deliveries;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS order_status_history;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS promotions;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS purchase_order_items;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS stock_movements;
DROP TABLE IF EXISTS inventory;
DROP TABLE IF EXISTS product_suppliers;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS couriers;
DROP TABLE IF EXISTS customer_addresses;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS zones;
PRAGMA foreign_keys = ON;

CREATE TABLE zones (
    zone_id          INTEGER PRIMARY KEY,
    name             TEXT NOT NULL,
    area_type        TEXT NOT NULL,
    address_difficulty REAL NOT NULL,          -- base probability of an address problem
    delivery_fee_kzt INTEGER NOT NULL,
    center_lat       REAL NOT NULL,
    center_lon       REAL NOT NULL
);

CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    icon        TEXT
);

CREATE TABLE products (
    product_id    INTEGER PRIMARY KEY,
    sku           TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    category_id   INTEGER NOT NULL REFERENCES categories(category_id),
    price_kzt     INTEGER NOT NULL CHECK (price_kzt > 0),
    unit          TEXT NOT NULL,
    reorder_point INTEGER NOT NULL,            -- alert when available <= reorder_point
    safety_stock  INTEGER NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE suppliers (
    supplier_id    INTEGER PRIMARY KEY,
    name           TEXT NOT NULL,
    phone          TEXT NOT NULL,
    lead_time_days INTEGER NOT NULL,
    rating         REAL NOT NULL,              -- 1..5
    tier           TEXT NOT NULL DEFAULT 'main' CHECK (tier IN ('main', 'backup'))
);

CREATE TABLE product_suppliers (
    product_id          INTEGER NOT NULL REFERENCES products(product_id),
    supplier_id         INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    supplier_price_kzt  INTEGER NOT NULL,
    lead_time_days      INTEGER NOT NULL,
    is_preferred        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, supplier_id)
);

CREATE TABLE inventory (
    product_id INTEGER PRIMARY KEY REFERENCES products(product_id),
    on_hand    INTEGER NOT NULL CHECK (on_hand >= 0),
    reserved   INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0)
);

CREATE TABLE users (
    user_id       INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,               -- pbkdf2_hmac sha256, hex
    salt          TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('customer', 'staff', 'manager')),
    customer_id   INTEGER REFERENCES customers(customer_id),
    display_name  TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE customers (
    customer_id        INTEGER PRIMARY KEY,
    full_name          TEXT NOT NULL,
    phone              TEXT NOT NULL UNIQUE,
    created_at         TEXT NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'ru',
    segment            TEXT NOT NULL DEFAULT 'New' CHECK (segment IN ('New', 'Regular', 'VIP', 'At risk'))
);

CREATE TABLE customer_addresses (
    address_id   INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    zone_id      INTEGER NOT NULL REFERENCES zones(zone_id),
    address_type TEXT NOT NULL CHECK (address_type IN ('apartment', 'private_house', 'office')),
    street       TEXT NOT NULL,
    building     TEXT NOT NULL,
    entrance     TEXT,
    floor        TEXT,
    apartment    TEXT,
    landmark     TEXT,
    lat          REAL NOT NULL,
    lon          REAL NOT NULL,
    is_verified  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE promotions (
    promo_id       INTEGER PRIMARY KEY,
    code           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL,
    discount_pct   INTEGER NOT NULL,
    target_segment TEXT NOT NULL,              -- customers of this group get it automatically
    valid_from     TEXT NOT NULL,
    valid_to       TEXT,
    is_active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE couriers (
    courier_id   INTEGER PRIMARY KEY,
    full_name    TEXT NOT NULL,
    phone        TEXT NOT NULL,
    vehicle_type TEXT NOT NULL,
    home_zone_id INTEGER NOT NULL REFERENCES zones(zone_id),
    hired_at     TEXT NOT NULL,
    is_online    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE orders (
    order_id         INTEGER PRIMARY KEY,
    customer_id      INTEGER NOT NULL REFERENCES customers(customer_id),
    address_id       INTEGER NOT NULL REFERENCES customer_addresses(address_id),
    zone_id          INTEGER NOT NULL REFERENCES zones(zone_id),
    channel          TEXT NOT NULL DEFAULT 'web',
    created_at       TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('new', 'paid', 'packing', 'ready', 'out_for_delivery',
                                                     'delivered', 'cancelled')),
    items_total_kzt  INTEGER NOT NULL,
    promo_code       TEXT,
    discount_kzt     INTEGER NOT NULL DEFAULT 0,
    delivery_fee_kzt INTEGER NOT NULL,
    total_kzt        INTEGER NOT NULL,
    payment_method   TEXT NOT NULL CHECK (payment_method IN ('test_card', 'kaspi_sim', 'cash')),
    comment          TEXT
);

CREATE TABLE order_items (
    order_item_id  INTEGER PRIMARY KEY,
    order_id       INTEGER NOT NULL REFERENCES orders(order_id),
    product_id     INTEGER NOT NULL REFERENCES products(product_id),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_kzt INTEGER NOT NULL
);

-- every step of the main business process with its time (new -> paid -> packing -> ready -> out_for_delivery -> delivered)
CREATE TABLE order_status_history (
    history_id INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(order_id),
    status     TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    changed_by TEXT
);

CREATE TABLE payments (
    payment_id  INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(order_id),
    method      TEXT NOT NULL,
    amount_kzt  INTEGER NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('paid', 'pending_cash', 'failed', 'refunded')),
    card_last4  TEXT,                          -- only the last 4 digits of a TEST card; nothing else is stored
    created_at  TEXT NOT NULL,
    test_mode   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE stock_movements (
    movement_id   INTEGER PRIMARY KEY,
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('sale', 'purchase_receipt', 'adjustment', 'return')),
    qty           INTEGER NOT NULL,            -- signed: sale < 0, receipt/return > 0
    ref_type      TEXT,                        -- 'order' | 'purchase_order' | 'count'
    ref_id        INTEGER,
    created_at    TEXT NOT NULL,
    created_by    TEXT
);

CREATE TABLE purchase_orders (
    po_id       INTEGER PRIMARY KEY,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    status      TEXT NOT NULL CHECK (status IN ('draft', 'sent', 'received')),
    created_at  TEXT NOT NULL,
    sent_at     TEXT,
    received_at TEXT,
    expected_at TEXT,
    created_by  TEXT,
    note        TEXT
);

CREATE TABLE purchase_order_items (
    po_item_id    INTEGER PRIMARY KEY,
    po_id         INTEGER NOT NULL REFERENCES purchase_orders(po_id),
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    qty           INTEGER NOT NULL CHECK (qty > 0),
    unit_cost_kzt INTEGER NOT NULL
);

CREATE TABLE deliveries (
    delivery_id      INTEGER PRIMARY KEY,
    order_id         INTEGER NOT NULL UNIQUE REFERENCES orders(order_id),
    courier_id       INTEGER NOT NULL REFERENCES couriers(courier_id),
    assigned_at      TEXT NOT NULL,
    picked_up_at     TEXT,
    delivered_at     TEXT,
    promised_minutes INTEGER NOT NULL,
    delivery_minutes REAL,                     -- order created -> delivered
    is_late          INTEGER,
    delay_reason     TEXT,                     -- none | address_issue | courier_shortage | picking_delay | traffic
    issue_reported   TEXT,
    assigned_by      TEXT
);

CREATE TABLE reviews (
    review_id   INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL UNIQUE REFERENCES orders(order_id),
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment     TEXT,
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_orders_created ON orders(created_at);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_items_order ON order_items(order_id);
CREATE INDEX idx_items_product ON order_items(product_id);
CREATE INDEX idx_moves_product ON stock_movements(product_id, created_at);
CREATE INDEX idx_hist_order ON order_status_history(order_id);
