"""Build and execute ai/demand_forecasting.ipynb (run: python ai/build_notebook.py)."""
import nbformat as nbf
from nbclient import NotebookClient
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Jetkiz Delivery: AI demand forecasting (proof of concept)

**Business question:** how many orders will come in each hour and zone tomorrow, and how many couriers
should we put on shift?

**Today:** the manager plans shifts "by feeling". Our data shows couriers do only ~0.9 orders per hour on shift,
while a courier can do ~3 orders per hour (experience of a team member who worked as a courier in Almaty).
At peak hours orders are late because of courier shortage, at quiet hours couriers wait.

**Plan of this notebook**
1. Load orders from the SQLite database and count them per date, hour and zone.
2. Explore the demand pattern.
3. Build features (hour, weekday, weekend, week number, zone).
4. Split the data by time: train on the past, test on the last 3 weeks.
5. Compare a simple **baseline** with a **Gradient Boosting** model using **MAE** and **MAPE**.
6. Turn the forecast into a courier plan (3 orders per courier-hour) that a dispatcher checks and approves.

> Data: synthetic dataset generated with realistic distributions based on the team's courier experience (`seed=42`).
> All code for the steps is in `ai/forecast.py`; the Streamlit app uses the same functions, so the numbers are the same.""")

code("""import sqlite3, sys
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path.cwd().parent if Path.cwd().name == "ai" else Path.cwd()
sys.path.insert(0, str(ROOT / "ai"))
import forecast as F

con = sqlite3.connect(ROOT / "db" / "jetkiz.db")
pd.set_option("display.width", 140)
print("History:", F.HISTORY_START, "-", F.HISTORY_END, "| capacity:", F.ORDERS_PER_COURIER_HOUR, "orders per courier-hour")""")

md("""## Step 1. Load the data
We count **all created orders** (cancelled orders are also real demand) per date, hour (09-22) and zone.
Hours with no orders are filled with 0, so every zone-hour has a row.""")
code("""hourly = F.load_hourly(con)
print(hourly.shape, "rows;", int(hourly["orders"].sum()), "orders")
hourly.head()""")

md("""## Step 2. Explore the demand
Two peaks: lunch (12-13) and evening (18-20). Weekends are higher. Central zones (Almaly, Bostandyk) have more orders.""")
code("""h = hourly.copy()
h["weekend"] = h["date"].dt.day_of_week >= 5
by_hour = h.groupby(["weekend", "date", "hour"])["orders"].sum().groupby(["weekend", "hour"]).mean().unstack(0)
by_hour.columns = ["Weekday", "Weekend"]
ax = by_hour.plot(marker="o", figsize=(8, 3.5), title="Average orders per hour (whole city)")
ax.set_ylabel("orders"); plt.show()
h.groupby("name")["orders"].sum().sort_values().plot.barh(figsize=(6, 3), title="Orders by zone (3 months)"); plt.show()""")

md("""## Step 3. Features
For the **model**: `hour`, `dow` (day of week), `is_weekend`, `week_index` (slow trend) and one column per zone.
We use the week number, not the day number, so the trees cannot memorise single days.

For the **baseline**: `avg_4w` = the average of the same hour, same weekday and same zone over the previous 4 weeks
(a "seasonal naive" forecast, see Hyndman & Athanasopoulos, *Forecasting: Principles and Practice*).""")
code("""data = F.add_features(hourly)
data[["date", "hour", "name", "orders", "dow", "is_weekend", "week_index", "lag_7", "lag_14", "avg_4w"]].tail()""")

md("""## Step 4. Time-based split
We must not mix the future into training. So we train on the past and test on the **last 21 days**
(10-30 November). A random split would be too optimistic.""")
code("""train, test = F.split(data)
print("train:", train["date"].min().date(), "-", train["date"].max().date(), len(train), "rows")
print("test: ", test["date"].min().date(), "-", test["date"].max().date(), len(test), "rows")""")

md("""## Step 5. Baseline and model
* **Baseline**: `avg_4w` (no learning, just the past average).
* **Model**: `GradientBoostingRegressor` (scikit-learn), 300 small trees, `random_state=42`.""")
code("""model = F.make_model().fit(F.model_matrix(train), train["orders"])
test = test.copy()
test["baseline"] = test["avg_4w"]
test["model"] = model.predict(F.model_matrix(test)).clip(0)
test[["date", "hour", "name", "orders", "baseline", "model"]].head(8).round({"baseline": 2, "model": 2})""")

md("""## Step 6. Measure the results
* **MAE** (mean absolute error) = average of |actual − forecast|, in orders. Easy to explain: "on average we miss by X orders".
* **MAPE** (mean absolute percentage error) = average of |actual − forecast| / actual, in %. We compute it on
  **city-hour totals** (hours with at least one order), because zone-hours often have 0-2 orders and the percentage explodes.
* **Under-staffed zone-hours**: share of zone-hours where the plan (forecast × 1.2 ÷ 3, rounded up) gives fewer couriers
  than the real orders needed. This is the business metric.""")
code("""res = F.evaluate(con)
res["metrics"]""")

md("""**How to read it:** the model is better than the baseline on MAE (about 8% smaller error per zone-hour) and gives
fewer under-staffed zone-hours; MAPE over all hours is about the same (quiet hours are noisy). The improvement is modest because hourly demand at zone level is small and very random
(1-3 orders). Real data with weather and holidays would be needed for a bigger gain.""")
code("""city = res["city"]
week = city[city["date"] >= city["date"].max() - pd.Timedelta(days=6)].copy()
week["t"] = week["date"].dt.strftime("%a %d") + " " + week["hour"].astype(str) + "h"
ax = week.plot(x="t", y=["orders", "baseline", "model"], figsize=(12, 3.5), title="Last test week: actual vs forecast (city total per hour)")
ax.set_xlabel(""); ax.set_ylabel("orders"); plt.xticks(rotation=90, fontsize=6); plt.tight_layout(); plt.show()""")
code("""res["importance"].head(8).round(3)""")

md("""## Step 7. From forecast to couriers
Rule (courier experience: ~25 orders in an 8-hour shift ≈ 3 orders per hour):

**couriers in a zone-hour = ⌈ forecast × (1 + buffer) ÷ 3 ⌉**, buffer = 20% by default.

Below is the plan for the first day after the history. In the app, the dispatcher can edit every cell and approve the plan.""")
code("""from datetime import timedelta
target = F.HISTORY_END + timedelta(days=1)
fc = F.forecast_days(con, target)
plan = F.shift_plan(fc, buffer=0.2)
print(f"{target}: forecast {fc['forecast'].sum():.0f} orders (baseline {fc['baseline'].sum():.0f})")
grid = plan.pivot_table(index="name", columns="hour", values="couriers", aggfunc="sum")
manual = pd.read_sql_query("SELECT AVG(h) AS h FROM (SELECT SUM(end_hour-start_hour) h FROM courier_shifts WHERE source='manual' GROUP BY shift_date)", con)["h"][0]
print("Courier-hours in the AI plan:", int(grid.values.sum()), "| typical manual day:", round(manual))
grid""")

md("""## Step 8. Evaluation and human-in-the-loop
**Benefits:** fewer couriers waiting at quiet hours, more couriers at peaks, plans in minutes instead of guesses,
fairer shift distribution.

**Costs:** small (open-source scikit-learn, runs on the same server); some time for retraining every week.

**Limitations:** synthetic data; no weather, holidays, events or promotions; new zones have no history; hourly demand per zone
is small and noisy; the rule "3 orders per hour" is from one courier's experience.

**Risks:** a wrong forecast → too few couriers → late orders; unfair shifts for couriers if the plan is used blindly;
couriers may not trust the algorithm.

**Human in the loop:** the system only *recommends*. The dispatcher sees the forecast and the baseline, adds a safety
buffer, edits cells (rain, holidays, sick couriers) and presses **Approve**. The approved plan is saved with the
dispatcher's name in `courier_shifts`. The manager checks forecast errors weekly on the dashboard.""")

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = ROOT / "ai" / "demand_forecasting.ipynb"
NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(ROOT / "ai")}}).execute()
nbf.write(nb, out)
print("saved", out)
