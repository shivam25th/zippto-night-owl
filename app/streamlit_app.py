"""Zippto Night Owl dashboard.

Run locally:  streamlit run app/streamlit_app.py
On Streamlit Community Cloud, point the app at app/streamlit_app.py.
It reads the cleaned parquet files in data/clean and the result CSVs in outputs,
both written by run_pipeline.py and the analysis scripts.
"""
import re
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
CLEAN, OUT = ROOT / "data" / "clean", ROOT / "outputs"
st.set_page_config(page_title="Zippto Night Owl", layout="wide", page_icon="🌙")

# Colours: Day and Night use the first two slots of a colour blind safe palette.
# Margin uses a diverging red to blue scale with grey at zero.
DAY, NIGHT = "#257de0", "#f47230"
NEG, MID, POS = "#ec4647", "#efefef", "#257de0"
INK, MUTED, GRID = "#191919", "#666666", "#ececec"
DN_COLORS = {"Day": DAY, "Night": NIGHT}
GROUP_COLORS = {"control": "#7a8594", "free_delivery": NIGHT}
DIVERGING = [[0, NEG], [0.5, MID], [1, POS]]

st.markdown("""
<style>
.block-container {padding-top: 1.2rem; padding-bottom: 2rem;}
.hero {background: linear-gradient(120deg, #0e1b3d 0%, #1b2f63 55%, #3b2a5c 100%);
       border-radius: 18px; padding: 26px 30px; color: #fff; margin-bottom: 18px; position: relative; overflow: hidden;}
.hero h1 {color: #fff; font-size: 2.0rem; margin: 0 0 6px 0; font-weight: 750;}
.hero p {color: #d6dcf0; margin: 0; font-size: 1.0rem; max-width: 78%;}
.hero .moon {position: absolute; right: 34px; top: 10px; font-size: 5.2rem; opacity: .9;}
.hero .tag {display: inline-block; background: rgba(255,255,255,.14); padding: 3px 10px; border-radius: 999px;
            font-size: .78rem; margin-right: 6px; margin-top: 12px; color: #fff;}
.kpi {background: #fff; border-radius: 14px; padding: 16px 18px; border: 1px solid #e9ebf2;
      box-shadow: 0 1px 3px rgba(16,24,40,.06); height: 100%;}
.kpi .label {color: #666; font-size: .82rem; font-weight: 600; text-transform: uppercase; letter-spacing: .03em;}
.kpi .value {color: #191919; font-size: 1.75rem; font-weight: 750; margin-top: 2px;}
.kpi .sub {font-size: .82rem; color: #666; margin-top: 4px;}
.kpi .sub b.n {color: #c4520f;} .kpi .sub b.d {color: #1b64be;}
.insight {background: #fff; border-radius: 14px; padding: 16px 18px; border: 1px solid #e9ebf2; height: 100%;}
.insight .big {font-size: 1.5rem; font-weight: 750;}
.insight .txt {color: #444; font-size: .9rem; margin-top: 4px;}
.bad {border-left: 5px solid #ec4647;} .good {border-left: 5px solid #257de0;} .warn {border-left: 5px solid #f2a600;}
.qcard {background: #fff; border-radius: 12px; padding: 14px 16px; border: 1px solid #e9ebf2; margin-bottom: 12px; min-height: 128px;}
.qcard .q {color: #c4520f; font-weight: 750; font-size: .8rem;}
.qcard .t {color: #444; font-size: .86rem; margin: 2px 0 6px 0;}
.qcard .a {color: #191919; font-size: 1.05rem; font-weight: 700;}
div[data-testid="stTabs"] button p {font-size: .98rem; font-weight: 600;}
section[data-testid="stSidebar"] {background: #ffffff; border-right: 1px solid #e9ebf2;}
</style>
""", unsafe_allow_html=True)


def chart(fig, height=None):
    fig.update_layout(template="plotly_white", font=dict(family="sans-serif", size=12, color=INK),
                      title_font=dict(size=15, color=INK), margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#ffffff", hoverlabel=dict(bgcolor="#fff"))
    fig.update_xaxes(showgrid=False, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#c9ccd4")
    if height:
        fig.update_layout(height=height)
    try:
        st.plotly_chart(fig, width="stretch")
    except TypeError:
        st.plotly_chart(fig, use_container_width=True)


def table(df):
    try:
        st.dataframe(df, width="stretch", hide_index=True)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True)


def kpi(col, label, value, sub=""):
    col.markdown(f"<div class='kpi'><div class='label'>{label}</div><div class='value'>{value}</div>"
                 f"<div class='sub'>{sub}</div></div>", unsafe_allow_html=True)


def insight(col, kind, big, txt):
    col.markdown(f"<div class='insight {kind}'><div class='big'>{big}</div><div class='txt'>{txt}</div></div>",
                 unsafe_allow_html=True)


def rupees(x, dp=0):
    return f"₹{x:,.{dp}f}" if x >= 0 else f"−₹{abs(x):,.{dp}f}"


@st.cache_data
def load():
    o = pd.read_parquet(CLEAN / "orders_delivered.parquet")
    o["hour_band"] = o["hour_band"].astype(str)
    o["band"] = o["hour_band"].str[2:]
    return o, pd.read_parquet(CLEAN / "dq_log.parquet"), pd.read_parquet(CLEAN / "dim_customer.parquet")


orders, dq, customers = load()

# Sidebar filters
st.sidebar.markdown("## 🌙 Filters")
period = st.sidebar.radio("Period", ["Since launch (28 Sep)", "Before launch", "All 16 weeks"], index=0)
cities = st.sidebar.multiselect("City", sorted(orders.city.unique()), default=sorted(orders.city.unique()))
bands = st.sidebar.multiselect("Hour band", sorted(orders.hour_band.unique()), default=sorted(orders.hour_band.unique()),
                               format_func=lambda b: b[2:])
wk = st.sidebar.slider("Weeks (week 9 is launch week)", 1, 16, (1, 16))
groups = st.sidebar.multiselect("Experiment group", ["control", "free_delivery"], default=["control", "free_delivery"],
                                format_func=lambda g: "Free delivery" if g == "free_delivery" else "Control")
st.sidebar.caption("All times are IST. Night means orders placed between midnight and 4 AM. "
                   "Every number uses cleaned, delivered orders.")

f = orders[orders.city.isin(cities) & orders.hour_band.isin(bands) & orders.week_num.between(*wk)
           & orders.experiment_group.isin(groups)]
if period.startswith("Since"):
    f = f[f.is_post_launch]
elif period.startswith("Before"):
    f = f[~f.is_post_launch]

st.markdown("""<div class='hero'><div class='moon'>🌙</div>
<h1>Night delivery: burning cash or building a habit?</h1>
<p>Zippto launched midnight to 4 AM delivery in 4 cities and gave free delivery to a random half of users.
Here is what 16 weeks of orders say.</p>
<span class='tag'>316,981 clean orders</span><span class='tag'>4 cities · 28 stores</span>
<span class='tag'>Free delivery A/B test · 42,000 users</span></div>""", unsafe_allow_html=True)

if f.empty:
    st.warning("No orders match these filters. Try widening them in the sidebar.")
    st.stop()

night, day = f[f.day_night == "Night"], f[f.day_night == "Day"]
cust_counts = f.groupby("customer_id").size()


def split(fn, fmt):
    parts = []
    if len(night):
        parts.append(f"Night <b class='n'>{fmt(fn(night))}</b>")
    if len(day):
        parts.append(f"Day <b class='d'>{fmt(fn(day))}</b>")
    return " · ".join(parts)


c = st.columns(6)
kpi(c[0], "Orders", f"{len(f):,}", split(len, lambda v: f"{v:,}"))
kpi(c[1], "GMV", f"₹{f.gmv.sum()/1e6:,.1f}M", f"after refunds ₹{f.net_gmv.sum()/1e6:,.1f}M")
kpi(c[2], "Avg order value", rupees(f.gmv.mean()), split(lambda d: d.gmv.mean(), rupees))
kpi(c[3], "Margin per order", rupees(f.cm.mean(), 1), split(lambda d: d.cm.mean(), lambda v: rupees(v, 1)))
kpi(c[4], "Repeat rate", f"{100*(cust_counts >= 2).mean():.1f}%", "customers with 2+ orders here")
kpi(c[5], "On time", f"{100*f.on_time.mean():.1f}%", split(lambda d: 100 * d.on_time.mean(), lambda v: f"{v:.1f}%"))
st.write("")

tabs = st.tabs(["📈 Overview", "💰 Unit economics", "🔎 Drill down", "🧪 Experiment", "🔮 Bonus",
                "🧹 Data quality", "✅ 12 answers", "💬 Ask the data"])

# Overview
with tabs[0]:
    a, b, cc = st.columns(3)
    post_night = orders[orders.is_post_launch & (orders.day_night == "Night")]
    weekly_loss = post_night.cm.sum() / 8
    insight(a, "bad", f"{rupees(weekly_loss)} a week", "What night delivery loses across all 4 cities after paying for the "
            "night stores. Each order makes ₹48.7 before store cost, but stores cost ₹2,300 a night.")
    insight(b, "warn", "+37% → 0%", "The free delivery lift in night orders, from week 1 to week 8. "
            "It brings orders at first, then fades, while costing ₹25 on every night order.")
    insight(cc, "good", "86% come back", "Night customers who order at night again. "
            "But they do not order more during the day, so the habit stays at night.")
    st.write("")

    w = f.groupby(["week_num", "day_night"]).agg(orders=("order_id", "size"), cm=("cm", "mean")).reset_index()
    l, r = st.columns(2)
    with l:
        fig = px.bar(w, x="week_num", y="orders", color="day_night", color_discrete_map=DN_COLORS,
                     title="Orders per week", labels={"week_num": "Week", "orders": "Orders", "day_night": ""})
        fig.update_traces(marker_line_width=0)
        if wk[0] <= 9 <= wk[1] and not period.startswith("Before"):
            fig.add_vline(x=8.5, line_dash="dot", line_color=MUTED)
            fig.add_annotation(x=8.5, y=1.08, yref="paper", text="night launch", showarrow=False, xanchor="center", font_color=MUTED)
        chart(fig, 360)
    with r:
        fig = px.line(w, x="week_num", y="cm", color="day_night", color_discrete_map=DN_COLORS, markers=True,
                      title="Margin per order by week (₹)", labels={"week_num": "Week", "cm": "₹ per order", "day_night": ""})
        fig.update_traces(line_width=2.5, marker_size=8)
        fig.add_hline(y=0, line_color="#999", line_width=1)
        chart(fig, 360)

    l, r = st.columns(2)
    with l:
        h = f.groupby(["order_hour", "day_night"]).agg(orders=("order_id", "size")).reset_index()
        fig = px.bar(h, x="order_hour", y="orders", color="day_night", color_discrete_map=DN_COLORS,
                     title="When people order (IST hour)", labels={"order_hour": "Hour of day", "orders": "Orders", "day_night": ""})
        fig.update_xaxes(dtick=2)
        chart(fig, 340)
    with r:
        ct = f.groupby(["city", "day_night"]).agg(cm=("cm", "mean")).reset_index()
        fig = px.bar(ct, y="city", x="cm", color="day_night", barmode="group", orientation="h", color_discrete_map=DN_COLORS,
                     title="Margin per order by city (₹)", labels={"cm": "₹ per order", "city": "", "day_night": ""},
                     text_auto=".1f")
        fig.add_vline(x=0, line_color="#999", line_width=1)
        chart(fig, 340)

    l, r = st.columns(2)
    with l:
        ot = f.groupby(["order_hour"]).agg(on_time=("on_time", "mean")).reset_index()
        ot["on_time"] *= 100
        fig = px.area(ot, x="order_hour", y="on_time", title="On time % by hour", labels={"order_hour": "Hour", "on_time": "% on time"})
        fig.update_traces(line_color=DAY, fillcolor="rgba(37,125,224,.15)")
        fig.update_yaxes(range=[0, 100])
        chart(fig, 300)
    with r:
        av = f.groupby(["band", "day_night"]).agg(aov=("gmv", "mean")).reset_index()
        fig = px.bar(av, x="band", y="aov", color="day_night", color_discrete_map=DN_COLORS, text_auto=".0f",
                     title="Average basket by time of day (₹)", labels={"band": "", "aov": "₹ per order", "day_night": ""})
        chart(fig, 300)

# Unit economics
with tabs[1]:
    dn = st.radio("Show the margin build up for", ["Night", "Day", "Both"], horizontal=True)
    g = f if dn == "Both" else f[f.day_night == dn]
    l, r = st.columns([3, 2])
    with l:
        if len(g):
            steps = [("GMV", g.gmv.mean()), ("Discount", -g.discount.mean()),
                     ("Cost of goods (78%)", -0.78 * (g.gmv - g.discount).mean()), ("Delivery fee", g.delivery_fee.mean()),
                     ("Rider", -g.rider_cost.mean()), ("Packaging", -g.packaging_cost.mean()),
                     ("Night store", -g.night_store_cost_alloc.mean())]
            final = sum(s[1] for s in steps)
            fig = go.Figure(go.Waterfall(
                x=[s_[0] for s_ in steps] + ["Margin"], y=[s_[1] for s_ in steps] + [0],
                measure=["relative"] * 7 + ["total"], text=[f"{s_[1]:,.1f}" for s_ in steps] + [f"{final:,.1f}"],
                textposition="outside", decreasing={"marker": {"color": NEG}}, increasing={"marker": {"color": POS}},
                totals={"marker": {"color": NEG if final < 0 else "#0f4a96"}}, connector={"line": {"color": "#c9ccd4"}}))
            fig.update_layout(title=f"Where a {dn.lower() if dn != 'Both' else ''} order's money goes (₹ per order)", showlegend=False)
            chart(fig, 430)
        else:
            st.info("No orders of this type in the current filters.")
    with r:
        st.markdown("#### How margin is worked out")
        st.markdown("""
Net revenue is 22% of the basket after discount, plus the delivery fee.

From that I take off the rider (₹34 in the day, ₹58 at night), ₹7 packaging and, for night orders,
each store's ₹2,300 nightly cost spread across that night's orders.

Night orders cover rider and packaging but not the store. That is why volume per store decides everything.
""")
        if len(g):
            st.metric("Margin before store cost", rupees(g.cm_before_store.mean(), 1))
            st.metric("Margin after store cost", rupees(g.cm.mean(), 1))

    be = pd.read_csv(OUT / "night_breakeven_by_city.csv")
    l, r = st.columns(2)
    with l:
        fig = go.Figure()
        fig.add_bar(y=be.city, x=be.orders_per_store_night, orientation="h", name="Orders per store per night",
                    marker_color=[POS if o >= t else NEG for o, t in zip(be.orders_per_store_night, be.breakeven_at_control_pricing)],
                    text=be.orders_per_store_night.round(0), textposition="inside")
        fig.add_scatter(y=be.city, x=be.breakeven_at_control_pricing, mode="markers", name="Break even at ₹25 fee",
                        marker=dict(symbol="line-ns", size=30, line=dict(width=4, color=INK)))
        fig.update_layout(showlegend=False)
        fig.update_layout(title="Does each city have enough night orders? (per store, per night)")
        chart(fig, 330)
        st.caption("Bars are actual orders per store per night. The black tick is the 37 orders a store needs at the ₹25 fee.")
    with r:
        t = f.groupby(["city", "band"]).agg(cm=("cm", "mean")).reset_index()
        lim = max(abs(t.cm.min()), abs(t.cm.max()))
        fig = px.density_heatmap(t, x="band", y="city", z="cm", histfunc="avg", text_auto=".0f",
                                 color_continuous_scale=DIVERGING, range_color=[-lim, lim],
                                 title="Margin per order, city by time of day (₹)", labels={"band": "", "city": ""},
                                 category_orders={"band": [b[2:] for b in sorted(orders.hour_band.unique())]})
        fig.update_layout(coloraxis_colorbar=dict(title="₹"))
        chart(fig, 330)

    sc = pd.read_csv(OUT / "decision_scenarios.csv")
    long = sc.melt(id_vars="city", value_vars=["night_cm_per_week_today", "cm_per_week_fee25_4stores",
                                                 "cm_per_week_fee25_2stores_85pct_demand"], var_name="scenario", value_name="cm")
    long["scenario"] = long.scenario.map({"night_cm_per_week_today": "Today",
                                          "cm_per_week_fee25_4stores": "₹25 fee, 4 stores",
                                          "cm_per_week_fee25_2stores_85pct_demand": "₹25 fee, 2 stores"})
    fig = px.bar(long, x="city", y="cm", color="scenario", barmode="group",
                 color_discrete_sequence=["#9aa3b2", "#84b9f3", "#1b64be"],
                 title="Night margin per week under each option (₹). Total: today −₹78.9k, fee only −₹43.2k, fee and 2 stores +₹53.5k",
                 labels={"cm": "₹ per week", "city": "", "scenario": ""})
    fig.add_hline(y=0, line_color="#999", line_width=1)
    chart(fig, 380)

# Drill down
with tabs[2]:
    st.markdown("Click a city, then a store, to zoom in. Tile size is orders, colour is margin per order "
                "(red loses money, blue makes it).")
    tm = f.groupby(["city", "store_id", "band"]).agg(orders=("order_id", "size"), cm=("cm", "mean")).reset_index()
    lim = max(abs(tm.cm.min()), abs(tm.cm.max()))
    fig = px.treemap(tm, path=[px.Constant("All cities"), "city", "store_id", "band"], values="orders", color="cm",
                     color_continuous_scale=DIVERGING, range_color=[-lim, lim], hover_data={"cm": ":.1f"})
    fig.update_traces(marker=dict(line=dict(width=2, color="#fff")), root_color="#f6f7fb")
    fig.update_layout(coloraxis_colorbar=dict(title="₹/order"))
    chart(fig, 540)
    a, b = st.columns(2)
    city = a.selectbox("City", sorted(f.city.unique()))
    fc = f[f.city == city]
    store = b.selectbox("Store", ["All stores"] + sorted(fc.store_id.unique()))
    if store != "All stores":
        fc = fc[fc.store_id == store]
    lvl = "store_id" if store == "All stores" else "order_hour"
    d = fc.groupby([lvl, "day_night"]).agg(orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                           margin_per_order=("cm", "mean"), on_time_pct=("on_time", "mean"),
                                           refunds=("refund_amount", "sum")).reset_index()
    d["on_time_pct"] *= 100
    l, r = st.columns(2)
    with l:
        fig = px.bar(d, x=lvl, y="orders", color="day_night", color_discrete_map=DN_COLORS,
                     title=f"Orders in {city}" + ("" if store == "All stores" else f", store {store}, by hour"),
                     labels={lvl: "", "orders": "Orders", "day_night": ""})
        chart(fig, 320)
    with r:
        fig = px.bar(d, x=lvl, y="margin_per_order", color="day_night", barmode="group", color_discrete_map=DN_COLORS,
                     title="Margin per order (₹)", labels={lvl: "", "margin_per_order": "₹ per order", "day_night": ""})
        fig.add_hline(y=0, line_color="#999", line_width=1)
        chart(fig, 320)
    table(d.round(2))

# Experiment
with tabs[3]:
    eff = pd.read_csv(OUT / "experiment_effects.csv").set_index("metric")
    wkly = pd.read_csv(OUT / "experiment_weekly.csv")
    fr = eff.loc["Night orders per assigned user"]
    mg = eff.loc["Night CM per assigned user (before fixed store cost)"]
    cv = eff.loc["Night conversion (% with >=1 night order)"]
    av = eff.loc["Night AOV (GMV per night order)"]
    c = st.columns(4)
    kpi(c[0], "Night orders per user", f"+{fr.lift_pct:.1f}%", f"95% CI {fr.lift_ci_low:.1f}% to {fr.lift_ci_high:.1f}%")
    kpi(c[1], "Night margin per user", f"{mg.lift_pct:.0f}%", f"{rupees(mg['diff'], 1)} per user, p < 0.001")
    kpi(c[2], "Tried night delivery", f"+{cv.lift_pct:.1f}%", f"not significant (p = {cv.p_value:.2f})")
    kpi(c[3], "Basket size", f"+{av.lift_pct:.1f}%", f"not significant (p = {av.p_value:.2f})")
    st.write("")
    l, r = st.columns([3, 2])
    with l:
        fig = go.Figure()
        fig.add_scatter(x=list(wkly.week_since_launch) + list(wkly.week_since_launch[::-1]),
                        y=list(wkly.ci_high) + list(wkly.ci_low[::-1]), mode="lines", fill="toself", fillcolor="rgba(244,114,48,.15)",
                        line=dict(width=0), hoverinfo="skip", name="95% CI")
        fig.add_scatter(x=wkly.week_since_launch, y=wkly.lift_pct, mode="lines+markers", name="Weekly lift",
                        line=dict(color=NIGHT, width=2.5), marker=dict(size=9),
                        hovertemplate="Week %{x}: %{y:.1f}%<extra></extra>")
        fig.add_hline(y=0, line_color="#999", line_width=1)
        fig.update_layout(title="Does the free delivery boost last? Weekly lift with 95% CI",
                          xaxis_title="Weeks since launch", yaxis_title="Lift in night orders per user %", showlegend=False)
        chart(fig, 380)
    with r:
        users = customers[customers.city.isin(cities)].groupby("experiment_group").size()
        live = f[f.day_night == "Night"].groupby("experiment_group").agg(night_orders=("order_id", "size"))
        live["per_user"] = live.night_orders / users.reindex(live.index)
        live = live.reset_index()
        live["group"] = live.experiment_group.map({"control": "Control (₹25)", "free_delivery": "Free delivery"})
        fig = px.bar(live, x="group", y="per_user", color="experiment_group", color_discrete_map=GROUP_COLORS,
                     text_auto=".3f", title="Night orders per assigned user (follows your filters)",
                     labels={"group": "", "per_user": "Orders per user"})
        fig.update_layout(showlegend=False)
        chart(fig, 380)
    l, r = st.columns(2)
    with l:
        bc = pd.read_csv(OUT / "experiment_by_city.csv")
        fig = go.Figure(go.Scatter(x=bc.lift_pct, y=bc.city, mode="markers", marker=dict(size=13, color=NIGHT),
                                   error_x=dict(type="data", symmetric=False, array=bc.ci_high - bc.lift_pct,
                                                arrayminus=bc.lift_pct - bc.ci_low, color=NIGHT, thickness=2)))
        fig.add_vline(x=0, line_color="#999", line_width=1)
        fig.update_layout(title="Lift by city with 95% CI", xaxis_title="Lift in night orders per user %")
        chart(fig, 300)
    with r:
        st.markdown("#### Reading the test")
        st.markdown("""
The split is fair: 21,098 vs 20,902 users (p = 0.34), with the same city mix and the same ordering before launch.

Free delivery makes existing night customers order more often. It does not bring in new ones and does not change
basket size. Per 1,000 users it adds 97 orders but gives away ₹18,700 in fees.

The lift drops about 4 points a week and is gone by week 8, which looks like novelty rather than a new habit.
""")
    with st.expander("Full results table and balance checks"):
        table(pd.read_csv(OUT / "experiment_effects.csv").round(4))
        table(pd.read_csv(OUT / "experiment_balance.csv").round(4))

# Bonus
with tabs[4]:
    fc_daily = pd.read_csv(OUT / "bonus_forecast_daily.csv", parse_dates=["date"])
    hist = orders[orders.is_post_launch & (orders.day_night == "Night")].groupby("order_date").size().reset_index(name="orders")
    hist["order_date"] = pd.to_datetime(hist.order_date)
    fig = go.Figure()
    fig.add_scatter(x=hist.order_date, y=hist.orders, mode="lines", name="Actual", line=dict(color=INK, width=2))
    fig.add_scatter(x=list(fc_daily.date) + list(fc_daily.date[::-1]), y=list(fc_daily.hi80) + list(fc_daily.lo80[::-1]),
                    mode="lines", fill="toself", fillcolor="rgba(244,114,48,.15)", line=dict(width=0), name="80% range", hoverinfo="skip")
    fig.add_scatter(x=fc_daily.date, y=fc_daily.forecast, mode="lines", name="Forecast", line=dict(color=NIGHT, width=2.5, dash="dot"))
    fig.update_layout(title="Night orders per night: last 8 weeks and a 4 week forecast", yaxis_title="Orders")
    chart(fig, 380)
    wf = fc_daily.groupby("week")[["forecast", "lo80", "hi80"]].sum()
    c = st.columns(4)
    for i, (w_, row) in enumerate(wf.iterrows()):
        kpi(c[i], f"Forecast week {w_}", f"{row.forecast:,.0f}", f"80% range {row.lo80:,.0f} to {row.hi80:,.0f}")
    st.caption("Holt Winters with a damped trend and weekly pattern. On the last 14 nights it was off by 3.1% on average, "
               "against 3.9% for repeating the previous week.")
    st.write("")
    sp = pd.read_csv(OUT / "bonus_day_spillover.csv")
    sp["who"] = sp.night_user.map({True: "Night customers", False: "Never ordered at night"})
    long = sp.melt(id_vars="who", value_vars=["day_orders_wk_pre", "day_orders_wk_post"], var_name="when", value_name="orders")
    long["when"] = long["when"].map({"day_orders_wk_pre": "Before launch", "day_orders_wk_post": "After launch"})
    l, r = st.columns([3, 2])
    with l:
        fig = px.bar(long, x="who", y="orders", color="when", barmode="group", text_auto=".3f",
                     color_discrete_sequence=["#9aa3b2", DAY],
                     title="Do night customers order more in the day? Day orders per customer per week",
                     labels={"who": "", "orders": "Day orders per week", "when": ""})
        chart(fig, 340)
    with r:
        row = sp[sp.night_user].iloc[0]
        st.markdown("#### No spillover into the day")
        st.markdown(f"Compared with everyone else, night customers' day ordering changed by **{row.did_vs_non_night:+.3f}** "
                    f"orders a week (95% CI {row.did_ci_low:+.3f} to {row.did_ci_high:+.3f}). In the experiment, free delivery "
                    "lifted night orders 15% but day orders only 1% (not significant). Night orders are extra, not a gateway.")

# Data quality
with tabs[5]:
    steps = pd.DataFrame({"step": ["Raw rows", "After removing duplicates", "After removing test orders",
                                   "After moving refund rows out", "Delivered orders (cancelled removed)"],
                          "rows": [340249, 336547, 335647, 325642, 316981]})
    l, r = st.columns([2, 3])
    with l:
        fig = go.Figure(go.Funnel(y=steps.step, x=steps.rows, textinfo="value", marker=dict(color=["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#1b64be"])))
        fig.update_layout(title="How 340,249 raw rows became 316,981 orders")
        chart(fig, 380)
    with r:
        issues = pd.DataFrame({"issue": ["UTC timestamps (legacy_pos)", "City spelling variants", "Duplicate rows", "Refund rows",
                                         "Cancelled orders", "Test orders"],
                               "rows": [102224, 102359, 3702, 10005, 8661, 917]}).sort_values("rows")
        fig = px.bar(issues, x="rows", y="issue", orientation="h", text_auto=",", title="Rows affected by each issue",
                     labels={"rows": "Rows", "issue": ""})
        fig.update_traces(marker_color=DAY)
        chart(fig, 380)
    st.markdown("#### Cleaning log")
    table(dq)

# 12 answers
with tabs[6]:
    A = {q: pd.read_csv(OUT / f"answer_q{q}.csv") for q in range(1, 13)}
    q4 = A[4].set_index("day_night")["aov_gmv"]
    q5 = A[5].set_index("day_night")["on_time_pct"]
    q6 = A[6].set_index("day_night")["cm_per_order"]
    q9 = A[9].set_index("day_night")["refund_rate_pct"]
    q12 = A[12].set_index("experiment_group")
    cards = [
        ("Q1", "Delivered orders after cleaning", f"{int(A[1].iloc[0, 0]):,}"),
        ("Q2", "Net GMV by city since launch", " > ".join(f"{r.city} ₹{r.net_gmv/1e7:.2f} Cr" for r in A[2].itertuples())),
        ("Q3", "Share of orders that are night orders", f"{A[3].night_share_pct.iloc[0]:.2f}%"),
        ("Q4", "Average order value", f"Night ₹{q4['Night']:.2f} · Day ₹{q4['Day']:.2f}"),
        ("Q5", "On time %", f"Night {q5['Night']:.2f}% · Day {q5['Day']:.2f}%"),
        ("Q6", "Margin per order", f"Night {rupees(q6['Night'], 2)} · Day {rupees(q6['Day'], 2)}"),
        ("Q7", "Most negative margin per night order", f"{A[7].city.iloc[0]} ({rupees(A[7].cm_per_night_order.iloc[0], 2)})"),
        ("Q8", "Night repeat rate", f"{A[8].night_repeat_rate_pct.iloc[0]:.2f}%"),
        ("Q9", "Refund rate (% of GMV)", f"Night {q9['Night']:.2f}% · Day {q9['Day']:.2f}%"),
        ("Q10", "Duplicate rows removed", f"{int(A[10].duplicate_rows_removed.iloc[0]):,}"),
        ("Q11", "Raw rows with UTC timestamps", f"{int(A[11].raw_rows_utc.iloc[0]):,}"),
        ("Q12", "Night orders per assigned user", f"Free {q12.loc['free_delivery', 'night_orders_per_user']:.4f} · "
                                                  f"Control {q12.loc['control', 'night_orders_per_user']:.4f} · "
                                                  f"lift +{q12.loc['free_delivery', 'lift_pct']:.2f}%"),
    ]
    for i in range(0, 12, 3):
        cols = st.columns(3)
        for col, (q, t, a) in zip(cols, cards[i:i + 3]):
            col.markdown(f"<div class='qcard'><div class='q'>{q}</div><div class='t'>{t}</div><div class='a'>{a}</div></div>",
                         unsafe_allow_html=True)
    sql_text = (ROOT / "sql" / "03_answers.sql").read_text(encoding="utf-8")
    blocks = re.split(r"^-- @(Q\d+) (.*)$", sql_text, flags=re.M)[1:]
    for i in range(0, len(blocks), 3):
        q = int(blocks[i][1:])
        with st.expander(f"{blocks[i]}: {blocks[i + 1].strip()}"):
            st.code(blocks[i + 2].strip(), language="sql")
            table(A[q])

# Ask the data
SCHEMA = """Table orders (one row per cleaned, delivered order; times are IST):
order_id, customer_id, store_id, city (Bengaluru|Mumbai|Gurugram|Hyderabad), created_at_ist TIMESTAMP, order_date DATE,
order_hour INT, hour_band VARCHAR, day_night ('Night' = 00:00 to 03:59, else 'Day'), is_post_launch BOOLEAN (on or after 2026-09-28),
week_num INT (1 to 16, 9 = launch week), experiment_group ('control'|'free_delivery'), gmv, discount, delivery_fee,
promo_code, refund_amount, net_gmv, net_revenue, rider_cost, packaging_cost, night_store_cost_alloc,
cm (contribution margin), cm_after_refund, promised_minutes, delivered_minutes, on_time BOOLEAN, source_system.
Table customers: customer_id, city, signup_date, experiment_group, night_orders_post, day_orders_post, orders_pre."""


def run_sql(sql: str) -> pd.DataFrame:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW orders AS SELECT * FROM read_parquet('{(CLEAN / 'orders_delivered.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW customers AS SELECT * FROM read_parquet('{(CLEAN / 'dim_customer.parquet').as_posix()}')")
    return con.execute(sql).df()


with tabs[7]:
    st.markdown("#### Ask a question about the data")
    st.caption("Type a question in plain English and Claude writes the SQL (needs ANTHROPIC_API_KEY in the app secrets), "
               "or write DuckDB SQL yourself. Only single SELECT queries run. Check the SQL before trusting the number.")
    examples = ["What is the night margin per order by city since launch?", "Which store has the most night orders?",
                "How does on time % change by hour?"]
    question = st.selectbox("Pick an example or type your own below", examples)
    question = st.text_input("Question", question)
    if st.button("Ask Claude", type="primary"):
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
            resp = client.messages.create(
                model="claude-opus-5-5", max_tokens=2000, output_config={"effort": "low"},
                system="You write one DuckDB SELECT query that answers the user's question over these tables. "
                       "Reply with only the SQL, no explanation.\n" + SCHEMA,
                messages=[{"role": "user", "content": question}])
            text = "".join(b.text for b in resp.content if b.type == "text")
            st.session_state["sql"] = re.sub(r"^```(?:sql)?|```$", "", text.strip(), flags=re.M).strip()
        except Exception as e:  # noqa: BLE001 (show any key or network problem to the user)
            st.error(f"Claude is not available ({type(e).__name__}). You can write the SQL below instead.")
    sql = st.text_area("SQL", st.session_state.get("sql", "SELECT city, round(avg(cm), 2) AS margin_per_night_order\n"
                       "FROM orders WHERE is_post_launch AND day_night = 'Night' GROUP BY 1 ORDER BY 2"), height=140)
    if st.button("Run SQL"):
        if not re.match(r"^\s*(with|select)\b", sql, flags=re.I) or ";" in sql.strip().rstrip(";"):
            st.error("Only a single SELECT or WITH query is allowed.")
        else:
            try:
                res = run_sql(sql)
                table(res)
                num = res.select_dtypes("number").columns
                if len(res.columns) >= 2 and len(num) and len(res) <= 60 and res.columns[0] not in num:
                    chart(px.bar(res, x=res.columns[0], y=num[0], title="Quick chart of the result",
                                 color_discrete_sequence=[DAY]), 320)
            except Exception as e:  # noqa: BLE001
                st.error(str(e))
    with st.expander("Table layout"):
        st.code(SCHEMA)
