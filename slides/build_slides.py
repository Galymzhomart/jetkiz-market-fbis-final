"""Build the 3 final slides -> slides/Jetkiz_Market_Final.pptx (python-pptx).

Numbers about our own system (late orders, at-risk customers, ...) are read from the database, not typed by hand.
Everything else is an ESTIMATE and is marked "est." Competitor facts are qualitative and kept to facts that are public.

Run:  python slides/build_slides.py
"""
import sqlite3
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import db_utils  # noqa: E402

GREEN, DARK, LIGHT, AMBER, GREY, RED = (RGBColor(0x1F, 0x7A, 0x4D), RGBColor(0x1B, 0x2A, 0x24), RGBColor(0xF4, 0xF7, 0xF2),
                                        RGBColor(0xF2, 0xA9, 0x00), RGBColor(0x6B, 0x75, 0x70), RGBColor(0xC0, 0x39, 0x2B))
WHITE = RGBColor(255, 255, 255)
FONT = "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)


def box(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.06
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1.25)
    s.shadow.inherit = False
    return s


def text(slide, x, y, w, h, runs, size=18, color=DARK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """runs: str or list of paragraphs; a paragraph is a str or a list of (text, {bold,color,size}) tuples."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        for part in ([(para, {})] if isinstance(para, str) else para):
            t, fmt = part
            r = p.add_run()
            r.text = t
            r.font.name = FONT
            r.font.size = Pt(fmt.get("size", size))
            r.font.bold = fmt.get("bold", bold)
            r.font.color.rgb = fmt.get("color", color)
    return tb


def base(title, subtitle, n):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = LIGHT
    box(s, 0, 0, 13.333, 0.18, fill=GREEN, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.6, 0.35, 10.5, 0.8, title, size=34, bold=True)
    text(s, 0.6, 1.08, 11.5, 0.45, subtitle, size=17, color=GREY)
    text(s, 10.6, 0.4, 2.2, 0.4, "🛒 Jetkiz Market", size=15, color=GREEN, bold=True, align=PP_ALIGN.RIGHT)
    text(s, 11.8, 7.05, 1.2, 0.3, f"{n} / 3", size=12, color=GREY, align=PP_ALIGN.RIGHT)
    text(s, 0.6, 7.05, 9, 0.3, "Fictional composite company · synthetic data · estimates are marked “est.”", size=11, color=GREY)
    return s


def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


# ------------------------------------------------------------ numbers from our own (synthetic) database
con = sqlite3.connect(db_utils.db_path() if db_utils.db_path().exists() else db_utils.ensure_db())
late_pct = con.execute("SELECT 100.0*AVG(is_late) FROM deliveries").fetchone()[0]
addr_share = con.execute("SELECT 100.0*SUM(delay_reason='address_issue')/SUM(is_late) FROM deliveries WHERE is_late=1").fetchone()[0]
avg_min = con.execute("SELECT AVG(delivery_minutes) FROM deliveries").fetchone()[0]
n_orders = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
n_cust = con.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
n_risk = con.execute("SELECT COUNT(*) FROM customers WHERE segment='At risk'").fetchone()[0]
n_prod = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
n_low = con.execute("SELECT COUNT(*) FROM products p JOIN inventory i USING(product_id) WHERE i.on_hand-i.reserved<=p.reorder_point").fetchone()[0]
short_lines = con.execute("SELECT COUNT(*) FROM reviews WHERE comment LIKE '%out of stock%' OR comment LIKE '%Missing item%' OR comment LIKE '%Не хватило%'").fetchone()[0]

# ============================================================ SLIDE 1: company and problems
s = base("Jetkiz Market: fast groceries from our own dark store",
         "Almaty · own warehouse with ~60 products · ~8 main suppliers · 30+ couriers · packers, dispatcher, manager", 1)
box(s, 0.6, 1.75, 12.1, 1.0, fill=GREEN)
text(s, 0.85, 1.8, 11.6, 0.9, [[("“Our work is slow, our customers are not satisfied with our service and our competitors are growing.”",
                                  {"bold": True, "color": WHITE, "size": 22})], [("— the client (course task)", {"color": WHITE, "size": 14})]],
     anchor=MSO_ANCHOR.MIDDLE)
cards = [
    ("1", "Slow manual work", "WhatsApp + Excel orders, packing by memory.",
     [("~10–15 min", "of staff time per order today (est.)"), ("< 3 min", "with picking list and statuses (est.)")],
     "Order process with a status and a time for every step"),
    ("2", "Products run out", "No alert, reorder is late, customers get refusals.",
     [(f"{n_low} of {n_prod}", "products at or below reorder point in our demo"), ("1 click", "from alert to purchase order")],
     "Low-stock alert + AI reorder suggestion + suppliers"),
    ("3", "Customers leave", "No personal offers; late orders because of unclear addresses.",
     [(f"{n_risk} of {n_cust}", "customers “At risk” (30+ days no order)"), (f"{late_pct:.0f}% late", f"orders; {addr_share:.0f}% of them address problems")],
     "CRM groups + promo COMEBACK15 + address check"),
]
for i, (num, head, sub, nums, fix) in enumerate(cards):
    x = 0.6 + i * 4.1
    box(s, x, 3.0, 3.9, 3.85, fill=WHITE, line=RGBColor(0xDD, 0xE5, 0xDD))
    box(s, x + 0.2, 3.18, 0.5, 0.5, fill=AMBER, shape=MSO_SHAPE.OVAL)
    text(s, x + 0.2, 3.2, 0.5, 0.45, num, size=20, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.85, 3.15, 2.95, 0.55, head, size=21, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.2, 3.78, 3.5, 0.6, sub, size=14, color=GREY)
    for j, (big, small) in enumerate(nums):
        text(s, x + 0.2, 4.4 + j * 0.78, 3.55, 0.78, [[(big, {"bold": True, "size": 24, "color": GREEN})], [(small, {"size": 12, "color": GREY})]])
    box(s, x + 0.2, 6.0, 3.5, 0.7, fill=LIGHT)
    text(s, x + 0.28, 6.02, 3.35, 0.66, [[("System fix: ", {"bold": True, "size": 12, "color": GREEN}), (fix, {"size": 12})]], anchor=MSO_ANCHOR.MIDDLE)
notes(s, (
    "Hello. We are Jetkiz Market. We are a small grocery delivery service in Almaty. We have our own dark store, so we keep our own products. "
    "This company is a composite example, and the data is synthetic.\n"
    "The client told us: our work is slow, our customers are not satisfied, and our competitors are growing. "
    "We found three problems.\n"
    "One: orders are slow, because staff use WhatsApp and Excel. Our teammate worked as a courier in Almaty: about 25 orders in an 8-hour shift, "
    "about 3 orders per hour. Time per order is our estimate.\n"
    "Two: products run out. Customers get a refusal, and nobody orders from suppliers in time. "
    f"In our demo data, {n_low} products are already at the reorder point.\n"
    f"Three: customers leave. In our data, {n_risk} of {n_cust} customers did not order for 30 days, and {late_pct:.0f} percent of orders are late. "
    "Many late orders come from unclear addresses.\n"
    "Our system answers each problem: statuses for every order, a low-stock alert with AI reorder, and CRM groups with a personal promo."))

# ============================================================ SLIDE 2: competitors
s = base("Competitors in Almaty: where we are different",
         "Qualitative comparison from public sources · ✓ yes · ~ partly · n/a = not public (internal process)", 2)
cols = ["Feature", "Jetkiz Market", "Arbuz.kz", "Wolt Market", "Our advantage = feature in the system"]
widths = [2.7, 1.4, 1.95, 1.95, 4.1]
rows = [
    ("Fast delivery (≤ 45 min)", "✓", "~ 1-hour express, time slots", "✓ 20–60 min", "Packing queue + courier recommendation (same zone, least busy)"),
    ("Own stock, linked to orders", "✓", "✓ own warehouses", "✓ own dark stores", "Order → stock write-off → low-stock alert, one database"),
    ("Automatic reorder from forecast", "✓ (manager approves)", "n/a", "n/a", "AI demand forecast → reorder quantity → purchase order"),
    ("Address check before ordering", "✓ required details", "~ address only", "~ address + delivery notes", "Entrance, floor, flat or landmark are required"),
    ("Personal promo for a customer group", "✓", "~ loyalty bonuses, subscription", "~ promo campaigns, Wolt+", "CRM group “At risk” → COMEBACK15 shown and applied"),
    ("Live order tracking", "✓", "~ status notifications", "✓", "Status timeline with time of every step"),
]
x0, y0 = 0.6, 1.65
cx = x0
for c, w in zip(cols, widths):
    box(s, cx, y0, w - 0.06, 0.5, fill=GREEN if c != "Jetkiz Market" else AMBER)
    text(s, cx, y0, w - 0.06, 0.5, c, size=14, bold=True, color=WHITE if c != "Jetkiz Market" else DARK, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    cx += w
for r, row in enumerate(rows):
    y = y0 + 0.6 + r * 0.7
    cx = x0
    for c, (val, w) in enumerate(zip(row, widths)):
        box(s, cx, y, w - 0.06, 0.64, fill=WHITE if c != 1 else RGBColor(0xFF, 0xF4, 0xD6), line=RGBColor(0xDD, 0xE5, 0xDD))
        big = c == 1
        text(s, cx + 0.05, y, w - 0.16, 0.64, val, size=(22 if len(val) == 1 else 12) if big else (15 if c == 0 else (11 if c in (2, 3) else 12)), bold=big or c == 0,
             color=GREEN if big else DARK, align=PP_ALIGN.CENTER if c in (1, 2, 3) else PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
        cx += w
text(s, 0.6, 6.5, 12.1, 0.5, [[("Our edge: ", {"bold": True, "color": GREEN}),
                               ("one connected system — stock, orders, couriers, CRM and AI on the same data. AI suggests the reorder, the manager decides.", {})]], size=14)
notes(s, (
    "We compare with two real services in Almaty: Arbuz dot kz and Wolt Market. They are bigger than us, so we do not compare numbers. "
    "Arbuz dot kz is an online supermarket in Almaty and Astana. It has its own warehouses and an express delivery in one hour, since 2021. Other orders go by time slots. "
    "Wolt Market uses Wolt's own dark stores in Almaty. The app shows delivery in about 20 to 60 minutes, and Wolt Plus members get discounts.\n"
    "Where the table says n/a, the information is not public. It is an internal process of that company, so we do not guess.\n"
    "Our advantage is not one feature. It is that everything is connected. When a customer pays, stock goes down. "
    "When stock is low, the manager sees an alert and an AI suggestion, and can create a purchase order in one click.\n"
    "Second, we check the address before the order: entrance, floor, flat or a landmark for a private house. This fights late deliveries.\n"
    "Third, our CRM puts customers in groups. A customer who did not order for 30 days sees a 15 percent promo automatically.\n"
    "Competitors have tracking and fast delivery too, so we do not say we are the only ones. We say we are faster in our zones and more personal."))

# ============================================================ SLIDE 3: 12-month plan
s = base("12-month plan: from pilot to full launch",
         "Costs and times are our estimates (est.) in Kazakhstani tenge, ₸", 3)
phases = [
    ("Q1 · Pilot", "1 zone, 5 couriers, 2 packers", ["Run the system in one zone", "Load real products and suppliers", "Test payments → choose a payment provider"]),
    ("Q2 · Warehouse & staff", "Dark store ready", ["Stock count and barcodes", "Train all roles", "Supplier contracts, backup suppliers"]),
    ("Q3 · Full launch", "All 8 zones, 30+ couriers", ["Open all zones", "CRM promos for groups", "Marketing campaign"]),
    ("Q4 · Optimize", "Use the data", ["Tune the AI forecast with real sales", "Review KPIs monthly", "Plan new products and zones"]),
]
for i, (t, sub, items) in enumerate(phases):
    x = 0.6 + i * 3.05
    box(s, x, 1.75, 2.95, 0.7, fill=GREEN if i % 2 == 0 else RGBColor(0x2E, 0x8F, 0x5E), shape=MSO_SHAPE.PENTAGON)
    text(s, x + 0.12, 1.75, 2.5, 0.7, t, size=17, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    box(s, x, 2.55, 2.85, 1.95, fill=WHITE, line=RGBColor(0xDD, 0xE5, 0xDD))
    text(s, x + 0.1, 2.58, 2.65, 0.4, sub, size=13, bold=True, color=GREEN)
    text(s, x + 0.1, 2.98, 2.7, 1.5, [f"• {it}" for it in items], size=13)
# cost
box(s, 0.6, 4.7, 4.5, 2.25, fill=WHITE, line=RGBColor(0xDD, 0xE5, 0xDD))
text(s, 0.75, 4.75, 4.2, 0.4, "Cost (est.)", size=17, bold=True, color=GREEN)
cost = [("System setup & support", 2.5), ("Cloud & tools (year)", 0.6), ("Tablets / scanners", 1.2), ("Staff training", 0.8), ("Launch marketing", 1.5)]
total = sum(c for _, c in cost) * 1.1
text(s, 0.75, 5.15, 4.2, 1.5, [[(f"{n}", {}), (f"  {c:.1f} M ₸", {"bold": True})] for n, c in cost], size=13)
text(s, 0.75, 6.35, 4.2, 0.5, [[("Total with 10% reserve: ", {"bold": True}), (f"≈ {total:.1f} M ₸", {"bold": True, "color": GREEN, "size": 18})]], size=13)
# training
box(s, 5.3, 4.7, 4.1, 2.25, fill=WHITE, line=RGBColor(0xDD, 0xE5, 0xDD))
text(s, 5.45, 4.75, 3.8, 0.4, "Staff training", size=17, bold=True, color=GREEN)
text(s, 5.45, 5.15, 3.85, 1.8, ["• Packers (2 h): picking list, “Packed” button", "• Couriers (1 h): courier screen, address problem",
                                 "• Dispatcher (3 h): recommended courier, board", "• Manager (4 h): dashboard, reorder, CRM, AI"], size=13)
# risks
box(s, 9.6, 4.7, 3.1, 2.25, fill=WHITE, line=RGBColor(0xDD, 0xE5, 0xDD))
text(s, 9.75, 4.75, 2.8, 0.4, "Main risks", size=17, bold=True, color=RED)
text(s, 9.75, 5.15, 2.85, 1.8, ["• Stock numbers wrong → weekly count", "• Staff do not use it → training, simple screens",
                                 "• Supplier delay → backup suppliers", "• Real payments → provider, security"], size=12)
notes(s, (
    "This is our plan for 12 months. All costs are our estimates.\n"
    "Quarter 1 is a pilot: one zone, five couriers and two packers. We load real products and suppliers. Payment is still in test mode, so we choose a payment provider.\n"
    "Quarter 2: we prepare the dark store. We count the stock, add barcodes and train the staff. We sign contracts with suppliers and backup suppliers.\n"
    "Quarter 3: full launch in all eight zones with more than thirty couriers. CRM promos start for customer groups, and we run a marketing campaign.\n"
    "Quarter 4: we use the data. We tune the AI forecast with real sales and check KPIs every month.\n"
    f"The cost is about {total:.1f} million tenge with a ten percent reserve. It is an estimate.\n"
    "Training is short: packers two hours, couriers one hour, the dispatcher three hours, and the manager four hours.\n"
    "The main risks are wrong stock numbers, staff who do not use the system, late suppliers, and real payments. We have a plan for each one."))

import os
out = Path(os.environ["SLIDES_OUT"]) if os.environ.get("SLIDES_OUT") else ROOT / "slides" / "Jetkiz_Market_Final.pptx"
prs.save(out)
print("saved", out)
