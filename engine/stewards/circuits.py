"""Circuit outlines (bacinger/f1-circuits, MIT) -> normalised SVG paths with estimated corner positions.

Turn positions are estimated: the outline is resampled every 10 m, the sharpest bends are found by turning angle, and
the N sharpest (N = the circuit's official turn count) are numbered in driving order from the start line.

  python -m stewards.circuits     # data/circuits/*.geojson -> web/public/data/circuits.json
"""

from __future__ import annotations

import json
import math

import numpy as np

from .fetch import DATA
from .model import WEB

# event name -> (outline id, official turn count, outline runs against race direction)
EVENTS = {
    "Abu Dhabi Grand Prix": ("ae-2009", 16), "Australian Grand Prix": ("au-1953", 14), "Austrian Grand Prix": ("at-1969", 10),
    "Styrian Grand Prix": ("at-1969", 10), "Azerbaijan Grand Prix": ("az-2016", 20), "Bahrain Grand Prix": ("bh-2002", 15),
    "Sakhir Grand Prix": ("bh-2002", 15), "Belgian Grand Prix": ("be-1925", 19), "Brazilian Grand Prix": ("br-1940", 15),
    "São Paulo Grand Prix": ("br-1940", 15), "British Grand Prix": ("gb-1948", 18), "Formula 1 70th Anniversary Grand Prix": ("gb-1948", 18),
    "Canadian Grand Prix": ("ca-1978", 14), "Chinese Grand Prix": ("cn-2004", 16), "Dutch Grand Prix": ("nl-1948", 14),
    "Eifel Grand Prix": ("de-1927", 15), "Emilia Romagna Grand Prix": ("it-1953", 19), "French Grand Prix": ("fr-1969", 15),
    "German Grand Prix": ("de-1932", 17), "Hungarian Grand Prix": ("hu-1986", 14), "Italian Grand Prix": ("it-1922", 11),
    "Japanese Grand Prix": ("jp-1962", 18), "Grand Prix of Japan": ("jp-1962", 18), "Las Vegas Grand Prix": ("us-2023", 17),
    "Mexican Grand Prix": ("mx-1962", 17), "Mexico City Grand Prix": ("mx-1962", 17), "Miami Grand Prix": ("us-2022", 19),
    "Monaco Grand Prix": ("mc-1929", 19), "Portuguese Grand Prix": ("pt-2008", 15), "Qatar Grand Prix": ("qa-2004", 16),
    "Russian Grand Prix": ("ru-2014", 18), "Saudi Arabian Grand Prix": ("sa-2021", 27), "Singapore Grand Prix": ("sg-2008", 19),
    "Spanish Grand Prix": ("es-1991", 14), "Barcelona-Catalunya Grand Prix": ("es-1991", 14), "Tuscan Grand Prix": ("it-1914", 15),
    "Turkish Grand Prix": ("tr-2005", 14), "United States Grand Prix": ("us-2012", 20),
}
OVERRIDE = {(2026, "Spanish Grand Prix"): ("es-2026", 22)}  # Madrid from 2026
REVERSED: set[str] = set()  # outlines drawn against the race direction; filled after a visual check


def circuit_for(season: int, event: str) -> tuple[str, int] | None:
    return OVERRIDE.get((season, event)) or EVENTS.get(event)


def outline(cid: str) -> np.ndarray:
    coords = json.loads((DATA / "circuits" / f"{cid}.geojson").read_text())["features"][0]["geometry"]["coordinates"]
    lon, lat = np.array(coords).T
    x = (lon - lon.mean()) * 111_320 * math.cos(math.radians(lat.mean()))
    y = (lat - lat.mean()) * 110_540
    pts = np.stack([x, y], 1)
    if cid in REVERSED:
        pts = pts[::-1]
    return pts


def resample(pts: np.ndarray, step: float = 10.0) -> np.ndarray:
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    d = np.concatenate([[0], np.cumsum(seg)])
    s = np.arange(0, d[-1], step)
    return np.stack([np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])], 1)


def corners(pts: np.ndarray, n: int, window: int = 6, min_gap: int = 9) -> list[int]:
    """Indices of the n sharpest bends, in driving order. Turning angle is measured over +-window samples (60 m)."""
    m = len(pts)
    a = pts[(np.arange(m) - window) % m]
    b = pts[(np.arange(m) + window) % m]
    v1, v2 = pts - a, b - pts
    ang = np.abs(np.arctan2(v1[:, 0] * v2[:, 1] - v1[:, 1] * v2[:, 0], (v1 * v2).sum(1)))
    picked: list[int] = []
    for i in np.argsort(-ang):
        if all(min((i - j) % m, (j - i) % m) >= min_gap for j in picked):
            picked.append(int(i))
        if len(picked) == n:
            break
    return sorted(picked)


def build() -> dict:
    out = {}
    for cid, n in {v for v in list(EVENTS.values()) + list(OVERRIDE.values())}:
        pts = resample(outline(cid))
        idx = corners(pts, n)
        span = (pts.max(0) - pts.min(0)).max()
        norm = (pts - pts.min(0)) / span * 1000  # 0..1000 box, y flipped for SVG
        norm[:, 1] = (pts.max(0)[1] - pts.min(0)[1]) / span * 1000 - norm[:, 1]
        step = max(1, len(norm) // 400)
        path = "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in norm[::step]) + "Z"
        out[cid] = {"path": path, "w": round(float(norm[:, 0].max())), "h": round(float(norm[:, 1].max())),
                    "start": [round(float(norm[0, 0])), round(float(norm[0, 1]))],
                    "turns": {str(t + 1): [round(float(norm[i, 0])), round(float(norm[i, 1]))] for t, i in enumerate(idx)}}
    return out


def main() -> None:
    WEB.mkdir(parents=True, exist_ok=True)
    data = build()
    (WEB / "circuits.json").write_text(json.dumps({"events": {k: v[0] for k, v in EVENTS.items()},
                                                    "overrides": {f"{s}|{e}": v[0] for (s, e), v in OVERRIDE.items()},
                                                    "circuits": data}))
    print(f"{len(data)} circuits")


if __name__ == "__main__":
    main()
