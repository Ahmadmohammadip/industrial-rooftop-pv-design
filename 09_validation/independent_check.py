"""Independent check of P01. Uses only numpy, csv, json and yaml: no pvlib and nothing imported from pvdesign.

Tolerances were fixed before the first comparison:
  electrical quantities and money 0.1 % | plane-of-array energy 2 % | whole loss chain to the LV panel 2 % (different sun position, reflection and shading code)
  energy closure 0.001 MWh | tilted irradiation against the published table 3 % annual | plant shading 0.3 percentage points of beam hours
  sub-hourly clipping against a closed-form expectation: 25 % or 0.5 MWh (random series against its expected value)
"""
from __future__ import annotations
import csv, gzip, json, math
from pathlib import Path
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "07_results"
cfg = yaml.safe_load((ROOT / "01_design_basis/config.yaml").read_text(encoding="utf-8")); res = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
read = lambda p: list(csv.DictReader(p.open(encoding="utf-8")))
rows = read(OUT / "hourly.csv"); col = lambda k, r=rows: np.array([float(q[k]) for q in r])
ghi, dhi, dni, tair, load = (col(k) for k in ("ghi", "dhi", "dni", "t_air", "load_kw"))

# --- solar geometry from the Spencer (1971) series
h = np.arange(8760); doy = h // 24 + 1; utc = h % 24 + cfg["weather"]["sun_offset_min"] / 60; B = 2 * np.pi * (doy - 1) / 365
eot = 229.18 * (0.000075 + 0.001868*np.cos(B) - 0.032077*np.sin(B) - 0.014615*np.cos(2*B) - 0.04089*np.sin(2*B))
dec = 0.006918 - 0.399912*np.cos(B) + 0.070257*np.sin(B) - 0.006758*np.cos(2*B) + 0.000907*np.sin(2*B) - 0.002697*np.cos(3*B) + 0.00148*np.sin(3*B)
I0 = 1366.1 * (1.00011 + 0.034221*np.cos(B) + 0.00128*np.sin(B) + 0.000719*np.cos(2*B) + 0.000077*np.sin(2*B))
lat = math.radians(cfg["site"]["latitude"]); w = np.radians(15 * (utc + cfg["site"]["longitude"] / 15 + eot / 60 - 12))
cz = np.sin(lat)*np.sin(dec) + np.cos(lat)*np.cos(dec)*np.cos(w)
sun = np.stack([-np.cos(dec)*np.sin(w), np.cos(lat)*np.sin(dec) - np.sin(lat)*np.cos(dec)*np.cos(w), cz])     # east, north, up

def plane(tilt: float, az: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Beam, diffuse (Hay-Davies) and cosine of incidence."""
    b, a = math.radians(tilt), math.radians(az); ci = np.clip(np.array([math.sin(b)*math.sin(a), math.sin(b)*math.cos(a), math.cos(b)]) @ sun, 0, None)
    Ai = dni / I0; Rb = ci / np.maximum(cz, 0.01745); circ = dhi*Ai*Rb
    return dni*ci, circ + dhi*(1-Ai)*(1+math.cos(b))/2 + ghi*cfg["site"]["albedo"]*(1-math.cos(b))/2, ci

def fresnel(ci: np.ndarray) -> np.ndarray:
    """Transmittance of a glass cover relative to normal incidence (n 1.526, K 4 1/m, 2 mm), written from Snell and Fresnel."""
    def tau(c):
        s1 = np.sqrt(1 - c**2); s2 = s1 / 1.526; c2 = np.sqrt(1 - s2**2); rs = ((c - 1.526*c2) / (c + 1.526*c2))**2; rp = ((1.526*c - c2) / (1.526*c + c2))**2
        return (1 - (rs + rp) / 2) * np.exp(-4 * 0.002 / c2)
    return np.where(ci > 1e-3, tau(np.clip(ci, 1e-3, 1)) / tau(np.array(1.0)), 0)

checks: list[dict] = []
def add(name, study, independent, tol, unit, absolute=False):
    d = study - independent if absolute or not independent else (study - independent) / independent
    checks.append(dict(check=name, study=float(study), independent=float(independent), unit=unit, deviation=float(d), tolerance=tol, absolute=bool(absolute or not independent), passed=bool(abs(d) <= tol)))

m, s, c, lo = cfg["module"], cfg["strings"], cfg["cables"], cfg["losses"]; N = s["modules_per_string"]
add("Cold string Voc, 17 modules at -17.8 degC", res["string"]["voc_cold_v"], 17*(49.90 + 0.137225*42.8), 1e-3, "V")
for q in res["string_length_study"]: add(f"Cold string Voc, {q['modules']} modules at -15 degC", q["voc_v"]["-15.0"], q["modules"]*(49.90 + 0.137225*40), 1e-3, "V")
add("Hot string Vmp", res["string"]["vmp_hot_v"], N*(41.96 - 0.137225*45), 1e-3, "V")
R95 = 0.0172414*1.10*1.2751/95; TX = 1.10*1600/(1.7320508*0.4*0.06)/1000
add("Transformer fault level at 400 V", res["configurations"]["south"]["fault"]["transformer_ka"], TX, 1e-3, "kA")

for kind, k in res["configurations"].items():
    n_inv = k["inverters"]; tray = 0.75 if kind == "east_west_full" else 0.77; Lf = k["ac_feeder_lengths_m"]
    add(f"AC feeder voltage drop, longest, {kind}", k["ac_feeder"]["dv_v"], 1.7320508*160.4*max(Lf)*R95, 1e-3, "V"); add(f"AC feeder derated rating, {kind}", k["ac_feeder"]["derated_a"], 304*0.91*tray, 1e-3, "A")
    add(f"Total fault level, {kind}", k["fault"]["total_ka"], TX + n_inv*1.1*160.4/1000, 1e-3, "kA"); add(f"Longest clearing time for 95 mm2, {kind}", k["fault"]["longest_clearing_time_s"], (143*95/((TX + n_inv*1.1*160.4/1000)*1000))**2, 1e-3, "s")
    sch = read(OUT / f"string_schedule_{kind}.csv"); mods = read(OUT / f"modules_{kind}.csv"); b = k["balance"]
    add(f"Schedule totals the installed modules, {kind}", len(mods), sum(int(q["modules"]) for q in sch), 0, "modules", True)
    use: dict = {}
    for q in sch: use.setdefault((q["inverter"], q["mppt"]), []).append(q["facing"])
    add(f"MPPTs with more than 2 strings or mixed facings, {kind}", sum(len(v) > 2 or len(set(v)) > 1 for v in use.values()), 0, 0, "MPPTs", True)
    nominal = panel_dc = cab = 0
    for face, az in (("S", 180), ("E", 90), ("W", 270)):
        L = [float(q["cable_one_way_m"]) for q in sch if q["facing"] == face]
        if not L: continue
        kw = len(L) * N * 0.55; beam, diff, ci = plane(10, az); nominal += kw * (beam + diff).sum() / 1e6
        # row shading by tracing: project the upper edge of the row in front onto the module plane
        t = math.radians(10); Lm = m["width_m"]; gap = Lm*math.sin(t)/math.tan(math.radians(90 - cfg["site"]["latitude"] - 23.44)) if face == "S" else cfg["array"]["ew_valley_gap_m"] + Lm*math.cos(t)
        a = math.radians(az); toward = sun[0]*math.sin(a) + sun[1]*math.cos(a); pos = (np.arange(400) + 0.5)/400*Lm
        blocked = np.zeros(8760); hi = Lm*math.sin(t)
        for p in pos: reach = gap + p*math.cos(t); blocked += (toward > 1e-6) & (p*math.sin(t) + reach*cz/np.maximum(toward, 1e-6) < hi)
        psi = np.arctan2((Lm - pos)*math.sin(t), gap + pos*math.cos(t)); sky = ((1 - np.cos(psi))/2).mean()
        be = beam*(1 - blocked/400)*(1 - col(f"plant_shade_{kind}_{face}")); eff = be*fresnel(ci) + (diff*(1 - sky))*0.95
        tc = tair + eff*0.9*(1 - 0.1)/lo["u_c_w_m2k"]
        dc = kw*eff/1000*(1 - 0.0035*(tc - 25))*0.98*0.985*0.99; panel_dc = panel_dc + dc; cab = cab + (13.11*eff/1000)**2*0.0172414*1.1*1.2751/6*2*sum(L)/1000
    ac = np.minimum((panel_dc - cab)*0.984, n_inv*100); amp = ac*1000/n_inv/(1.7320508*400); net = ac - 3*amp**2*R95*sum(Lf)/1000
    add(f"Nominal plane-of-array energy, {kind}", k["loss_walk_mwh"]["nominal_poa"], nominal, 0.02, "MWh"); add(f"Whole loss chain to the LV panel, {kind}", k["loss_walk_mwh"]["at_lv_panel"], net.sum()/1000, 0.02, "MWh")
    pv = col(f"pv_{kind}_kw"); used = np.minimum(pv, load).sum()/1000
    add(f"Self-used energy from the hourly file, {kind}", b["self_used_mwh"], used, 1e-3, "MWh")
    add(f"Closure: available = self-use + export + curtailed, {kind}", b["self_used_mwh"] + b["export_mwh"] + b["curtailed_mwh"] - b["available_mwh"], 0, 1e-3, "MWh")
    add(f"Closure: demand = self-use + import, {kind}", b["self_used_mwh"] + b["import_mwh"] - b["demand_mwh"], 0, 1e-3, "MWh")
    cap = sum(float(q["amount_gbp"]) for q in read(OUT / f"boq_{kind}.csv")); add(f"Capital cost from the bill of quantities, {kind}", k["capex_gbp"], cap, 1e-3, "GBP")
    f = cfg["finance"]; hid = k["subhourly_factor"]
    for case, p in f["cases"].items():                       # closed-form annuities instead of a year-by-year table
        r, D = 1 + f["discount_rate"], 1 - f["degradation"]; geo = lambda g: sum((g/r)**y for y in range(25))/r
        v = 0.75*(hid*used*10*p["delivered_p_per_kwh"]*f["avoidable_share"]*geo(D*1.02) + hid*(pv.sum()/1000 - used)*10*p["export_p_per_kwh"]*geo(D) - k["dc_kwp"]*12*geo(1.025) - n_inv*4800*0.7/r**13) - cap*(1 - 0.25/r)
        add(f"Net present value, {kind}, {case} case", k["finance"][case]["npv_gbp"], v, 1e-3, "GBP")

# --- plant shading: march along each ray in 0.1 m steps for a sample of hours and modules, against the study's box test
pick = res["selected"]; mods = read(OUT / f"modules_{pick}.csv"); face0 = sorted({q["facing"] for q in mods})[0]; sel = [q for q in mods if q["facing"] == face0]
xy = np.array([(float(q["x"]) + float(q["width"])/2, float(q["y"]) + float(q["depth"])/2) for q in sel]); hours = np.flatnonzero(cz > math.sin(math.radians(3)))[::37]
got = col(f"plant_shade_{pick}_{face0}"); z0 = cfg["roof"]["module_centre_height_m"]; mine = []
for t in hours:
    hit = np.zeros(len(xy), bool); top = max(cfg["roof"]["obstruction_height_m"].values()); steps = np.arange(0, (top - z0)/cz[t], 0.1)
    P = xy[:, None, :] + steps[None, :, None]*sun[:2, t][None, None, :]; Z = z0 + steps*cz[t]
    for n, x, y, wd, dp in cfg["roof"]["obstructions"]: hit |= ((P[..., 0] > x) & (P[..., 0] < x + wd) & (P[..., 1] > y) & (P[..., 1] < y + dp) & (Z < cfg["roof"]["obstruction_height_m"][n])).any(1)
    mine.append(hit.mean())
add("Mean share of modules behind rooftop plant, sampled hours", got[hours].mean(), np.mean(mine), 0.003, "share", True)

# --- sub-hourly clipping: expected value of the two-state model without random numbers
clear = np.where(cz > 0, 1098*cz*np.exp(-0.057/np.maximum(cz, 1e-3)), 0); kc = np.where(clear > 20, ghi/np.maximum(clear, 1), 0); top = 1.05*0.9 + 1.20*0.1
p = np.clip((kc - 0.30)/(top - 0.30), 0, 1); mean = p*top + (1 - p)*0.30
for q, name in [(q, pick) for q in res["dcac_sweep"]] + [(q, "east_west_full") for q in res["full_roof_sweep"]]:
    lim = q["inverters"]*100; P = col(f"unclipped_{name}_kw")
    e = (p*(0.9*np.maximum(P*1.05/mean - lim, 0) + 0.1*np.maximum(P*1.20/mean - lim, 0)) + (1 - p)*np.maximum(P*0.30/mean - lim, 0)).sum()/1000
    add(f"Sub-hourly clipping, {q['inverters']} inverters" + (", full roof" if name != pick else ""), q["subhourly_clipping_mwh"], e, max(0.25*e, 0.5), "MWh", True)

# --- P90 by simulation instead of a formula, for the measured or assumed spreads in the configuration
u = cfg["uncertainty"]; rg = np.random.default_rng(7); N_ = 400000; unc = res["configurations"][pick]["uncertainty"]; ny = len(unc["years"]); iav = unc["interannual_sigma"]
draw = lambda s_: rg.standard_normal(N_)*s_
total = draw(u["irradiation_data"]) + draw(u["energy_model"]) + draw(u["losses"]) + draw(iav/math.sqrt(ny) if ny >= 5 else 0) + draw(iav)
add("P90 for a single year, by random sampling", unc["p90_single_year_mwh"], unc["p50_mwh"]*(1 + np.quantile(total, 0.10)), 0.005, "MWh")

days = np.array([31,28,31,30,31,30,31,31,30,31,30,31]); month = np.repeat(np.repeat(np.arange(12), days), 24); pub = cfg["weather"]["published_annual_kwh_m2"]
model30 = np.bincount(month, sum(plane(30, 180)[:2]))/days
info = {"weather_source": cfg["weather"]["source"], "annual_diffuse_share_model": float(dhi.sum()/ghi.sum())}
add("Annual horizontal irradiation against the reference", ghi.sum()/1000, pub["horizontal"], 0.10, "kWh/m2")
add("Annual south 30 degree irradiation against the reference", float((model30*days).sum()/1000), pub["south_30deg"], 0.10, "kWh/m2")
if cfg["weather"]["source"] == "cams":        # read the raw file line by line, without pandas or pvlib
    tot: dict = {}; hrs: dict = {}; path = ROOT / cfg["weather"]["file"]
    for line in (gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8")):
        if line[0] == "#" or line[5:10] == "02-29": continue
        v = line.split(";"); y = int(line[:4]); tot[y] = tot.get(y, 0) + float(v[6]); hrs[y] = hrs.get(y, 0) + 1
    full = [y for y in tot if hrs[y] == 8760]; add("CAMS complete years found", len(res["weather"]["years"]), len(full), 0, "years", True)
    add("Design-year irradiation equals the mean of all CAMS years", ghi.sum()/1000, sum(tot[y] for y in full)/len(full)/1000, 0.001, "kWh/m2")
    for kind, k in res["configurations"].items(): add(f"Design-year energy against the mean of all years, {kind}", k["annual_energy_mwh"], k["uncertainty"]["p50_mwh"], 0.02, "MWh")
out = {"run_id": res["run_id"], "all_passed": all(x["passed"] for x in checks), "count": len(checks), "checks": checks, "information_not_pass_fail": info}
(ROOT / "09_validation/independent_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
if __name__ == "__main__":
    for x in checks:
        dev = f"{x['deviation']:+.4f} (tol {x['tolerance']:.4g} {x['unit']})" if x["absolute"] else f"{x['deviation']:+.3%} (tol {x['tolerance']:.1%})"
        print(f"{'PASS' if x['passed'] else 'FAIL'}  {x['check']:<62}{x['study']:>13.3f}{x['independent']:>13.3f} {x['unit']:<8}{dev}")
    print(f"{sum(x['passed'] for x in checks)} of {len(checks)} passed"); print(json.dumps(info)); raise SystemExit(0 if out["all_passed"] else 1)
