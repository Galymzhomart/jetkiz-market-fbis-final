"""Customer: create an order with a checked address (FR1)."""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header, money  # noqa: E402

con = get_con()
header("🛒 Create order", "Customer", "the address is checked before the order is sent")

# ---------- 1. Customer ----------
st.subheader("1. Customer")
mode = st.radio("Who is ordering?", ["Existing customer (demo)", "New customer"], horizontal=True, key="cust_mode")
if mode == "Existing customer (demo)":
    sample = db.sample_customers(con)
    labels = [f"{r.full_name} · {r.phone}" for r in sample.itertuples()]
    pick = st.selectbox("Customer", range(len(labels)), format_func=lambda i: labels[i], key="cust_pick")
    customer_name, customer_phone = sample.iloc[pick]["full_name"], sample.iloc[pick]["phone"]
else:
    customer_name = st.text_input("Full name", key="new_name")
    customer_phone = st.text_input("Phone", placeholder="+7 701 123 45 67", key="new_phone")
channel = st.selectbox("Order channel", ["app", "web", "phone"], key="channel",
                       help="'phone' = the dispatcher enters a phone/WhatsApp order for the customer")

# ---------- 2. Partner and items ----------
st.subheader("2. Partner and items")
parts = db.partners(con)
p_labels = [f"{r.name} ({r.category}, {r.zone_name})" for r in parts.itertuples()]
p_idx = st.selectbox("Restaurant or shop", range(len(parts)), format_func=lambda i: p_labels[i], key="partner")
partner_id = int(parts.iloc[p_idx]["partner_id"])
menu = db.partner_menu(con, partner_id)
cols = st.columns(3)
items = []
for i, (name, price) in enumerate(menu):
    with cols[i % 3]:
        q = st.number_input(f"{name} · {price} KZT", min_value=0, max_value=10, value=0, step=1, key=f"q_{partner_id}_{i}")
        if q:
            items.append((name, int(q), int(price)))
items_total = sum(q * p for _, q, p in items)

# ---------- 3. Delivery address ----------
st.subheader("3. Delivery address")
zones = db.zones(con)
z_idx = st.selectbox("Zone (district)", range(len(zones)), format_func=lambda i: zones.iloc[i]["name"], key="zone")
zone = zones.iloc[z_idx]
atype = st.radio("Address type", ["apartment", "private_house", "office"], horizontal=True, key="atype",
                 format_func=lambda t: {"apartment": "Apartment building / ЖК", "private_house": "Private house",
                                        "office": "Office"}[t])
c1, c2 = st.columns([3, 1])
street = c1.text_input("Street / microdistrict *", key="street")
building = c2.text_input("Building / house No. *", key="building")
c1, c2, c3 = st.columns(3)
need_flat = atype in ("apartment", "office")
entrance = c1.text_input("Entrance (подъезд)" + (" *" if need_flat else ""), key="entrance")
floor = c2.text_input("Floor" + (" *" if need_flat else ""), key="floor")
apartment = c3.text_input("Apartment" + (" *" if atype == "apartment" else ""), key="apartment")
landmark = st.text_input("Landmark (ориентир)" + (" *" if atype == "private_house" else ""),
                         placeholder="green gate, next to the school", key="landmark")
st.caption("Map point: in the real system the customer drops a pin on a 2GIS map. "
           "In the prototype you can edit the coordinates (default = zone centre).")
c1, c2 = st.columns(2)
lat = c1.number_input("Latitude", value=float(zone["center_lat"]), format="%.5f", key=f"lat_{z_idx}")
lon = c2.number_input("Longitude", value=float(zone["center_lon"]), format="%.5f", key=f"lon_{z_idx}")
st.map(pd.DataFrame({"lat": [lat], "lon": [lon]}), zoom=11, height=220)

# ---------- 4. Payment and submit ----------
st.subheader("4. Payment")
payment = st.selectbox("Payment method", ["kaspi", "card", "cash"], key="payment")
comment = st.text_input("Comment for the courier (optional)", key="comment")
fee = int(zone["delivery_fee_kzt"])
st.write(f"Items: **{money(items_total)}** · Delivery fee ({zone['name']}): **{money(fee)}** · "
         f"Total: **{money(items_total + fee)}**")

if st.button("Place order", type="primary", key="place"):
    address = {"zone_id": int(zone["zone_id"]), "address_type": atype, "street": street, "building": building,
               "entrance": entrance, "floor": floor, "apartment": apartment, "landmark": landmark,
               "lat": lat, "lon": lon}
    errors = db.validate_address(address)
    if not items:
        errors.append("Add at least one item.")
    if mode == "New customer" and not db.validate_phone(customer_phone):
        errors.append("Phone must look like +7 7XX XXX XX XX.")
    if errors:
        st.error("The order was not sent. Please fix:\n\n" + "\n".join(f"- {e}" for e in errors))
    else:
        cid = db.get_or_create_customer(con, customer_name, customer_phone)
        oid = db.create_order(con, cid, partner_id, items, address, channel, payment, comment or None)
        st.session_state["last_order_id"] = oid
        st.session_state["last_customer_id"] = cid
        st.success(f"Order #{oid} is created. The address is verified ✅. "
                   "The dispatcher sees it now. Open **Track order** to follow it.")
