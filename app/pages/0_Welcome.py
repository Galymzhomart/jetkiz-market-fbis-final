import sys
from datetime import date
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con  # noqa: E402

con = get_con()
st.title("🛵 Jetkiz Delivery")
st.markdown(
    "Prototype of an information system for a food and grocery delivery service in Almaty. "
    "It replaces manual order handling (WhatsApp, phone calls, Excel) with one system for "
    "**customers, dispatchers, couriers and the manager**.")

today = date.today().isoformat()
c1, c2, c3, c4 = st.columns(4)
c1.metric("New orders waiting", len(db.new_orders_queue(con)))
active = db.active_orders_with_risk(con)
c2.metric("Active orders", len(active))
c3.metric("Late now (> 45 min)", int((active["risk"] == "LATE").sum()) if len(active) else 0)
c4.metric("Couriers online", int(db.couriers(con)["is_online"].sum()))

st.subheader("How to use the demo")
st.markdown("""
1. **Customer → Create order**: the system checks the address (entrance, floor or landmark, map point).
2. **Dispatcher → Dispatcher panel**: see the new order and assign the **recommended courier** in one click.
3. **Courier → Courier app**: accept, pick up and deliver the order (timestamps are saved).
4. **Customer → Rate delivery**: leave a rating and a short review.
5. **Manager → BI dashboard**: KPIs update immediately from the same database.
6. **Manager / Dispatcher → Forecast & shift plan**: AI forecast of orders, the dispatcher edits and approves the courier plan.
""")
st.info(f"Today is {today}. History in the database: 1 Sep - 30 Nov 2026 (synthetic). "
        "Choose a role in the sidebar to open its pages.")
