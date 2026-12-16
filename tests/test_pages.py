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
    "manager": ["manager_dashboard", "manager_supply", "manager_crm", "manager_ai", "manager_users"],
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
