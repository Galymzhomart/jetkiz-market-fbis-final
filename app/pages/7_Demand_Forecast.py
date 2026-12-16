"""Dispatcher / Manager: AI demand forecast -> courier shift plan, edited and approved by a human (FR7)."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header  # noqa: E402
import forecast as F  # noqa: E402

con = get_con()
role = st.session_state.get("role", "Dispatcher")
header("🔮 Demand forecast & shift plan", role, "the AI recommends, the dispatcher edits and approves")


@st.cache_data(show_spinner="Training and testing the model…")
def evaluation():
    res = F.evaluate(get_con())
    return res["metrics"], res["city"], res["test_period"]


@st.cache_data(show_spinner="Forecasting orders…")
def forecast_for(target: date) -> pd.DataFrame:
    return F.forecast_days(get_con(), target)


first = F.HISTORY_END + timedelta(days=1)
default = max(first, date.today() + timedelta(days=1))
c1, c2 = st.columns([1, 2])
target = c1.date_input("Plan for date", value=min(default, first + timedelta(days=45)), min_value=first,
                       max_value=first + timedelta(days=45), key="fc_date")
buffer = c2.slider("Safety buffer (+%)", 0, 50, 20, step=5, key="fc_buffer",
                   help="Extra couriers above forecast ÷ 3 orders per courier-hour") / 100

fc = forecast_for(target)
plan = F.shift_plan(fc, buffer)
city = fc.groupby("hour")[["forecast", "baseline"]].sum().reset_index()
st.metric(f"Forecast orders on {target:%a %d %b}", f"{fc['forecast'].sum():.0f}",
          help="Gradient Boosting model; baseline = average of the same hour and weekday over the last 4 weeks")

left, right = st.columns(2)
with left:
    fig = px.bar(fc, x="hour", y="forecast", color="name", title="Forecast orders per hour by zone",
                 labels={"forecast": "orders", "name": "zone"})
    st.plotly_chart(fig, key="fc_bar")
with right:
    fig = px.line(city, x="hour", y=["forecast", "baseline"], markers=True, title="City total: model vs baseline",
                  labels={"value": "orders", "variable": ""})
    st.plotly_chart(fig, key="fc_line")

st.subheader("Recommended couriers per zone and hour (edit if needed)")
st.caption("Rule: couriers = ⌈forecast × (1 + buffer) ÷ 3⌉ per zone-hour (3 orders per courier-hour, from courier experience). "
           "The dispatcher knows things the model does not: weather, holidays, events, sick couriers.")
grid = plan.pivot_table(index="name", columns="hour", values="couriers", aggfunc="sum")
grid.columns = [f"{h}:00" for h in grid.columns]
edited = st.data_editor(grid, key=f"editor_{target}_{buffer}")
manual_avg = con.execute("""SELECT AVG(h) FROM (SELECT SUM(end_hour - start_hour) AS h FROM courier_shifts
                              WHERE source = 'manual' GROUP BY shift_date)""").fetchone()[0] or 0
st.write(f"Courier-hours: AI recommendation **{int(grid.values.sum())}** → after your edits "
         f"**{int(edited.values.sum())}**. Typical manual day in history: **{manual_avg:.0f}**.")

approver = st.text_input("Approved by", value="Dispatcher Aliya", key="approver")
if st.button("✅ Approve shift plan", type="primary", key="approve"):
    zones = db.zones(con).set_index("name")["zone_id"]
    long = edited.reset_index().melt(id_vars="name", var_name="hour", value_name="couriers")
    long["hour"] = long["hour"].str.replace(":00", "").astype(int)
    long["zone_id"] = long["name"].map(zones)
    long["couriers"] = long["couriers"].fillna(0).clip(lower=0)
    n = db.save_shift_plan(con, long[["zone_id", "hour", "couriers"]], target.isoformat(), approver)
    st.success(f"Plan for {target} approved by {approver}: {n} courier-hours saved to courier_shifts.")

plans = db.approved_plans(con)
if not plans.empty:
    st.markdown("**Approved plans**")
    st.dataframe(plans, hide_index=True)

with st.expander("How good is the model? (test on the last 3 weeks of history)"):
    metrics, test_city, period = evaluation()
    st.write(f"Test period: {period[0]} – {period[1]} (time-based split, the model never saw these days).")
    st.dataframe(metrics, hide_index=True)
    day = test_city[test_city["date"] == test_city["date"].max()]
    fig = px.line(day, x="hour", y=["orders", "baseline", "model"], markers=True,
                  title=f"Actual vs forecast on {day['date'].max():%d %b} (city total)")
    st.plotly_chart(fig, key="fc_test")
