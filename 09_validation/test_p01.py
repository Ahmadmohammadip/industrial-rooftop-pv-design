from __future__ import annotations
import csv, json, subprocess, sys
from pathlib import Path
import numpy as np
import pandas as pd
import pvlib
import pytest
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "06_source_code"))
from pvdesign import electrical as el, energy, finance, layout, schedule, shading, subhourly, weather
from pvdesign.config import load_config, run_id
R = ROOT / "07_results"

@pytest.fixture()
def cfg(): return load_config()
@pytest.fixture(scope="module")
def wx(): return weather.make_weather(load_config())
@pytest.fixture(scope="module")
def res(): return json.loads((R / "summary.json").read_text())

# strings and equipment
def test_string_length_limits(cfg): assert (el.max_modules(cfg, 1100), el.max_modules(cfg, 1000)) == (19, 17)
def test_eighteen_modules_break_the_cap_at_the_sourced_minimum(cfg): assert not el.string_check(cfg, 18)["checks"]["voc_cold <= building cap"]
def test_overlong_string_is_rejected(cfg):
    with pytest.raises(el.DesignError, match="voc_cold <= inverter max"): el.require(el.string_check(cfg, 20))
def test_older_inverter_fails_on_mppt_current(cfg):
    m = {(q["module"][:2], q["inverter"][-2:]): q for q in el.option_matrix(cfg, 8)}
    assert not m["JA", "M1"]["passed"] and "MPPT current" in m["JA", "M1"]["failing"] and m["JA", "M2"]["passed"]
def test_every_rejected_option_names_its_limit(res): assert len(res["option_matrix"]) == 9 and all(q["passed"] or q["failing"] for q in res["option_matrix"])
def test_smaller_feeders_are_rejected_for_rating(res):
    for k in res["configurations"].values(): t = k["ac_feeder"]["tried"]; assert [q["mm2"] for q in t] == [50, 70] and not any(q["rating_ok"] for q in t)
def test_switchgear_and_connection_limits(res):
    for k in res["configurations"].values(): assert k["fault"]["breaking_ok"] and k["fault"]["thermal_ok"] and k["fault"]["main_ok"] and k["g99_type"] == "A"
def test_no_feeder_available(cfg):
    with pytest.raises(el.DesignError, match="no listed AC feeder"): el.select_ac_feeder(cfg, 900)

# weather
def test_monthly_irradiation_and_split_hit_reference(wx):
    ref = weather.reference(); days = wx.groupby(wx.index.month).size() / 24
    np.testing.assert_allclose(wx["ghi"].groupby(wx.index.month).sum() / days, ref["total_h_wh_m2_day"], rtol=1e-6)
    np.testing.assert_allclose((wx["ghi"] - wx["dhi"]).groupby(wx.index.month).sum() / days, ref["beam_h_wh_m2_day"], rtol=1e-3)
def test_weather_is_repeatable(cfg, wx): assert weather.make_weather(cfg).equals(wx)
def _use(cfg, monkeypatch, tmp_path, source, name): monkeypatch.setattr(weather, "ROOT", tmp_path); cfg["weather"] |= dict(source=source, file=name, file_year=2023); return cfg
def _pvgis(path, wx, drop=0, slope_ground=0.0):
    head = ["Latitude (decimal degrees):\t53.000", "Longitude (decimal degrees):\t-1.250", "Elevation (m):\t60", "Radiation database:\tPVGIS-SARAH3", "", "", "Slope: 0 deg.", "Azimuth: 0 deg.", "", "time,Gb(i),Gd(i),Gr(i),H_sun,T2m,WS10m,Int"]
    t = pd.date_range("2023-01-01 00:10", periods=8760 - drop, freq="h"); b = (wx["ghi"] - wx["dhi"]).to_numpy()
    path.write_text("\n".join(head + [f"{a:%Y%m%d:%H%M},{b[i]:.4f},{wx['dhi'].iloc[i]:.4f},{slope_ground},0.0,{wx['t_air'].iloc[i]:.2f},3.0,0.0" for i, a in enumerate(t)] + ["", "Gb(i): beam", ""]), encoding="utf-8")
def test_pvgis_loader_round_trip(cfg, wx, tmp_path, monkeypatch):
    _pvgis(tmp_path / "p.csv", wx); d = weather.load_weather(_use(cfg, monkeypatch, tmp_path, "pvgis_hourly", "p.csv"))
    assert len(d) == 8760 and d["ghi"].sum() == pytest.approx(wx["ghi"].sum(), rel=1e-5) and d["t_air"].mean() == pytest.approx(wx["t_air"].mean(), abs=0.01)
def test_incomplete_pvgis_file_is_rejected(cfg, wx, tmp_path, monkeypatch):
    _pvgis(tmp_path / "p.csv", wx, drop=48)
    with pytest.raises(ValueError, match="8,760"): weather.load_weather(_use(cfg, monkeypatch, tmp_path, "pvgis_hourly", "p.csv"))
def test_tilted_pvgis_file_is_rejected(cfg, wx, tmp_path, monkeypatch):
    _pvgis(tmp_path / "p.csv", wx, slope_ground=2.0)
    with pytest.raises(ValueError, match="horizontal"): weather.load_weather(_use(cfg, monkeypatch, tmp_path, "pvgis_hourly", "p.csv"))
def test_epw_loader_round_trip(cfg, wx, tmp_path, monkeypatch):
    lines = ["LOCATION,Test,ENG,GBR,SYN,033540,53.0,-1.25,0.0,60.0"] + [f"HEADER{i}" for i in range(2, 9)]
    for t, q in wx.iterrows():
        v = ["9999"] * 35; v[:5] = [str(t.year), str(t.month), str(t.day), str(t.hour + 1), "60"]; v[5] = "src"; v[6] = f"{q.t_air:.3f}"; v[13], v[14], v[15] = f"{q.ghi:.3f}", f"{q.dni:.3f}", f"{q.dhi:.3f}"; lines.append(",".join(v))
    (tmp_path / "e.epw").write_text("\n".join(lines) + "\n"); d = weather.load_weather(_use(cfg, monkeypatch, tmp_path, "epw", "e.epw"))
    assert d["ghi"].sum() == pytest.approx(wx["ghi"].sum(), rel=1e-4) and np.corrcoef(d["ghi"], wx["ghi"])[0, 1] > 0.9999
def _cams(path, wx, years=(2020, 2021, 2022), step="0 year 0 month 0 day 1 h 0 min 0 s", lat=53.0, gap=0, scale=(1.0, 1.1, 0.9)):
    """A file in the layout of the Atmosphere Data Store download, filled with synthetic values."""
    out = ["# Coding: utf-8", "# Title: CAMS Radiation Service", f"# Latitude (positive North, ISO 19115): {lat:.4f}", "# Longitude (positive East, ISO 19115): -1.2500", "# Altitude (m): 60.00", "# Time reference: Universal time (UT)", f"# Summarization (integration) period: {step}", "#",
           "# Observation period;TOA;Clear sky GHI;Clear sky BHI;Clear sky DHI;Clear sky BNI;GHI;BHI;DHI;BNI;Reliability"]; doy = {(t.month, t.day, t.hour): q for t, q in zip(wx.index, wx.itertuples())}
    for y, k in zip(years, scale):
        for i, t in enumerate(pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")):
            if y == years[-1] and i < gap: continue
            q = doy[(t.month, 28 if (t.month, t.day) == (2, 29) else t.day, t.hour)]; f = lambda a: a.strftime("%Y-%m-%dT%H:%M:%S.0")
            out.append(f"{f(t)}/{f(t + pd.Timedelta(hours=1))};0;0;0;0;0;{k*q.ghi:.4f};{k*(q.ghi-q.dhi):.4f};{k*q.dhi:.4f};{k*q.dni:.4f};1.0")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
def _use_cams(cfg, monkeypatch, tmp_path): ref = weather.reference(); monkeypatch.setattr(weather, "reference", lambda: ref); c = _use(cfg, monkeypatch, tmp_path, "cams", "c.csv"); c["weather"]["file_year"] = None; return c
def test_cams_loader_reads_every_year_and_picks_the_middle_one(cfg, wx, tmp_path, monkeypatch):
    _cams(tmp_path / "c.csv", wx); c = _use_cams(cfg, monkeypatch, tmp_path); y = weather.load_cams_years(c); assert sorted(y) == [2020, 2021, 2022] and all(len(d) == 8760 for d in y.values()) and weather.representative_year(y) == 2020
    d = weather.load_weather(c); assert d["ghi"].sum() == pytest.approx(wx["ghi"].sum(), rel=1e-5) and d["dni"].sum() == pytest.approx(wx["dni"].sum(), rel=1e-5) and (d.index == wx.index).all()
def test_cams_incomplete_year_is_skipped(cfg, wx, tmp_path, monkeypatch):
    _cams(tmp_path / "c.csv", wx, gap=24); assert sorted(weather.load_cams_years(_use_cams(cfg, monkeypatch, tmp_path))) == [2020, 2021]
@pytest.mark.parametrize("change, message", [(dict(step="0 year 0 month 1 day 0 h 0 min 0 s"), "download 1 hour"), (dict(lat=35.7), "not the study site")])
def test_wrong_cams_file_is_rejected(cfg, wx, tmp_path, monkeypatch, change, message):
    _cams(tmp_path / "c.csv", wx, years=(2021,), scale=(1.0,), **change)
    with pytest.raises(ValueError, match=message): weather.load_weather(_use_cams(cfg, monkeypatch, tmp_path))
def test_unknown_weather_source(cfg):
    cfg["weather"] |= dict(source="guess", file="x.csv")
    with pytest.raises(ValueError, match="unknown weather source"): weather.load_weather(cfg)

# layout, shading and schedule
def test_no_module_overlaps_anything(cfg):
    for kind in ("south", "east_west"):
        p = np.array([q[:4] for q in layout.place(cfg, kind)]); x0, y0 = p[:, 0], p[:, 1]; x1, y1 = x0 + p[:, 2], y0 + p[:, 3]
        s = cfg["roof"]["edge_setback_m"]; assert x0.min() >= s - 1e-9 and y0.min() >= s - 1e-9 and x1.max() <= 120 - s + 1e-9 and y1.max() <= 75 - s + 1e-9
        for i in range(len(p)): assert ((x0 < x1[i] - 1e-6) & (x1 > x0[i] + 1e-6) & (y0 < y1[i] - 1e-6) & (y1 > y0[i] + 1e-6)).sum() == 1
        for _, ox, oy, w, d in cfg["roof"]["obstructions"]: assert not ((x0 < ox + w) & (x1 > ox) & (y0 < oy + d) & (y1 > oy)).any()
def test_row_shading_matches_pvlib(cfg):
    L, t, gap = 1.134, 10.0, 0.8165; e = np.linspace(1, 60, 60); az = np.linspace(100, 260, 60)
    ref = pvlib.shading.shaded_fraction1d(90 - e, az, axis_azimuth=90.0, shaded_row_rotation=t, collector_width=L, pitch=gap + L * np.cos(np.radians(t)))
    np.testing.assert_allclose(energy.beam_shaded_fraction(L, t, gap, e, az, 180.0), ref, atol=1e-6)
def test_box_shadow_by_hand(cfg):
    """Stair core 3.0 m, module centre 0.25 m: at 45 degrees elevation from the south the shadow is 2.75 m long."""
    xy = np.array([[59.0, 73.0 + 2.7], [59.0, 73.0 + 2.8], [59.0, 67.0]]); s = shading.shaded(cfg, xy, np.array([45.0]), np.array([180.0]))[0]
    assert list(s) == [True, False, False]
def test_schedules(cfg, res):
    for kind, k in res["configurations"].items():
        r = pd.read_csv(R / f"string_schedule_{kind}.csv"); assert r["modules"].sum() == k["modules"] == len(pd.read_csv(R / f"modules_{kind}.csv")) and r["string"].is_unique
        assert (r["checks_passed"] == r["checks_total"]).all() and r["inverter"].nunique() == k["inverters"]; g = r.groupby(["inverter", "mppt"]); assert g.size().max() <= 2 and (g["facing"].nunique() == 1).all() and np.ptp(r.groupby("inverter").size().to_numpy()) <= 1
def test_too_few_inverter_inputs(cfg, wx):
    with pytest.raises(el.DesignError, match="more strings than inputs"): schedule.build(cfg, wx, "south", 4)

# energy and money
def test_loss_walk_never_increases(res):
    for k in res["configurations"].values(): v = list(k["loss_walk_mwh"].values()); assert all(a >= b - 1e-9 for a, b in zip(v, v[1:]))
def test_minutes_keep_the_hourly_mean_and_stay_physical():
    kc = np.linspace(0.05, 1.05, 200); f = subhourly.minute_factors(kc, np.random.default_rng(1)); np.testing.assert_allclose(f.mean(1), 1, rtol=1e-12); assert (f * kc[:, None]).max() < 1.35
def test_demand_reconciles(res):
    d = res["demand"]; h = pd.read_csv(R / "hourly.csv")["load_kw"]; assert d["annual_mwh"] == pytest.approx(h.sum() / 1000, rel=1e-6) and d["peak_kw"] == pytest.approx(h.max(), abs=0.01)
    for k in ("by_day_type", "by_shift", "by_season"): assert sum(q["mwh"] for q in d[k].values()) == pytest.approx(d["annual_mwh"]) and sum(q["hours"] for q in d[k].values()) == 8760
def test_export_cap_balance(res):
    for q in res["export_study"]: assert q["self_used_mwh"] + q["export_mwh"] + q["curtailed_mwh"] == pytest.approx(res["configurations"][res["selected"]]["balance"]["available_mwh"], abs=1e-3)
def test_p90_is_below_p50_and_reacts_to_measured_years(cfg):
    from pvdesign.uncertainty import exceedance
    a = exceedance(cfg, 800.0); b = exceedance(cfg, 800.0, {y: 800.0 + 2 * (y - 2018) for y in range(2014, 2023)}); assert a["p90_single_year_mwh"] < a["p90_horizon_mwh"] < 800 and a["interannual_status"] == "assumed" and b["interannual_status"] == "measured" and b["interannual_sigma"] < 0.01
def test_full_roof_beats_selected_in_every_test(res): assert all(q["full_roof_npv_gbp"] > q["selected_npv_gbp"] for q in res["full_roof_decision"]["head_to_head"])
def test_breakeven_gives_zero_npv(cfg, res):
    k = res["configurations"][res["selected"]]; b = k["balance"]; t = finance.cash_flow(cfg, k["capex_gbp"], k["dc_kwp"], 8, b["self_used_mwh"] * k["subhourly_factor"], b["export_mwh"] * k["subhourly_factor"], k["finance"]["base"]["breakeven_delivered_p"], 5.05); assert abs(t["discounted"].sum()) < 1

# evidence
def _pvsyst(): sys.path.insert(0, str(ROOT / "04_simulation")); import compare_pvsyst; return compare_pvsyst
def test_pvsyst_agrees_within_the_limits_fixed_beforehand():
    out = _pvsyst().compare(); assert out["passed"] and set(out["designs"]) == {"south", "east_west_full"} and _pvsyst().LIMITS == {"GlobHor": 0.02, "GlobInc": 0.03, "specific_yield": 0.05}
def test_pvsyst_comparison_is_current(res): assert json.loads((ROOT / "09_validation/pvsyst_comparison.json").read_text(encoding="utf-8"))["run_id"] == res["run_id"]
@pytest.mark.parametrize("design, pdf", [("south", "PVsyst_report_south.pdf"), ("east_west_full", "PVsyst_report_full_roof.pdf")])
def test_pvsyst_table_matches_the_native_report(design, pdf):
    import pymupdf
    t = " ".join(p.get_text() for p in pymupdf.open(ROOT / "08_reports" / pdf)); assert "PVsyst V8.1.8" in t and "JAM72-S30-550-MR" in t and "SUN2000-100KTL-M2-400Vac" in t
    for r in csv.DictReader((ROOT / "04_simulation/pvsyst_results.csv").open(encoding="utf-8")):
        if r["design"] == design: assert r["report_text"] in t, r
def test_results_are_not_stale(res): assert res["run_id"] == run_id(), "code or inputs changed: rerun run_study.py"
def test_independent_check(): assert subprocess.run([sys.executable, str(ROOT / "09_validation/independent_check.py")], capture_output=True).returncode == 0
def _calculated(name, sheet, cell):
    from openpyxl import load_workbook
    p = ROOT / "03_calculations" / name; wb = load_workbook(p, data_only=True)
    if wb[sheet][cell].value is None: pytest.skip("workbook not recalculated yet: open and save it in Excel")
    bad = [(w.title, c.coordinate, c.value) for w in wb for row in w.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("#")]; assert not bad
    return wb
def test_string_workbook_agrees(res):
    wb = _calculated("P01_string_and_feeder_check.xlsx", "Calculations", "C4"); c = wb["Calculations"]
    for cell, v in (("C4", res["string"]["voc_cold_v"]), ("C5", res["string"]["vmp_hot_v"]), ("C14", res["configurations"]["south"]["ac_feeder"]["dv_v"])): assert c[cell].value == pytest.approx(v, rel=1e-3)
    assert wb["Checks"]["E13"].value == "PASS"
@pytest.mark.parametrize("suffix", ["south", "full_roof"])
def test_cable_workbook_agrees(suffix):
    wb = _calculated(f"P01_cable_and_string_schedule_{suffix}.xlsx", "Checks", "C4"); assert all(r[0].value == "PASS" for r in wb["Checks"]["D4:D13"] if r[0].value)
@pytest.mark.parametrize("suffix, name", [("south", "south"), ("full_roof", "east_west_full")])
def test_finance_workbook_agrees(res, suffix, name):
    wb = _calculated(f"P01_finance_and_boq_{suffix}.xlsx", "Results", "C4"); r = wb["Results"]; k = res["configurations"][name]["finance"]
    for col, case in zip("BCD", ("low", "base", "high")):
        assert r[f"{col}4"].value == pytest.approx(k[case]["npv_gbp"], rel=1e-3) and r[f"{col}5"].value == pytest.approx(k[case]["irr"], rel=1e-3) and r[f"{col}6"].value == pytest.approx(k[case]["payback_years"], rel=1e-3) and r[f"{col}7"].value == pytest.approx(k[case]["breakeven_delivered_p"], rel=1e-3)
def test_dashboard_runs():
    st = pytest.importorskip("streamlit.testing.v1"); a = st.AppTest.from_file(str(ROOT / "06_source_code/dashboard.py"), default_timeout=60).run(); assert not a.exception and len(a.metric) >= 4
