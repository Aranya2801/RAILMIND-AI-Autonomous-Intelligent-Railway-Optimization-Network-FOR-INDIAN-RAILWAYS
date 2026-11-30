"""Corridor model: an ordered list of stations along one direction of a double line.

The default corridor is Howrah -> New Delhi over the Grand Chord. Chainages were
typed in by hand from public timetables and rounded, so expect errors of up to
~10 km per station. That is fine for simulation work; do not use them for anything
operational.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Station:
    code: str
    name: str
    km: float
    kind: str          # "major" or "minor"
    weight: float      # relative passenger generation (gravity model mass)
    north: bool = False  # True for stations in the winter fog belt (DDU and beyond)


# code, name, km from HWH, kind, demand weight
_GRAND_CHORD = [
    ("HWH", "Howrah Jn", 0, "major", 25.0),
    ("BWN", "Barddhaman Jn", 107, "major", 8.0),
    ("DGR", "Durgapur", 158, "major", 6.0),
    ("ASN", "Asansol Jn", 200, "major", 9.0),
    ("CRJ", "Chittaranjan", 237, "minor", 1.2),
    ("DHN", "Dhanbad Jn", 259, "major", 10.0),
    ("GMO", "Gomoh Jn", 290, "minor", 1.5),
    ("PNME", "Parasnath", 312, "minor", 0.6),
    ("HZD", "Hazaribagh Road", 347, "minor", 0.4),
    ("KQR", "Koderma Jn", 383, "minor", 2.0),
    ("GAYA", "Gaya Jn", 458, "major", 9.0),
    ("AUBR", "Anugraha Narayan Road", 534, "minor", 0.8),
    ("DOS", "Dehri on Sone", 548, "minor", 1.8),
    ("SSM", "Sasaram", 566, "minor", 1.4),
    ("BBU", "Bhabua Road", 610, "minor", 0.4),
    ("DDU", "Pt. DD Upadhyaya Jn", 674, "major", 10.0),
    ("MZP", "Mirzapur", 736, "minor", 2.4),
    ("PRYJ", "Prayagraj Jn", 826, "major", 12.0),
    ("FTP", "Fatehpur", 943, "minor", 1.2),
    ("CNB", "Kanpur Central", 1019, "major", 15.0),
    ("ETW", "Etawah Jn", 1157, "minor", 2.8),
    ("SKB", "Shikohabad Jn", 1199, "minor", 1.0),
    ("TDL", "Tundla Jn", 1224, "minor", 1.6),
    ("ALJN", "Aligarh Jn", 1302, "major", 6.0),
    ("KRJ", "Khurja Jn", 1342, "minor", 0.8),
    ("GZB", "Ghaziabad", 1427, "major", 8.0),
    ("NDLS", "New Delhi", 1450, "major", 25.0),
]

FOG_BELT_START_KM = 674  # DDU onwards; crude, but the Indo-Gangetic plain is where fog hits


@dataclass
class Corridor:
    stations: list[Station]
    headway_min: float = 6.0  # minimum time between two trains entering a block section
    _index: dict = field(init=False, repr=False)

    def __post_init__(self):
        kms = [s.km for s in self.stations]
        if any(b <= a for a, b in zip(kms, kms[1:])):
            raise ValueError("station chainages must be strictly increasing")
        self._index = {s.code: i for i, s in enumerate(self.stations)}

    @property
    def n(self) -> int:
        return len(self.stations)

    def index(self, code: str) -> int:
        return self._index[code]

    def seg_km(self, k: int) -> float:
        """Length of the section between station k and k+1."""
        return self.stations[k + 1].km - self.stations[k].km

    def codes(self) -> list[str]:
        return [s.code for s in self.stations]


def grand_chord(headway_min: float = 6.0) -> Corridor:
    stations = [
        Station(c, nm, float(km), kind, w, north=km >= FOG_BELT_START_KM)
        for c, nm, km, kind, w in _GRAND_CHORD
    ]
    return Corridor(stations, headway_min=headway_min)
