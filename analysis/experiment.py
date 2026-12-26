"""Experiment readout: free delivery (night fee Rs 25 to 0) against control.

Unit of randomisation = customer, so every metric is computed per *assigned*
customer (intention-to-treat, n = 42,000) and tests use customer-level data.
Outputs: outputs/experiment_*.csv, report/figures/*.png
Run after run_pipeline.py:  python analysis/experiment.py
"""
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT, FIG = ROOT / "outputs", ROOT / "report" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)
con = duckdb.connect(str(ROOT / "data" / "zippto.duckdb"), read_only=True)

cust = con.execute("SELECT * FROM dim_customer").df()
T, C = cust[cust.experiment_group == "free_delivery"], cust[cust.experiment_group == "control"]
lines = []


def log(s=""):
    print(s)
    lines.append(s)


# 1. randomisation checks
log("## 1. Randomisation checks")
n_t, n_c = len(T), len(C)
srm = stats.chisquare([n_t, n_c])
log(f"Sample ratio: free_delivery {n_t:,} vs control {n_c:,} ({n_t/(n_t+n_c):.2%}); SRM chi2 p = {srm.pvalue:.3f}")

bal = []
city_tab = pd.crosstab(cust.city, cust.experiment_group)
chi = stats.chi2_contingency(city_tab)
log(f"City mix chi2 p = {chi.pvalue:.3f}")
cust["tenure_days"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(cust.signup_date)).dt.days
T, C = cust[cust.experiment_group == "free_delivery"], cust[cust.experiment_group == "control"]
for col, label in [("orders_pre", "Pre-launch orders / user (8 wks)"), ("gmv_pre", "Pre-launch GMV / user"),
                   ("tenure_days", "Tenure at launch (days)")]:
    t = stats.ttest_ind(T[col], C[col], equal_var=False)
    smd = (T[col].mean() - C[col].mean()) / np.sqrt((T[col].var() + C[col].var()) / 2)
    bal.append([label, T[col].mean(), C[col].mean(), smd, t.pvalue])
for city in sorted(cust.city.unique()):
    bal.append([f"Share in {city}", (T.city == city).mean(), (C.city == city).mean(), np.nan, np.nan])
bal = pd.DataFrame(bal, columns=["covariate", "free_delivery", "control", "std_mean_diff", "p_value"])
bal.to_csv(OUT / "experiment_balance.csv", index=False)
log(bal.round(4).to_string(index=False))

# 2. effects (ITT)
log("\n## 2. Effects since launch (ITT, per assigned customer)")
cust["converted"] = (cust.night_orders_post > 0).astype(int)
cust["night_fee_paid"] = 0.0
T, C = cust[cust.experiment_group == "free_delivery"], cust[cust.experiment_group == "control"]


def mean_diff(t, c, name, unit=""):
    d = t.mean() - c.mean()
    se = np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c))
    p = 2 * stats.norm.sf(abs(d / se))
    # CI on relative lift via delta method
    rel = d / c.mean()
    se_rel = np.sqrt(t.var(ddof=1) / len(t) / c.mean() ** 2 + t.mean() ** 2 * c.var(ddof=1) / len(c) / c.mean() ** 4)
    return dict(metric=name, unit=unit, free_delivery=t.mean(), control=c.mean(), diff=d,
                diff_ci_low=d - 1.96 * se, diff_ci_high=d + 1.96 * se, lift_pct=100 * rel,
                lift_ci_low=100 * (rel - 1.96 * se_rel), lift_ci_high=100 * (rel + 1.96 * se_rel), p_value=p)


def boot_ratio(df_t, df_c, num, den, name, unit="", B=2000):
    """Ratio-of-sums metric (e.g. AOV) with customer-cluster bootstrap CI."""
    def ratio(df, idx):
        return df[num].values[idx].sum() / df[den].values[idx].sum()
    pt, pc = ratio(df_t, slice(None)), ratio(df_c, slice(None))
    nt, nc = len(df_t), len(df_c)
    diffs = np.empty(B)
    for b in range(B):
        diffs[b] = ratio(df_t, rng.integers(0, nt, nt)) - ratio(df_c, rng.integers(0, nc, nc))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    p = 2 * min((diffs <= 0).mean(), (diffs >= 0).mean())
    return dict(metric=name, unit=unit, free_delivery=pt, control=pc, diff=pt - pc, diff_ci_low=lo, diff_ci_high=hi,
                lift_pct=100 * (pt / pc - 1), lift_ci_low=100 * lo / pc, lift_ci_high=100 * hi / pc,
                p_value=max(p, 1 / B))


rows = [
    mean_diff(T.converted, C.converted, "Night conversion (% with >=1 night order)", "share"),
    mean_diff(T.night_orders_post, C.night_orders_post, "Night orders per assigned user", "orders"),
    mean_diff(T[T.converted == 1].night_orders_post, C[C.converted == 1].night_orders_post,
              "Night orders per night customer (frequency | converted)*", "orders"),
    boot_ratio(T, C, "night_gmv_post", "night_orders_post", "Night AOV (GMV per night order)", "Rs"),
    boot_ratio(T, C, "night_cm_before_store_post", "night_orders_post", "Night CM per order before store cost", "Rs"),
    mean_diff(T.night_cm_before_store_post, C.night_cm_before_store_post, "Night CM per assigned user (before fixed store cost)", "Rs"),
    mean_diff(T.night_gmv_post, C.night_gmv_post, "Night GMV per assigned user", "Rs"),
    mean_diff(T.day_orders_post, C.day_orders_post, "Day orders per assigned user (spill-over)", "orders"),
]
# CUPED on night orders / user using pre-launch orders as covariate
theta = np.cov(cust.night_orders_post, cust.orders_pre)[0, 1] / cust.orders_pre.var()
cust["night_cuped"] = cust.night_orders_post - theta * (cust.orders_pre - cust.orders_pre.mean())
T, C = cust[cust.experiment_group == "free_delivery"], cust[cust.experiment_group == "control"]
r = mean_diff(T.night_cuped, C.night_cuped, "Night orders per assigned user (CUPED, pre-orders covariate)", "orders")
rows.insert(2, r)
eff = pd.DataFrame(rows)
eff.to_csv(OUT / "experiment_effects.csv", index=False)
log(eff[["metric", "free_delivery", "control", "diff", "diff_ci_low", "diff_ci_high", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value"]].round(4).to_string(index=False))
log("* only counts customers who ordered at night, so it is descriptive, not randomised")

# Incremental economics per 1,000 assigned users (store cost is fixed: same 16 stores open either way)
nt = eff.set_index("metric")
inc_orders = nt.loc["Night orders per assigned user", "diff"] * 1000
inc_cm = nt.loc["Night CM per assigned user (before fixed store cost)", "diff"] * 1000
fee_forgone = 25 * T.night_orders_post.mean() * 1000
log(f"\nPer 1,000 users: +{inc_orders:.0f} night orders, fee forgone Rs {fee_forgone:,.0f}, net night CM change Rs {inc_cm:,.0f}")

# 3. by city (heterogeneity)
het = []
for city in sorted(cust.city.unique()):
    t, c = T[T.city == city], C[C.city == city]
    m = mean_diff(t.night_orders_post, c.night_orders_post, city)
    het.append([city, m["control"], m["free_delivery"], m["lift_pct"], m["lift_ci_low"], m["lift_ci_high"], m["p_value"]])
het = pd.DataFrame(het, columns=["city", "control", "free_delivery", "lift_pct", "ci_low", "ci_high", "p_value"])
het.to_csv(OUT / "experiment_by_city.csv", index=False)
log("\n## 3. Lift in night orders/user by city\n" + het.round(3).to_string(index=False))

# 4. novelty: weekly lift
wk = con.execute("""
    SELECT e.customer_id, e.experiment_group, w.week_num,
           count(o.order_id) AS night_orders
    FROM experiment e
    CROSS JOIN (SELECT DISTINCT week_num FROM fct_delivered WHERE is_post_launch) w
    LEFT JOIN fct_delivered o ON o.customer_id = e.customer_id AND o.week_num = w.week_num
                              AND o.is_night AND o.is_post_launch
    GROUP BY ALL""").df()
nov = []
for w, g in wk.groupby("week_num"):
    t, c = g[g.experiment_group == "free_delivery"].night_orders, g[g.experiment_group == "control"].night_orders
    m = mean_diff(t, c, f"wk{w}")
    nov.append([w, w - 8, c.mean(), t.mean(), m["lift_pct"], m["lift_ci_low"], m["lift_ci_high"], m["p_value"]])
nov = pd.DataFrame(nov, columns=["week_num", "week_since_launch", "control", "free_delivery", "lift_pct", "ci_low", "ci_high", "p_value"])
slope = stats.linregress(nov.week_since_launch, nov.lift_pct)
nov.to_csv(OUT / "experiment_weekly.csv", index=False)
# first 4 vs last 4 weeks
wk["half"] = np.where(wk.week_num <= 12, "weeks 1-4", "weeks 5-8")
halves = []
for h, g in wk.groupby("half"):
    per = g.groupby(["customer_id", "experiment_group"]).night_orders.sum().reset_index()
    m = mean_diff(per[per.experiment_group == "free_delivery"].night_orders, per[per.experiment_group == "control"].night_orders, h)
    halves.append([h, m["control"], m["free_delivery"], m["lift_pct"], m["lift_ci_low"], m["lift_ci_high"], m["p_value"]])
halves = pd.DataFrame(halves, columns=["period", "control", "free_delivery", "lift_pct", "ci_low", "ci_high", "p_value"])
halves.to_csv(OUT / "experiment_halves.csv", index=False)
log("\n## 4. Novelty check: weekly lift\n" + nov.round(3).to_string(index=False))
log(f"Trend in weekly lift: {slope.slope:+.2f} pp per week (p = {slope.pvalue:.3f})")
log(halves.round(3).to_string(index=False))

# figures
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
ax[0].plot(nov.week_since_launch, nov.control, "o-", color="#7a7a7a", label="Control (Rs 25 fee)")
ax[0].plot(nov.week_since_launch, nov.free_delivery, "o-", color="#f47230", label="Free delivery")
ax[0].set(title="Night orders per assigned user, by week", xlabel="Week since launch", ylabel="orders / user")
ax[0].legend(frameon=False)
ax[1].errorbar(nov.week_since_launch, nov.lift_pct, yerr=[nov.lift_pct - nov.ci_low, nov.ci_high - nov.lift_pct],
               fmt="o", color="#f47230", capsize=3)
ax[1].axhline(0, color="#999", lw=0.8)
ax[1].axhline(eff.loc[1, "lift_pct"], color="#f47230", ls="--", lw=0.8, label="8-week lift")
ax[1].set(title="Weekly lift with 95% CI", xlabel="Week since launch", ylabel="lift %")
ax[1].legend(frameon=False)
for a in ax:
    a.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(FIG / "experiment_weekly.png", dpi=160)

(OUT / "experiment_readout.md").write_text("\n".join(lines), encoding="utf-8")
print("\nwrote outputs/experiment_*.csv and report/figures/experiment_weekly.png")
