"""Module placement on the dimensioned roof for a south-facing and an east-west arrangement."""
from __future__ import annotations
import numpy as np

def noon_gap(cfg: dict) -> float:
    """Clear gap (m) between rows so the row in front casts no shadow at solar noon on 21 December."""
    m, t = cfg["module"]["width_m"], np.radians(cfg["array"]["tilt_deg"])
    elevation = np.radians(90 - cfg["site"]["latitude"] - 23.44)
    return float(m * np.sin(t) / np.tan(elevation))

def _blocked(cfg: dict, x: float, y: float, w: float, d: float) -> bool:
    r = cfg["roof"]; c = r["obstruction_clearance_m"]
    for y0, y1 in r["corridors_ew_m"]:
        if y < y1 and y + d > y0: return True
    for x0, x1 in r["corridors_ns_m"]:
        if x < x1 and x + w > x0: return True
    return any(x < ox + ow + c and x + w > ox - c and y < oy + od + c and y + d > oy - c
               for _, ox, oy, ow, od in r["obstructions"])

def place(cfg: dict, kind: str) -> list[tuple[float, float, float, float, str]]:
    """Return every feasible module as (x, y, plan width, plan depth, facing). Greedy grid, not an optimiser."""
    r, m, a = cfg["roof"], cfg["module"], cfg["array"]
    s, W, D = r["edge_setback_m"], r["width_ew_m"], r["depth_ns_m"]
    plan = m["width_m"] * np.cos(np.radians(a["tilt_deg"]))
    L = m["length_m"] + 0.02
    out = []
    if kind == "south":
        y = s
        while y + plan <= D - s:
            x = s
            while x + L <= W - s:
                if _blocked(cfg, x, y, L, plan): x += 0.1; continue
                out.append((x, y, L, plan, "S")); x += L
            y += plan + noon_gap(cfg)
    elif kind == "east_west":
        g = 2 * plan + a["ew_ridge_gap_m"]; x = s
        while x + g <= W - s:
            if any(x < x1 and x + g > x0 for x0, x1 in r["corridors_ns_m"]): x += 0.1; continue
            y = s
            while y + L <= D - s:
                if _blocked(cfg, x, y, g, L): y += 0.1; continue
                out += [(x, y, plan, L, "W"), (x + plan + a["ew_ridge_gap_m"], y, plan, L, "E")]; y += L
            x += g + a["ew_valley_gap_m"]
    else:
        raise ValueError(f"unknown layout kind {kind!r}")
    return out
