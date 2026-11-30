import numpy as np
import pytest

from railmind import Scenario, make_dispatcher, simulate_days
from railmind.predict import FEATURES, build_rows, compare_models


@pytest.fixture(scope="module")
def rows():
    sc = Scenario.default()
    return build_rows(sc, list(simulate_days(sc, make_dispatcher("priority"), range(2000, 2030))))


def test_rows_have_no_freight_and_no_nans(rows):
    assert not rows["train"].str.startswith("FR").any()
    assert not rows[FEATURES + ["target"]].isna().any().any()


def test_delay_now_is_never_negative(rows):
    # trains hold to the booked path, so they can't be early at departure
    assert (rows["delay_now"] >= -1e-6).all()


def test_boosting_beats_persistence(rows):
    tr, te = rows[rows.day < 2022], rows[rows.day >= 2022]
    res = {r.name: r for r in compare_models(tr, te)[0]}
    assert res["gradient boosting"].mae < res["persistence"].mae


def test_api_roundtrip():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from railmind.api import app

    c = TestClient(app)
    assert c.get("/health").json()["status"] == "ok"
    r = c.post("/dasse/evaluate", json={"train_id": "ME07", "station_code": "HZD",
                                        "observed_delay": 40, "forecast_unres_boarding": 0.4,
                                        "hour": 2})
    assert r.status_code == 200 and r.json()["action"] == "SKIP"
    r = c.post("/simulate", json={"days": 2})
    assert r.status_code == 200 and np.isfinite(r.json()["pax_delay_min"])
    assert c.post("/simulate", json={"days": 2, "dispatch": "nope"}).status_code == 400
