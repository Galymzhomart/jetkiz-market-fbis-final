"""Smoke test: every page of every role renders without an exception; roles are enforced on the page itself."""
import shutil
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
for p in ("app", "db", "ai"):
    sys.path.insert(0, str(ROOT / p))

PAGES = {
    "customer": ["customer_shop", "customer_cart", "customer_orders", "customer_profile"],
    "staff": ["staff_picking", "staff_dispatch", "staff_warehouse"],
    "manager": ["manager_dashboard", "manager_supply", "manager_crm", "manager_ai", "manager_users", "manager_demo"],
}
USERS = {"customer": ("customer2", 2), "staff": ("staff1", None), "manager": ("manager1", None)}


@pytest.fixture(scope="module")
def dbfile(tmp_path_factory):
    import generate_data
    p = generate_data.generate(tmp_path_factory.mktemp("pages") / "pages.db")
    import os
    os.environ["JETKIZ_DB"] = str(p)
    yield p
    os.environ.pop("JETKIZ_DB", None)


def run_page(page, role, dbfile):
    name, cid = USERS[role]
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
    at.session_state["user"] = {"user_id": 1, "username": name, "role": role, "customer_id": cid, "display_name": name}
    if role == "customer":
        at.session_state["cart"] = {1: 2}
    at.run()
    at.switch_page(f"app/pages/{page}.py")
    return at.run()


@pytest.mark.parametrize("role,page", [(r, p) for r, ps in PAGES.items() for p in ps])
def test_page_renders_for_its_role(role, page, dbfile):
    at = run_page(page, role, dbfile)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("role,page", [("customer", "manager_dashboard"), ("staff", "manager_supply"), ("manager", "staff_picking"),
                                       ("customer", "staff_warehouse"), ("staff", "customer_shop")])
def test_wrong_role_is_blocked_on_the_page(role, page, dbfile):
    # even if someone reaches the page script directly (not through the menu), the page checks the role itself
    name, cid = USERS[role]
    at = AppTest.from_file(str(ROOT / "app" / "pages" / f"{page}.py"), default_timeout=60)
    at.session_state["user"] = {"user_id": 1, "username": name, "role": role, "customer_id": cid, "display_name": name}
    at.run()
    assert any("Access denied" in e.value for e in at.error)


def test_reset_demo_data_restores_story(dbfile):
    import sqlite3
    db_utils = sys.modules["db_utils"]
    c = sqlite3.connect(dbfile)
    c.row_factory = sqlite3.Row
    eggs = c.execute("SELECT product_id FROM products WHERE name='Eggs (10 pcs)'").fetchone()[0]
    addr = {"zone_id": 1, "address_type": "apartment", "street": "Abay", "building": "1", "entrance": "1", "floor": "1",
            "apartment": "1", "landmark": "", "lat": 43.25, "lon": 76.92}
    db_utils.place_order(c, 2, {eggs: 8}, addr, "kaspi_sim")
    assert c.execute("SELECT segment FROM customers WHERE customer_id=2").fetchone()[0] != "At risk"
    c.close()
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "manager_demo.py"), default_timeout=90)
    at.session_state["user"] = {"user_id": 4, "username": "manager1", "role": "manager", "customer_id": None, "display_name": "m"}
    at.run()
    assert at.button[0].disabled                         # needs the checkbox first
    at.checkbox[0].check().run()
    at.button[0].click().run()
    assert not at.exception
    c = sqlite3.connect(dbfile)
    c.row_factory = sqlite3.Row
    assert c.execute("SELECT segment FROM customers WHERE customer_id=2").fetchone()[0] == "At risk"
    assert db_utils.customer_promo(c, 2)["code"] == "COMEBACK15"
    r = c.execute("SELECT i.on_hand - i.reserved a, p.reorder_point r FROM products p JOIN inventory i USING(product_id) "
                  "WHERE p.name='Eggs (10 pcs)'").fetchone()
    assert 0 < r["a"] - r["r"] <= 8
    c.close()


def _all_text(at):
    return " ".join(str(getattr(e, "value", "")) for e in list(at.markdown) + list(at.caption) + list(at.text) + list(at.success) + list(at.info))


@pytest.mark.parametrize("role,page", [(r, p) for r, ps in PAGES.items() for p in ps])
def test_no_stray_magic_output(role, page, dbfile):
    # Streamlit "magic" prints any bare expression; a ternary like `st.x() if a else st.y()` would dump DeltaGenerator docs
    at = run_page(page, role, dbfile)
    assert "DeltaGenerator" not in _all_text(at)


def test_dispatch_empty_board_shows_only_success(dbfile, tmp_path):
    import sqlite3
    empty = tmp_path / "empty.db"
    shutil.copy(dbfile, empty)
    con = sqlite3.connect(empty)
    con.execute("DELETE FROM order_status_history WHERE order_id IN (SELECT order_id FROM orders WHERE status IN ('ready','out_for_delivery'))")
    con.execute("UPDATE orders SET status='delivered' WHERE status IN ('ready','out_for_delivery')")
    con.commit(); con.close()
    import os
    old = os.environ["JETKIZ_DB"]; os.environ["JETKIZ_DB"] = str(empty)
    try:
        at = run_page("staff_dispatch", "staff", empty)
    finally:
        os.environ["JETKIZ_DB"] = old
    assert not at.exception
    assert "DeltaGenerator" not in _all_text(at)
    assert any("No active orders" in s.value for s in at.success)
