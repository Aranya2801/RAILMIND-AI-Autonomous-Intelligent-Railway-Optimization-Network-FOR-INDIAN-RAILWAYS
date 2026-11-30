"""Train classes and a synthetic (but corridor-shaped) daily service pattern.

The service mix is loosely based on what runs on the Grand Chord: a handful of
Rajdhani-type trains, superfasts, a lot of mail/express trains that stop at many
small halts, local passenger/MEMU workings over short stretches, and freight
(mostly coal coming out of the Dhanbad/Asansol belt).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .corridor import Corridor


@dataclass(frozen=True)
class TrainClass:
    name: str
    speed_kmph: float       # average running speed between stops, excluding stop losses
    priority: int           # higher goes first under priority dispatching
    lost_time: float        # minutes lost to braking + accelerating for one stop
    min_dwell_major: float
    min_dwell_minor: float
    dwell_per_pax: float    # extra dwell minutes per boarding/alighting passenger
    target_boardings: int   # expected passengers per run (before time-of-day scaling)
    unres_short: float      # unreserved share for trips < 250 km
    unres_long: float       # unreserved share for longer trips
    allowance: float        # recovery allowance added to the schedule (fraction)
    holds_to_schedule: bool = True  # never runs ahead of the booked path
    dasse_eligible: bool = False
    dispatch_weight: float = 1.0    # rough on-board passengers, used by delay-aware dispatch
    is_freight: bool = False


CLASSES: dict[str, TrainClass] = {
    "RAJDHANI": TrainClass("RAJDHANI", 92, 4, 3.0, 5, 2, 0.015, 1000, 0.0, 0.0, 0.05,
                           dispatch_weight=1000),
    "SUPERFAST": TrainClass("SUPERFAST", 76, 3, 3.0, 5, 2, 0.018, 1400, 0.35, 0.10, 0.06,
                            dasse_eligible=True, dispatch_weight=1400),
    "MAIL_EXP": TrainClass("MAIL_EXP", 64, 2, 3.0, 5, 2, 0.020, 1700, 0.50, 0.15, 0.07,
                           dasse_eligible=True, dispatch_weight=1600),
    "PASSENGER": TrainClass("PASSENGER", 48, 1, 1.5, 2, 1, 0.010, 900, 1.0, 1.0, 0.08,
                            dispatch_weight=700),
    "FREIGHT": TrainClass("FREIGHT", 42, 0, 0.0, 0, 0, 0.0, 0, 0.0, 0.0, 0.05,
                          dispatch_weight=60, is_freight=True),
}


@dataclass
class Train:
    id: str
    cls: TrainClass
    origin: int
    dest: int
    stops: frozenset[int]          # scheduled stops, including origin and destination
    dep_time: float                # booked departure from origin, minutes after 00:00 day 0
    sched_arr: np.ndarray = field(default=None, repr=False)
    sched_dep: np.ndarray = field(default=None, repr=False)

    def path(self) -> range:
        return range(self.origin, self.dest + 1)

    def stops_at(self, k: int) -> bool:
        return k in self.stops


# Rajdhani-type trains stop only at the big junctions.
_RAJDHANI_STOPS = {"HWH", "ASN", "DHN", "GAYA", "DDU", "PRYJ", "CNB", "NDLS"}


def generate_services(
    corridor: Corridor,
    n_rajdhani: int = 4,
    n_superfast: int = 8,
    n_mail: int = 16,
    n_passenger: int = 12,
    n_freight: int = 20,
    seed: int = 7,
) -> list[Train]:
    """Build one day's worth of booked services in the HWH -> NDLS direction."""
    rng = np.random.default_rng(seed)
    st = corridor.stations
    last = corridor.n - 1
    majors = {i for i, s in enumerate(st) if s.kind == "major"}
    minors = [i for i, s in enumerate(st) if s.kind == "minor"]
    trains: list[Train] = []

    def spread(n, lo, hi):
        # roughly even spacing with some jitter, so trains don't bunch up by accident
        base = np.linspace(lo, hi, n, endpoint=False)
        return np.sort(base + rng.uniform(0, (hi - lo) / max(n, 1) * 0.6, n))

    # Rajdhanis leave in the afternoon/evening, like the real HWH departures
    for j, t in enumerate(spread(n_rajdhani, 13 * 60, 18 * 60)):
        stops = frozenset(corridor.index(c) for c in _RAJDHANI_STOPS)
        trains.append(Train(f"RJ{j + 1:02d}", CLASSES["RAJDHANI"], 0, last, stops, float(t)))

    for j, t in enumerate(spread(n_superfast, 5 * 60, 23 * 60)):
        trains.append(Train(f"SF{j + 1:02d}", CLASSES["SUPERFAST"], 0, last,
                            frozenset(majors), float(t)))

    for j, t in enumerate(spread(n_mail, 0, 24 * 60)):
        picked = {m for m in minors if rng.random() < 0.6}
        trains.append(Train(f"ME{j + 1:02d}", CLASSES["MAIL_EXP"], 0, last,
                            frozenset(majors | picked), float(t)))

    for j, t in enumerate(spread(n_passenger, 4 * 60, 22 * 60)):
        length = int(rng.integers(4, 9))
        o = int(rng.integers(0, last - length + 1))
        d = o + length
        trains.append(Train(f"PS{j + 1:02d}", CLASSES["PASSENGER"], o, d,
                            frozenset(range(o, d + 1)), float(t)))

    freight_origins = [corridor.index(c) for c in ("HWH", "DGR", "ASN", "DHN")]
    freight_dests = [corridor.index(c) for c in ("DDU", "PRYJ", "CNB", "TDL", "GZB")]
    for j, t in enumerate(spread(n_freight, 0, 24 * 60)):
        o = int(rng.choice(freight_origins))
        d = int(rng.choice(freight_dests))
        trains.append(Train(f"FR{j + 1:02d}", CLASSES["FREIGHT"], o, d,
                            frozenset({o, d}), float(t)))

    trains.sort(key=lambda tr: tr.dep_time)
    return trains
