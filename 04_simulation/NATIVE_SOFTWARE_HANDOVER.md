# Native software: PVsyst and AutoCAD

| Software | Status |
|---|---|
| PVsyst 8.1.8 | Run on 30 December 2026 for both designs. Reports: `08_reports/PVsyst_report_south.pdf`, `PVsyst_report_full_roof.pdf` |
| AutoCAD Electrical 2027 | Run on 31 December 2026: six drawings opened and audited, no errors. Record: `09_validation/AUTOCAD.md`. The A1 plot comparison below is still open |

## PVsyst inputs

Import `P01_CAMS_PVsyst_standard.csv` with the format "PVsyst Standard". It holds the study's design year: CAMS 2019 scaled by 0.990 to the ten-year mean, UTC, with assumed air temperature.

| Item | South | Full roof, east-west |
|---|---|---|
| Field type | Unlimited sheds, 10°, pitch 1.933 m, width 1.134 m, 36 rows | Domes, 10°, azimuth -90° and +90° |
| Module (PVsyst database) | JAM72-S30-550-MR | Same |
| Inverter (PVsyst database) | SUN2000-100KTL-M2-400Vac, 8 units | Same, 9 units, 8 strings of each facing per inverter |
| Strings | 99 of 17 modules | 144 of 17 modules |
| Lowest cell temperature | -18 °C | -18 °C |
| Thermal factor | 20 W/m²K, no wind term | Same |
| Soiling; first-light loss; mismatch; module quality | 2 %; 1.5 %; 1 %; 0 % | Same |
| DC cable loss at STC | 0.58 % | 0.57 % |
| AC cable loss at STC | 1.50 %, equal to the mean 82.8 m feeder at 90 °C | 1.95 %, mean 82.9 m |

PVsyst assumes cooler copper, so the loss was entered and PVsyst shows a longer equivalent cable (106 and 107 m).

## Known differences from the study

- PVsyst uses the Perez sky model and the module's own reflection and weak-light data. The study uses Hay-Davies, plain glass and no weak-light loss.
- Not in PVsyst: shade from rooftop plant, clipping inside the hour and, on the full roof, row shading (0.2 % in the study).
- Warning in both PVsyst runs: clear days look bright against its clear-sky model. Checked: the file was scaled down by 1 %, and no day exceeds 99 % of the clear-sky value that CAMS itself gives.

## Compare

`pvsyst_results.csv` holds the values read from the reports; a test checks each one against the PDF text. Run `python 04_simulation/compare_pvsyst.py`. Limits, fixed before the run: horizontal irradiation 2 %, plane irradiation 3 %, specific yield 5 %.

## AutoCAD

1. Open each of the six DXF files in `05_drawings/`. Units are metres; the single-line diagram is not to scale.
2. Run AUDIT, check text and dimensions, then SAVEAS to a DWG with the same number.
3. Plot at A1 (841 x 594 mm) with 1 unit = 5 mm and compare with the supplied PDF.
