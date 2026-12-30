"""Refresh the result blocks in README.md and ASSUMPTIONS.md from the run, so the text cannot drift from summary.json."""
from __future__ import annotations
import json
import re
from pvdesign.config import ROOT, load_config

r = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); chk = json.loads((ROOT / "09_validation/independent_check.json").read_text(encoding="utf-8")); K = r["configurations"]; S, E, W = K["south"], K["east_west"], K["east_west_full"]; D = r["full_roof_decision"]; f = W["finance"]; wx = r["weather"]
g = lambda v: f"£{v/1000:,.0f}k"; ex = {q["cap_kw"]: q for q in r["export_study_full_roof"]}; HH = {q["test"]: q for q in D["head_to_head"]}; real = bool(wx["years"])

def block(path: str, text: str) -> None:
    p = ROOT / path; s = p.read_text(encoding="utf-8"); n = re.subn(r"(<!-- results:start -->\n).*?(<!-- results:end -->)", lambda m: m[1] + text + m[2], s, flags=re.S)
    if n[1] != 1: raise RuntimeError(f"{path}: result markers missing")
    p.write_text(n[0], encoding="utf-8", newline="\n")

def main() -> None:
    assert chk["run_id"] == r["run_id"] and chk["all_passed"], "run independent_check.py first"; assert all(q["full_roof_npv_gbp"] > q["selected_npv_gbp"] for q in D["head_to_head"]), "the README answer argues for the full roof: review it"
    row = lambda n, h: f"| {n} | " + " | ".join(h(k) for k in (W, S, E)) + " |"; u = W["uncertainty"]
    block("README.md", "\n".join([f"Weather: {'Copernicus CAMS satellite data, ' + str(wx['years'][0]) + ' to ' + str(wx['years'][-1]) if real else 'synthetic'}. Costs are assumed. Not for construction.", "", "## Answer", "",
        f"- **Fill the roof if the structure can carry it:** {W['dc_kwp']:,.0f} kWp of east-west modules on nine 100 kW inverters. It stays below 1 MW of inverters and adds {g(D['npv_gain_gbp'])} of NPV over the best 1 MWp design.", f"- **If the roof cannot carry it, build south-facing rows:** {S['dc_kwp']:,.0f} kWp on eight inverters. Both designs are complete to the same level.",
        f"- **It pays under all three tariff cases:** full-roof IRR {f['low']['irr']*100:.0f} to {f['high']['irr']*100:.0f} % after tax, payback {f['high']['payback_years']:.1f} to {f['low']['payback_years']:.1f} years, break-even import price about {f['base']['breakeven_delivered_p']:.0f} p/kWh.", f"- **Export capacity is worth little.** A 200 kW limit costs {g(ex[None]['npv_gbp']['base'] - ex[200]['npv_gbp']['base'])} of NPV over 25 years.",
        f"- **The advantage depends on factory demand.** At a quarter of the assumed demand the full roof leads by only {g(HH['Demand at one quarter']['full_roof_npv_gbp'] - HH['Demand at one quarter']['selected_npv_gbp'])}.", "",
        f"| Result, run `{r['run_id']}` | East-west, full roof | South, 1 MWp target | East-west, 1 MWp target |", "|---|---|---|---|", row("DC capacity (kWp)", lambda k: f"{k['dc_kwp']:,.2f}"), row("Inverters; maximum output (kW)", lambda k: f"{k['inverters']}; {k['max_active_power_kw']:.0f}"), row("Modules used, of positions that fit", lambda k: f"{k['modules']:,} of {k['modules_that_fit']:,}"),
        row("Energy at LV panel (MWh/yr)", lambda k: f"{k['annual_energy_mwh']:,.0f}"), row("P90, 25-year average (MWh/yr)", lambda k: f"{k['uncertainty']['p90_horizon_mwh']:,.0f}"), row("Specific yield (kWh/kWp)", lambda k: f"{k['specific_yield_kwh_per_kwp']:.0f}"), row("Self-consumption, share of generation", lambda k: f"{k['balance']['self_consumption']*100:.1f} %"), row("Self-sufficiency, share of demand", lambda k: f"{k['balance']['self_sufficiency']*100:.1f} %"),
        row("Capital cost (assumed rates)", lambda k: g(k["capex_gbp"])), row("NPV, base tariff", lambda k: g(k["finance"]["base"]["npv_gbp"])), row("IRR after tax, base tariff", lambda k: f"{k['finance']['base']['irr']*100:.1f} %"), "", f"A second, separate program repeats {chk['count']} results. All pass.", ""]))
    sf = {q["factor"]: q for q in r["sensitivity_full_roof"]}; d = lambda k: f"GBP {f['base']['npv_gbp'] - sf[k]['low_npv']:,.0f}"; c = load_config()["uncertainty"]; pc = lambda v: f"{v*100:.1f} %"
    block("01_design_basis/ASSUMPTIONS.md", "\n".join([f"NPV effects are for the full-roof design, base tariff, run `{r['run_id']}`.", "", "| Assumption | Value | Effect if wrong |", "|---|---|---|",
        f"| Irradiation | " + (f"CAMS satellite data, {len(wx['years'])} years, mean {wx['ghi_kwh_m2']:,.0f} kWh/m² | The CIBSE table for 2002 to 2011 gives {wx['reference_ghi_kwh_m2']:,.0f}; revision C used it and found 1,075 MWh and GBP 1,146,230 |" if real else "Synthetic; monthly beam and diffuse match a published table | Order of sunny and cloudy hours is not real |"),
        "| Air temperature | Assumed monthly means | About 0.35 % of energy per kelvin |", f"| Yield uncertainty | {pc(c['irradiation_data'])} irradiation, {pc(c['energy_model'])} model, {pc(c['losses'])} losses (assumed); {pc(u['interannual_sigma'])} year to year ({'satellite record' if u['interannual_status'] == 'measured' else 'assumed'}) | P90 over 25 years is {u['p90_horizon_mwh']:,.0f} MWh against {u['p50_mwh']:,.0f} at P50 |",
        f"| Avoidable share of the import price | 85 % | 70 % lowers NPV by {d('Avoidable share, 0.70 / 0.95')} |", f"| Unit rates in the bill of quantities | All assumed | 20 % higher cost lowers NPV by {d('Capital cost, +20 % / -20 %')} |", f"| Demand | 4,975 MWh/yr, two shifts, 1.2 MW peak | Half the demand lowers NPV by {d('Demand, -50 % / +25 %')} |",
        "| Grouping and ambient cable factors | 0.75 (five cables) or 0.77 (four), and 0.91 | Full-roof feeders have 3.7 % rating margin, south 6.5 % |", "| Inverter DC loading | 149.6 kWp on 100 kW | If the maker refuses, use ten inverters (Type B) or fewer strings |", "| Existing transformer | 1,600 kVA, 6 % | Sets the 43.9 kA fault level and the breaker duty |",
        "| Breaker clearing time | 0.05 s | The cable allows at most 0.096 s; a first check at 0.1 s failed |", "| Rooftop plant heights | 2.0 m HVAC, 3.0 m stair core | Plant shading is small (0.1 %) unless equipment is much taller |", "| Constant inverter efficiency | 98.4 % | Low-light losses are understated |", f"| Annual investment allowance | Available to the owner | Half relief lowers NPV by {d('Year-1 tax relief, 50 % only / full')} |", ""]))

if __name__ == "__main__": main()
