"""Beam shading from rooftop plant: a ray from each module centre to the sun is tested against each box-shaped obstruction."""
from __future__ import annotations
import numpy as np
import pandas as pd
from .weather import solar_position

def boxes(cfg: dict) -> np.ndarray:
    r = cfg["roof"]
    return np.array([(x, x + w, y, y + d, r["obstruction_height_m"][n]) for n, x, y, w, d in r["obstructions"]])

def shaded(cfg: dict, xy: np.ndarray, el: np.ndarray, az: np.ndarray) -> np.ndarray:
    """Boolean matrix (sun positions x modules): True where any obstruction blocks the beam at the module centre."""
    e, a = np.radians(el), np.radians(az); dx, dy, dz = np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)
    out = np.zeros((len(el), len(xy)), bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        for x0, x1, y0, y1, h in boxes(cfg):
            tz = (h - cfg["roof"]["module_centre_height_m"]) / dz                    # distance at which the ray clears the box top
            if h <= cfg["roof"]["module_centre_height_m"]: continue
            ax, bx = (x0 - xy[:, 0]) / dx[:, None], (x1 - xy[:, 0]) / dx[:, None]
            ay, by = (y0 - xy[:, 1]) / dy[:, None], (y1 - xy[:, 1]) / dy[:, None]
            enter = np.maximum(np.minimum(ax, bx), np.minimum(ay, by)); leave = np.minimum(np.maximum(ax, bx), np.maximum(ay, by))
            out |= (np.maximum(enter, 0) < np.minimum(leave, tz[:, None]))
    return out

def centres(mods: list[tuple]) -> np.ndarray:
    return np.array([(x + w / 2, y + d / 2) for x, y, w, d, *_ in mods])

def annual_loss(cfg: dict, wx: pd.DataFrame, mods: list[tuple]) -> np.ndarray:
    """Share of annual horizontal beam energy each module position loses to obstructions; used to rank positions."""
    sp = solar_position(cfg, wx.index); k = (sp["apparent_elevation"] > 1).to_numpy() & (wx["dni"] > 0).to_numpy()
    el, az = sp["apparent_elevation"].to_numpy()[k], sp["azimuth"].to_numpy()[k]; w = wx["dni"].to_numpy()[k] * np.sin(np.radians(el))
    return (shaded(cfg, centres(mods), el, az) * w[:, None]).sum(0) / w.sum()

def hourly_fraction(cfg: dict, wx: pd.DataFrame, mods: list[tuple], string_of: np.ndarray | None = None) -> np.ndarray:
    """Hourly share of modules without beam. With string_of, a string counts as fully shaded when any of its modules is (upper bound)."""
    sp = solar_position(cfg, wx.index); k = (sp["apparent_elevation"] > 1).to_numpy()
    s = shaded(cfg, centres(mods), sp["apparent_elevation"].to_numpy()[k], sp["azimuth"].to_numpy()[k])
    if string_of is not None: s = np.stack([s[:, string_of == q].any(1) for q in np.unique(string_of)], 1)
    f = np.zeros(len(wx)); f[k] = s.mean(1)
    return f
