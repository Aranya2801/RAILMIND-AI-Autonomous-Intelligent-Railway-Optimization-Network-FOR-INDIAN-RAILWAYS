"""Mesoscopic simulator for one direction of a double-line corridor.

Model, in short:
- Each section between two stations is one track. Trains enter at least
  `headway` minutes apart and cannot overtake inside the section, so a fast
  train behind a slow one is held to the slow one's arrival + headway.
- Overtaking happens at stations: the dispatcher picks the order in which
  trains waiting at a station enter the next section.
- Stopping costs `lost_time` (braking + pick-up) plus a dwell that grows with
  the number of people getting on and off. Passenger-carrying trains do not
  leave a stop before their booked time.
- Loop lines are assumed to always be free. On a busy corridor that is not
  true, and it is the biggest simplification here (see docs/method.md).

Because the line is one-directional and loops are unlimited, nothing that
happens at station k+1 can affect station k, so the whole day can be solved
station by station. That keeps a day of ~60 trains well under 50 ms.

All randomness for a day lives in a DayDraw, drawn before any policy runs.
Comparing policies on the same DayDraw gives paired comparisons (common
random numbers), which cuts the number of days needed by a lot.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .corridor import Corridor, grand_chord
from .dasse import Dasse, StopContext
from .demand import ExpectedDemand, build_expected_demand
from .dispatch import Candidate, Dispatcher, Priority
from .timetable import Train, generate_services


@dataclass
class DisturbanceConfig:
    origin_late_prob: float = 0.30
    origin_late_mean: float = 15.0     # exponential, minutes
    incident_prob: float = 0.04        # per train per section: signal trouble, TSR, chain pulling...
    incident_mean: float = 7.0
    failure_prob: float = 0.0015       # per train per section: loco failure and similar
    failure_range: tuple = (30.0, 90.0)
    run_noise_sd: float = 0.03         # relative noise on running time
    dwell_extra_prob: float = 0.08
    dwell_extra_mean: float = 3.0
    fog_prob: float = 0.15             # chance a given day is a fog day
    fog_slowdown: float = 0.35         # running time multiplier increase in the fog belt
    event_prob: float = 0.02           # station-day with a local event (mela, exam...)
    event_multiplier: float = 3.0


@dataclass
class DayDraw:
    seed: int
    origin_delay: np.ndarray       # (T,)
    run_extra: np.ndarray          # (T, n-1) minutes added to running time
    run_scale: np.ndarray          # (T, n-1) multiplicative noise
    dwell_extra: np.ndarray        # (T, n)
    fog: bool
    event_mult: np.ndarray         # (n,)
    res: list                      # per train (n x n) int arrays
    unres: list
    primary: np.ndarray            # (T,) total primary delay injected per train


@dataclass
class Scenario:
    corridor: Corridor
    trains: list[Train]
    demand: ExpectedDemand
    disturbances: DisturbanceConfig = field(default_factory=DisturbanceConfig)
    next_stop_wait: np.ndarray = None   # (T, n) booked wait for the next train stopping here

    @classmethod
    def default(cls, headway_min: float = 6.0, seed: int = 7,
                disturbances: DisturbanceConfig | None = None, **service_kw) -> "Scenario":
        corridor = grand_chord(headway_min)
        trains = generate_services(corridor, seed=seed, **service_kw)
        return cls.build(corridor, trains, disturbances)

    @classmethod
    def build(cls, corridor, trains, disturbances=None) -> "Scenario":
        disturbances = disturbances or DisturbanceConfig()
        # pass 1: schedule with minimum dwells, so we know roughly when trains pass
        build_schedule(corridor, trains, None)
        demand = build_expected_demand(corridor, trains)
        # pass 2: schedule with dwells sized for expected demand, then refresh demand
        build_schedule(corridor, trains, demand)
        demand = build_expected_demand(corridor, trains)
        sc = cls(corridor, trains, demand, disturbances)
        sc.next_stop_wait = _next_stop_waits(corridor, trains)
        return sc

    def draw_day(self, seed: int) -> DayDraw:
        rng = np.random.default_rng(seed)
        cfg = self.disturbances
        T, n = len(self.trains), self.corridor.n
        late = rng.random(T) < cfg.origin_late_prob
        origin_delay = np.where(late, rng.exponential(cfg.origin_late_mean, T), 0.0)
        inc = (rng.random((T, n - 1)) < cfg.incident_prob) * rng.exponential(cfg.incident_mean, (T, n - 1))
        fail = (rng.random((T, n - 1)) < cfg.failure_prob) * rng.uniform(*cfg.failure_range, (T, n - 1))
        run_extra = inc + fail
        run_scale = np.clip(1 + rng.normal(0, cfg.run_noise_sd, (T, n - 1)), 0.9, 1.2)
        dwell_extra = (rng.random((T, n)) < cfg.dwell_extra_prob) * rng.exponential(cfg.dwell_extra_mean, (T, n))
        fog = bool(rng.random() < cfg.fog_prob)
        event_mult = np.where(rng.random(n) < cfg.event_prob, cfg.event_multiplier, 1.0)
        res, unres = [], []
        for i in range(T):
            lr = self.demand.lam_res[i]
            lu = self.demand.lam_unres[i] * event_mult[:, None]
            res.append(rng.poisson(lr).astype(np.int32))
            unres.append(rng.poisson(lu).astype(np.int32))
        primary = origin_delay + run_extra.sum(axis=1)
        return DayDraw(seed, origin_delay, run_extra, run_scale, dwell_extra, fog,
                       event_mult, res, unres, primary)


def _dwell(tr: Train, kind: str, pax: float) -> float:
    base = tr.cls.min_dwell_major if kind == "major" else tr.cls.min_dwell_minor
    return max(base, 0.5 + tr.cls.dwell_per_pax * pax)


def _base_run(corridor: Corridor, tr: Train, k: int) -> float:
    return corridor.seg_km(k) / tr.cls.speed_kmph * 60.0


def build_schedule(corridor: Corridor, trains: list[Train], demand: ExpectedDemand | None,
                   dispatcher: Dispatcher | None = None) -> None:
    """Booked times come from a nominal run: no disturbances, priority
    dispatching, running times padded by each class's recovery allowance and
    dwells rounded up to whole minutes. Padding the running times (rather than
    stretching the finished path) keeps the booked paths conflict-free."""
    n = corridor.n
    dispatcher = dispatcher or Priority()
    for tr in trains:  # clear any previous schedule so the nominal run doesn't hold to it
        tr.sched_arr = None
        tr.sched_dep = None
    arr = np.full((len(trains), n), np.nan)
    dep = np.full((len(trains), n), np.nan)
    for k in range(n - 1):
        cands = []
        for i, tr in enumerate(trains):
            if not (tr.origin <= k < tr.dest):
                continue
            if k == tr.origin:
                r = tr.dep_time
            else:
                r = arr[i, k]
                if tr.stops_at(k):
                    pax = 0.0
                    if demand is not None:
                        lam = demand.lam_res[i] + demand.lam_unres[i]
                        pax = lam[k, :].sum() + lam[:, k].sum()
                    r += tr.cls.lost_time + math.ceil(_dwell(tr, corridor.stations[k].kind, pax))
            run = _base_run(corridor, tr, k) * (1 + tr.cls.allowance)
            cands.append(Candidate(i, r, run, tr.cls.priority, tr.cls.dispatch_weight, r + run))
        for i, e, x in dispatcher.sequence(cands, corridor.headway_min):
            dep[i, k] = e
            arr[i, k + 1] = x
    for i, tr in enumerate(trains):
        tr.sched_arr = arr[i].copy()
        tr.sched_dep = dep[i].copy()


def _next_stop_waits(corridor: Corridor, trains: list[Train], cap: float = 360.0) -> np.ndarray:
    """For each (train, station) the booked gap to the next passenger train stopping there."""
    T, n = len(trains), corridor.n
    out = np.full((T, n), cap)
    for k in range(n):
        times = sorted((tr.sched_dep[k], i) for i, tr in enumerate(trains)
                       if not tr.cls.is_freight and tr.stops_at(k) and k < tr.dest)
        for pos, (t, i) in enumerate(times):
            if pos + 1 < len(times):
                out[i, k] = min(cap, times[pos + 1][0] - t)
    return out


@dataclass
class DayResult:
    arr: np.ndarray
    dep: np.ndarray
    skipped: np.ndarray        # (T, n) bool
    stopped: np.ndarray        # (T, n) bool
    draw: DayDraw
    decisions: list = field(default_factory=list)


class Simulator:
    def __init__(self, scenario: Scenario, dispatcher: Dispatcher, dasse: Dasse | None = None):
        self.sc = scenario
        self.dispatcher = dispatcher
        self.dasse = dasse

    def run(self, draw: DayDraw) -> DayResult:
        sc = self.sc
        cor, trains = sc.corridor, sc.trains
        T, n = len(trains), cor.n
        arr = np.full((T, n), np.nan)
        dep = np.full((T, n), np.nan)
        skipped = np.zeros((T, n), bool)
        stopped = np.zeros((T, n), bool)
        decisions = []
        fog_mult = 1 + sc.disturbances.fog_slowdown if draw.fog else 1.0

        for k in range(n - 1):
            cands = []
            north = cor.stations[k + 1].north
            for i, tr in enumerate(trains):
                if not (tr.origin <= k < tr.dest):
                    continue
                if k == tr.origin:
                    r = tr.sched_dep[k] + draw.origin_delay[i]
                    stopped[i, k] = True
                else:
                    r = arr[i, k]
                    if tr.stops_at(k):
                        if self._should_skip(i, k, arr, dep, skipped, draw, decisions):
                            skipped[i, k] = True
                        else:
                            stopped[i, k] = True
                            pax = self._pax_at(i, k, draw, skipped)
                            r += (tr.cls.lost_time + _dwell(tr, cor.stations[k].kind, pax)
                                  + draw.dwell_extra[i, k])
                    # nobody runs ahead of their booked path: at a stop the train waits
                    # for departure time, between stops the driver coasts / is regulated
                    if tr.cls.holds_to_schedule and not skipped[i, k]:
                        r = max(r, tr.sched_dep[k])
                run = _base_run(cor, tr, k) * draw.run_scale[i, k]
                if north:
                    run *= fog_mult
                run += draw.run_extra[i, k]
                cands.append(Candidate(i, r, run, tr.cls.priority, tr.cls.dispatch_weight,
                                       tr.sched_arr[k + 1]))
            for i, e, x in self.dispatcher.sequence(cands, cor.headway_min):
                dep[i, k] = e
                arr[i, k + 1] = x
        for i, tr in enumerate(trains):
            stopped[i, tr.dest] = True
        return DayResult(arr, dep, skipped, stopped, draw, decisions)

    def _pax_at(self, i, k, draw, skipped) -> float:
        res, unres = draw.res[i], draw.unres[i]
        ok = ~skipped[i]
        board = res[k, :].sum() + unres[k, :].sum()
        alight = (res[:, k] * ok).sum() + (unres[:, k] * ok).sum()
        return float(board + alight)

    def _should_skip(self, i, k, arr, dep, skipped, draw, decisions) -> bool:
        if self.dasse is None:
            return False
        sc = self.sc
        tr = sc.trains[i]
        st = sc.corridor.stations[k]
        if not tr.cls.dasse_eligible or st.kind != "minor" or k in (tr.origin, tr.dest):
            return False
        notice = self.dasse.cfg.notice_min
        # last station the train left at least `notice` minutes (booked) before reaching k
        j = None
        for m in range(k - 1, tr.origin - 1, -1):
            if tr.sched_arr[k] - tr.sched_dep[m] >= notice:
                j = m
                break
        if j is None:
            return False
        observed = dep[i, j] - tr.sched_dep[j]
        lam_u = sc.demand.lam_unres[i]
        ok = ~skipped[i]
        ctx = StopContext(
            train_id=tr.id,
            station_code=st.code,
            train_class=tr.cls.name,
            confirmed_boarding=int(draw.res[i][k, :].sum()),
            confirmed_alighting=int((draw.res[i][:, k] * ok).sum()),
            forecast_unres_boarding=float(lam_u[k, :].sum()),
            forecast_unres_alighting=float((lam_u[:, k] * ok).sum()),
            observed_delay=float(observed),
            expected_load=float(sc.demand.expected_load(i)[k]),
            wait_for_next_train=float(sc.next_stop_wait[i, k]),
            hour=(tr.sched_arr[k] % 1440) / 60.0,
            event_multiplier=float(draw.event_mult[k]),
        )
        d = self.dasse.evaluate(ctx)
        decisions.append((i, k, d))
        return d.skip


def simulate_days(scenario: Scenario, dispatcher: Dispatcher, seeds, dasse: Dasse | None = None):
    sim = Simulator(scenario, dispatcher, dasse)
    for s in seeds:
        yield sim.run(scenario.draw_day(int(s)))
