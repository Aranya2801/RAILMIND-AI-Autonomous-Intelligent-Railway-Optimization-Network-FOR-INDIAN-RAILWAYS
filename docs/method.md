# Method

This file explains what the simulator does, which numbers I picked and why, and what I left out on purpose. The code is the final word. Each section names the file it describes.

## Corridor (`corridor.py`)

The corridor has 27 stations from Howrah (km 0) to New Delhi (km 1450), going over the Grand Chord through Dhanbad, Gaya, DDU, Prayagraj and Kanpur. Twelve of them are "major" stations, and the other fifteen are smaller halts where mail/express trains stop on some runs but not others. I typed the chainages from public timetables and rounded them, so any one of them can be off by about 10 km.

Each station has a demand weight. It's roughly in proportion to how busy the station is. These weights are my own guesses, not ticketing data. Stations from DDU onwards are flagged as the fog belt.

## Trains (`timetable.py`)

| class | avg running speed | priority | stop loss | trains/day | stopping pattern |
|---|---|---|---|---|---|
| Rajdhani | 92 km/h | 4 | 3 min | 4 | 8 big junctions |
| Superfast | 76 km/h | 3 | 3 min | 8 | all 12 major stations |
| Mail/express | 64 km/h | 2 | 3 min | 16 | major stations + about 60% of minor halts |
| Passenger | 48 km/h | 1 | 1.5 min | 12 | every station over a 4-8 station stretch |
| Freight | 42 km/h | 0 | none | 20 | none; origins in the coal belt (HWH/DGR/ASN/DHN), ends at DDU, PRYJ, CNB, TDL or GZB |

"Stop loss" is the time lost braking for a stop and picking up speed again. Dwell is the larger of a minimum (5 min at a major station, 2 at a minor one for express trains) and `0.5 + c * (boarding + alighting)`. Here c is 0.015 to 0.02 minutes per passenger for loco-hauled stock.

## Booked timetable (`sim.build_schedule`)

The timetable is the output of a clean run. That run has no disturbances, uses priority dispatching, and pads running times by each class's recovery allowance (5-8%). Dwells are sized for the expected demand and rounded up to whole minutes. Since the clean run already settles which train overtakes which, the booked paths have no conflicts. As a check, a day with every disturbance switched off finishes with under a minute of delay (`tests/test_sim.py::test_no_disturbance_means_no_delay`).

The resulting journey times look about right. The Rajdhanis take 17 to 18 hours HWH to NDLS, superfasts take about 22 and mail/express trains take 26 to 29.

No train runs ahead of its booked path. When it is early it waits at the stop, or the driver eases off between stops. Without this, early-running trains end up in places the timetable never planned for, and you get delays on a day with nothing going wrong.

## Simulation (`sim.py`)

Each section is a single track for one direction:

- a train enters no earlier than `headway` minutes after the previous one (6 min by default)
- no overtaking inside a section: exit time is at least the previous train's exit plus the headway, so a fast train stuck behind a slow one gets slowed down
- trains overtake at stations, in whatever order the dispatching rule picks

Loop lines are assumed always free. With that assumption, and with traffic in one direction only, station k+1 can never affect station k. So the whole day is solved station by station, which takes about 20 ms. That speed is what makes 300-day experiments cheap. The cost is that the model can't show trains backing up because loops are full, and I would add that first in any next version.

### Disturbances (`DisturbanceConfig`)

| what | how often | size |
|---|---|---|
| late start at origin | 30% of trains | exponential, mean 15 min |
| en-route incident (signal fault, speed restriction, alarm chain pulling) | 4% per train per section | exponential, mean 7 min |
| loco failure or similar | 0.15% per train per section | uniform 30-90 min |
| running time noise | every section | ±3% (sd) |
| dwell overrun | 8% of stops | exponential, mean 3 min |
| fog day | 15% of days | running time +35% from DDU onwards |
| local event (mela, exam) | 2% of station-days | unreserved boarding x3 |

These were not fitted to data. I set them so that, under priority dispatching, the mean terminal delay (33 min) and punctuality (80%) land close to the published figures (RailYatri's 36.63 min, the PAC's 73.6-78.7%). Treat them as a plausible baseline, not a calibration.

All the randomness for a day is drawn up front from the day's seed. Every policy is then run on the same draw. That's what makes the comparisons paired, and it's why a 300-day run is enough for tight confidence intervals.

## Demand (`demand.py`)

For each train, the expected number of journeys between two of its stops o and d is

```
lambda(o, d) ∝ w_o * w_d * min(1, dist/300)^0.7
```

scaled so the train carries its class's target load. The 0.7 power keeps long-distance trains from filling up with short hops. Boarding is scaled down at night (0.35 between midnight and 5 am). The unreserved share is 50% for trips under 250 km on mail/express and 15% for longer trips. Rajdhanis are fully reserved. Each simulated day draws Poisson counts around these values.

## Dispatching (`dispatch.py`)

All three rules answer the same question: which waiting train goes into the next section?

- FCFS: whoever is ready first.
- Priority: take trains in order of readiness, but hold a train back if a higher-class train due within 60 minutes would catch it before the next station. This is close to what a section controller does by hand.
- Delay-aware: the same catch-up test, but the decision is made in passenger-minutes, not by class. If train c would hold up train h, compare `weight_h × minutes h loses` with `weight_c × minutes c loses by waiting`. A train's weight is its typical load, scaled up for every 30 minutes it is already late (`urgency`). Urgency is tuned on 150 separate tuning days, never on the evaluation days.

The first delay-aware version I wrote was a greedy rule that minimised weighted lateness at the next station only. It did worse than plain priority. A Rajdhani with time in hand looks free to hold, and then it spends the next 300 km behind a coal train. The code comments say the same thing, so nobody brings that version back.

## DASSE (`dasse.py`)

This follows section 5 of the proposal, with three changes:

1. Cost-benefit in passenger-minutes, not rupees. The benefit is the time saved (5 min) times the expected load on board. The cost is the people left on the platform times their wait for the next stopping train, plus the people carried past their stop times a 90 minute backtrack penalty.
2. A minimum delay gate (15 min). An on-time train that skips a stop just waits longer at the next one, so there is nothing to gain.
3. Notice. The decision is made at the last station the train leaves at least 30 minutes (booked) before the halt, using the delay it has at that point. Passengers have to be told. If there is no such station, the train stops.

The demand score and threshold are the proposal's (`DS = 0.3B + 0.25A + 0.2F + ...`, `τ = 5 × K_class × K_time`). The proposal's hard rule says no skip if any confirmed reservation boards or alights there. That rule is the default (`max_confirmed = 0`). The relaxed variants allow up to N confirmed passengers to be rebooked, and that cost is counted in the metrics.

Only mail/express and superfast trains, at minor halts, are considered for a skip. Rajdhanis already stop only at big junctions, and passenger trains exist to serve small stations.

## Metrics (`metrics.py`)

- Terminal delay and punctuality: the official way, at the terminus with a 15 minute margin. Punctuality at every stop is also reported, since the PAC recommended measuring at intermediate stations too.
- Average passenger delay: every passenger's arrival delay at their own destination, plus the extra time for anyone stranded or carried past their stop, divided by the number of passengers. This is the number DASSE and the delay-aware dispatcher are judged on.
- Freight delay: freight is measured against its booked path, like passenger trains.

Confidence intervals for the paired differences use a bootstrap over days. The "±" in the dispatch table is 1.96 standard errors of the daily mean.

## Delay prediction (`predict.py`)

There is one row per passenger train per departure. The features only use what a controller would know at that moment:

- the current delay
- the train class
- km and stops left
- schedule slack left (booked time to go minus the minimum possible)
- time of day
- the gap to the train ahead and that train's delay
- whether the train ahead is slower
- how many trains left in the last hour
- whether it's a fog day

The target is the delay at the terminus. Training covers 300 days and testing covers 100 other days, split by day so no day ends up on both sides.

The models are two persistence baselines, ridge regression, and scikit-learn's `HistGradientBoostingRegressor`. Permutation importance is computed on 20,000 test rows.

## What I'd do next

1. Bidirectional traffic and a limit on loop lines, so the model can show trains backing up because the loops are full.
2. Swap the guessed disturbance rates for numbers fitted to real running data: NTES archives, or RailYatri-style crowd data if any of it can be obtained.
3. Treat dispatching as a learning problem. The day-level simulator is fast enough to train a reinforcement learning policy against, and delay-aware dispatching is the baseline it would have to beat.
4. Compare DASSE with what the 2020 zero-based timetable did: remove low-patronage stops permanently, rather than skipping them on the fly.
