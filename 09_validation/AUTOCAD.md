# AutoCAD check

AutoCAD Electrical 2027 (release 26.0), 31 December 2026, Windows. The owner started the script on his own computer.

Each DXF was opened, checked with `AUDIT` and saved as a 2018-format DWG. Each DWG was then read with a second program (LibreDWG) and its entities were counted by type and compared with the DXF.

| Drawing | Entities | Errors found | Objects erased | DWG entity count |
|---|---:|---:|---:|---|
| RT-DWG-101_roof_layout | 3,498 | 0 | 0 | Same as DXF |
| RT-DWG-102_string_plan | 3,873 | 0 | 0 | Same as DXF |
| RT-DWG-111_roof_layout | 5,059 | 0 | 0 | Same as DXF |
| RT-DWG-112_string_plan | 5,586 | 0 | 0 | Same as DXF |
| RT-DWG-201_single_line_diagram | 297 | 0 | 0 | Same as DXF |
| RT-DWG-211_single_line_diagram | 323 | 0 | 0 | Same as DXF |

## Limits

- The audit checks the file structure. It does not check the engineering.
- The entity count compares numbers by type, not positions or text.
- The DWG files are not in this repository yet. AutoCAD stores the Windows account name and the folder path in them, so they will be saved again from a neutral folder first.
- The drawings were made with Python (ezdxf), not drawn by hand in AutoCAD.
