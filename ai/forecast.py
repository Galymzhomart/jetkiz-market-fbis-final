"""Demand forecasting for Jetkiz Delivery (AI proof of concept).

Goal: predict the number of orders per hour and zone, then turn it into the number of
couriers needed (3 orders per courier-hour, assumption B2). The dispatcher reviews,
changes and approves the plan (human-in-the-loop).

Used by:  ai/demand_forecasting.ipynb  and  app/pages/7_Demand_Forecast.py
"""
from __future__ import annotations

import math
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "db"))
from reference_data import HISTORY_END, HISTORY_START, ORDERS_PER_COURIER_HOUR  # noqa: E402

DB_PATH = ROOT / "db" / "jetkiz.db"
HOURS = list(range(9, 23))           # working hours 09:00-23:00 (orders start 9..22)
TEST_DAYS = 21                       # last 3 weeks are the test set (time-based split)
LAGS = [7, 14, 21, 28]               # same hour, same weekday, 1-4 weeks ago
FEATURES = ["hour", "dow", "is_weekend", "week_index"]   # + one-hot zone; lags are used only by the baseline
RANDOM_STATE = 42
PEAK_HOURS = [12, 13, 18, 19, 20]
PLAN_BUFFER = 0.2                    # default safety buffer (+20%) in the shift plan


# ------------------------------------------------------------------ data
def load_hourly(con: sqlite3.Connection) -> pd.DataFrame:
    """Orders per date x hour x zone (all orders created, also cancelled = real demand).
    Missing combinations are filled with 0. Only the history period is used."""
    raw = pd.read_sql_query(
        """SELECT substr(created_at, 1, 10) AS date, CAST(strftime('%H', created_at) AS INTEGER) AS hour,
                  zone_id, COUNT(*) AS orders
           FROM orders WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
           GROUP BY 1, 2, 3""", con, params=(HISTORY_START.isoformat(), HISTORY_END.isoformat()))
    zones = pd.read_sql_query("SELECT zone_id, name FROM zones", con)
    dates = pd.date_range(HISTORY_START, HISTORY_END, freq="D").strftime("%Y-%m-%d")
    grid = pd.MultiIndex.from_product([dates, HOURS, zones["zone_id"]], names=["date", "hour", "zone_id"]).to_frame(index=False)
    out = grid.merge(raw, how="left", on=["date", "hour", "zone_id"]).fillna({"orders": 0})
    out["orders"] = out["orders"].astype(float)
    out["date"] = pd.to_datetime(out["date"])
    return out.merge(zones, on="zone_id")


def add_features(data: pd.DataFrame) -> pd.DataFrame:
    """Calendar features for the model + lags (same hour and zone 7..28 days ago) for the baseline."""
    d = data.sort_values(["zone_id", "hour", "date"]).copy()
    d["dow"] = d["date"].dt.day_of_week
    d["is_weekend"] = (d["dow"] >= 5).astype(int)
    d["week_index"] = (d["date"] - pd.Timestamp(HISTORY_START)).dt.days // 7      # slow trend; weeks, not days, to avoid memorising single days
    g = d.groupby(["zone_id", "hour"])["orders"]
    for lag in LAGS:
        d[f"lag_{lag}"] = g.shift(lag)
    d["avg_4w"] = d[[f"lag_{lag}" for lag in LAGS]].mean(axis=1)
    return d.sort_values(["date", "hour", "zone_id"]).reset_index(drop=True)


def model_matrix(d: pd.DataFrame) -> pd.DataFrame:
    """Features for the model; zone is one-hot encoded."""
    x = d[FEATURES].copy()
    for z in sorted(d["zone_id"].unique()):
        x[f"zone_{z}"] = (d["zone_id"] == z).astype(int)
    return x


def make_model() -> GradientBoostingRegressor:
    return GradientBoostingRegressor(n_estimators=300, max_depth=3, learning_rate=0.05,
                                     subsample=0.8, random_state=RANDOM_STATE)


# ------------------------------------------------------------------ evaluation
def split(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Time-based split: the last TEST_DAYS days are the test set, everything before is training data."""
    cutoff = pd.Timestamp(HISTORY_END) - pd.Timedelta(days=TEST_DAYS - 1)
    return d[d["date"] < cutoff].copy(), d[d["date"] >= cutoff].copy()


def mape(actual: pd.Series, pred: pd.Series) -> float:
    """Mean absolute percentage error, only for rows where actual > 0."""
    mask = actual > 0
    return float(np.mean(np.abs((actual[mask] - pred[mask]) / actual[mask])) * 100)


def evaluate(con: sqlite3.Connection) -> dict:
    """Train on the past, test on the last 3 weeks. Returns metrics and the test predictions."""
    d = add_features(load_hourly(con))
    train, test = split(d)
    model = make_model().fit(model_matrix(train), train["orders"])
    test = test.copy()
    test["baseline"] = test["avg_4w"]                          # seasonal naive: mean of the last 4 same weekdays
    test["model"] = np.clip(model.predict(model_matrix(test)), 0, None)
    city = test.groupby(["date", "hour"])[["orders", "baseline", "model"]].sum().reset_index()
    peak = city["hour"].isin(PEAK_HOURS)
    need_actual = test["orders"].apply(couriers_needed)            # couriers really needed (no buffer)
    rows = []
    for col, label in [("baseline", "Baseline (4-week seasonal average)"), ("model", "Gradient Boosting model")]:
        planned = test[col].apply(lambda f: couriers_needed(f, PLAN_BUFFER))
        rows.append({
            "method": label,
            "MAE zone-hour (orders)": np.mean(np.abs(test["orders"] - test[col])),
            "MAE city-hour (orders)": np.mean(np.abs(city["orders"] - city[col])),
            "MAPE city-hour, all hours (%)": mape(city["orders"], city[col]),
            "MAPE city-hour, peak hours (%)": mape(city.loc[peak, "orders"], city.loc[peak, col]),
            "Under-staffed zone-hours (%)": 100 * np.mean(planned < need_actual),
        })
    metrics = pd.DataFrame(rows).round(2)
    importance = pd.Series(model.feature_importances_, index=model_matrix(train).columns).sort_values(ascending=False)
    return {"metrics": metrics, "test": test, "city": city, "train_rows": len(train), "test_rows": len(test),
            "train_period": (train["date"].min().date(), train["date"].max().date()),
            "test_period": (test["date"].min().date(), test["date"].max().date()),
            "importance": importance, "model": model}


# ------------------------------------------------------------------ forecasting future days
def forecast_days(con: sqlite3.Connection, target: date) -> pd.DataFrame:
    """Forecast every zone-hour of `target` (a date after the history).

    The model is trained on the whole history. It uses only calendar features, so no
    recursive forecasting is needed. The baseline is the average of the same weekday,
    hour and zone over the last 4 weeks of history.
    """
    if target <= HISTORY_END:
        raise ValueError("Target date must be after the history period")
    hist = add_features(load_hourly(con))
    model = make_model().fit(model_matrix(hist), hist["orders"])
    zones = hist[["zone_id", "name"]].drop_duplicates()
    rows = pd.MultiIndex.from_product([[pd.Timestamp(target)], HOURS, zones["zone_id"]],
                                      names=["date", "hour", "zone_id"]).to_frame(index=False).merge(zones, on="zone_id")
    rows["orders"] = np.nan
    rows = add_features(rows)                                  # calendar features for the target day
    rows["forecast"] = np.clip(model.predict(model_matrix(rows)), 0, None)
    same_dow = hist[hist["dow"] == target.weekday()]
    last4 = sorted(same_dow["date"].unique())[-4:]
    base = same_dow[same_dow["date"].isin(last4)].groupby(["hour", "zone_id"])["orders"].mean().rename("baseline")
    rows = rows.merge(base.reset_index(), on=["hour", "zone_id"], how="left")
    return rows[["date", "hour", "zone_id", "name", "forecast", "baseline"]].reset_index(drop=True)


def couriers_needed(forecast_orders: float, buffer: float = 0.0) -> int:
    """forecast x (1 + buffer) / 3 orders per courier-hour, rounded up; 0 if almost no demand."""
    if forecast_orders <= 0.2:
        return 0
    return math.ceil(forecast_orders * (1 + buffer) / ORDERS_PER_COURIER_HOUR)


def shift_plan(fc: pd.DataFrame, buffer: float = PLAN_BUFFER) -> pd.DataFrame:
    """Recommended couriers per zone and hour (the dispatcher can edit it)."""
    plan = fc.copy()
    plan["couriers"] = plan["forecast"].apply(lambda f: couriers_needed(f, buffer))
    return plan


if __name__ == "__main__":
    con = sqlite3.connect(DB_PATH)
    res = evaluate(con)
    print(res["metrics"].to_string(index=False))
    print("train", res["train_period"], "test", res["test_period"])
    fc = forecast_days(con, HISTORY_END + timedelta(days=1))
    print(fc.groupby("hour")["forecast"].sum().round(1))
