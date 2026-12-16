"""Dispatcher: queue of new orders, courier recommendation (FR2), one-click assignment, late orders."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header, money  # noqa: E402

con = get_con()
header("🗂️ Dispatcher panel", "Dispatcher", "decision support: the system recommends, the dispatcher decides")

queue = db.new_orders_queue(con)
active = db.active_orders_with_risk(con)
online = db.couriers(con)
online = online[online["is_online"] == 1]
c1, c2, c3, c4 = st.columns(4)
c1.metric("New orders", len(queue))
c2.metric("Active orders", len(active))
c3.metric("Late (> 45 min)", int((active["risk"] == "LATE").sum()) if len(active) else 0)
c4.metric("Couriers online", len(online))

st.subheader("New orders")
if queue.empty:
    st.success("No new orders. 🎉")
for r in queue.itertuples():
    o = db.order_details(con, int(r.order_id))
    with st.expander(f"#{r.order_id} · {r.zone} · {r.partner} · {r.created_at[11:16]} · {money(r.total_kzt)}", expanded=True):
        a, b = st.columns([3, 2])
        with a:
            check = "✅ address checked by the system" if o["is_verified"] else "⚠️ saved address was entered before the system and is not checked"
            st.markdown(f"**Customer:** {o['customer_name']} ({o['customer_phone']}) · channel: {o['channel']}  \n"
                        f"**Address:** {db.format_address(o)}  \n{check}")
        with b:
            rec = db.recommend_courier(con, int(r.order_id))
            if rec is None:
                st.warning("No free courier online right now.")
                continue
            st.markdown(f"**Recommended courier:** {rec['full_name']} ({rec['vehicle_type']}, {rec['zone']})  \n"
                        f"*Why:* {rec['reason']}")
            if st.button("✅ Assign recommended", key=f"rec_{r.order_id}", type="primary"):
                db.assign_courier(con, int(r.order_id), int(rec["courier_id"]), by="system_recommendation")
                st.rerun()
            cand = db.courier_candidates(con, int(r.order_id))
            labels = {c.courier_id: f"{c.full_name} · {c.zone} · {c.orders_today} today" for c in cand.itertuples()}
            other = st.selectbox("…or choose another courier", list(labels), format_func=lambda i: labels[i],
                                 key=f"sel_{r.order_id}")
            if st.button("Assign selected", key=f"man_{r.order_id}"):
                db.assign_courier(con, int(r.order_id), int(other), by="dispatcher")
                st.rerun()

st.subheader("Active orders and late risk")
if active.empty:
    st.info("No active orders.")
else:
    def color(row):
        c = {"LATE": "background-color: #f8d7da", "at risk": "background-color: #fff3cd"}.get(row["risk"], "")
        return [c] * len(row)
    st.dataframe(active.style.apply(color, axis=1), hide_index=True)

with st.expander("Couriers online now"):
    st.dataframe(online[["courier_id", "full_name", "vehicle_type", "zone_name", "phone"]], hide_index=True)
if st.button("🔄 Refresh", key="disp_refresh"):
    st.rerun()
