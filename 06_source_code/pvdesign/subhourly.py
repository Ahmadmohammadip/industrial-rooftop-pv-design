"""One-minute irradiance inside each hour, to estimate the clipping that hourly means hide.

Two-state model: each daylight minute is sunny or cloudy; the sunny share is solved so the hourly mean is preserved exactly.
Sunny minutes reach 105 % of clear sky, and 10 % of them reach 120 % to represent cloud enhancement. ASSUMED parameters, chosen to overstate clipping.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pvlib
from .weather import solar_position

SUNNY, ENHANCED, SHARE_ENHANCED, CLOUDY, MEAN_SPELL_MIN = 1.05, 1.20, 0.10, 0.30, 6.0
TOP = SUNNY * (1 - SHARE_ENHANCED) + ENHANCED * SHARE_ENHANCED

def clear_index(cfg: dict, wx: pd.DataFrame) -> np.ndarray:
    clear = pvlib.clearsky.haurwitz(solar_position(cfg, wx.index)["apparent_zenith"])["ghi"].to_numpy()
    return np.where(clear > 20, wx["ghi"].to_numpy() / np.maximum(clear, 1), 0.0)

def minute_factors(kc: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """(hours x 60) multipliers with mean exactly 1 in every hour.

    The number of sunny minutes is fixed by the hourly mean, and a persistent random series decides which minutes they are.
    Drawing the count at random and rescaling afterwards produced minutes brighter than any real sky; the independent check caught it.
    """
    n = len(kc); p = np.clip((kc - CLOUDY) / (TOP - CLOUDY), 0, 1) * 60; a = np.exp(-1 / MEAN_SPELL_MIN); z = np.empty((n, 60)); z[:, 0] = rng.standard_normal(n)
    for j in range(1, 60): z[:, j] = a * z[:, j - 1] + np.sqrt(1 - a * a) * rng.standard_normal(n)
    count = np.floor(p) + (rng.random(n) < p % 1)                    # whole minutes, unbiased on average
    sunny = z.argsort(1).argsort(1) >= 60 - count[:, None]
    level = np.where(sunny, np.where(rng.random(sunny.shape) < SHARE_ENHANCED, ENHANCED, SUNNY), CLOUDY)
    return level / level.mean(1, keepdims=True)

def clipping_mwh(cfg: dict, wx: pd.DataFrame, ac_unclipped_kw: np.ndarray, limits_kw: list[float], repeats: int = 5) -> dict[float, dict]:
    kc = clear_index(cfg, wx); use = (ac_unclipped_kw > 1) & (kc > 0); base = ac_unclipped_kw[use]; runs = {l: [] for l in limits_kw}
    for k in range(repeats):
        p = base[:, None] * minute_factors(kc[use], np.random.default_rng(cfg["meta"]["seed"] + 100 + k))
        for l in limits_kw: runs[l].append(float(np.maximum(p - l, 0).mean(1).sum() / 1000))
    return {l: dict(mean_mwh=float(np.mean(v)), min_mwh=min(v), max_mwh=max(v), hourly_method_mwh=float(np.maximum(base - l, 0).sum() / 1000)) for l, v in runs.items()}
