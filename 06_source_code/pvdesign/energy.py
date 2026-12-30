"""Hourly chain: irradiance -> plane of array -> shading -> DC -> inverter -> LV panel -> site balance."""
from __future__ import annotations
import numpy as np
import pandas as pd
import pvlib
from . import electrical, layout, shading
from .weather import solar_position

AZIMUTH = {"S": 180.0, "E": 90.0, "W": 270.0}

def obstacle_distance(cfg: dict, facing: str) -> float:
    """Plan distance from a module's lower edge to the top edge of the obstruction it faces."""
    if facing == "S": return layout.noon_gap(cfg)
    return cfg["array"]["ew_valley_gap_m"] + cfg["module"]["width_m"] * np.cos(np.radians(cfg["array"]["tilt_deg"]))

def beam_shaded_fraction(L: float, tilt: float, D: float, sun_el: np.ndarray, sun_az: np.ndarray, az: float) -> np.ndarray:
    """2-D shaded share of slope length L behind an equal-height edge at distance D (infinite rows)."""
    b = np.radians(tilt); c = np.cos(np.radians(sun_az - az)); el = np.radians(sun_el)
    with np.errstate(divide="ignore", invalid="ignore"):
        ta = np.where((c > 1e-6) & (el > 0), np.tan(el) / c, np.inf)
        s = (L * np.sin(b) - D * ta) / (np.sin(b) + np.cos(b) * ta)
    return np.clip(np.nan_to_num(s, nan=0.0) / L, 0, 1)

def sky_masking(L: float, tilt: float, D: float) -> float:
    """Mean loss of isotropic sky diffuse from the facing row, averaged along the slope."""
    b = np.radians(tilt); s = (np.arange(200) + 0.5) / 200 * L
    psi = np.arctan2((L - s) * np.sin(b), D + s * np.cos(b))
    return float(((1 - np.cos(psi)) / 2).mean())

def plane_irradiance(cfg: dict, wx: pd.DataFrame, facing: str, plant_shade: np.ndarray | float = 0.0) -> pd.DataFrame:
    tilt, az = cfg["array"]["tilt_deg"], AZIMUTH[facing]; sp = solar_position(cfg, wx.index)
    p = pvlib.irradiance.get_total_irradiance(tilt, az, sp["apparent_zenith"], sp["azimuth"], wx["dni"], wx["ghi"], wx["dhi"],
        dni_extra=pvlib.irradiance.get_extra_radiation(wx.index), model="haydavies", albedo=cfg["site"]["albedo"]).fillna(0)
    L, D = cfg["module"]["width_m"], obstacle_distance(cfg, facing)
    fs = beam_shaded_fraction(L, tilt, D, sp["apparent_elevation"].to_numpy(), sp["azimuth"].to_numpy(), az)
    aoi = pvlib.irradiance.aoi(tilt, az, sp["apparent_zenith"], sp["azimuth"])
    iam = pvlib.iam.physical(aoi)
    beam = p["poa_direct"] * (1 - fs) * (1 - plant_shade)            # plant_shade: hourly share of modules behind rooftop plant
    diffuse = p["poa_sky_diffuse"] * (1 - sky_masking(L, tilt, D)) + p["poa_ground_diffuse"]
    return pd.DataFrame({"poa": p["poa_global"], "poa_row": p["poa_direct"] * (1 - fs) + diffuse, "poa_shaded": beam + diffuse, "poa_eff": beam * iam + diffuse * 0.95})

WALK = ["nominal_poa", "after_row_shading", "after_plant_shading", "after_iam", "after_temperature", "after_soiling_lid_mismatch"]

def generation(cfg: dict, wx: pd.DataFrame, strings: list, n_inv: int, plant_shade: dict[str, np.ndarray] | None = None) -> tuple[pd.DataFrame, dict]:
    """Hourly AC at the LV panel (kW) and the annual loss walk (MWh). Cable losses use every scheduled string and feeder length."""
    if len(strings) > n_inv * cfg["inverter"]["n_mppt"] * cfg["inverter"]["strings_per_mppt_max"]:
        raise electrical.DesignError("more strings than inverter inputs")
    m, lo = cfg["module"], cfg["losses"]; walk = dict.fromkeys(WALK, 0.0); r = electrical.resistance_ohm_per_m(cfg, cfg["cables"]["dc_string_mm2"])
    dc = np.zeros(len(wx)); cable = np.zeros(len(wx))
    for f in sorted({s.facing for s in strings}):
        mine = [s for s in strings if s.facing == f]
        sh = shading.hourly_fraction(cfg, wx, [q for s in mine for q in s.mods]) if plant_shade is None else plant_shade[f]
        pi = plane_irradiance(cfg, wx, f, sh); kw = sum(len(s.mods) for s in mine) * m["pmax_w"] / 1000
        tc = pvlib.temperature.pvsyst_cell(pi["poa_eff"], wx["t_air"], 0, u_c=lo["u_c_w_m2k"], u_v=0)
        p = kw * pi["poa_eff"] / 1000 * (1 + m["gamma_pmax_per_k"] * (tc - 25))
        q = p * (1 - lo["soiling"]) * (1 - lo["lid"]) * (1 - lo["mismatch"])
        for name, v in zip(WALK, (kw * pi["poa"] / 1000, kw * pi["poa_row"] / 1000, kw * pi["poa_shaded"] / 1000, kw * pi["poa_eff"] / 1000, p, q)): walk[name] += float(v.sum()) / 1000
        dc += q.to_numpy(); cable += (m["imp_a"] * pi["poa_eff"].to_numpy() / 1000) ** 2 * r * 2 * sum(s.length_m for s in mine) / 1000
    dc_in = dc - cable; unclipped = dc_in * cfg["inverter"]["eta_euro"]; ac = np.minimum(unclipped, n_inv * cfg["inverter"]["p_ac_nom_w"] / 1000)
    L = electrical.feeder_lengths(cfg, n_inv); f = electrical.select_ac_feeder(cfg, max(L)); i = ac * 1000 / n_inv / (np.sqrt(3) * cfg["inverter"]["v_ac_v"])
    panel = ac - 3 * i**2 * f["r_ohm_per_m"] * sum(L) / 1000
    walk |= dict(after_dc_cable=dc_in.sum() / 1000, after_inverter_efficiency=unclipped.sum() / 1000, after_clipping=ac.sum() / 1000, at_lv_panel=panel.sum() / 1000)
    return pd.DataFrame({"pv_kw": panel, "ac_unclipped_kw": unclipped}, index=wx.index), {k: float(v) for k, v in walk.items()}

def load_profile(cfg: dict, idx: pd.DatetimeIndex) -> pd.Series:
    """Synthetic two-shift demand (kW) on local clock time, so BST is respected."""
    L = cfg["load"]; rng = np.random.default_rng(cfg["meta"]["seed"] + 1); t = idx.tz_convert(cfg["site"]["local_tz"])
    shift = ((t.hour >= 6) & (t.hour < 22)).astype(float) * np.where((t.hour >= 8) & (t.hour < 17), 1.0, 0.8)
    day = np.select([t.dayofweek < 5, t.dayofweek == 5], [1.0, L["saturday_fraction"]], 0.0)
    shut = ((t.month == 8) & (t.day <= 14)) | ((t.month == 12) & (t.day >= 24)) | ((t.month == 1) & (t.day == 1))
    kw = L["base_kw"] + L["shift_kw"] * shift * day * np.where(shut, 0.1, 1.0)
    return pd.Series(kw * np.clip(1 + L["noise_sigma"] * rng.standard_normal(len(idx)), 0.8, 1.2), index=idx, name="load_kw")

def demand_summary(load: pd.Series, tz: str) -> dict:
    """Demand by day type, shift and season, in local time, reconciled to the hourly series."""
    t = load.index.tz_convert(tz); shut = ((t.month == 8) & (t.day <= 14)) | ((t.month == 12) & (t.day >= 24)) | ((t.month == 1) & (t.day == 1))
    day = np.select([shut, t.dayofweek < 5, t.dayofweek == 5], ["shutdown", "weekday", "saturday"], "sunday")
    shift = np.select([(t.hour >= 8) & (t.hour < 17), (t.hour >= 6) & (t.hour < 22)], ["core 08-17", "outer shift 06-08, 17-22"], "night 22-06")
    season = np.select([np.isin(t.month, (12, 1, 2)), np.isin(t.month, (3, 4, 5)), np.isin(t.month, (6, 7, 8))], ["winter", "spring", "summer"], "autumn")
    block = lambda k: {a: dict(hours=int(len(g)), mwh=float(g.sum() / 1000), mean_kw=float(g.mean())) for a, g in load.groupby(k)}
    return dict(annual_mwh=float(load.sum() / 1000), peak_kw=float(load.max()), min_kw=float(load.min()), load_factor=float(load.mean() / load.max()),
                by_day_type=block(day), by_shift=block(shift), by_season=block(season))

def site_balance(pv: pd.Series, load: pd.Series, export_cap_kw: float | None = None) -> dict:
    """Available = self-used + exported + curtailed. The export cap acts on the hourly mean."""
    used = np.minimum(pv, load); spare = pv - used; exp = spare if export_cap_kw is None else np.minimum(spare, export_cap_kw); s = lambda x: float(x.sum()) / 1000; gen = s(used) + s(exp)
    return dict(available_mwh=s(pv), generation_mwh=gen, demand_mwh=s(load), self_used_mwh=s(used), export_mwh=s(exp), curtailed_mwh=s(spare - exp), import_mwh=s(load - used),
                self_consumption=s(used) / gen, self_sufficiency=s(used) / s(load), peak_export_kw=float(exp.max()))
