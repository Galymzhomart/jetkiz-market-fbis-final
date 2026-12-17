"""Generate the SYNTHETIC Jetkiz Market dataset into db/jetkiz_market.db (seed = 42).

The generator simulates three months of a dark-store grocery delivery service day by day:
  * orders with items (popular products, weekday/hour pattern, +10% growth);
  * stock: every sale reduces stock, suppliers deliver when stock hits the reorder point (purchase orders);
  * the full order process with a timestamp for every status, couriers, delays, reviews;
  * customers who leave (-> "At risk") and a COMEBACK15 promo that some returning customers used.
At the end it sets up the demo story (see README): Eggs just above the reorder point, 3-4 items low on stock.

Run:  python db/generate_data.py
"""
from __future__ import annotations

import math
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

DB_DIR = Path(__file__).resolve().parent
ROOT = DB_DIR.parent
sys.path.insert(0, str(DB_DIR))
sys.path.insert(0, str(ROOT / "app"))
from reference_data import (CATEGORIES, DEMO_ACCOUNTS, DEMO_PRODUCT, FIRST_NAMES, FREE_DELIVERY_FROM_KZT,  # noqa: E402
                            HISTORY_END, HISTORY_START, LANDMARKS, LAST_NAMES, LOW_STOCK_PRODUCTS,
                            PRODUCTS, PROMISED_MIN, REVIEW_PERIOD_DAYS, REVIEW_TEXTS, STREETS, SUPPLIERS, ZONES)
from security import hash_password  # noqa: E402

DB_PATH = DB_DIR / "jetkiz_market.db"
SCHEMA_PATH = DB_DIR / "schema.sql"

SEED = 42
N_DAYS = (HISTORY_END - HISTORY_START).days + 1
ORDERS_PER_DAY = 46
DOW_FACTOR = [0.93, 0.93, 0.95, 0.97, 1.05, 1.20, 1.15]      # Mon..Sun
TREND_GROWTH = 0.10
HOUR_WEIGHTS = {8: 2, 9: 3, 10: 4, 11: 6, 12: 8, 13: 8, 14: 6, 15: 5, 16: 5, 17: 7, 18: 10, 19: 11, 20: 10, 21: 6, 22: 3}
N_COURIERS = 30
N_PRE_EXISTING = 130
N_NEW_CUSTOMERS = 200
N_USER_CUSTOMERS = 20
PAYMENTS = (["test_card", "kaspi_sim", "cash"], [0.35, 0.45, 0.20])
UNITS_PER_ORDER = 3.8 * 1.3

rng = np.random.default_rng(SEED)
random.seed(SEED)


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


_phones: set[str] = set()


def phone() -> str:
    while True:
        p = f"+7 7{rng.choice(['01', '02', '05', '07', '47', '71', '75', '77'])} {rng.integers(100, 999)} {rng.integers(10, 99)} {rng.integers(10, 99)}"
        if p not in _phones:
            _phones.add(p)
            return p


def person_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def generate(db_path: Path | str | None = None) -> Path:
    # The history window must follow TODAY's date at generation time. On a long-running server (Streamlit Cloud)
    # the module-level dates would be days old after "Reset demo data" and the newest days would have no sales.
    global HISTORY_END, HISTORY_START, N_DAYS
    HISTORY_END = date.today() - timedelta(days=1)
    HISTORY_START = HISTORY_END - timedelta(days=90)
    N_DAYS = (HISTORY_END - HISTORY_START).days + 1
    db_path = Path(db_path or DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        try:
            db_path.unlink()
        except PermissionError:      # file still open elsewhere (Windows): schema.sql drops and re-creates all tables
            pass
    global rng
    rng = np.random.default_rng(SEED)
    random.seed(SEED)
    _phones.clear()

    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    cur = con.cursor()
    start_dt = datetime.combine(HISTORY_START, datetime.min.time())
    end_dt = datetime.combine(HISTORY_END, datetime.min.time())

    # ---------------- zones, categories ----------------
    for zid, (name, area, diff, fee, lat, lon, _s) in ZONES.items():
        cur.execute("INSERT INTO zones VALUES (?,?,?,?,?,?,?)", (zid, name, area, diff, fee, lat, lon))
    for cid, (name, icon) in enumerate(CATEGORIES, start=1):
        cur.execute("INSERT INTO categories VALUES (?,?,?)", (cid, name, icon))

    # ---------------- suppliers ----------------
    supplier_rows = []
    for sid, (name, cat, lead, tier) in enumerate(SUPPLIERS, start=1):
        rating = round(float(rng.uniform(4.2, 4.9) if tier == "main" else rng.uniform(3.6, 4.5)), 1)
        supplier_rows.append((sid, name, phone(), lead, rating, tier))
    cur.executemany("INSERT INTO suppliers VALUES (?,?,?,?,?,?)", supplier_rows)
    main_supplier = {cat: sid for sid, (_n, cat, _l, tier) in enumerate(SUPPLIERS, start=1) if tier == "main"}
    backups_by_cat: dict[int, list[int]] = {}
    for sid, (_n, cat, _l, tier) in enumerate(SUPPLIERS, start=1):
        if tier == "backup":
            for c in ([cat] if cat is not None else range(len(CATEGORIES))):
                backups_by_cat.setdefault(c, []).append(sid)
    lead_of = {sid: s[2] for sid, s in enumerate(SUPPLIERS, start=1)}

    # ---------------- products ----------------
    pop = np.array([p[4] for p in PRODUCTS], dtype=float)
    lam = ORDERS_PER_DAY * UNITS_PER_ORDER * pop / pop.sum()          # expected units per day
    prod = {}
    for pid, (name, cat, price, unit, _pop) in enumerate(PRODUCTS, start=1):
        sup = main_supplier[cat]
        lead = lead_of[sup]
        lam_i = float(lam[pid - 1])
        safety = max(3, math.ceil(0.6 * lam_i))
        rp = math.ceil(lam_i * lead) + safety
        prod[pid] = {"name": name, "cat": cat, "price": price, "lam": lam_i, "lead": lead, "sup": sup,
                     "safety": safety, "rp": rp, "w": pop[pid - 1] / pop.sum()}
        cur.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,1)",
                    (pid, f"JM-{cat + 1}{pid:03d}", name, cat + 1, price, unit, rp, safety))
        cost = int(round(price * 0.72, -1)) or int(price * 0.72)
        cur.execute("INSERT INTO product_suppliers VALUES (?,?,?,?,1)", (pid, sup, cost, lead))
        prod[pid]["cost"] = cost
        for b in backups_by_cat.get(cat, [])[:2]:                      # alternative suppliers (a bit pricier)
            if b != sup:
                cur.execute("INSERT OR IGNORE INTO product_suppliers VALUES (?,?,?,?,0)",
                            (pid, b, int(cost * rng.uniform(1.03, 1.10)), max(1, lead_of[b] + int(rng.integers(-1, 2)))))
    name_to_pid = {p["name"]: pid for pid, p in prod.items()}
    weights = np.array([prod[i]["w"] for i in sorted(prod)])
    weights = weights / weights.sum()
    pids = np.array(sorted(prod))

    # ---------------- couriers ----------------
    zone_ids = list(ZONES)
    zone_p = np.array([ZONES[z][6] for z in zone_ids])
    zone_p = zone_p / zone_p.sum()
    vehicles = ["foot"] * 6 + ["bike"] * 14 + ["car"] * 10
    random.shuffle(vehicles)
    courier_zone = {}
    for cid in range(1, N_COURIERS + 1):
        home = int(rng.choice(zone_ids, p=zone_p))
        courier_zone[cid] = home
        cur.execute("INSERT INTO couriers VALUES (?,?,?,?,?,?,?)",
                    (cid, person_name(), phone(), vehicles[cid - 1], home,
                     (HISTORY_START - timedelta(days=int(rng.integers(30, 700)))).isoformat(), 1 if cid <= 24 else 0))

    # ---------------- customers and addresses ----------------
    n_cust = N_PRE_EXISTING + N_NEW_CUSTOMERS
    cust_signup: dict[int, datetime] = {}
    cust_weight: dict[int, float] = {}
    cust_churn: dict[int, int] = {}                  # day index after which the customer stops ordering
    cust_addrs: dict[int, list[tuple]] = {}
    first_order_day: dict[int, int] = {}
    addr_id = 0
    for cid in range(1, n_cust + 1):
        zone = int(rng.choice(zone_ids, p=zone_p))
        if cid <= N_PRE_EXISTING:
            signup = start_dt - timedelta(days=int(rng.integers(5, 200)))
        else:
            day = int(rng.integers(0, N_DAYS - 2))
            first_order_day[cid] = day
            signup = start_dt + timedelta(days=day, hours=int(rng.integers(8, 22)))
        cust_signup[cid] = signup
        cust_weight[cid] = float(rng.lognormal(0, 1.1))
        if rng.random() < 0.22:
            lo = first_order_day.get(cid, 0) + 3
            cust_churn[cid] = int(rng.integers(lo, N_DAYS + 30))   # churn day (may be after the end)
        name = "Aigerim Seitkali" if cid == 1 else "Daniyar Omarov" if cid == 2 else person_name()
        lang = random.choices(["ru", "kk", "en"], [0.65, 0.30, 0.05])[0]
        cur.execute("INSERT INTO customers (customer_id, full_name, phone, created_at, preferred_language) VALUES (?,?,?,?,?)",
                    (cid, name, phone(), ts(signup), lang))
        area = ZONES[zone][1]
        types = {"central": (["apartment", "office", "private_house"], [0.85, 0.10, 0.05]),
                 "private_sector": (["private_house", "apartment"], [0.65, 0.35]),
                 "new_residential": (["apartment", "private_house"], [0.90, 0.10])}.get(
            area, (["apartment", "private_house", "office"], [0.75, 0.20, 0.05]))
        cust_addrs[cid] = []
        for _ in range(1 if rng.random() < 0.8 else 2):
            atype = random.choices(types[0], types[1])[0]
            addr_id += 1
            ent = str(rng.integers(1, 6)) if atype != "private_house" else None
            flr = str(rng.integers(1, 17)) if atype != "private_house" else None
            apt = str(rng.integers(1, 200)) if atype == "apartment" else None
            lm = random.choice(LANDMARKS) if atype == "private_house" or rng.random() < 0.2 else None
            lat = ZONES[zone][4] + float(rng.normal(0, 0.012))
            lon = ZONES[zone][5] + float(rng.normal(0, 0.012))
            row = (addr_id, cid, zone, atype, random.choice(STREETS[zone]), str(rng.integers(1, 150)), ent, flr, apt, lm,
                   round(lat, 5), round(lon, 5), 1)
            cur.execute("INSERT INTO customer_addresses VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            cust_addrs[cid].append(row)
    # hand-made demo customers: 1 = loyal and active, 2 = used to order often but stopped ~43 days ago (At risk)
    cust_weight[1] = 0.9
    cust_churn.pop(1, None)
    cust_weight[2] = 0.0
    forced_orders = {N_DAYS - 1 - d: [2] for d in (62, 55, 49, 43)}
    for d in (3, 11, 24, 38):
        forced_orders.setdefault(N_DAYS - 1 - d, []).append(1)
    for cid, d in first_order_day.items():
        forced_orders.setdefault(d, []).append(cid)
    W = np.array([cust_weight[c] for c in range(1, n_cust + 1)])
    signup_idx = np.array([max(0, (cust_signup[c] - start_dt).days) for c in range(1, n_cust + 1)])
    churn_idx = np.array([cust_churn.get(c, 10 ** 6) for c in range(1, n_cust + 1)])

    # ---------------- promotions ----------------
    promo_start = (HISTORY_END - timedelta(days=45)).isoformat()
    cur.executemany("INSERT INTO promotions VALUES (?,?,?,?,?,?,?,1)", [
        (1, "COMEBACK15", "-15% on groceries for customers who did not order for 30+ days", 15, "At risk", promo_start, None),
        (2, "WELCOME10", "-10% for the next order of new customers", 10, "New", promo_start, None),
        (3, "VIP5", "-5% every order for VIP customers", 5, "VIP", promo_start, None),
    ])

    # ---------------- stock simulation + orders ----------------
    stock = {pid: int(math.ceil(p["lam"] * (p["lead"] + REVIEW_PERIOD_DAYS)) + p["safety"]) for pid, p in prod.items()}
    movements = [(pid, "adjustment", stock[pid], "count", None, ts(start_dt + timedelta(hours=6)), "system")
                 for pid in prod]                                          # opening balance
    pending_po: dict[int, dict] = {}                 # pid -> {"arrive": day_idx, "qty": n, "po": key}
    pos: list[dict] = []                             # planned purchase orders
    last_order_day: dict[int, int] = {}
    n_orders = 0
    order_rows, item_rows, hist_rows, pay_rows, deliv_rows, review_rows = [], [], [], [], [], []
    comeback_uses = 0
    item_id = hist_id = pay_id = deliv_id = rev_id = 0
    hour_list = sorted(HOUR_WEIGHTS)
    hw = np.array([HOUR_WEIGHTS[h] for h in hour_list], dtype=float)
    hw /= hw.sum()

    for d in range(N_DAYS):
        day = HISTORY_START + timedelta(days=d)
        day_dt = datetime.combine(day, datetime.min.time())
        # 1. deliveries from suppliers arrive at 07:00
        for po in [p for p in pos if p["arrive_idx"] == d]:
            po["received_at"] = day_dt + timedelta(hours=7, minutes=int(rng.integers(0, 40)))
            for pid, qty in po["items"]:
                stock[pid] += qty
                movements.append((pid, "purchase_receipt", qty, "purchase_order", po["key"], ts(po["received_at"]), "staff1"))
                pending_po.pop(pid, None)
        # 2. orders of the day
        mean = ORDERS_PER_DAY * DOW_FACTOR[day.weekday()] * (1 + TREND_GROWTH * d / N_DAYS)
        n_today = int(rng.poisson(mean))
        today_custs = list(forced_orders.get(d, []))
        active = (signup_idx <= d) & (churn_idx > d) & (W > 0)
        p_c = W * active
        if p_c.sum() > 0:
            extra = max(0, n_today - len(today_custs))
            today_custs += [int(c) + 1 for c in rng.choice(n_cust, size=extra, p=p_c / p_c.sum())]
        times = sorted(day_dt + timedelta(hours=int(rng.choice(hour_list, p=hw)), minutes=int(rng.integers(0, 60)),
                                          seconds=int(rng.integers(0, 60))) for _ in today_custs)
        for cid, created in zip(today_custs, times):
            n_lines = min(8, 1 + int(rng.poisson(2.8)))
            chosen = rng.choice(pids, size=n_lines, replace=False, p=weights)
            lines = []
            for pid in chosen:
                pid = int(pid)
                qty = 1 + int(rng.random() < 0.25) + int(rng.random() < 0.05)
                qty = min(qty, stock[pid])                                # cannot sell more than we have
                if qty > 0:
                    lines.append((pid, qty))
            if not lines:
                continue
            n_orders += 1
            oid = n_orders
            addr = random.choice(cust_addrs[cid])
            zone = addr[2]
            items_total = sum(prod[p]["price"] * q for p, q in lines)
            gap = d - last_order_day.get(cid, d)
            promo, discount = None, 0
            if d >= N_DAYS - 45 and cid in last_order_day and gap > 30 and rng.random() < 0.7:
                promo, discount = "COMEBACK15", int(round(items_total * 0.15))
                comeback_uses += 1
            last_order_day[cid] = d
            fee = 0 if items_total - discount >= FREE_DELIVERY_FROM_KZT else ZONES[zone][3]
            total = items_total - discount + fee
            method = random.choices(*PAYMENTS)[0]
            channel = "mobile" if rng.random() < 0.6 else "web"
            # ---- process timeline ----
            roll = rng.random()
            t_paid = created + timedelta(seconds=int(rng.integers(40, 200)))
            if roll < 0.02:                                               # cancelled before payment
                status, hist = "cancelled", [("new", created), ("cancelled", created + timedelta(minutes=int(rng.integers(3, 20))))]
                pay_id += 1
                pay_rows.append((pay_id, oid, method, total, "failed", "4242" if method == "test_card" else None, ts(created), 1))
                order_rows.append((oid, cid, addr[0], zone, channel, ts(created), status, items_total, promo, discount, fee, total, method, None))
                for p, q in lines:
                    item_id += 1
                    item_rows.append((item_id, oid, p, q, prod[p]["price"]))
                for st, t in hist:
                    hist_id += 1
                    hist_rows.append((hist_id, oid, st, ts(t), "customer" if st == "new" else "staff1"))
                continue
            # paid: stock is written off
            for p, q in lines:
                stock[p] -= q
                movements.append((p, "sale", -q, "order", oid, ts(t_paid), "system"))
            t_pack = t_paid + timedelta(minutes=float(rng.uniform(1, 6)))
            pick_delay = rng.random() < 0.06
            t_ready = t_pack + timedelta(minutes=float(rng.uniform(6, 14) + (14 if pick_delay else 0)))
            if roll < 0.035:                                              # cancelled after payment -> stock returns
                t_c = t_ready + timedelta(minutes=2)
                status = "cancelled"
                hist = [("new", created), ("paid", t_paid), ("packing", t_pack), ("cancelled", t_c)]
                for p, q in lines:
                    stock[p] += q
                    movements.append((p, "return", q, "order", oid, ts(t_c), "staff1"))
                pstatus = "refunded"
            else:
                status = "delivered"
                zdiff = ZONES[zone][2]
                addr_issue = rng.random() < zdiff * (1.0 if addr[3] != "private_house" else 1.6)
                courier_pool = [c for c, z in courier_zone.items() if z == zone] or list(courier_zone)
                courier = random.choice(courier_pool if rng.random() < 0.7 else list(courier_zone))
                short = rng.random() < 0.05
                t_assign = t_ready + timedelta(minutes=float(rng.uniform(0.5, 4) + (9 if short else 0)))
                t_out = t_assign + timedelta(minutes=float(rng.uniform(1, 5)))
                travel = float(rng.lognormal(math.log(14), 0.35)) + (float(rng.uniform(7, 15)) if addr_issue else 0)
                t_del = t_out + timedelta(minutes=travel)
                minutes = (t_del - created).total_seconds() / 60
                late = int(minutes > PROMISED_MIN)
                reason = "none"
                if late:
                    reason = ("address_issue" if addr_issue else "picking_delay" if pick_delay
                              else "courier_shortage" if short else "traffic")
                hist = [("new", created), ("paid", t_paid), ("packing", t_pack), ("ready", t_ready),
                        ("out_for_delivery", t_out), ("delivered", t_del)]
                deliv_id += 1
                deliv_rows.append((deliv_id, oid, courier, ts(t_assign), ts(t_out), ts(t_del), PROMISED_MIN, round(minutes, 1),
                                   late, reason, "address_issue" if addr_issue else None, "system_recommendation"))
                pstatus = "pending_cash" if False else "paid"
                if rng.random() < 0.45:                                    # review
                    good = not late
                    rating = int(rng.choice([4, 5, 5, 5, 3], p=[.25, .45, .15, .1, .05]) if good else rng.choice([1, 2, 3, 4], p=[.15, .35, .35, .15]))
                    kind = "address" if (late and reason == "address_issue") else ("good" if rating >= 4 else "ok" if rating == 3 else "late")
                    if not late and rng.random() < 0.05:
                        kind, rating = "short", 3
                    rev_id += 1
                    review_rows.append((rev_id, oid, cid, rating, random.choice(REVIEW_TEXTS[kind]),
                                        ts(t_del + timedelta(minutes=int(rng.integers(10, 300))))))
            pay_id += 1
            pay_rows.append((pay_id, oid, method, total, pstatus, "4242" if method == "test_card" else None, ts(t_paid), 1))
            order_rows.append((oid, cid, addr[0], zone, channel, ts(created), status, items_total, promo, discount, fee, total, method, None))
            for p, q in lines:
                item_id += 1
                item_rows.append((item_id, oid, p, q, prod[p]["price"]))
            for st, t in hist:
                hist_id += 1
                hist_rows.append((hist_id, oid, st, ts(t), "customer" if st in ("new", "paid") else "staff1"))
        # 3. evening: check stock and order from suppliers
        need: dict[int, list] = {}
        for pid, p in prod.items():
            if stock[pid] <= p["rp"] and pid not in pending_po:
                qty = int(math.ceil(p["lam"] * (p["lead"] + REVIEW_PERIOD_DAYS) + p["safety"] - stock[pid]))
                need.setdefault(p["sup"], []).append((pid, qty))
        for sup, items in need.items():
            key = len(pos) + 1
            po = {"key": key, "supplier": sup, "items": items, "created": day_dt + timedelta(hours=21, minutes=30),
                  "arrive_idx": d + lead_of[sup]}
            pos.append(po)
            for pid, qty in items:
                pending_po[pid] = {"po": key}

    # ---------------- final stock: demo story ----------------
    final_time = datetime.combine(HISTORY_END, datetime.min.time()) + timedelta(hours=22)
    special = {name_to_pid[n]: off for n, off in LOW_STOCK_PRODUCTS.items()}
    demo_pid = name_to_pid[DEMO_PRODUCT]
    for pid, p in prod.items():
        if pid in special:
            target = max(0, p["rp"] + special[pid])
        elif pid == demo_pid:
            target = p["rp"] + 6
        else:
            target = max(stock[pid], int(p["rp"] * 1.35) + 2)
        if target != stock[pid]:
            movements.append((pid, "adjustment", target - stock[pid], "count", None, ts(final_time), "staff1"))
            stock[pid] = target
    # purchase orders: those that already arrived are 'received'; open ones are 'sent' (not for the demo products)
    protected = set(special) | {demo_pid}
    po_rows, poi_rows = [], []
    final_pos = []
    for po in pos:
        received = po.get("received_at")
        items = [(pid, q) for pid, q in po["items"] if received or pid not in protected]
        if not items:
            continue
        final_pos.append((po, items, received))
    key_to_id = {po["key"]: i for i, (po, _items, _r) in enumerate(final_pos, start=1)}
    for new_id, (po, items, received) in enumerate(final_pos, start=1):
        status = "received" if received else "sent"
        po_rows.append((new_id, po["supplier"], status, ts(po["created"]), ts(po["created"] + timedelta(minutes=5)),
                        ts(received) if received else None,
                        ts(po["created"] + timedelta(days=lead_of[po["supplier"]])), "manager1", "auto-generated history"))
        for pid, q in items:
            poi_rows.append((new_id, pid, q, prod[pid]["cost"]))
    movements = [m[:4] + (key_to_id.get(m[4]) if m[1] == "purchase_receipt" else m[4],) + m[5:] for m in movements]
    cur.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?,?,?)", po_rows)
    cur.executemany("INSERT INTO purchase_order_items (po_id, product_id, qty, unit_cost_kzt) VALUES (?,?,?,?)", poi_rows)
    movements.sort(key=lambda m: m[5])
    cur.executemany("INSERT INTO stock_movements (product_id, movement_type, qty, ref_type, ref_id, created_at, created_by) VALUES (?,?,?,?,?,?,?)", movements)
    cur.executemany("INSERT INTO inventory VALUES (?,?,0)", sorted(stock.items()))

    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", order_rows)
    cur.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", item_rows)
    cur.executemany("INSERT INTO order_status_history VALUES (?,?,?,?,?)", hist_rows)
    cur.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)", pay_rows)
    cur.executemany("INSERT INTO deliveries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", deliv_rows)
    cur.executemany("INSERT INTO reviews VALUES (?,?,?,?,?,?)", review_rows)

    # ---------------- users ----------------
    users = list(DEMO_ACCOUNTS)
    for c in range(3, N_USER_CUSTOMERS + 1):
        users.append((f"customer{c}", "customer123", "customer", c, None))
    users += [("staff2", "staff123", "staff", None, "Aida Picker (staff)"), ("staff3", "staff123", "staff", None, "Berik Picker (staff)")]
    for uid, (uname, pw, role, cust, disp) in enumerate(users, start=1):
        if disp is None:
            disp = cur.execute("SELECT full_name FROM customers WHERE customer_id = ?", (cust,)).fetchone()[0]
        h, salt = hash_password(pw)
        cur.execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?)", (uid, uname, h, salt, role, cust, disp, ts(start_dt)))
    con.commit()

    # customer segments (CRM) from order history
    import db_utils
    con.row_factory = sqlite3.Row
    db_utils.refresh_segments(con)
    con.commit()
    con.close()
    print(f"Generated {db_path.name}: {n_orders} orders, {len(item_rows)} order lines, {len(movements)} stock movements, "
          f"{comeback_uses} COMEBACK15 uses, {len(po_rows)} purchase orders")
    return db_path


if __name__ == "__main__":
    generate()
