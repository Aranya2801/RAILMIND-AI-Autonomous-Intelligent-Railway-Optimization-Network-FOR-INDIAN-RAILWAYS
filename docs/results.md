# Results and discussion

The tables below come from `results/summary.md`, which `python experiments/run_all.py` regenerates. Raw numbers are in `results/results.json`. Each experiment uses 300 evaluation days (seeds 1000-1299), apart from the headway sweep, which uses 150 days per point. Delay-aware tuning used seeds 0-149, and the delay predictor used seeds 2000-2399.

## 1. Dispatching

| policy | mean terminal delay (min) | p90 terminal delay | on time at terminus | on time at all stops | avg passenger delay (min) | freight delay (min) |
|---|---|---|---|---|---|---|
| fcfs | 84.8 ± 10.7 | 233 | 60.1% | 68.9% | 60.4 ± 6.8 | 20.4 |
| priority | 33.1 ± 7.6 | 53 | 79.9% | 84.7% | 22.9 ± 4.8 | 52.2 |
| delay_aware | 27.3 ± 6.6 | 43 | 81.5% | 86.6% | 18.7 ± 4.3 | 35.8 |

Paired difference, delay-aware minus priority, average passenger delay: -4.16 min (95% CI -4.84 to -3.48).

![Mean delay at terminus by train class](figures/dispatch_by_class.png)

The figure shows who pays. Under FCFS the fast trains suffer most. A Rajdhani that leaves Howrah behind a coal train has no way past until a station, and under FCFS it doesn't get past there either. Its average comes out at 199 minutes late. Priority dispatching fixes that by putting freight in the loops, and freight delay goes from 20 to 52 minutes.

Delay-aware dispatching shifts the balance again. Mail/express (38 to 32 min), passenger trains (29 to 11) and freight (52 to 36) all improve, and the Rajdhanis get worse (28 to 44). That follows from the rule. A mail/express train in this model carries about 1,600 people and a Rajdhani about 1,000. Ranked by passenger-minutes, the Rajdhani isn't automatically first.

Whether that trade is acceptable is a policy question, not a modelling one. The weights in `TrainClass.dispatch_weight` are the knob for it. With a fare-weighted objective, the Rajdhanis would win back their slot.

## 2. Signalling headway

| headway (min) | booked mail/express journey (h) | priority: passenger delay | delay-aware: passenger delay | priority: on time | delay-aware: on time |
|---|---|---|---|---|---|
| 4 | 27.2 | 21.2 | 17.7 | 80.0% | 82.8% |
| 6 | 27.5 | 22.1 | 18.1 | 79.9% | 81.6% |
| 8 | 27.7 | 24.2 | 18.7 | 77.6% | 80.2% |
| 10 | 28.3 | 24.1 | 19.3 | 76.8% | 78.5% |
| 12 | 28.6 | 24.7 | 19.8 | 77.4% | 79.4% |

![Headway sweep](figures/headway.png)

Shorter headways help in the direction you'd expect. That's roughly what automatic block signalling does compared with absolute block. Going from 12 to 4 minutes saves about 1.4 hours on a booked mail/express journey and 3.5 minutes of average passenger delay under priority dispatching. Changing the dispatching rule saves more than that at any headway.

One caveat: in this model loop lines never fill up and there is no opposing traffic, so the line is further from capacity than the real Grand Chord. With bidirectional traffic and limited loops, I'd expect headway to matter more.

## 3. DASSE

| variant | skips/day | Δ mean terminal delay (min) | Δ avg passenger delay (min) | gain for trains that skipped (min) | displaced pax/day |
|---|---|---|---|---|---|
| strict (proposal rule) | 0.02 | +0.00 [+0.00, +0.01] | +0.00 [-0.00, +0.00] | 0.0 | 0 (0) |
| relaxed, <=5 confirmed | 1.17 | -0.02 [-0.11, +0.10] | -0.03 [-0.07, +0.02] | 1.3 | 6 (4) |
| relaxed, <=10 confirmed | 2.64 | -0.15 [-0.34, +0.09] | -0.11 [-0.21, +0.01] | 1.8 | 21 (16) |
| relaxed, <=20 confirmed | 3.30 | -0.16 [-0.36, +0.09] | -0.15 [-0.26, -0.02] | 2.0 | 33 (25) |
| relaxed, <=40 confirmed | 3.30 | -0.16 [-0.36, +0.09] | -0.15 [-0.26, -0.02] | 2.0 | 33 (25) |
| skip every minor halt when >=15 min late | 17.78 | -1.77 [-2.33, -1.25] | -0.30 [-0.56, -0.06] | 10.9 | 494 (394) |
| skip every minor halt, any delay | 144.00 | -2.51 [-3.24, -1.75] | +10.65 [+9.98, +11.32] | 5.9 | 3588 (2854) |

The differences are against no DASSE, on the same days, with priority dispatching. The brackets are bootstrap 95% CIs. "Displaced" counts passengers left on the platform or carried past their stop, with the reserved ones in brackets.

![DASSE trade-off](figures/dasse_frontier.png)

This experiment changed how I see the proposal. There are three things to take from it.

The reservation rule decides everything. With the proposal's rule (stop if anyone holds a confirmed ticket to or from the station), 43,162 of the 43,200 skip decisions over 300 days ended right there. Even the quietest halts on the route have a few reserved passengers on most mail/express runs. The rule is fair to passengers, and it also means the system has almost nothing to decide.

Relaxing it buys very little. Allowing up to 20 confirmed passengers to be rebooked onto the next train gives about 3 skips a day and 0.15 minutes less average passenger delay, while 33 people a day are moved. The 20 and 40 rows are the same because, past roughly 15 to 20 confirmed passengers, the demand score passes the threshold and the stop is kept anyway.

Even the upper bound is small. If every minor halt is dropped whenever the train is at least 15 minutes late, with no other conditions, the trains that skip do gain about 11 minutes each. Averaged over all trains, that comes to 1.8 minutes, and about 490 people a day pay for it. Skipping regardless of delay makes average passenger delay 10.7 minutes worse. The proposal estimated 15-20 minutes saved per long-distance train. Under these assumptions that isn't reachable. A skipped halt saves about 5 minutes, a late train passes only a few eligible halts, and most delay comes from conflicts and incidents, not from dwell.

Indian Railways' own 2020 zero-based timetable, developed with IIT Bombay, took the static route. It planned to remove low-patronage stops permanently, and one report cited a cut-off of 50 passengers a day. In light of the numbers above, that looks like the better tool. A stop removed from the timetable shortens the booked journey for everyone, and passengers know in advance. A dynamic skip only helps a train that is already late, and it surprises the people on the platform.

## 4. Delay prediction

| model | MAE (min) | RMSE (min) | '>15 min late' accuracy | '>15 min late' F1 |
|---|---|---|---|---|
| persistence | 19.9 | 58.7 | 85.9% | 0.49 |
| persistence - slack | 18.6 | 61.6 | 89.7% | 0.47 |
| ridge | 12.0 | 26.1 | 90.6% | 0.69 |
| gradient boosting | 6.1 | 16.1 | 94.7% | 0.80 |

There are 242,100 training rows from 300 days and 80,700 test rows from 100 unseen days.

![Error by horizon](figures/prediction_horizon.png)
![Permutation importance](figures/prediction_importance.png)

The persistence baseline does fine close to the terminus, where there is little time left for anything to change. It falls apart beyond 500 km, where gradient boosting stays around 6 minutes. In permutation importance, fog dominates by a wide margin, followed by the current delay and distance left. Fog is known in the morning, so a controller with even this simple a model would see the evening's late arrivals hours in advance.

The usual warning applies. The model is tested on days from the same simulator and timetable it was trained on, so 6.1 minutes is a best case. Real running data has noise and causes this simulator doesn't have.

## Reproducing

```bash
pip install -e ".[dev]"
python experiments/run_all.py          # ~2 minutes; writes results/ and docs/figures/
python experiments/run_all.py --quick  # ~20 seconds, fewer days (used in CI)
```

Running the same version of the code produces the same numbers every time. Every random draw comes from a fixed seed.
