"""Customer: profile, customer group (CRM) and personal offer."""
import streamlit as st

import ui

user = ui.require_role("customer")
con = ui.get_con()
db = ui.db
p = db.customer_profile(con, user["customer_id"])

st.title("👤 My profile & offers")
st.markdown(f"**{p['full_name']}** · {p['phone']}")
kind = {"VIP": "ok", "Regular": "info", "New": "info", "At risk": "low"}[p["segment"]]
st.markdown("Your group: " + ui.badge(p["segment"], kind), unsafe_allow_html=True)
c1, c2, c3 = st.columns(3)
c1.metric("Orders", p["n_orders"])
c2.metric("Spent", ui.money(p["spent_kzt"]))
c3.metric("Avg rating given", f"{p['avg_rating']:.1f}" if p["avg_rating"] else "-")

st.subheader("Your offer")
if p["promo"]:
    st.success(f"🎁 **{p['promo']['code']}** — {p['promo']['discount_pct']}% off your next order.\n\n{p['promo']['description']}. "
               "It is applied automatically in the cart.")
else:
    st.info("No special offer right now. Offers depend on your group: we miss you → discount; VIP → small discount on every order.")
st.caption("Groups: New (0-1 orders) · Regular (2+) · VIP (20+ orders or 150 000 ₸+) · At risk (no order for 30+ days).")

st.subheader("Saved addresses")
for r in db.customer_addresses(con, user["customer_id"]).itertuples():
    st.markdown(f"- {r.zone_name}: {db.format_address(r._asdict())} {'✅' if r.is_verified else ''}")
