"""Interactive results: streamlit run 06_source_code/dashboard.py   Reads 07_results only, so it always shows the last study run."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pvdesign import energy, finance
from pvdesign.config import ROOT, load_config, run_id

R = ROOT / "07_results"; BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#8a8a8a"; NAMES = {"south": "South", "east_west": "East-west", "east_west_full": "East-west, full roof"}
st.set_page_config(page_title="Rooftop PV design", layout="wide"); cfg = load_config(); res = json.loads((R / "summary.json").read_text(encoding="utf-8")); LABEL = {n: f"{t}, {res['configurations'][n]['dc_kwp']:,.0f} kWp" for n, t in NAMES.items()}

@st.cache_data
def hourly(rid: str) -> pd.DataFrame: return pd.read_csv(R / "hourly.csv", index_col=0, parse_dates=True)

st.title("1 MW industrial rooftop PV"); st.caption(f"Hypothetical site, {'CAMS satellite' if res['weather']['years'] else 'synthetic'} weather, run {res['run_id']}. Modelled results, not for construction.")
if res["run_id"] != run_id(): st.warning("Code or inputs changed since this run. Run run_study.py again.")
a, b, c, d, e = st.columns(5); kind = a.selectbox("Layout", list(LABEL), index=list(LABEL).index("east_west_full"), format_func=LABEL.get); imp = b.slider("Import price (p/kWh)", 5.0, 40.0, 24.91, 0.1); exp = c.slider("Export price (p/kWh)", 0.0, 15.0, 5.05, 0.05); scale = d.slider("Factory demand (%)", 10, 150, 100, 5); cap = e.slider("Export limit (kW)", 0, 1000, 1000, 50)
df = hourly(res["run_id"]); k = res["configurations"][kind]; pv, load = df[f"pv_{kind}_kw"], df["load_kw"] * scale / 100; bal = energy.site_balance(pv, load, None if cap == 1000 else cap)
h = k["subhourly_factor"]; t = finance.cash_flow(cfg, k["capex_gbp"], k["dc_kwp"], k["inverters"], bal["self_used_mwh"] * h, bal["export_mwh"] * h, imp, exp); m = finance.measures(cfg, t)
for col, (n, v) in zip(st.columns(6), (("Generation used or sold", f"{bal['generation_mwh']*h:,.0f} MWh"), ("Self-consumption", f"{bal['self_consumption']:.1%}"), ("Self-sufficiency", f"{bal['self_sufficiency']:.1%}"), ("NPV", f"£{m['npv_gbp']/1000:,.0f}k"), ("IRR after tax", f"{m['irr']:.1%}" if m["irr"] is not None else "none"), ("Payback", f"{m['payback_years']:.1f} years" if m["payback_years"] else "not reached"))): col.metric(n, v)
st.caption("Self-consumption is the share of generation used on site. Self-sufficiency is the share of demand met by solar.")
used = np.minimum(pv, load); spare = pv - used; sold = spare if cap == 1000 else np.minimum(spare, cap); month = pd.DataFrame({"Used on site": used, "Exported": sold, "Curtailed": spare - sold}).groupby(df.index.month).sum() * h / 1000
L, Rr = st.columns(2); names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(); style = dict(template="plotly_white", height=360, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.15))
f = go.Figure([go.Bar(name=n, x=names, y=month[n], marker_color=c, hovertemplate="%{y:.1f} MWh") for n, c in zip(month, (BLUE, ORANGE, GREY))]); f.update_layout(barmode="stack", title="Monthly solar energy (MWh)", **style); L.plotly_chart(f, width="stretch")
f = go.Figure(go.Scatter(x=t.index, y=t["cumulative"], line=dict(color=BLUE, width=2), hovertemplate="Year %{x}: £%{y:,.0f}")); f.add_hline(y=0, line_color=GREY); f.update_layout(title="Cumulative cash after tax (£)", **style); Rr.plotly_chart(f, width="stretch")
day = st.date_input("Day to inspect (UTC)", df.index[171 * 24].date(), min_value=df.index[0].date(), max_value=df.index[-1].date()); x = df.index.date == day
f = go.Figure([go.Scatter(name="Solar", x=df.index[x], y=pv[x], line=dict(color=ORANGE, width=2)), go.Scatter(name="Demand", x=df.index[x], y=load[x], line=dict(color=BLUE, width=2))]); f.update_layout(title="Solar and demand (kW, hourly mean)", hovermode="x unified", **style); st.plotly_chart(f, width="stretch")
with st.expander("Tables: monthly energy, cash flow and string schedule"): st.dataframe(month.set_axis(names).round(1)); st.dataframe(t.round(0)); st.dataframe(pd.read_csv(R / f"string_schedule_{kind}.csv"))
