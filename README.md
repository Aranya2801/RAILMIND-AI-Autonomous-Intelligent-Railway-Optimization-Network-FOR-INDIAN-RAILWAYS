# RailMind

Simulation experiments on a busy Indian Railways corridor (Howrah to New Delhi over the Grand Chord). I'm trying to answer three questions:

1. How much of the delay comes down to who gets the line first when trains bunch up?
2. Does dropping low-demand halts for late-running express trains (the "smart stop" idea, DASSE) actually cut delay, and who pays for it?
3. How well can the delay at the terminus be predicted while a train is still on its way?

![Train graph from one simulated afternoon](docs/figures/train_graph.png)

## Background

Train punctuality fell from 90% in 2021-22 to 73.62% in 2023-24, according to the Public Accounts Committee report on punctuality and travel time, tabled in Parliament in February 2026. The committee also pointed out that Indian Railways only measures punctuality at the terminating station, with a 15 minute margin. Using ICMS data, it found that 27 of the 33 causes of lost punctuality are within the Railways' own control. RailYatri's passenger-side data put the average delay at 36.63 minutes in the first half of 2025. Sources and the exact wording are in [docs/data_sources.md](docs/data_sources.md).

The first version of this repo (June 2026) was a README and a 35-page proposal ([docs/proposal_v3.pdf](docs/proposal_v3.pdf)) that described a nationwide AI system. It had no code. This version takes the parts of that proposal that can be tested on a laptop, builds them and tests them. Some of the ideas held up. The headline one, DASSE, mostly did not.

## Findings

All numbers are from 300 simulated days. Every policy sees the same disturbances, so the comparisons are paired. The full tables are in [results/summary.md](results/summary.md), and the discussion is in [docs/results.md](docs/results.md).

| dispatching rule | mean delay at terminus | on time at terminus (15 min) | on time at every stop | avg passenger delay | avg freight delay |
|---|---|---|---|---|---|
| first come, first served | 84.8 min | 60.1% | 68.9% | 60.4 min | 20.4 min |
| priority by class (roughly current practice) | 33.1 min | 79.9% | 84.7% | 22.9 min | 52.2 min |
| delay-aware (this repo) | 27.3 min | 81.5% | 86.6% | 18.7 min | 35.8 min |

- Dispatching does most of the work. Holding freight in loops so that faster trains can pass takes the mean terminal delay from 85 to 33 minutes. That's the gap between first come, first served and priority. The delay-aware rule decides who waits by passengers affected, not by class. It cuts average passenger delay by another 4.2 minutes (95% CI 3.5 to 4.8) and freight delay by 16 minutes. The catch is that Rajdhanis get worse, going from 28 to 44 minutes, because a full mail/express train carries more people.
- DASSE with the proposal's rule almost never fires. The rule says a train has to stop if anyone holds a confirmed reservation to or from that station. Over 300 days, 43,162 of the 43,200 skip decisions were blocked by that rule. Even small halts like Hazaribagh Road have a few reserved passengers on most trains.
- Relaxing the rule doesn't buy much. Letting up to 20 confirmed passengers be rebooked saves 0.15 minutes of average passenger delay. Even the extreme version still falls well short of the proposal: skip every minor halt whenever the train is 15+ minutes late, ignoring reservations. That cuts mean terminal delay by only 1.8 minutes and leaves about 490 people a day stranded or carried past their stop. The proposal estimated 15 to 20 minutes saved per train. On this corridor the simulation doesn't support that.
- Terminal delay is predictable. A gradient boosting model predicts delay at the terminus with a mean absolute error of 6.1 minutes, against 19.9 for "it'll stay as late as it is now". It flags trains that will be more than 15 minutes late with 94.7% accuracy (F1 0.80). Whether it's a fog day is the single most useful input.
- Signalling helps, but less than dispatching. Going from a 12 minute to a 4 minute headway takes about 1.4 hours off the booked mail/express journey and 3.5 minutes off average passenger delay. Switching to delay-aware dispatching gains more than that, and needs no new signalling.

These are results from a model, not from real train running data. See [Limitations](#limitations).

## Quickstart

```bash
git clone https://github.com/Aranya2801/RAILMIND-AI-Autonomous-Intelligent-Railway-Optimization-Network-FOR-INDIAN-RAILWAYS.git railmind
cd railmind
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest                                   # 25 tests, a few seconds
railmind timetable                       # the booked service pattern
railmind simulate --days 30 --dispatch delay_aware
railmind simulate --days 30 --dasse --max-confirmed 10
python experiments/run_all.py            # every table and figure, ~2 minutes
```

From Python:

```python
from railmind import Scenario, Dasse, DasseConfig, make_dispatcher, simulate_days, day_metrics

sc = Scenario.default()                       # HWH-NDLS, 60 trains/day
dasse = Dasse(DasseConfig(max_confirmed=10))  # relaxed skip rule
for day in simulate_days(sc, make_dispatcher("delay_aware"), seeds=range(5), dasse=dasse):
    print(day_metrics(sc, day)["pax_delay_min"])
```

There is also a small HTTP API. Install it with `pip install -e ".[api]"`, then run `uvicorn railmind.api:app`. It has `/dasse/evaluate` for a single stop decision and `/simulate` for a batch of days.

## What's in the code

```
src/railmind/
  corridor.py    27 stations HWH-NDLS, chainages, fog belt
  timetable.py   train classes and a daily service mix (4 Rajdhani, 8 superfast,
                 16 mail/express, 12 passenger, 20 freight)
  demand.py      gravity model of journeys per train, reserved / unreserved split
  sim.py         the simulator, disturbance model, timetable builder
  dispatch.py    FCFS, priority and delay-aware dispatching
  dasse.py       the smart stop engine
  metrics.py     delays, punctuality, passenger-minutes, stranded passengers
  predict.py     feature building and delay prediction models
  cli.py, api.py
experiments/run_all.py   reproduces results/ and docs/figures/
tests/                   pytest suite
docs/                    method, results, data sources, original proposal
```

## How the simulator works

It's a one-direction model of a double line. Each section between stations is one track: trains enter at least one headway apart and can't overtake inside a section. Overtaking happens at stations, where a dispatching rule picks the order in which waiting trains go next. Stops cost braking and pick-up time plus a dwell that grows with the number of people getting on and off. Every day draws its own late starts, en-route incidents, loco failures, dwell overruns, fog and local events. The booked timetable comes from a clean, disturbance-free run with recovery time added. Details, parameter values and the reasoning behind them are in [docs/method.md](docs/method.md).

## Limitations

- Synthetic data. The corridor, train mix and demand are realistic in shape, but they're not real running data. Chainages are approximate. The disturbance rates were chosen so that average delay and punctuality land in the same range as the published figures. They were not fitted to them.
- One direction only, and loop lines are assumed always free. On the real Grand Chord, both directions share junctions and loops do fill up. Both of these make congestion look milder than it is.
- Passengers left behind by a skipped stop are assumed to take the next train that stops there. Nobody changes plans or goes by road.
- The delay predictor is trained and tested on the same simulator and timetable, so its accuracy is an upper bound on what real data would give.
- The proposal also covers reinforcement learning control, computer vision track inspection, an LLM assistant and IoT sensing. None of that is here. I'd rather have three parts that run and are tested than ten that only exist in a diagram.

## References

- Public Accounts Committee (2025-26), 36th Report, *Punctuality and Travel Time in Train Operations in Indian Railways*, Lok Sabha Secretariat. [PDF](https://eparlib.sansad.in/bitstream/123456789/3017115/1/18_Public_Accounts_36.pdf)
- Cacchiani, V. et al. (2014). An overview of recovery models and algorithms for real-time railway rescheduling. *Transportation Research Part B* 63, 15-37.
- Corman, F. and Meng, L. (2015). A review of online dynamic models and algorithms for railway traffic management. *IEEE Transactions on Intelligent Transportation Systems* 16(3), 1274-1284.
- D'Ariano, A., Pacciarelli, D. and Pranzo, M. (2007). A branch and bound algorithm for scheduling trains in a railway network. *European Journal of Operational Research* 183(2), 643-657.
- Goverde, R. M. P. (2010). A delay propagation algorithm for large-scale railway traffic networks. *Transportation Research Part C* 18(3), 269-287.

More in [docs/data_sources.md](docs/data_sources.md).

## License

MIT. See [LICENSE](LICENSE).
