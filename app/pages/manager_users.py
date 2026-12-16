"""Manager: users and roles."""
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db

ui.header("👥 Users", "Manager", "3 roles: customer, staff, manager")
st.dataframe(db.users_table(con), hide_index=True, width="stretch", height=320)
st.caption("Passwords are stored as PBKDF2-SHA256 hashes with a random salt (never in plain text).")
with st.form("new_staff"):
    st.markdown("**Add a staff or manager account**")
    c1, c2 = st.columns(2)
    uname = c1.text_input("Username", key="nu_name")
    disp = c2.text_input("Display name", key="nu_disp")
    pw = c1.text_input("Password (6+)", type="password", key="nu_pw")
    role = c2.selectbox("Role", ["staff", "manager"], key="nu_role")
    if st.form_submit_button("Create user", type="primary"):
        try:
            db.create_staff_user(con, uname, pw, disp, role)
            st.success("User created.")
            st.rerun()
        except ValueError as e:
            st.error(str(e))
