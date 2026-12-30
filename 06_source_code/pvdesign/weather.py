"""Weather files, and a synthetic fallback year whose monthly irradiation equals 02_input_data/irradiation_reference.csv (CAMS ten-year means).

Stamps are UTC hour starts; sun position is evaluated at mid-hour; power values are hourly means (W = Wh/h).
"""
from __future__ import annotations
import gzip
import io
import numpy as np
import pandas as pd
import pvlib
from scipy.optimize import brentq
from scipy.stats import norm
from .config import ROOT

# ASSUMED monthly mean air temperature, degC. January 4.2 and July 17.0 agree with the published 1991-2020 Nottingham means (S07).
T_MEAN = [4.2, 4.4, 6.4, 8.8, 11.9, 14.8, 17.0, 16.7, 14.1, 10.6, 7.0, 4.6]

def reference() -> pd.DataFrame:
    return pd.read_csv(ROOT / "02_input_data/irradiation_reference.csv", index_col="month")

def solar_position(cfg: dict, idx: pd.DatetimeIndex) -> pd.DataFrame:
    s = cfg["site"]
    sp = pvlib.solarposition.get_solarposition(idx + pd.Timedelta(minutes=cfg["weather"]["sun_offset_min"]), s["latitude"], s["longitude"], s["altitude_m"])
    sp.index = idx
    return sp

def calibrate_diffuse(ghi: np.ndarray, dhi: np.ndarray, zenith: np.ndarray, month: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Scale the hourly beam share month by month so beam and diffuse totals both match the reference table.

    Beam is only allowed above 3 degrees of sun elevation; ghi = dhi + dni cos(z) holds in every hour.
    """
    cz = np.cos(np.radians(zenith)); up = zenith < 87; ref = reference()
    beam = np.where(up, np.clip(ghi - dhi, 0, None), 0.0)
    for m in range(1, 13):
        k = month == m; target = ref.loc[m, "beam_h_wh_m2_day"] * k.sum() / 24
        cap = np.where(up[k], np.minimum(0.95 * ghi[k], 950 * cz[k]), 0.0)     # keep some diffuse and a credible beam
        f = lambda a: np.minimum(beam[k] * a, cap).sum() - target
        beam[k] = np.minimum(beam[k] * brentq(f, 0.1, 20), cap)
    return ghi - beam, np.where(up, beam / np.maximum(cz, 1e-3), 0.0)

def _checked(out: pd.DataFrame, label: str) -> pd.DataFrame:
    if len(out) != 8760 or out.isna().any().any() or (out[["ghi", "dhi", "dni"]] < 0).any().any():
        raise ValueError(f"{label}: expected 8,760 complete, non-negative hours, got {len(out)}")
    return out

def load_cams_years(cfg: dict) -> dict[int, pd.DataFrame]:
    """Every complete calendar year in a CAMS radiation file (hourly, universal time), placed on the study calendar.

    CAMS holds no air temperature, so the assumed monthly temperatures of the synthetic year are kept.
    """
    path = ROOT / cfg["weather"]["file"]; d, meta = pvlib.iotools.read_cams(io.StringIO(gzip.decompress(path.read_bytes()).decode("utf-8")) if path.suffix == ".gz" else path)
    if meta["time_step"] != "1h": raise ValueError(f"{path.name}: time step is {meta['time_step']}, download 1 hour")
    s = cfg["site"]
    if abs(meta["latitude"] - s["latitude"]) > 0.05 or abs(meta["longitude"] - s["longitude"]) > 0.05: raise ValueError(f"{path.name}: file is for {meta['latitude']}, {meta['longitude']}, not the study site")
    if not {"ghi", "dhi", "dni"} <= set(d): raise ValueError(f"{path.name}: all-sky radiation columns missing; choose 'observed cloud', not 'clear'")
    d = d[~((d.index.month == 2) & (d.index.day == 29))]; idx = pd.date_range(f"{s['year']}-01-01", f"{s['year']}-12-31 23:00", freq="h", tz="UTC"); t_air = make_weather(cfg)["t_air"].to_numpy(); out = {}
    for y, g in d.groupby(d.index.year):
        if len(g) != 8760 or g[["ghi", "dhi", "dni"]].isna().any().any(): continue
        out[int(y)] = _checked(g[["ghi", "dhi", "dni"]].set_axis(idx).assign(t_air=t_air), f"{path.name} {y}")
    if not out: raise ValueError(f"{path.name}: no complete calendar year (8,760 hours without gaps)")
    return out

def representative_year(years: dict[int, pd.DataFrame]) -> int:
    """The real year whose horizontal irradiation is nearest the mean of all years."""
    tot = {y: d["ghi"].sum() for y, d in years.items()}; mean = np.mean(list(tot.values())); return min(tot, key=lambda y: abs(tot[y] - mean))

def load_weather(cfg: dict) -> pd.DataFrame:
    """Weather named in the configuration: the synthetic year, a CAMS or PVGIS hourly CSV, or an EPW file. Columns ghi, dhi, dni, t_air."""
    w = cfg["weather"]
    if w["source"] == "synthetic": return make_weather(cfg)
    if not w["file"]: raise ValueError("weather.file must be set when weather.source is not synthetic")
    path = ROOT / w["file"]
    if w["source"] == "cams":
        years = load_cams_years(cfg); y = w["file_year"] or representative_year(years)
        if y not in years: raise ValueError(f"{path.name}: year {y} is missing or incomplete")
        if w["file_year"]: return years[y]
        k = np.mean([d["ghi"].sum() for d in years.values()]) / years[y]["ghi"].sum()              # usually within 1 % of one
        return years[y].assign(**{c: years[y][c] * k for c in ("ghi", "dhi", "dni")})
    if w["source"] == "epw":
        d, _ = pvlib.iotools.read_epw(path, coerce_year=cfg["site"]["year"])
        out = d[["ghi", "dhi", "dni"]].assign(t_air=d["temp_air"]); out.index = out.index.tz_convert("UTC")
        y = cfg["site"]["year"]; out.index = [t.replace(year=y) for t in out.index]; out = out.sort_index()
    elif w["source"] == "pvgis_hourly":
        d, *_ = pvlib.iotools.read_pvgis_hourly(path, pvgis_format="csv")
        if w["file_year"]: d = d[d.index.year == w["file_year"]]
        if abs(float(d["poa_ground_diffuse"].sum())) > 0: raise ValueError("PVGIS file must be exported for a horizontal plane (slope 0) with radiation components")
        d = d[~((d.index.month == 2) & (d.index.day == 29))]; d.index = d.index.floor("h")
        cz = np.cos(np.radians(solar_position(cfg, d.index)["apparent_zenith"].to_numpy()))
        beam = d["poa_direct"].to_numpy()
        out = pd.DataFrame({"ghi": beam + d["poa_sky_diffuse"].to_numpy(), "dhi": d["poa_sky_diffuse"].to_numpy(),
                            "dni": np.where(cz > 0.0523, beam / np.maximum(cz, 0.0523), 0.0), "t_air": d["temp_air"].to_numpy()}, index=d.index)
    else: raise ValueError(f"unknown weather source {w['source']!r}")
    return _checked(out, path.name)

def make_weather(cfg: dict) -> pd.DataFrame:
    y = cfg["site"]["year"]
    idx = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h", tz="UTC")
    rng = np.random.default_rng(cfg["meta"]["seed"])
    sp = solar_position(cfg, idx)
    clear = pvlib.clearsky.haurwitz(sp["apparent_zenith"])["ghi"].to_numpy()
    n_days = len(idx) // 24
    z = np.zeros(n_days); e = rng.standard_normal(n_days); z[0] = e[0]
    for d in range(1, n_days):                       # AR(1) day-to-day persistence, ASSUMED 0.35
        z[d] = 0.35 * z[d - 1] + np.sqrt(1 - 0.35**2) * e[d]
    u = np.repeat(norm.cdf(z), 24)
    hourly = np.clip(1 + 0.18 * rng.standard_normal(len(idx)), 0.4, 1.6)
    month = idx.month.to_numpy(); ghi = np.zeros(len(idx)); ref = reference()
    for m in range(1, 13):                           # one shape exponent per month, solved to hit the target exactly
        k = month == m
        target = ref.loc[m, "total_h_wh_m2_day"] * k.sum() / 24
        f = lambda p: clear[k] * np.clip((0.12 + 0.93 * u[k] ** p) * hourly[k], 0.05, 1.05)
        p = brentq(lambda p: f(p).sum() - target, 0.02, 20)
        ghi[k] = f(p)
    erbs = pvlib.irradiance.erbs(ghi, sp["zenith"], idx)
    dhi, dni = np.asarray(erbs["dhi"]), np.asarray(erbs["dni"])
    if cfg["weather"]["calibrate_diffuse"]: dhi, dni = calibrate_diffuse(ghi, dhi, sp["apparent_zenith"].to_numpy(), month)
    hour = idx.hour.to_numpy() + 0.5
    noise = np.repeat(np.convolve(rng.standard_normal(n_days + 4), np.ones(5) / 5, "valid"), 24)
    t_air = np.array(T_MEAN)[month - 1] + 3.5 * np.cos(2 * np.pi * (hour - 14.5) / 24) + 4.0 * noise
    return pd.DataFrame({"ghi": ghi, "dhi": dhi, "dni": dni, "t_air": t_air}, index=idx)
