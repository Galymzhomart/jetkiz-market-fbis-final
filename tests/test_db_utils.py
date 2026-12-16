"""Tests for the prototype logic (run:  python -m pytest -q).

Each test works on a temporary copy of db/jetkiz.db, so the real demo database is not changed.
"""
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))


@pytest.fixture()
def con(tmp_path, monkeypatch):
    copy = tmp_path / "test.db"
    shutil.copy(ROOT / "db" / "jetkiz.db", copy)
    monkeypatch.setenv("JETKIZ_DB", str(copy))
    import db_utils
    c = db_utils.get_conn()
    yield c
    c.close()


GOOD_ADDRESS = {"zone_id": 7, "address_type": "private_house", "street": "Shugyla mkr", "building": "15",
                "landmark": "green gate, next to the school", "lat": 43.19, "lon": 76.80}


def test_address_validation_rules():
    import db_utils as db
    assert db.validate_address(GOOD_ADDRESS) == []
    flat = dict(GOOD_ADDRESS, address_type="apartment", landmark="")
    errors = db.validate_address(flat)
    assert any("Entrance" in e for e in errors) and any("Apartment" in e for e in errors)
    no_landmark = dict(GOOD_ADDRESS, landmark="")
    assert any("Landmark" in e for e in db.validate_address(no_landmark))
    outside = dict(GOOD_ADDRESS, lat=51.1, lon=71.4)          # Astana is not Almaty
    assert any("inside Almaty" in e for e in db.validate_address(outside))


def test_phone_validation():
    import db_utils as db
    assert db.validate_phone("+7 701 123 45 67")
    assert not db.validate_phone("87011234567")


def test_create_order_rejects_incomplete_address(con):
    import db_utils as db
    bad = dict(GOOD_ADDRESS, landmark="")
    with pytest.raises(ValueError):
        db.create_order(con, 1, 1, [("Plov", 1, 2800)], bad)


def test_full_order_flow_updates_kpis(con):
    import db_utils as db
    today = db.now_str()[:10]
    before = db.compute_kpis(con, today, today)
    cid = db.get_or_create_customer(con, "Test Customer", "+7 777 000 11 22")
    oid = db.create_order(con, cid, 13, [("Manti (5 pcs)", 2, 2400)], GOOD_ADDRESS)
    assert oid in db.new_orders_queue(con)["order_id"].tolist()

    rec = db.recommend_courier(con, oid)
    assert rec is not None and rec["same_zone"] == 1          # an online courier in zone 7 exists
    db.assign_courier(con, oid, int(rec["courier_id"]))
    assert db.advance_status(con, oid) == "accepted"
    assert db.advance_status(con, oid) == "picked_up"
    db.report_issue(con, oid, "address_issue")
    assert db.advance_status(con, oid) == "delivered"
    o = db.order_details(con, oid)
    assert o["delivered_at"] and o["is_late"] == 0 and o["delay_reason"] == "none"

    db.add_review(con, oid, 5, "Fast!")
    after = db.compute_kpis(con, today, today)
    assert (after["delivered"] or 0) == (before["delivered"] or 0) + 1
    assert after["avg_rating"] is not None


def test_recommendation_prefers_free_courier_in_same_zone(con):
    import db_utils as db
    oid = db.create_order(con, 1, 13, [("Samsa", 1, 650)], GOOD_ADDRESS)
    first = db.recommend_courier(con, oid)
    db.assign_courier(con, oid, int(first["courier_id"]))
    oid2 = db.create_order(con, 1, 13, [("Samsa", 1, 650)], GOOD_ADDRESS)
    second = db.recommend_courier(con, oid2)
    assert second["courier_id"] != first["courier_id"]       # busy courier is not recommended again


def test_cannot_assign_twice_or_review_undelivered(con):
    import db_utils as db
    oid = db.create_order(con, 1, 13, [("Samsa", 1, 650)], GOOD_ADDRESS)
    with pytest.raises(ValueError):
        db.add_review(con, oid, 4, "too early")
    rec = db.recommend_courier(con, oid)
    db.assign_courier(con, oid, int(rec["courier_id"]))
    with pytest.raises(ValueError):
        db.assign_courier(con, oid, int(rec["courier_id"]))


def test_historical_kpis_are_reasonable(con):
    import db_utils as db
    k = db.compute_kpis(con, "2026-09-01", "2026-11-30")
    assert k["orders"] > 10000
    assert 0.6 < k["on_time_rate"] < 0.85
    assert 0.03 < k["address_delay_share"] < 0.12
    assert 0.5 < k["repeat_customer_rate"] < 0.95


def test_shift_plan_saved(con):
    import pandas as pd
    import db_utils as db
    plan = pd.DataFrame({"zone_id": [1, 1, 2], "hour": [12, 13, 12], "couriers": [2, 3, 1]})
    assert db.save_shift_plan(con, plan, "2026-12-10", "tester") == 6
    assert db.save_shift_plan(con, plan, "2026-12-10", "tester") == 6     # re-approval replaces, not duplicates
    n = con.execute("SELECT COUNT(*) FROM courier_shifts WHERE source='ai_plan' AND shift_date='2026-12-10'").fetchone()[0]
    assert n == 6


def test_couriers_needed_rule():
    sys.path.insert(0, str(ROOT / "ai"))
    import forecast as F
    assert F.couriers_needed(0.1) == 0
    assert F.couriers_needed(3) == 1
    assert F.couriers_needed(3.1) == 2
    assert F.couriers_needed(5, buffer=0.2) == 2
