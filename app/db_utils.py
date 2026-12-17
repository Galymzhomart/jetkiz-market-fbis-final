"""Business logic of Jetkiz Market (ERP, process, supply chain, CRM, e-commerce, BI).

Everything lives here so it can be tested without the UI (tests/test_market.py).
The Streamlit pages only call these functions. One SQLite database is shared by all parts.
"""
from __future__ import annotations

import math
import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "db", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from reference_data import FREE_DELIVERY_FROM_KZT, PROMISED_MIN, REVIEW_PERIOD_DAYS  # noqa: E402
from security import hash_password, verify_password  # noqa: E402

DEFAULT_DB = ROOT / "db" / "jetkiz_market.db"
PHONE_RE = re.compile(r"^\+7\s?7\d{2}\s?\d{3}\s?\d{2}\s?\d{2}$")
COUNTED = ("paid", "packing", "ready", "out_for_delivery", "delivered")      # orders that bring revenue
PROCESS = ["new", "paid", "packing", "ready", "out_for_delivery", "delivered"]
STATUS_LABEL = {"new": "Order placed", "paid": "Paid", "packing": "Being packed", "ready": "Packed, waiting for courier",
                "out_for_delivery": "Out for delivery", "delivered": "Delivered", "cancelled": "Cancelled"}
TEST_CARDS = {"4242424242424242", "4000056655665556", "5555555555554444"}    # well-known public test numbers
SEGMENTS = ["New", "Regular", "VIP", "At risk"]
AT_RISK_DAYS = 30                 # no order for more than 30 days
VIP_ORDERS, VIP_SPEND_KZT = 20, 150000
REORDER_HORIZON_DAYS = 21
FORECAST_MIN_SHARE = 0.5     # AI forecast below 50% of (28-day average x horizon) is replaced by the average


# ================================================================ connection
def db_path() -> Path:
    """Database file. Tests/cloud can point to another file with the JETKIZ_DB environment variable."""
    return Path(os.environ.get("JETKIZ_DB", DEFAULT_DB))


def ensure_db() -> Path:
    """Create and fill the database with the generator if the file does not exist (needed on the cloud)."""
    path = db_path()
    if not path.exists():
        import generate_data
        generate_data.generate(path)
    return path


def get_conn() -> sqlite3.Connection:
    path = ensure_db()
    con = sqlite3.connect(path, check_same_thread=False, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return date.today().isoformat()


def df(con, sql: str, params: tuple | list = ()) -> pd.DataFrame:
    return pd.read_sql_query(sql, con, params=params)


def _minutes_between(a: str, b: str) -> float:
    fmt = "%Y-%m-%d %H:%M:%S"
    return (datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds() / 60


# ================================================================ users and login
def authenticate(con, username: str, password: str) -> dict | None:
    row = con.execute("SELECT * FROM users WHERE username = ?", ((username or "").strip().lower(),)).fetchone()
    if row is None or not verify_password(password or "", row["password_hash"], row["salt"]):
        return None
    return {"user_id": row["user_id"], "username": row["username"], "role": row["role"],
            "customer_id": row["customer_id"], "display_name": row["display_name"]}


def validate_phone(phone: str) -> bool:
    return bool(PHONE_RE.match((phone or "").strip()))


def register_customer(con, full_name: str, phone: str, username: str, password: str) -> dict:
    """Self-registration of a new customer (role customer). Raises ValueError with a readable message."""
    username = (username or "").strip().lower()
    if not full_name.strip():
        raise ValueError("Name is required.")
    if not validate_phone(phone):
        raise ValueError("Phone must look like +7 7XX XXX XX XX.")
    if len(username) < 3 or not username.isalnum():
        raise ValueError("Username: at least 3 letters or digits.")
    if len(password or "") < 6:
        raise ValueError("Password must have at least 6 characters.")
    if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise ValueError("This username is already taken.")
    if con.execute("SELECT 1 FROM customers WHERE phone = ?", (phone.strip(),)).fetchone():
        raise ValueError("This phone number is already registered.")
    cur = con.execute("INSERT INTO customers (full_name, phone, created_at, segment) VALUES (?,?,?, 'New')",
                      (full_name.strip(), phone.strip(), now_str()))
    cid = cur.lastrowid
    h, salt = hash_password(password)
    con.execute("INSERT INTO users (username, password_hash, salt, role, customer_id, display_name, created_at) "
                "VALUES (?,?,?, 'customer', ?,?,?)", (username, h, salt, cid, full_name.strip(), now_str()))
    con.commit()
    return authenticate(con, username, password)


def users_table(con) -> pd.DataFrame:
    return df(con, """SELECT u.user_id, u.username, u.role, u.display_name, u.customer_id, u.created_at
                      FROM users u ORDER BY CASE u.role WHEN 'manager' THEN 0 WHEN 'staff' THEN 1 ELSE 2 END, u.user_id""")


def create_staff_user(con, username: str, password: str, display_name: str, role: str = "staff") -> None:
    if role not in ("staff", "manager"):
        raise ValueError("Role must be staff or manager.")
    username = username.strip().lower()
    if len(username) < 3 or len(password) < 6 or not display_name.strip():
        raise ValueError("Username (3+), password (6+) and name are required.")
    if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise ValueError("This username is already taken.")
    h, salt = hash_password(password)
    con.execute("INSERT INTO users (username, password_hash, salt, role, customer_id, display_name, created_at) "
                "VALUES (?,?,?,?,NULL,?,?)", (username, h, salt, role, display_name.strip(), now_str()))
    con.commit()


# ================================================================ catalog and stock view
def zones(con) -> pd.DataFrame:
    return df(con, "SELECT * FROM zones ORDER BY zone_id")


def categories(con) -> pd.DataFrame:
    return df(con, "SELECT * FROM categories ORDER BY category_id")


def catalog(con, category_id: int | None = None, search: str = "") -> pd.DataFrame:
    """Active products with the quantity that can be bought now (on_hand - reserved)."""
    sql = """SELECT p.product_id, p.sku, p.name, p.price_kzt, p.unit, p.reorder_point, p.category_id, c.name AS category,
                    c.icon, i.on_hand - i.reserved AS available
             FROM products p JOIN categories c USING(category_id) JOIN inventory i USING(product_id)
             WHERE p.is_active = 1"""
    params: list = []
    if category_id:
        sql += " AND p.category_id = ?"
        params.append(category_id)
    if search.strip():
        sql += " AND p.name LIKE ?"
        params.append(f"%{search.strip()}%")
    return df(con, sql + " ORDER BY c.category_id, p.name", params)


def stock_label(available: int, reorder_point: int) -> tuple[str, str]:
    """Customer-facing stock text and colour: (text, kind) with kind in ok|low|out."""
    if available <= 0:
        return "Out of stock", "out"
    if available <= max(10, math.ceil(reorder_point * 1.25)):
        return f"Only {available} left", "low"
    return "In stock", "ok"


def available_qty(con, product_id: int) -> int:
    r = con.execute("SELECT on_hand - reserved FROM inventory WHERE product_id = ?", (product_id,)).fetchone()
    return int(r[0]) if r else 0


# ================================================================ address validation
def validate_address(addr: dict) -> list[str]:
    """Return a list of error messages. Empty list = address is complete.

    Zone, street and building are always required. Apartment/office: entrance and floor (and flat number for
    apartments). Private house: a landmark (e.g. "green gate"). The map point must be inside Almaly.
    """
    errors = []
    if not addr.get("zone_id"):
        errors.append("Choose the delivery zone.")
    if not (addr.get("street") or "").strip():
        errors.append("Street is required.")
    if not (addr.get("building") or "").strip():
        errors.append("Building / house number is required.")
    atype = addr.get("address_type")
    if atype in ("apartment", "office"):
        if not (addr.get("entrance") or "").strip():
            errors.append("Entrance (подъезд) is required for an apartment building or office.")
        if not (addr.get("floor") or "").strip():
            errors.append("Floor is required for an apartment building or office.")
        if atype == "apartment" and not (addr.get("apartment") or "").strip():
            errors.append("Apartment number is required.")
    elif atype == "private_house":
        if len((addr.get("landmark") or "").strip()) < 3:
            errors.append("Landmark is required for a private house (for example: 'green gate, next to the school').")
    else:
        errors.append("Choose the address type.")
    lat, lon = addr.get("lat"), addr.get("lon")
    if lat is None or lon is None or not (43.0 < float(lat) < 43.5 and 76.6 < float(lon) < 77.2):
        errors.append("The map point must be inside Almaty.")
    return errors


def customer_addresses(con, customer_id: int) -> pd.DataFrame:
    return df(con, """SELECT a.*, z.name AS zone_name, z.delivery_fee_kzt FROM customer_addresses a
                      JOIN zones z USING(zone_id) WHERE a.customer_id = ? ORDER BY a.address_id DESC""", (customer_id,))


def format_address(o) -> str:
    o = dict(o)
    parts = [f"{o['street']} {o['building']}"]
    if o.get("entrance"):
        parts.append(f"entrance {o['entrance']}")
    if o.get("floor"):
        parts.append(f"floor {o['floor']}")
    if o.get("apartment"):
        parts.append(f"apt {o['apartment']}")
    if o.get("landmark"):
        parts.append(f"landmark: {o['landmark']}")
    return ", ".join(parts)


# ================================================================ promotions (CRM)
def customer_promo(con, customer_id: int) -> dict | None:
    """The automatic promo for the customer's group (best active discount), or None."""
    seg = con.execute("SELECT segment FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    if seg is None:
        return None
    today = today_str()
    row = con.execute("""SELECT * FROM promotions WHERE is_active = 1 AND target_segment = ? AND valid_from <= ?
                         AND (valid_to IS NULL OR valid_to >= ?) ORDER BY discount_pct DESC LIMIT 1""",
                      (seg["segment"], today, today)).fetchone()
    return dict(row) if row else None


def promo_usage(con) -> pd.DataFrame:
    return df(con, """SELECT p.code, p.target_segment AS group_name, p.discount_pct, COUNT(o.order_id) AS times_used,
                             COALESCE(SUM(o.discount_kzt), 0) AS discount_given_kzt,
                             COALESCE(SUM(o.total_kzt), 0) AS revenue_kzt
                      FROM promotions p LEFT JOIN orders o ON o.promo_code = p.code AND o.status != 'cancelled'
                      GROUP BY p.promo_id ORDER BY p.promo_id""")


# ================================================================ pricing and test payment
def delivery_fee(con, zone_id: int, items_after_discount: int) -> int:
    fee = con.execute("SELECT delivery_fee_kzt FROM zones WHERE zone_id = ?", (zone_id,)).fetchone()[0]
    return 0 if items_after_discount >= FREE_DELIVERY_FROM_KZT else int(fee)


def quote(con, customer_id: int | None, cart: dict[int, int], zone_id: int | None) -> dict:
    """Cart totals with the automatic group promo and the delivery fee of the zone."""
    items_total = 0
    for pid, qty in cart.items():
        price = con.execute("SELECT price_kzt FROM products WHERE product_id = ?", (pid,)).fetchone()[0]
        items_total += price * qty
    promo = customer_promo(con, customer_id) if customer_id else None
    discount = int(round(items_total * promo["discount_pct"] / 100)) if promo else 0
    fee = delivery_fee(con, zone_id, items_total - discount) if zone_id else 0
    return {"items_total": items_total, "promo": promo, "promo_code": promo["code"] if promo else None,
            "discount": discount, "fee": fee, "total": items_total - discount + fee}


def check_test_card(number: str) -> tuple[bool, str, str | None]:
    """TEST MODE ONLY: accepts only public test card numbers. Returns (ok, message, last4)."""
    digits = re.sub(r"\D", "", number or "")
    if digits in TEST_CARDS:
        return True, "Test payment approved.", digits[-4:]
    return False, "Card declined (TEST MODE). Use the test card 4242 4242 4242 4242.", None


# ================================================================ orders: place, pay, cancel
def place_order(con, customer_id: int, cart: dict[int, int], address: dict | int, payment_method: str,
                card_number: str | None = None, comment: str | None = None, channel: str = "mobile") -> int:
    """Create + pay an order in one transaction (e-commerce checkout). Returns order_id.

    * stock is checked first: nobody can buy more than `on_hand - reserved`;
    * address is validated (or a saved address_id is used);
    * the test card is checked before anything is written (payment mode = TEST, no real money);
    * on payment the stock is written off: stock_movements type=sale, inventory.on_hand decreases;
    * the group promo (e.g. COMEBACK15) is applied and saved in the order.
    """
    cart = {int(p): int(q) for p, q in cart.items() if int(q) > 0}
    if not cart:
        raise ValueError("Your cart is empty.")
    if payment_method not in ("test_card", "kaspi_sim", "cash"):
        raise ValueError("Choose a payment method.")
    last4 = None
    if payment_method == "test_card":
        ok, msg, last4 = check_test_card(card_number or "")
        if not ok:
            raise ValueError(msg)
    # address
    if isinstance(address, dict):
        errors = validate_address(address)
        if errors:
            raise ValueError(" ".join(errors))
        zone_id = int(address["zone_id"])
        address_id = None
    else:
        a = con.execute("SELECT * FROM customer_addresses WHERE address_id = ? AND customer_id = ?",
                        (int(address), customer_id)).fetchone()
        if a is None:
            raise ValueError("Address not found.")
        errors = validate_address(dict(a))
        if errors:
            raise ValueError(" ".join(errors))
        zone_id, address_id = a["zone_id"], a["address_id"]
    try:
        # stock check (inside the transaction)
        problems = []
        for pid, qty in cart.items():
            r = con.execute("""SELECT p.name, i.on_hand - i.reserved AS avail FROM products p
                               JOIN inventory i USING(product_id) WHERE p.product_id = ? AND p.is_active = 1""", (pid,)).fetchone()
            if r is None:
                problems.append(f"Product {pid} does not exist.")
            elif r["avail"] < qty:
                problems.append(f"{r['name']}: only {max(r['avail'], 0)} available (you asked for {qty}).")
        if problems:
            raise ValueError("Not enough stock. " + " ".join(problems))
        if address_id is None:
            cur = con.execute(
                """INSERT INTO customer_addresses (customer_id, zone_id, address_type, street, building, entrance, floor,
                                                   apartment, landmark, lat, lon, is_verified)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                (customer_id, zone_id, address["address_type"], address["street"].strip(), address["building"].strip(),
                 (address.get("entrance") or "").strip() or None, (address.get("floor") or "").strip() or None,
                 (address.get("apartment") or "").strip() or None, (address.get("landmark") or "").strip() or None,
                 float(address["lat"]), float(address["lon"])))
            address_id = cur.lastrowid
        q = quote(con, customer_id, cart, zone_id)
        t = now_str()
        cur = con.execute(
            """INSERT INTO orders (customer_id, address_id, zone_id, channel, created_at, status, items_total_kzt,
                                   promo_code, discount_kzt, delivery_fee_kzt, total_kzt, payment_method, comment)
               VALUES (?,?,?,?,?, 'new', ?,?,?,?,?,?,?)""",
            (customer_id, address_id, zone_id, channel, t, q["items_total"], q["promo_code"], q["discount"], q["fee"],
             q["total"], payment_method, comment))
        oid = cur.lastrowid
        for pid, qty in cart.items():
            price = con.execute("SELECT price_kzt FROM products WHERE product_id = ?", (pid,)).fetchone()[0]
            con.execute("INSERT INTO order_items (order_id, product_id, quantity, unit_price_kzt) VALUES (?,?,?,?)",
                        (oid, pid, qty, price))
            con.execute("UPDATE inventory SET reserved = reserved + ? WHERE product_id = ?", (qty, pid))   # reserve
        _log_status(con, oid, "new", "customer")
        # payment (TEST MODE)
        pay_status = "pending_cash" if payment_method == "cash" else "paid"
        con.execute("""INSERT INTO payments (order_id, method, amount_kzt, status, card_last4, created_at, test_mode)
                       VALUES (?,?,?,?,?,?,1)""", (oid, payment_method, q["total"], pay_status, last4, t))
        _write_off_stock(con, oid)
        con.execute("UPDATE orders SET status = 'paid' WHERE order_id = ?", (oid,))
        _log_status(con, oid, "paid", "customer" if payment_method != "cash" else "customer (cash on delivery)")
        con.commit()
    except Exception:
        con.rollback()
        raise
    refresh_segments(con, customer_id=customer_id)
    return oid


def _log_status(con, order_id: int, status: str, by: str) -> None:
    con.execute("INSERT INTO order_status_history (order_id, status, changed_at, changed_by) VALUES (?,?,?,?)",
                (order_id, status, now_str(), by))


def _write_off_stock(con, order_id: int) -> None:
    """Payment confirmed: release the reservation and write the goods off (movement type = sale)."""
    t = now_str()
    for r in con.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)).fetchall():
        con.execute("UPDATE inventory SET on_hand = on_hand - ?, reserved = reserved - ? WHERE product_id = ?",
                    (r["quantity"], r["quantity"], r["product_id"]))
        con.execute("""INSERT INTO stock_movements (product_id, movement_type, qty, ref_type, ref_id, created_at, created_by)
                       VALUES (?, 'sale', ?, 'order', ?, ?, 'system')""", (r["product_id"], -r["quantity"], order_id, t))


def cancel_order(con, order_id: int, by: str = "staff") -> None:
    """Cancel an order before it leaves the warehouse. Paid stock goes back (movement type = return)."""
    o = con.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if o is None:
        raise ValueError("Order not found.")
    if o["status"] in ("out_for_delivery", "delivered", "cancelled"):
        raise ValueError(f"Order is already '{o['status']}' and cannot be cancelled.")
    t = now_str()
    if o["status"] != "new":
        for r in con.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)).fetchall():
            con.execute("UPDATE inventory SET on_hand = on_hand + ? WHERE product_id = ?", (r["quantity"], r["product_id"]))
            con.execute("""INSERT INTO stock_movements (product_id, movement_type, qty, ref_type, ref_id, created_at, created_by)
                           VALUES (?, 'return', ?, 'order', ?, ?, ?)""", (r["product_id"], r["quantity"], order_id, t, by))
        con.execute("UPDATE payments SET status = 'refunded' WHERE order_id = ? AND status = 'paid'", (order_id,))
    else:
        for r in con.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)).fetchall():
            con.execute("UPDATE inventory SET reserved = reserved - ? WHERE product_id = ?", (r["quantity"], r["product_id"]))
    con.execute("UPDATE orders SET status = 'cancelled' WHERE order_id = ?", (order_id,))
    _log_status(con, order_id, "cancelled", by)
    con.commit()
    cid = con.execute("SELECT customer_id FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0]
    refresh_segments(con, customer_id=cid)


# ================================================================ order process (staff)
def order_details(con, order_id: int) -> dict | None:
    row = con.execute(
        """SELECT o.*, c.full_name AS customer_name, c.phone AS customer_phone, c.segment, z.name AS zone_name,
                  a.address_type, a.street, a.building, a.entrance, a.floor, a.apartment, a.landmark, a.lat, a.lon,
                  d.courier_id, d.assigned_at, d.picked_up_at, d.delivered_at, d.delivery_minutes, d.is_late,
                  d.delay_reason, d.issue_reported, k.full_name AS courier_name, k.phone AS courier_phone,
                  k.vehicle_type
           FROM orders o JOIN customers c ON c.customer_id = o.customer_id JOIN zones z ON z.zone_id = o.zone_id
           JOIN customer_addresses a ON a.address_id = o.address_id
           LEFT JOIN deliveries d ON d.order_id = o.order_id LEFT JOIN couriers k ON k.courier_id = d.courier_id
           WHERE o.order_id = ?""", (order_id,)).fetchone()
    if row is None:
        return None
    out = dict(row)
    out["items"] = order_lines(con, order_id)
    return out


def order_lines(con, order_id: int) -> pd.DataFrame:
    return df(con, """SELECT p.sku, p.name, c.name AS category, oi.quantity, oi.unit_price_kzt,
                             oi.quantity * oi.unit_price_kzt AS line_kzt
                      FROM order_items oi JOIN products p USING(product_id) JOIN categories c USING(category_id)
                      WHERE oi.order_id = ? ORDER BY c.category_id, p.name""", (order_id,))


def order_timeline(con, order_id: int) -> list[tuple[str, str | None]]:
    """Process steps with the time of each step (None = not reached yet). Used for customer tracking."""
    hist = {r["status"]: r["changed_at"] for r in
            con.execute("SELECT status, changed_at FROM order_status_history WHERE order_id = ? ORDER BY history_id", (order_id,))}
    steps = [(STATUS_LABEL[s], hist.get(s)) for s in PROCESS]
    if "cancelled" in hist:
        steps.append((STATUS_LABEL["cancelled"], hist["cancelled"]))
    return steps


def orders_in_status(con, status: str) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, o.status, z.name AS zone, c.full_name AS customer, o.total_kzt,
                             (SELECT SUM(quantity) FROM order_items WHERE order_id = o.order_id) AS units,
                             (SELECT MAX(changed_at) FROM order_status_history h WHERE h.order_id = o.order_id) AS last_change,
                             k.full_name AS courier, d.courier_id, a.is_verified AS address_checked
                      FROM orders o JOIN zones z USING(zone_id) JOIN customers c USING(customer_id)
                      JOIN customer_addresses a ON a.address_id = o.address_id
                      LEFT JOIN deliveries d ON d.order_id = o.order_id LEFT JOIN couriers k ON k.courier_id = d.courier_id
                      WHERE o.status = ? ORDER BY o.created_at""", (status,))


STAFF_NEXT = {"paid": "packing", "packing": "ready"}


def advance_order(con, order_id: int, expected_current: str, by: str = "staff") -> str:
    """Staff moves an order one step: paid -> packing -> ready. Returns the new status."""
    cur = con.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if cur is None:
        raise ValueError("Order not found.")
    if cur["status"] != expected_current:
        raise ValueError(f"Order #{order_id} is '{cur['status']}', not '{expected_current}'.")
    if expected_current not in STAFF_NEXT:
        raise ValueError(f"Status '{expected_current}' cannot be advanced by warehouse staff.")
    new = STAFF_NEXT[expected_current]
    con.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new, order_id))
    _log_status(con, order_id, new, by)
    con.commit()
    return new


# ================================================================ couriers and delivery
def couriers(con) -> pd.DataFrame:
    return df(con, """SELECT c.*, z.name AS zone_name FROM couriers c JOIN zones z ON z.zone_id = c.home_zone_id
                      ORDER BY c.courier_id""")


def courier_candidates(con, order_id: int) -> pd.DataFrame:
    """Online couriers without an active delivery, ranked: same zone first, fewest deliveries today."""
    zone_id = con.execute("SELECT zone_id FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0]
    cand = df(con, """
        SELECT c.courier_id, c.full_name, c.vehicle_type, c.home_zone_id, z.name AS zone,
               (SELECT COUNT(*) FROM deliveries d WHERE d.courier_id = c.courier_id
                    AND substr(d.assigned_at, 1, 10) = ?) AS orders_today,
               (SELECT COUNT(*) FROM deliveries d JOIN orders o ON o.order_id = d.order_id
                    WHERE d.courier_id = c.courier_id AND o.status IN ('ready', 'out_for_delivery')) AS active_orders
        FROM couriers c JOIN zones z ON z.zone_id = c.home_zone_id WHERE c.is_online = 1""", (today_str(),))
    cand = cand[cand["active_orders"] == 0].copy()
    cand["same_zone"] = (cand["home_zone_id"] == zone_id).astype(int)
    return cand.sort_values(["same_zone", "orders_today", "courier_id"], ascending=[False, True, True]).reset_index(drop=True)


def recommend_courier(con, order_id: int) -> dict | None:
    cand = courier_candidates(con, order_id)
    if cand.empty:
        return None
    best = cand.iloc[0].to_dict()
    best["reason"] = (("same zone" if best["same_zone"] else "nearest free courier (nobody free in this zone)")
                      + f", {best['orders_today']} orders today")
    return best


def assign_courier(con, order_id: int, courier_id: int, by: str = "system_recommendation") -> None:
    """Order must be 'ready' (packed). The courier is assigned; the order leaves when the courier picks it up."""
    st = con.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if st is None or st[0] != "ready":
        raise ValueError(f"Order {order_id} must be 'ready' (packed) before a courier is assigned.")
    if con.execute("SELECT 1 FROM deliveries WHERE order_id = ?", (order_id,)).fetchone():
        raise ValueError("A courier is already assigned.")
    con.execute("INSERT INTO deliveries (order_id, courier_id, assigned_at, promised_minutes, assigned_by) VALUES (?,?,?,?,?)",
                (order_id, courier_id, now_str(), PROMISED_MIN, by))
    con.commit()


def courier_orders(con, courier_id: int) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.status, o.created_at, z.name AS zone, c.full_name AS customer,
                             c.phone AS customer_phone, d.issue_reported
                      FROM deliveries d JOIN orders o ON o.order_id = d.order_id JOIN zones z ON z.zone_id = o.zone_id
                      JOIN customers c ON c.customer_id = o.customer_id
                      WHERE d.courier_id = ? AND o.status IN ('ready', 'out_for_delivery') ORDER BY o.created_at""",
              (courier_id,))


def courier_pick_up(con, order_id: int, by: str = "courier") -> None:
    st = con.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if st is None or st[0] != "ready":
        raise ValueError("Order is not ready for pick-up.")
    if not con.execute("SELECT 1 FROM deliveries WHERE order_id = ?", (order_id,)).fetchone():
        raise ValueError("Assign a courier first.")
    con.execute("UPDATE deliveries SET picked_up_at = ? WHERE order_id = ?", (now_str(), order_id))
    con.execute("UPDATE orders SET status = 'out_for_delivery' WHERE order_id = ?", (order_id,))
    _log_status(con, order_id, "out_for_delivery", by)
    con.commit()


def courier_deliver(con, order_id: int, by: str = "courier") -> None:
    o = order_details(con, order_id)
    if o is None or o["status"] != "out_for_delivery":
        raise ValueError("Order is not out for delivery.")
    t = now_str()
    minutes = _minutes_between(o["created_at"], t)
    late = int(minutes > PROMISED_MIN)
    reason = "none"
    if late:
        if o.get("issue_reported") == "address_issue":
            reason = "address_issue"
        else:
            hist = {r["status"]: r["changed_at"] for r in
                    con.execute("SELECT status, changed_at FROM order_status_history WHERE order_id = ?", (order_id,))}
            if "ready" in hist and _minutes_between(o["created_at"], hist["ready"]) > 25:
                reason = "picking_delay"
            elif _minutes_between(hist.get("ready", o["assigned_at"]), o["assigned_at"]) > 8:
                reason = "courier_shortage"
            else:
                reason = "traffic"
    con.execute("UPDATE deliveries SET delivered_at = ?, delivery_minutes = ?, is_late = ?, delay_reason = ? WHERE order_id = ?",
                (t, round(minutes, 1), late, reason, order_id))
    con.execute("UPDATE orders SET status = 'delivered' WHERE order_id = ?", (order_id,))
    con.execute("UPDATE payments SET status = 'paid' WHERE order_id = ? AND status = 'pending_cash'", (order_id,))
    _log_status(con, order_id, "delivered", by)
    con.commit()
    refresh_segments(con, customer_id=o["customer_id"])


def report_issue(con, order_id: int, issue: str) -> None:
    if issue not in ("address_issue", "customer_unreachable", "other"):
        raise ValueError("Unknown issue type")
    con.execute("UPDATE deliveries SET issue_reported = ? WHERE order_id = ?", (issue, order_id))
    con.commit()


# ================================================================ customers: orders and reviews
def customer_orders(con, customer_id: int, limit: int = 15) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, o.status, o.total_kzt, o.promo_code,
                             (SELECT SUM(quantity) FROM order_items WHERE order_id = o.order_id) AS units
                      FROM orders o WHERE o.customer_id = ? ORDER BY o.order_id DESC LIMIT ?""", (customer_id, limit))


def reviewable_orders(con, customer_id: int) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, o.total_kzt FROM orders o
                      LEFT JOIN reviews r ON r.order_id = o.order_id
                      WHERE o.customer_id = ? AND o.status = 'delivered' AND r.review_id IS NULL
                      ORDER BY o.order_id DESC LIMIT 10""", (customer_id,))


def add_review(con, order_id: int, rating: int, comment: str | None) -> int:
    if not 1 <= int(rating) <= 5:
        raise ValueError("Rating must be 1-5")
    row = con.execute("SELECT customer_id, status FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if row is None or row["status"] != "delivered":
        raise ValueError("Only delivered orders can be reviewed")
    cur = con.execute("INSERT INTO reviews (order_id, customer_id, rating, comment, created_at) VALUES (?,?,?,?,?)",
                      (order_id, row["customer_id"], int(rating), (comment or "").strip() or None, now_str()))
    con.commit()
    return cur.lastrowid


# ================================================================ CRM: customer groups
def segment_for(n_orders: int, spend: float, days_since_last: int | None) -> str:
    """Simple, explainable rules (RFM-light):
    At risk = last order more than 30 days ago | VIP = 20+ orders or 150 000+ KZT | Regular = 2+ orders | New = 0-1 orders."""
    if n_orders == 0:
        return "New"
    if days_since_last is not None and days_since_last > AT_RISK_DAYS:
        return "At risk"
    if n_orders >= VIP_ORDERS or spend >= VIP_SPEND_KZT:
        return "VIP"
    if n_orders >= 2:
        return "Regular"
    return "New"


def refresh_segments(con, customer_id: int | None = None, today: date | None = None) -> int:
    """Recompute customer groups from order history (one customer or all). Returns number of changed customers."""
    today = today or date.today()
    sql = """SELECT c.customer_id, c.segment, COUNT(o.order_id) AS n, COALESCE(SUM(o.total_kzt), 0) AS spend,
                    MAX(substr(o.created_at, 1, 10)) AS last_day
             FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id AND o.status != 'cancelled'"""
    params: list = []
    if customer_id:
        sql += " WHERE c.customer_id = ?"
        params.append(customer_id)
    changed = 0
    for r in con.execute(sql + " GROUP BY c.customer_id", params).fetchall():
        days = (today - date.fromisoformat(r["last_day"])).days if r["last_day"] else None
        seg = segment_for(r["n"], r["spend"], days)
        if seg != r["segment"]:
            con.execute("UPDATE customers SET segment = ? WHERE customer_id = ?", (seg, r["customer_id"]))
            changed += 1
    con.commit()
    return changed


def crm_table(con, segment: str | None = None, search: str = "") -> pd.DataFrame:
    sql = """SELECT c.customer_id, c.full_name, c.phone, c.segment, COUNT(o.order_id) AS orders,
                    COALESCE(SUM(o.total_kzt), 0) AS spent_kzt, MAX(substr(o.created_at, 1, 10)) AS last_order
             FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id AND o.status != 'cancelled' WHERE 1=1"""
    params: list = []
    if segment and segment != "All":
        sql += " AND c.segment = ?"
        params.append(segment)
    if search.strip():
        sql += " AND (c.full_name LIKE ? OR c.phone LIKE ?)"
        params += [f"%{search.strip()}%"] * 2
    return df(con, sql + " GROUP BY c.customer_id ORDER BY spent_kzt DESC", params)


def segment_summary(con) -> pd.DataFrame:
    return df(con, """SELECT c.segment, COUNT(DISTINCT c.customer_id) AS customers, COUNT(o.order_id) AS orders,
                             COALESCE(SUM(o.total_kzt), 0) AS revenue_kzt
                      FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id AND o.status != 'cancelled'
                      GROUP BY c.segment""")


def customer_profile(con, customer_id: int) -> dict | None:
    c = con.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    if c is None:
        return None
    out = dict(c)
    out["orders"] = df(con, """SELECT order_id, created_at, status, items_total_kzt, discount_kzt, promo_code, total_kzt,
                                      payment_method FROM orders WHERE customer_id = ? ORDER BY order_id DESC""", (customer_id,))
    out["reviews"] = df(con, "SELECT order_id, rating, comment, created_at FROM reviews WHERE customer_id = ? ORDER BY review_id DESC", (customer_id,))
    ok = out["orders"][out["orders"]["status"] != "cancelled"]
    out["n_orders"] = len(ok)
    out["spent_kzt"] = int(ok["total_kzt"].sum()) if len(ok) else 0
    out["avg_rating"] = float(out["reviews"]["rating"].mean()) if len(out["reviews"]) else None
    out["promo"] = customer_promo(con, customer_id)
    return out


# ================================================================ supply chain
def inventory_table(con) -> pd.DataFrame:
    """Stock per product with on-order quantity (open purchase orders) and the low-stock flag."""
    return df(con, """
        SELECT p.product_id, p.sku, p.name, c.name AS category, p.price_kzt, i.on_hand, i.reserved,
               i.on_hand - i.reserved AS available, p.reorder_point, p.safety_stock,
               COALESCE((SELECT SUM(poi.qty) FROM purchase_order_items poi JOIN purchase_orders po USING(po_id)
                         WHERE poi.product_id = p.product_id AND po.status IN ('draft', 'sent')), 0) AS on_order,
               CASE WHEN i.on_hand - i.reserved <= p.reorder_point THEN 1 ELSE 0 END AS low_stock
        FROM products p JOIN inventory i USING(product_id) JOIN categories c USING(category_id)
        WHERE p.is_active = 1 ORDER BY low_stock DESC, (i.on_hand - i.reserved) - p.reorder_point, p.name""")


def low_stock(con) -> pd.DataFrame:
    """Low-stock alert: available (on_hand - reserved) <= reorder_point."""
    t = inventory_table(con)
    return t[t["low_stock"] == 1].reset_index(drop=True)


def low_stock_count(con) -> int:
    return int(con.execute("""SELECT COUNT(*) FROM products p JOIN inventory i USING(product_id)
                              WHERE p.is_active = 1 AND i.on_hand - i.reserved <= p.reorder_point""").fetchone()[0])


def suppliers_table(con) -> pd.DataFrame:
    return df(con, """SELECT s.supplier_id, s.name, s.tier, s.phone, s.lead_time_days, s.rating,
                             COUNT(ps.product_id) AS products,
                             COALESCE(GROUP_CONCAT(CASE WHEN ps.is_preferred = 1 THEN p.name END, ', '), '') AS preferred_for
                      FROM suppliers s LEFT JOIN product_suppliers ps ON ps.supplier_id = s.supplier_id
                      LEFT JOIN products p ON p.product_id = ps.product_id
                      GROUP BY s.supplier_id ORDER BY s.tier, s.lead_time_days, s.name""")


def supplier_options(con, product_id: int) -> pd.DataFrame:
    return df(con, """SELECT s.supplier_id, s.name, ps.supplier_price_kzt, ps.lead_time_days, s.rating, ps.is_preferred
                      FROM product_suppliers ps JOIN suppliers s USING(supplier_id) WHERE ps.product_id = ?
                      ORDER BY ps.is_preferred DESC, ps.lead_time_days, ps.supplier_price_kzt""", (product_id,))


def recent_daily_demand(con, days: int = 28) -> dict[int, float]:
    """Fallback demand (units per day) = average sales of the last `days` days. The AI forecast replaces it."""
    # window ends at the last day with sales (not at the calendar date), so old data never gives zero demand
    last = con.execute("SELECT MAX(substr(created_at, 1, 10)) FROM stock_movements WHERE movement_type = 'sale'").fetchone()[0]
    end = min(date.today(), date.fromisoformat(last)) if last else date.today()
    since = (end - timedelta(days=days - 1)).isoformat()
    rows = con.execute("""SELECT product_id, -SUM(qty) FROM stock_movements WHERE movement_type = 'sale'
                          AND substr(created_at, 1, 10) >= ? GROUP BY product_id""", (since,)).fetchall()
    return {r[0]: (r[1] or 0) / days for r in rows}


def reorder_suggestions(con, forecast: dict[int, list[float]] | None = None, review_days: int = REVIEW_PERIOD_DAYS,
                        product_ids: list[int] | None = None) -> pd.DataFrame:
    """Reorder suggestion per low-stock product.

    quantity = forecast demand over (lead time + review period) days + safety stock - available - already on order.
    `forecast` = {product_id: [units for day 0, day 1, ...]} from the AI model; without it the last 28 days average is used.
    Supplier = the preferred one (fallback: shortest lead time, then lowest price).
    """
    inv = inventory_table(con)
    if product_ids is None:
        inv = inv[(inv["available"] + inv["on_order"]) <= inv["reorder_point"]]
    else:
        inv = inv[inv["product_id"].isin(product_ids)]
    recent = recent_daily_demand(con)
    rows = []
    for r in inv.itertuples():
        opts = supplier_options(con, r.product_id)
        if opts.empty:
            continue
        best = opts.sort_values(["is_preferred", "lead_time_days", "supplier_price_kzt"], ascending=[False, True, True]).iloc[0]
        horizon = int(best["lead_time_days"]) + review_days
        avg28 = recent.get(r.product_id, 0.0) * horizon
        if forecast is not None and r.product_id in forecast:
            demand = float(sum(forecast[r.product_id][:horizon]))
            source = "AI forecast"
            if demand < FORECAST_MIN_SHARE * avg28:      # safety net: the AI looks far too low -> use the recent average
                demand, source = avg28, "last 28 days average"
        else:
            demand = avg28
            source = "last 28 days average"
        qty = max(0, math.ceil(demand + r.safety_stock - r.available - r.on_order))
        rows.append({"product_id": r.product_id, "name": r.name, "category": r.category, "available": r.available,
                     "on_order": r.on_order, "reorder_point": r.reorder_point, "safety_stock": r.safety_stock,
                     "horizon_days": horizon, "expected_demand": round(demand, 1), "suggested_qty": qty,
                     "supplier_id": int(best["supplier_id"]), "supplier": best["name"],
                     "lead_time_days": int(best["lead_time_days"]), "unit_cost_kzt": int(best["supplier_price_kzt"]),
                     "supplier_reason": "preferred supplier" if best["is_preferred"] else "shortest lead time",
                     "forecast_source": source, "est_cost_kzt": qty * int(best["supplier_price_kzt"])})
    return pd.DataFrame(rows)


def create_purchase_order(con, supplier_id: int, items: list[tuple[int, int, int]], by: str, note: str | None = None) -> int:
    """New purchase order with status draft. items = [(product_id, qty, unit_cost_kzt)]."""
    items = [(int(p), int(q), int(c)) for p, q, c in items if int(q) > 0]
    if not items:
        raise ValueError("A purchase order needs at least one item with quantity > 0.")
    lead = con.execute("SELECT lead_time_days FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone()[0]
    cur = con.execute("INSERT INTO purchase_orders (supplier_id, status, created_at, expected_at, created_by, note) "
                      "VALUES (?, 'draft', ?, ?, ?, ?)",
                      (supplier_id, now_str(), (datetime.now() + timedelta(days=lead)).strftime("%Y-%m-%d"), by, note))
    po = cur.lastrowid
    con.executemany("INSERT INTO purchase_order_items (po_id, product_id, qty, unit_cost_kzt) VALUES (?,?,?,?)",
                    [(po, p, q, c) for p, q, c in items])
    con.commit()
    return po


def mark_po_sent(con, po_id: int) -> None:
    st = con.execute("SELECT status FROM purchase_orders WHERE po_id = ?", (po_id,)).fetchone()
    if st is None or st[0] != "draft":
        raise ValueError("Only a draft purchase order can be sent.")
    con.execute("UPDATE purchase_orders SET status = 'sent', sent_at = ? WHERE po_id = ?", (now_str(), po_id))
    con.commit()


def receive_po(con, po_id: int, by: str) -> int:
    """Goods arrived: stock grows (movement type = purchase_receipt) and the PO becomes 'received'."""
    st = con.execute("SELECT status FROM purchase_orders WHERE po_id = ?", (po_id,)).fetchone()
    if st is None or st[0] != "sent":
        raise ValueError("Only a purchase order with status 'sent' can be received.")
    t = now_str()
    n = 0
    for r in con.execute("SELECT product_id, qty FROM purchase_order_items WHERE po_id = ?", (po_id,)).fetchall():
        con.execute("UPDATE inventory SET on_hand = on_hand + ? WHERE product_id = ?", (r["qty"], r["product_id"]))
        con.execute("""INSERT INTO stock_movements (product_id, movement_type, qty, ref_type, ref_id, created_at, created_by)
                       VALUES (?, 'purchase_receipt', ?, 'purchase_order', ?, ?, ?)""", (r["product_id"], r["qty"], po_id, t, by))
        n += r["qty"]
    con.execute("UPDATE purchase_orders SET status = 'received', received_at = ? WHERE po_id = ?", (t, po_id))
    con.commit()
    return n


def purchase_orders(con, status: str | None = None) -> pd.DataFrame:
    sql = """SELECT po.po_id, po.status, s.name AS supplier, po.created_at, po.sent_at, po.received_at, po.expected_at,
                    COUNT(poi.po_item_id) AS lines, COALESCE(SUM(poi.qty), 0) AS units,
                    COALESCE(SUM(poi.qty * poi.unit_cost_kzt), 0) AS cost_kzt, po.created_by
             FROM purchase_orders po JOIN suppliers s USING(supplier_id) LEFT JOIN purchase_order_items poi USING(po_id)"""
    params: list = []
    if status:
        sql += " WHERE po.status = ?"
        params.append(status)
    return df(con, sql + " GROUP BY po.po_id ORDER BY po.po_id DESC", params)


def po_items(con, po_id: int) -> pd.DataFrame:
    return df(con, """SELECT p.name, poi.qty, poi.unit_cost_kzt, poi.qty * poi.unit_cost_kzt AS line_cost_kzt
                      FROM purchase_order_items poi JOIN products p USING(product_id) WHERE poi.po_id = ?""", (po_id,))


def stock_movements(con, product_id: int | None = None, limit: int = 30) -> pd.DataFrame:
    sql = """SELECT m.created_at, p.name AS product, m.movement_type, m.qty, m.ref_type, m.ref_id, m.created_by
             FROM stock_movements m JOIN products p USING(product_id)"""
    params: list = []
    if product_id:
        sql += " WHERE m.product_id = ?"
        params.append(product_id)
    return df(con, sql + " ORDER BY m.movement_id DESC LIMIT ?", params + [limit])


# ================================================================ KPIs (dashboard)
def _revenue_where() -> str:
    return "o.status IN ('paid','packing','ready','out_for_delivery','delivered')"


def compute_kpis(con, start: str, end: str) -> dict:
    """The 4 dashboard numbers for the period [start, end] (dates, inclusive) + helpers. Formulas: see README."""
    w = "substr(o.created_at,1,10) BETWEEN ? AND ?"
    row = con.execute(f"""
        SELECT COUNT(*) AS orders,
               COALESCE(SUM(CASE WHEN {_revenue_where()} THEN o.total_kzt ELSE 0 END), 0) AS revenue_kzt,
               SUM(o.status = 'delivered') AS delivered,
               SUM(o.status = 'cancelled') AS cancelled,
               AVG(CASE WHEN o.status = 'delivered' THEN d.delivery_minutes END) AS avg_delivery_min,
               AVG(CASE WHEN o.status = 'delivered' THEN 1 - d.is_late END) AS on_time_rate
        FROM orders o LEFT JOIN deliveries d ON d.order_id = o.order_id WHERE {w}""", (start, end)).fetchone()
    k = dict(row)
    k["orders"] = k["orders"] or 0
    k["delivered"] = k["delivered"] or 0
    k["cancelled"] = k["cancelled"] or 0
    rep = con.execute(f"""SELECT AVG(n >= 2), COUNT(*) FROM (SELECT o.customer_id, COUNT(*) AS n FROM orders o
                          WHERE {_revenue_where()} AND {w} GROUP BY o.customer_id)""", (start, end)).fetchone()
    k["repeat_customer_rate"] = rep[0]
    k["active_customers"] = rep[1]
    k["low_stock_items"] = low_stock_count(con)
    k["avg_order_value"] = k["revenue_kzt"] / max(1, k["orders"] - k["cancelled"])
    k["avg_rating"] = con.execute(f"""SELECT AVG(r.rating) FROM reviews r JOIN orders o ON o.order_id = r.order_id
                                      WHERE {w}""", (start, end)).fetchone()[0]
    return k


def promo_uses_between(con, start: str, end: str) -> int:
    return con.execute("""SELECT COUNT(*) FROM orders WHERE promo_code IS NOT NULL AND status != 'cancelled'
                          AND substr(created_at,1,10) BETWEEN ? AND ?""", (start, end)).fetchone()[0]


def repeat_rate_by_segment(con, start: str, end: str) -> pd.DataFrame:
    return df(con, f"""SELECT segment, COUNT(*) AS customers, ROUND(100.0 * AVG(n >= 2), 1) AS repeat_pct
                      FROM (SELECT c.segment, o.customer_id, COUNT(*) AS n FROM orders o JOIN customers c USING(customer_id)
                            WHERE {_revenue_where()} AND substr(o.created_at,1,10) BETWEEN ? AND ?
                            GROUP BY o.customer_id) GROUP BY segment""", (start, end))


def chart_data(con, start: str, end: str) -> dict[str, pd.DataFrame]:
    w = f"{_revenue_where()} AND substr(o.created_at,1,10) BETWEEN ? AND ?"
    p = (start, end)
    return {
        "daily": df(con, f"""SELECT substr(o.created_at,1,10) AS day, COUNT(*) AS orders, SUM(o.total_kzt) AS revenue_kzt
                             FROM orders o WHERE {w} GROUP BY day ORDER BY day""", p),
        "top_products": df(con, f"""SELECT pr.name, SUM(oi.quantity) AS units, SUM(oi.quantity * oi.unit_price_kzt) AS revenue_kzt
                                    FROM order_items oi JOIN orders o USING(order_id) JOIN products pr USING(product_id)
                                    WHERE {w} GROUP BY pr.product_id ORDER BY units DESC LIMIT 10""", p),
        "by_category": df(con, f"""SELECT c.name AS category, SUM(oi.quantity * oi.unit_price_kzt) AS revenue_kzt
                                   FROM order_items oi JOIN orders o USING(order_id) JOIN products pr USING(product_id)
                                   JOIN categories c USING(category_id) WHERE {w} GROUP BY c.name ORDER BY revenue_kzt DESC""", p),
    }


def data_date_range(con) -> tuple[str, str]:
    r = con.execute("SELECT MIN(substr(created_at,1,10)), MAX(substr(created_at,1,10)) FROM orders").fetchone()
    return r[0], r[1]
