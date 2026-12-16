"""Build the presentation: slides/Jetkiz_Endterm_Presentation.pptx (7 slides, 16:9, speaker notes in English).

Usage:  python slides/build_slides.py   (run report/metrics.py or report/build_report.py first)
All numbers come from report/metrics.json.
"""
from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "slides" / "Jetkiz_Endterm_Presentation.pptx"
D, S, FIG = ROOT / "diagrams", ROOT / "screenshots", ROOT / "report" / "figures"
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
ORANGE = RGBColor(0xE8, 0x59, 0x0C)
GREY = RGBColor(0x55, 0x5E, 0x68)
LIGHT = RGBColor(0xF1, 0xF4, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

m = json.loads((ROOT / "report" / "metrics.json").read_text(encoding="utf-8"))
k, bc = m["kpis"], m["business_case"]
fm = {r["method"]: r for r in m["forecast"]["metrics"]}
base, gbr = fm["Baseline (4-week seasonal average)"], fm["Gradient Boosting model"]
q2 = {r["delay_reason"]: r for r in m["queries"]["Q2"]["rows"]}

prs = Presentation()
prs.slide_width, prs.slide_height = Cm(33.867), Cm(19.05)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, txt, size=18, bold=False, color=NAVY, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(txt.split("\n")):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = align
        run = par.add_run()
        run.text = line
        run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, color
        run.font.name = "Calibri"
    return tb


def box(slide, x, y, w, h, fill=LIGHT, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Cm(x), Cm(y), Cm(w), Cm(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line:
        shp.line.color.rgb = line
    else:
        shp.line.fill.background()
    shp.adjustments[0] = 0.08
    shp.shadow.inherit = False
    return shp


def header(slide, n, title):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Cm(2.6))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()
    text(slide, 1.2, 0.5, 28, 1.8, title, 30, True, WHITE)
    text(slide, 30.5, 0.75, 2.6, 1.2, f"{n}/7", 14, False, WHITE, PP_ALIGN.RIGHT)
    text(slide, 1.2, 18.0, 31, 0.8, "Jetkiz Delivery · FBIS Endterm · synthetic data (seed=42), money values are estimates",
         10, False, GREY)


def stat(slide, x, y, w, value, label, color=ORANGE):
    box(slide, x, y, w, 3.6)
    text(slide, x + 0.3, y + 0.2, w - 0.6, 1.9, value, 36, True, color, PP_ALIGN.CENTER)
    text(slide, x + 0.3, y + 2.1, w - 0.6, 1.4, label, 13, False, GREY, PP_ALIGN.CENTER)


def notes(slide, txt):
    slide.notes_slide.notes_text_frame.text = txt


def pic(slide, path, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Cm(w)
    if h:
        kw["height"] = Cm(h)
    return slide.shapes.add_picture(str(path), Cm(x), Cm(y), **kw)


def pic_fit(slide, path, x, y, w, h, keep="top"):
    """Place a picture in a w x h box; crop the extra height (keep the top or the bottom part)."""
    shp = slide.shapes.add_picture(str(path), Cm(x), Cm(y), width=Cm(w))
    full_h = shp.height
    if full_h > Cm(h):
        extra = 1 - Cm(h) / full_h
        if keep == "top":
            shp.crop_bottom = extra
        else:
            shp.crop_top = extra
        shp.height = Cm(h)
        shp.width = Cm(w)
    return shp


def pct(x):
    return f"{100 * x:.1f}%"


# 1 ---------------------------------------------------------------- title
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid()
bg.fill.fore_color.rgb = NAVY
bg.line.fill.background()
text(s, 2, 4.0, 30, 3, "Jetkiz Delivery", 60, True, WHITE)
text(s, 2, 7.2, 30, 2.5, "An information system for fast and reliable food delivery in Almaty", 26, False, WHITE)
acc = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Cm(2), Cm(10.0), Cm(6), Cm(0.25))
acc.fill.solid()
acc.fill.fore_color.rgb = ORANGE
acc.line.fill.background()
text(s, 2, 11.0, 30, 4, "Nuraslanbek Yessentur · Adiz Ashirbekov · Alikhan Murat · Galymzhomart Bekmuratov · Didar Bakir\n"
     "Information Systems in Business (FBIS) · KBTU · Instructor: Saimasaeva Sholpan", 16, False, WHITE)
notes(s, "Hello, we are team Jetkiz. Jetkiz means 'deliver!' in Kazakh. We designed and built a prototype of an "
         "information system for a food and grocery delivery service in Almaty. Jetkiz is a composite business based on "
         "the experience of one of us who worked as a delivery courier in Almaty. In 7 minutes we show the problem, our "
         "design, a live demo, the AI forecast and the business case.")

# 2 ---------------------------------------------------------------- problem
s = prs.slides.add_slide(BLANK)
header(s, 2, "Problem: manual delivery = late orders")
stat(s, 1.2, 3.3, 7.4, pct(k["on_time_rate"]), "orders on time\n(promise: 45 min)")
stat(s, 9.0, 3.3, 7.4, pct(k["address_delay_share"]), "of orders late because\nof address problems")
stat(s, 16.8, 3.3, 7.4, f"{k['courier_utilization']:.2f}", "orders per courier-hour\n(capacity ≈ 3)")
stat(s, 24.6, 3.3, 8.0, f"{q2['courier_shortage']['pct_of_late']:.0f}%", "of late orders: not enough\ncouriers at peak hours")
cols = [("Customers", "Long waiting, cold food\nNo tracking → calls\nCancel after long wait"),
        ("Couriers", "Cannot find the address\n(no entrance, ЖК, private sector)\nUnfair load, idle hours"),
        ("Business", "WhatsApp + calls + Excel\nDispatchers overloaded\nNo data for decisions")]
for i, (t, body) in enumerate(cols):
    x = 1.2 + i * 10.6
    box(s, x, 7.6, 10.1, 6.3, WHITE, NAVY)
    text(s, x + 0.5, 7.9, 9, 1.2, t, 20, True, NAVY)
    text(s, x + 0.5, 9.3, 9.2, 4.5, body, 16, False, GREY)
text(s, 1.2, 14.5, 31.5, 3.2, "Evidence: a team member worked as a delivery courier in Almaty – ~25 orders per 7–8 h shift (≈ 3 per hour), "
     "addresses often cannot be found, customers give incomplete addresses. Other numbers: estimates + synthetic dataset "
     f"({k['orders']:,} orders, Sep–Nov 2026).", 14, False, GREY)
notes(s, f"Today orders come by WhatsApp and phone, the dispatcher writes them in Excel and looks for a courier in a group "
         f"chat. Our evidence is real courier experience: about 25 orders per shift, which is 3 orders per hour, and many "
         f"addresses that cannot be found. On our synthetic dataset built on these facts only {pct(k['on_time_rate'])} of "
         f"orders are on time, {pct(k['address_delay_share'])} are late because of the address, couriers do only "
         f"{k['courier_utilization']:.2f} orders per shift hour, but at peak hours there are not enough couriers. "
         "So customers, couriers and the business all suffer.")

# 3 ---------------------------------------------------------------- strategy
s = prs.slides.add_slide(BLANK)
header(s, 3, "Strategy: right door, on time – in Almaty")
pic(s, D / "value_chain.png", 1.2, 3.1, h=14.5)
box(s, 14.3, 3.3, 18.4, 3.6, LIGHT)
text(s, 14.8, 3.5, 17.5, 3.4, "Focused differentiation: speed + reliability, one city.\n"
     "We cannot beat big platforms on price; we win on service and local address knowledge.", 16, True, NAVY)
reqs = ["FR1  Order with address check (entrance, floor, landmark, map pin)",
        "FR2  System recommends a courier, dispatcher assigns in 1 click",
        "FR3  Courier statuses with timestamps + report problem",
        "FR4  Tracking and call button   ·   FR5  Rating and review",
        "FR6  BI dashboard   ·   FR7  AI forecast → shift plan",
        "NFR  ≤ 2 s response · roles + personal data in KZ · mobile-first"]
text(s, 14.3, 7.5, 18.6, 1, "10 requirements (7 functional, 3 non-functional)", 18, True, ORANGE)
text(s, 14.3, 8.7, 18.6, 8.5, "\n".join(reqs), 15, False, GREY)
notes(s, "We used Porter's Value Chain. The most value for delivery is in operations, outbound logistics and service – "
         "marked with stars. Five Forces show high rivalry and high buyer power, so we cannot compete on price. Our strategy "
         "is focused differentiation: speed and reliability in Almaty. We wrote 10 requirements; the most important is FR1 – "
         "the address is checked when the customer orders, not when the courier is already on the street.")

# 4 ---------------------------------------------------------------- TO-BE + architecture
s = prs.slides.add_slide(BLANK)
header(s, 4, "TO-BE process and architecture")
pic(s, D / "bpmn_to_be.png", 1.0, 2.9, w=19.5)
pic(s, D / "architecture.png", 20.8, 3.2, w=12.3)
box(s, 1.0, 12.9, 19.5, 4.6, LIGHT)
text(s, 1.4, 13.1, 18.8, 4.4, "AS-IS: phone → Excel → WhatsApp search → courier searches address → customer calls\n"
     "TO-BE: app checks address → system recommends courier → dispatcher approves → statuses + tracking → rating → KPIs\n"
     "IS types: TPS + MIS + DSS + CRM + light SCM (no ERP – too heavy)", 14, False, NAVY)
text(s, 20.8, 12.9, 12.3, 4.6, "Cloud in Kazakhstan (Law No. 94-V on personal data) · REST API · PostgreSQL · AI module\n"
     "Integrations: 2GIS, Kaspi Pay, SMS/push, WhatsApp Business\nYellow = our prototype: Streamlit + SQLite\n"
     "Agile Scrum, 1-week sprints, ~5 months", 13, False, GREY)
notes(s, "In BPMN AS-IS everything goes through phone calls and the courier searches for the address. In TO-BE we add a "
         "system lane: the system checks the address, sends the order to the partner and recommends a courier; the "
         "dispatcher only approves. The solution uses TPS, MIS, DSS, CRM and light SCM; a full ERP is too heavy for this "
         "size. The architecture has four apps, a REST API, PostgreSQL and the AI module in a cloud in Kazakhstan because "
         "of the personal data law. Our prototype is the yellow part. We build it with Scrum in one-week sprints.")

# 5 ---------------------------------------------------------------- prototype + dashboard
s = prs.slides.add_slide(BLANK)
header(s, 5, "Prototype and BI dashboard")
pic(s, S / "10_dashboard.png", 1.0, 2.9, h=14.6)
pic_fit(s, S / "02_order_address_check.png", 10.4, 2.9, 11.0, 7.0, keep="bottom")
pic_fit(s, S / "05_dispatcher.png", 10.4, 10.2, 11.0, 7.3, keep="top")
kp = [(f"{k['avg_delivery_min']:.1f} min", "avg delivery time"), (pct(k["on_time_rate"]), "on-time rate"),
      (pct(k["address_delay_share"]), "delayed by address"), (pct(k["repeat_customer_rate"]), "repeat customers"),
      (f"{k['courier_utilization']:.2f}/h", "courier utilization"), (f"{k['revenue_kzt'] / 1e6:.1f} M", "revenue, KZT")]
for i, (v, lab) in enumerate(kp):
    x, y = 21.8 + (i % 2) * 5.6, 2.9 + (i // 2) * 2.9
    box(s, x, y, 5.3, 2.6)
    text(s, x + 0.1, y + 0.1, 5.1, 1.3, v, 22, True, NAVY, PP_ALIGN.CENTER)
    text(s, x + 0.1, y + 1.5, 5.1, 1, lab, 11, False, GREY, PP_ALIGN.CENTER)
live = box(s, 21.8, 12.0, 10.9, 2.4, ORANGE)
text(s, 21.8, 12.35, 10.9, 1.8, "LIVE DEMO", 30, True, WHITE, PP_ALIGN.CENTER)
text(s, 21.8, 14.7, 10.9, 3, "Order → recommended courier → statuses → rating → KPIs update. "
     "Decisions: couriers per zone-hour (operational, structured); where to make address details mandatory "
     "(managerial, semi-structured).", 12, False, GREY)
notes(s, "This is our Streamlit prototype with SQLite: five features for four roles, a dataset of 12 thousand orders and "
         "10 SQL queries. The dashboard has eight KPIs with filters by date and zone. Now we show the live demo: the "
         "customer creates an order and the system asks for the entrance and floor; the dispatcher assigns the recommended "
         "courier; the courier changes statuses; the customer rates; and the manager sees the KPIs update. The dashboard "
         "supports an operational structured decision – couriers per zone-hour – and a managerial semi-structured one – "
         "where to make address details mandatory.")

# 6 ---------------------------------------------------------------- AI
s = prs.slides.add_slide(BLANK)
header(s, 6, "AI: demand forecast → courier shift plan")
pic(s, FIG / "forecast_test_week.png", 1.0, 3.0, w=21.0)
rows = [("", "Baseline", "AI model"),
        ("MAE zone-hour", f"{base['MAE zone-hour (orders)']:.2f}", f"{gbr['MAE zone-hour (orders)']:.2f}"),
        ("MAPE peak hours", f"{base['MAPE city-hour, peak hours (%)']:.1f}%", f"{gbr['MAPE city-hour, peak hours (%)']:.1f}%"),
        ("Under-staffed hours", f"{base['Under-staffed zone-hours (%)']:.1f}%", f"{gbr['Under-staffed zone-hours (%)']:.1f}%")]
tbl = s.shapes.add_table(4, 3, Cm(22.6), Cm(3.0), Cm(10.3), Cm(5.2)).table
for i, row in enumerate(rows):
    for j, v in enumerate(row):
        c = tbl.cell(i, j)
        par = c.text_frame.paragraphs[0]
        run = par.add_run()
        run.text = v
        run.font.size = Pt(14)
        run.font.bold = i == 0 or j == 2
        c.fill.solid()
        c.fill.fore_color.rgb = NAVY if i == 0 else (LIGHT if i % 2 else WHITE)
        run.font.color.rgb = WHITE if i == 0 else NAVY
text(s, 1.0, 10.0, 21, 7.5, "Data: orders per date × hour × zone (Sep–Nov). Method: Gradient Boosting vs seasonal-naive baseline.\n"
     "Time split: test = last 3 weeks. Plan: couriers = ⌈forecast × 1.2 ÷ 3⌉ per zone-hour.\n"
     "Limits: synthetic data, no weather / holidays, new zones; gain is modest (~8%).", 15, False, GREY)
box(s, 22.6, 9.2, 10.3, 8.0, LIGHT)
text(s, 23.0, 9.4, 9.6, 7.8, "Human in the loop\n", 20, True, ORANGE)
text(s, 23.0, 10.8, 9.6, 6.4, "AI recommends.\nDispatcher adds buffer, edits cells (rain, holidays, sick couriers) and presses "
     "Approve.\nPlan is saved with the approver's name.\nManager checks errors weekly.", 15, False, NAVY)
notes(s, "Our AI proof of concept forecasts orders per hour and zone. We compare a Gradient Boosting model with a simple "
         "baseline – the average of the same hour and weekday in the last 4 weeks – on the last 3 weeks the model never saw. "
         f"MAE goes from {base['MAE zone-hour (orders)']:.2f} to {gbr['MAE zone-hour (orders)']:.2f} orders per zone-hour, "
         "about 8 percent better, and we get fewer under-staffed hours. MAE means: on average we miss by less than one order. "
         "The forecast becomes a courier plan with 3 orders per courier-hour from courier experience. The dispatcher "
         "always edits and approves the plan – this is human-in-the-loop.")

# 7 ---------------------------------------------------------------- business case
s = prs.slides.add_slide(BLANK)
header(s, 7, "Business case and recommendation")
stat(s, 1.2, 3.3, 7.6, f"{bc['one_time_total'] / 1e6:.1f} M", "one-time cost, KZT", NAVY)
stat(s, 9.2, 3.3, 7.6, f"{bc['yearly_benefit'] / 1e6:.1f} M", "benefits per year, KZT", ORANGE)
stat(s, 17.2, 3.3, 7.6, f"≈ {bc['payback_months']:.0f} mo", "payback period", ORANGE)
stat(s, 25.2, 3.3, 7.6, f"{100 * bc['roi_3y']:.0f}%", "3-year ROI", ORANGE)
lines = [f"{name.split(' (')[0]} – {v / 1e6:.1f} M" for name, v, _ in sorted(bc["benefits"], key=lambda x: -x[1])]
text(s, 1.2, 7.6, 16, 1, "Benefits per year (estimates)", 18, True, NAVY)
text(s, 1.2, 8.8, 16.5, 6, "\n".join(lines) + f"\nRunning costs – {bc['yearly_cost'] / 1e6:.1f} M per year", 14, False, GREY)
box(s, 18.4, 7.6, 14.4, 7.6, NAVY)
text(s, 19.0, 7.9, 13.3, 7.2, "GO: 4-week pilot\nAlmaly + Nauryzbay", 28, True, WHITE)
text(s, 19.0, 10.7, 13.3, 4.5, f"Success: on-time ≥ 80% (now {pct(k['on_time_rate'])})\naddress delays ≤ 3.5% (now "
     f"{pct(k['address_delay_share'])})\n≥ 80% couriers use the app\nThen roll out to all 8 zones", 15, False, WHITE)
text(s, 1.2, 15.6, 31.5, 2, "Change management: involve dispatchers and couriers, courier champions, short training in Kazakh and Russian, "
     "weekly KPI messages. Top risks: resistance, address data quality, integration failures.", 13, False, GREY)
notes(s, f"The project costs about {bc['one_time_total'] / 1e6:.1f} million tenge once and {bc['yearly_cost'] / 1e6:.1f} "
         f"million per year. Estimated benefits are {bc['yearly_benefit'] / 1e6:.1f} million per year, mostly from better "
         f"shift planning, more repeat orders and less dispatcher work. Payback is about {bc['payback_months']:.0f} months. "
         "All money values are estimates. Our recommendation: start a 4-week pilot in two zones – Almaly, which is easy, and "
         "Nauryzbay, which has the most address problems – with clear success criteria, and then roll out. Thank you!")

prs.save(OUT)
print("Saved", OUT, "-", len(prs.slides), "slides")
