"""Manager: BI dashboard - 4 numbers from the system's own data + the decision each one supports."""
from datetime import date, timedelta

import plotly.express as px
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db
GREEN = "#1f7a4d"

ui.header("📊 Dashboard", "Manager", "numbers come live from the shared database")
first, last = db.data_date_range(con)
today = date.today()
c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
period = c1.radio("Period", ["Last 7 days", "Last 30 days", "Last 90 days", "Custom"], index=1, horizontal=True, key="dash_period")
c2.button("🔄 Refresh", key="dash_refresh", width="stretch")
days = {"Last 7 days": 7, "Last 30 days": 30, "Last 90 days": 90}.get(period)
if days:
    start, end = today - timedelta(days=days - 1), today
else:
    rng = st.date_input("Dates", (today - timedelta(days=29), today), key="dash_dates")
    start, end = (rng[0], rng[1]) if isinstance(rng, (list, tuple)) and len(rng) == 2 else (today - timedelta(days=29), today)
span = (end - start).days + 1
prev_end, prev_start = start - timedelta(days=1), start - timedelta(days=span)
k = db.compute_kpis(con, start.isoformat(), end.isoformat())
kp = db.compute_kpis(con, prev_start.isoformat(), prev_end.isoformat())
t = db.compute_kpis(con, today.isoformat(), today.isoformat())


def delta(cur, prev, pct_=True):
    if not prev:
        return None
    return f"{(cur - prev) / prev * 100:+.1f}% vs previous period"


st.subheader("The 4 numbers")
a, b, c, d = st.columns(4)
with a:
    st.metric("1 · Revenue", ui.money(k["revenue_kzt"]), delta(k["revenue_kzt"], kp["revenue_kzt"]), border=True)
    st.caption("**Decision it supports:** how much to promote and which days need more staff. *(managerial, semi-structured)*")
with b:
    st.metric("2 · Orders · on-time", f"{k['orders']:,} · {ui.pct(k['on_time_rate'])}".replace(",", " "),
              delta(k["orders"], kp["orders"]), border=True)
    st.caption(f"Delivered within 45 min. Avg delivery {k['avg_delivery_min']:.0f} min. "
               "**Decision:** add couriers or fix address problems in slow zones. *(operational)*" if k["avg_delivery_min"] else "")
with c:
    low = k["low_stock_items"]
    st.metric("3 · Low-stock items", low, "alert!" if low else None, delta_color="inverse", border=True)
    st.caption("**Decision:** which products to reorder **today** (see Supply chain → Reorder). *(operational, structured)*")
with d:
    st.metric("4 · Repeat-customer rate", ui.pct(k["repeat_customer_rate"]), delta((k["repeat_customer_rate"] or 0), (kp["repeat_customer_rate"] or 0)), border=True)
    st.caption("Customers with 2+ orders in the period. **Decision:** which group gets a promo (CRM). *(managerial, semi-structured)*")

st.subheader("🟢 Today (live)")
e1, e2, e3, e4 = st.columns(4)
e1.metric("Revenue today", ui.money(t["revenue_kzt"]), border=True)
e2.metric("Orders today", t["orders"], border=True)
e3.metric("Promo codes used today", db.promo_uses_between(con, today.isoformat(), today.isoformat()), border=True)
e4.metric("Low-stock items now", low, border=True)
if low:
    names = ", ".join(db.low_stock(con)["name"].tolist())
    st.warning(f"🔴 Low stock: {names}. Open **Supply chain** to reorder.")

ch = db.chart_data(con, start.isoformat(), end.isoformat())
g1, g2 = st.columns(2)
with g1:
    if len(ch["daily"]):
        fig = px.bar(ch["daily"], x="day", y="revenue_kzt", title="Revenue by day (₸)", color_discrete_sequence=[GREEN])
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, width="stretch")
with g2:
    if len(ch["top_products"]):
        fig = px.bar(ch["top_products"].sort_values("units"), x="units", y="name", orientation="h", title="Top 10 products (units)",
                     color_discrete_sequence=[GREEN])
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, width="stretch")
g3, g4 = st.columns(2)
with g3:
    if len(ch["by_category"]):
        fig = px.pie(ch["by_category"], names="category", values="revenue_kzt", hole=0.45, title="Sales by category")
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, width="stretch")
with g4:
    st.markdown("**Repeat rate by customer group** (decides who gets a promo)")
    st.dataframe(db.repeat_rate_by_segment(con, start.isoformat(), end.isoformat()).rename(
        columns={"segment": "Group", "customers": "Customers", "repeat_pct": "Repeat %"}), hide_index=True, width="stretch")
    pu = db.promo_usage(con)
    st.markdown("**Promo usage**")
    st.dataframe(pu[["code", "group_name", "times_used", "discount_given_kzt"]].rename(
        columns={"code": "Code", "group_name": "Group", "times_used": "Times used", "discount_given_kzt": "Discount given ₸"}),
        hide_index=True, width="stretch")
st.caption(f"Period {start} → {end} · data: synthetic history {first} → yesterday + live orders made in the app.")
