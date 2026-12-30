"""Roof layout, string plan and single-line diagram as DXF and PDF, drawn from the scheduled strings. python 06_source_code/make_drawings.py

Plans are drawn in metres; the border is an A1 sheet at 1:200, so 1 drawing unit prints as 5 mm.
"""
from __future__ import annotations
import csv, json
import ezdxf
import numpy as np
from ezdxf.addons.drawing import Frontend, RenderContext, layout as page, pymupdf
from ezdxf.addons.drawing.properties import LayoutProperties
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
from ezdxf.enums import TextEntityAlignment as A
from pvdesign.config import ROOT, load_config

DATE, REV = "2026-12-30", "D"; OUT = ROOT / "05_drawings"
LAYERS = {"ROOF": 7, "MODULE-USED": 5, "MODULE-SPARE": 8, "OBSTRUCTION": 1, "ACCESS": 3, "DIM": 2, "TEXT": 7, "BORDER": 7, "EQUIP": 4, "CABLE-DC": 1, "CABLE-AC": 5, "EARTH": 3}
DARK = {"MODULE-USED": (40, 80, 140), "MODULE-SPARE": (150, 150, 150), "OBSTRUCTION": (170, 40, 40), "ACCESS": (40, 120, 60), "DIM": (130, 90, 0), "EQUIP": (0, 90, 120), "CABLE-DC": (180, 40, 40), "CABLE-AC": (30, 60, 190), "EARTH": (30, 120, 50)}
PALETTE = [(37, 125, 224), (0, 150, 120), (214, 90, 24), (128, 84, 200), (190, 40, 100), (100, 120, 20), (20, 130, 170), (150, 95, 40), (90, 90, 90)]

def new(name: str):
    d = ezdxf.new("R2010", setup=True); d.units = ezdxf.units.M
    for k, c in LAYERS.items():
        q = d.layers.add(k, color=c)
        if k in DARK: q.rgb = DARK[k]
    d.styles.new("P01", dxfattribs={"font": "LiberationSans-Regular.ttf"}); d.header["$PROJECTNAME"] = name
    return d, d.modelspace()

def text(m, s: str, x: float, y: float, h: float = 0.7, align=A.LEFT, layer: str = "TEXT", rot: float = 0) -> None:
    m.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer, "style": "P01"}).set_placement((x, y), align=align)

def box(m, x, y, w, h, layer, fill=None, lw=None):
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if fill: q = m.add_hatch(dxfattribs={"layer": layer}); q.rgb = fill; q.paths.add_polyline_path(pts, is_closed=True)
    return m.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer} | ({"lineweight": lw} if lw else {}))

def border(m, ox: float, oy: float, W: float, H: float, title: str, number: str, scale: str, run: str, notes: list[str]) -> None:
    box(m, ox, oy, W, H, "BORDER", lw=50); box(m, ox + 2, oy + 2, W - 4, H - 4, "BORDER", lw=70); bw = 34.0; x = ox + W - 2 - bw; y = oy + 2
    m.add_line((x, y), (x, oy + H - 2), dxfattribs={"layer": "BORDER"})
    rows = [("PROJECT", "1 MWp industrial rooftop solar PV design"), ("TITLE", title), ("DRAWING", number), ("REVISION / DATE", f"{REV}  /  {DATE}"), ("SCALE", scale), ("DRAWN / REVIEWED", "Portfolio study  /  independent review outstanding"), ("RUN", run), ("STATUS", "FEASIBILITY - NOT FOR CONSTRUCTION")]
    for i, (a, b) in enumerate(reversed(rows)):
        yy = y + i * 3.2; m.add_line((x, yy + 3.2), (x + bw, yy + 3.2), dxfattribs={"layer": "BORDER"}); text(m, a, x + 0.6, yy + 2.1, 0.55); text(m, b, x + 0.6, yy + 0.7, 0.8 if len(b) < 44 else 0.7)
    text(m, "NOTES", x + 0.8, oy + H - 4.5, 0.9)
    for i, n in enumerate(notes): text(m, n, x + 0.8, oy + H - 6.4 - i * 1.45, 0.62)
    yr = y + len(rows) * 3.2 + 0.8; text(m, "REV  DATE            DESCRIPTION", x + 0.8, yr + 5.6, 0.55); text(m, "D    2026-12-30   CAMS weather; layout recalculated", x + 0.8, yr + 4.3, 0.55); text(m, "C    2026-12-30   Full-roof design added; net energy", x + 0.8, yr + 3.0, 0.55); text(m, "B    2026-12-30   17-module strings, scheduled cables", x + 0.8, yr + 1.7, 0.55); text(m, "A    2026-12-27   Baseline layout, figure only", x + 0.8, yr + 0.4, 0.55)

def save(d, m, name: str, w_mm: float, h_mm: float, mm_per_unit: float) -> None:
    d.saveas(OUT / f"{name}.dxf"); issues = d.audit().errors
    if issues: raise RuntimeError(f"{name}: {issues}")
    b = pymupdf.PyMuPdfBackend(); cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR); props = LayoutProperties.from_layout(m); props.set_colors("#ffffff")
    Frontend(RenderContext(d), b, config=cfg).draw_layout(m, layout_properties=props)
    (OUT / f"{name}.pdf").write_bytes(b.get_pdf_bytes(page.Page(w_mm, h_mm, page.Units.mm, page.Margins.all(0)), settings=page.Settings(scale=mm_per_unit, fit_page=False)))

def plan(cfg, res, name, strings, mods, spare, number, title, by_string: bool) -> None:
    d, m = new(title); r = cfg["roof"]; W, H = r["width_ew_m"], r["depth_ns_m"]; k = res["configurations"][name]; full = name != "south"; ni = k["inverters"]; per = {"INV-W": (ni + 1) // 2, "INV-E": ni // 2}; inv = {s["string"]: int(s["inverter"][-2:]) for s in strings}
    box(m, 0, 0, W, H, "ROOF", lw=70)
    for y0, y1 in r["corridors_ew_m"]: box(m, 0, y0, W, y1 - y0, "ACCESS", (226, 240, 226))
    for x0, x1 in r["corridors_ns_m"]: box(m, x0, 0, x1 - x0, H, "ACCESS", (226, 240, 226))
    if not by_string:
        for x, y, w, dd in spare: box(m, x, y, w, dd, "MODULE-SPARE")
    blocks: dict[str, list] = {}
    for q in mods:
        x, y, w, dd = (float(q[c]) for c in ("x", "y", "width", "depth")); box(m, x, y, w, dd, "MODULE-USED", PALETTE[inv[q["string"]] - 1] if by_string else {"S": (188, 212, 240), "E": (250, 214, 180), "W": (184, 226, 214)}[q["facing"]]); blocks.setdefault(q["string"], []).append((x + w / 2, y + dd / 2, w))
    if by_string:
        for s, p in blocks.items():
            q = m.add_lwpolyline([(a, b) for a, b, _ in p], dxfattribs={"layer": "TEXT", "lineweight": 13}); q.rgb = (255, 255, 255); a, b, w = p[0]; t = f"{s[-3:]}"; box(m, *((a - 0.42, b - 0.95, 0.84, 1.9) if full else (a - 0.95, b - 0.42, 1.9, 0.84)), "TEXT", (255, 255, 255)); text(m, t, a, b, 0.62, A.MIDDLE_CENTER, rot=90 if full else 0)
    for n, x, y, w, dd in r["obstructions"]:
        box(m, x, y, w, dd, "OBSTRUCTION", (205, 205, 205), 35); label = f"{n} h={r['obstruction_height_m'][n]:.1f} m"
        if n.startswith("INV"): text(m, f"{n} ({per[n]})", x + w / 2, y + dd / 2, 0.6, A.MIDDLE_CENTER)
        else: text(m, label, x + w / 2, y + dd / 2, 0.48 if w < 7 else 0.65, A.MIDDLE_CENTER)
    rx, ry = r["lv_riser_xy_m"]; m.add_circle((rx, ry), 0.6, dxfattribs={"layer": "EQUIP", "lineweight": 50}); text(m, "LV riser", rx + 1.0, ry - 1.3, 0.6)
    for n, x, y, w, dd in r["obstructions"]:
        if n.startswith("INV"):
            cx = 59.6 if n == "INV-W" else 60.4
            m.add_lwpolyline([(x + w / 2, y), (x + w / 2, y - 0.2), (cx, y - 0.2), (cx, ry - 0.8), (rx + (0.0 if n == "INV-W" else 0.3), ry - 0.8), (rx + (0.0 if n == "INV-W" else 0.3), ry)], dxfattribs={"layer": "CABLE-AC", "lineweight": 50})
    dim = {"dimstyle": "EZDXF", "override": {"dimtxt": 0.8, "dimasz": 0.6, "dimexe": 0.3, "dimexo": 0.4, "dimdec": 1, "dimtad": 1, "dimclrd": 256, "dimclre": 256, "dimclrt": 256, "dimlfac": 1}, "dxfattribs": {"layer": "DIM"}}
    m.add_linear_dim(base=(0, -4), p1=(0, 0), p2=(W, 0), **dim).render(); m.add_linear_dim(base=(-4, 0), p1=(0, 0), p2=(0, H), angle=90, **dim).render()
    cx0, cx1 = r["corridors_ns_m"][0]; m.add_linear_dim(base=(0, -2), p1=(0, 0), p2=(cx0, 0), **dim).render(); m.add_linear_dim(base=(0, -2), p1=(cx0, 0), p2=(cx1, 0), location=(cx1 + 2.2, -1.6), **dim).render(); cy0, cy1 = r["corridors_ew_m"][0]; m.add_linear_dim(base=(-2, 0), p1=(0, 0), p2=(0, cy0), angle=90, **dim).render()
    m.add_line((2, 77), (2, 81), dxfattribs={"layer": "TEXT", "lineweight": 50}); m.add_solid([(1.2, 81), (2.8, 81), (2, 83.4)], dxfattribs={"layer": "TEXT"}); text(m, "N", 2, 84.8, 1.6, A.MIDDLE_CENTER)
    y = -9.5
    if by_string:
        text(m, "LEGEND: colour = inverter; number = string tag RT-DC-STR-nnn at the first module; white line = order of modules in the string", 0, y, 0.75)
        cnt = {v: sum(i == v for i in inv.values()) for v in range(1, ni + 1)}; step = 118 / ni
        for v in range(1, ni + 1): box(m, (v - 1) * step, y - 3, 2, 1.4, "TEXT", PALETTE[v - 1]); text(m, f"INV-{v:02d}: {cnt[v]} strings", (v - 1) * step + 2.5, y - 2.7, 0.65)
    else:
        for i, (c, t) in enumerate(((((250, 214, 180), f"East-facing ({k['strings']['E']*17:,})"), ((184, 226, 214), f"West-facing ({k['strings']['W']*17:,})")) if full else (((188, 212, 240), f"Module installed ({k['modules']:,})"),)) + ((None, f"Position left empty ({len(spare)})"), ((205, 205, 205), "Rooftop plant or inverter frame"), ((226, 240, 226), "Access corridor 1.2 m"))): box(m, i * 24, y - 1, 2, 1.4, "TEXT", c); text(m, t, i * 24 + 2.6, y - 0.7, 0.7)
        text(m, "Blue line: AC feeder route on two separate trays to the LV riser", 0, y - 3.2, 0.75)
    row = k["dc_kwp"]; gap = res["row_gap_south_m"]
    notes = ["1. Hypothetical site. All dimensions in metres.", f"2. {k['modules']:,} modules x 550 W = {row:,.2f} kWp.", f"3. {len(strings)} strings of 17 modules on {ni} x 100 kW inverters.", *(("4. Tilt 10 deg, east-west gables. Ridge gap 0.05 m,", "   valley gap 0.25 m.") if full else (f"4. Tilt 10 deg, facing south. Clear row gap {gap:.2f} m,", "   no row shading at noon on 21 December.")), "5. Edge setback 1.5 m; 0.6 m around rooftop plant.", "6. Positions losing over 10 % of annual beam energy", "   to rooftop plant are left empty, and a few at the", "   edge so that every string is complete.",
        "7. Array mass on the roof is NOT verified. A structural", "   engineer must check dead, ballast, wind and snow load.", "8. Fire access widths to be agreed with the insurer", "   and the fire service.", f"9. String details: 07_results/string_schedule_{name}.csv.", "10. Read with RT-DWG-" + ("111, 112 and 211." if full else "101, 102 and 201.")]
    border(m, -10.5, -30, 168.2, 118.8, title, number, "1:200 at A1", res["run_id"], notes); save(d, m, number + ("_string_plan" if by_string else "_roof_layout"), 841, 594, 5.0)

def sld(cfg, res, name, strings, number) -> None:
    d, m = new("Single-line diagram"); k = res["configurations"][name]; f = k["ac_feeder"]; L = k["ac_feeder_lengths_m"]; ft = k["fault"]; ni = k["inverters"]; per = {v: [s for s in strings if int(s["inverter"][-2:]) == v] for v in range(1, ni + 1)}
    line = lambda *p, layer="CABLE-AC", lw=35: m.add_lwpolyline(p, dxfattribs={"layer": layer, "lineweight": lw})
    def breaker(x, y): box(m, x - 0.6, y - 0.6, 1.2, 1.2, "EQUIP", lw=35); m.add_line((x - 0.6, y - 0.6), (x + 0.6, y + 0.6), dxfattribs={"layer": "EQUIP"}); m.add_line((x - 0.6, y + 0.6), (x + 0.6, y - 0.6), dxfattribs={"layer": "EQUIP"})
    x0, dx, ybus = (8.0, 14.5, 46.0) if ni == 8 else (6.0, 13.0, 46.0)
    m.add_line((2, ybus), (118, ybus), dxfattribs={"layer": "EQUIP", "lineweight": 100}); text(m, "RT-LV-BUS-02  PV SWITCHBOARD  400 V, 3-ph + N, 50 Hz, 1,600 A, 50 kA", 2, ybus + 0.8, 0.85)
    for v in range(1, ni + 1):
        x = x0 + (v - 1) * dx; n = len(per[v]); mp = len({s["mppt"] for s in per[v]})
        line((x, ybus), (x, ybus - 3)); breaker(x, ybus - 3.6); text(m, f"RT-LV-CB-{v:02d}", x + 1.0, ybus - 3.3, 0.55); text(m, "MCCB 200 A 4P", x + 1.0, ybus - 4.2, 0.55)
        line((x, ybus - 4.2), (x, ybus - 15)); text(m, f"RT-LV-CBL-{v:02d}", x + 0.5, ybus - 7.5, 0.55); text(m, "4c x 95 mm2 Cu XLPE/SWA", x + 0.5, ybus - 8.5, 0.5); text(m, f"L = {L[v-1]:.0f} m", x + 0.5, ybus - 9.5, 0.55)
        box(m, x - 3, ybus - 21, 6, 6, "EQUIP", lw=50); m.add_line((x - 3, ybus - 21), (x + 3, ybus - 15), dxfattribs={"layer": "EQUIP"}); text(m, "AC", x - 2.6, ybus - 16.3, 0.7); text(m, "DC", x + 1.4, ybus - 20.6, 0.7)
        text(m, f"RT-LV-INV-{v:02d}", x, ybus - 22.0, 0.65, A.MIDDLE_CENTER); text(m, "100 kW, 110 kW max", x, ybus - 23.0, 0.55, A.MIDDLE_CENTER); text(m, "DC switch, Type II SPD", x, ybus - 24.0, 0.5, A.MIDDLE_CENTER)
        line((x, ybus - 24.8), (x, ybus - 29), layer="CABLE-DC"); text(m, "2 x 6 mm2", x + 0.4, ybus - 26.6, 0.5); text(m, "H1Z2Z2-K", x + 0.4, ybus - 27.5, 0.5)
        box(m, x - 4, ybus - 34, 8, 5, "MODULE-USED", (222, 234, 248), 35); text(m, f"{n} strings x 17", x, ybus - 30.4, 0.65, A.MIDDLE_CENTER); text(m, f"{n*17*0.55:.2f} kWp", x, ybus - 31.7, 0.65, A.MIDDLE_CENTER); text(m, f"on {mp} MPPTs", x, ybus - 33.0, 0.6, A.MIDDLE_CENTER)
        line((x + 3, ybus - 18), (x + 4.4, ybus - 18), (x + 4.4, ybus - 37), layer="EARTH", lw=18)
    m.add_line((2, ybus - 37), (122, ybus - 37), dxfattribs={"layer": "EARTH", "lineweight": 35}); text(m, "Roof bonding conductor to main earthing terminal (size to BS 7671; lightning protection interface to risk assessment)", 2, ybus - 38.2, 0.6, layer="EARTH")
    xm = 58.0; line((xm, ybus), (xm, ybus + 5)); breaker(xm, ybus + 5.6); text(m, "RT-LV-CB-10  ACB 1,600 A 4P, 50 kA, motorised", xm + 1.2, ybus + 5.4, 0.65); line((xm, ybus + 6.2), (xm, ybus + 14))
    box(m, xm - 17, ybus + 4, 11.5, 4.4, "EQUIP", lw=35); text(m, "G99 interface protection", xm - 16.5, ybus + 7.2, 0.6); text(m, "27, 59, 81U, 81O, 81R", xm - 16.5, ybus + 6.0, 0.6); text(m, "trips RT-LV-CB-10", xm - 16.5, ybus + 4.8, 0.6); m.add_line((xm - 5.5, ybus + 5.6), (xm - 0.6, ybus + 5.6), dxfattribs={"layer": "EQUIP", "linetype": "DASHED"})
    m.add_circle((xm, ybus + 10), 1.0, dxfattribs={"layer": "EQUIP"}); text(m, "M", xm, ybus + 10, 0.8, A.MIDDLE_CENTER); text(m, "Generation meter", xm + 1.5, ybus + 9.8, 0.6)
    ym = ybus + 14; m.add_line((36, ym), (92, ym), dxfattribs={"layer": "EQUIP", "lineweight": 100}); text(m, "RT-LV-BUS-01  EXISTING SITE MAIN LV BOARD  400 V", 36, ym + 0.8, 0.8); line((86, ym), (86, ym - 4)); m.add_solid([(85.2, ym - 4), (86.8, ym - 4), (86, ym - 5.4)], dxfattribs={"layer": "CABLE-AC"}); text(m, "Factory load, 1.2 MW peak", 87.4, ym - 4.6, 0.65)
    xt = 72.0; line((xt, ym), (xt, ym + 4)); breaker(xt, ym + 4.6); line((xt, ym + 5.2), (xt, ym + 7)); m.add_circle((xt, ym + 8.6), 1.6, dxfattribs={"layer": "EQUIP", "lineweight": 50}); m.add_circle((xt, ym + 10.8), 1.6, dxfattribs={"layer": "EQUIP", "lineweight": 50}); text(m, "RT-11-TX-01  existing, assumed 1,600 kVA", xt + 2.4, ym + 10.4, 0.65); text(m, "11/0.4 kV, Z = 6 %", xt + 2.4, ym + 9.2, 0.65)
    line((xt, ym + 12.4), (xt, ym + 14)); m.add_circle((xt, ym + 14.8), 0.8, dxfattribs={"layer": "EQUIP"}); text(m, "M", xt, ym + 14.8, 0.6, A.MIDDLE_CENTER); text(m, "Import/export meter and optional EREC G100 export limiter CTs", xt + 1.5, ym + 14.6, 0.6); line((xt, ym + 15.6), (xt, ym + 17.5)); text(m, "11 kV network operator supply (connection point below 110 kV)", xt, ym + 18.2, 0.75, A.MIDDLE_CENTER)
    notes = ["1. Hypothetical site; upstream equipment is assumed.", f"2. PV array {k['dc_kwp']:,.2f} kWp; inverters {ni} x 110 kW", f"   maximum = {k['max_active_power_kw']:.0f} kW, below the 1 MW Type B threshold.", "3. String: 17 modules, 948.1 V at -17.8 degC (cap", "   1,000 V), 608.3 V operating at 70 degC.", "4. No string fuses: reverse current 17.5 A is below the", "   25 A module series fuse rating (two strings per MPPT).", f"5. Longest feeder: {f['length_m']:.1f} m, {f['dv_frac']*100:.2f} % voltage drop.", f"6. Fault level at PV board {ft['total_ka']:.1f} kA (transformer", "   impedance only, so high).", f"7. Feeder breakers must clear within {ft['longest_clearing_time_s']:.3f} s at that", "   level to protect 95 mm2 cable.", "8. Interface protection (LV, S17): U< 0.80 pu 2.5 s;", "   U> 1.14 pu 1.0 s; U>> 1.19 pu 0.5 s; f< 47.5 Hz 20 s;", "   f<< 47.0 Hz 0.5 s; f> 52.0 Hz 0.5 s; RoCoF 1 Hz/s 0.5 s.", "   Confirm with the network operator.", "9. Two separate feeder trays, " + ("five and four cables." if ni == 9 else "four cables on each."), "10. Earth-fault loop and disconnection times NOT checked."]
    border(m, -6, -20, 168.2, 118.8, "Single-line diagram, " + ("full roof" if ni == 9 else "south layout"), number, "NTS", res["run_id"], notes); save(d, m, number + "_single_line_diagram", 841, 594, 5.0)

def main() -> None:
    from pvdesign import layout
    from run_study import FULL, full_roof_config
    base = load_config(); res = json.loads((ROOT / "07_results/summary.json").read_text(encoding="utf-8")); assert res["selected"] == "south"
    for name, cfg, kind, n0, title in (("south", base, "south", 100, "south-facing array"), (FULL, full_roof_config(base), "east_west", 110, "full-roof east-west array")):
        read = lambda n: list(csv.DictReader((ROOT / f"07_results/{n}_{name}.csv").open(encoding="utf-8"))); st, mo = read("string_schedule"), read("modules")
        used = np.array([(float(q["x"]), float(q["y"])) for q in mo]); every = layout.place(cfg, kind); spare = [q[:4] for q in every if np.abs(used - q[:2]).max(1).min() > 0.01]; assert len(spare) == len(every) - len(mo)
        plan(cfg, res, name, st, mo, spare, f"RT-DWG-{n0+1}", f"Roof layout, {title}", False); plan(cfg, res, name, st, mo, spare, f"RT-DWG-{n0+2}", f"String plan, {title}", True); sld(cfg, res, name, st, f"RT-DWG-{n0+101}")

if __name__ == "__main__": main()
