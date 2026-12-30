"""Bill of quantities, annual cash flow and investment measures. Nominal GBP, excluding VAT."""
from __future__ import annotations
import pandas as pd
from scipy.optimize import brentq
from .config import ROOT

def rates() -> pd.DataFrame: return pd.read_csv(ROOT / "02_input_data/boq_rates.csv", index_col="item")

def quantities(cfg: dict, strings: list, feeder_m: list[float]) -> dict[str, float]:
    mods = sum(len(s.mods) for s in strings); n = len(feeder_m)
    return {"B01": mods, "B02": mods, "B03": mods, "B04": n, "B05": n, "B06": round(2 * sum(s.length_m for s in strings)), "B07": 2 * len(strings), "B08": round(cfg["cables"]["dc_containment_m_per_string"] * len(strings)), "B09": round(sum(feeder_m)),
            "B10": round(2 * max(feeder_m)), **{f"B{k}": 1 for k in range(11, 18)}}

def bill(q: dict[str, float]) -> tuple[pd.DataFrame, float]:
    r = rates(); b = r.assign(quantity=pd.Series(q)); b["amount_gbp"] = b["quantity"] * b["rate_gbp"]; direct = b.loc["B01":"B17", "amount_gbp"].sum()
    b.loc["B18", ["quantity", "amount_gbp"]] = 1, direct * b.loc["B18", "rate_gbp"] / 100; b.loc["B19", ["quantity", "amount_gbp"]] = 1, direct * b.loc["B19", "rate_gbp"] / 100
    b.loc["B20", ["quantity", "amount_gbp"]] = 1, b.loc["B01":"B19", "amount_gbp"].sum() * b.loc["B20", "rate_gbp"] / 100
    return b, float(b["amount_gbp"].sum())

def cash_flow(cfg: dict, capex: float, kwp: float, n_inv: int, self_mwh: float, export_mwh: float, delivered_p: float, export_p: float, **over: float) -> pd.DataFrame:
    """Year 0 to the horizon. Avoided import and export income are taxed; the owner is assumed to have profits to absorb year-1 relief."""
    f = cfg["finance"] | over; rows = [dict(year=0, avoided_import=0.0, export_income=0.0, opex=0.0, replacement=0.0, capex=-capex, tax=0.0)]
    inv = n_inv * rates().loc["B04", "rate_gbp"] * f["inverter_replacement_share"]
    for y in range(1, f["horizon_years"] + 1):
        d = (1 - f["degradation"]) ** (y - 1)
        a = self_mwh * 10 * d * delivered_p * f["avoidable_share"] * (1 + f["import_price_growth"]) ** (y - 1); e = export_mwh * 10 * d * export_p * (1 + f["export_price_growth"]) ** (y - 1)
        o = -kwp * f["opex_gbp_per_kwp"] * (1 + f["opex_growth"]) ** (y - 1); r = -inv if y == f["inverter_replacement_year"] else 0.0
        relief = capex * f["first_year_allowance"] if y == 1 else 0.0
        rows.append(dict(year=y, avoided_import=a, export_income=e, opex=o, replacement=r, capex=0.0, tax=-(a + e + o + r - relief) * f["tax_rate"]))
    t = pd.DataFrame(rows).set_index("year"); t["net"] = t.sum(axis=1); t["discounted"] = t["net"] / (1 + f["discount_rate"]) ** t.index; t["cumulative"] = t["net"].cumsum()
    return t

def npv(cf: pd.Series, r: float) -> float: return float((cf / (1 + r) ** cf.index).sum())

def measures(cfg: dict, t: pd.DataFrame) -> dict:
    cf = t["net"]; pos = t.index[t["cumulative"] >= 0]; y = int(pos[0]) if len(pos) else None
    pay = y - 1 + -t["cumulative"][y - 1] / cf[y] if y else None; g = lambda r: npv(cf, r)
    irr = brentq(g, -0.5, 1.0) if g(-0.5) * g(1.0) < 0 else None
    return dict(npv_gbp=float(t["discounted"].sum()), irr=irr, payback_years=pay)

def breakeven_delivered_p(cfg: dict, export_p: float, **kw) -> float:
    """Average delivered import price at which NPV is zero, with the export price held."""
    return float(brentq(lambda p: cash_flow(cfg, delivered_p=p, export_p=export_p, **kw)["discounted"].sum(), 0.0, 100.0))
