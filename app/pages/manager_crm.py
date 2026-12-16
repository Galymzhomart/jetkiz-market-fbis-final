"""Manager: CRM - customer groups, customer page with order history, automatic promo."""
import plotly.express as px
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db

ui.header("🤝 CRM & promos", "Manager", "groups are calculated automatically from order history")
c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
with c1.expander("How groups are calculated (simple rules)"):
    st.markdown(f"""
- **At risk** — last order more than **{db.AT_RISK_DAYS} days** ago → gets promo **COMEBACK15** (−15%) automatically.
- **VIP** — {db.VIP_ORDERS}+ orders or {db.VIP_SPEND_KZT:,} ₸+ spent → promo VIP5 (−5%).
- **Regular** — 2 or more orders.
- **New** — 0-1 orders → promo WELCOME10 (−10%).

The customer sees the promo when logging in (Shop page) and it is applied in the cart. The order keeps `promo_code` and the discount.""")
if c2.button("Recalculate groups", key="recalc", width="stretch"):
    st.toast(f"{db.refresh_segments(con)} customers changed group")
    st.rerun()

seg = db.segment_summary(con)
cols = st.columns(4)
for col, s in zip(cols, db.SEGMENTS):
    row = seg[seg["segment"] == s]
    n = int(row["customers"].iloc[0]) if len(row) else 0
    rev = int(row["revenue_kzt"].iloc[0]) if len(row) else 0
    col.metric(s, n, f"{ui.money(rev)} revenue", delta_color="off", border=True)

st.subheader("Promotions")
pu = db.promo_usage(con)
st.dataframe(pu.rename(columns={"code": "Code", "group_name": "Group", "discount_pct": "Discount %", "times_used": "Times used",
                                "discount_given_kzt": "Discount given ₸", "revenue_kzt": "Revenue of these orders ₸"}),
             hide_index=True, width="stretch")

st.subheader("Customers")
f1, f2 = st.columns(2)
segf = f1.selectbox("Group", ["All"] + db.SEGMENTS, key="crm_seg")
search = f2.text_input("Search name or phone", key="crm_search")
tab = db.crm_table(con, segf, search)
st.dataframe(tab.rename(columns={"customer_id": "ID", "full_name": "Name", "phone": "Phone", "segment": "Group", "orders": "Orders",
                                 "spent_kzt": "Spent ₸", "last_order": "Last order"}), hide_index=True, width="stretch", height=300)
if len(tab):
    labels = [f"#{r.customer_id} {r.full_name} · {r.segment}" for r in tab.head(300).itertuples()]
    pick = st.selectbox("Open customer page", range(len(labels)), format_func=lambda i: labels[i], key="crm_pick")
    p = db.customer_profile(con, int(tab.iloc[pick]["customer_id"]))
    st.markdown(f"### {p['full_name']} · {p['phone']}")
    kind = {"VIP": "ok", "Regular": "info", "New": "info", "At risk": "low"}[p["segment"]]
    st.markdown("Group: " + ui.badge(p["segment"], kind) + (f" · automatic promo: **{p['promo']['code']}**" if p["promo"] else ""),
                unsafe_allow_html=True)
    m1, m2, m3 = st.columns(3)
    m1.metric("Orders", p["n_orders"])
    m2.metric("Total purchases", ui.money(p["spent_kzt"]))
    m3.metric("Average rating", f"{p['avg_rating']:.1f}" if p["avg_rating"] else "-")
    st.markdown("**Order history**")
    st.dataframe(p["orders"], hide_index=True, width="stretch", height=260)
    if len(p["reviews"]):
        st.markdown("**Reviews**")
        st.dataframe(p["reviews"], hide_index=True, width="stretch")
