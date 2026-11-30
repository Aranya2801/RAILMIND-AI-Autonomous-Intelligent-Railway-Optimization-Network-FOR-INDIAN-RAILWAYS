from railmind import Dasse, DasseConfig, StopContext


def ctx(**kw):
    base = dict(train_id="ME07", station_code="HZD", train_class="MAIL_EXP",
                confirmed_boarding=0, confirmed_alighting=0,
                forecast_unres_boarding=0.5, forecast_unres_alighting=0.3,
                observed_delay=40.0, expected_load=900.0, wait_for_next_train=90.0, hour=2.0)
    base.update(kw)
    return StopContext(**base)


def test_emergency_always_stops():
    assert Dasse().evaluate(ctx(emergency=True)).action == "STOP"


def test_confirmed_reservation_forces_stop():
    d = Dasse().evaluate(ctx(confirmed_boarding=1))
    assert d.action == "STOP" and "reservation" in d.reason


def test_relaxed_rule_allows_a_few_confirmed():
    d = Dasse(DasseConfig(max_confirmed=3)).evaluate(ctx(confirmed_boarding=2))
    assert d.action == "SKIP"


def test_low_demand_late_train_skips():
    assert Dasse().evaluate(ctx()).action == "SKIP"


def test_on_time_train_keeps_stop():
    d = Dasse().evaluate(ctx(observed_delay=3.0))
    assert d.action == "STOP" and "not late" in d.reason


def test_high_forecast_keeps_stop():
    assert Dasse().evaluate(ctx(forecast_unres_boarding=40.0)).action == "STOP"


def test_peak_hours_have_lower_threshold():
    e = Dasse()
    assert e.threshold(ctx(hour=8.5)) < e.threshold(ctx(hour=2.0))


def test_stranding_cost_can_block_skip():
    # nearly empty train, long wait for the next one: not worth it
    d = Dasse().evaluate(ctx(expected_load=20.0, wait_for_next_train=300.0,
                             forecast_unres_boarding=0.8))
    assert d.action == "STOP"


def test_decisions_are_logged():
    e = Dasse()
    e.evaluate(ctx())
    e.evaluate(ctx(emergency=True))
    assert len(e.log) == 2
