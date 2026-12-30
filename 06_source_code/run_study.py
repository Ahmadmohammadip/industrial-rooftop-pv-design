"""Run the whole P01 study: python 06_source_code/run_study.py"""
from __future__ import annotations
import copy
import json
import logging
import time
import numpy as np
import pandas as pd
from pvdesign import electrical, energy, finance, layout, schedule, shading, subhourly, uncertainty, weather
from pvdesign.config import ROOT, load_config, run_id

log = logging.getLogger("p01"); FULL = "east_west_full"

def full_roof_config(cfg: dict) -> dict:
    """Configuration of the full-roof design: longer west inverter frame, five feeders on its tray."""
    c = copy.deepcopy(cfg); f = c["full_roof"]; c["roof"]["obstructions"] = [f["west_frame"] if o[0] == f["west_frame"][0] else o for o in c["roof"]["obstructions"]]; c["cables"]["ac_group_factor"] = f["ac_group_factor"]
    return c

def cash(cfg: dict, e: dict, case: str = "base", self_mwh: float | None = None, export_mwh: float | None = None, **over) -> pd.DataFrame:
    """Cash flow of one design. Energy is reduced by the clipping that hourly means hide."""
    c = cfg["finance"]["cases"][case]; b = e["balance"]; k = e["subhourly_factor"]; a = dict(capex=e["capex"], kwp=e["kwp"], n_inv=e["n_inv"], delivered_p=c["delivered_p_per_kwh"], export_p=c["export_p_per_kwh"]) | over
    return finance.cash_flow(cfg, self_mwh=(b["self_used_mwh"] if self_mwh is None else self_mwh) * k, export_mwh=(b["export_mwh"] if export_mwh is None else export_mwh) * k, **a)

def value(t: pd.DataFrame) -> float: return float(t["discounted"].sum())

def evaluate(cfg: dict, wx: pd.DataFrame, load: pd.Series, kind: str, n_inv: int, target_kwp: float | None = None, shade: dict | None = None) -> dict:
    """Design, energy, balance, cost and finance for one arrangement."""
    st = schedule.build(cfg, wx, kind, n_inv, target_kwp)
    if shade is None: shade = {f: shading.hourly_fraction(cfg, wx, [q for s in st if s.facing == f for q in s.mods]) for f in sorted({s.facing for s in st})}
    g, walk = energy.generation(cfg, wx, st, n_inv, shade); b = energy.site_balance(g["pv_kw"], load); lim = n_inv * cfg["inverter"]["p_ac_nom_w"] / 1000; clip = subhourly.clipping_mwh(cfg, wx, g["ac_unclipped_kw"].to_numpy(), [lim])[lim]
    kwp = sum(len(s.mods) for s in st) * cfg["module"]["pmax_w"] / 1000; L = electrical.feeder_lengths(cfg, n_inv); q = finance.quantities(cfg, st, L); bill, capex = finance.bill(q); hidden = clip["mean_mwh"] - clip["hourly_method_mwh"]
    out = dict(strings=st, hourly=g, walk=walk, balance=b, kwp=kwp, n_inv=n_inv, feeders=L, bill=bill, capex=capex, shade=shade, clip=clip, subhourly_factor=1 - hidden / b["available_mwh"], finance={}, cash={}); out["net_mwh"] = walk["at_lv_panel"] * out["subhourly_factor"]
    for name, c in cfg["finance"]["cases"].items():
        t = out["cash"][name] = cash(cfg, out, name); k = out["subhourly_factor"]
        out["finance"][name] = finance.measures(cfg, t) | dict(breakeven_delivered_p=finance.breakeven_delivered_p(cfg, c["export_p_per_kwh"], capex=capex, kwp=kwp, n_inv=n_inv, self_mwh=b["self_used_mwh"] * k, export_mwh=b["export_mwh"] * k))
    return out

def rebalance(e: dict, load: pd.Series, pv: float = 1.0, demand: float = 1.0, cap: float | None = None) -> dict:
    x = energy.site_balance(e["hourly"]["pv_kw"] * pv, load * demand, cap); return dict(self_mwh=x["self_used_mwh"], export_mwh=x["export_mwh"])

def sensitivities(cfg: dict, e: dict, load: pd.Series) -> list[dict]:
    c = cfg["finance"]["cases"]["base"]; f = cfg["finance"]; v = lambda **k: value(cash(cfg, e, **k)); wk = load.where(load.index.tz_convert(cfg["site"]["local_tz"]).dayofweek < 5, cfg["load"]["base_kw"] * 0.3)
    pairs = [("Import price, -20 % / +20 %", v(delivered_p=c["delivered_p_per_kwh"] * 0.8), v(delivered_p=c["delivered_p_per_kwh"] * 1.2)), ("Capital cost, +20 % / -20 %", v(capex=e["capex"] * 1.2), v(capex=e["capex"] * 0.8)),
             ("Energy yield, -10 % / +10 %", v(**rebalance(e, load, pv=0.9)), v(**rebalance(e, load, pv=1.1))), ("Demand, -50 % / +25 %", v(**rebalance(e, load, demand=0.5)), v(**rebalance(e, load, demand=1.25))), ("Discount rate, 10 % / 6 %", v(discount_rate=0.10), v(discount_rate=0.06)),
             ("Avoidable share, 0.70 / 0.95", v(avoidable_share=0.70), v(avoidable_share=0.95)), ("Import price growth, 0 % / 3 %", v(import_price_growth=0.0), v(import_price_growth=0.03)), ("Year-1 tax relief, 50 % only / full", v(first_year_allowance=0.5), v()),
             ("Operating cost, +50 % / -50 %", v(opex_gbp_per_kwp=f["opex_gbp_per_kwp"] * 1.5), v(opex_gbp_per_kwp=f["opex_gbp_per_kwp"] * 0.5)), ("Export price, 0 p / 10 p", v(export_p=0.0), v(export_p=10.0)), ("Weekday-only plant with little weekend base load / base", v(**rebalance(e, wk)), v())]
    return sorted((dict(factor=a, low_npv=x, high_npv=y, swing=abs(y - x)) for a, x, y in pairs), key=lambda r: -r["swing"])

def stress(cfg: dict, e: dict, load: pd.Series) -> dict: return dict(capex=e["capex"] * 1.2, first_year_allowance=0.5, **rebalance(e, load, 0.9, 0.5))

def main() -> dict:
    t0 = time.time(); logging.basicConfig(level=logging.INFO, format="%(message)s"); cfg = load_config(); out = ROOT / "07_results"; rid = run_id(); n8 = cfg["baseline_inverters"]; fcfg = full_roof_config(cfg)
    log.info("run %s", rid); years = weather.load_cams_years(cfg) if cfg["weather"]["source"] == "cams" else {}; wx = weather.load_weather(cfg); load = energy.load_profile(cfg, wx.index); n = cfg["strings"]["modules_per_string"]
    chk = electrical.require(electrical.string_check(cfg, n))
    res: dict = {"run_id": rid, "status": "REVISION D - hypothetical site, not for construction", "weather_source": cfg["weather"]["source"], "weather": dict(year_used=(cfg["weather"]["file_year"] or weather.representative_year(years)) if years else None, years=sorted(years), ghi_kwh_m2=float(wx["ghi"].sum() / 1000), scale_to_mean=float(wx["ghi"].sum() / years[weather.representative_year(years)]["ghi"].sum()) if years and not cfg["weather"]["file_year"] else 1.0, monthly_ghi_kwh_m2=[float(v / 1000) for v in wx["ghi"].groupby(wx.index.month).sum()],
            monthly_mean_ghi_kwh_m2=[float(np.mean([d["ghi"].to_numpy()[wx.index.month == m].sum() for d in years.values()]) / 1000) for m in range(1, 13)] if years else None,
            ghi_by_year={y: float(d["ghi"].sum() / 1000) for y, d in years.items()}, reference_ghi_kwh_m2=cfg["weather"]["published_annual_kwh_m2"]["horizontal"], diffuse_share=float(wx["dhi"].sum() / wx["ghi"].sum())), "string": chk,
        "string_length_study": [dict(modules=k, voc_v={str(t): k * cfg["module"]["voc_v"] * (1 + cfg["module"]["beta_voc_per_k"] * (t - 25)) for t in (-13.3, -15.0, -17.8)}) for k in (17, 18, 19)],
        "string_max_at_1100V": electrical.max_modules(cfg, cfg["inverter"]["v_dc_max_v"]), "string_max_at_1000V": electrical.max_modules(cfg, cfg["strings"]["v_building_limit_v"]),
        "option_matrix": electrical.option_matrix(cfg, n8), "dc_cable": electrical.dc_current_check(cfg), "row_gap_south_m": layout.noon_gap(cfg), "demand": energy.demand_summary(load, cfg["site"]["local_tz"]), "configurations": {}}
    hourly = wx.assign(load_kw=load); ev = {}; designs = {"south": (cfg, "south", n8, None), "east_west": (cfg, "east_west", n8, None), FULL: (fcfg, "east_west", cfg["full_roof"]["inverters"], 1e6)}
    for name, (c_, kind, n_inv, target) in designs.items():
        e = ev[name] = evaluate(c_, wx, load, kind, n_inv, target); st = e["strings"]; df = schedule.frame(c_, st); faces = sorted({s.facing for s in st}); hourly[f"pv_{name}_kw"] = e["hourly"]["pv_kw"]; hourly[f"unclipped_{name}_kw"] = e["hourly"]["ac_unclipped_kw"]; mods = [q for s in st for q in s.mods]
        for f in faces: hourly[f"plant_shade_{name}_{f}"] = e["shade"][f]
        worst = {f: shading.hourly_fraction(c_, wx, [q for s in st if s.facing == f for q in s.mods], np.repeat(np.arange(sum(s.facing == f for s in st)), n)) for f in faces}; _, w2 = energy.generation(c_, wx, st, n_inv, worst)
        yearly = {y: energy.generation(c_, d, st, n_inv, e["shade"])[1]["at_lv_panel"] * e["subhourly_factor"] for y, d in years.items()}; p50 = float(np.mean(list(yearly.values()))) if yearly else e["net_mwh"]; unc = uncertainty.exceedance(cfg, p50, yearly)
        unc["npv_base_at_p90_horizon_gbp"] = value(cash(cfg, e, **rebalance(e, load, pv=unc["p90_horizon_mwh"] / e["net_mwh"])))
        df.round(5).to_csv(out / f"string_schedule_{name}.csv", index=False); e["bill"].round(2).to_csv(out / f"boq_{name}.csv")
        pd.DataFrame([dict(string=s.tag, x=q[0], y=q[1], width=q[2], depth=q[3], facing=q[4]) for s in st for q in s.mods]).round(4).to_csv(out / f"modules_{name}.csv", index=False)
        for c, t in e["cash"].items(): t.round(2).to_csv(out / f"cashflow_{name}_{c}.csv")
        L = e["feeders"]; feeder = electrical.select_ac_feeder(c_, max(L)); fault = electrical.fault_study(c_, n_inv, feeder)
        pd.DataFrame([dict(feeder=f"RT-LV-CBL-{i:02d}", inverter=f"RT-LV-INV-{i:02d}", **electrical.ac_feeder(c_, feeder["mm2"], cfg["inverter"]["i_ac_max_a"], x)) for i, x in enumerate(L, 1)]).round(5).to_csv(out / f"feeder_schedule_{name}.csv", index=False)
        per = df.groupby("inverter")["kwp"].sum(); area = cfg["module"]["length_m"] * cfg["module"]["width_m"]; pmax = n_inv * cfg["inverter"]["p_ac_max_w"] / 1000
        res["configurations"][name] = dict(modules_that_fit=len(layout.place(c_, kind)), strings={f: sum(s.facing == f for s in st) for f in faces}, modules=len(mods), dc_kwp=e["kwp"], inverters=n_inv, dc_ac=e["kwp"] * 1000 / n_inv / cfg["inverter"]["p_ac_nom_w"], kwp_per_inverter=[float(per.min()), float(per.max())], max_active_power_kw=pmax, g99_type="A" if pmax < 1000 else "B",
            annual_energy_mwh=e["net_mwh"], specific_yield_kwh_per_kwp=e["net_mwh"] * 1000 / e["kwp"], performance_ratio=e["net_mwh"] / e["walk"]["nominal_poa"], hidden_clipping_mwh=e["walk"]["at_lv_panel"] - e["net_mwh"], subhourly_factor=e["subhourly_factor"], uncertainty=unc,
            roof_load=dict(module_mass_t=len(mods) * cfg["structure"]["module_mass_kg"] / 1000, system_kg_per_m2=[cfg["structure"]["module_mass_kg"] / area + b for b in cfg["structure"]["mounting_ballast_kg_per_m2"]]), module_area_m2=len(mods) * area, loss_walk_mwh=e["walk"], plant_shading_upper_bound_mwh=e["walk"]["at_lv_panel"] - w2["at_lv_panel"], balance=e["balance"],
            longest_string_run_m=float(df.cable_one_way_m.max()), worst_string_dv_frac=float(df.dv_frac.max()), all_string_checks_passed=bool((df.checks_passed == df.checks_total).all()), ac_feeder=feeder, ac_feeder_lengths_m=L, fault=fault, capex_gbp=e["capex"], capex_gbp_per_kwp=e["capex"] / e["kwp"], finance=e["finance"])
        log.info("%s done %.1f s", name, time.time() - t0)
    pick = max(("south", "east_west"), key=lambda k: ev[k]["finance"]["base"]["npv_gbp"]); other = {"south": "east_west", "east_west": "south"}[pick]; res["selected"] = pick; e, big = ev[pick], ev[FULL]
    eq = evaluate(cfg, wx, load, "east_west", n8, ev["south"]["kwp"] + 0.01); res["equal_capacity"] = {k: dict(dc_kwp=x["kwp"], annual_energy_mwh=x["net_mwh"], capex_gbp=x["capex"], npv_base_gbp=x["finance"]["base"]["npv_gbp"]) for k, x in (("south", ev["south"]), ("east_west", eq))}
    unit = -finance.cash_flow(cfg, 1.0, 0, 0, 0, 0, 0, 0)["discounted"].sum(); dn = e["finance"]["base"]["npv_gbp"] - ev[other]["finance"]["base"]["npv_gbp"]      # unit: NPV cost of one pound of capital after tax relief
    res["layout_switch"] = dict(npv_advantage_gbp=dn, extra_capex_on_selected_to_switch_gbp_per_kwp=dn / unit / e["kwp"])

    tests = [("Base case", {}, None), ("Low tariff case", dict(case="low"), None), ("High tariff case", dict(case="high"), None), ("Capital cost +20 %", "capex", None), ("Demand halved", "demand", None), ("Demand at one quarter", "quarter", None), ("No export allowed", "zero", None), ("Everything unfavourable", "stress", None)]
    def npv_of(x, t):
        if isinstance(t, dict): return value(cash(cfg, x, **t))
        return value({"capex": lambda: cash(cfg, x, capex=x["capex"] * 1.2), "demand": lambda: cash(cfg, x, **rebalance(x, load, demand=0.5)), "quarter": lambda: cash(cfg, x, **rebalance(x, load, demand=0.25)), "zero": lambda: cash(cfg, x, **rebalance(x, load, cap=0)), "stress": lambda: cash(cfg, x, case="low", **stress(cfg, x, load))}[t]())
    diff = big["cash"]["base"]["net"] - e["cash"]["base"]["net"]; inc = pd.DataFrame({"net": diff, "discounted": big["cash"]["base"]["discounted"] - e["cash"]["base"]["discounted"], "cumulative": diff.cumsum()}); gain = big["finance"]["base"]["npv_gbp"] - e["finance"]["base"]["npv_gbp"]
    res["full_roof_decision"] = dict(head_to_head=[dict(test=a, selected_npv_gbp=npv_of(e, t), full_roof_npv_gbp=npv_of(big, t)) for a, t, _ in tests], extra_capex_gbp=big["capex"] - e["capex"], incremental=finance.measures(cfg, inc), npv_gain_gbp=gain, extra_roof_cost_to_cancel_gain_gbp=gain / unit)

    def sweep(c_, kind, counts, target):
        rows = []
        for k in counts:
            x = evaluate(c_, wx, load, kind, k, target); nom, pmax = k * cfg["inverter"]["p_ac_nom_w"] / 1000, k * cfg["inverter"]["p_ac_max_w"] / 1000
            rows.append(dict(inverters=k, dc_ac=x["kwp"] / nom, max_active_power_kw=pmax, g99_type="A" if pmax < 1000 else "B", at_lv_panel_mwh=x["walk"]["at_lv_panel"], hourly_clipping_mwh=x["clip"]["hourly_method_mwh"], subhourly_clipping_mwh=x["clip"]["mean_mwh"], subhourly_range_mwh=[x["clip"]["min_mwh"], x["clip"]["max_mwh"]], net_energy_mwh=x["net_mwh"], capex_gbp=x["capex"], npv_base_gbp=x["finance"]["base"]["npv_gbp"]))
        return rows
    res["dcac_sweep"] = sweep(cfg, pick, cfg["dcac_sweep_inverters"], None); res["full_roof_sweep"] = sweep(fcfg, "east_west", cfg["full_roof"]["inverter_sweep"], 1e6)
    for key, x in (("export_study", e), ("export_study_full_roof", big)):
        res[key] = []
        for cap in [*cfg["export_caps_kw"], None]:
            b = energy.site_balance(x["hourly"]["pv_kw"], load, cap); m = dict(self_mwh=b["self_used_mwh"], export_mwh=b["export_mwh"])
            res[key].append(dict(cap_kw=cap, **{k: b[k] for k in ("self_used_mwh", "export_mwh", "curtailed_mwh")}, npv_gbp={c: value(cash(cfg, x, c, **m)) for c in cfg["finance"]["cases"]}))
    res["sensitivity"] = sensitivities(cfg, e, load); res["sensitivity_full_roof"] = sensitivities(cfg, big, load); note = "low tariff case, capital cost +20 %, yield -10 %, demand -50 %, half the year-1 tax relief"
    for key, x in (("combined_stress", e), ("combined_stress_full_roof", big)): res[key] = dict(description=note, **finance.measures(cfg, cash(cfg, x, "low", **stress(cfg, x, load))))
    # the most damaging error looked for: demand entered in UTC instead of local time, or demand far below the assumption
    res["error_hunt"] = [dict(test=t, self_consumption=b["self_consumption"], npv_base_gbp=value(cash(cfg, e, self_mwh=b["self_used_mwh"], export_mwh=b["export_mwh"]))) for t, l in (("as designed", load), ("demand shifted 1 h later", load.shift(1).bfill()), ("demand shifted 1 h earlier", load.shift(-1).ffill()), ("demand x 0.50", load * 0.5), ("demand x 0.25", load * 0.25)) for b in [energy.site_balance(e["hourly"]["pv_kw"], l)]]
    hourly.round(4).to_csv(out / "hourly.csv", index_label="utc_hour_start"); (out / "summary.json").write_text(json.dumps(res, indent=2), encoding="utf-8"); log.info("finished %.1f s", time.time() - t0)
    return res

if __name__ == "__main__":
    main()
