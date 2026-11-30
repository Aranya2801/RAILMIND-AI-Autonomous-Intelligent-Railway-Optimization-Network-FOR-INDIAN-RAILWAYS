"""Command line entry point.

    railmind timetable                      # print the booked service pattern
    railmind simulate --days 30 --dispatch delay_aware
    railmind simulate --days 30 --dasse --max-confirmed 10
"""
from __future__ import annotations

import argparse

import numpy as np

from .dasse import Dasse, DasseConfig
from .dispatch import POLICIES, make_dispatcher
from .metrics import day_metrics
from .sim import Scenario, simulate_days


def _fmt_time(m: float) -> str:
    d, rem = divmod(int(round(m)), 1440)
    h, mi = divmod(rem, 60)
    return f"{h:02d}:{mi:02d}" + (f" +{d}" if d else "")


def cmd_timetable(args):
    sc = Scenario.default(headway_min=args.headway)
    cor = sc.corridor
    print(f"{'train':6} {'class':10} {'from':5} {'dep':9} {'to':5} {'arr':9} stops")
    for tr in sc.trains:
        print(f"{tr.id:6} {tr.cls.name:10} {cor.stations[tr.origin].code:5} {_fmt_time(tr.dep_time):9} "
              f"{cor.stations[tr.dest].code:5} {_fmt_time(tr.sched_arr[tr.dest]):9} {len(tr.stops) - 2}")


def cmd_simulate(args):
    sc = Scenario.default(headway_min=args.headway)
    dasse = None
    if args.dasse:
        dasse = Dasse(DasseConfig(max_confirmed=args.max_confirmed, min_delay=args.min_delay))
    seeds = range(args.seed, args.seed + args.days)
    ms = [day_metrics(sc, r) for r in simulate_days(sc, make_dispatcher(args.dispatch), seeds, dasse)]
    keys = ["mean_terminal_delay", "p90_terminal_delay", "punctuality_terminal", "punctuality_all_stops",
            "pax_delay_min", "mean_freight_delay", "skips", "stranded_pax", "rebooked_pax"]
    print(f"{args.days} days, dispatch={args.dispatch}, dasse={'on' if dasse else 'off'}")
    for k in keys:
        v = np.array([m[k] for m in ms], float)
        print(f"  {k:24} {v.mean():9.2f}   (sd {v.std():.2f})")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="railmind")
    ap.add_argument("--headway", type=float, default=6.0, help="minimum headway in minutes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("timetable").set_defaults(fn=cmd_timetable)
    s = sub.add_parser("simulate")
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--seed", type=int, default=1000)
    s.add_argument("--dispatch", choices=sorted(POLICIES), default="priority")
    s.add_argument("--dasse", action="store_true")
    s.add_argument("--max-confirmed", type=int, default=0)
    s.add_argument("--min-delay", type=float, default=15.0)
    s.set_defaults(fn=cmd_simulate)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
