"""Staff: dispatcher (courier assignment with recommendation) and the courier screen."""
import streamlit as st

import ui

user = ui.require_role("staff")
con = ui.get_con()
db = ui.db

ui.header("🛵 Couriers & delivery", "Staff", "ready → courier assigned → out for delivery → delivered")
st.button("🔄 Refresh", key="refresh_disp")
tab1, tab2, tab3 = st.tabs(["Assign courier", "Courier screen", "Active board"])

with tab1:
    ready = db.orders_in_status(con, "ready")
    ready = ready[ready["courier_id"].isna()]
    if ready.empty:
        st.success("No packed orders waiting for a courier.")
    for r in ready.itertuples():
        with st.container(border=True):
            st.markdown(f"**Order #{r.order_id}** · {r.zone} · {r.customer} · {ui.money(r.total_kzt)} · packed {r.last_change[11:16]}")
            rec = db.recommend_courier(con, r.order_id)
            if rec is None:
                st.warning("No free courier online.")
                continue
            st.info(f"⭐ Recommended: **{rec['full_name']}** ({rec['vehicle_type']}, home zone {rec['zone']}) — {rec['reason']}")
            c1, c2 = st.columns(2)
            if c1.button("Assign recommended courier", key=f"asg_{r.order_id}", type="primary", width="stretch"):
                db.assign_courier(con, r.order_id, int(rec["courier_id"]), by=f"{user['username']} (recommendation)")
                st.rerun()
            cand = db.courier_candidates(con, r.order_id)
            names = [f"{x.full_name} · {x.zone} · {x.orders_today} today" for x in cand.itertuples()]
            pick = c2.selectbox("…or choose manually", range(len(names)), format_func=lambda i: names[i], key=f"man_{r.order_id}")
            if c2.button("Assign chosen", key=f"man_btn_{r.order_id}", width="stretch"):
                db.assign_courier(con, r.order_id, int(cand.iloc[pick]["courier_id"]), by=f"{user['username']} (manual)")
                st.rerun()

with tab2:
    st.caption("Courier app (demo): choose a courier and update the delivery status.")
    cs = db.couriers(con)
    busy = cs[cs["is_online"] == 1]
    names = [f"#{x.courier_id} {x.full_name} · {x.zone_name}" for x in busy.itertuples()]
    pick = st.selectbox("Courier", range(len(names)), format_func=lambda i: names[i], key="courier_pick")
    cid = int(busy.iloc[pick]["courier_id"])
    mine = db.courier_orders(con, cid)
    if mine.empty:
        st.info("No orders for this courier.")
    for r in mine.itertuples():
        o = db.order_details(con, r.order_id)
        with st.container(border=True):
            st.markdown(f"**Order #{r.order_id}** · {ui.badge(db.STATUS_LABEL[r.status], 'info')}", unsafe_allow_html=True)
            st.write(f"📍 {db.format_address(o)} · {o['zone_name']}")
            st.write(f"👤 {o['customer_name']} · {o['customer_phone']}")
            if o["issue_reported"]:
                st.warning(f"Issue reported: {o['issue_reported']}")
            if r.status == "ready":
                if st.button("📦 Picked up — start delivery", key=f"pick_{r.order_id}", type="primary", width="stretch"):
                    db.courier_pick_up(con, r.order_id, by=f"courier #{cid}")
                    st.rerun()
            else:
                c1, c2 = st.columns(2)
                if c1.button("✅ Delivered", key=f"deliv_{r.order_id}", type="primary", width="stretch"):
                    db.courier_deliver(con, r.order_id, by=f"courier #{cid}")
                    st.rerun()
                if c2.button("⚠️ Can't find address", key=f"iss_{r.order_id}", width="stretch"):
                    db.report_issue(con, r.order_id, "address_issue")
                    st.rerun()

with tab3:
    rows = []
    for s in ("paid", "packing", "ready", "out_for_delivery"):
        d = db.orders_in_status(con, s)
        if not d.empty:
            d["minutes_open"] = d["created_at"].apply(lambda t: round(db._minutes_between(t, db.now_str()), 0))
            d["risk"] = d["minutes_open"].apply(lambda m: "LATE" if m > 45 else ("at risk" if m > 35 else "ok"))
            rows.append(d[["order_id", "status", "zone", "customer", "courier", "minutes_open", "risk"]])
    import pandas as pd
    board = pd.concat(rows) if rows else pd.DataFrame()
    st.dataframe(board, hide_index=True, width="stretch") if len(board) else st.success("No active orders.")
