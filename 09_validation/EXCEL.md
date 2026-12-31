# Workbooks in Microsoft Excel

31 December 2026, Microsoft Excel 16.0, run `P01-9177a7f31f`. Copies of all five workbooks were opened, every formula was rebuilt with Ctrl+Alt+Shift+F9, and the copies were saved. A script then compared Excel's values with the values in `03_calculations/`, which LibreOffice calculated.

| Workbook | Formulas | Same value | Largest relative difference | Errors |
|---|---|---|---|---|
| `P01_cable_and_string_schedule_full_roof.xlsx` | 986 | 986 | 3 x 10⁻¹⁵ | 0 |
| `P01_cable_and_string_schedule_south.xlsx` | 710 | 710 | 3 x 10⁻¹⁵ | 0 |
| `P01_finance_and_boq_full_roof.xlsx` | 738 | 738 | 1 x 10⁻¹³ | 0 |
| `P01_finance_and_boq_south.xlsx` | 738 | 738 | 7 x 10⁻¹⁴ | 0 |
| `P01_string_and_feeder_check.xlsx` | 46 | 46 | 3 x 10⁻¹⁵ | 0 |

The six "FAIL" cells in each cable schedule belong to smaller cable sizes that were tested and rejected.
