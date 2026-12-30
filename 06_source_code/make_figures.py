"""Figures from the same run as summary.json. python 06_source_code/make_figures.py"""
from __future__ import annotations
import json
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd
from pvdesign import layout
from pvdesign.config import ROOT, load_config

BLUE, ORANGE, AQUA, INK, MUTED, GRID, SPARE = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e4e4e4", "#c9c9c9"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GRID, "axes.axisbelow": True})
R = ROOT / "07_results"

def done(fig, name: str, rid: str, note: str = "Simulated, hypothetical site.") -> None:
    fig.text(0.99, 0.008, f"{note} Run {rid}", ha="right", fontsize=8, color=MUTED); fig.savefig(R / name, dpi=160); plt.close(fig)

def roof(a, cfg, name: str, kind: str) -> None:
    r = cfg["roof"]; C = {"S": BLUE, "E": ORANGE, "W": AQUA}; a.add_patch(Rectangle((0, 0), r["width_ew_m"], r["depth_ns_m"], fc="#f6f6f6", ec=MUTED, lw=1))
    for x, y, w, d, _ in layout.place(cfg, kind): a.add_patch(Rectangle((x, y), w, d, fc="none", ec=SPARE, lw=0.4))
    for q in pd.read_csv(R / f"modules_{name}.csv").itertuples(): a.add_patch(Rectangle((q.x, q.y), q.width, q.depth, fc=C[q.facing], ec="white", lw=0.25))
    for _, x, y, w, d in r["obstructions"]: a.add_patch(Rectangle((x, y), w, d, fc="#8a8a8a", ec=INK, lw=0.6))
    a.set(xlim=(-1, 121), ylim=(-1, 76), aspect="equal")

def main() -> None:
    from run_study import FULL, full_roof_config
    cfg = load_config(); fcfg = full_roof_config(cfg); res = json.loads((R / "summary.json").read_text()); rid = res["run_id"]; K = res["configurations"]; S, W = K["south"], K[FULL]; months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(); wx_note = f"Simulated, {res['weather_source'].upper() if res['weather']['years'] else 'synthetic'} weather, hypothetical site."
    fig, ax = plt.subplots(1, 3, figsize=(17, 4.7))
    for a, name, c, t in zip(ax, ("south", "east_west", FULL), (cfg, cfg, fcfg), ("South-facing rows", "East-west, 1 MWp target", "East-west, full roof")):
        roof(a, c, name, "south" if name == "south" else "east_west"); a.set(xlabel="East-west (m)"); k = K[name]; a.set_title(f"{t}: {k['dc_kwp']:,.0f} kWp\n{k['modules']:,} modules of {k['modules_that_fit']:,} positions", loc="left", fontsize=11)
    ax[0].set_ylabel("South-north (m)"); h = [Rectangle((0, 0), 1, 1, fc=c) for c in (BLUE, ORANGE, AQUA, "#8a8a8a")] + [Rectangle((0, 0), 1, 1, fc="none", ec="#aaaaaa")]
    fig.legend(h, ["South-facing", "East-facing", "West-facing", "Plant or inverters", "Empty position"], loc="lower center", ncol=5, frameon=False); fig.tight_layout(rect=(0, 0.07, 1, 1)); done(fig, "fig_layouts.png", rid, "Hypothetical site.")

    df = pd.read_csv(R / "hourly.csv", index_col=0, parse_dates=True); g = df.groupby(df.index.month)[["pv_south_kw", f"pv_{FULL}_kw"]].sum() / 1000; x = np.arange(12)
    fig, a = plt.subplots(figsize=(9.5, 4.4)); a.bar(x - 0.19, g["pv_south_kw"] * S["subhourly_factor"], 0.35, color=BLUE, label=f"South, {S['dc_kwp']:,.0f} kWp"); a.bar(x + 0.19, g[f"pv_{FULL}_kw"] * W["subhourly_factor"], 0.35, color=ORANGE, label=f"East-west full roof, {W['dc_kwp']:,.0f} kWp")
    a.set_xticks(x, months); a.set_ylabel("AC energy at LV panel (MWh)"); a.grid(axis="y", color=GRID, lw=0.8); a.tick_params(length=0); a.set_title("The full roof earns its extra energy from March to September", loc="left", fontsize=12); a.legend(frameon=False, loc="upper right"); fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_monthly.png", rid, wx_note)

    w = W["loss_walk_mwh"]; names = ["Row shading", "Rooftop plant shading", "Reflection", "Temperature", "Soiling, light-induced, mismatch", "DC cables", "Inverter efficiency", "Clipping", "AC feeders"]; v = list(w.values()); lost = [v[i] - v[i + 1] for i in range(9)]; lost[7] += W["hidden_clipping_mwh"]; d = [100 * q / v[i] for i, q in enumerate(lost)]
    fig, a = plt.subplots(figsize=(9.5, 4.2)); a.barh(range(9), d, 0.55, color=BLUE); a.set_yticks(range(9), names); a.invert_yaxis(); a.set_xlabel("Loss at each step (%)"); a.grid(axis="x", color=GRID, lw=0.8); a.tick_params(length=0); a.set_xlim(0, max(d) * 1.22)
    for i, q in enumerate(d): a.text(q + 0.06, i, f"{q:.2f} %   {lost[i]:.1f} MWh", va="center", fontsize=9)
    a.set_title(f"Full roof: {v[0]:,.0f} MWh on the array plane becomes {W['annual_energy_mwh']:,.0f} MWh at the LV panel", loc="left", fontsize=12); fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_losses.png", rid, wx_note)

    fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.3))
    for a, key, n, t in zip(ax, ("dcac_sweep", "full_roof_sweep"), (S["inverters"], W["inverters"]), ("South layout", "Full-roof east-west")):
        s = pd.DataFrame(res[key]); xs = np.arange(len(s)); a.bar(xs, s.npv_base_gbp / 1000, 0.5, color=[BLUE if q == n else "#a9c9f0" for q in s.inverters]); a.set_ylim(0, 1.27 * max(q["npv_base_gbp"] for z in ("dcac_sweep", "full_roof_sweep") for q in res[z]) / 1000); a.set_ylabel("Base-case NPV (GBP thousand)"); a.set_title(f"{t}: {n} inverters selected", loc="left", fontsize=11)
        for i, q in s.iterrows(): a.text(i, q.npv_base_gbp / 1000 + 14, f"{q.npv_base_gbp/1000:,.0f}\nclips {q.subhourly_clipping_mwh:.0f} MWh\nType {q.g99_type}", ha="center", fontsize=8.5)
        a.set_xticks(xs, [f"{q.inverters}\nDC/AC {q.dc_ac:.2f}" for q in s.itertuples()]); a.set_xlabel("Inverters"); a.grid(axis="y", color=GRID, lw=0.8); a.tick_params(length=0)
    fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_inverters.png", rid, wx_note)

    hh = res["full_roof_decision"]["head_to_head"]; xs = np.arange(len(hh)); fig, a = plt.subplots(figsize=(10, 4.6)); a.barh(xs - 0.19, [q["selected_npv_gbp"] / 1000 for q in hh], 0.35, color=BLUE, label=f"South, {S['dc_kwp']:,.0f} kWp"); a.barh(xs + 0.19, [q["full_roof_npv_gbp"] / 1000 for q in hh], 0.35, color=ORANGE, label=f"East-west full roof, {W['dc_kwp']:,.0f} kWp")
    for i, q in enumerate(hh): a.text(q["selected_npv_gbp"] / 1000 + 10, i - 0.19, f"{q['selected_npv_gbp']/1000:,.0f}", va="center", fontsize=8.5); a.text(q["full_roof_npv_gbp"] / 1000 + 10, i + 0.19, f"{q['full_roof_npv_gbp']/1000:,.0f}", va="center", fontsize=8.5)
    a.set_yticks(xs, [q["test"] for q in hh]); a.invert_yaxis(); a.set_xlabel("NPV (GBP thousand)"); a.grid(axis="x", color=GRID, lw=0.8); a.tick_params(length=0); a.legend(frameon=False, loc="lower right"); a.set_title("The full roof leads in every test, but the lead vanishes if factory demand collapses", loc="left", fontsize=12); fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_decision.png", rid, "Modelled, assumed costs.")

    fig, a = plt.subplots(figsize=(9.5, 4.4)); tone = {"low": ORANGE, "base": BLUE, "high": AQUA}
    for c, col in tone.items(): t = pd.read_csv(R / f"cashflow_{FULL}_{c}.csv"); a.plot(t.year, t.cumulative / 1e6, color=col, lw=2); f = W["finance"][c]; a.text(25.3, t.cumulative.iloc[-1] / 1e6, f"{c.capitalize()}: IRR {f['irr']*100:.0f} %,\npayback {f['payback_years']:.1f} yr", va="center", fontsize=9)
    a.axhline(0, color=MUTED, lw=1); a.set_xlim(0, 31); a.set_xticks(range(0, 26, 5)); a.set_xlabel("Year"); a.set_ylabel("Cumulative cash (GBP million, after tax)"); a.grid(axis="y", color=GRID, lw=0.8); a.tick_params(length=0); a.set_title("Full roof: all three tariff cases pay back within six years", loc="left", fontsize=12); fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_cash.png", rid, "Modelled, assumed costs.")

    q = res["sensitivity_full_roof"][::-1]; base = W["finance"]["base"]["npv_gbp"] / 1000; fig, a = plt.subplots(figsize=(10, 5)); lows, highs = [r["low_npv"] / 1000 for r in q], [r["high_npv"] / 1000 for r in q]
    for i, (lo, hi) in enumerate(zip(lows, highs)):
        a.barh(i, lo - base, 0.55, left=base, color=ORANGE); a.barh(i, hi - base, 0.55, left=base, color=BLUE); a.text(min(lo, hi, base) - 8, i, f"{lo:,.0f}", ha="right", va="center", fontsize=8.5)
        if hi > base + 1: a.text(hi + 8, i, f"{hi:,.0f}", ha="left", va="center", fontsize=8.5)
    a.set_yticks(range(len(q)), [r["factor"].replace("Weekday-only plant with little weekend base load / base", "Weekday-only plant / base") for r in q]); a.axvline(base, color=INK, lw=1); a.set_xlim(min(lows) - 150, max(highs) + 130); a.set_xlabel(f"Base-case NPV, full roof (GBP thousand); line = {base:,.0f}"); a.grid(axis="x", color=GRID, lw=0.8); a.tick_params(length=0)
    a.set_title("The import price matters most; no single change makes the project lose money", loc="left", fontsize=12); a.legend([Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc=BLUE)], ["First value", "Second value"], frameon=False, loc="lower right"); fig.tight_layout(rect=(0, 0.03, 1, 1)); done(fig, "fig_sensitivity.png", rid, "Modelled, assumed costs.")

    if res["weather"]["years"]:
        X = res["weather"]; U = W["uncertainty"]; ys = X["years"]; xs = np.arange(len(ys)); fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
        ax[0].bar(xs, [X["ghi_by_year"][str(q)] for q in ys], 0.6, color=BLUE); mean = np.mean(list(X["ghi_by_year"].values())); ax[0].set_ylim(0, 1300); ax[0].set_ylabel("Horizontal irradiation (kWh/m²)"); ax[0].set_title(f"CAMS mean {mean:,.0f}, CIBSE 2002-2011 {X['reference_ghi_kwh_m2']:,.0f}", loc="left", fontsize=11)
        ax[1].bar(xs, [U["yearly_mwh"][str(q)] for q in ys], 0.6, color=BLUE); ax[1].set_ylim(0, 1480); ax[1].set_ylabel("Full-roof energy (MWh)"); ax[1].set_title(f"Mean {U['p50_mwh']:,.0f} MWh; P90 for one year {U['p90_single_year_mwh']:,.0f}", loc="left", fontsize=11)
        for a, m, l, lab in ((ax[0], mean, X["reference_ghi_kwh_m2"], "CIBSE"), (ax[1], U["p50_mwh"], U["p90_single_year_mwh"], "P90")): a.axhline(m, color=INK, lw=1.2, label="Ten-year mean" if len(ys) == 10 else "Mean of all years"); a.axhline(l, color=ORANGE, lw=1.6, ls="--", label=lab); a.set_xticks(xs, ys); a.grid(axis="y", color=GRID, lw=0.8); a.tick_params(length=0); a.legend(frameon=False, loc="upper left", ncol=2)
        fig.tight_layout(rect=(0, 0.04, 1, 1)); done(fig, "fig_weather.png", rid, "Irradiation: Copernicus CAMS. Energy: simulated.")

    n = json.loads((ROOT / "09_validation/independent_check.json").read_text()); assert n["run_id"] == rid and n["all_passed"], "run independent_check.py first"
    fig = plt.figure(figsize=(12.8, 7.2), facecolor="#0f2740"); a = fig.add_axes((0.42, 0.12, 0.55, 0.62)); a.set_facecolor("#0f2740"); roof(a, fcfg, FULL, "east_west"); a.axis("off"); f = W["finance"]
    fig.text(0.05, 0.86, "1 MW industrial rooftop solar PV design", color="white", fontsize=27, fontweight="bold"); fig.text(0.05, 0.80, "Three layouts compared, two fully designed, one investment decision", color="#c9d6e4", fontsize=16)
    for i, (b, t) in enumerate(((f"{W['dc_kwp']:,.0f} kWp", f"{W['modules']:,} modules on {W['inverters']} inverters"), (f"{W['annual_energy_mwh']:,.0f} MWh/yr", "at the LV panel, simulated"), (f"{f['low']['irr']*100:.0f}-{f['high']['irr']*100:.0f} % IRR", "across three tariff cases, modelled"), (f"{n['count']} checks", "passed by a second, separate model"))): fig.text(0.05, 0.64 - i * 0.145, b, color="white", fontsize=25, fontweight="bold"); fig.text(0.05, 0.60 - i * 0.145, t, color="#c9d6e4", fontsize=13)
    fig.text(0.05, 0.05, "Independent simulation study of a hypothetical site. Not for construction.", color="#c9d6e4", fontsize=11); fig.savefig(R / "cover.png", dpi=125, facecolor=fig.get_facecolor()); plt.close(fig)

if __name__ == "__main__": main()
