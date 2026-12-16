"""Generate the synthetic Jetkiz Delivery dataset into db/jetkiz.db.

This is a SYNTHETIC dataset generated with realistic distributions based on the
team's courier experience (see docs/01_research/assumptions.md). seed = 42.

The script simulates the AS-IS (manual) process:
  * demand by date, hour and zone (lunch and evening peaks, weekends higher);
  * manual courier shifts that do not follow demand;
  * a dispatcher who assigns couriers by hand (some couriers get more orders);
  * partner preparation times, travel times, address problems, late orders,
    cancellations, customer return behaviour, ratings and short reviews.

Run:  python db/generate_data.py
"""
from __future__ import annotations

import math
import random
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

DB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DB_DIR))
from reference_data import (FIRST_NAMES, HISTORY_END, HISTORY_START, LANDMARKS,  # noqa: E402
                            LAST_NAMES, MENUS, PARTNERS, PROMISED_MIN, REVIEW_TEXTS, STREETS, ZONES)

DB_PATH = DB_DIR / "jetkiz.db"
SCHEMA_PATH = DB_DIR / "schema.sql"

# ---- Parameters (keep in line with docs/01_research/assumptions.md) ----
SEED = 42
START_DATE = HISTORY_START
N_DAYS = (HISTORY_END - HISTORY_START).days + 1   # 91 days: 1 Sep - 30 Nov 2026
BASE_ORDERS_PER_DAY = 121                     # A6: gives ~130/day on average with weekday + trend factors
DOW_FACTOR = [0.93, 0.93, 0.95, 0.97, 1.05, 1.20, 1.15]   # Mon..Sun (A7)
TREND_GROWTH = 0.10                           # +10% demand over the 3 months
HOUR_WEIGHTS = {9: 3, 10: 4, 11: 6, 12: 11, 13: 11, 14: 7, 15: 5, 16: 5,
                17: 7, 18: 10, 19: 11, 20: 10, 21: 6, 22: 4}   # A8
CENTRAL_ZONES = {1, 2, 3}
PEAK_HOURS = {12, 13, 18, 19, 20}
N_COURIERS = 58                               # A2
VEHICLES = ["foot"] * 14 + ["bike"] * 28 + ["car"] * 16
SHIFTS_WEEKDAY, SHIFTS_WEEKEND = 18, 21       # manual planning, not demand-aware
SHIFT_TEMPLATES = [(9, 17), (10, 18), (11, 19), (12, 20), (14, 22), (15, 23), (16, 23)]
CHANNELS = (["app", "web", "phone"], [0.55, 0.20, 0.25])       # D4
PAYMENTS = (["kaspi", "card", "cash"], [0.60, 0.25, 0.15])     # D5
REVIEW_PROB = 0.5
N_DEMO_PENDING = 3                            # 'new' orders created "now" for the live demo

rng = np.random.default_rng(SEED)
random.seed(SEED)


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


_used_phones: set[str] = set()


def phone() -> str:
    """Random unique Kazakh mobile number (fictional)."""
    while True:
        p = f"+7 7{rng.choice(['01', '02', '05', '07', '47', '71', '75', '77'])} {rng.integers(100, 999)} {rng.integers(10, 99)} {rng.integers(10, 99)}"
        if p not in _used_phones:
            _used_phones.add(p)
            return p


def person_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def main() -> None:
    # schema.sql drops and re-creates all tables, so this also works while the app is running
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    cur = con.cursor()

    # ---------- zones ----------
    for zid, (name, area, diff, fee, lat, lon, _share) in ZONES.items():
        cur.execute("INSERT INTO zones VALUES (?,?,?,?,?,?,?)", (zid, name, area, diff, fee, lat, lon))

    # ---------- partners ----------
    partner_info = {}
    for pid, (name, cat, cuisine, zid, prep) in enumerate(PARTNERS, start=1):
        commission = round(float(rng.uniform(0.15, 0.20)), 2)      # D3
        cur.execute("INSERT INTO partners VALUES (?,?,?,?,?,?,?)", (pid, name, cat, zid, prep, commission, phone()))
        partner_info[pid] = {"zone": zid, "prep": prep, "menu": MENUS[cuisine], "cat": cat}
    partners_by_zone = {z: [p for p, i in partner_info.items() if i["zone"] == z] for z in ZONES}
    restaurant_ids = [p for p, i in partner_info.items() if i["cat"] == "restaurant"]

    # ---------- couriers ----------
    zone_ids = list(ZONES)
    zone_p = np.array([ZONES[z][6] for z in zone_ids])
    zone_p = zone_p / zone_p.sum()
    vehicles = VEHICLES.copy()
    random.shuffle(vehicles)
    couriers = {}
    for cid in range(1, N_COURIERS + 1):
        home = int(rng.choice(zone_ids, p=zone_p))
        hired = START_DATE - timedelta(days=int(rng.integers(30, 700)))
        cur.execute("INSERT INTO couriers VALUES (?,?,?,?,?,?,?)",
                    (cid, person_name(), phone(), vehicles[cid - 1], home, hired.isoformat(), 0))
        couriers[cid] = {"zone": home, "vehicle": vehicles[cid - 1],
                         "activity": float(rng.lognormal(0, 0.5)),        # how often they take shifts
                         "favour": float(rng.lognormal(0, 0.6))}          # B6: dispatcher favourites
    courier_ids = list(couriers)
    activity = np.array([couriers[c]["activity"] for c in courier_ids])
    activity = activity / activity.sum()

    # ---------- demand matrix ----------
    hours = sorted(HOUR_WEIGHTS)
    hw = np.array([HOUR_WEIGHTS[h] for h in hours], dtype=float)
    hw = hw / hw.sum()

    customers: dict[int, dict] = {}
    customers_by_zone: dict[int, list[int]] = {z: [] for z in ZONES}
    next_customer = 1
    next_address = 1
    order_id = 0
    item_id = 0
    delivery_id = 0
    review_id = 0
    shift_id = 0
    order_rows, item_rows, delivery_rows, review_rows, shift_rows = [], [], [], [], []

    def new_customer(zone: int, when: datetime) -> int:
        nonlocal next_customer, next_address
        cid = next_customer
        next_customer += 1
        customers[cid] = {"zone": zone, "weight": float(rng.lognormal(0, 1.5)), "addresses": []}
        customers_by_zone[zone].append(cid)
        lang = random.choices(["ru", "kk", "en"], [0.65, 0.30, 0.05])[0]
        cur.execute("INSERT INTO customers VALUES (?,?,?,?,?)", (cid, person_name(), phone(), ts(when - timedelta(days=int(rng.integers(0, 3)))), lang))
        area = ZONES[zone][1]
        n_addr = 1 if rng.random() < 0.8 else 2
        for _ in range(n_addr):
            if area == "central":
                atype = random.choices(["apartment", "office", "private_house"], [0.85, 0.10, 0.05])[0]
            elif area == "private_sector":
                atype = random.choices(["private_house", "apartment"], [0.65, 0.35])[0]
            elif area == "new_residential":
                atype = random.choices(["apartment", "private_house"], [0.90, 0.10])[0]
            else:
                atype = random.choices(["apartment", "private_house", "office"], [0.75, 0.20, 0.05])[0]
            street = random.choice(STREETS[zone])
            building = str(int(rng.integers(1, 250)))
            entrance = floor = apt = landmark = None
            incomplete = False
            if atype in ("apartment", "office"):
                # B3/B4: in the manual process many addresses are saved without entrance/floor
                if rng.random() < 0.65:
                    entrance, floor = str(int(rng.integers(1, 9))), str(int(rng.integers(1, 17)))
                else:
                    incomplete = True
                apt = str(int(rng.integers(1, 300))) if atype == "apartment" else None
            else:
                if rng.random() < 0.40:
                    landmark = random.choice(LANDMARKS)
                else:
                    incomplete = True
            lat = ZONES[zone][4] + float(rng.normal(0, 0.012))
            lon = ZONES[zone][5] + float(rng.normal(0, 0.015))
            aid = next_address
            next_address += 1
            cur.execute("INSERT INTO customer_addresses VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (aid, cid, zone, atype, street, building, entrance, floor, apt, landmark,
                         round(lat, 5), round(lon, 5), 0))
            customers[cid]["addresses"].append((aid, incomplete))
        return cid

    for d in range(N_DAYS):
        day = START_DATE + timedelta(days=d)
        dow = day.weekday()
        day_noise = float(rng.lognormal(0, 0.08))           # weather, events etc.
        trend = 1 + TREND_GROWTH * d / N_DAYS
        expected_day = BASE_ORDERS_PER_DAY * DOW_FACTOR[dow] * trend * day_noise

        # --- manual shifts for the day (not based on demand) ---
        n_shifts = SHIFTS_WEEKEND if dow >= 5 else SHIFTS_WEEKDAY
        on_shift = rng.choice(courier_ids, size=n_shifts, replace=False, p=activity)
        shift_of = {}
        for c in on_shift:
            c = int(c)
            start_h, end_h = SHIFT_TEMPLATES[int(rng.integers(0, len(SHIFT_TEMPLATES)))]
            shift_of[c] = (start_h, end_h)
            shift_id += 1
            shift_rows.append((shift_id, c, couriers[c]["zone"], day.isoformat(), start_h, end_h, "manual", "completed", "manager"))
        free_at = {c: datetime.combine(day, datetime.min.time()) + timedelta(hours=shift_of[c][0]) for c in shift_of}
        delivered_today = {c: 0 for c in shift_of}

        # --- orders of the day, in time order ---
        day_orders = []
        for hi, h in enumerate(hours):
            for z in zone_ids:
                factor = 1.0
                if z in CENTRAL_ZONES and h in (12, 13, 14):
                    factor = 1.25
                elif z not in CENTRAL_ZONES and h in (18, 19, 20, 21):
                    factor = 1.20
                lam = expected_day * hw[hi] * ZONES[z][6] * factor / 1.06
                for _ in range(int(rng.poisson(lam))):
                    minute = float(rng.uniform(0, 60))
                    day_orders.append((datetime.combine(day, datetime.min.time()) + timedelta(hours=h, minutes=minute), z))
        day_orders.sort()

        for created, zone in day_orders:
            order_id += 1
            # ---- customer (new or returning) ----
            p_new = 0.17 + 0.25 * math.exp(-order_id / 1500)
            pool = customers_by_zone[zone]
            if not pool or rng.random() < p_new:
                cust = new_customer(zone, created)
            else:
                w = np.array([customers[c]["weight"] for c in pool])
                cust = pool[int(rng.choice(len(pool), p=w / w.sum()))]
            addr_id, incomplete = random.choice(customers[cust]["addresses"])

            # ---- partner, channel, items ----
            if rng.random() < 0.55 and partners_by_zone[zone]:
                partner = random.choice(partners_by_zone[zone])
            else:
                partner = random.choice(restaurant_ids if rng.random() < 0.8 else list(partner_info))
            pinfo = partner_info[partner]
            channel = str(rng.choice(CHANNELS[0], p=CHANNELS[1]))
            payment = str(rng.choice(PAYMENTS[0], p=PAYMENTS[1]))
            n_items = int(rng.choice([1, 2, 3, 4], p=[0.30, 0.38, 0.22, 0.10])) if pinfo["cat"] == "restaurant" else int(rng.integers(3, 8))
            chosen = random.sample(pinfo["menu"], k=min(n_items, len(pinfo["menu"])))
            items_total = 0
            items_for_order = []
            for name, price in chosen:
                qty = 1 if rng.random() < 0.75 else 2
                items_total += qty * price
                items_for_order.append((name, qty, price))
            fee = ZONES[zone][3]
            h = created.hour
            peak = h in PEAK_HOURS

            # ---- manual dispatch (C6) ----
            dispatcher_delay = float(rng.uniform(2, 5)) + (float(rng.uniform(0, 5)) if peak else 0) + (1.0 if channel == "phone" else 0)
            ready_to_assign = created + timedelta(minutes=dispatcher_delay)
            on_now = [c for c, (s, e) in shift_of.items() if s <= h < e]
            if not on_now:
                on_now = list(shift_of)
            free_now = [c for c in on_now if free_at[c] <= ready_to_assign]
            if free_now:
                weights = np.array([couriers[c]["favour"] * (2.0 if couriers[c]["zone"] == zone else 1.0) for c in free_now])
                courier = free_now[int(rng.choice(len(free_now), p=weights / weights.sum()))]
                assigned = ready_to_assign
            else:
                courier = min(on_now, key=lambda c: free_at[c])          # courier shortage: wait
                assigned = max(ready_to_assign, free_at[courier])
            assign_wait = (assigned - created).total_seconds() / 60

            # ---- cancellations (C7) ----
            cancel_reason = None
            if assign_wait > 25 and rng.random() < 0.35:
                cancel_reason = "long_wait"
            elif rng.random() < 0.025:
                cancel_reason = random.choices(["customer_changed_mind", "partner_closed"], [0.6, 0.4])[0]

            # ---- address problem (C3, C5) ----
            p_addr = ZONES[zone][2] * (1.8 if incomplete else 0.7) * {"phone": 1.4, "web": 1.0, "app": 0.85}[channel]
            address_issue = rng.random() < p_addr
            if cancel_reason is None and address_issue and ZONES[zone][1] == "private_sector" and rng.random() < 0.06:
                cancel_reason = "address_not_found"

            status = "cancelled" if cancel_reason else "delivered"
            order_rows.append((order_id, cust, partner, addr_id, zone, channel, payment, ts(created),
                               items_total, fee, status, cancel_reason, None))
            for name, qty, price in items_for_order:
                item_id += 1
                item_rows.append((item_id, order_id, name, qty, price))

            if cancel_reason in ("long_wait", "customer_changed_mind", "partner_closed"):
                customers[cust]["weight"] *= 0.3                     # C9: less likely to return
                continue

            # ---- delivery simulation ----
            accepted = assigned + timedelta(minutes=float(rng.uniform(0.3, 2)))
            prep = pinfo["prep"] * float(rng.lognormal(0, 0.25)) * (1.15 if peak else 1.0) * 0.8 + 1   # +1 min: order reaches partner by phone
            ready = created + timedelta(minutes=prep)
            arrive = accepted + timedelta(minutes=float(rng.uniform(3, 8)))
            rest_wait = max(0.0, (ready - arrive).total_seconds() / 60)
            picked = max(arrive, ready) + timedelta(minutes=float(rng.uniform(1, 3)))
            vehicle = couriers[courier]["vehicle"]
            base_travel = {"foot": 13, "bike": 10, "car": 11}[vehicle]
            traffic = (6 if vehicle == "car" else 1) if peak else 0
            cross_zone = 6 if partner_info[partner]["zone"] != zone else 0
            travel = (base_travel + traffic + cross_zone) * float(rng.lognormal(0, 0.2))
            extra = float(rng.uniform(10, 25)) if address_issue else 0.0          # C4
            if cancel_reason == "address_not_found":
                delivery_id += 1
                delivery_rows.append((delivery_id, order_id, courier, ts(assigned), ts(accepted), ts(ready), ts(picked),
                                      None, PROMISED_MIN, None, None, None, "address_issue", "dispatcher"))
                free_at[courier] = picked + timedelta(minutes=travel + 25)
                customers[cust]["weight"] *= 0.3
                continue
            delivered = picked + timedelta(minutes=travel + float(rng.uniform(1, 3)) + extra)
            minutes = (delivered - created).total_seconds() / 60
            late = minutes > PROMISED_MIN
            if late:
                causes = {
                    "address_issue": extra if address_issue else -1,
                    "courier_shortage": assign_wait - 6,
                    "restaurant_delay": rest_wait,
                    "traffic": travel - base_travel,
                }
                reason = max(causes, key=causes.get)
            else:
                reason = "none"
            issue = None
            if address_issue and rng.random() < 0.7:
                issue = "address_issue"
            elif rng.random() < 0.01:
                issue = "customer_unreachable"
            delivery_id += 1
            delivery_rows.append((delivery_id, order_id, courier, ts(assigned), ts(accepted), ts(ready), ts(picked),
                                  ts(delivered), PROMISED_MIN, round(minutes, 1), int(late), reason, issue, "dispatcher"))
            free_at[courier] = delivered + timedelta(minutes=float(rng.uniform(3, 8)))
            delivered_today[courier] += 1

            # ---- review and return behaviour ----
            if late:
                customers[cust]["weight"] *= 0.4
            if rng.random() < REVIEW_PROB:
                if late:
                    rating = int(rng.choice([5, 4, 3, 2, 1], p=[0.15, 0.25, 0.27, 0.18, 0.15]))
                elif address_issue:
                    rating = int(rng.choice([5, 4, 3, 2, 1], p=[0.40, 0.35, 0.17, 0.05, 0.03]))
                else:
                    rating = int(rng.choice([5, 4, 3, 2, 1], p=[0.66, 0.24, 0.07, 0.02, 0.01]))
                if rating == 5:
                    customers[cust]["weight"] *= 1.15
                comment = None
                if rng.random() < 0.6:
                    if address_issue and rating <= 3:
                        comment = random.choice(REVIEW_TEXTS["address"])
                    elif late and rating <= 3:
                        comment = random.choice(REVIEW_TEXTS["late"])
                    elif rating >= 4:
                        comment = random.choice(REVIEW_TEXTS["good"])
                    else:
                        comment = random.choice(REVIEW_TEXTS["ok"])
                review_id += 1
                review_rows.append((review_id, order_id, cust, rating, comment,
                                    ts(delivered + timedelta(minutes=float(rng.uniform(5, 120))))))

    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", order_rows)
    cur.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", item_rows)
    cur.executemany("INSERT INTO deliveries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", delivery_rows)
    cur.executemany("INSERT INTO reviews VALUES (?,?,?,?,?,?)", review_rows)
    cur.executemany("INSERT INTO courier_shifts VALUES (?,?,?,?,?,?,?,?,?)", shift_rows)

    # ---------- state "right now" for the live demo ----------
    # Couriers online now: 2 per zone (by home zone), so the dispatcher gets recommendations.
    online = []
    for z in zone_ids:
        in_zone = [c for c in courier_ids if couriers[c]["zone"] == z]
        online += in_zone[:2]
    cur.executemany("UPDATE couriers SET is_online = 1 WHERE courier_id = ?", [(c,) for c in online])

    # A few 'new' orders waiting in the dispatcher queue (from repeat customers, so KPIs do not change).
    now = datetime.now().replace(microsecond=0)
    repeat_customers = [r[0] for r in cur.execute(
        "SELECT customer_id FROM orders GROUP BY customer_id HAVING COUNT(*) >= 3 ORDER BY customer_id LIMIT 3")]
    for i, cust in enumerate(repeat_customers[:N_DEMO_PENDING]):
        order_id += 1
        addr_id, zone = cur.execute("SELECT address_id, zone_id FROM customer_addresses WHERE customer_id=? LIMIT 1", (cust,)).fetchone()
        partner = partners_by_zone[zone][0] if partners_by_zone[zone] else 1
        name, price = partner_info[partner]["menu"][0]
        cur.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (order_id, cust, partner, addr_id, zone, "app", "kaspi", ts(now - timedelta(minutes=8 - 3 * i)),
                     price, ZONES[zone][3], "new", None, None))
        item_id += 1
        cur.execute("INSERT INTO order_items VALUES (?,?,?,?,?)", (item_id, order_id, name, 1, price))

    con.commit()
    con.execute("VACUUM")
    n = {t: cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
         ["zones", "customers", "customer_addresses", "partners", "couriers", "courier_shifts",
          "orders", "order_items", "deliveries", "reviews"]}
    con.close()
    print(f"Created {DB_PATH}")
    for t, c in n.items():
        print(f"  {t:<20} {c:>7}")


if __name__ == "__main__":
    main()
