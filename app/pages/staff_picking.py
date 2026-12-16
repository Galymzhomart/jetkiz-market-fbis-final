"""Staff: packing queue. paid -> packing -> ready. Picking list per order."""
import streamlit as st

import ui

user = ui.require_role("staff")
con = ui.get_con()
db = ui.db

ui.header("📋 Packing queue", "Staff", "main process step: paid → packing → ready")
st.button("🔄 Refresh", key="refresh_pick")
paid, packing = db.orders_in_status(con, "paid"), db.orders_in_status(con, "packing")
c1, c2, c3 = st.columns(3)
c1.metric("Waiting to pack (paid)", len(paid))
c2.metric("Being packed", len(packing))
c3.metric("Ready, waiting for courier", len(db.orders_in_status(con, "ready")))


def order_block(r, current: str, button_label: str):
    with st.container(border=True):
        top, act = st.columns([4, 2], vertical_alignment="center")
        top.markdown(f"**Order #{r.order_id}** · {r.created_at[11:16]} · {r.zone} · {r.customer} · {int(r.units)} units · {ui.money(r.total_kzt)}")
        lines = db.order_lines(con, r.order_id)
        st.dataframe(lines[["category", "sku", "name", "quantity"]].rename(columns={"category": "Aisle", "sku": "SKU", "name": "Product", "quantity": "Qty"}),
                     hide_index=True, width="stretch")
        if act.button(button_label, key=f"adv_{current}_{r.order_id}", type="primary", width="stretch"):
            db.advance_order(con, r.order_id, current, by=user["username"])
            st.rerun()
        if act.button("Cancel order", key=f"cancel_{current}_{r.order_id}", width="stretch"):
            db.cancel_order(con, r.order_id, by=user["username"])
            st.rerun()


tab1, tab2 = st.tabs([f"1. To pack ({len(paid)})", f"2. Packing ({len(packing)})"])
with tab1:
    if paid.empty:
        st.success("No paid orders waiting.")
    for r in paid.itertuples():
        order_block(r, "paid", "▶ Start packing")
with tab2:
    if packing.empty:
        st.info("Nothing is being packed.")
    for r in packing.itertuples():
        order_block(r, "packing", "✅ Packed → ready")
