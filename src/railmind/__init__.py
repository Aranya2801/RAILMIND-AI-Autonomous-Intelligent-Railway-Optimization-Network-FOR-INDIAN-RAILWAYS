"""RailMind: corridor simulation, smart-stop decisions and delay prediction
for Indian Railways style mixed traffic."""
from .corridor import Corridor, Station, grand_chord
from .dasse import Dasse, DasseConfig, StopContext, StopDecision
from .dispatch import FCFS, DelayAware, Priority, make_dispatcher
from .metrics import day_metrics
from .sim import DisturbanceConfig, Scenario, Simulator, simulate_days

__version__ = "0.2.0"

__all__ = [
    "Corridor", "Station", "grand_chord",
    "Dasse", "DasseConfig", "StopContext", "StopDecision",
    "FCFS", "DelayAware", "Priority", "make_dispatcher",
    "DisturbanceConfig", "Scenario", "Simulator", "simulate_days",
    "day_metrics",
]
