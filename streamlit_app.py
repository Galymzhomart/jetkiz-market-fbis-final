"""Jetkiz Market - entry point (Streamlit Community Cloud main file).

Run:  streamlit run streamlit_app.py

Login with 3 roles (customer / staff / manager). Each role gets its own pages in the menu and every page
checks the role again (ui.require_role). If the database file is missing it is created by db/generate_data.py.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for p in (ROOT / "app", ROOT / "ai", ROOT / "db"):
    sys.path.insert(0, str(p))

import streamlit as st  # noqa: E402

user = st.session_state.get("user")
# customer pages are phone-first (centered); staff and manager use the wide layout
st.set_page_config(page_title="Jetkiz Market", page_icon="🛒",
                   layout="centered" if (user is None or user["role"] == "customer") else "wide",
                   initial_sidebar_state="auto")

import ui  # noqa: E402

ui.inject_css()
con = ui.get_con()

PAGES = {
    "customer": [
        st.Page("app/pages/customer_shop.py", title="Shop", icon="🛍️", default=True),
        st.Page("app/pages/customer_cart.py", title="Cart & checkout", icon="🧺"),
        st.Page("app/pages/customer_orders.py", title="My orders", icon="📦"),
        st.Page("app/pages/customer_profile.py", title="My profile & offers", icon="👤"),
    ],
    "staff": [
        st.Page("app/pages/staff_picking.py", title="Packing queue", icon="📋", default=True),
        st.Page("app/pages/staff_dispatch.py", title="Couriers & delivery", icon="🛵"),
        st.Page("app/pages/staff_warehouse.py", title="Warehouse & stock", icon="🏬"),
    ],
    "manager": [
        st.Page("app/pages/manager_dashboard.py", title="Dashboard", icon="📊", default=True),
        st.Page("app/pages/manager_supply.py", title="Supply chain", icon="🚚"),
        st.Page("app/pages/manager_crm.py", title="CRM & promos", icon="🤝"),
        st.Page("app/pages/manager_ai.py", title="AI demand forecast", icon="🔮"),
        st.Page("app/pages/manager_users.py", title="Users", icon="👥"),
        st.Page("app/pages/manager_demo.py", title="Demo tools", icon="🧰"),
    ],
}


def login_page():
    st.title("🛒 Jetkiz Market")
    st.caption("Fast grocery delivery from our own dark store in Almaty · prototype with synthetic data")
    tab_login, tab_reg = st.tabs(["Log in", "Create customer account"])
    with tab_login:
        with st.form("login"):
            u = st.text_input("Username", key="login_user")
            p = st.text_input("Password", type="password", key="login_pass")
            ok = st.form_submit_button("Log in", type="primary", width="stretch")
        if ok:
            res = ui.db.authenticate(con, u, p)
            if res:
                st.session_state["user"] = res
                st.rerun()
            else:
                st.error("Wrong username or password.")
        st.caption("Demo accounts: customer1 / customer123 · customer2 / customer123 (At-risk group, sees a promo) · "
                   "staff1 / staff123 · manager1 / manager123")
    with tab_reg:
        with st.form("register"):
            name = st.text_input("Full name", key="reg_name")
            phone = st.text_input("Phone", placeholder="+7 701 123 45 67", key="reg_phone")
            ru = st.text_input("Username", key="reg_user")
            rp = st.text_input("Password (6+ characters)", type="password", key="reg_pass")
            go = st.form_submit_button("Create account", width="stretch")
        if go:
            try:
                st.session_state["user"] = ui.db.register_customer(con, name, phone, ru, rp)
                st.rerun()
            except ValueError as e:
                st.error(str(e))


if user is None:
    nav = st.navigation([st.Page(login_page, title="Log in", icon="🔐")], position="hidden")
else:
    with st.sidebar:
        st.markdown(f"### 🛒 Jetkiz Market\n**{user['display_name']}**  \nRole: `{user['role']}`")
        if user["role"] == "customer":
            st.caption(f"🧺 Cart: {ui.cart_count()} items")
        if st.button("Log out", key="logout", width="stretch"):
            ui.logout()
            st.rerun()
        st.caption("Synthetic data · payment in TEST mode")
    nav = st.navigation(PAGES[user["role"]])
nav.run()
