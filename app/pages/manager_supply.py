"""Manager: supply chain - low-stock alerts, reorder suggestions (AI forecast), purchase orders, suppliers."""
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db

ui.header("🚚 Supply chain", "Manager", "alert → suggestion → purchase order → receive")
st.button("🔄 Refresh", key="refresh_sc")
low = db.low_stock(con)
if len(low):
    st.error(f"🔴 {len(low)} products at or below the reorder point")
else:
    st.success("🟢 No low-stock products.")
tab1, tab2, tab3, tab4 = st.tabs([f"1. Low-stock alerts ({len(low)})", "2. Reorder suggestions", "3. Purchase orders", "4. Suppliers"])

with tab1:
    if len(low):
        st.dataframe(low[["sku", "name", "category", "available", "reorder_point", "safety_stock", "on_order"]],
                     hide_index=True, width="stretch")
    st.caption("Alert rule: available stock (on hand − reserved) ≤ reorder point.")

with tab2:
    st.caption("Suggested quantity = forecast demand for (supplier lead time + 7 review days) + safety stock − available − already on order. "
               "The forecast comes from the AI model. **You decide** whether to create the purchase order.")
    sug = db.reorder_suggestions(con, ui.forecast_by_product())
    if sug.empty:
        st.success("Nothing to reorder now (items already on order are not suggested again).")
    for r in sug.itertuples():
        with st.container(border=True):
            c1, c2 = st.columns([4, 2], vertical_alignment="center")
            c1.markdown(f"**{r.name}** · available **{r.available}** (reorder point {r.reorder_point}, on order {r.on_order})")
            c1.caption(f"{r.forecast_source}: {r.expected_demand} units in {r.horizon_days} days (lead {r.lead_time_days} d + 7 d review) "
                       f"+ safety {r.safety_stock} − available {r.available} − on order {r.on_order}")
            c1.write(f"Supplier: **{r.supplier}** ({r.supplier_reason}, {r.lead_time_days} days) · {ui.money(r.unit_cost_kzt)} per unit")
            qty = c2.number_input("Order quantity", min_value=0, value=int(r.suggested_qty), step=1, key=f"qty_{r.product_id}")
            if c2.button("Create purchase order", key=f"po_{r.product_id}", type="primary", width="stretch", disabled=qty <= 0):
                po = db.create_purchase_order(con, int(r.supplier_id), [(int(r.product_id), int(qty), int(r.unit_cost_kzt))],
                                              by=user["username"], note=f"from reorder suggestion ({r.forecast_source})")
                st.success(f"Purchase order #{po} created (draft). Go to the next tab to send it.")
                st.rerun()

with tab3:
    pos = db.purchase_orders(con)
    for status, hint in (("draft", "Not sent yet"), ("sent", "Sent to supplier — the warehouse receives it when goods arrive")):
        part = pos[pos["status"] == status]
        st.markdown(f"**{status.title()}** · {hint}")
        if part.empty:
            st.caption("— none —")
        for r in part.head(10).itertuples():
            with st.container(border=True):
                c1, c2 = st.columns([4, 2], vertical_alignment="center")
                c1.markdown(f"**PO #{r.po_id}** · {r.supplier} · {r.units} units · {ui.money(r.cost_kzt)} · expected {r.expected_at}")
                c1.dataframe(db.po_items(con, r.po_id), hide_index=True, width="stretch")
                if status == "draft" and c2.button("✉️ Mark as sent", key=f"send_{r.po_id}", type="primary", width="stretch"):
                    db.mark_po_sent(con, r.po_id)
                    st.rerun()
    st.markdown("**Received (latest 10)**")
    rec = pos[pos["status"] == "received"].head(10)
    st.dataframe(rec[["po_id", "supplier", "units", "cost_kzt", "created_at", "received_at"]], hide_index=True, width="stretch")

with tab4:
    sup = db.suppliers_table(con)
    st.dataframe(sup[["name", "tier", "phone", "lead_time_days", "rating", "products"]]
                 .rename(columns={"lead_time_days": "Lead time (days)"}), hide_index=True, width="stretch")
    pick = st.selectbox("Products of supplier", sup["name"], key="sup_pick")
    sid = int(sup[sup["name"] == pick].iloc[0]["supplier_id"])
    st.dataframe(db.df(con, """SELECT p.name AS product, ps.supplier_price_kzt AS price_kzt, ps.lead_time_days AS lead_days,
                               CASE ps.is_preferred WHEN 1 THEN 'preferred' ELSE 'backup' END AS role
                               FROM product_suppliers ps JOIN products p USING(product_id) WHERE ps.supplier_id = ?
                               ORDER BY p.name""", (sid,)), hide_index=True, width="stretch")
