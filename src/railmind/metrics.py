"""Turn a simulated day into numbers."""
from __future__ import annotations

import numpy as np

from .sim import DayResult, Scenario

PUNCTUALITY_MARGIN = 15.0  # Indian Railways counts a train as on time within 15 minutes


def day_metrics(sc: Scenario, res: DayResult, backtrack_penalty: float = 90.0,
                max_wait: float = 360.0) -> dict:
    trains = sc.trains
    arr = res.arr
    term_delay, freight_delay = [], []
    stop_delays = []
    pax_min = 0.0
    pax = 0.0
    stranded = 0
    rebooked = 0
    stranded_min = 0.0
    for i, tr in enumerate(trains):
        late = np.maximum(0.0, arr[i] - tr.sched_arr)
        if tr.cls.is_freight:
            freight_delay.append(late[tr.dest])
            continue
        term_delay.append(late[tr.dest])
        for k in tr.stops:
            if k != tr.origin and res.stopped[i, k]:
                stop_delays.append(late[k])
        r, u = res.draw.res[i], res.draw.unres[i]
        for o in tr.stops:
            for d in tr.stops:
                if d <= o:
                    continue
                n_res, n_unres = int(r[o, d]), int(u[o, d])
                if n_res + n_unres == 0:
                    continue
                if res.skipped[i, o]:
                    # left on the platform; reserved ones (only possible with the
                    # relaxed rule) are rebooked onto the next stopping train
                    stranded += n_unres
                    rebooked += n_res
                    stranded_min += (n_unres + n_res) * _realised_wait(sc, res, i, o, max_wait)
                elif res.skipped[i, d]:
                    stranded += n_unres
                    rebooked += n_res
                    stranded_min += (n_unres + n_res) * (backtrack_penalty + late[d])
                else:
                    pax += n_res + n_unres
                    pax_min += (n_res + n_unres) * late[d]
    term = np.array(term_delay)
    stops = np.array(stop_delays)
    total_pm = pax_min + stranded_min
    return {
        "mean_terminal_delay": float(term.mean()),
        "p90_terminal_delay": float(np.percentile(term, 90)),
        "punctuality_terminal": float((term <= PUNCTUALITY_MARGIN).mean()),
        "punctuality_all_stops": float((stops <= PUNCTUALITY_MARGIN).mean()),
        "mean_stop_delay": float(stops.mean()),
        "mean_freight_delay": float(np.mean(freight_delay)) if freight_delay else 0.0,
        "pax_delay_min": float(total_pm / max(pax + stranded + rebooked, 1)),
        "pax_minutes": float(total_pm),
        "stranded_pax": int(stranded),
        "rebooked_pax": int(rebooked),
        "stranded_minutes": float(stranded_min),
        "skips": int(res.skipped.sum()),
        "fog": bool(res.draw.fog),
    }


def _realised_wait(sc, res, i, k, cap):
    """How long someone left on the platform at k actually waited for the next stopping train."""
    t_pass = res.arr[i, k]
    booked = sc.trains[i].sched_dep[k]
    best = None
    for j, tr in enumerate(sc.trains):
        if j == i or tr.cls.is_freight or not res.stopped[j, k] or k >= tr.dest:
            continue
        t = res.dep[j, k]
        if t > t_pass and (best is None or t < best):
            best = t
    if best is None:
        return cap
    return float(min(cap, max(0.0, best - min(booked, t_pass))))


def by_class_terminal_delay(sc: Scenario, res: DayResult) -> dict:
    out: dict[str, list] = {}
    for i, tr in enumerate(sc.trains):
        out.setdefault(tr.cls.name, []).append(max(0.0, res.arr[i, tr.dest] - tr.sched_arr[tr.dest]))
    return {k: float(np.mean(v)) for k, v in out.items()}


def paired_summary(a: np.ndarray, b: np.ndarray, n_boot: int = 2000, seed: int = 0) -> dict:
    """Mean of b - a with a bootstrap 95% CI (days resampled together)."""
    diff = np.asarray(b) - np.asarray(a)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), (n_boot, len(diff)))
    boots = diff[idx].mean(axis=1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"mean": float(diff.mean()), "lo": float(lo), "hi": float(hi)}
