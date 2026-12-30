"""String, MPPT and cable calculations. Raises DesignError when a limit is broken."""
from __future__ import annotations
import math

class DesignError(ValueError): ...

def string_check(cfg: dict, n: int, parallel: int = 2) -> dict:
    m, i, s = cfg["module"], cfg["inverter"], cfg["strings"]
    voc_cold = n * m["voc_v"] * (1 + m["beta_voc_per_k"] * (s["t_cell_min_c"] - 25))
    # No Vmp coefficient is published: the absolute Voc coefficient (V/K) is applied to Vmp, which is conservative when hot.
    dv = m["beta_voc_per_k"] * m["voc_v"]
    vmp_hot = n * (m["vmp_v"] + dv * (s["t_cell_max_c"] - 25))
    vmp_cold = n * (m["vmp_v"] + dv * (s["t_cell_min_c"] - 25))
    r = dict(n=n, parallel=parallel, voc_cold_v=voc_cold, vmp_hot_v=vmp_hot, vmp_cold_v=vmp_cold,
             imp_mppt_a=parallel * m["imp_a"], isc_design_mppt_a=parallel * m["isc_a"] * s["isc_design_factor"],
             isc_design_input_a=m["isc_a"] * s["isc_design_factor"])
    r["checks"] = {
        "voc_cold <= inverter max": voc_cold <= i["v_dc_max_v"],
        "voc_cold <= building cap": voc_cold <= s["v_building_limit_v"],
        "vmp_hot >= mppt min": vmp_hot >= i["v_mppt_min_v"],
        "vmp_cold <= mppt max": vmp_cold <= i["v_mppt_max_v"],
        "imp <= mppt current": r["imp_mppt_a"] <= i["i_mppt_max_a"],
        "string imp <= input current": m["imp_a"] <= i["i_input_max_a"],
        "isc design <= mppt short-circuit": r["isc_design_mppt_a"] <= i["i_sc_mppt_max_a"]}
    return r

def require(r: dict) -> dict:
    bad = [k for k, ok in r["checks"].items() if not ok]
    if bad: raise DesignError(f"{r['n']} modules x {r['parallel']} strings fails: {', '.join(bad)}")
    return r

def max_modules(cfg: dict, limit_v: float) -> int:
    return int(limit_v // string_check(cfg, 1)["voc_cold_v"])

def resistance_ohm_per_m(cfg: dict, mm2: float) -> float:
    c = cfg["cables"]
    return c["rho20_cu_ohm_mm2_per_m"] * c["stranding_allowance"] * (1 + c["alpha_cu_per_k"] * (c["t_conductor_c"] - 20)) / mm2

def dc_current_check(cfg: dict) -> dict:
    """String cable rating against the design short-circuit current; no string fuse is needed when reverse current stays below the module rating."""
    c, m, k = cfg["cables"], cfg["module"], cfg["strings"]["isc_design_factor"]; np_max = cfg["inverter"]["strings_per_mppt_max"]
    iz = c["dc_rating_a"] * c["dc_ambient_factor"] * c["dc_group_factor"]; need = k * m["isc_a"]; rev = (np_max - 1) * need
    return dict(mm2=c["dc_string_mm2"], derated_a=iz, required_a=need, passed=iz >= need, reverse_current_a=rev,
                module_series_fuse_a=m["max_series_fuse_a"], string_fuse_required=rev > m["max_series_fuse_a"])

def ac_feeder(cfg: dict, mm2: float, i_a: float, length_m: float, pf: float = 1.0) -> dict:
    c = cfg["cables"]; r = resistance_ohm_per_m(cfg, mm2)
    dv = math.sqrt(3) * i_a * length_m * (r * pf + c["ac_reactance_ohm_per_km"] / 1000 * math.sin(math.acos(pf)))
    iz = c["ac_ratings_a"][mm2] * c["ac_ambient_factor"] * c["ac_group_factor"]
    return dict(mm2=mm2, length_m=length_m, r_ohm_per_m=r, dv_v=dv, dv_frac=dv / cfg["inverter"]["v_ac_v"], loss_w=3 * i_a**2 * r * length_m,
                derated_a=iz, breaker_a=cfg["protection"]["ac_breaker_a"], rating_ok=i_a <= cfg["protection"]["ac_breaker_a"] <= iz)

def select_ac_feeder(cfg: dict, length_m: float) -> dict:
    """Smallest size that passes both the derated current rating and the voltage-drop target. Rejected sizes are kept."""
    tried = []
    for a in sorted(cfg["cables"]["ac_ratings_a"]):
        f = ac_feeder(cfg, a, cfg["inverter"]["i_ac_max_a"], length_m); f["dv_ok"] = f["dv_frac"] <= cfg["cables"]["ac_vdrop_limit"]; tried.append(f)
        if f["rating_ok"] and f["dv_ok"]: return f | {"tried": tried[:-1]}
    raise DesignError("no listed AC feeder size meets the rating and voltage-drop targets")

def feeder_lengths(cfg: dict, n_inv: int) -> list[float]:
    """One-way length of each inverter feeder: roof route to the riser, riser drop and indoor run."""
    r, c = cfg["roof"], cfg["cables"]; rx, ry = r["lv_riser_xy_m"]; west = (n_inv + 1) // 2; out = []
    for v in range(n_inv):
        _, x, y, w, d = next(o for o in r["obstructions"] if o[0] == ("INV-W" if v < west else "INV-E"))
        out.append((abs(x + w / 2 - rx) + abs(y + d - ry)) * c["route_slack"] + c["ac_drop_and_indoor_m"])
    return out

def fault_study(cfg: dict, n_inv: int, feeder: dict) -> dict:
    """Prospective fault level at the PV switchboard (transformer impedance only, so high) and cable thermal withstand."""
    p, i = cfg["protection"], cfg["inverter"]; v = i["v_ac_v"]
    tx = p["voltage_factor_c"] * p["transformer_kva"] * 1000 / (math.sqrt(3) * v * p["transformer_z"]); inv = n_inv * p["inverter_fault_multiple"] * i["i_ac_max_a"]
    ik = tx + inv; let = ik**2 * p["clearing_time_s"]; hold = (p["k_xlpe_cu"] * feeder["mm2"]) ** 2
    zt = p["transformer_z"] * v**2 / (p["transformer_kva"] * 1000); rl = feeder["r_ohm_per_m"] * feeder["length_m"]; xl = cfg["cables"]["ac_reactance_ohm_per_km"] / 1000 * feeder["length_m"]
    return dict(transformer_ka=tx / 1000, inverter_ka=inv / 1000, total_ka=ik / 1000, switchgear_icu_ka=p["switchgear_icu_ka"], breaking_ok=ik / 1000 <= p["switchgear_icu_ka"],
                i2t_a2s=let, cable_k2s2_a2s=hold, thermal_ok=let <= hold, min_cable_mm2=math.sqrt(let) / p["k_xlpe_cu"], clearing_time_s=p["clearing_time_s"], longest_clearing_time_s=hold / ik**2,
                three_phase_at_inverter_ka=v / math.sqrt(3) / math.hypot(rl, zt + xl) / 1000, main_current_a=n_inv * i["i_ac_max_a"],
                main_breaker_a=p["main_breaker_a"], main_ok=n_inv * i["i_ac_max_a"] <= p["main_breaker_a"])

def option_matrix(cfg: dict, n_inv: int) -> list[dict]:
    """Nine module and inverter pairs. Uses the longest string under both voltage limits, then asks how many strings per MPPT the target needs."""
    s = cfg["strings"]; out = []
    for m in cfg["module_options"]:
        for i in cfg["inverter_options"]:
            voc1 = m["voc_v"] * (1 + m["beta"] * (s["t_cell_min_c"] - 25)); lim = min(i["v_max"], s["v_building_limit_v"]); n = int(lim // voc1)
            need = int(s["target_dc_kwp"] * 1000 / (n * m["pmax_w"])); par = math.ceil(need / (n_inv * i["n_mppt"])); dv = m["beta"] * m["voc_v"]
            tests = {"cold Voc (V)": (n * voc1, lim, 1), "hot Vmp (V)": (n * (m["vmp_v"] + dv * (s["t_cell_max_c"] - 25)), i["v_min"], -1),
                     "cold Vmp (V)": (n * (m["vmp_v"] + dv * (s["t_cell_min_c"] - 25)), i["v_mppt_max"], 1), "MPPT current (A)": (par * m["imp_a"], i["i_mppt_a"], 1),
                     "input current (A)": (m["imp_a"], i["i_input_a"], 1), "MPPT short-circuit (A)": (par * m["isc_a"] * s["isc_design_factor"], i["isc_mppt_a"], 1),
                     "strings per MPPT": (par, 2, 1)}
            fails = [f"{k}: {a:.1f} against {b:g}" for k, (a, b, sg) in tests.items() if sg * (b - a) < 0]
            margin = min(sg * (b - a) / b for k, (a, b, sg) in tests.items() if k in ("MPPT current (A)", "input current (A)", "MPPT short-circuit (A)", "cold Voc (V)"))
            out.append(dict(module=m["name"], inverter=i["name"], modules_per_string=n, strings=need, strings_per_mppt=par, tightest_margin=margin, passed=not fails, failing="; ".join(fails)))
    return out
