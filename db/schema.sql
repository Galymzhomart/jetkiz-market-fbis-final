-- Jetkiz Delivery: database schema (SQLite)
-- 10 tables. This file must match diagrams/erd.mmd exactly.
-- Timestamps are stored as ISO text 'YYYY-MM-DD HH:MM:SS' (local Almaty time).

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS deliveries;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS courier_shifts;
DROP TABLE IF EXISTS couriers;
DROP TABLE IF EXISTS partners;
DROP TABLE IF EXISTS customer_addresses;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS zones;

-- Delivery zones = districts of Almaty
CREATE TABLE zones (
    zone_id            INTEGER PRIMARY KEY,
    name               TEXT    NOT NULL UNIQUE,
    area_type          TEXT    NOT NULL CHECK (area_type IN ('central', 'mixed', 'private_sector', 'new_residential')),
    address_difficulty REAL    NOT NULL,          -- probability of an address problem (0..1), see assumptions C3
    delivery_fee_kzt   INTEGER NOT NULL,
    center_lat         REAL    NOT NULL,
    center_lon         REAL    NOT NULL
);

CREATE TABLE customers (
    customer_id        INTEGER PRIMARY KEY,
    full_name          TEXT    NOT NULL,
    phone              TEXT    NOT NULL UNIQUE,
    created_at         TEXT    NOT NULL,
    preferred_language TEXT    NOT NULL DEFAULT 'ru' CHECK (preferred_language IN ('ru', 'kk', 'en'))
);

-- One customer can have several saved addresses (home, work)
CREATE TABLE customer_addresses (
    address_id     INTEGER PRIMARY KEY,
    customer_id    INTEGER NOT NULL REFERENCES customers(customer_id),
    zone_id        INTEGER NOT NULL REFERENCES zones(zone_id),
    address_type   TEXT    NOT NULL CHECK (address_type IN ('apartment', 'private_house', 'office')),
    street         TEXT    NOT NULL,
    building       TEXT    NOT NULL,
    entrance       TEXT,               -- подъезд
    floor          TEXT,
    apartment      TEXT,
    landmark       TEXT,               -- ориентир, e.g. "green gate"
    lat            REAL,
    lon            REAL,
    is_verified    INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1))  -- 1 = checked by the system at checkout
);

CREATE TABLE partners (
    partner_id       INTEGER PRIMARY KEY,
    name             TEXT    NOT NULL,
    category         TEXT    NOT NULL CHECK (category IN ('restaurant', 'grocery')),
    zone_id          INTEGER NOT NULL REFERENCES zones(zone_id),
    avg_prep_min     INTEGER NOT NULL,     -- average preparation time in minutes
    commission_rate  REAL    NOT NULL,     -- share of basket paid to Jetkiz
    phone            TEXT    NOT NULL
);

CREATE TABLE couriers (
    courier_id     INTEGER PRIMARY KEY,
    full_name      TEXT    NOT NULL,
    phone          TEXT    NOT NULL UNIQUE,
    vehicle_type   TEXT    NOT NULL CHECK (vehicle_type IN ('foot', 'bike', 'car')),
    home_zone_id   INTEGER NOT NULL REFERENCES zones(zone_id),
    hired_at       TEXT    NOT NULL,
    is_online      INTEGER NOT NULL DEFAULT 0 CHECK (is_online IN (0, 1))   -- on shift right now
);

-- Worked shifts (history) and approved AI shift plans.
-- courier_id is NULL for an open slot from an approved plan (not yet filled by a courier).
CREATE TABLE courier_shifts (
    shift_id     INTEGER PRIMARY KEY,
    courier_id   INTEGER REFERENCES couriers(courier_id),
    zone_id      INTEGER NOT NULL REFERENCES zones(zone_id),
    shift_date   TEXT    NOT NULL,          -- 'YYYY-MM-DD'
    start_hour   INTEGER NOT NULL CHECK (start_hour BETWEEN 0 AND 23),
    end_hour     INTEGER NOT NULL CHECK (end_hour BETWEEN 1 AND 24),
    source       TEXT    NOT NULL CHECK (source IN ('manual', 'ai_plan')),
    status       TEXT    NOT NULL CHECK (status IN ('completed', 'approved')),
    approved_by  TEXT
);

CREATE TABLE orders (
    order_id          INTEGER PRIMARY KEY,
    customer_id       INTEGER NOT NULL REFERENCES customers(customer_id),
    partner_id        INTEGER NOT NULL REFERENCES partners(partner_id),
    address_id        INTEGER NOT NULL REFERENCES customer_addresses(address_id),
    zone_id           INTEGER NOT NULL REFERENCES zones(zone_id),
    channel           TEXT    NOT NULL CHECK (channel IN ('app', 'web', 'phone')),
    payment_method    TEXT    NOT NULL CHECK (payment_method IN ('kaspi', 'card', 'cash')),
    created_at        TEXT    NOT NULL,
    items_total_kzt   INTEGER NOT NULL,
    delivery_fee_kzt  INTEGER NOT NULL,
    status            TEXT    NOT NULL CHECK (status IN ('new', 'assigned', 'accepted', 'picked_up', 'delivered', 'cancelled')),
    cancel_reason     TEXT    CHECK (cancel_reason IN ('long_wait', 'customer_changed_mind', 'partner_closed', 'address_not_found')),
    comment           TEXT
);

CREATE TABLE order_items (
    order_item_id   INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders(order_id),
    item_name       TEXT    NOT NULL,
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_kzt  INTEGER NOT NULL
);

-- One delivery per order (created when a courier is assigned)
CREATE TABLE deliveries (
    delivery_id       INTEGER PRIMARY KEY,
    order_id          INTEGER NOT NULL UNIQUE REFERENCES orders(order_id),
    courier_id        INTEGER NOT NULL REFERENCES couriers(courier_id),
    assigned_at       TEXT    NOT NULL,
    accepted_at       TEXT,
    ready_at          TEXT,                 -- partner finished preparing
    picked_up_at      TEXT,
    delivered_at      TEXT,
    promised_minutes  INTEGER NOT NULL DEFAULT 45,
    delivery_minutes  REAL,                 -- delivered_at - orders.created_at
    is_late           INTEGER CHECK (is_late IN (0, 1)),
    delay_reason      TEXT    CHECK (delay_reason IN ('none', 'address_issue', 'restaurant_delay', 'courier_shortage', 'traffic')),
    issue_reported    TEXT    CHECK (issue_reported IN ('address_issue', 'customer_unreachable', 'other')),
    assigned_by       TEXT    NOT NULL DEFAULT 'dispatcher' CHECK (assigned_by IN ('dispatcher', 'system_recommendation'))
);

CREATE TABLE reviews (
    review_id    INTEGER PRIMARY KEY,
    order_id     INTEGER NOT NULL UNIQUE REFERENCES orders(order_id),
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    rating       INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment      TEXT,
    created_at   TEXT    NOT NULL
);

-- Indexes for dashboard queries
CREATE INDEX idx_orders_created   ON orders(created_at);
CREATE INDEX idx_orders_zone      ON orders(zone_id);
CREATE INDEX idx_orders_customer  ON orders(customer_id);
CREATE INDEX idx_deliv_courier    ON deliveries(courier_id);
CREATE INDEX idx_shifts_date      ON courier_shifts(shift_date);
