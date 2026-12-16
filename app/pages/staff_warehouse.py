"""Staff: warehouse. Stock levels, low-stock alert, receiving purchase orders."""
import streamlit as st

import ui

user = ui.require_role("staff")
con = ui.get_con()
db = ui.db

ui.header("🏬 Warehouse & stock", "Staff", "stock = on hand − reserved · goods arrive via purchase orders")
st.button("🔄 Refresh", key="refresh_wh")
low = db.low_stock(con)
if len(low):
    st.error(f"🔴 LOW STOCK: {len(low)} products are at or below the reorder point — "
             + ", ".join(f"**{r.name}** ({r.available}/{r.reorder_point})" for r in low.itertuples()))
else:
    st.success("🟢 All products are above their reorder point.")

st.subheader("Receive deliveries (purchase orders sent to suppliers)")
sent = db.purchase_orders(con, "sent")
if sent.empty:
    st.info("No purchase orders are waiting for delivery.")
for r in sent.itertuples():
    with st.container(border=True):
        c1, c2 = st.columns([4, 2], vertical_alignment="center")
        c1.markdown(f"**PO #{r.po_id}** · {r.supplier} · expected {r.expected_at} · {r.units} units · {ui.money(r.cost_kzt)}")
        c1.dataframe(db.po_items(con, r.po_id), hide_index=True, width="stretch")
        if c2.button("📥 Receive goods", key=f"recv_{r.po_id}", type="primary", width="stretch"):
            n = db.receive_po(con, r.po_id, by=user["username"])
            st.success(f"PO #{r.po_id} received: {n} units added to stock.")
            st.rerun()

st.subheader("Stock levels")
inv = db.inventory_table(con)
only_low = st.toggle("Show only low stock", value=False, key="only_low")
view = inv[inv["low_stock"] == 1] if only_low else inv
st.dataframe(view[["sku", "name", "category", "on_hand", "reserved", "available", "reorder_point", "on_order", "low_stock"]]
             .rename(columns={"low_stock": "ALERT"}).assign(ALERT=lambda d: d["ALERT"].map({1: "🔴 LOW", 0: ""})),
             hide_index=True, width="stretch", height=380)
st.subheader("Latest stock movements")
st.dataframe(db.stock_movements(con, limit=15), hide_index=True, width="stretch")
