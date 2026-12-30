from __future__ import annotations
import gzip
import hashlib
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]

def load_config(path: Path | None = None) -> dict:
    return yaml.safe_load((path or ROOT / "01_design_basis/config.yaml").read_text(encoding="utf-8"))

def run_id() -> str:
    """Short hash of configuration, inputs and code, so a result can be traced to what produced it."""
    h = hashlib.sha256()
    files = [ROOT / "01_design_basis/config.yaml", ROOT / "02_input_data/irradiation_reference.csv", ROOT / "02_input_data/boq_rates.csv"]
    weather_file = load_config()["weather"]["file"]
    files += sorted((ROOT / "06_source_code/pvdesign").glob("*.py")) + [ROOT / "06_source_code/run_study.py"]
    for f in files:
        h.update(f.read_text(encoding="utf-8").replace("\r\n", "\n").encode())
    if weather_file:                       # content only, so a compressed and a plain copy give the same run ID
        p = ROOT / weather_file; h.update((gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()).replace(b"\r\n", b"\n"))
    return "P01-" + h.hexdigest()[:10]
