"""Reproduce every number and figure in docs/results.md.

    python experiments/run_all.py            # full run, ~3-4 minutes on a laptop
    python experiments/run_all.py --quick    # fewer days, for a smoke test

Writes results/*.json, results/summary.md and docs/figures/*.png.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from railmind import Dasse, DasseConfig, Scenario, day_metrics, make_dispatcher, simulate_days  # noqa: E402
from railmind.metrics import by_class_terminal_delay, paired_summary  # noqa: E402
from railmind.predict import FEATURES, build_rows, compare_models  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
FIG = ROOT / "docs" / "figures"
EVAL_SEEDS0 = 1000   # evaluation days start here; prediction uses a separate block

plt.rcParams.update({"figure.dpi": 120, "axes.spines.top": False, "axes.spines.right": False,
                     "font.size": 10})


DISPATCH_KW: dict = {}   # filled in by tune_dispatch()


def run_policy(sc, policy, seeds, dasse=None):
    out, by_cls = [], []
    kw = DISPATCH_KW.get(policy, {})
    for r in simulate_days(sc, make_dispatcher(policy, **kw), seeds, dasse):
        out.append(day_metrics(sc, r))
        by_cls.append(by_class_terminal_delay(sc, r))
    return out, by_cls


def col(ms, key):
    return np.array([m[key] for m in ms], dtype=float)


def ci(x):
    x = np.asarray(x, float)
    h = 1.96 * x.std(ddof=1) / np.sqrt(len(x))
    return float(x.mean()), float(h)


# ---------------------------------------------------------------- dispatching
def tune_dispatch(sc, tune_seeds, lines):
    """Pick the delay-aware urgency on tuning days only, never on evaluation days."""
    print("tuning delay-aware urgency ...")
    scores = {}
    for u in (0.0, 0.5, 1.0, 2.0, 3.0):
        ms = [day_metrics(sc, r) for r in simulate_days(sc, make_dispatcher("delay_aware", urgency=u),
                                                         tune_seeds)]
        scores[u] = float(col(ms, "pax_delay_min").mean())
    best = min(scores, key=scores.get)
    DISPATCH_KW["delay_aware"] = {"urgency": best}
    lines.append("## Tuning\n")
    lines.append(f"Delay-aware `urgency` chosen on {len(tune_seeds)} separate tuning days "
                 "(average passenger delay, min): "
                 + ", ".join(f"{u:g} -> {v:.2f}" for u, v in scores.items())
                 + f". Picked {best:g}.\n")
    return {"scores": scores, "best": best}


def exp_dispatch(sc, seeds, lines):
    print("dispatch policies ...")
    keys = ["mean_terminal_delay", "p90_terminal_delay", "punctuality_terminal",
            "punctuality_all_stops", "pax_delay_min", "mean_freight_delay"]
    res, cls = {}, {}
    for pol in ("fcfs", "priority", "delay_aware"):
        res[pol], cls[pol] = run_policy(sc, pol, seeds)
    table = {pol: {k: ci(col(ms, k)) for k in keys} for pol, ms in res.items()}
    diff = {k: paired_summary(col(res["priority"], k), col(res["delay_aware"], k)) for k in keys}
    by_class = {pol: {c: float(np.mean([d[c] for d in v])) for c in v[0]} for pol, v in cls.items()}

    lines.append("## Dispatching policies\n")
    lines.append(f"{len(seeds)} simulated days, same disturbances for every policy.\n")
    lines.append("| policy | mean terminal delay (min) | p90 terminal delay | on time at terminus | "
                 "on time at all stops | avg passenger delay (min) | freight delay (min) |")
    lines.append("|---|---|---|---|---|---|---|")
    for pol, t in table.items():
        lines.append(f"| {pol} | {t['mean_terminal_delay'][0]:.1f} ± {t['mean_terminal_delay'][1]:.1f} "
                     f"| {t['p90_terminal_delay'][0]:.0f} "
                     f"| {100 * t['punctuality_terminal'][0]:.1f}% | {100 * t['punctuality_all_stops'][0]:.1f}% "
                     f"| {t['pax_delay_min'][0]:.1f} ± {t['pax_delay_min'][1]:.1f} "
                     f"| {t['mean_freight_delay'][0]:.1f} |")
    d = diff["pax_delay_min"]
    lines.append(f"\nDelay-aware minus priority, average passenger delay: {d['mean']:+.2f} min "
                 f"(95% CI {d['lo']:+.2f} to {d['hi']:+.2f}).\n")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    classes = ["RAJDHANI", "SUPERFAST", "MAIL_EXP", "PASSENGER", "FREIGHT"]
    w = 0.26
    for j, pol in enumerate(("fcfs", "priority", "delay_aware")):
        ax.bar(np.arange(len(classes)) + (j - 1) * w, [by_class[pol][c] for c in classes], w, label=pol)
    ax.set_xticks(range(len(classes)), [c.replace("_", "/").title() for c in classes])
    ax.set_ylabel("mean delay at terminus (min)")
    ax.set_title("Who pays for each dispatching rule")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "dispatch_by_class.png")
    plt.close(fig)
    return {"table": table, "delay_aware_vs_priority": diff, "by_class": by_class}


# ------------------------------------------------------------ signalling headway
def exp_headway(seeds, lines):
    """Minimum headway is a stand-in for signalling: automatic block lets trains
    run closer together than absolute block. The timetable is rebuilt for each
    headway, the way a planner would."""
    print("headway ...")
    headways = [4, 6, 8, 10, 12]
    out = {}
    for pol in ("priority", "delay_aware"):
        out[pol] = []
        kw = DISPATCH_KW.get(pol, {})
        for h in headways:
            sc = Scenario.default(headway_min=h)
            ms = [day_metrics(sc, r) for r in simulate_days(sc, make_dispatcher(pol, **kw), seeds)]
            booked = np.mean([(t.sched_arr[t.dest] - t.dep_time) / 60 for t in sc.trains
                              if t.cls.name == "MAIL_EXP"])
            out[pol].append({"headway": h, "booked_mail_h": float(booked),
                             "pax_delay": ci(col(ms, "pax_delay_min")),
                             "punctuality": ci(col(ms, "punctuality_terminal")),
                             "freight_delay": ci(col(ms, "mean_freight_delay"))})
    lines.append("## Signalling headway\n")
    lines.append(f"{len(seeds)} days per point. Booked journey is the average HWH -> NDLS time of the "
                 "mail/express trains in the rebuilt timetable.\n")
    lines.append("| headway (min) | booked mail/express journey (h) | priority: passenger delay | "
                 "delay-aware: passenger delay | priority: on time | delay-aware: on time |")
    lines.append("|---|---|---|---|---|---|")
    for a, b in zip(out["priority"], out["delay_aware"]):
        lines.append(f"| {a['headway']} | {a['booked_mail_h']:.1f} | {a['pax_delay'][0]:.1f} "
                     f"| {b['pax_delay'][0]:.1f} | {100 * a['punctuality'][0]:.1f}% "
                     f"| {100 * b['punctuality'][0]:.1f}% |")
    lines.append("")

    fig, ax = plt.subplots(1, 2, figsize=(8.4, 3.3))
    ax[0].plot(headways, [v["booked_mail_h"] for v in out["priority"]], "o-", color="k")
    ax[0].set_ylabel("booked mail/express journey (h)")
    for pol, mk in (("priority", "o-"), ("delay_aware", "s-")):
        ax[1].errorbar(headways, [v["pax_delay"][0] for v in out[pol]],
                       [v["pax_delay"][1] for v in out[pol]], fmt=mk, label=pol, capsize=3)
    ax[1].set_ylabel("avg passenger delay (min)")
    ax[1].legend(frameon=False, fontsize=8)
    for a in ax:
        a.set_xlabel("minimum headway (min)")
    fig.suptitle("Tighter signalling helps, but less than better dispatching")
    fig.tight_layout()
    fig.savefig(FIG / "headway.png")
    plt.close(fig)
    return out


# ------------------------------------------------------------------- DASSE
DASSE_VARIANTS = [
    ("strict (proposal rule)", dict()),
    ("relaxed, <=5 confirmed", dict(max_confirmed=5)),
    ("relaxed, <=10 confirmed", dict(max_confirmed=10)),
    ("relaxed, <=20 confirmed", dict(max_confirmed=20)),
    ("relaxed, <=40 confirmed", dict(max_confirmed=40)),
    ("skip every minor halt when >=15 min late", dict(max_confirmed=10 ** 6, base_threshold=1e12,
                                                      safety_factor=0.0)),
    ("skip every minor halt, any delay", dict(max_confirmed=10 ** 6, base_threshold=1e12,
                                              safety_factor=0.0, min_delay=-1e9)),
]


def exp_dasse(sc, seeds, lines):
    print("DASSE ...")
    base, _ = run_policy(sc, "priority", seeds)
    rows = []
    for name, kw in DASSE_VARIANTS:
        dz = Dasse(DasseConfig(**kw))
        ms, gains = [], []
        for r_base, r in zip(simulate_days(sc, make_dispatcher("priority"), seeds),
                             simulate_days(sc, make_dispatcher("priority"), seeds, dz)):
            ms.append(day_metrics(sc, r))
            # how much did the trains that actually skipped gain?
            for i in np.where(r.skipped.any(axis=1))[0]:
                tr = sc.trains[i]
                gains.append(r_base.arr[i, tr.dest] - r.arr[i, tr.dest])
        reasons = {}
        for _, d in dz.log:
            reasons[d.reason] = reasons.get(d.reason, 0) + 1
        rows.append({
            "name": name,
            "d_terminal": paired_summary(col(base, "mean_terminal_delay"), col(ms, "mean_terminal_delay")),
            "d_pax": paired_summary(col(base, "pax_delay_min"), col(ms, "pax_delay_min")),
            "d_punct": paired_summary(col(base, "punctuality_terminal"), col(ms, "punctuality_terminal")),
            "skips": float(col(ms, "skips").mean()),
            "displaced": float((col(ms, "stranded_pax") + col(ms, "rebooked_pax")).mean()),
            "rebooked": float(col(ms, "rebooked_pax").mean()),
            "gain_skipping_trains": float(np.mean(gains)) if gains else 0.0,
            "reasons": reasons,
        })
    lines.append("## DASSE (smart stop skipping)\n")
    lines.append(f"Priority dispatching, {len(seeds)} paired days. Differences are variant minus no-DASSE; "
                 "negative is better. 'Displaced' counts passengers left on a platform or carried past "
                 "their stop per day (reserved ones included in brackets).\n")
    lines.append("| variant | skips/day | Δ mean terminal delay (min) | Δ avg passenger delay (min) | "
                 "gain for trains that skipped (min) | displaced pax/day |")
    lines.append("|---|---|---|---|---|---|")
    for r in rows:
        a, b = r["d_terminal"], r["d_pax"]
        lines.append(f"| {r['name']} | {r['skips']:.2f} | {a['mean']:+.2f} [{a['lo']:+.2f}, {a['hi']:+.2f}] "
                     f"| {b['mean']:+.2f} [{b['lo']:+.2f}, {b['hi']:+.2f}] | {r['gain_skipping_trains']:.1f} "
                     f"| {r['displaced']:.0f} ({r['rebooked']:.0f}) |")
    strict = rows[0]["reasons"]
    lines.append("\nWhy the strict rule kept stops (decisions over all days): "
                 + ", ".join(f"{k}: {v}" for k, v in sorted(strict.items(), key=lambda kv: -kv[1])) + ".\n")

    short = ["strict", "<=5", "<=10", "<=20", "<=40", "all minor halts,\nlate trains", "all minor halts,\nalways"]
    offsets = [(6, 4), (6, 6), (-28, -14), (6, 6), (6, -12), (6, -4), (-78, -22)]
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for r, lab, off in zip(rows, short, offsets):
        x = max(r["displaced"], 0.1)
        ax.errorbar(x, r["d_terminal"]["mean"],
                    yerr=[[r["d_terminal"]["mean"] - r["d_terminal"]["lo"]],
                          [r["d_terminal"]["hi"] - r["d_terminal"]["mean"]]], fmt="o", capsize=3)
        ax.annotate(lab, (x, r["d_terminal"]["mean"]), fontsize=7, xytext=off, textcoords="offset points")
    ax.set_xscale("log")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xlabel("passengers displaced per day (log)")
    ax.set_ylabel("Δ mean terminal delay (min)")
    ax.set_title("What stop skipping buys, and what it costs")
    fig.tight_layout()
    fig.savefig(FIG / "dasse_frontier.png")
    plt.close(fig)
    return rows


# -------------------------------------------------------------- prediction
def exp_prediction(sc, n_days, lines):
    print("delay prediction ...")
    seeds = range(2000, 2000 + n_days)
    df = build_rows(sc, list(simulate_days(sc, make_dispatcher("priority"), seeds)))
    cut = 2000 + int(n_days * 0.75)
    train, test = df[df.day < cut], df[df.day >= cut]
    results, gbm, preds = compare_models(train, test)
    lines.append("## Delay prediction\n")
    lines.append(f"Target: delay at terminus, predicted at every departure. {len(train):,} training rows "
                 f"({cut - 2000} days), {len(test):,} test rows ({2000 + n_days - cut} unseen days).\n")
    lines.append("| model | MAE (min) | RMSE (min) | '>15 min late' accuracy | '>15 min late' F1 |")
    lines.append("|---|---|---|---|---|")
    for r in results:
        lines.append(f"| {r.name} | {r.mae:.1f} | {r.rmse:.1f} | {100 * r.late_acc:.1f}% | {r.late_f1:.2f} |")
    lines.append("")

    # error by remaining distance
    bins = [0, 200, 500, 900, 1500]
    labels = ["<200", "200-500", "500-900", ">900"]
    b = np.digitize(test["km_to_go"], bins[1:-1])
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    w = 0.2
    for j, name in enumerate(preds):
        err = np.abs(preds[name] - test["target"].to_numpy())
        ax.bar(np.arange(4) + (j - 1.5) * w, [err[b == q].mean() for q in range(4)], w, label=name)
    ax.set_xticks(range(4), labels)
    ax.set_xlabel("km left to run")
    ax.set_ylabel("MAE (min)")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Prediction error vs. horizon")
    fig.tight_layout()
    fig.savefig(FIG / "prediction_horizon.png")
    plt.close(fig)

    from sklearn.inspection import permutation_importance
    sub = test.sample(min(20000, len(test)), random_state=0)
    imp = permutation_importance(gbm, sub[FEATURES].to_numpy(), sub["target"].to_numpy(),
                                 n_repeats=5, random_state=0, scoring="neg_mean_absolute_error")
    order = np.argsort(imp.importances_mean)[::-1][:10]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.barh([FEATURES[i] for i in order][::-1], imp.importances_mean[order][::-1])
    ax.set_xlabel("increase in MAE when shuffled (min)")
    ax.set_title("What the boosting model relies on")
    fig.tight_layout()
    fig.savefig(FIG / "prediction_importance.png")
    plt.close(fig)
    top = {FEATURES[i]: float(imp.importances_mean[i]) for i in order}
    lines.append("Permutation importance, top features (MAE increase in minutes): "
                 + ", ".join(f"{k} {v:.1f}" for k, v in list(top.items())[:5]) + ".\n")
    return {"results": [r.__dict__ for r in results], "importance": top}


# ------------------------------------------------------------- train graph
CLASS_COLOURS = {"RAJDHANI": "#c0392b", "SUPERFAST": "#d68910", "MAIL_EXP": "#2471a3",
                 "PASSENGER": "#229954", "FREIGHT": "#7f8c8d"}


def plot_train_graph(sc, seed=1007, t0=15 * 60, t1=21 * 60, km_max=460):
    """Classic time-distance diagram for part of one simulated day. Dashed =
    booked path, solid = what happened."""
    r = next(simulate_days(sc, make_dispatcher("priority"), [seed]))
    km = np.array([s.km for s in sc.corridor.stations])
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for i, tr in enumerate(sc.trains):
        ks = list(tr.path())
        t_book, t_act, y = [], [], []
        for k in ks:
            for tb, ta in ((tr.sched_arr[k], r.arr[i, k]), (tr.sched_dep[k], r.dep[i, k])):
                if not np.isnan(tb) and not np.isnan(ta):
                    t_book.append(tb)
                    t_act.append(ta)
                    y.append(km[k])
        c = CLASS_COLOURS[tr.cls.name]
        ax.plot(t_book, y, "--", color=c, lw=0.7, alpha=0.6)
        ax.plot(t_act, y, "-", color=c, lw=1.2)
    keep = [k for k in range(sc.corridor.n) if km[k] <= km_max]
    ax.set_yticks(km[keep], [sc.corridor.stations[k].code for k in keep], fontsize=7)
    ax.set_ylim(0, km_max)
    ax.set_xlim(t0, t1)
    ticks = np.arange(t0, t1 + 1, 60)
    ax.set_xticks(ticks, [f"{int(t // 60) % 24:02d}:00" for t in ticks])
    ax.invert_yaxis()
    ax.grid(axis="y", lw=0.3, alpha=0.5)
    for name, c in CLASS_COLOURS.items():
        ax.plot([], [], color=c, label=name.replace("_", "/").title())
    ax.legend(frameon=False, fontsize=7, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.08))
    ax.set_title(f"Train graph, HWH to Gaya, simulated day {seed} (dashed: booked, solid: actual)")
    fig.tight_layout()
    fig.savefig(FIG / "train_graph.png")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    n = 40 if args.quick else 300
    RES.mkdir(exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    seeds = range(EVAL_SEEDS0, EVAL_SEEDS0 + n)
    sc = Scenario.default()
    t0 = time.time()
    plot_train_graph(sc)
    lines = ["# Results\n", "Generated by `python experiments/run_all.py`. Do not edit by hand.\n"]
    out = {
        "tuning": tune_dispatch(sc, range(0, n // 2), lines),
        "dispatch": exp_dispatch(sc, seeds, lines),
        "headway": exp_headway(range(EVAL_SEEDS0, EVAL_SEEDS0 + n // 2), lines),
        "dasse": exp_dasse(sc, seeds, lines),
        "prediction": exp_prediction(sc, 80 if args.quick else 400, lines),
    }
    lines.append(f"_Run time: {time.time() - t0:.0f} s._\n")
    (RES / "summary.md").write_text("\n".join(lines))
    (RES / "results.json").write_text(json.dumps(out, indent=2, default=str))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
