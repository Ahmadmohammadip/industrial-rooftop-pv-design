# 1 MW industrial rooftop solar PV design

![Cover](07_results/cover.png)

**Which array layout, inverter count and export arrangement should a factory owner choose, and does the investment hold up?**

Independent simulation study of a hypothetical 120 m x 75 m roof in the East Midlands, Great Britain.

<!-- results:start -->
Weather: Copernicus CAMS satellite data, 2016 to 2025. Costs are assumed. Not for construction.

## Answer

- **Fill the roof if the structure can carry it:** 1,346 kWp of east-west modules on nine 100 kW inverters. It stays below 1 MW of inverters and adds £274k of NPV over the best 1 MWp design.
- **If the roof cannot carry it, build south-facing rows:** 926 kWp on eight inverters. Both designs are complete to the same level.
- **It pays under all three tariff cases:** full-roof IRR 19 to 30 % after tax, payback 3.2 to 5.2 years, break-even import price about 9 p/kWh.
- **Export capacity is worth little.** A 200 kW limit costs £14k of NPV over 25 years.
- **The advantage depends on factory demand.** At a quarter of the assumed demand the full roof leads by only £12k.

| Result, run `P01-9177a7f31f` | East-west, full roof | South, 1 MWp target | East-west, 1 MWp target |
|---|---|---|---|
| DC capacity (kWp) | 1,346.40 | 925.65 | 991.10 |
| Inverters; maximum output (kW) | 9; 990 | 8; 880 | 8; 880 |
| Modules used, of positions that fit | 2,448 of 2,510 | 1,683 of 1,717 | 1,802 of 2,510 |
| Energy at LV panel (MWh/yr) | 1,160 | 885 | 871 |
| P90, 25-year average (MWh/yr) | 1,073 | 815 | 806 |
| Specific yield (kWh/kWp) | 861 | 956 | 878 |
| Self-consumption, share of generation | 91.2 % | 94.3 % | 94.4 % |
| Self-sufficiency, share of demand | 21.6 % | 16.8 % | 16.5 % |
| Capital cost (assumed rates) | £818k | £657k | £678k |
| NPV, base tariff | £1,268k | £994k | £947k |
| IRR after tax, base tariff | 25.5 % | 25.1 % | 24.0 % |

A second, separate program repeats 68 results. All pass.
<!-- results:end -->

![Layouts](07_results/fig_layouts.png)

![Decision](07_results/fig_decision.png)

![Dashboard](07_results/fig_dashboard.png)

## Run it

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python 06_source_code\run_study.py
python 09_validation\independent_check.py
python -m pytest -q 09_validation
streamlit run 06_source_code\dashboard.py
```

The study takes about 40 seconds. `python 06_source_code\build_all.py` rebuilds and tests everything in order: results, independent check, workbooks, drawings, figures and reports. Workbook results and PDF reports need LibreOffice; without it, open and save the workbooks in Excel.

### Weather

`02_input_data/cams_53.0_-1.25_2016-2025.csv.gz` is an unmodified, compressed CAMS solar radiation time series (all-sky, 1 hour, universal time) for 53.0, -1.25. Generated using Copernicus Atmosphere Monitoring Service information 2026, licence CC BY 4.0. The design year is 2019, the real year nearest the ten-year mean, scaled by 0.990 to match it. To use another file, change `weather` in `config.yaml` and run `build_all.py`. CAMS, PVGIS hourly and EPW files load.

## Verification

- The second program uses neither pvlib nor the design code. It covers all three designs: the whole loss chain (0.1 % apart), cable ratings, fault levels, cash flows, P90 and the raw CAMS file.
- It found a real error in revision B: the first one-minute cloud model overstated clipping eightfold. The model was corrected and the tolerance kept.
- 43 automated tests cover limits, schedules, weather file loading, bad inputs, workbooks and the dashboard.
- **PVsyst 8.1.8 gives the same yields:** 883 against 861 kWh/kWp for the full roof and 966 against 956 for south, inside the 5 % limit fixed beforehand. Most of the full-roof gap is clipping inside the hour, which hourly PVsyst runs cannot see.
- Weather choice: a simple 35° test system gives 994 kWh/kWp with CAMS and 904 with the older CIBSE table. PVGIS publishes 970 for Nottingham.

## Limitations

- Irradiation is satellite data, not a site measurement, and is 8 % above the CIBSE table for 2002 to 2011. Air temperature and wind are assumed.
- All unit rates are assumed. No quotation was obtained.
- Roof structure, wind, ballast and fire access are not checked. The full roof has large module blocks without walkways.
- The inverter maker has not confirmed 1.5 times DC loading, and 990 kW leaves only 10 kW below the Type B limit.
- Cable grouping factors and the building voltage limit come from secondary sources. Earth-fault disconnection is not checked.
- The model loses too much to glass reflection and leaves out weak-light efficiency. PVsyst shows the two nearly cancel.
- Drawings are DXF and PDF, made with Python. AutoCAD Electrical 2027 opened all six and its audit found no errors ([record](09_validation/AUTOCAD.md)). DWG files are not included yet.

## Files

| Path | Content |
|---|---|
| `08_reports/` | Feasibility report and two-page summary (Word and PDF), PVsyst reports, video storyboard |
| `05_drawings/` | Roof layout, string plan and single-line diagram for both designs (DXF and PDF) |
| `03_calculations/` | String check; cable schedule, finance and bill of quantities for both designs (Excel formulas) |
| `07_results/` | `summary.json`, hourly series, schedules, cash flows, figures |
| `06_source_code/` | Model, dashboard and document builders |
| `09_validation/` | Independent check and tests |
| `01_design_basis/` | Configuration, assumptions, earthing and lightning concept |
| `02_input_data/`, `10_references/` | Inputs, source register, standards register |
| `04_simulation/` | PVsyst inputs, results and comparison script; AutoCAD handover |

## Licence

Code: MIT. Reports, drawings and results: CC BY 4.0. Weather data: Copernicus, CC BY 4.0. See `LICENSES.md`.
