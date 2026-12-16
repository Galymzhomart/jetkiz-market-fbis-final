"""Customer: rate a delivered order (FR5)."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import db, get_con, header  # noqa: E402

con = get_con()
header("⭐ Rate delivery", "Customer", "ratings go to the CRM part of the system and to the dashboard")

sample = db.sample_customers(con)
last = st.session_state.get("last_customer_id")
if last and last not in sample["customer_id"].tolist():
    row = con.execute("SELECT customer_id, full_name, phone FROM customers WHERE customer_id = ?", (last,)).fetchone()
    sample.loc[-1] = [row["customer_id"], row["full_name"], row["phone"], 0]
    sample = sample.sort_index().reset_index(drop=True)
ids = sample["customer_id"].tolist()
default = ids.index(last) if last in ids else 0
labels = {r.customer_id: f"{r.full_name} · {r.phone}" for r in sample.itertuples()}
cid = st.selectbox("Customer", ids, index=default, format_func=lambda i: labels[i], key="fb_customer")

orders = db.reviewable_orders(con, int(cid))
if orders.empty:
    st.info("No delivered orders without a review for this customer.")
    st.stop()
o_labels = {r.order_id: f"#{r.order_id} · {r.partner} · {r.created_at[:16]} · "
            f"{'late' if r.is_late else 'on time'}" for r in orders.itertuples()}
oid = st.selectbox("Order", orders["order_id"].tolist(), format_func=lambda i: o_labels[i], key="fb_order")
rating = st.slider("Rating (stars)", 1, 5, 5, key="fb_rating")
st.write("⭐" * rating)
comment = st.text_area("Short review (optional)", max_chars=300, key="fb_comment")
if st.button("Send review", type="primary", key="fb_send"):
    db.add_review(con, int(oid), int(rating), comment)
    st.success("Thank you! Your review is saved.")
