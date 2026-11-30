"""Dispatching: who gets the next path into a block section.

Each policy sees the trains waiting at (or about to reach) a station and
decides the order in which they enter the section ahead. Overtaking is only
possible at stations, so this ordering is the whole game.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Candidate:
    idx: int            # train index
    ready: float        # earliest time the train can enter the section
    run: float          # running time over the section
    priority: int
    weight: float       # passengers (or equivalent) affected by this train's delay
    sched_next: float   # booked arrival at the next station


def _place(c: Candidate, last_e: float, last_x: float, headway: float) -> tuple[float, float]:
    """Entry and exit time for c if it goes next. No overtaking inside a section,
    so a fast train behind a slow one gets held at the far end."""
    e = max(c.ready, last_e + headway)
    x = max(e + c.run, last_x + headway)
    return e, x


class Dispatcher:
    name = "base"

    def sequence(self, cands: list[Candidate], headway: float) -> list[tuple[int, float, float]]:
        pending = list(cands)
        out = []
        last_e = last_x = -1e9
        while pending:
            c = self.pick(pending, last_e, last_x, headway)
            pending.remove(c)
            e, x = _place(c, last_e, last_x, headway)
            out.append((c.idx, e, x))
            last_e, last_x = e, x
        return out

    def pick(self, pending, last_e, last_x, headway) -> Candidate:  # pragma: no cover
        raise NotImplementedError


class FCFS(Dispatcher):
    """First come, first served. No overtaking unless the order of arrival says so."""
    name = "fcfs"

    def pick(self, pending, last_e, last_x, headway):
        return min(pending, key=lambda c: (c.ready, -c.priority))


class Priority(Dispatcher):
    """Roughly what a section controller does by hand. Take trains in order of
    readiness, but don't let a train into the section if a higher class train
    that is due within `horizon` minutes would catch it up before the next
    station. That one waits in the loop instead."""
    name = "priority"

    def __init__(self, horizon: float = 60.0, tolerance: float = 1.0):
        self.horizon = horizon
        self.tolerance = tolerance

    def pick(self, pending, last_e, last_x, headway):
        for c in sorted(pending, key=lambda c: (c.ready, -c.priority)):
            e, x = _place(c, last_e, last_x, headway)
            blocked = False
            for h in pending:
                if h.priority <= c.priority or h.ready > e + self.horizon:
                    continue
                _, x_free = _place(h, last_e, last_x, headway)
                _, x_after = _place(h, e, x, headway)
                if x_after > x_free + self.tolerance:
                    blocked = True
                    break
            if not blocked:
                return c
        return max(pending, key=lambda c: (c.priority, -c.ready))


class DelayAware(Dispatcher):
    """Same catch-up check as Priority, but the question "who waits?" is
    answered with passenger-minutes instead of train class.

    Before letting train c into the section, look at every other train h due
    within `horizon`. If c would hold h up, compare what each order costs:
    (passengers on h) x (minutes h loses) against (passengers on c) x
    (minutes c loses by waiting for h). Trains that are already late count
    extra, scaled by `urgency` per 30 minutes of lateness, because a train
    that is 40 minutes down is the one dragging punctuality figures.

    I first tried a greedy that just minimised weighted lateness at the next
    station. It was worse than plain priority: a Rajdhani with slack in hand
    looks free to hold, and then spends the next 300 km behind a coal rake.
    """
    name = "delay_aware"

    def __init__(self, horizon: float = 60.0, tolerance: float = 1.0, urgency: float = 1.0):
        self.horizon = horizon
        self.tolerance = tolerance
        self.urgency = urgency

    def _w(self, c: Candidate, x: float) -> float:
        late = max(0.0, x - c.sched_next)
        return c.weight * (1 + self.urgency * late / 30.0)

    def pick(self, pending, last_e, last_x, headway):
        for c in sorted(pending, key=lambda c: (c.ready, -c.priority)):
            e, x = _place(c, last_e, last_x, headway)
            blocked = False
            for h in pending:
                if h is c or h.ready > e + self.horizon:
                    continue
                _, x_free = _place(h, last_e, last_x, headway)
                _, x_after = _place(h, e, x, headway)
                hurt = x_after - x_free
                if hurt <= self.tolerance:
                    continue
                e_h, x_h = _place(h, last_e, last_x, headway)
                _, x_c_after = _place(c, e_h, x_h, headway)
                c_loss = x_c_after - x
                if self._w(h, x_after) * hurt > self._w(c, x_c_after) * c_loss:
                    blocked = True
                    break
            if not blocked:
                return c
        return max(pending, key=lambda c: (c.weight, -c.ready))


POLICIES = {
    "fcfs": FCFS,
    "priority": Priority,
    "delay_aware": DelayAware,
}


def make_dispatcher(name: str, **kw) -> Dispatcher:
    try:
        return POLICIES[name](**kw)
    except KeyError:
        raise ValueError(f"unknown dispatch policy {name!r}; pick one of {sorted(POLICIES)}") from None
