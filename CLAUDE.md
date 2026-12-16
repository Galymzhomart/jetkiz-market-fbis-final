# CLAUDE.md – project context

University group project (KBTU, course "Information Systems in Business", Endterm). Task: `Endterm.docx`.
Business: **Jetkiz Delivery** – fictional composite food/grocery delivery service in Almaty. Problem: manual
order handling (WhatsApp, calls, Excel) → address problems, late orders, idle/unfair couriers, no data.

## Rules
- Deliverables (report, slides, README, code comments, notebook) in simple English (B1–B2). Defense guide in Russian.
- Evidence = experience of a team member who worked as a delivery courier in Almaty (~25 orders per 7–8 h shift ≈
  3 orders/hour; addresses hard to find; wrong/incomplete addresses). Everything else is an **estimate** – mark it.
- No fake interviews, surveys or quotes. Dataset is synthetic, `seed=42`. Unsure facts → `[VERIFY]`.
- Numbers in report/slides come from `report/metrics.py` (never typed by hand). Keep `docs/01_research/assumptions.md`,
  `db/generate_data.py` constants and `report/business_case.py` consistent.
- `db/schema.sql` and `diagrams/erd.mmd` must match one-to-one (10 tables).

## Stack and layout
Python 3.11+, SQLite, Streamlit, pandas, plotly, scikit-learn. Offline on a laptop.
- `db/` schema, generator, queries; `app/` Streamlit (`Home.py` + `pages/`, logic in `db_utils.py`);
  `ai/forecast.py` (used by the notebook and the app); `report/`, `slides/` builders; `tests/` pytest.
- Run: `python db/generate_data.py` → `streamlit run app/Home.py`; tests: `python -m pytest -q`.
- Rebuild order after a data change: generate_data → run_queries → metrics → build_notebook → build_report → build_slides.

## Key decisions
Strategy: focused differentiation (speed + reliability, Almaty). Analysis: Value Chain + short Five Forces.
BPMN process: Order-to-Delivery. AI: hourly demand per zone, seasonal-naive baseline vs GradientBoosting,
MAE/MAPE, time split, couriers = ceil(forecast × (1+buffer) / 3), dispatcher approves. Agile (Scrum, 1-week sprints).
