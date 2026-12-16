"""Database helper functions for the Jetkiz Delivery prototype.

All business logic of the prototype lives here, so it can be tested without the UI
(see tests/test_db_utils.py). The Streamlit pages only call these functions.
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "db"))
from reference_data import MENUS, ORDERS_PER_COURIER_HOUR, PARTNERS, PROMISED_MIN  # noqa: E402

DEFAULT_DB = ROOT / "db" / "jetkiz.db"
ACTIVE_STATUSES = ("new", "assigned", "accepted", "picked_up")
PHONE_RE = re.compile(r"^\+7\s?7\d{2}\s?\d{3}\s?\d{2}\s?\d{2}$")


# ---------------------------------------------------------------- connection
def db_path() -> Path:
    """Database file. Tests can point to a copy with the JETKIZ_DB environment variable."""
    return Path(os.environ.get("JETKIZ_DB", DEFAULT_DB))


def get_conn() -> sqlite3.Connection:
    con = sqlite3.connect(db_path(), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def df(con: sqlite3.Connection, sql: str, params: tuple | list = ()) -> pd.DataFrame:
    return pd.read_sql_query(sql, con, params=params)


def _minutes_between(a: str, b: str) -> float:
    fmt = "%Y-%m-%d %H:%M:%S"
    return (datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds() / 60


# ---------------------------------------------------------------- reference lists
def zones(con) -> pd.DataFrame:
    return df(con, "SELECT * FROM zones ORDER BY zone_id")


def partners(con) -> pd.DataFrame:
    return df(con, "SELECT p.*, z.name AS zone_name FROM partners p JOIN zones z USING(zone_id) ORDER BY p.name")


def partner_menu(con, partner_id: int) -> list[tuple[str, int]]:
    """Menu of a partner: (item name, price in KZT)."""
    name = con.execute("SELECT name FROM partners WHERE partner_id = ?", (partner_id,)).fetchone()["name"]
    cuisine = next(p[2] for p in PARTNERS if p[0] == name)
    return MENUS[cuisine]


def couriers(con) -> pd.DataFrame:
    return df(con, """SELECT c.*, z.name AS zone_name FROM couriers c
                      JOIN zones z ON z.zone_id = c.home_zone_id ORDER BY c.courier_id""")


# ---------------------------------------------------------------- validation
def validate_phone(phone: str) -> bool:
    return bool(PHONE_RE.match((phone or "").strip()))


def validate_address(addr: dict) -> list[str]:
    """Return a list of error messages. Empty list = address is complete.

    Rules (requirement FR1): zone, street and building are always required.
    Apartment/office: entrance and floor are required (apartment number for apartments).
    Private house: a landmark is required (e.g. "green gate").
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


# ---------------------------------------------------------------- customers
def find_customer(con, phone: str):
    return con.execute("SELECT * FROM customers WHERE phone = ?", (phone.strip(),)).fetchone()


def get_or_create_customer(con, full_name: str, phone: str) -> int:
    if not validate_phone(phone):
        raise ValueError("Phone must look like +7 7XX XXX XX XX")
    row = find_customer(con, phone)
    if row:
        return row["customer_id"]
    if not full_name.strip():
        raise ValueError("Name is required for a new customer")
    cur = con.execute("INSERT INTO customers (full_name, phone, created_at, preferred_language) VALUES (?,?,?,?)",
                      (full_name.strip(), phone.strip(), now_str(), "ru"))
    con.commit()
    return cur.lastrowid


def sample_customers(con, limit: int = 15) -> pd.DataFrame:
    """Some existing customers with many orders (handy for the demo)."""
    return df(con, """SELECT c.customer_id, c.full_name, c.phone, COUNT(o.order_id) AS orders
                      FROM customers c JOIN orders o USING(customer_id)
                      GROUP BY c.customer_id ORDER BY orders DESC LIMIT ?""", (limit,))


# ---------------------------------------------------------------- orders
def create_order(con, customer_id: int, partner_id: int, items: list[tuple[str, int, int]], address: dict,
                 channel: str = "app", payment_method: str = "kaspi", comment: str | None = None) -> int:
    """Create an order with a checked address (FR1). Raises ValueError if data is not valid."""
    errors = validate_address(address)
    items = [(n, int(q), int(p)) for n, q, p in items if int(q) > 0]
    if not items:
        errors.append("Add at least one item.")
    if errors:
        raise ValueError(" ".join(errors))
    zone_id = int(address["zone_id"])
    cur = con.execute(
        """INSERT INTO customer_addresses (customer_id, zone_id, address_type, street, building, entrance, floor,
                                           apartment, landmark, lat, lon, is_verified)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
        (customer_id, zone_id, address["address_type"], address["street"].strip(), address["building"].strip(),
         (address.get("entrance") or "").strip() or None, (address.get("floor") or "").strip() or None,
         (address.get("apartment") or "").strip() or None, (address.get("landmark") or "").strip() or None,
         float(address["lat"]), float(address["lon"])))
    address_id = cur.lastrowid
    fee = con.execute("SELECT delivery_fee_kzt FROM zones WHERE zone_id = ?", (zone_id,)).fetchone()[0]
    total = sum(q * p for _, q, p in items)
    cur = con.execute(
        """INSERT INTO orders (customer_id, partner_id, address_id, zone_id, channel, payment_method, created_at,
                               items_total_kzt, delivery_fee_kzt, status, comment)
           VALUES (?,?,?,?,?,?,?,?,?, 'new', ?)""",
        (customer_id, partner_id, address_id, zone_id, channel, payment_method, now_str(), total, fee, comment))
    order_id = cur.lastrowid
    con.executemany("INSERT INTO order_items (order_id, item_name, quantity, unit_price_kzt) VALUES (?,?,?,?)",
                    [(order_id, n, q, p) for n, q, p in items])
    con.commit()
    return order_id


def order_details(con, order_id: int) -> dict | None:
    row = con.execute(
        """SELECT o.*, c.full_name AS customer_name, c.phone AS customer_phone, p.name AS partner_name,
                  p.phone AS partner_phone, z.name AS zone_name,
                  a.address_type, a.street, a.building, a.entrance, a.floor, a.apartment, a.landmark, a.lat, a.lon,
                  a.is_verified,
                  d.courier_id, d.assigned_at, d.accepted_at, d.ready_at, d.picked_up_at, d.delivered_at,
                  d.delivery_minutes, d.is_late, d.delay_reason, d.issue_reported,
                  k.full_name AS courier_name, k.phone AS courier_phone, k.vehicle_type
           FROM orders o
           JOIN customers c ON c.customer_id = o.customer_id
           JOIN partners p ON p.partner_id = o.partner_id
           JOIN zones z ON z.zone_id = o.zone_id
           JOIN customer_addresses a ON a.address_id = o.address_id
           LEFT JOIN deliveries d ON d.order_id = o.order_id
           LEFT JOIN couriers k ON k.courier_id = d.courier_id
           WHERE o.order_id = ?""", (order_id,)).fetchone()
    if row is None:
        return None
    out = dict(row)
    out["items"] = df(con, "SELECT item_name, quantity, unit_price_kzt FROM order_items WHERE order_id = ?", (order_id,))
    return out


def format_address(o: dict) -> str:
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


def order_timeline(o: dict) -> list[tuple[str, str | None]]:
    """Status steps for customer tracking (FR4)."""
    return [("Order created", o["created_at"]), ("Courier assigned", o.get("assigned_at")),
            ("Courier accepted", o.get("accepted_at")), ("Picked up from partner", o.get("picked_up_at")),
            ("Delivered", o.get("delivered_at"))]


def customer_orders(con, customer_id: int, limit: int = 10) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, p.name AS partner, o.status,
                             o.items_total_kzt + o.delivery_fee_kzt AS total_kzt
                      FROM orders o JOIN partners p USING(partner_id)
                      WHERE o.customer_id = ? ORDER BY o.order_id DESC LIMIT ?""", (customer_id, limit))


# ---------------------------------------------------------------- dispatcher
def new_orders_queue(con) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, z.name AS zone, p.name AS partner, o.channel,
                             o.items_total_kzt + o.delivery_fee_kzt AS total_kzt, a.is_verified AS address_checked
                      FROM orders o JOIN zones z USING(zone_id) JOIN partners p USING(partner_id)
                      JOIN customer_addresses a ON a.address_id = o.address_id
                      WHERE o.status = 'new' ORDER BY o.created_at""")


def courier_candidates(con, order_id: int) -> pd.DataFrame:
    """Online couriers who are free now, with their zone and today's workload.

    Ranking (FR2): 1) same zone as the order, 2) fewest deliveries today, 3) courier id.
    """
    zone_id = con.execute("SELECT zone_id FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0]
    today = date.today().isoformat()
    cand = df(con, f"""
        SELECT c.courier_id, c.full_name, c.vehicle_type, c.home_zone_id, z.name AS zone,
               (SELECT COUNT(*) FROM deliveries d WHERE d.courier_id = c.courier_id
                    AND substr(d.assigned_at, 1, 10) = ?) AS orders_today,
               (SELECT COUNT(*) FROM deliveries d JOIN orders o ON o.order_id = d.order_id
                    WHERE d.courier_id = c.courier_id AND o.status IN {ACTIVE_STATUSES}) AS active_orders
        FROM couriers c JOIN zones z ON z.zone_id = c.home_zone_id
        WHERE c.is_online = 1""", (today,))
    cand = cand[cand["active_orders"] == 0].copy()
    cand["same_zone"] = (cand["home_zone_id"] == zone_id).astype(int)
    cand = cand.sort_values(["same_zone", "orders_today", "courier_id"], ascending=[False, True, True])
    return cand.reset_index(drop=True)


def recommend_courier(con, order_id: int) -> dict | None:
    """Return the recommended courier for an order, or None if nobody is free."""
    cand = courier_candidates(con, order_id)
    if cand.empty:
        return None
    best = cand.iloc[0].to_dict()
    best["reason"] = (("same zone" if best["same_zone"] else "nearest free courier (no free courier in this zone)")
                      + f", {best['orders_today']} orders today")
    return best


def assign_courier(con, order_id: int, courier_id: int, by: str = "system_recommendation") -> None:
    status = con.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0]
    if status != "new":
        raise ValueError(f"Order {order_id} is already '{status}'")
    con.execute("""INSERT INTO deliveries (order_id, courier_id, assigned_at, promised_minutes, assigned_by)
                   VALUES (?,?,?,?,?)""", (order_id, courier_id, now_str(), PROMISED_MIN, by))
    con.execute("UPDATE orders SET status = 'assigned' WHERE order_id = ?", (order_id,))
    con.commit()


def active_orders_with_risk(con, now: str | None = None) -> pd.DataFrame:
    """Active orders with minutes since creation; 'late' > 45 min, 'at risk' > 35 min (FR3)."""
    now = now or now_str()
    out = df(con, f"""SELECT o.order_id, o.created_at, o.status, z.name AS zone, p.name AS partner,
                             k.full_name AS courier, d.issue_reported
                      FROM orders o JOIN zones z USING(zone_id) JOIN partners p USING(partner_id)
                      LEFT JOIN deliveries d ON d.order_id = o.order_id
                      LEFT JOIN couriers k ON k.courier_id = d.courier_id
                      WHERE o.status IN {ACTIVE_STATUSES} ORDER BY o.created_at""")
    if out.empty:
        out["minutes_open"] = []
        out["risk"] = []
        return out
    out["minutes_open"] = out["created_at"].apply(lambda t: round(_minutes_between(t, now), 1))
    out["risk"] = out["minutes_open"].apply(
        lambda m: "LATE" if m > PROMISED_MIN else ("at risk" if m > PROMISED_MIN - 10 else "ok"))
    return out


# ---------------------------------------------------------------- courier
def courier_orders(con, courier_id: int) -> pd.DataFrame:
    return df(con, f"""SELECT o.order_id, o.status, o.created_at, p.name AS partner, z.name AS zone
                       FROM deliveries d JOIN orders o ON o.order_id = d.order_id
                       JOIN partners p ON p.partner_id = o.partner_id JOIN zones z ON z.zone_id = o.zone_id
                       WHERE d.courier_id = ? AND o.status IN {ACTIVE_STATUSES}
                       ORDER BY o.created_at""", (courier_id,))


NEXT_STATUS = {"assigned": "accepted", "accepted": "picked_up", "picked_up": "delivered"}


def advance_status(con, order_id: int, expected_current: str | None = None) -> str:
    """Move an order to the next status and save the timestamp (FR3). Returns the new status."""
    o = order_details(con, order_id)
    current = o["status"]
    if expected_current and current != expected_current:
        raise ValueError(f"Order is '{current}', not '{expected_current}'")
    if current not in NEXT_STATUS:
        raise ValueError(f"Status '{current}' cannot be changed by the courier")
    new = NEXT_STATUS[current]
    t = now_str()
    if new == "accepted":
        con.execute("UPDATE deliveries SET accepted_at = ? WHERE order_id = ?", (t, order_id))
    elif new == "picked_up":
        # The partner confirms the order is ready when the courier picks it up.
        con.execute("UPDATE deliveries SET picked_up_at = ?, ready_at = COALESCE(ready_at, ?) WHERE order_id = ?",
                    (t, t, order_id))
    else:
        minutes = _minutes_between(o["created_at"], t)
        late = int(minutes > PROMISED_MIN)
        reason = "none"
        if late:
            if o.get("issue_reported") == "address_issue":
                reason = "address_issue"
            elif _minutes_between(o["created_at"], o["assigned_at"]) > 10:
                reason = "courier_shortage"
            elif o.get("ready_at") and _minutes_between(o["created_at"], o["ready_at"]) > 25:
                reason = "restaurant_delay"
            else:
                reason = "traffic"
        con.execute("""UPDATE deliveries SET delivered_at = ?, delivery_minutes = ?, is_late = ?, delay_reason = ?
                       WHERE order_id = ?""", (t, round(minutes, 1), late, reason, order_id))
    con.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new, order_id))
    con.commit()
    return new


def report_issue(con, order_id: int, issue: str) -> None:
    if issue not in ("address_issue", "customer_unreachable", "other"):
        raise ValueError("Unknown issue type")
    con.execute("UPDATE deliveries SET issue_reported = ? WHERE order_id = ?", (issue, order_id))
    con.commit()


def set_online(con, courier_id: int, online: bool) -> None:
    con.execute("UPDATE couriers SET is_online = ? WHERE courier_id = ?", (int(online), courier_id))
    con.commit()


# ---------------------------------------------------------------- feedback
def reviewable_orders(con, customer_id: int) -> pd.DataFrame:
    return df(con, """SELECT o.order_id, o.created_at, p.name AS partner, d.delivery_minutes, d.is_late
                      FROM orders o JOIN deliveries d ON d.order_id = o.order_id
                      JOIN partners p ON p.partner_id = o.partner_id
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


# ---------------------------------------------------------------- KPIs (dashboard)
def _filter_sql(start: str, end: str, zone_ids: list[int] | None, alias: str = "o") -> tuple[str, list]:
    sql = f" substr({alias}.created_at, 1, 10) BETWEEN ? AND ? "
    params: list = [start, end]
    if zone_ids:
        sql += f" AND {alias}.zone_id IN ({','.join('?' * len(zone_ids))}) "
        params += list(zone_ids)
    return sql, params


def compute_kpis(con, start: str, end: str, zone_ids: list[int] | None = None) -> dict:
    """The dashboard KPIs. Formulas are documented in docs/04_part3_prototype.md."""
    w, p = _filter_sql(start, end, zone_ids)
    row = con.execute(f"""
        SELECT COUNT(*) AS orders,
               SUM(o.status = 'delivered') AS delivered,
               SUM(o.status = 'cancelled') AS cancelled,
               AVG(CASE WHEN o.status = 'delivered' THEN d.delivery_minutes END) AS avg_delivery_min,
               AVG(CASE WHEN o.status = 'delivered' THEN 1 - d.is_late END) AS on_time_rate,
               AVG(CASE WHEN o.status = 'delivered' THEN (d.is_late = 1 AND d.delay_reason = 'address_issue') END) AS address_delay_share,
               SUM(CASE WHEN o.status = 'delivered' THEN o.items_total_kzt + o.delivery_fee_kzt ELSE 0 END) AS revenue_kzt
        FROM orders o LEFT JOIN deliveries d ON d.order_id = o.order_id
        WHERE {w}""", p).fetchone()
    k = dict(row)
    rep = con.execute(f"""SELECT AVG(n >= 2) FROM (SELECT o.customer_id, COUNT(*) AS n FROM orders o
                          WHERE o.status = 'delivered' AND {w} GROUP BY o.customer_id)""", p).fetchone()[0]
    k["repeat_customer_rate"] = rep
    # courier-hours from shifts (zone filter uses the shift zone)
    sw = " shift_date BETWEEN ? AND ? AND courier_id IS NOT NULL "
    sp: list = [start, end]
    if zone_ids:
        sw += f" AND zone_id IN ({','.join('?' * len(zone_ids))}) "
        sp += list(zone_ids)
    hours = con.execute(f"SELECT SUM(end_hour - start_hour) FROM courier_shifts WHERE {sw}", sp).fetchone()[0] or 0
    k["courier_hours"] = hours
    k["courier_utilization"] = (k["delivered"] or 0) / hours if hours else None
    closed = (k["delivered"] or 0) + (k["cancelled"] or 0)
    k["cancellation_rate"] = (k["cancelled"] or 0) / closed if closed else None
    k["avg_rating"] = con.execute(f"""SELECT AVG(r.rating) FROM reviews r JOIN orders o ON o.order_id = r.order_id
                                      WHERE {w}""", p).fetchone()[0]
    k["capacity_orders_per_hour"] = ORDERS_PER_COURIER_HOUR
    return k


def chart_data(con, start: str, end: str, zone_ids: list[int] | None = None) -> dict[str, pd.DataFrame]:
    w, p = _filter_sql(start, end, zone_ids)
    base = f"FROM orders o LEFT JOIN deliveries d ON d.order_id = o.order_id JOIN zones z ON z.zone_id = o.zone_id WHERE {w}"
    return {
        "daily": df(con, f"""SELECT substr(o.created_at,1,10) AS day, COUNT(*) AS orders,
                                    SUM(o.status='delivered') AS delivered, SUM(d.is_late) AS late {base}
                             GROUP BY day ORDER BY day""", p),
        "heatmap": df(con, f"""SELECT CAST(strftime('%w', o.created_at) AS INTEGER) AS dow,
                                      CAST(strftime('%H', o.created_at) AS INTEGER) AS hour, COUNT(*) AS orders {base}
                               GROUP BY dow, hour""", p),
        "by_zone": df(con, f"""SELECT z.name AS zone, ROUND(AVG(d.delivery_minutes),1) AS avg_delivery_min,
                                      ROUND(100.0*AVG(d.is_late),1) AS late_pct,
                                      ROUND(100.0*AVG(d.is_late = 1 AND d.delay_reason='address_issue'),1) AS address_delay_pct,
                                      COUNT(*) AS delivered {base} AND o.status='delivered'
                               GROUP BY z.name ORDER BY avg_delivery_min DESC""", p),
        "reasons": df(con, f"""SELECT d.delay_reason AS reason, COUNT(*) AS late_orders {base} AND d.is_late = 1
                               GROUP BY reason ORDER BY late_orders DESC""", p),
        "revenue_channel": df(con, f"""SELECT o.channel, z.name AS zone, SUM(o.items_total_kzt + o.delivery_fee_kzt) AS revenue_kzt
                                       {base} AND o.status='delivered' GROUP BY o.channel, z.name""", p),
    }


# ---------------------------------------------------------------- AI shift plan (human-in-the-loop)
def save_shift_plan(con, plan: pd.DataFrame, plan_date: str, approved_by: str) -> int:
    """Save an approved plan. `plan` has columns zone_id, hour, couriers. Replaces an older plan for the date."""
    con.execute("DELETE FROM courier_shifts WHERE shift_date = ? AND source = 'ai_plan'", (plan_date,))
    rows = []
    for r in plan.itertuples(index=False):
        for _ in range(int(r.couriers)):
            rows.append((None, int(r.zone_id), plan_date, int(r.hour), int(r.hour) + 1, "ai_plan", "approved", approved_by))
    con.executemany("""INSERT INTO courier_shifts (courier_id, zone_id, shift_date, start_hour, end_hour, source, status,
                       approved_by) VALUES (?,?,?,?,?,?,?,?)""", rows)
    con.commit()
    return len(rows)


def approved_plans(con) -> pd.DataFrame:
    return df(con, """SELECT shift_date, approved_by, COUNT(*) AS courier_hours, COUNT(DISTINCT zone_id) AS zones
                      FROM courier_shifts WHERE source = 'ai_plan' GROUP BY shift_date, approved_by
                      ORDER BY shift_date DESC""")
