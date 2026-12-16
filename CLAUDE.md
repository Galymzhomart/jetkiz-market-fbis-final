# CLAUDE.md – project context

FBIS final project (KBTU, Almaty): **Jetkiz Market** – ONE working system with ONE SQLite database that links ERP, business
process, supply chain, CRM, e-commerce (mobile), BI dashboard, AI forecast and login with 3 roles.
Fictional composite company: a small dark-store grocery delivery service in Almaty. All data is synthetic (seed 42),
payment is TEST mode only (no real money, only last 4 digits of a test card are stored). Unsure facts → `[VERIFY]`.
Task: `docs/Final_Exam_Requirements.docx`.

## Layout
- `streamlit_app.py` entry (Streamlit Cloud main file): login + `st.navigation` per role; `app/pages/*` (customer_*, staff_*, manager_*)
- `app/db_utils.py` ALL business logic (orders, stock, PO, CRM groups, KPIs) – tested in `tests/test_market.py`
- `app/ui.py` shared helpers (role check `require_role` on every page, mobile CSS, cached AI calls); `app/security.py` PBKDF2
- `ai/forecast.py` daily demand per product (GradientBoosting vs seasonal baseline) → feeds `db_utils.reorder_suggestions`
- `db/schema.sql`, `db/reference_data.py`, `db/generate_data.py` (creates `db/jetkiz_market.db`; app auto-creates it if missing)
- `tests/` pytest (logic + page smoke tests) and `tests/e2e_demo.py` (Playwright demo story + screenshots)
- `slides/build_slides.py` → 3 slides; `docs/` README support, who_did_what, defense guide (RU); `diagrams/erd.mmd`

## Rules
- Run: `streamlit run streamlit_app.py`; tests: `python -m pytest -q`; reset data: `python db/generate_data.py`.
- Stock rule: payment writes off stock (`stock_movements` type=sale); `inventory.on_hand` always equals the sum of movements.
- Low stock: `on_hand - reserved <= reorder_point`. Reorder qty = forecast(lead+7 days) + safety − available − on order.
- `db/schema.sql` and `diagrams/erd.mmd` must match. No absolute paths in code (pathlib from repo root).
- Docs in simple English (B1); defense guide in Russian.
