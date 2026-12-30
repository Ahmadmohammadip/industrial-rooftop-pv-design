"""P50 and P90 annual energy from independent, normally distributed components (root sum of squares)."""
from __future__ import annotations
import math
import numpy as np
from scipy.stats import norm

Z90 = float(norm.ppf(0.90))

def exceedance(cfg: dict, p50_mwh: float, yearly_mwh: dict[int, float] | None = None) -> dict:
    """P90 for any single year and for the average over the study horizon. The horizon average shrinks only the weather term."""
    u = cfg["uncertainty"]; years = sorted(yearly_mwh or {}); measured = len(years) >= 5; n = cfg["finance"]["horizon_years"]
    iav = float(np.std([yearly_mwh[y] for y in years], ddof=1) / np.mean([yearly_mwh[y] for y in years])) if measured else u["interannual"]
    record = iav / math.sqrt(len(years)) if measured else 0.0          # the long-term mean itself is only known from a finite record
    fixed = math.sqrt(u["irradiation_data"]**2 + u["energy_model"]**2 + u["losses"]**2 + record**2); one, many = math.hypot(fixed, iav), math.hypot(fixed, iav / math.sqrt(n))
    return dict(p50_mwh=p50_mwh, sigma_single_year=one, sigma_horizon=many, p90_single_year_mwh=p50_mwh * (1 - Z90 * one), p90_horizon_mwh=p50_mwh * (1 - Z90 * many),
                interannual_sigma=iav, interannual_status="measured" if measured else "assumed", years=years, yearly_mwh=yearly_mwh or {})
