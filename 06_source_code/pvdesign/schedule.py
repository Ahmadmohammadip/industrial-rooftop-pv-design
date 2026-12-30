"""Choose module positions, build strings, and allocate every string to an inverter and an MPPT."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import numpy as np
import pandas as pd
from . import electrical, layout, shading

STATIONS = {"W": "INV-W", "E": "INV-E"}

@dataclass
class PvString:
    tag: str; facing: str; station: str; mods: list; length_m: float = 0.0; inverter: str = ""; mppt: int = 0; inp: int = 0

def station_xy(cfg: dict, half: str) -> tuple[float, float]:
    _, x, y, w, d = next(o for o in cfg["roof"]["obstructions"] if o[0] == STATIONS[half])
    return x + w / 2, y

def build(cfg: dict, wx: pd.DataFrame, kind: str, n_inv: int, target_kwp: float | None = None) -> list[PvString]:
    """Strings never cross the central north-south corridor and never mix facings."""
    n, roof = cfg["strings"]["modules_per_string"], cfg["roof"]; mods = layout.place(cfg, kind)
    loss = shading.annual_loss(cfg, wx, mods); W, D = roof["width_ew_m"], roof["depth_ns_m"]
    edge = np.array([min(x, W - x - w, y, D - y - d) for x, y, w, d, _ in mods])
    groups: dict[tuple, list[int]] = {}
    for i, q in enumerate(mods):
        if loss[i] <= cfg["array"]["max_plant_shade_share"]: groups.setdefault(("W" if q[0] < W / 2 else "E", q[4]), []).append(i)
    keys = sorted(groups); room = {k: len(groups[k]) // n for k in keys}
    cap = int((target_kwp or cfg["strings"]["target_dc_kwp"]) * 1000 / (n * cfg["module"]["pmax_w"]))
    take = dict.fromkeys(keys, 0)
    while sum(take.values()) < min(cap, sum(room.values())):          # even split between groups while room lasts
        k = min((k for k in keys if take[k] < room[k]), key=lambda k: take[k]); take[k] += 1
    out: list[PvString] = []
    for k in keys:
        # spare positions are left at the roof edge, where wind uplift is highest and cable runs are longest
        keep = sorted(groups[k], key=lambda i: (-round(edge[i], 1), i))[: take[k] * n]
        lane = (lambda q: round(q[1], 2)) if k[1] == "S" else (lambda q: round(q[0], 2)); along = 0 if k[1] == "S" else 1
        lanes = sorted({lane(mods[i]) for i in keep}); order: list[int] = []
        for j, v in enumerate(lanes):
            order += sorted((i for i in keep if lane(mods[i]) == v), key=lambda i: mods[i][along], reverse=bool(j % 2))
        for s in range(take[k]):
            block = [mods[i] for i in order[s * n:(s + 1) * n]]
            out.append(PvString("", k[1], k[0], block, run_length(cfg, block, k[0])))
    _balance(cfg, out, n_inv); _allocate(cfg, out, n_inv)
    return out

def run_length(cfg: dict, block: list, half: str) -> float:
    """One-way cable length from a string to its inverter frame: mean of both string ends, rectilinear, with slack."""
    sx, sy = station_xy(cfg, half); c = cfg["cables"]
    return float(np.mean([abs(m[0] + m[2] / 2 - sx) + abs(m[1] + m[3] / 2 - sy) for m in (block[0], block[-1])]) * c["route_slack"] + c["dc_termination_m"])

def _balance(cfg: dict, strings: list[PvString], n_inv: int) -> None:
    """Move the cheapest strings between frames until every inverter carries the same load within one string."""
    want = round(len(strings) * ((n_inv + 1) // 2) / n_inv); have = sum(s.station == "W" for s in strings)
    if abs(want - have) <= 1: return
    src, dst = ("E", "W") if want > have else ("W", "E"); faces = sorted({s.facing for s in strings}); left = abs(want - have)
    for i, f in enumerate(faces):
        extra = sorted((run_length(cfg, s.mods, dst) - s.length_m, j) for j, s in enumerate(strings) if s.station == src and s.facing == f); take = left // len(faces) + (i < left % len(faces))
        for _, j in extra[:take]: strings[j].station = dst; strings[j].length_m = run_length(cfg, strings[j].mods, dst)

def _allocate(cfg: dict, strings: list[PvString], n_inv: int) -> None:
    i = cfg["inverter"]; west = (n_inv + 1) // 2; names = {"W": range(1, west + 1), "E": range(west + 1, n_inv + 1)}; serial = 0
    for half, invs in names.items():
        mine = sorted((s for s in strings if s.station == half), key=lambda s: s.facing); dealt = {v: mine[j::len(invs)] for j, v in enumerate(invs)}
        for v, items in dealt.items():
            if len(items) > i["n_mppt"] * i["strings_per_mppt_max"]: raise electrical.DesignError(f"INV-{v:02d}: more strings than inputs")
            pairs = max(0, len(items) - i["n_mppt"]); pool: dict[str, list] = {}
            for s in items: pool.setdefault(s.facing, []).append(s)
            slots: list[list] = []
            for _ in range(pairs):                                   # only strings with the same facing share an MPPT
                f = max(pool, key=lambda f: len(pool[f])); slots.append([pool[f].pop(), pool[f].pop()])
            slots += [[s] for f in sorted(pool) for s in pool[f]]
            for m, slot in enumerate(slots, 1):
                for q, s in enumerate(slot, 1):
                    serial += 1; s.inverter, s.mppt, s.inp, s.tag = f"RT-LV-INV-{v:02d}", m, q, f"RT-DC-STR-{serial:03d}"

def frame(cfg: dict, strings: list[PvString]) -> pd.DataFrame:
    """Schedule with voltage, current and cable checks per string and per MPPT."""
    m = cfg["module"]; c = cfg["cables"]; n = cfg["strings"]["modules_per_string"]
    per = pd.Series([(s.inverter, s.mppt) for s in strings]).value_counts(); r = electrical.resistance_ohm_per_m(cfg, c["dc_string_mm2"])
    rows = []
    for s in strings:
        p = int(per[(s.inverter, s.mppt)]); chk = electrical.string_check(cfg, len(s.mods), p); dv = 2 * s.length_m * r * m["imp_a"]
        rows.append(dict(string=s.tag, inverter=s.inverter, mppt=s.mppt, input=s.inp, station=s.station, facing=s.facing, modules=len(s.mods),
            kwp=len(s.mods) * m["pmax_w"] / 1000, strings_on_mppt=p, voc_cold_v=chk["voc_cold_v"], vmp_hot_v=chk["vmp_hot_v"], mppt_current_a=chk["imp_mppt_a"],
            mppt_isc_design_a=chk["isc_design_mppt_a"], checks_passed=sum(chk["checks"].values()), checks_total=len(chk["checks"]),
            cable_one_way_m=s.length_m, dv_v=dv, dv_frac=dv / (n * m["vmp_v"]), x_start=s.mods[0][0], y_start=s.mods[0][1]))
    return pd.DataFrame(rows).sort_values("string").reset_index(drop=True)
