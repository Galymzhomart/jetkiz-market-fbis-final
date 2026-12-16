"""Smoke tests: every Streamlit page runs without an exception (streamlit.testing.AppTest)."""
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["0_Welcome.py", "1_Create_Order.py", "2_Track_Order.py", "3_Feedback.py", "4_Dispatcher.py",
         "5_Courier.py", "6_Dashboard.py", "7_Demand_Forecast.py"]


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    copy = tmp_path / "test.db"
    shutil.copy(ROOT / "db" / "jetkiz.db", copy)
    monkeypatch.setenv("JETKIZ_DB", str(copy))


@pytest.mark.parametrize("page", PAGES)
def test_page_runs(page):
    at = AppTest.from_file(str(ROOT / "app" / "pages" / page), default_timeout=180)
    at.run()
    assert not at.exception, at.exception


def test_home_navigation_runs():
    at = AppTest.from_file(str(ROOT / "app" / "Home.py"), default_timeout=60)
    at.run()
    assert not at.exception


def test_create_order_page_blocks_incomplete_address():
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "1_Create_Order.py"), default_timeout=60)
    at.run()
    at.number_input[0].set_value(1)              # one item
    at.radio(key="atype").set_value("apartment")
    at.text_input(key="street").input("Abay ave")
    at.text_input(key="building").input("10")
    at.button(key="place").click()
    at.run()
    assert at.error, "an error must be shown when entrance/floor/apartment are missing"
    at.text_input(key="entrance").input("2")
    at.text_input(key="floor").input("5")
    at.text_input(key="apartment").input("41")
    at.button(key="place").click()
    at.run()
    assert at.success and "is created" in at.success[0].value
