"""DASSE: Dynamic AI Smart Stop Engine.

Decides, for a late-running express approaching a scheduled minor halt,
whether the halt can be dropped for this run.

The rules follow section 5 of the proposal (docs/proposal_v3.pdf) with three
changes that came out of testing:

1. The cost-benefit step is in passenger-minutes, not rupees. Ticket revenue
   does not measure what a skipped stop does to people, and it made the
   decision depend on fare tables we don't have.
2. Skipping only makes sense when the train is already late. An on-time train
   that skips a stop just waits longer at the next one, so there is a
   `min_delay` gate.
3. The decision has to be taken `notice_min` minutes before the train reaches
   the station (passengers must be told), so it uses the delay observed at the
   last station the train left at least that long before. If there is no such
   station, the train stops.

The proposal's hard rule (any confirmed reservation at the station means
STOP) is kept as the default, `max_confirmed = 0`. Running the simulator
showed that on a corridor like the Grand Chord this rule almost never lets a
skip through, because even small halts have a few reserved passengers on most
trains. `max_confirmed > 0` is the relaxed variant studied in the experiments:
up to that many confirmed passengers may be moved to the next train that
stops there (boarding) or carried to the next stop (alighting), and their
cost is counted. The emergency override is unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DasseConfig:
    # demand score weights (B, A, F_board, F_alight, event, crowd)
    w_bookings: float = 0.30
    w_alighting: float = 0.25
    w_forecast_board: float = 0.20
    w_forecast_alight: float = 0.20
    w_event: float = 0.10
    w_crowd: float = 0.10
    base_threshold: float = 5.0   # BASE_tau in the proposal
    k_class: dict = field(default_factory=lambda: {"RAJDHANI": 1.5, "SUPERFAST": 1.2,
                                                   "MAIL_EXP": 1.0, "PASSENGER": 0.6})
    peak_factor: float = 0.7      # lower threshold at peak -> easier to keep the stop
    offpeak_factor: float = 1.3
    min_delay: float = 15.0       # minutes late before a skip is considered
    notice_min: float = 30.0
    safety_factor: float = 3.0    # skip only if benefit > safety_factor * cost
    stop_saving_min: float = 5.0  # lost time + minimum dwell saved by not stopping
    backtrack_penalty: float = 90.0  # minutes for an unreserved passenger carried past
    max_wait: float = 360.0
    max_confirmed: int = 0        # 0 = strict proposal rule


@dataclass
class StopContext:
    train_id: str
    station_code: str
    train_class: str
    confirmed_boarding: int
    confirmed_alighting: int
    forecast_unres_boarding: float
    forecast_unres_alighting: float
    observed_delay: float          # minutes late at the decision point
    expected_load: float           # passengers on board past this station
    wait_for_next_train: float     # minutes to the next train that stops here
    hour: float = 12.0
    event_multiplier: float = 1.0
    crowd_density: float = 0.0     # 0..1 if a platform camera feed exists, else 0
    emergency: bool = False


@dataclass
class StopDecision:
    action: str                    # "STOP" or "SKIP"
    demand_score: float
    threshold: float
    reason: str
    benefit_pax_min: float = 0.0
    cost_pax_min: float = 0.0

    @property
    def skip(self) -> bool:
        return self.action == "SKIP"


class Dasse:
    def __init__(self, config: DasseConfig | None = None):
        self.cfg = config or DasseConfig()
        self.log: list[tuple[StopContext, StopDecision]] = []

    def demand_score(self, ctx: StopContext) -> float:
        c = self.cfg
        return (c.w_bookings * ctx.confirmed_boarding
                + c.w_alighting * ctx.confirmed_alighting
                + c.w_forecast_board * ctx.forecast_unres_boarding * ctx.event_multiplier
                + c.w_forecast_alight * ctx.forecast_unres_alighting
                + c.w_event * (ctx.event_multiplier - 1.0) * 10
                + c.w_crowd * ctx.crowd_density * 10)

    def threshold(self, ctx: StopContext) -> float:
        c = self.cfg
        peak = 7 <= ctx.hour < 11 or 17 <= ctx.hour < 21
        k_time = c.peak_factor if peak else c.offpeak_factor
        return c.base_threshold * c.k_class.get(ctx.train_class, 1.0) * k_time

    def evaluate(self, ctx: StopContext) -> StopDecision:
        d = self._decide(ctx)
        self.log.append((ctx, d))
        return d

    def _decide(self, ctx: StopContext) -> StopDecision:
        c = self.cfg
        ds = self.demand_score(ctx)
        tau = self.threshold(ctx)
        if ctx.emergency:
            return StopDecision("STOP", ds, tau, "emergency override")
        if ctx.confirmed_boarding + ctx.confirmed_alighting > c.max_confirmed:
            return StopDecision("STOP", ds, tau, "confirmed reservations at station")
        if ds >= tau:
            return StopDecision("STOP", ds, tau, "demand score above threshold")
        if ctx.observed_delay < c.min_delay:
            return StopDecision("STOP", ds, tau, "train not late enough to gain from a skip")
        benefit = c.stop_saving_min * ctx.expected_load
        wait = min(ctx.wait_for_next_train, c.max_wait)
        cost = ((ctx.forecast_unres_boarding * ctx.event_multiplier + ctx.confirmed_boarding) * wait
                + (ctx.forecast_unres_alighting + ctx.confirmed_alighting) * c.backtrack_penalty)
        if benefit <= c.safety_factor * cost:
            return StopDecision("STOP", ds, tau, "cost of stranding exceeds time saved",
                                benefit, cost)
        return StopDecision("SKIP", ds, tau, "low demand, train running late", benefit, cost)
