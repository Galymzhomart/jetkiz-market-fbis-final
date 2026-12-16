"""Customer: catalog with categories and search, product cards with stock, add to cart."""
import streamlit as st

import ui

user = ui.require_role("customer")
con = ui.get_con()
db = ui.db

st.title("🛍️ Shop")
promo = db.customer_promo(con, user["customer_id"])
if promo:
    st.success(f"🎁 **Your offer: {promo['code']}** — {promo['discount_pct']}% off. "
               f"{promo['description']}. It is applied automatically in your cart.")

q = st.text_input("Search products", placeholder="milk, bread, eggs…", key="shop_search")
cats = db.categories(con)
cat_names = ["All categories"] + [f"{r.icon} {r.name}" for r in cats.itertuples()]
cat_pick = st.selectbox("Category", cat_names, key="shop_cat")
cat_id = None if cat_pick == cat_names[0] else int(cats.iloc[cat_names.index(cat_pick) - 1]["category_id"])

n, total = ui.cart_count(), 0
cart = ui.cart()
products = db.catalog(con, cat_id, q)
price = {r.product_id: r.price_kzt for r in db.catalog(con).itertuples()}
total = sum(price[p] * qty for p, qty in cart.items())
if n:
    st.page_link("app/pages/customer_cart.py", label=f"🧺 Open cart · {n} items · {ui.money(total)}", width="stretch")

if products.empty:
    st.info("Nothing found. Try another word.")
for r in products.itertuples():
    text, kind = db.stock_label(int(r.available), int(r.reorder_point))
    in_cart = cart.get(r.product_id, 0)
    with st.container(border=True):
        c1, c2 = st.columns([3, 2], vertical_alignment="center")
        c1.markdown(f"**{r.icon} {r.name}**  \n{ui.money(r.price_kzt)} / {r.unit}")
        c1.markdown(ui.badge(text, kind), unsafe_allow_html=True)
        left = int(r.available) - in_cart
        label = "Out of stock" if r.available <= 0 else ("Max in cart" if left <= 0 else ("＋ Add" if not in_cart else f"＋ Add ({in_cart} in cart)"))
        if c2.button(label, key=f"add_{r.product_id}", disabled=left <= 0, width="stretch", type="primary" if not in_cart else "secondary"):
            cart[r.product_id] = in_cart + 1
            st.rerun()
if n:
    st.page_link("app/pages/customer_cart.py", label=f"🧺 Open cart · {n} items · {ui.money(total)}", width="stretch")
