"""Rebuild everything in the right order and stop at the first failure: python 06_source_code/build_all.py"""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = ["06_source_code/run_study.py", "09_validation/independent_check.py", "09_validation/weather_cross_check.py", "04_simulation/compare_pvsyst.py", "06_source_code/build_workbook.py", "06_source_code/make_drawings.py", "06_source_code/make_figures.py", "06_source_code/build_docs.py", "06_source_code/build_reports.py"]

if __name__ == "__main__":
    for s in STEPS: print(f"== {s}", flush=True); subprocess.run([sys.executable, str(ROOT / s)], check=True, stdout=subprocess.DEVNULL)
    sys.exit(subprocess.run([sys.executable, "-m", "pytest", "-q", str(ROOT / "09_validation")], cwd=ROOT).returncode)
