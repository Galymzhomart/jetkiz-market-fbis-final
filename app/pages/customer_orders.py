"""Customer: my orders with a status timeline (tracking) and a rating after delivery."""
import streamlit as st

import ui

user = ui.require_role("customer")
con = ui.get_con()
db = ui.db
cid = user["customer_id"]

st.title("📦 My orders")
st.button("🔄 Refresh status", key="refresh_orders", width="stretch")
orders = db.customer_orders(con, cid)
if orders.empty:
    st.info("No orders yet.")
    st.page_link("app/pages/customer_shop.py", label="🛍️ Go to the shop", width="stretch")
    st.stop()

for i, r in enumerate(orders.itertuples()):
    kind = {"delivered": "ok", "cancelled": "out"}.get(r.status, "info")
    title = f"#{r.order_id} · {r.created_at[:16]} · {ui.money(r.total_kzt)} · {db.STATUS_LABEL[r.status]}"
    with st.expander(title, expanded=(i == 0)):
        o = db.order_details(con, r.order_id)
        st.markdown(ui.badge(db.STATUS_LABEL[r.status], kind), unsafe_allow_html=True)
        done = sum(1 for _, t in db.order_timeline(con, r.order_id) if t) if r.status != "cancelled" else 0
        if r.status != "cancelled":
            st.progress(min(done / len(db.PROCESS), 1.0))
        ui.timeline(db.order_timeline(con, r.order_id))
        st.caption(f"📍 {db.format_address(o)} · {o['zone_name']}")
        if o.get("courier_name"):
            st.write(f"🛵 Courier: **{o['courier_name']}** ({o['vehicle_type']}) · {o['courier_phone']}")
        st.dataframe(o["items"][["name", "quantity", "line_kzt"]].rename(columns={"name": "Product", "quantity": "Qty", "line_kzt": "₸"}),
                     hide_index=True, width="stretch")
        line = f"Items {ui.money(o['items_total_kzt'])}"
        if o["promo_code"]:
            line += f" · promo {o['promo_code']} −{ui.money(o['discount_kzt'])}"
        st.caption(line + f" · delivery {ui.money(o['delivery_fee_kzt'])} · **total {ui.money(o['total_kzt'])}** · paid by {o['payment_method']} (TEST)")
        if r.status == "delivered" and not con.execute("SELECT 1 FROM reviews WHERE order_id = ?", (r.order_id,)).fetchone():
            st.markdown("**How was the delivery?**")
            rating = st.slider("Rating", 1, 5, 5, key=f"rate_{r.order_id}")
            txt = st.text_input("Comment (optional)", key=f"rc_{r.order_id}")
            if st.button("Send rating", key=f"send_{r.order_id}", type="primary", width="stretch"):
                db.add_review(con, r.order_id, rating, txt)
                st.rerun()
