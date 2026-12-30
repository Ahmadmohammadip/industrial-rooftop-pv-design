# Assumptions, limitations and revision history

`config.yaml` marks every value as SOURCED, ASSUMED or DERIVED. These points affect the result most.

<!-- results:start -->
NPV effects are for the full-roof design, base tariff, run `P01-9177a7f31f`.

| Assumption | Value | Effect if wrong |
|---|---|---|
| Irradiation | CAMS satellite data, 10 years, mean 1,026 kWh/m² | The CIBSE table for 2002 to 2011 gives 948; revision C used it and found 1,075 MWh and GBP 1,146,230 |
| Air temperature | Assumed monthly means | About 0.35 % of energy per kelvin |
| Yield uncertainty | 4.0 % irradiation, 3.0 % model, 2.0 % losses (assumed); 4.3 % year to year (satellite record) | P90 over 25 years is 1,073 MWh against 1,156 at P50 |
| Avoidable share of the import price | 85 % | 70 % lowers NPV by GBP 357,531 |
| Unit rates in the bill of quantities | All assumed | 20 % higher cost lowers NPV by GBP 125,717 |
| Demand | 4,975 MWh/yr, two shifts, 1.2 MW peak | Half the demand lowers NPV by GBP 266,001 |
| Grouping and ambient cable factors | 0.75 (five cables) or 0.77 (four), and 0.91 | Full-roof feeders have 3.7 % rating margin, south 6.5 % |
| Inverter DC loading | 149.6 kWp on 100 kW | If the maker refuses, use ten inverters (Type B) or fewer strings |
| Existing transformer | 1,600 kVA, 6 % | Sets the 43.9 kA fault level and the breaker duty |
| Breaker clearing time | 0.05 s | The cable allows at most 0.096 s; a first check at 0.1 s failed |
| Rooftop plant heights | 2.0 m HVAC, 3.0 m stair core | Plant shading is small (0.1 %) unless equipment is much taller |
| Constant inverter efficiency | 98.4 % | Low-light losses are understated |
| Annual investment allowance | Available to the owner | Half relief lowers NPV by GBP 94,666 |
<!-- results:end -->

## Not checked

Roof structure, wind uplift, ballast, snow and waterproofing. Array mass is about 11 kg/m² for modules alone and roughly 23 to 36 kg/m² with mounting and ballast, per square metre of module (assumed). Also open: earth-fault loop and disconnection times, touch voltage, lightning risk assessment, fire strategy and insurer requirements, planning, glare, asbestos, power quality, availability, half-hourly tariff shape, business rates and finance costs.

## Revision history

| Rev | Date | Run | Change |
|---|---|---|---|
| A | 2026-12-27 | P01-b3e10b247b | Baseline: 18-module strings, one representative cable each side |
| B | 2026-12-30 | P01-1e96b27470 | 17-module strings from a sourced minimum temperature; weather split calibrated; rooftop plant shading; two inverter stations; every string and feeder scheduled; protection, export, sub-hourly clipping and finance added |
| C | 2026-12-30 | P01-a47fecf89a | Full-roof east-west design completed; strings balanced between inverter frames; all energy and money net of clipping inside the hour; P50/P90; CAMS loader |
| D | 2026-12-30 | See `07_results/summary.json` | Ten years of CAMS satellite irradiation replace the synthetic year; year-to-year spread taken from those years; weather cross-check against PVGIS |
| D, addition | 2026-12-30 | Unchanged | Both designs simulated in PVsyst 8.1.8 and compared; no design value changed |
| D, publication | 2026-12-30 | See `07_results/summary.json` | Published monthly irradiation table replaced by CAMS monthly means in the fallback year and tests; results unchanged |

This is an independent educational study. A qualified engineer must review it before any real use.
