"""End-to-end demo story with Playwright (desktop + phone viewport). Saves screenshots to screenshots/.

Usage:  python tests/e2e_demo.py [http://localhost:8601]
The app must be running on a COPY of the database (set JETKIZ_DB), because the story creates real rows.
"""
import re
import sqlite3
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8601"
DB = Path(sys.argv[2]) if len(sys.argv) > 2 else None
SHOTS = Path(__file__).resolve().parents[1] / "screenshots"
SHOTS.mkdir(exist_ok=True)


def login(page, user, pw):
    page.goto(URL)
    page.get_by_label("Username").first.fill(user)
    page.get_by_label("Password").first.fill(pw)
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Log in").first.click() if page.get_by_role("button", name="Log in").count() else None
    page.wait_for_timeout(2500)


def nav(page, title):
    """Open a page from the sidebar menu (on a phone the sidebar must be opened first)."""
    link = page.get_by_role("link", name=re.compile(title))
    if not link.first.is_visible():
        page.locator('[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"]').first.click()
        page.wait_for_timeout(500)
    link.first.click()
    page.wait_for_timeout(2500)


def stock(name):
    if not DB:
        return None
    c = sqlite3.connect(DB)
    r = c.execute("SELECT i.on_hand-i.reserved, p.reorder_point FROM products p JOIN inventory i USING(product_id) WHERE p.name=?", (name,)).fetchone()
    low = c.execute("SELECT COUNT(*) FROM products p JOIN inventory i USING(product_id) WHERE i.on_hand-i.reserved<=p.reorder_point").fetchone()[0]
    c.close()
    return r, low


with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ---------------- 1. customer2 on a PHONE ----------------
    phone = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    p = phone.new_page()
    p.goto(URL)
    p.wait_for_timeout(2500)
    p.screenshot(path=SHOTS / "01_login_mobile.png")
    p.get_by_label("Username").first.fill("customer2")
    p.get_by_label("Password").first.fill("customer123")
    p.get_by_role("button", name="Log in").first.click()
    p.wait_for_timeout(3000)
    expect(p.get_by_text("COMEBACK15").first).to_be_visible()
    p.screenshot(path=SHOTS / "02_shop_promo_mobile.png")
    print("stock before:", stock("Eggs (10 pcs)"))
    p.get_by_placeholder("milk, bread, eggs…").fill("Eggs")
    p.keyboard.press("Enter")
    p.wait_for_timeout(2000)
    expect(p.get_by_text(re.compile(r"Only \d+ left")).first).to_be_visible()
    p.screenshot(path=SHOTS / "03_eggs_only_n_left_mobile.png")
    p.get_by_role("button", name=re.compile("Add")).first.click()
    p.wait_for_timeout(1500)
    p.get_by_role("link", name=re.compile("Open cart")).first.click()
    p.wait_for_timeout(2500)
    q = p.get_by_label("Qty").first
    q.fill("8")
    q.press("Enter")
    p.wait_for_timeout(2000)
    p.screenshot(path=SHOTS / "04_cart_mobile.png", full_page=True)
    expect(p.get_by_text("COMEBACK15").first).to_be_visible()
    # wrong card is declined
    p.get_by_text("Test card").first.click()
    p.get_by_placeholder("4242 4242 4242 4242").fill("1111 2222 3333 4444")
    p.get_by_placeholder("4242 4242 4242 4242").press("Enter")
    p.wait_for_timeout(500)
    p.get_by_role("button", name=re.compile(r"^Pay")).click()
    p.wait_for_timeout(2000)
    expect(p.get_by_text(re.compile("declined"))).to_be_visible()
    p.screenshot(path=SHOTS / "05_card_declined_mobile.png", full_page=True)
    p.get_by_placeholder("4242 4242 4242 4242").fill("4242 4242 4242 4242")
    p.get_by_placeholder("4242 4242 4242 4242").press("Enter")
    p.wait_for_timeout(500)
    p.get_by_role("button", name=re.compile(r"^Pay")).click()
    p.wait_for_timeout(3000)
    expect(p.get_by_text(re.compile(r"Order #\d+ is paid"))).to_be_visible()
    p.screenshot(path=SHOTS / "06_order_paid_mobile.png")
    print("stock after payment:", stock("Eggs (10 pcs)"))
    p.get_by_role("link", name=re.compile("Track my order")).click()
    p.wait_for_timeout(2500)
    p.screenshot(path=SHOTS / "07_tracking_mobile.png", full_page=True)
    order_id = int(re.search(r"#(\d+)", p.get_by_text(re.compile(r"^#\d+ ·")).first.inner_text()).group(1))
    print("order", order_id)

    # ---------------- 2. staff1 on desktop ----------------
    desk = b.new_context(viewport={"width": 1366, "height": 850})
    s = desk.new_page()
    login(s, "staff1", "staff123")
    s.get_by_role("button", name=re.compile("Refresh")).first.click()
    s.wait_for_timeout(1500)
    s.screenshot(path=SHOTS / "08_staff_packing_queue.png")
    s.get_by_role("button", name="▶ Start packing").first.click()
    s.wait_for_timeout(2000)
    s.get_by_role("tab", name=re.compile("2. Packing")).click()
    s.wait_for_timeout(800)
    s.get_by_role("button", name=re.compile("Packed")).first.click()
    s.wait_for_timeout(2000)
    nav(s, "Couriers")
    s.get_by_role("button", name="Assign recommended courier").first.click()
    s.wait_for_timeout(2000)
    s.screenshot(path=SHOTS / "09_staff_courier_assigned.png")
    s.get_by_role("tab", name="Courier screen").click()
    s.wait_for_timeout(3000)
    s.get_by_role("button", name=re.compile("Picked up")).first.click()
    s.wait_for_timeout(3000)
    expect(s.get_by_role("button", name=re.compile("Delivered")).first).to_be_visible()
    s.get_by_role("button", name=re.compile("Delivered")).first.click()
    s.wait_for_timeout(3000)
    s.screenshot(path=SHOTS / "10_staff_courier_screen.png")
    nav(s, "Warehouse")
    s.screenshot(path=SHOTS / "11_staff_warehouse_low_stock.png", full_page=True)
    expect(s.get_by_text(re.compile("LOW STOCK")).first).to_be_visible()
    expect(s.get_by_text(re.compile(r"Eggs \(10 pcs\)")).first).to_be_visible()
    print("stock after delivery:", stock("Eggs (10 pcs)"))

    # ---------------- 3. manager1 ----------------
    mg = b.new_context(viewport={"width": 1366, "height": 900})
    m = mg.new_page()
    login(m, "manager1", "manager123")
    m.wait_for_timeout(2500)
    m.screenshot(path=SHOTS / "12_manager_dashboard.png", full_page=True)
    expect(m.get_by_text("Today (live)")).to_be_visible()
    nav(m, "Supply chain")
    m.get_by_role("tab", name=re.compile("Reorder")).click()
    m.wait_for_timeout(6000)
    m.screenshot(path=SHOTS / "13_manager_reorder.png", full_page=True)
    m.locator(".st-key-po_9 button").click()          # product_id 9 = Eggs (10 pcs)
    m.wait_for_timeout(2500)
    m.get_by_role("tab", name=re.compile("Purchase orders")).click()
    m.wait_for_timeout(1000)
    m.get_by_role("button", name=re.compile("Mark as sent")).first.click()
    m.wait_for_timeout(2000)
    m.screenshot(path=SHOTS / "14_manager_po_sent.png", full_page=True)
    nav(m, "CRM")
    m.wait_for_timeout(1500)
    m.screenshot(path=SHOTS / "15_manager_crm.png", full_page=True)
    nav(m, "AI demand")
    m.wait_for_timeout(8000)
    m.screenshot(path=SHOTS / "16_manager_ai.png", full_page=True)

    # ---------------- 4. staff receives the delivery ----------------
    nav(s, "Packing")
    nav(s, "Warehouse")
    s.get_by_role("button", name=re.compile("Receive goods")).first.click()
    s.wait_for_timeout(2500)
    s.screenshot(path=SHOTS / "17_staff_received_alert_gone.png", full_page=True)
    print("stock after PO received:", stock("Eggs (10 pcs)"))

    # ---------------- 5. role protection ----------------
    login_c = b.new_context(viewport={"width": 390, "height": 844}).new_page()
    login(login_c, "customer1", "customer123")
    print("customer1 menu:", [l.inner_text() for l in login_c.get_by_role("link").all()][:8])
    b.close()
print("E2E OK")
