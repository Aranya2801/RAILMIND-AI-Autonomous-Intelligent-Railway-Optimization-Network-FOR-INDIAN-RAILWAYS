"""Passenger demand: a gravity model over each train's stops, split into
reserved and unreserved journeys.

Expected flows (lambda) are fixed per timetable; each simulated day draws
Poisson counts around them. DASSE only ever sees the expected unreserved
flows (that is its "forecast") plus the realised reserved counts, which are
known from the reservation chart.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .corridor import Corridor
from .timetable import Train


def time_of_day_factor(minute: float) -> float:
    h = (minute % 1440) / 60.0
    if h < 5:
        return 0.35
    if h < 7:
        return 0.7
    if h < 22:
        return 1.0
    return 0.6


@dataclass
class ExpectedDemand:
    """lam_res[i] and lam_unres[i] are (n x n) matrices of expected journeys o -> d on train i."""
    lam_res: list[np.ndarray]
    lam_unres: list[np.ndarray]

    def expected_load(self, i: int) -> np.ndarray:
        """Expected passengers on board when train i leaves each station."""
        lam = self.lam_res[i] + self.lam_unres[i]
        board = lam.sum(axis=1)
        alight = lam.sum(axis=0)
        return np.cumsum(board - alight)


def build_expected_demand(corridor: Corridor, trains: list[Train]) -> ExpectedDemand:
    n = corridor.n
    st = corridor.stations
    lam_res, lam_unres = [], []
    for tr in trains:
        res = np.zeros((n, n))
        unres = np.zeros((n, n))
        if not tr.cls.is_freight:
            stops = sorted(tr.stops)
            w = np.zeros((n, n))
            for a, o in enumerate(stops):
                for d in stops[a + 1:]:
                    dist = st[d].km - st[o].km
                    # long-distance trains carry mostly long trips; short hops are a
                    # small share. Passenger trains don't care much.
                    if tr.cls.name == "PASSENGER":
                        f = 1.0
                    else:
                        f = min(1.0, dist / 300.0) ** 0.7
                    w[o, d] = st[o].weight * st[d].weight * f
            total = w.sum()
            if total > 0:
                lam = w / total * tr.cls.target_boardings
                for o in stops:
                    t = tr.sched_dep[o] if tr.sched_dep is not None else tr.dep_time
                    lam[o, :] *= time_of_day_factor(t)
                dist = np.array([[st[d].km - st[o].km for d in range(n)] for o in range(n)])
                share = np.where(dist < 250, tr.cls.unres_short, tr.cls.unres_long)
                unres = lam * share
                res = lam - unres
        lam_res.append(res)
        lam_unres.append(unres)
    return ExpectedDemand(lam_res, lam_unres)
