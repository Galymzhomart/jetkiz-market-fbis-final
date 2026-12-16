"""AI feature: daily demand forecast per product (Gradient Boosting vs a seasonal baseline).

Pipeline (all data comes from the shared database, table stock_movements, movement_type = 'sale'):
  1. units sold per product and day (days without sales = 0);
  2. features: weekday, weekend flag, week trend, category, and the product's own average demand
     (overall and for the same weekday) learned from the TRAINING period only;
  3. time-based split: the last 21 days are the test set; metric = MAE in units per product-day;
  4. baseline = average of the same weekday in the last 4 weeks (seasonal naive);
  5. the forecast for the next days feeds the reorder suggestion in supply chain
     (db_utils.reorder_suggestions). The manager decides whether to create the purchase order (human-in-the-loop).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

TEST_DAYS = 21
LAGS = [7, 14, 21, 28]
RANDOM_STATE = 42
HORIZON = 21


def load_daily(con: sqlite3.Connection, until: date | None = None) -> pd.DataFrame:
    """Units sold per date x product (complete grid, zeros filled). Today is excluded (day not finished)."""
    until = until or (date.today() - timedelta(days=1))
    raw = pd.read_sql_query(
        """SELECT substr(m.created_at, 1, 10) AS date, m.product_id, -SUM(m.qty) AS units
           FROM stock_movements m WHERE m.movement_type IN ('sale', 'return') AND m.ref_type = 'order'
           AND substr(m.created_at, 1, 10) <= ? GROUP BY 1, 2""", con, params=(until.isoformat(),))
    raw["date"] = pd.to_datetime(raw["date"])
    prods = pd.read_sql_query("SELECT product_id, category_id, name FROM products WHERE is_active = 1", con)
    dates = pd.date_range(raw["date"].min(), pd.Timestamp(until), freq="D")
    grid = pd.MultiIndex.from_product([dates, prods["product_id"]], names=["date", "product_id"]).to_frame(index=False)
    out = grid.merge(raw, how="left", on=["date", "product_id"]).fillna({"units": 0})
    out["units"] = out["units"].clip(lower=0).astype(float)
    return out.merge(prods, on="product_id")


def _calendar(d: pd.DataFrame, origin: pd.Timestamp) -> pd.DataFrame:
    d = d.copy()
    d["dow"] = d["date"].dt.day_of_week
    d["is_weekend"] = (d["dow"] >= 5).astype(int)
    d["week_index"] = (d["date"] - origin).dt.days // 7
    return d


def _encode(train: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Product averages learned from the training rows only (no leakage from the test period)."""
    return (train.groupby("product_id")["units"].mean().rename("prod_mean"),
            train.groupby(["product_id", "dow"])["units"].mean().rename("prod_dow_mean"))


def _matrix(d: pd.DataFrame, prod_mean: pd.Series, prod_dow: pd.Series, cats: list[int]) -> pd.DataFrame:
    x = d[["dow", "is_weekend", "week_index"]].copy()
    x["prod_mean"] = d["product_id"].map(prod_mean).fillna(0).values
    keys = list(zip(d["product_id"], d["dow"]))
    x["prod_dow_mean"] = [prod_dow.get(k, np.nan) for k in keys]
    x["prod_dow_mean"] = x["prod_dow_mean"].fillna(x["prod_mean"])
    for c in cats:
        x[f"cat_{c}"] = (d["category_id"] == c).astype(int).values
    return x


def make_model() -> GradientBoostingRegressor:
    return GradientBoostingRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8,
                                     random_state=RANDOM_STATE)


def evaluate(con: sqlite3.Connection) -> dict:
    """Train on the past, test on the last 3 weeks. Returns MAE of the model and of the baseline."""
    d = load_daily(con)
    origin = d["date"].min()
    d = _calendar(d, origin).sort_values(["product_id", "date"])
    g = d.groupby("product_id")["units"]
    for lag in LAGS:
        d[f"lag_{lag}"] = g.shift(lag)
    d["baseline"] = d[[f"lag_{lag}" for lag in LAGS]].mean(axis=1)           # seasonal naive: same weekday, last 4 weeks
    cutoff = d["date"].max() - pd.Timedelta(days=TEST_DAYS - 1)
    train, test = d[d["date"] < cutoff].copy(), d[d["date"] >= cutoff].copy()
    cats = sorted(d["category_id"].unique())
    pm, pdw = _encode(train)
    model = make_model().fit(_matrix(train, pm, pdw, cats), train["units"])
    test["model"] = np.clip(model.predict(_matrix(test, pm, pdw, cats)), 0, None)
    mae = {"model": float(np.mean(np.abs(test["units"] - test["model"]))),
           "baseline": float(np.mean(np.abs(test["units"] - test["baseline"])))}
    per_product = (test.assign(err_model=(test["units"] - test["model"]).abs(),
                               err_base=(test["units"] - test["baseline"]).abs())
                   .groupby(["product_id", "name"], as_index=False)
                   .agg(avg_units=("units", "mean"), MAE_model=("err_model", "mean"), MAE_baseline=("err_base", "mean")))
    daily_total = test.groupby("date")[["units", "model", "baseline"]].sum().reset_index()
    return {"mae_model": mae["model"], "mae_baseline": mae["baseline"],
            "mae_total_model": float(np.mean(np.abs(daily_total["units"] - daily_total["model"]))),
            "mae_total_baseline": float(np.mean(np.abs(daily_total["units"] - daily_total["baseline"]))),
            "per_product": per_product.round(2), "test": test, "train_rows": len(train), "test_rows": len(test),
            "train_period": (train["date"].min().date(), train["date"].max().date()),
            "test_period": (test["date"].min().date(), test["date"].max().date())}


def forecast_demand(con: sqlite3.Connection, horizon: int = HORIZON, start: date | None = None) -> pd.DataFrame:
    """Forecast units per product for `horizon` days starting today. Trained on the whole history."""
    hist = load_daily(con)
    origin = hist["date"].min()
    hist = _calendar(hist, origin)
    cats = sorted(hist["category_id"].unique())
    pm, pdw = _encode(hist)
    model = make_model().fit(_matrix(hist, pm, pdw, cats), hist["units"])
    start = start or date.today()
    dates = pd.date_range(pd.Timestamp(start), periods=horizon, freq="D")
    prods = hist[["product_id", "category_id", "name"]].drop_duplicates()
    fut = pd.MultiIndex.from_product([dates, prods["product_id"]], names=["date", "product_id"]).to_frame(index=False)
    fut = _calendar(fut.merge(prods, on="product_id"), origin)
    fut["forecast"] = np.clip(model.predict(_matrix(fut, pm, pdw, cats)), 0, None)
    # baseline: mean of the same weekday over the last 4 weeks of history
    last4 = hist[hist["date"] > hist["date"].max() - pd.Timedelta(days=28)]
    base = last4.groupby(["product_id", "dow"])["units"].mean().rename("baseline").reset_index()
    fut = fut.merge(base, on=["product_id", "dow"], how="left")
    return fut[["date", "product_id", "name", "forecast", "baseline"]].sort_values(["product_id", "date"]).reset_index(drop=True)


def forecast_dict(fc: pd.DataFrame) -> dict[int, list[float]]:
    """{product_id: [units per day, starting today]} for db_utils.reorder_suggestions."""
    return {int(pid): g.sort_values("date")["forecast"].tolist() for pid, g in fc.groupby("product_id")}


def history_for_product(con: sqlite3.Connection, product_id: int, days: int = 28) -> pd.DataFrame:
    d = load_daily(con)
    d = d[d["product_id"] == product_id]
    return d[d["date"] > d["date"].max() - pd.Timedelta(days=days)][["date", "units"]]


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(__file__).rsplit("ai", 1)[0] + "app")
    import db_utils
    c = db_utils.get_conn()
    r = evaluate(c)
    print("MAE per product-day  model:", round(r["mae_model"], 3), " baseline:", round(r["mae_baseline"], 3))
    print("MAE total units/day  model:", round(r["mae_total_model"], 1), " baseline:", round(r["mae_total_baseline"], 1))
    print(forecast_demand(c).head())
