"""Manager: demo tools - reset all data to the starting demo state (there is no reset_demo.bat on the cloud)."""
import streamlit as st

import ui

user = ui.require_role("manager")
con = ui.get_con()
db = ui.db

ui.header("🧰 Demo tools", "Manager", "reset the shared demo database")
st.warning("⚠️ **Reset demo data** deletes ALL orders, stock changes, purchase orders and new users made since the start, "
           "and creates the synthetic database again (seed 42). The database is shared by everyone who uses this app.")
sure = st.checkbox("I understand", key="reset_sure")
if st.button("Reset demo data", type="primary", disabled=not sure, key="reset_btn"):
    import generate_data
    try:
        con.close()                                   # release the file (needed on Windows)
    except Exception:
        pass
    st.cache_resource.clear()
    st.cache_data.clear()
    generate_data.generate(db.db_path())
    st.cache_resource.clear()
    st.cache_data.clear()
    st.session_state["reset_done"] = True
    st.rerun()
if st.session_state.pop("reset_done", False):
    st.success("✅ Demo data was reset. customer2 is 'At risk' again and Eggs are just above the reorder point.")
c = ui.get_con()
st.caption(f"Now in the database: {c.execute('SELECT COUNT(*) FROM orders').fetchone()[0]} orders · "
           f"{db.low_stock_count(c)} low-stock items · customer2 group: "
           f"{c.execute('SELECT segment FROM customers WHERE customer_id = 2').fetchone()[0]}")
