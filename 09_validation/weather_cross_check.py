"""Weather plausibility: energy of a simple 35 degree south-facing system under each weather source, against a published PVGIS result.

This is a comparison, not a pass or fail test: the PVGIS figure comes from a secondary page and covers 2005 to 2023.
The test system copies the PVGIS settings: 1 kWp crystalline silicon, 14 % system loss, free-standing mounting, no roof or row shading.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pvlib

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "06_source_code"))
from pvdesign import weather
from pvdesign.config import load_config
PVGIS = 970.0        # kWh/kWp, S23: PVGIS 5.3, SARAH3, Nottingham, 35 degrees south, 14 % loss

def test_system(cfg: dict, wx) -> float:
    sp = weather.solar_position(cfg, wx.index); p = pvlib.irradiance.get_total_irradiance(35, 180, sp["apparent_zenith"], sp["azimuth"], wx["dni"], wx["ghi"], wx["dhi"], dni_extra=pvlib.irradiance.get_extra_radiation(wx.index), model="haydavies", albedo=0.2).fillna(0)
    eff = p["poa_direct"] * pvlib.iam.physical(pvlib.irradiance.aoi(35, 180, sp["apparent_zenith"], sp["azimuth"])) + p["poa_diffuse"] * 0.95; tc = wx["t_air"] + 0.9 * eff / (25 + 6.84 * 3)      # 3 m/s wind assumed
    return float((eff / 1000 * (1 - 0.004 * (tc - 25)) * 0.86).sum())

def main() -> dict:
    cfg = load_config(); out = {"pvgis_published_kwh_per_kwp": PVGIS, "cibse_table_kwh_per_kwp": cfg["weather"]["published_test_system_kwh_per_kwp"]}
    if cfg["weather"]["source"] == "cams": out["cams_mean_kwh_per_kwp"] = float(np.mean([test_system(cfg, d) for d in weather.load_cams_years(cfg).values()]))
    (ROOT / "09_validation/weather_cross_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8"); return out

if __name__ == "__main__":
    for k, v in main().items(): print(f"{k:<32}{v:8.0f}  {v / PVGIS - 1:+.1%} against PVGIS")
