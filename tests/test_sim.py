import numpy as np
import pytest

from railmind import Dasse, DasseConfig, Scenario, day_metrics, make_dispatcher, simulate_days
from railmind.corridor import Corridor, Station, grand_chord
from railmind.dispatch import FCFS, Candidate, DelayAware, Priority
from railmind.sim import DisturbanceConfig

CALM = DisturbanceConfig(origin_late_prob=0, incident_prob=0, failure_prob=0, run_noise_sd=0,
                         dwell_extra_prob=0, fog_prob=0, event_prob=0)


@pytest.fixture(scope="module")
def sc():
    return Scenario.default()


def test_corridor_rejects_unsorted_chainage():
    with pytest.raises(ValueError):
        Corridor([Station("A", "A", 0, "major", 1), Station("B", "B", 0, "major", 1)])


def test_grand_chord_shape():
    c = grand_chord()
    assert c.stations[0].code == "HWH" and c.stations[-1].code == "NDLS"
    assert 1400 < c.stations[-1].km < 1500
    assert all(c.seg_km(k) > 0 for k in range(c.n - 1))


def test_booked_paths_respect_headway(sc):
    h = sc.corridor.headway_min
    for k in range(sc.corridor.n - 1):
        times = sorted(t.sched_dep[k] for t in sc.trains if t.origin <= k < t.dest)
        assert np.all(np.diff(times) >= h - 1e-6)


def test_rajdhani_runtime_is_plausible(sc):
    # HWH-NDLS Rajdhanis take roughly 17-19 hours in real timetables
    for t in sc.trains:
        if t.cls.name == "RAJDHANI":
            hours = (t.sched_arr[t.dest] - t.dep_time) / 60
            assert 15 < hours < 21


def test_no_disturbance_means_no_delay():
    sc = Scenario.default(disturbances=CALM)
    m = day_metrics(sc, next(simulate_days(sc, make_dispatcher("priority"), [1])))
    assert m["mean_terminal_delay"] < 1.0
    assert m["punctuality_terminal"] == 1.0


def test_same_seed_same_day(sc):
    a = next(simulate_days(sc, make_dispatcher("priority"), [5]))
    b = next(simulate_days(sc, make_dispatcher("priority"), [5]))
    np.testing.assert_array_equal(a.arr, b.arr)


def test_no_overtaking_inside_a_section(sc):
    r = next(simulate_days(sc, make_dispatcher("fcfs"), [3]))
    for k in range(sc.corridor.n - 1):
        on = ~np.isnan(r.dep[:, k])
        order_in = np.argsort(r.dep[on, k])
        order_out = np.argsort(r.arr[on, k + 1])
        np.testing.assert_array_equal(order_in, order_out)


def test_priority_lets_fast_train_past():
    slow = Candidate(0, ready=0.0, run=30.0, priority=0, weight=60, sched_next=30)
    fast = Candidate(1, ready=5.0, run=10.0, priority=4, weight=1000, sched_next=15)
    assert FCFS().sequence([slow, fast], 5)[0][0] == 0
    assert Priority().sequence([slow, fast], 5)[0][0] == 1
    assert DelayAware().sequence([slow, fast], 5)[0][0] == 1


def test_priority_does_not_hold_when_no_catch_up():
    # fast train is far behind: the slow one clears the section first anyway
    slow = Candidate(0, ready=0.0, run=10.0, priority=0, weight=60, sched_next=10)
    fast = Candidate(1, ready=40.0, run=8.0, priority=4, weight=1000, sched_next=48)
    assert Priority().sequence([slow, fast], 5)[0][0] == 0


def test_policies_beat_fcfs(sc):
    seeds = range(1000, 1010)
    res = {}
    for p in ("fcfs", "priority", "delay_aware"):
        ms = [day_metrics(sc, r) for r in simulate_days(sc, make_dispatcher(p), seeds)]
        res[p] = np.mean([m["pax_delay_min"] for m in ms])
    assert res["priority"] < res["fcfs"]
    assert res["delay_aware"] < res["fcfs"]


def test_strict_dasse_never_skips_reserved_stops(sc):
    dz = Dasse()
    for r in simulate_days(sc, make_dispatcher("priority"), range(1000, 1010), dz):
        for i, k, d in r.decisions:
            if d.skip:
                assert r.draw.res[i][k, :].sum() == 0
                assert (r.draw.res[i][:, k] * ~r.skipped[i]).sum() == 0
        m = day_metrics(sc, r)
        assert m["rebooked_pax"] == 0


def test_skipping_only_minor_halts(sc):
    dz = Dasse(DasseConfig(max_confirmed=10 ** 6, base_threshold=1e12, safety_factor=0, min_delay=-1e9))
    r = next(simulate_days(sc, make_dispatcher("priority"), [1000], dz))
    for i, k in zip(*np.where(r.skipped)):
        assert sc.corridor.stations[k].kind == "minor"
        assert sc.trains[i].cls.dasse_eligible
        assert sc.trains[i].stops_at(k)
