"""Compare the PVsyst reports with the study. Values in pvsyst_results.csv are read from 08_reports/PVsyst_report_*.pdf.

PVsyst simulates hourly means, so it cannot see clipping inside the hour. The pass limits apply to the study's published yield,
which includes that loss. The same comparison before that loss is given as information.
"""
from __future__ import annotations
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"GlobHor": 0.02, "GlobInc": 0.03, "specific_yield": 0.05}          # fixed before PVsyst was run
DESIGNS = ["south", "east_west_full"]

def pvsyst() -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for r in csv.DictReader((ROOT / "04_simulation/pvsyst_results.csv").open(encoding="utf-8")): out.setdefault(r["design"], {})[r["quantity"]] = float(r["value"])
    return out

def compare() -> dict:
    res = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); got = pvsyst()
    ghi = sum(float(r["ghi"]) for r in csv.DictReader((ROOT / "07_results/hourly.csv").open(encoding="utf-8"))) / 1000
    out = {"run_id": res["run_id"], "pvsyst_version": "8.1.8", "designs": {}}
    for name in DESIGNS:
        k, g = res["configurations"][name], got[name]; w, kwp = k["loss_walk_mwh"], k["dc_kwp"]; step = lambda a, b: w[b] / w[a] - 1
        pairs = {"GlobHor": (g["GlobHor"], ghi), "GlobInc": (g["GlobInc"], w["nominal_poa"] * 1000 / kwp), "specific_yield": (g["E_Grid"] * 1000 / kwp, k["specific_yield_kwh_per_kwp"])}
        out["designs"][name] = {
            "checks": [{"quantity": q, "pvsyst": p, "study": s, "difference": p / s - 1, "limit": LIMITS[q], "passed": abs(p / s - 1) <= LIMITS[q]} for q, (p, s) in pairs.items()],
            "yield_before_hidden_clipping": {"pvsyst": g["E_Grid"] * 1000 / kwp, "study": w["at_lv_panel"] * 1000 / kwp, "difference": g["E_Grid"] / w["at_lv_panel"] - 1},
            "losses": {"row_shading": (g["row_shading"], step("nominal_poa", "after_row_shading")), "reflection": (g["reflection"], step("after_plant_shading", "after_iam")), "low_light": (g["low_light"], 0.0),
                       "temperature": (g["temperature"], step("after_iam", "after_temperature")), "inverter_efficiency": (g["inverter_efficiency"], step("after_dc_cable", "after_inverter_efficiency")), "ac_cable": (g["ac_cable"], step("after_clipping", "at_lv_panel"))}}
    out["passed"] = all(c["passed"] for d in out["designs"].values() for c in d["checks"])
    return out

def main() -> int:
    out = compare(); (ROOT / "09_validation/pvsyst_comparison.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, d in out["designs"].items():
        print(name)
        for c in d["checks"]: print(f"  {'PASS' if c['passed'] else 'FAIL'}  {c['quantity']:<16} PVsyst {c['pvsyst']:8.1f}  study {c['study']:8.1f}  {c['difference']:+.2%} (limit {c['limit']:.0%})")
        y = d["yield_before_hidden_clipping"]; print(f"  info  yield before clipping inside the hour: {y['difference']:+.2%}")
        for q, (p, s) in d["losses"].items(): print(f"  info  {q:<20} PVsyst {p:+.2%}  study {s:+.2%}")
    return 0 if out["passed"] else 1

if __name__ == "__main__": sys.exit(main())
