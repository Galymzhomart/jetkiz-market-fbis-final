"""Customer: track the order status and contact the courier (FR4)."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header, money  # noqa: E402

con = get_con()
header("📍 Track order", "Customer", "status updates come from the courier app")

default_id = st.session_state.get("last_order_id") or int(con.execute("SELECT MAX(order_id) FROM orders").fetchone()[0])
order_id = st.number_input("Order number", min_value=1, value=int(default_id), step=1, key="track_id")
o = db.order_details(con, int(order_id))
if o is None:
    st.warning("Order not found.")
    st.stop()

status_text = {"new": "Waiting for a courier", "assigned": "Courier assigned", "accepted": "Courier is going to the partner",
               "picked_up": "Courier is on the way to you", "delivered": "Delivered", "cancelled": "Cancelled"}
st.subheader(f"Order #{o['order_id']}: {status_text[o['status']]}")
steps = db.order_timeline(o)
done = sum(1 for _, t in steps if t)
if o["status"] != "cancelled":
    st.progress(done / len(steps))
for label, t in steps:
    st.write(("✅ " if t else "⬜ ") + label + (f" — {t[11:16]}" if t else ""))

c1, c2 = st.columns(2)
with c1:
    st.markdown(f"**Partner:** {o['partner_name']}  \n**Delivery address:** {o['zone_name']}, {db.format_address(o)}  \n"
                f"**Total:** {money(o['items_total_kzt'] + o['delivery_fee_kzt'])} ({o['payment_method']})")
    st.dataframe(o["items"], hide_index=True)
with c2:
    if o.get("courier_name"):
        st.markdown(f"**Courier:** {o['courier_name']} ({o['vehicle_type']})")
        st.link_button(f"📞 Call courier {o['courier_phone']}", f"tel:{o['courier_phone'].replace(' ', '')}")
    else:
        st.info("A courier is not assigned yet.")
    if o["status"] == "delivered":
        late = "late" if o["is_late"] else "on time"
        st.success(f"Delivered in {o['delivery_minutes']:.0f} min ({late}). Please rate the delivery on the **Rate delivery** page.")
if st.button("🔄 Refresh", key="refresh"):
    st.rerun()
