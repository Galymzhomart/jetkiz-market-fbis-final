# Jetkiz Delivery – Information System Prototype

Endterm group project, course **Information Systems in Business (FBIS)**, KBTU, Almaty.
Instructor: Saimasaeva Sholpan.

Team: Nuraslanbek Yessentur (team lead), Adiz Ashirbekov, Alikhan Murat, Galymzhomart Bekmuratov, Didar Bakir.

**Jetkiz Delivery** is a fictional name for a representative composite food and grocery delivery service in Almaty
(~30 partners, 58 couriers, 2 dispatchers). Today orders are handled by hand (WhatsApp, calls, Excel): couriers
cannot find addresses, orders are late, couriers wait without work, and the manager has no data.
We designed an information system and built a working prototype:

- **Customer:** order with an address check (entrance, floor, landmark, map point), tracking, rating.
- **Dispatcher:** queue of new orders, recommended courier in one click, late orders.
- **Courier:** my orders with full address, status buttons with timestamps, "report problem".
- **Manager:** BI dashboard (6 main KPIs + 2 supporting metrics) and an AI demand forecast → courier shift plan approved by a human.

The data is a **synthetic dataset generated with realistic distributions based on the team's courier experience** (seed = 42).

## Deliverables (where to find each part of the task)

| Task item | File |
|---|---|
| **Short report (6–8 pages)** | [report/Jetkiz_Endterm_Report.docx](report/Jetkiz_Endterm_Report.docx) |
| **Presentation (7 slides)** | [slides/Jetkiz_Endterm_Presentation.pptx](slides/Jetkiz_Endterm_Presentation.pptx) |
| Part 1 – strategy, Value Chain, Five Forces, 10 requirements | [docs/02_part1_strategy.md](docs/02_part1_strategy.md), [diagrams/value_chain.png](diagrams/value_chain.png) |
| Part 2 – BPMN AS-IS / TO-BE, IS types, ERD, architecture, plan | [docs/03_part2_design.md](docs/03_part2_design.md), [diagrams/](diagrams/) |
| Part 3 – **working prototype** | [app/](app/) – run with `start_demo.bat` (see Quick start) |
| Part 3 – dataset (12,124 orders, 10 tables) | [db/jetkiz.db](db/jetkiz.db), [db/schema.sql](db/schema.sql), [db/generate_data.py](db/generate_data.py) |
| Part 3 – 10 SQL queries with business questions | [db/queries.sql](db/queries.sql), results: [docs/sql_results.md](docs/sql_results.md) |
| Part 3 – BI dashboard (screenshots) | [screenshots/10_dashboard.png](screenshots/10_dashboard.png), [docs/04_part3_prototype.md](docs/04_part3_prototype.md) |
| Part 4 – AI demand forecast (notebook) | [ai/demand_forecasting.ipynb](ai/demand_forecasting.ipynb) |
| Part 4 – change management and business case | [docs/05_part4_ai_change.md](docs/05_part4_ai_change.md) |
| References (10 sources, APA 7) | [docs/references.md](docs/references.md) |
| Contribution statement | [docs/contribution_statement.md](docs/contribution_statement.md) + commit history of this repository |
| Requirements checklist (task → file) | [docs/00_requirements_checklist.md](docs/00_requirements_checklist.md) |

## Quick start (Windows)

**Easiest way:** double-click `start_demo.bat` (first start installs libraries, 3–5 min). `reset_demo.bat` resets the demo database.

### Manual start (PowerShell)

Python 3.11 or newer is needed.

```powershell
cd C:\projects\jetkiz
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python db\generate_data.py
streamlit run app\Home.py
```

The app opens at <http://localhost:8501>. Choose a role in the sidebar.
If PowerShell blocks `Activate.ps1`, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python db/generate_data.py
streamlit run app/Home.py
```

### Other commands

| Command | What it does |
|---|---|
| `python db/generate_data.py` | Re-creates `db/jetkiz.db` (also resets the demo; works while the app is running) |
| `python db/run_queries.py` | Runs the 10 SQL queries, saves `docs/sql_results.md` |
| `python -m pytest -q` | 19 tests (logic + every page) on a copy of the database |
| `python ai/build_notebook.py` | Re-builds and executes `ai/demand_forecasting.ipynb` (or open it in Jupyter / VS Code) |
| `python report/metrics.py` | Collects all KPI and AI numbers into `report/metrics.json` |
| `python report/build_report.py` | Builds `report/Jetkiz_Endterm_Report.docx` |
| `python slides/build_slides.py` | Builds `slides/Jetkiz_Endterm_Presentation.pptx` |
| `python screenshots/take_screenshots.py` | With the app running: plays the full demo in Chrome and saves screenshots |
| `python diagrams/build_bpmn.py` | Re-generates the BPMN XML files |

### Diagrams (PNG export)

- **Mermaid** (`value_chain.mmd`, `erd.mmd`, `architecture.mmd`): `npx -p @mermaid-js/mermaid-cli mmdc -i diagrams/erd.mmd -o diagrams/erd.png -s 2`
  or paste the text into <https://mermaid.live> and download PNG.
- **BPMN** (`bpmn_as_is.bpmn`, `bpmn_to_be.bpmn`): `npx bpmn-to-image "diagrams/bpmn_as_is.bpmn;diagrams/bpmn_as_is.png"`,
  or open the file in <https://demo.bpmn.io> (drag and drop) → menu → *Download as PNG/SVG*. Also opens in Camunda Modeler.

## Project structure

```
Endterm.docx            task text
README.md, CLAUDE.md    this file, short context for AI-assisted sessions
requirements.txt        Python packages with versions
docs/                   all written parts (Part 1-4), checklist, references, defense guide (RU)
diagrams/               value chain, BPMN AS-IS/TO-BE (BPMN 2.0 XML + PNG), ERD, architecture
db/                     schema.sql, generate_data.py, jetkiz.db, queries.sql, run_queries.py
app/                    Streamlit prototype: Home.py, pages/, db_utils.py (logic), ui.py
ai/                     forecast.py (model), demand_forecasting.ipynb (executed notebook)
report/                 build_report.py -> Jetkiz_Endterm_Report.docx, metrics.py, business_case.py
slides/                 build_slides.py -> Jetkiz_Endterm_Presentation.pptx
screenshots/            app screenshots + take_screenshots.py
tests/                  pytest tests
```

## Team and roles

| Member | Role |
|---|---|
| Nuraslanbek Yessentur | Team lead, Part 1 (strategy, requirements), report editor, defense coordinator |
| Adiz Ashirbekov | Business analyst: BPMN AS-IS/TO-BE, IS types, implementation plan, change management |
| Alikhan Murat | Database engineer: ERD, schema, dataset generation, SQL queries |
| Galymzhomart Bekmuratov | App developer: Streamlit prototype |
| Didar Bakir | BI and AI: dashboard, AI demand forecasting notebook, business case |

## How each member contributes

Each member is responsible for their files and makes their own commits from their own GitHub account.

| Member | Files |
|---|---|
| Nuraslanbek Yessentur | `docs/02_part1_strategy.md`, `docs/01_research/assumptions.md`, `diagrams/value_chain.mmd`, `report/build_report.py`, `docs/defense_guide_RU.md`, `docs/00_requirements_checklist.md` |
| Adiz Ashirbekov | `diagrams/build_bpmn.py`, `diagrams/bpmn_as_is.*`, `diagrams/bpmn_to_be.*`, `docs/03_part2_design.md`, change management in `docs/05_part4_ai_change.md` |
| Alikhan Murat | `db/` (schema, generator, queries), `diagrams/erd.*`, `docs/sql_results.md` |
| Galymzhomart Bekmuratov | `app/`, `tests/`, `screenshots/`, `diagrams/architecture.*`, `docs/04_part3_prototype.md` |
| Didar Bakir | `app/pages/6_Dashboard.py`, `app/pages/7_Demand_Forecast.py`, `ai/`, `report/metrics.py`, `report/business_case.py`, `slides/` |

### Git for beginners (Windows)

1. Install Git: <https://git-scm.com/download/win> (keep default options). Tell Git who you are (once):
   ```powershell
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   ```
2. The team lead creates an empty GitHub repository and pushes the project (only once):
   ```powershell
   cd C:\projects\jetkiz
   git remote add origin https://github.com/<team-lead>/jetkiz-delivery.git
   git push -u origin main
   ```
   Then: GitHub → *Settings → Collaborators* → add the other 4 members.
3. Every member clones the repository:
   ```powershell
   git clone https://github.com/<team-lead>/jetkiz-delivery.git
   cd jetkiz-delivery
   ```
4. Create your own branch, for example:
   ```powershell
   git checkout -b alikhan-database
   ```
5. Edit **your** files, then save a commit:
   ```powershell
   git status
   git add db/queries.sql
   git commit -m "Add comment to query Q3"
   ```
6. Send the branch to GitHub:
   ```powershell
   git push -u origin alikhan-database
   ```
7. On GitHub press **Compare & pull request** → write what you changed → *Create pull request*.
   Another member reviews and presses **Merge**.
8. Before new work, get the latest version:
   ```powershell
   git checkout main
   git pull
   ```

Tip: do not commit the `.venv` folder (it is in `.gitignore`). If two people changed the same line, Git shows a
conflict – open the file, keep the right text, then `git add` and `git commit`.

## Honesty notes

- Evidence = experience of a team member who worked as a delivery courier in Almaty; all other numbers are estimates
  (`docs/01_research/assumptions.md`) and are marked "(estimate)".
- Dataset is synthetic (`seed=42`). All money values and market numbers are estimates and are marked as such.
