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
    st.caption("Courier app (demo): every courier with an active order is listed here. The courier picks the order up, "
               "delivers it and can report an address problem.")
    active = db.df(con, """SELECT o.order_id, o.status, d.courier_id, k.full_name AS courier, k.vehicle_type
                           FROM deliveries d JOIN orders o ON o.order_id = d.order_id JOIN couriers k ON k.courier_id = d.courier_id
                           WHERE o.status IN ('ready', 'out_for_delivery') ORDER BY o.created_at""")
    if active.empty:
        st.info("No courier has an active order. Assign a courier in the first tab.")
    for r in active.itertuples():
        o = db.order_details(con, r.order_id)
        cid = int(r.courier_id)
        with st.container(border=True):
            st.markdown(f"🛵 **{r.courier}** (#{cid}, {r.vehicle_type}) · **Order #{r.order_id}** · "
                        f"{ui.badge(db.STATUS_LABEL[r.status], 'info')}", unsafe_allow_html=True)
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
    if len(board):
        st.dataframe(board, hide_index=True, width="stretch")
    else:
        st.success("No active orders.")
