"""Build the formula-driven string and feeder workbook. Results are Excel formulas, never pasted Python values."""
from __future__ import annotations
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
import json
from pvdesign.config import ROOT, load_config

F = "Arial"; NAVY = PatternFill("solid", fgColor="1F3A5F"); YEL = PatternFill("solid", fgColor="FFFF99"); LINE = Border(bottom=Side(style="thin", color="D0D0D0"))

def sheet(wb, name, title, heads, widths):
    ws = wb.create_sheet(name); ws["A1"] = title; ws["A1"].font = Font(name=F, size=14, bold=True)
    for i, (h, w) in enumerate(zip(heads, widths), 1):
        c = ws.cell(3, i, h); c.font = Font(name=F, bold=True, color="FFFFFF"); c.fill = NAVY; c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A4"; ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws

def main() -> None:
    cfg = load_config(); m, i, s, c = cfg["module"], cfg["inverter"], cfg["strings"], cfg["cables"]
    res = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); run_m = max(k["longest_string_run_m"] for k in res["configurations"].values()); feeder_m = max(max(k["ac_feeder_lengths_m"]) for k in res["configurations"].values())
    wb = Workbook(); wb.remove(wb.active)
    d = sheet(wb, "Documentation", "P01 string and feeder check - documentation", ["Section", "Content"], [18, 110])
    for r, (a, b) in enumerate([
        ("Purpose", "Checks one PV string, its MPPT input and the longest inverter AC feeder for the hypothetical 1 MWp rooftop case."),
        ("Inputs", "Yellow cells with blue text on the Inputs sheet. Change only those cells."),
        ("Assumptions", "Cell temperature limits, cable lengths, reactance, stranding allowance and both voltage-drop targets are assumed; see the Status column."),
        ("Outputs", "Cold open-circuit voltage, hot and cold operating voltage, maximum string length, MPPT currents, voltage drops and feeder loss."),
        ("Validation", "The Checks sheet returns PASS or FAIL. Reference values: 17 modules at -17.8 degC give Voc 948.1 V; 95 mm2 over the longest feeder gives 1.48 % voltage drop. 18 modules give 997.0 V at -15 degC and 1003.9 V at -17.8 degC."),
        ("Limitations", "Cable current rating and fault withstand are in the P01_cable_and_string_schedule workbooks; disconnection times are NOT checked. No published Vmp temperature coefficient exists on the datasheet; the Voc coefficient in V/K is applied to Vmp. Educational study, not for construction."),
        ("Example entry", "Modules per string: 17 (whole number, 1 to 30). Minimum cell temperature: -17.8 (degC, negative allowed).")], 4):
        d.cell(r, 1, a).font = Font(name=F, bold=True); x = d.cell(r, 2, b); x.font = Font(name=F); x.alignment = Alignment(wrap_text=True, vertical="top"); d.cell(r, 1).alignment = Alignment(vertical="top")
        d.row_dimensions[r].height = 48 if len(b) > 190 else (32 if len(b) > 105 else 18)
    ws = sheet(wb, "Inputs", "Inputs", ["Quantity", "Symbol", "Value", "Unit", "Status", "Source or rationale"], [42, 14, 14, 12, 12, 62])
    S2, S3 = "S02 module datasheet", "S03 inverter datasheet"
    data = [("Module open-circuit voltage (STC)", "Voc", m["voc_v"], "V", "Sourced", S2), ("Module maximum-power voltage (STC)", "Vmp", m["vmp_v"], "V", "Sourced", S2),
        ("Module short-circuit current (STC)", "Isc", m["isc_a"], "A", "Sourced", S2), ("Module maximum-power current (STC)", "Imp", m["imp_a"], "A", "Sourced", S2),
        ("Voc temperature coefficient", "beta", m["beta_voc_per_k"], "1/K", "Sourced", S2), ("Inverter maximum DC voltage", "Vdc_max", i["v_dc_max_v"], "V", "Sourced", S3),
        ("MPPT minimum voltage", "Vmppt_min", i["v_mppt_min_v"], "V", "Sourced", S3), ("MPPT maximum voltage", "Vmppt_max", i["v_mppt_max_v"], "V", "Sourced", S3),
        ("MPPT maximum current", "Imppt_max", i["i_mppt_max_a"], "A", "Sourced", S3), ("MPPT maximum short-circuit current", "Isc_max", i["i_sc_mppt_max_a"], "A", "Sourced", S3),
        ("Inverter maximum AC current", "Iac_max", i["i_ac_max_a"], "A", "Sourced", S3), ("AC line voltage", "Vac", i["v_ac_v"], "V", "Sourced", S3),
        ("Building DC voltage cap", "Vcap", s["v_building_limit_v"], "V", "Sourced", "S08 IEC 62548 building limit; check the edition in force"), ("Modules per string", "Ns", s["modules_per_string"], "-", "Decision", "Longest string under the building cap"),
        ("Strings per MPPT", "Np", 2, "-", "Decision", "Worst case used"), ("Minimum cell temperature", "Tmin", s["t_cell_min_c"], "degC", "Sourced", "S07 Sutton Bonington, 24 Feb 1947"),
        ("Maximum cell temperature", "Tmax", s["t_cell_max_c"], "degC", "Assumed", "Roof-mounted worst case"), ("Isc design factor", "k_isc", s["isc_design_factor"], "-", "Assumed", "Verify against the applicable PV array standard"),
        ("Copper resistivity at 20 degC", "rho", c["rho20_cu_ohm_mm2_per_m"], "ohm.mm2/m", "Sourced", "S05 annealed copper, IACS definition"), ("Copper temperature coefficient", "alpha", c["alpha_cu_per_k"], "1/K", "Sourced", "S05 annealed copper at 20 degC"),
        ("Stranding allowance", "k_str", c["stranding_allowance"], "-", "Assumed", "Avoids optimistic resistance"), ("Conductor temperature", "Tc", c["t_conductor_c"], "degC", "Assumed", "Thermosetting insulation at full load"),
        ("DC string cable size", "A_dc", c["dc_string_mm2"], "mm2", "Decision", "Typical PV string cable"), ("DC string one-way length", "L_dc", round(run_m, 1), "m", "Calculated", f"Longest scheduled route, run {res['run_id']}"),
        ("AC feeder size", "A_ac", 95, "mm2", "Decision", "Smallest size passing rating and voltage drop"), ("AC feeder one-way length", "L_ac", round(feeder_m, 2), "m", "Calculated", "Longest feeder"),
        ("AC feeder reactance", "x_ac", c["ac_reactance_ohm_per_km"], "ohm/km", "Assumed", "Placeholder until cable is selected"), ("AC power factor", "pf", 1.0, "-", "Assumed", "Unity"),
        ("Voltage-drop target, DC and AC", "dv_lim", c["ac_vdrop_limit"], "-", "Assumed", "Internal target, not a code limit")]
    from openpyxl.workbook.defined_name import DefinedName
    N = {}
    for r, row in enumerate(data, 4):
        for k, v in enumerate(row, 1):
            x = ws.cell(r, k, v); x.font = Font(name=F, color="0000FF" if k == 3 else "000000"); x.border = LINE
        ws.cell(r, 3).fill = YEL; ws.cell(r, 3).number_format = "0.0%" if row[1] == "dv_lim" else ("0.0000000" if row[1] == "rho" else "General")
        nm = "in_" + row[1]; N[row[1]] = r; wb.defined_names[nm] = DefinedName(nm, attr_text=f"Inputs!$C${r}")
    for sym, lo, hi, typ in (("Ns", 1, 30, "whole"), ("Np", 1, 2, "whole"), ("Tmin", -40, 25, "decimal"), ("Tmax", 25, 90, "decimal"), ("pf", 0.8, 1, "decimal"), ("A_ac", 16, 400, "decimal")):
        v = DataValidation(type=typ, operator="between", formula1=str(lo), formula2=str(hi), showErrorMessage=True, error=f"Enter a value from {lo} to {hi}"); ws.add_data_validation(v); v.add(f"C{N[sym]}")
    calc = sheet(wb, "Calculations", "Calculations", ["Quantity", "Formula in words", "Result", "Unit"], [40, 66, 14, 12])
    R70 = lambda A: f"in_rho*in_k_str*(1+in_alpha*(in_Tc-20))/{A}"
    rows = [("Cold open-circuit voltage", "Ns x Voc x (1 + beta x (Tmin - 25))", "=in_Ns*in_Voc*(1+in_beta*(in_Tmin-25))", "V", "0.0"),
        ("Hot operating voltage", "Ns x (Vmp + beta x Voc x (Tmax - 25))", "=in_Ns*(in_Vmp+in_beta*in_Voc*(in_Tmax-25))", "V", "0.0"),
        ("Cold operating voltage", "Ns x (Vmp + beta x Voc x (Tmin - 25))", "=in_Ns*(in_Vmp+in_beta*in_Voc*(in_Tmin-25))", "V", "0.0"),
        ("Longest string, inverter limit", "Round down (Vdc_max / cold Voc of one module)", "=ROUNDDOWN(in_Vdc_max/(C4/in_Ns),0)", "modules", "0"),
        ("Longest string, building cap", "Round down (Vcap / cold Voc of one module)", "=ROUNDDOWN(in_Vcap/(C4/in_Ns),0)", "modules", "0"),
        ("MPPT operating current", "Np x Imp", "=in_Np*in_Imp", "A", "0.00"), ("MPPT design short-circuit current", "Np x Isc x k_isc", "=in_Np*in_Isc*in_k_isc", "A", "0.00"),
        ("DC string voltage drop", "2 x L x R x Imp", f"=2*in_L_dc*{R70('in_A_dc')}*in_Imp", "V", "0.00"), ("DC string voltage drop, share of Vmp", "Drop / (Ns x Vmp)", "=C11/(in_Ns*in_Vmp)", "-", "0.00%"),
        ("AC feeder resistance at Tc", "rho x k_str x (1 + alpha x (Tc - 20)) / A", f"={R70('in_A_ac')}", "ohm/m", "0.000000"),
        ("AC feeder voltage drop", "sqrt(3) x I x L x (R pf + X sin phi)", "=SQRT(3)*in_Iac_max*in_L_ac*(C13*in_pf+in_x_ac/1000*SQRT(1-in_pf^2))", "V", "0.00"),
        ("AC feeder voltage drop, share of Vac", "Drop / Vac", "=C14/in_Vac", "-", "0.00%"), ("AC feeder loss at maximum current", "3 x I^2 x R x L", "=3*in_Iac_max^2*C13*in_L_ac", "W", "#,##0")]
    for r, (a, b, f, u, nf) in enumerate(rows, 4):
        for k, v in enumerate((a, b, f, u), 1): x = calc.cell(r, k, v); x.font = Font(name=F); x.border = LINE
        calc.cell(r, 3).number_format = nf
    ck = sheet(wb, "Checks", "Checks", ["Check", "Value", "Limit", "Margin", "Result"], [52, 14, 14, 14, 12])
    cs = [("Cold Voc not above inverter maximum (V)", "Calculations!C4", "in_Vdc_max", 1), ("Cold Voc not above building cap (V)", "Calculations!C4", "in_Vcap", 1), ("Hot Vmp not below MPPT minimum (V)", "Calculations!C5", "in_Vmppt_min", -1),
        ("Cold Vmp not above MPPT maximum (V)", "Calculations!C6", "in_Vmppt_max", 1), ("MPPT operating current within limit (A)", "Calculations!C9", "in_Imppt_max", 1), ("MPPT design short-circuit current within limit (A)", "Calculations!C10", "in_Isc_max", 1),
        ("DC string voltage drop within target", "Calculations!C12", "in_dv_lim", 1), ("AC feeder voltage drop within target", "Calculations!C15", "in_dv_lim", 1)]
    for r, (a, v, l, sg) in enumerate(cs, 4):
        for k, y in enumerate((a, f"={v}", f"={l}", f"=C{r}-B{r}" if sg == 1 else f"=B{r}-C{r}", f'=IF(D{r}>=0,"PASS","FAIL")'), 1): x = ck.cell(r, k, y); x.font = Font(name=F, bold=k == 5, color="008000" if k in (2, 3) else "000000"); x.border = LINE
        for q in "BCD": ck[f"{q}{r}"].number_format = "0.00%" if "drop" in a else "0.00"
    ck["A13"] = "Overall"; ck["E13"] = '=IF(COUNTIF(E4:E11,"PASS")=8,"PASS","FAIL")'
    ck["A14"] = "Cable current rating"; ck["E14"] = "SEE"; ck["A15"] = "Checked in the P01_cable_and_string_schedule workbooks. Grouping and temperature factors still need the licensed table."
    for q in ("A13", "E13", "A14", "E14"): ck[q].font = Font(name=F, bold=True)
    ck["A15"].font = Font(name=F, italic=True)
    ck.conditional_formatting.add("E4:E13", CellIsRule(operator="equal", formula=['"FAIL"'], fill=PatternFill("solid", bgColor="F8CBAD")))
    ck.conditional_formatting.add("E4:E13", CellIsRule(operator="equal", formula=['"PASS"'], fill=PatternFill("solid", bgColor="C6E0B4")))
    for w in (ws, calc):
        for q in w["D"][3:]: q.alignment = Alignment(indent=1)
    for q in ck["E"][3:]: q.alignment = Alignment(indent=1)
    wb.save(ROOT / "03_calculations/P01_string_and_feeder_check.xlsx")

def put(ws, r: int, vals, fmt=None, bold=False, blue=()) -> None:
    for k, v in enumerate(vals, 1):
        x = ws.cell(r, k, v); x.font = Font(name=F, bold=bold, color="0000FF" if k in blue else "000000"); x.border = LINE
        if k in blue: x.fill = YEL
        if fmt and k in fmt: x.number_format = fmt[k]

def doc(wb, title, items) -> None:
    d = sheet(wb, "Documentation", title, ["Section", "Content"], [18, 115])
    for r, (a, b) in enumerate(items, 4):
        put(d, r, (a, b)); d.cell(r, 1).font = Font(name=F, bold=True); d.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top"); d.cell(r, 1).alignment = Alignment(vertical="top"); d.row_dimensions[r].height = 16 * (1 + len(b) // 112)

LABEL = {"south": ("south", "south layout"), "east_west_full": ("full_roof", "full-roof east-west layout")}

def cables(pick: str) -> None:
    import csv
    from run_study import full_roof_config
    cfg = load_config(); cfg = full_roof_config(cfg) if pick == "east_west_full" else cfg; suffix, label = LABEL[pick]; res = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); c, m, p, i = cfg["cables"], cfg["module"], cfg["protection"], cfg["inverter"]; conf = res["configurations"][pick]; nf = conf["inverters"]; last = nf + 3; tray = (nf + 1) // 2
    st = list(csv.DictReader((ROOT / f"07_results/string_schedule_{pick}.csv").open(encoding="utf-8"))); fd = list(csv.DictReader((ROOT / f"07_results/feeder_schedule_{pick}.csv").open(encoding="utf-8")))
    wb = Workbook(); wb.remove(wb.active)
    doc(wb, "P01 cable sizing and string schedule - documentation", [("Purpose", f"Sizes every DC string cable and AC feeder of the {label} and allocates every string to an inverter and MPPT."),
        ("Inputs", f"Yellow cells on Inputs. Route lengths and string positions come from run {res['run_id']}."), ("Assumptions", "Grouping, ambient and short-circuit factors, route slack and fault data are assumed. See the Status column."),
        ("Outputs", "Voltage drop, derated rating, thermal withstand, string and MPPT checks, and total cable loss at full output."), ("Validation", "The Checks sheet returns PASS or FAIL and compares totals with the Python run."),
        ("Limitations", "Factors must be confirmed in a licensed cable table. Earth-fault loop impedance and disconnection times are not checked. Educational study, not for construction."), ("Example entry", "AC feeder size: 95. Tray grouping factor: 0.77 (0 to 1).")])
    ws = sheet(wb, "Inputs", "Inputs", ["Quantity", "Value", "Unit", "Status", "Source or rationale"], [46, 14, 14, 12, 66])
    from openpyxl.workbook.defined_name import DefinedName
    data = [("Isc", "Module short-circuit current", m["isc_a"], "A", "Sourced", "S02"), ("Imp", "Module maximum-power current", m["imp_a"], "A", "Sourced", "S02"), ("Vmp", "Module maximum-power voltage", m["vmp_v"], "V", "Sourced", "S02"), ("fuse", "Module maximum series fuse", m["max_series_fuse_a"], "A", "Sourced", "S02"),
        ("k_isc", "Short-circuit current design factor", cfg["strings"]["isc_design_factor"], "-", "Assumed", "Verify in the PV array standard"), ("rho", "Copper resistivity at 20 degC", c["rho20_cu_ohm_mm2_per_m"], "ohm.mm2/m", "Sourced", "S05"), ("alpha", "Copper temperature coefficient", c["alpha_cu_per_k"], "1/K", "Sourced", "S05"),
        ("k_str", "Stranding allowance", c["stranding_allowance"], "-", "Assumed", ""), ("Tc", "Conductor temperature", c["t_conductor_c"], "degC", "Assumed", "Full load"), ("A_dc", "DC string cable size", c["dc_string_mm2"], "mm2", "Decision", ""), ("Iz_dc", "DC cable rating, two touching, 60 degC", c["dc_rating_a"], "A", "Sourced", "S10 EN 50618 values from a manufacturer sheet"),
        ("Ca_dc", "DC ambient factor, 70 degC", c["dc_ambient_factor"], "-", "Sourced", "S10"), ("Cg_dc", "DC grouping factor, 12 circuits bunched", c["dc_group_factor"], "-", "Assumed", "Confirm in the licensed table"), ("A_ac", "AC feeder size", 95, "mm2", "Decision", "50 and 70 mm2 fail on rating; see Feeder options"),
        ("Ca_ac", "AC ambient factor, 40 degC", c["ac_ambient_factor"], "-", "Assumed", "Confirm in the licensed table"), ("Cg_ac", f"AC grouping factor, {tray} cables on one tray", c["ac_group_factor"], "-", "Assumed", "Confirm; needs two separate trays"), ("Ib", "Inverter maximum AC current", i["i_ac_max_a"], "A", "Sourced", "S03"), ("In", "Feeder breaker rating", p["ac_breaker_a"], "A", "Decision", ""),
        ("Vac", "AC line voltage", i["v_ac_v"], "V", "Sourced", "S03"), ("x_ac", "AC reactance", c["ac_reactance_ohm_per_km"], "ohm/km", "Assumed", "Zero effect at unity power factor"), ("lim", "Voltage-drop target, each side", c["ac_vdrop_limit"], "-", "Assumed", "Internal target, not a code limit"),
        ("Stx", "Transformer rating", p["transformer_kva"], "kVA", "Assumed", "Existing site unit"), ("Ztx", "Transformer impedance", p["transformer_z"], "-", "Assumed", ""), ("cf", "Voltage factor, maximum fault", p["voltage_factor_c"], "-", "Assumed", "IEC 60909 method"), ("m_inv", "Inverter fault contribution", p["inverter_fault_multiple"], "x rated", "Assumed", ""),
        ("n_inv", "Number of inverters", nf, "-", "Decision", ""), ("t_cl", "Breaker clearing time", p["clearing_time_s"], "s", "Assumed", "Instantaneous region"), ("k_ad", "Adiabatic constant", p["k_xlpe_cu"], "-", "Assumed", "Copper, 90 degC thermosetting"), ("Icu", "Switchgear breaking capacity", p["switchgear_icu_ka"], "kA", "Decision", ""), ("Imain", "PV switchboard incomer", p["main_breaker_a"], "A", "Decision", "")]
    for r, (nm, a, v, u, s_, src) in enumerate(data, 4):
        put(ws, r, (a, v, u, s_, src), blue=(2,)); wb.defined_names["c_" + nm] = DefinedName("c_" + nm, attr_text=f"Inputs!$B${r}")
        if nm in ("Ca_dc", "Cg_dc", "Ca_ac", "Cg_ac"): dv = DataValidation(type="decimal", operator="between", formula1="0.1", formula2="1.3", showErrorMessage=True, error="Enter a factor from 0.1 to 1.3"); ws.add_data_validation(dv); dv.add(f"B{r}")
    Rx = lambda A: f"c_rho*c_k_str*(1+c_alpha*(c_Tc-20))/{A}"
    d = sheet(wb, "DC strings", f"DC string schedule, {label}", ["String", "Inverter", "MPPT", "Input", "Facing", "Modules", "Cable one way (m)", "Strings on MPPT", "Voltage drop (V)", "Voltage drop (%)", "Loss at STC (W)", "MPPT current (A)", "Result"], [16, 16, 8, 8, 9, 10, 12, 11, 12, 12, 12, 13, 10]); n = len(st)
    for r, q in enumerate(st, 4):
        put(d, r, (q["string"], q["inverter"], int(q["mppt"]), int(q["input"]), q["facing"], int(q["modules"]), round(float(q["cable_one_way_m"]), 2), f"=COUNTIFS($B$4:$B${n+3},B{r},$C$4:$C${n+3},C{r})", f"=2*G{r}*{Rx('c_A_dc')}*c_Imp", f"=I{r}/(F{r}*c_Vmp)", f"=I{r}*c_Imp", f"=H{r}*c_Imp", f'=IF(AND(J{r}<=c_lim,H{r}<=2,L{r}<=30),"PASS","FAIL")'), {7: "0.0", 9: "0.00", 10: "0.00%", 11: "0", 12: "0.00"})
    a = sheet(wb, "AC feeders", "AC feeder schedule", ["Cable", "Inverter", "One way (m)", "Resistance (ohm)", "Voltage drop (V)", "Voltage drop (%)", "Derated rating (A)", "Loss at max (W)", "Result"], [16, 16, 12, 14, 14, 14, 16, 14, 10]); rt = sheet(wb, "Feeder options", "Feeder options at the longest route", ["Size (mm2)", "Tray rating (A)", "Derated (A)", "Voltage drop (%)", "Rating", "Voltage drop check", "Withstand time (s)", "Result"], [12, 16, 14, 16, 12, 18, 18, 12])
    for r, (k, v) in enumerate(sorted(c["ac_ratings_a"].items()), 4): put(rt, r, (k, v, f"=B{r}*c_Ca_ac*c_Cg_ac", f"=SQRT(3)*c_Ib*MAX('AC feeders'!$C$4:$C${last})*{Rx(f'A{r}')}/c_Vac", f'=IF(C{r}>=c_In,"PASS","FAIL")', f'=IF(D{r}<=c_lim,"PASS","FAIL")', f"=(c_k_ad*A{r})^2/(Fault!$B$6*1000)^2", f'=IF(AND(E{r}="PASS",F{r}="PASS",G{r}>=c_t_cl),"PASS","FAIL")'), {3: "0.0", 4: "0.00%", 7: "0.000"}, blue=(2,))
    for r, q in enumerate(fd, 4): put(a, r, (q["feeder"], q["inverter"], round(float(q["length_m"]), 2), f"={Rx('c_A_ac')}*C{r}", f"=SQRT(3)*c_Ib*D{r}", f"=E{r}/c_Vac", "=INDEX('Feeder options'!$B$4:$B$9,MATCH(c_A_ac,'Feeder options'!$A$4:$A$9,0))*c_Ca_ac*c_Cg_ac", f"=3*c_Ib^2*D{r}", f'=IF(AND(F{r}<=c_lim,c_Ib<=c_In,c_In<=G{r}),"PASS","FAIL")'), {3: "0.0", 4: "0.0000", 5: "0.00", 6: "0.00%", 7: "0.0", 8: "0"})
    f = sheet(wb, "Fault", "Fault level at the PV switchboard", ["Quantity", "Value", "Unit", "Formula in words"], [40, 14, 10, 70])
    for r, q in enumerate([("Transformer contribution", "=c_cf*c_Stx*1000/(SQRT(3)*c_Vac*c_Ztx)/1000", "kA", "c x S / (sqrt(3) x V x Z), upstream network ignored, so high"), ("Inverter contribution", "=c_n_inv*c_m_inv*c_Ib/1000", "kA", "n x multiple x Ib"), ("Total", "=B4+B5", "kA", "Arithmetic sum, conservative"),
        ("Cable withstand energy", "=(c_k_ad*c_A_ac)^2", "A2s", "k2S2"), ("Energy let through", "=(B6*1000)^2*c_t_cl", "A2s", "I2t"), ("Longest clearing time the cable allows", "=B7/(B6*1000)^2", "s", "k2S2 / I2"), ("Main current, all inverters", "=c_n_inv*c_Ib", "A", "n x Ib")], 4): put(f, r, q, {2: "#,##0.000" if r in (4, 5, 6, 9) else "#,##0"})
    k = sheet(wb, "Checks", "Checks", ["Check", "Value", "Limit or reference", "Result"], [58, 18, 20, 12]); cf = res["configurations"][pick]
    for r, q in enumerate([("Installed modules equal the run", f"=SUM('DC strings'!F4:F{n+3})", cf["modules"], "=IF(B{r}=C{r},\"PASS\",\"FAIL\")"), ("Strings failing any check", f"=COUNTIF('DC strings'!M4:M{n+3},\"FAIL\")", 0, "=IF(B{r}=C{r},\"PASS\",\"FAIL\")"), ("Feeders failing any check", f"=COUNTIF('AC feeders'!I4:I{last},\"FAIL\")", 0, "=IF(B{r}=C{r},\"PASS\",\"FAIL\")"),
        ("Worst DC voltage drop agrees with the run", f"=MAX('DC strings'!J4:J{n+3})", cf["worst_string_dv_frac"], "=IF(ABS(B{r}/C{r}-1)<0.001,\"PASS\",\"FAIL\")"), ("DC cable: derated rating against 1.25 x Isc (A)", "=c_Iz_dc*c_Ca_dc*c_Cg_dc", "=c_k_isc*c_Isc", "=IF(B{r}>=C{r},\"PASS\",\"FAIL\")"), ("Reverse current against module series fuse: no string fuse needed (A)", "=c_k_isc*c_Isc", "=c_fuse", "=IF(B{r}<=C{r},\"PASS\",\"FAIL\")"),
        ("Fault level against switchgear (kA)", "=Fault!B6", "=c_Icu", "=IF(B{r}<=C{r},\"PASS\",\"FAIL\")"), ("Cable thermal withstand (A2s)", "=Fault!B8", "=Fault!B7", "=IF(B{r}<=C{r},\"PASS\",\"FAIL\")"), ("Main current against incomer (A)", "=Fault!B10", "=c_Imain", "=IF(B{r}<=C{r},\"PASS\",\"FAIL\")"), ("Feeder loss at maximum output agrees with the run (W)", f"=SUM('AC feeders'!H4:H{last})", sum(float(q["loss_w"]) for q in fd), "=IF(ABS(B{r}/C{r}-1)<0.001,\"PASS\",\"FAIL\")")], 4): put(k, r, (*q[:3], q[3].format(r=r)), {2: "#,##0.000", 3: "#,##0.000"})
    colour(k, "D4:D13"); colour(d, f"M4:M{n+3}"); colour(a, f"I4:I{last}"); colour(rt, "E4:H9"); wb.save(ROOT / f"03_calculations/P01_cable_and_string_schedule_{suffix}.xlsx")

def colour(ws, area: str) -> None:
    for word, col in (("FAIL", "F8CBAD"), ("PASS", "C6E0B4")): ws.conditional_formatting.add(area, CellIsRule(operator="equal", formula=[f'"{word}"'], fill=PatternFill("solid", bgColor=col)))

def money(pick: str) -> None:
    from pvdesign import finance
    from openpyxl.workbook.defined_name import DefinedName
    import csv
    cfg = load_config(); res = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); suffix, label = LABEL[pick]; k = res["configurations"][pick]; f = cfg["finance"]; b = k["balance"]; wb = Workbook(); wb.remove(wb.active)
    doc(wb, "P01 bill of quantities and finance - documentation", [("Purpose", f"Prices the {label} and tests the investment under three tariff cases."), ("Inputs", f"Yellow cells on Inputs and BoQ rates. Quantities and energy come from run {res['run_id']}."), ("Assumptions", "All unit rates are assumed, not quoted. Import prices are published averages; only the avoidable share is saved. Nominal GBP, base year 2026, excluding VAT."),
        ("Outputs", "Capital cost, 25-year cash flow, NPV, IRR, payback and break-even import price."), ("Validation", "Checks compares each case with the Python run."), ("Limitations", "No finance costs, business-rates effect, price volatility or half-hourly tariff shape. Modelled benefits, not realised savings. Not tax or investment advice."), ("Example entry", "Discount rate: 0.08. Delivered import price, base case: 24.91 (p/kWh).")])
    q_ = sheet(wb, "BoQ", "Bill of quantities", ["Item", "Description", "Unit", "Quantity", "Rate (GBP)", "Amount (GBP)", "Basis"], [8, 62, 24, 12, 12, 16, 28]); rows = list(csv.DictReader((ROOT / f"07_results/boq_{pick}.csv").open(encoding="utf-8")))
    for r, q in enumerate(rows, 4):
        n = int(q["item"][1:]); amt = f"=D{r}*E{r}" if n <= 17 else (f"=SUM(F$4:F$20)*E{r}/100" if n <= 19 else f"=SUM(F$4:F$22)*E{r}/100")
        put(q_, r, (q["item"], q["description"], q["unit"], float(q["quantity"]), float(q["rate_gbp"]), amt, q["basis"]), {4: "#,##0", 5: "#,##0.00", 6: "#,##0"}, blue=(5,))
    put(q_, 25, ("", "Total excluding VAT", "", "", "", "=SUM(F4:F23)", ""), {6: "#,##0"}, bold=True); put(q_, 26, ("", "Per kWp", "GBP/kWp", "", "", "=F25/i_kwp", "Published 2026 range about 600 to 1,000"), {6: "#,##0"})
    ws = sheet(wb, "Inputs", "Inputs", ["Quantity", "Low", "Base", "High", "Unit", "Status and source"], [44, 12, 12, 12, 12, 70]); cs = f["cases"]
    put(ws, 4, ("Delivered import price", *(cs[c]["delivered_p_per_kwh"] for c in cs), "p/kWh", "S11 government statistics, Q3 2026: manufacturing average, medium band, small/medium band"), {2: "0.00", 3: "0.00", 4: "0.00"}, blue=(2, 3, 4)); put(ws, 5, ("Export price", *(cs[c]["export_p_per_kwh"] for c in cs), "p/kWh", "S12 published export tariffs; high case assumed"), {2: "0.00", 3: "0.00", 4: "0.00"}, blue=(2, 3, 4))
    single = [("self", "Self-used energy, year 1", b["self_used_mwh"] * k["subhourly_factor"], "MWh", "Calculated in the run, net of clipping inside the hour"), ("exp", "Exported energy, year 1", b["export_mwh"] * k["subhourly_factor"], "MWh", "Calculated in the run, net of clipping inside the hour"), ("kwp", "DC capacity", k["dc_kwp"], "kWp", "Calculated"), ("ninv", "Inverters", k["inverters"], "-", "Decision"), ("avoid", "Avoidable share of the import price", f["avoidable_share"], "-", "Assumed"), ("gi", "Import price growth", f["import_price_growth"], "per year", "Assumed"), ("ge", "Export price growth", f["export_price_growth"], "per year", "Assumed"),
        ("deg", "Degradation", f["degradation"], "per year", "Assumed"), ("opex", "Operating cost, year 1", f["opex_gbp_per_kwp"], "GBP/kWp", "Assumed"), ("go", "Operating cost growth", f["opex_growth"], "per year", "Assumed"), ("ry", "Inverter replacement year", f["inverter_replacement_year"], "year", "Assumed"), ("rs", "Replacement share of supply cost", f["inverter_replacement_share"], "-", "Assumed"), ("tax", "Corporation tax rate", f["tax_rate"], "-", "S13"), ("fya", "Year-1 capital allowance", f["first_year_allowance"], "-", "S13; annual investment allowance assumed available"), ("r", "Discount rate", f["discount_rate"], "per year", "Assumed, nominal after tax")]
    for r, (nm, a, v, u, src) in enumerate(single, 7): put(ws, r, (a, "", v, "", u, src), {3: "#,##0.00##"}, blue=(3,)); wb.defined_names["i_" + nm] = DefinedName("i_" + nm, attr_text=f"Inputs!$C${r}")
    dv = DataValidation(type="decimal", operator="between", formula1="0", formula2="0.3", showErrorMessage=True, error="Enter a rate from 0 to 0.30"); ws.add_data_validation(dv); dv.add("C21")
    for case, col in zip(cs, "BCD"):
        w = sheet(wb, f"Cash flow {case}", f"Cash flow, {case} case (GBP, nominal)", ["Year", "Avoided import", "Export income", "Operating cost", "Replacement", "Capital", "Tax", "Net", "Cumulative", "Discounted", "Payback helper"], [8, 15, 14, 15, 13, 13, 13, 13, 13, 13, 15])
        for y in range(26):
            r = y + 4; first = y == 0
            put(w, r, (y, 0 if first else f"=i_self*10*(1-i_deg)^(A{r}-1)*Inputs!${col}$4*i_avoid*(1+i_gi)^(A{r}-1)", 0 if first else f"=i_exp*10*(1-i_deg)^(A{r}-1)*Inputs!${col}$5*(1+i_ge)^(A{r}-1)", 0 if first else f"=-i_kwp*i_opex*(1+i_go)^(A{r}-1)", 0 if first else f"=IF(A{r}=i_ry,-i_ninv*BoQ!$E$7*i_rs,0)",
                "=-BoQ!$F$25" if first else 0, 0 if first else f"=-(SUM(B{r}:E{r})-IF(A{r}=1,BoQ!$F$25*i_fya,0))*i_tax", f"=SUM(B{r}:G{r})", f"=H{r}" if first else f"=I{r-1}+H{r}", f"=H{r}/(1+i_r)^A{r}", "" if first else f"=IF(AND(I{r}>=0,I{r-1}<0),A{r}-1-I{r-1}/H{r},0)"), {j: "#,##0" for j in range(2, 11)} | {11: "0.00"})
    o = sheet(wb, "Results", "Results", ["Measure", "Low", "Base", "High", "Unit"], [44, 16, 16, 16, 12]); S = [f"'Cash flow {c}'" for c in cs]
    put(o, 4, ("Net present value", *(f"=SUM({s_}!J4:J29)" for s_ in S), "GBP"), {2: "#,##0", 3: "#,##0", 4: "#,##0"}); put(o, 5, ("Internal rate of return, after tax", *(f"=IRR({s_}!H4:H29)" for s_ in S), ""), {2: "0.0%", 3: "0.0%", 4: "0.0%"}); put(o, 6, ("Simple payback", *(f"=SUM({s_}!K5:K29)" for s_ in S), "years"), {2: "0.0", 3: "0.0", 4: "0.0"})
    pv = lambda s_, c: f"SUMPRODUCT({s_}!B5:B29/(1+i_r)^{s_}!A5:A29)*(1-i_tax)"
    put(o, 7, ("Break-even delivered import price", *(f"=Inputs!{c}4*(1-{c}4/({pv(s_, c)}))" for s_, c in zip(S, "BCD")), "p/kWh"), {2: "0.00", 3: "0.00", 4: "0.00"}); put(o, 8, ("Year-1 net benefit before tax", *(f"=SUM({s_}!B5:D5)" for s_ in S), "GBP"), {2: "#,##0", 3: "#,##0", 4: "#,##0"})
    ck = sheet(wb, "Checks", "Checks", ["Check", "Workbook", "Python run", "Result"], [48, 18, 18, 12]); r = 4
    for case, col in zip(cs, "BCD"):
        for a, row, v in (("net present value", 4, k["finance"][case]["npv_gbp"]), ("rate of return", 5, k["finance"][case]["irr"])): put(ck, r, (f"{case.capitalize()} case, {a}", f"=Results!{col}{row}", v, f'=IF(ABS(B{r}/C{r}-1)<0.001,"PASS","FAIL")'), {2: "#,##0.0000" if row == 5 else "#,##0", 3: "#,##0.0000" if row == 5 else "#,##0"}); r += 1
    put(ck, r, ("Capital cost", "=BoQ!F25", k["capex_gbp"], f'=IF(ABS(B{r}/C{r}-1)<0.001,"PASS","FAIL")'), {2: "#,##0", 3: "#,##0"}); colour(ck, "D4:D10"); wb.save(ROOT / f"03_calculations/P01_finance_and_boq_{suffix}.xlsx")

def recalculate() -> None:
    """Fill in formula results with LibreOffice when it is installed; otherwise open and save each file in Excel."""
    import shutil, subprocess, tempfile
    from pathlib import Path
    office = shutil.which("soffice")
    if not office: print("LibreOffice not found: open and save the workbooks in Excel to calculate them"); return
    with tempfile.TemporaryDirectory() as t:
        for p in sorted((ROOT / "03_calculations").glob("*.xlsx")):
            subprocess.run([office, "--headless", "--convert-to", "xlsx", "--outdir", t, str(p)], check=True, capture_output=True); p.write_bytes((Path(t) / p.name).read_bytes())

if __name__ == "__main__": main(); [f(k) for k in LABEL for f in (cables, money)]; recalculate()
