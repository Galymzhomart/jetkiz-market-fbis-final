"""Tests for the Jetkiz Market business logic (no UI). Run: pytest"""
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in ("app", "db", "ai"):
    sys.path.insert(0, str(ROOT / p))
import db_utils as db  # noqa: E402
import generate_data  # noqa: E402

GOOD_CARD = "4242 4242 4242 4242"
ADDR = {"zone_id": 1, "address_type": "apartment", "street": "Abay ave", "building": "10", "entrance": "2", "floor": "5",
        "apartment": "33", "landmark": "", "lat": 43.25, "lon": 76.92}


@pytest.fixture(scope="session")
def base_db(tmp_path_factory):
    return generate_data.generate(tmp_path_factory.mktemp("db") / "base.db")


@pytest.fixture()
def con(base_db, tmp_path):
    copy = tmp_path / "t.db"
    shutil.copy(base_db, copy)
    c = sqlite3.connect(copy)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    yield c
    c.close()


def pid(con, name):
    return con.execute("SELECT product_id FROM products WHERE name = ?", (name,)).fetchone()[0]


def test_at_least_20_records_in_main_tables(con):
    for t in ("products", "suppliers", "customers", "orders", "order_items", "stock_movements", "couriers", "users"):
        assert con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] >= 20, t
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 3000


def test_inventory_equals_movement_ledger(con):
    bad = con.execute("""SELECT p.name FROM products p JOIN inventory i USING(product_id)
                         WHERE i.on_hand != (SELECT SUM(qty) FROM stock_movements m WHERE m.product_id = p.product_id)""").fetchall()
    assert bad == []


def test_demo_data_has_low_stock_and_eggs_above_reorder_point(con):
    low = db.low_stock(con)
    assert 3 <= len(low) <= 5
    eggs = con.execute("SELECT i.on_hand - i.reserved a, p.reorder_point r FROM products p JOIN inventory i USING(product_id) "
                       "WHERE p.name = 'Eggs (10 pcs)'").fetchone()
    assert 0 < eggs["a"] - eggs["r"] <= 8


def test_order_writes_off_stock_and_updates_sales(con):
    eggs = pid(con, "Eggs (10 pcs)")
    before = db.available_qty(con, eggs)
    k0 = db.compute_kpis(con, db.today_str(), db.today_str())
    oid = db.place_order(con, 1, {eggs: 3}, ADDR, "test_card", GOOD_CARD)
    assert db.available_qty(con, eggs) == before - 3
    m = con.execute("SELECT movement_type, qty FROM stock_movements WHERE ref_type='order' AND ref_id=?", (oid,)).fetchone()
    assert (m["movement_type"], m["qty"]) == ("sale", -3)
    k1 = db.compute_kpis(con, db.today_str(), db.today_str())
    assert k1["orders"] == k0["orders"] + 1 and k1["revenue_kzt"] > k0["revenue_kzt"]
    assert con.execute("SELECT status FROM orders WHERE order_id=?", (oid,)).fetchone()[0] == "paid"
    p = con.execute("SELECT card_last4, status, test_mode FROM payments WHERE order_id=?", (oid,)).fetchone()
    assert tuple(p) == ("4242", "paid", 1)


def test_cannot_buy_more_than_in_stock(con):
    eggs = pid(con, "Eggs (10 pcs)")
    have = db.available_qty(con, eggs)
    with pytest.raises(ValueError, match="Not enough stock"):
        db.place_order(con, 1, {eggs: have + 1}, ADDR, "kaspi_sim")
    assert db.available_qty(con, eggs) == have


def test_wrong_test_card_is_declined_and_nothing_is_saved(con):
    n = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    with pytest.raises(ValueError, match="declined"):
        db.place_order(con, 1, {pid(con, "Milk 1 L"): 1}, ADDR, "test_card", "1111 2222 3333 4444")
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == n


def test_incomplete_address_is_rejected(con):
    bad = dict(ADDR, entrance="", floor="")
    with pytest.raises(ValueError, match="Entrance"):
        db.place_order(con, 1, {pid(con, "Milk 1 L"): 1}, bad, "cash")
    house = dict(ADDR, address_type="private_house", landmark="")
    assert any("Landmark" in e for e in db.validate_address(house))


def test_customer_groups_and_promo(con):
    assert con.execute("SELECT segment FROM customers WHERE customer_id=2").fetchone()[0] == "At risk"
    promo = db.customer_promo(con, 2)
    assert promo["code"] == "COMEBACK15" and promo["discount_pct"] == 15
    assert db.customer_promo(con, 1) is None or db.customer_promo(con, 1)["code"] != "COMEBACK15"
    milk = pid(con, "Milk 1 L")
    q = db.quote(con, 2, {milk: 2}, 1)
    assert q["discount"] == round(2 * 520 * 0.15)
    before = db.promo_usage(con).set_index("code").loc["COMEBACK15", "times_used"]
    oid = db.place_order(con, 2, {milk: 2}, ADDR, "kaspi_sim")
    o = con.execute("SELECT promo_code, discount_kzt FROM orders WHERE order_id=?", (oid,)).fetchone()
    assert o["promo_code"] == "COMEBACK15" and o["discount_kzt"] == q["discount"]
    assert db.promo_usage(con).set_index("code").loc["COMEBACK15", "times_used"] == before + 1
    assert con.execute("SELECT segment FROM customers WHERE customer_id=2").fetchone()[0] != "At risk"


def test_segment_rules():
    assert db.segment_for(0, 0, None) == "New"
    assert db.segment_for(1, 5000, 3) == "New"
    assert db.segment_for(5, 20000, 3) == "Regular"
    assert db.segment_for(25, 200000, 3) == "VIP"
    assert db.segment_for(25, 200000, 45) == "At risk"


def test_full_process_to_delivery_and_review(con):
    oid = db.place_order(con, 1, {pid(con, "Milk 1 L"): 1}, ADDR, "cash")
    with pytest.raises(ValueError):
        db.assign_courier(con, oid, 1)                       # not packed yet
    assert db.advance_order(con, oid, "paid") == "packing"
    assert db.advance_order(con, oid, "packing") == "ready"
    rec = db.recommend_courier(con, oid)
    assert rec is not None
    db.assign_courier(con, oid, rec["courier_id"])
    db.courier_pick_up(con, oid)
    db.courier_deliver(con, oid)
    o = db.order_details(con, oid)
    assert o["status"] == "delivered" and o["delivery_minutes"] is not None
    steps = db.order_timeline(con, oid)
    assert all(t is not None for _, t in steps)
    assert con.execute("SELECT status FROM payments WHERE order_id=?", (oid,)).fetchone()[0] == "paid"
    db.add_review(con, oid, 5, "ok")


def test_cancel_returns_stock(con):
    eggs = pid(con, "Eggs (10 pcs)")
    before = db.available_qty(con, eggs)
    oid = db.place_order(con, 1, {eggs: 2}, ADDR, "kaspi_sim")
    db.cancel_order(con, oid)
    assert db.available_qty(con, eggs) == before


def test_login_and_password_hash(con):
    assert db.authenticate(con, "manager1", "manager123")["role"] == "manager"
    assert db.authenticate(con, "customer2", "customer123")["customer_id"] == 2
    assert db.authenticate(con, "manager1", "wrong") is None
    h = con.execute("SELECT password_hash FROM users WHERE username='staff1'").fetchone()[0]
    assert "staff123" not in h and len(h) == 64


def test_register_customer(con):
    u = db.register_customer(con, "Test User", "+7 777 111 22 33", "newuser", "secret1")
    assert u["role"] == "customer" and u["customer_id"]
    with pytest.raises(ValueError):
        db.register_customer(con, "Test User", "+7 777 111 22 33", "newuser2", "secret1")


def test_reorder_flow_demo_story(con):
    eggs = pid(con, "Eggs (10 pcs)")
    n_low = db.low_stock_count(con)
    db.place_order(con, 2, {eggs: 8}, ADDR, "test_card", GOOD_CARD)
    assert db.low_stock_count(con) == n_low + 1                      # alert appears
    sug = db.reorder_suggestions(con)
    row = sug[sug["product_id"] == eggs].iloc[0]
    assert row["suggested_qty"] > 0 and row["supplier"]
    po = db.create_purchase_order(con, int(row["supplier_id"]), [(eggs, int(row["suggested_qty"]), int(row["unit_cost_kzt"]))], "manager1")
    assert db.purchase_orders(con).iloc[0]["status"] == "draft"
    sug2 = db.reorder_suggestions(con)
    assert eggs not in sug2["product_id"].tolist() if len(sug2) else True    # covered by the open PO
    with pytest.raises(ValueError):
        db.receive_po(con, po, "staff1")                               # must be sent first
    db.mark_po_sent(con, po)
    db.receive_po(con, po, "staff1")
    assert db.low_stock_count(con) == n_low                            # alert disappears
    assert db.purchase_orders(con).iloc[0]["status"] == "received"


def test_forecast_feeds_reorder(con):
    import forecast
    fc = forecast.forecast_demand(con, horizon=21)
    assert set(fc.columns) >= {"date", "product_id", "forecast", "baseline"} and (fc["forecast"] >= 0).all()
    d = forecast.forecast_dict(fc)
    sug = db.reorder_suggestions(con, d)
    assert len(sug) >= 3 and (sug["forecast_source"] == "AI forecast").all()
    res = forecast.evaluate(con)
    assert res["mae_model"] > 0 and res["mae_baseline"] > 0


def test_reset_after_long_uptime_and_ai_guard(tmp_path):
    """Regression (cloud): module-level dates were frozen at server start, so after a reset the newest days had no sales
    and the AI forecast was tiny (Order quantity 0). Generator must use today's date; a too-low AI forecast is replaced."""
    import sqlite3
    from datetime import date, timedelta
    import generate_data
    import forecast
    generate_data.HISTORY_END = date.today() - timedelta(days=9)          # simulate a server started 8 days ago
    generate_data.HISTORY_START = generate_data.HISTORY_END - timedelta(days=90)
    p = generate_data.generate(tmp_path / "m.db")
    con = sqlite3.connect(p); con.row_factory = sqlite3.Row
    last = con.execute("SELECT MAX(substr(created_at,1,10)) FROM stock_movements WHERE movement_type='sale'").fetchone()[0]
    assert last == (date.today() - timedelta(days=1)).isoformat()
    fd = forecast.forecast_dict(forecast.forecast_demand(con))
    ok = db.reorder_suggestions(con, fd)
    assert len(ok) >= 3 and (ok["suggested_qty"] > 0).all()
    tiny = {pid: [0.4] * 21 for pid in fd}                                 # a broken, far too low AI forecast
    g = db.reorder_suggestions(con, tiny)
    assert (g["forecast_source"] == "last 28 days average").all() and (g["suggested_qty"] > 0).all()
