"""Manager: AI demand forecast per product -> reorder recommendation (human-in-the-loop)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db

ui.header("🔮 AI demand forecast", "Manager", "Gradient Boosting model vs a simple seasonal baseline · feeds the reorder suggestion")
import forecast  # noqa: E402

fc = ui.ai_forecast(str(db.db_path()), db.today_str())
ev = ui.ai_evaluation(str(db.db_path()), db.today_str())

m1, m2, m3 = st.columns(3)
m1.metric("MAE per product-day — AI model", f"{ev['mae_model']:.2f} units", border=True)
m2.metric("MAE — baseline (4-week same-weekday avg)", f"{ev['mae_baseline']:.2f} units", border=True)
gain = (1 - ev["mae_model"] / ev["mae_baseline"]) * 100
m3.metric("Model vs baseline", f"{abs(gain):.1f}% " + ("lower" if gain > 0 else "higher") + " error", "model is better" if gain > 0 else "baseline is better",
          delta_color="normal" if gain > 0 else "inverse", border=True)
st.caption(f"Time split: trained on {ev['train_period'][0]} → {ev['train_period'][1]}, tested on the last 3 weeks "
           f"({ev['test_period'][0]} → {ev['test_period'][1]}). MAE = mean absolute error in units per product per day. "
           "Data is synthetic (random sales around a weekly pattern), so some noise cannot be predicted.")

prods = db.df(con, "SELECT product_id, name FROM products WHERE is_active = 1 ORDER BY name")
default = int(prods.index[prods["name"] == "Eggs (10 pcs)"][0]) if (prods["name"] == "Eggs (10 pcs)").any() else 0
i = st.selectbox("Product", range(len(prods)), index=default, format_func=lambda j: prods.iloc[j]["name"], key="ai_prod")
pid, pname = int(prods.iloc[i]["product_id"]), prods.iloc[i]["name"]

hist = forecast.history_for_product(con, pid, 28)
f = fc[fc["product_id"] == pid].head(14)
fig = go.Figure()
fig.add_scatter(x=hist["date"], y=hist["units"], mode="lines+markers", name="Actual sales", line=dict(color="#555"))
fig.add_scatter(x=f["date"], y=f["forecast"], mode="lines+markers", name="AI forecast", line=dict(color="#1f7a4d", width=3))
fig.add_scatter(x=f["date"], y=f["baseline"], mode="lines", name="Baseline", line=dict(color="#aaa", dash="dot"))
fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10), title=f"{pname}: units per day, actual and next 14 days",
                  legend=dict(orientation="h", y=-0.2))
st.plotly_chart(fig, width="stretch")

st.subheader("Reorder recommendation")
rec = db.reorder_suggestions(con, forecast.forecast_dict(fc), product_ids=[pid])
if rec.empty:
    st.info("No supplier is linked to this product.")
else:
    r = rec.iloc[0]
    inv = db.inventory_table(con)
    row = inv[inv["product_id"] == pid].iloc[0]
    st.write(f"Available now: **{int(row['available'])}** · reorder point: **{int(row['reorder_point'])}** · already on order: **{int(row['on_order'])}**")
    st.write(f"Forecast demand in the next {int(r['horizon_days'])} days (supplier lead time {int(r['lead_time_days'])} d + 7 d review): "
             f"**{r['expected_demand']} units**; safety stock **{int(r['safety_stock'])}**.")
    st.markdown(f"#### Suggested order: **{int(r['suggested_qty'])} units** from **{r['supplier']}** ({ui.money(r['est_cost_kzt'])})")
    needs = (row["available"] + row["on_order"]) <= row["reorder_point"]
    if not needs:
        st.success("Stock is above the reorder point — no need to order now.")
    qty = st.number_input("Quantity to order (you can change it)", 0, 5000, int(r["suggested_qty"]), key="ai_qty")
    if st.button("Create purchase order (draft)", type="primary", disabled=qty <= 0, key="ai_po"):
        po = db.create_purchase_order(con, int(r["supplier_id"]), [(pid, int(qty), int(r["unit_cost_kzt"]))], by=user["username"],
                                      note="from AI forecast page")
        st.success(f"Purchase order #{po} created. Send it in **Supply chain → Purchase orders**.")
    st.caption("Human-in-the-loop: the model only suggests. The manager decides and creates the order.")

with st.expander("Accuracy per product (last 3 weeks)"):
    st.dataframe(ev["per_product"].rename(columns={"avg_units": "Avg units/day"}), hide_index=True, width="stretch")
