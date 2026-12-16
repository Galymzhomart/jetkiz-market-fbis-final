"""Customer: cart, address check, TEST-mode payment, order creation (stock is written off on payment)."""
import pandas as pd
import streamlit as st

import ui

user = ui.require_role("customer")
con = ui.get_con()
db = ui.db
cid = user["customer_id"]
cart = ui.cart()

st.title("🧺 Cart & checkout")
if st.session_state.get("order_done"):
    oid = st.session_state.pop("order_done")
    st.success(f"✅ Order #{oid} is paid (TEST) and sent to the warehouse. Stock was updated.")
    st.page_link("app/pages/customer_orders.py", label="📦 Track my order", width="stretch")
    st.stop()
if not cart:
    st.info("Your cart is empty.")
    st.page_link("app/pages/customer_shop.py", label="🛍️ Go to the shop", width="stretch")
    st.stop()

# ---------- cart lines ----------
cat = db.catalog(con).set_index("product_id")
for pid in list(cart):
    p = cat.loc[pid]
    avail = int(p["available"])
    with st.container(border=True):
        c1, c2, c3 = st.columns([4, 3, 1], vertical_alignment="center")
        c1.markdown(f"**{p['name']}**  \n{ui.money(p['price_kzt'])} × {cart[pid]} = **{ui.money(p['price_kzt'] * cart[pid])}**")
        if avail <= 0:
            c2.error("Out of stock")
            cart.pop(pid)
            st.rerun()
        newq = c2.number_input("Qty", min_value=1, max_value=max(avail, 1), value=min(cart[pid], avail), step=1,
                               key=f"q_{pid}", label_visibility="collapsed")
        if newq != cart[pid]:
            cart[pid] = int(newq)
            st.rerun()
        if c3.button("🗑", key=f"del_{pid}", help="Remove"):
            cart.pop(pid)
            st.rerun()
        if avail <= p["reorder_point"]:
            c1.caption(f"Only {avail} left in stock")

# ---------- address ----------
st.subheader("Delivery address")
saved = db.customer_addresses(con, cid)
options = [f"{r.zone_name}: {db.format_address(r._asdict())}" for r in saved.itertuples()] + ["➕ New address"]
pick = st.selectbox("Address", range(len(options)), format_func=lambda i: options[i], key="addr_pick")
address, zone_id = None, None
if pick < len(saved):
    row = saved.iloc[pick]
    address, zone_id = int(row["address_id"]), int(row["zone_id"])
    errs = db.validate_address(row.to_dict())
    st.caption("✅ Address is complete and verified" if not errs else "⚠️ " + " ".join(errs))
else:
    zones = db.zones(con)
    zi = st.selectbox("District (zone)", range(len(zones)), format_func=lambda i: zones.iloc[i]["name"], key="zone_pick")
    z = zones.iloc[zi]
    atype = st.radio("Address type", ["apartment", "private_house", "office"], horizontal=True, key="atype",
                     format_func=lambda t: {"apartment": "Apartment", "private_house": "Private house", "office": "Office"}[t])
    c1, c2 = st.columns([3, 1])
    street = c1.text_input("Street / microdistrict *", key="street")
    building = c2.text_input("House *", key="building")
    need = atype in ("apartment", "office")
    c1, c2, c3 = st.columns(3)
    entrance = c1.text_input("Entrance" + (" *" if need else ""), key="entrance")
    floor = c2.text_input("Floor" + (" *" if need else ""), key="floor")
    apartment = c3.text_input("Flat" + (" *" if atype == "apartment" else ""), key="apartment")
    landmark = st.text_input("Landmark" + (" *" if atype == "private_house" else ""), placeholder="green gate, next to the school", key="landmark")
    with st.expander("Map point (default = district centre)"):
        lat = st.number_input("Latitude", value=float(z["center_lat"]), format="%.5f", key=f"lat_{zi}")
        lon = st.number_input("Longitude", value=float(z["center_lon"]), format="%.5f", key=f"lon_{zi}")
        st.map(pd.DataFrame({"lat": [lat], "lon": [lon]}), zoom=11, height=180)
    lat = st.session_state.get(f"lat_{zi}", float(z["center_lat"]))
    lon = st.session_state.get(f"lon_{zi}", float(z["center_lon"]))
    address = {"zone_id": int(z["zone_id"]), "address_type": atype, "street": street, "building": building,
               "entrance": entrance, "floor": floor, "apartment": apartment, "landmark": landmark, "lat": lat, "lon": lon}
    zone_id = int(z["zone_id"])

# ---------- totals ----------
q = db.quote(con, cid, cart, zone_id)
st.subheader("Summary")
st.write(f"Items: **{ui.money(q['items_total'])}**")
if q["promo"]:
    st.write(f"🎁 Promo **{q['promo_code']}** (−{q['promo']['discount_pct']}%): **−{ui.money(q['discount'])}**")
fee_note = " (free delivery from 15 000 ₸)" if q["fee"] else " (free!)"
st.write(f"Delivery{fee_note}: **{ui.money(q['fee'])}**")
st.markdown(f"### Total: {ui.money(q['total'])}")

# ---------- payment (TEST MODE) ----------
st.subheader("Payment")
ui.test_mode_banner()
method = st.radio("Payment method", ["test_card", "kaspi_sim", "cash"], key="pay_method",
                  format_func=lambda m: {"test_card": "💳 Test card", "kaspi_sim": "📱 Kaspi (simulated)",
                                         "cash": "💵 Cash to the courier"}[m])
card = ""
if method == "test_card":
    card = st.text_input("Card number (test)", placeholder="4242 4242 4242 4242", key="card_no", max_chars=23,
                         help="Only test numbers are accepted. Anything else is declined. We keep only the last 4 digits.")
comment = st.text_input("Comment for the courier (optional)", key="order_comment")
if st.button(f"Pay {ui.money(q['total'])} (test)" if method != "cash" else "Place order", type="primary", width="stretch", key="pay_btn"):
    try:
        oid = db.place_order(con, cid, cart, address, method, card, comment or None, channel="mobile")
        cart.clear()
        st.session_state["order_done"] = oid
        st.rerun()
    except ValueError as e:
        st.error(str(e))
