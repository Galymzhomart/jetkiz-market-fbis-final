"""Jetkiz Delivery - prototype entry point.

Run:  streamlit run app/Home.py

There is no real login in this prototype: choose a role in the sidebar and the menu
shows the pages for that role.
"""
import streamlit as st

st.set_page_config(page_title="Jetkiz Delivery", page_icon="🛵", layout="wide")

ROLE_PAGES = {
    "Customer": [
        st.Page("pages/1_Create_Order.py", title="Create order", icon="🛒"),
        st.Page("pages/2_Track_Order.py", title="Track order", icon="📍"),
        st.Page("pages/3_Feedback.py", title="Rate delivery", icon="⭐"),
    ],
    "Dispatcher": [
        st.Page("pages/4_Dispatcher.py", title="Dispatcher panel", icon="🗂️"),
        st.Page("pages/7_Demand_Forecast.py", title="Forecast & shift plan", icon="🔮"),
    ],
    "Courier": [
        st.Page("pages/5_Courier.py", title="Courier app", icon="🚲"),
    ],
    "Manager": [
        st.Page("pages/6_Dashboard.py", title="BI dashboard", icon="📊"),
        st.Page("pages/7_Demand_Forecast.py", title="Forecast & shift plan", icon="🔮"),
    ],
}

with st.sidebar:
    st.markdown("### 🛵 Jetkiz Delivery")
    role = st.radio("Choose your role (prototype, no login)", list(ROLE_PAGES), key="role")
    st.caption("Synthetic data, seed=42. Reset the demo with `python db/generate_data.py`.")

home = st.Page("pages/0_Welcome.py", title="Home", icon="🏠", default=True)
nav = st.navigation({"Jetkiz": [home], role: ROLE_PAGES[role]})
nav.run()
