# Data sources

These are the public figures this project uses to set context and to sanity-check the simulator. Nothing here is used as training data. The simulator is synthetic.

## Punctuality and delay

| figure | value | source |
|---|---|---|
| Punctuality, 2021-22 | 90.48% | PAC 36th Report (2025-26), via National Herald, Feb 2026 |
| Punctuality, 2023-24 | 73.62% | same |
| Punctuality, 2024-25 (to August) | 78.67% | same |
| Causes of punctuality loss within Railways' control (ICMS) | 27 of 33 | same |
| Trains audited / not meeting the 15 min standard | 6.22 lakh / 1.82 lakh | PAC report, via The Tribune |
| Average passenger delay, H1 2025 | 36.63 min (2024: 35.75, 2023: 37.91) | RailYatri H1 2025 report, via LatestLY / ANI |
| Median passenger delay, H1 2025 | 18.58 min | same |
| Rajdhani average delay, H1 2025 | 29.06 min, 17.06% better than 2024 | RailYatri H1 2025, via GetBoat summary |
| Punctuality-loss cases due to diesel locomotives since April 2023 | 4,400+ | Railway Board data, via IndiaSpend / Scroll, Nov 2025 |

Links:

- PAC report (full text): https://eparlib.sansad.in/bitstream/123456789/3017115/1/18_Public_Accounts_36.pdf
- National Herald on the PAC report: https://www.nationalheraldindia.com/national/parliamentary-panel-raps-indian-railways-flags-steep-drop-in-train-punctuality
- The Print (PTI): https://theprint.in/india/par-panel-flags-train-punctuality-drop-from-90-pc-in-2021-22-to-73-62-pc-in-2023-24/2845700
- The Tribune: https://www.tribuneindia.com/news/india/15-minute-leeway-still-one-in-3-trains-misses-punctuality-target/
- RailYatri H1 2025 coverage: https://www.latestly.com/agency-news/india-news-railyatris-h1-2025-report-shows-train-punctuality-holding-steady-despite-kumbh-mela-rush-7034011.html
- Scroll / IndiaSpend: https://scroll.in/article/1088973/reliant-on-british-era-infrastructure-the-indian-railways-is-strained-beyond-capacity

RailYatri measures delay as the time a passenger waits at their own station beyond the scheduled arrival. Indian Railways measures it at the terminating station, with a 15 minute margin. These two numbers are not comparable, which is one reason `metrics.py` reports both terminal and all-stop punctuality.

## Stop rationalisation

In 2020, Indian Railways and IIT Bombay worked on a "zero-based timetable". It proposed dropping several thousand low-patronage stops. Reports ranged from about 6,000 to 10,000. One cut-off mentioned was fewer than 50 people boarding or alighting a day.

- Deccan Herald: https://www.deccanherald.com/india/railways-to-introduce-zero-based-timetable-around-6000-stoppages-may-be-scrapped-865177.html
- Lokmat Times: https://www.lokmattimes.com/photos/national/indian-railways-to-discontinue-500-regular-trains-and-10000-stops-for-a-new-time-table

## Corrections to the first version of this README

The June 2026 README listed some figures that didn't match their sources, or that I couldn't trace. They have been removed or corrected:

- "66% of all delays are internal controllable factors". The PAC report actually says 27 of 33 *causes* are within the Railways' control. That is a count of causes, not a share of delay.
- "Rajdhani avg. delay 36 minutes, up 14% (2024)". RailYatri's H1 2025 figure for Rajdhanis is 29.06 minutes, an improvement of about 17%.
- "Loco failure cases 4,400+". The source refers to punctuality-loss cases caused by diesel locomotives since April 2023, which is not the same as all loco failures.
- Network revenue, passenger counts and electrification share. Correct or not, they had no bearing on anything this project tests, so I dropped them.
- The 15-20 minute delay reduction claimed for DASSE. The simulation doesn't support it (see `docs/results.md`).

## Literature

- Cacchiani, V., Huisman, D., Kidd, M., Kroon, L., Toth, P., Veelenturf, L. and Wagenaar, J. (2014). An overview of recovery models and algorithms for real-time railway rescheduling. *Transportation Research Part B* 63, 15-37.
- Corman, F. and Meng, L. (2015). A review of online dynamic models and algorithms for railway traffic management. *IEEE Transactions on Intelligent Transportation Systems* 16(3), 1274-1284.
- D'Ariano, A., Pacciarelli, D. and Pranzo, M. (2007). A branch and bound algorithm for scheduling trains in a railway network. *European Journal of Operational Research* 183(2), 643-657.
- Goverde, R. M. P. (2010). A delay propagation algorithm for large-scale railway traffic networks. *Transportation Research Part C* 18(3), 269-287.
- Lim, B., Arık, S. Ö., Loeff, N. and Pfister, T. (2021). Temporal Fusion Transformers for interpretable multi-horizon time series forecasting. *International Journal of Forecasting* 37(4), 1748-1764. (Mentioned in the proposal; not used here.)
- Schulman, J., Wolski, F., Dhariwal, P., Radford, A. and Klimov, O. (2017). Proximal policy optimization algorithms. arXiv:1707.06347. (Same.)
- Pedregosa, F. et al. (2011). Scikit-learn: machine learning in Python. *Journal of Machine Learning Research* 12, 2825-2830.
