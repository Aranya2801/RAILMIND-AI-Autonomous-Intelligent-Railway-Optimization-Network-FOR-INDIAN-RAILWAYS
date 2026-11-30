"""Delay prediction: given what a controller knows when a train leaves a
station, how late will it be at its terminus?

Training data comes from simulated days. Every (train, station) departure is
one row; features only use information available at that moment. Train/test
splits are by day so no day leaks into both sides.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .sim import DayResult, Scenario

FEATURES = [
    "delay_now", "priority", "is_rajdhani", "is_superfast", "is_mail", "is_passenger",
    "km_to_go", "frac_done", "stops_to_go", "slack_to_go", "hour_sin", "hour_cos",
    "gap_ahead", "delay_ahead", "ahead_slower", "departures_last_hour", "fog",
]


def _static_tables(sc: Scenario):
    """Things that only depend on the timetable: remaining km, stops and pure
    running time from each station to each train's terminus."""
    cor = sc.corridor
    T, n = len(sc.trains), cor.n
    km_to_go = np.full((T, n), np.nan)
    stops_to_go = np.full((T, n), np.nan)
    slack = np.full((T, n), np.nan)
    for i, tr in enumerate(sc.trains):
        dest_km = cor.stations[tr.dest].km
        for k in range(tr.origin, tr.dest):
            km_to_go[i, k] = dest_km - cor.stations[k].km
            remaining = [s for s in tr.stops if k < s < tr.dest]
            stops_to_go[i, k] = len(remaining)
            pure = km_to_go[i, k] / tr.cls.speed_kmph * 60
            pure += sum(tr.cls.lost_time + (tr.cls.min_dwell_major if cor.stations[s].kind == "major"
                                            else tr.cls.min_dwell_minor) for s in remaining)
            slack[i, k] = (tr.sched_arr[tr.dest] - tr.sched_dep[k]) - pure
    return km_to_go, stops_to_go, slack


def build_rows(sc: Scenario, results: list[DayResult]) -> pd.DataFrame:
    km_to_go, stops_to_go, slack = _static_tables(sc)
    cor = sc.corridor
    total_km = {i: cor.stations[tr.dest].km - cor.stations[tr.origin].km for i, tr in enumerate(sc.trains)}
    rows = []
    for res in results:
        dep, arr = res.dep, res.arr
        for k in range(cor.n - 1):
            on = np.where(~np.isnan(dep[:, k]))[0]
            order = on[np.argsort(dep[on, k])]
            times = dep[order, k]
            for pos, i in enumerate(order):
                tr = sc.trains[i]
                if tr.cls.is_freight:
                    continue
                t = dep[i, k]
                if pos > 0:
                    j = order[pos - 1]
                    gap = t - dep[j, k]
                    d_ahead = dep[j, k] - sc.trains[j].sched_dep[k]
                    slower = float(sc.trains[j].cls.speed_kmph < tr.cls.speed_kmph)
                else:
                    gap, d_ahead, slower = 600.0, 0.0, 0.0
                recent = int(np.sum((times < t) & (times >= t - 60)))
                hour = (tr.sched_dep[k] % 1440) / 60
                rows.append((
                    res.draw.seed, tr.id, k,
                    t - tr.sched_dep[k], tr.cls.priority,
                    tr.cls.name == "RAJDHANI", tr.cls.name == "SUPERFAST",
                    tr.cls.name == "MAIL_EXP", tr.cls.name == "PASSENGER",
                    km_to_go[i, k], 1 - km_to_go[i, k] / total_km[i], stops_to_go[i, k],
                    slack[i, k], np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24),
                    gap, d_ahead, slower, recent, float(res.draw.fog),
                    max(0.0, arr[i, tr.dest] - tr.sched_arr[tr.dest]),
                ))
    cols = ["day", "train", "station", *FEATURES, "target"]
    df = pd.DataFrame(rows, columns=cols)
    for c in ("is_rajdhani", "is_superfast", "is_mail", "is_passenger"):
        df[c] = df[c].astype(float)
    return df


@dataclass
class EvalResult:
    name: str
    mae: float
    rmse: float
    late_acc: float      # accuracy of "more than 15 min late at terminus?"
    late_f1: float


def _evaluate(name, y, p) -> EvalResult:
    err = p - y
    yt, pt = y > 15, p > 15
    tp = np.sum(yt & pt)
    prec = tp / max(pt.sum(), 1)
    rec = tp / max(yt.sum(), 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-9)
    return EvalResult(name, float(np.abs(err).mean()), float(np.sqrt((err ** 2).mean())),
                      float((yt == pt).mean()), float(f1))


def compare_models(train: pd.DataFrame, test: pd.DataFrame, seed: int = 0):
    """Persistence baselines vs ridge vs gradient boosting. Returns
    (list of EvalResult, fitted GBM, test predictions dict)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X, y = train[FEATURES].to_numpy(), train["target"].to_numpy()
    Xt, yt = test[FEATURES].to_numpy(), test["target"].to_numpy()
    preds = {
        # "it'll stay as late as it is now"
        "persistence": test["delay_now"].to_numpy(),
        # "it'll claw back the recovery allowance left in the schedule"
        "persistence - slack": np.maximum(0, test["delay_now"] - test["slack_to_go"]).to_numpy(),
    }
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(X, y)
    preds["ridge"] = ridge.predict(Xt)
    gbm = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.06, max_leaf_nodes=48,
                                        l2_regularization=1.0, random_state=seed).fit(X, y)
    preds["gradient boosting"] = gbm.predict(Xt)
    results = [_evaluate(k, yt, v) for k, v in preds.items()]
    return results, gbm, preds
