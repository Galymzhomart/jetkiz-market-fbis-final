"""Courier: my orders, full address details, status updates with timestamps (FR3), report a problem."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header  # noqa: E402

con = get_con()
header("🚲 Courier app", "Courier", "mobile-first screen: big buttons, full address details")

cs = db.couriers(con).sort_values(["is_online", "courier_id"], ascending=[False, True])
# Couriers with active orders first, so the demo courier is easy to find
busy = set(con.execute("""SELECT d.courier_id FROM deliveries d JOIN orders o ON o.order_id = d.order_id
                          WHERE o.status IN ('assigned','accepted','picked_up')""").fetchall())
busy = {b[0] for b in busy}
cs["busy"] = cs["courier_id"].isin(busy)
cs = cs.sort_values(["busy", "is_online", "courier_id"], ascending=[False, False, True])
labels = {r.courier_id: f"{r.full_name} · {r.zone_name} · {'🟢 online' if r.is_online else '⚪ offline'}"
          + (" · has orders" if r.busy else "") for r in cs.itertuples()}
cid = st.selectbox("I am", list(labels), format_func=lambda i: labels[i], key="courier_id")
me = cs[cs["courier_id"] == cid].iloc[0]
online = st.toggle("I am online (on shift)", value=bool(me["is_online"]), key=f"online_{cid}")
if online != bool(me["is_online"]):
    db.set_online(con, int(cid), online)
    st.rerun()

orders = db.courier_orders(con, int(cid))
if orders.empty:
    st.info("You have no active orders. Wait for the dispatcher.")
    st.stop()

BUTTON = {"assigned": "✅ Accept order", "accepted": "📦 Picked up from partner", "picked_up": "🏁 Delivered"}
for r in orders.itertuples():
    o = db.order_details(con, int(r.order_id))
    st.markdown(f"### Order #{o['order_id']} · {o['status'].replace('_', ' ')}")
    st.markdown(f"**1. Pick up at:** {o['partner_name']} · 📞 {o['partner_phone']}  \n"
                f"**2. Deliver to:** {o['zone_name']}, **{db.format_address(o)}**  \n"
                f"**Customer:** {o['customer_name']} · comment: {o['comment'] or '-'}")
    st.map({"lat": [o["lat"]], "lon": [o["lon"]]}, zoom=13, height=180)
    a, b = st.columns(2)
    a.link_button(f"📞 Call customer {o['customer_phone']}", f"tel:{o['customer_phone'].replace(' ', '')}")
    if a.button(BUTTON[o["status"]], key=f"adv_{o['order_id']}", type="primary"):
        new = db.advance_status(con, int(o["order_id"]), expected_current=o["status"])
        st.toast(f"Order #{o['order_id']} → {new}")
        st.rerun()
    issue = b.selectbox("Problem?", ["address_issue", "customer_unreachable", "other"], key=f"iss_{o['order_id']}",
                        format_func=lambda x: {"address_issue": "Cannot find the address",
                                               "customer_unreachable": "Customer does not answer",
                                               "other": "Other problem"}[x])
    if b.button("⚠️ Report problem", key=f"rep_{o['order_id']}"):
        db.report_issue(con, int(o["order_id"]), issue)
        st.warning("Problem reported. The dispatcher sees it in the active orders list.")
    if o.get("issue_reported"):
        st.caption(f"Reported problem: {o['issue_reported']}")
    st.divider()
