"""Small HTTP API around the stop engine and the simulator.

    pip install -e ".[api]"
    uvicorn railmind.api:app --reload
    # then open http://localhost:8000/docs
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import __version__
from .dasse import Dasse, DasseConfig, StopContext
from .dispatch import POLICIES, make_dispatcher
from .metrics import day_metrics
from .sim import Scenario, simulate_days

app = FastAPI(title="RailMind", version=__version__)


class StopRequest(BaseModel):
    train_id: str
    station_code: str
    train_class: str = "MAIL_EXP"
    confirmed_boarding: int = Field(0, ge=0)
    confirmed_alighting: int = Field(0, ge=0)
    forecast_unres_boarding: float = Field(0.0, ge=0)
    forecast_unres_alighting: float = Field(0.0, ge=0)
    observed_delay: float = 0.0
    expected_load: float = Field(1000.0, ge=0)
    wait_for_next_train: float = Field(120.0, ge=0)
    hour: float = Field(12.0, ge=0, lt=24)
    event_multiplier: float = Field(1.0, ge=1)
    crowd_density: float = Field(0.0, ge=0, le=1)
    emergency: bool = False
    max_confirmed: int = Field(0, ge=0)


class SimRequest(BaseModel):
    days: int = Field(10, ge=1, le=200)
    seed: int = 1000
    dispatch: str = "priority"
    dasse: bool = False
    max_confirmed: int = Field(0, ge=0)


@lru_cache(maxsize=1)
def _scenario() -> Scenario:
    return Scenario.default()


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.post("/dasse/evaluate")
def evaluate_stop(req: StopRequest):
    data = req.model_dump()
    engine = Dasse(DasseConfig(max_confirmed=data.pop("max_confirmed")))
    d = engine.evaluate(StopContext(**data))
    return {"action": d.action, "demand_score": round(d.demand_score, 3),
            "threshold": round(d.threshold, 3), "reason": d.reason,
            "benefit_pax_min": round(d.benefit_pax_min, 1), "cost_pax_min": round(d.cost_pax_min, 1)}


@app.post("/simulate")
def simulate(req: SimRequest):
    if req.dispatch not in POLICIES:
        raise HTTPException(400, f"dispatch must be one of {sorted(POLICIES)}")
    sc = _scenario()
    dasse = Dasse(DasseConfig(max_confirmed=req.max_confirmed)) if req.dasse else None
    ms = [day_metrics(sc, r) for r in simulate_days(sc, make_dispatcher(req.dispatch),
                                                    range(req.seed, req.seed + req.days), dasse)]
    keys = [k for k in ms[0] if k != "fog"]
    return {k: float(np.mean([m[k] for m in ms])) for k in keys} | {"days": req.days}
