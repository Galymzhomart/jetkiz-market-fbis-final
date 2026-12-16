"""Manager: BI dashboard with KPIs and charts (FR6). Data is read live from SQLite."""
import sys
from datetime import date
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header, money, pct  # noqa: E402
from reference_data import HISTORY_END, HISTORY_START  # noqa: E402

con = get_con()
header("📊 BI dashboard", "Manager", "all numbers are calculated live from the database")

zones = db.zones(con)
last_day = max(date.today(), HISTORY_END)
with st.sidebar:
    st.markdown("**Dashboard filters**")
    period = st.date_input("Period", value=(HISTORY_START, HISTORY_END), min_value=HISTORY_START,
                           max_value=last_day, key="dash_period",
                           help="Default = the 3-month history (same numbers as in the report). Extend to today to include live orders.")
    zone_names = st.multiselect("Zones", zones["name"].tolist(), default=[], key="dash_zones",
                                help="Empty = all zones")
start, end = (period if isinstance(period, tuple) and len(period) == 2 else (HISTORY_START, last_day))
start, end = start.isoformat(), end.isoformat()
zone_ids = zones[zones["name"].isin(zone_names)]["zone_id"].tolist() or None

# ---------- live block: today's orders from the demo ----------
today = date.today().isoformat()
t = db.compute_kpis(con, today, today, zone_ids)
active = db.active_orders_with_risk(con)
st.markdown("##### 🔴 Today (live)")
c = st.columns(5)
c[0].metric("Orders today", t["orders"] or 0)
c[1].metric("Delivered today", t["delivered"] or 0)
c[2].metric("Active now", len(active))
c[3].metric("Avg delivery time today", f"{t['avg_delivery_min']:.1f} min" if t["avg_delivery_min"] else "-")
c[4].metric("Avg rating today", f"{t['avg_rating']:.2f} ★" if t["avg_rating"] else "-")
st.divider()

k = db.compute_kpis(con, start, end, zone_ids)
st.caption(f"Period {start} – {end} · {k['orders']:,} orders · {k['delivered']:,} delivered")

c = st.columns(4)
c[0].metric("Avg delivery time", f"{k['avg_delivery_min']:.1f} min" if k["avg_delivery_min"] else "-",
            help="AVG(delivered_at − created_at) for delivered orders")
c[1].metric("On-time delivery rate", pct(k["on_time_rate"]),
            help="Delivered within 45 min ÷ all delivered orders")
c[2].metric("Delayed by address issues", pct(k["address_delay_share"]),
            help="Late orders with delay_reason = address_issue ÷ all delivered orders")
c[3].metric("Repeat-customer rate", pct(k["repeat_customer_rate"]),
            help="Customers with ≥ 2 delivered orders in the period ÷ customers with ≥ 1 delivered order")
c = st.columns(4)
c[0].metric("Courier utilization", f"{k['courier_utilization']:.2f} orders/h" if k["courier_utilization"] else "-",
            help="Delivered orders ÷ courier shift hours. Capacity from courier experience: 3 orders/h")
c[1].metric("Revenue (basket + fee)", money(k["revenue_kzt"]), help="SUM(items_total + delivery_fee) of delivered orders")
c[2].metric("Average rating", f"{k['avg_rating']:.2f} ★" if k["avg_rating"] else "-", help="AVG(rating) of reviews")
c[3].metric("Cancellation rate", pct(k["cancellation_rate"]), help="Cancelled ÷ (delivered + cancelled)")

data = db.chart_data(con, start, end, zone_ids)
left, right = st.columns(2)
with left:
    fig = px.line(data["daily"], x="day", y=["orders", "late"], title="Orders and late orders per day",
                  labels={"value": "orders", "day": "", "variable": ""})
    st.plotly_chart(fig, key="daily")
with right:
    hm = data["heatmap"].copy()
    names = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 0: "Sun"}
    hm["day"] = hm["dow"].map(names)
    pivot = hm.pivot_table(index="day", columns="hour", values="orders", aggfunc="sum").reindex(
        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    fig = px.imshow(pivot, aspect="auto", color_continuous_scale="Blues", title="Orders by hour and weekday",
                    labels={"color": "orders"})
    st.plotly_chart(fig, key="heatmap")
left, right = st.columns(2)
with left:
    fig = px.bar(data["by_zone"], x="zone", y="avg_delivery_min", color="address_delay_pct",
                 color_continuous_scale="Reds", title="Avg delivery time by zone (colour = % delayed by address)",
                 labels={"avg_delivery_min": "minutes", "address_delay_pct": "% address delay"})
    fig.add_hline(y=45, line_dash="dash", annotation_text="promise 45 min")
    st.plotly_chart(fig, key="zones")
with right:
    fig = px.pie(data["reasons"], names="reason", values="late_orders", hole=0.45, title="Reasons for late deliveries")
    st.plotly_chart(fig, key="reasons")
fig = px.bar(data["revenue_channel"], x="channel", y="revenue_kzt", color="zone", title="Revenue by channel and zone (KZT)")
st.plotly_chart(fig, key="revenue")

with st.expander("Decisions this dashboard supports"):
    st.markdown("""
1. **How many couriers to put on shift in each zone at peak hours** — *operational, structured*.
   Uses the heatmap, late orders per day and the forecast page. Clear rule: forecast ÷ 3 orders per courier-hour.
2. **In which zones to make a map pin and address details mandatory, and with which partners to review terms**
   — *managerial (tactical), semi-structured*. Uses "delayed by address issues", time by zone, late reasons.
   Needs judgement: cost of the change, partner relations, customer habits.
""")
