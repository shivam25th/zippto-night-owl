"""M2 unit economics tables + bonus analyses (day spill-over, 4-week night forecast).

Run after run_pipeline.py:  python analysis/unit_economics_and_bonus.py
"""
import warnings
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
OUT, FIG = ROOT / "outputs", ROOT / "report" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
con = duckdb.connect(str(ROOT / "data" / "zippto.duckdb"), read_only=True)
q = lambda s: con.execute(s).df()  # noqa: E731

# M2: margin waterfall by hour band / city
WATERFALL = """
SELECT {dim}, count(*) AS orders,
       round(avg(gmv), 2)                    AS gmv,
       round(avg(discount), 2)               AS discount,
       round(avg(goods_margin), 2)           AS goods_margin_22pct,
       round(avg(delivery_fee), 2)           AS delivery_fee,
       round(avg(net_revenue), 2)            AS net_revenue,
       round(avg(rider_cost), 2)             AS rider_cost,
       round(avg(packaging_cost), 2)         AS packaging,
       round(avg(cm_before_store), 2)        AS cm_before_store,
       round(avg(night_store_cost_alloc), 2) AS night_store_cost,
       round(avg(cm), 2)                     AS cm_per_order,
       round(sum(cm), 0)                     AS cm_total,
       round(avg(cm_after_refund), 2)        AS cm_after_refund
FROM fct_delivered WHERE is_post_launch GROUP BY ALL ORDER BY ALL"""
by_band = q(WATERFALL.format(dim="hour_band"))
by_city_dn = q(WATERFALL.format(dim="city, day_night"))
by_city_band = q(WATERFALL.format(dim="city, hour_band"))
by_week_night = q(WATERFALL.format(dim="week_num, day_night"))
by_group_night = q(WATERFALL.format(dim="experiment_group, day_night"))
for name, df in [("band", by_band), ("city_daynight", by_city_dn), ("city_band", by_city_band),
                 ("week_daynight", by_week_night), ("group_daynight", by_group_night)]:
    df.to_csv(OUT / f"unit_economics_by_{name}.csv", index=False)
print(by_band.to_string(index=False), "\n")
print(by_city_dn.to_string(index=False), "\n")

# Break-even orders per store-night: store cost / CM before store cost
be = q("""
WITH n AS (SELECT city, avg(cm_before_store) cm_pre, count(*) orders FROM fct_delivered
           WHERE is_post_launch AND is_night GROUP BY 1),
     s AS (SELECT city, avg(orders) orders_per_store_night, count(*) store_nights FROM store_nights GROUP BY 1)
SELECT city, round(cm_pre, 2) AS cm_before_store_per_order, round(orders_per_store_night, 1) AS orders_per_store_night,
       round(2300 / cm_pre, 1) AS breakeven_orders_per_store_night,
       round(orders_per_store_night * cm_pre - 2300, 0) AS cm_per_store_night,
       round((orders_per_store_night * cm_pre - 2300) * store_nights, 0) AS cm_total_since_launch
FROM n JOIN s USING (city) ORDER BY city""")
# same, if control pricing (Rs 25 fee) applied to everyone
be_ctrl = q("""
SELECT city, round(avg(cm_before_store), 2) AS cm_pre_control_pricing,
       round(2300 / avg(cm_before_store), 1) AS breakeven_at_control_pricing
FROM fct_delivered WHERE is_post_launch AND is_night AND experiment_group = 'control' GROUP BY 1 ORDER BY 1""")
be = be.merge(be_ctrl, on="city")
be.to_csv(OUT / "night_breakeven_by_city.csv", index=False)
print(be.to_string(index=False), "\n")

# Figure: CM per order by hour band and by city (night)
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
lab = by_band.hour_band.str[2:]
cols = ["#ec4647" if v < 0 else "#257de0" for v in by_band.cm_per_order]
ax[0].bar(lab, by_band.cm_per_order, color=cols)
ax[0].bar(lab, by_band.cm_before_store, color="none", edgecolor="#555", ls="--", label="before night store cost")
ax[0].axhline(0, color="#999", lw=0.8)
ax[0].set(title="Margin per order by time of day, since launch", ylabel="Rs / order")
ax[0].legend(frameon=False)
night_city = by_city_dn[by_city_dn.day_night == "Night"]
ax[1].bar(night_city.city, night_city.cm_per_order, color=["#ec4647" if v < 0 else "#257de0" for v in night_city.cm_per_order])
ax[1].axhline(0, color="#999", lw=0.8)
ax[1].set(title="Margin per night order by city", ylabel="Rs / order")
for a in ax:
    a.spines[["top", "right"]].set_visible(False)
    a.tick_params(axis="x", labelsize=8)
fig.tight_layout()
fig.savefig(FIG / "cm_by_band_city.png", dpi=160)

# Bonus 1: do night users order more during the day?
# Difference-in-differences on day orders per customer per week, pre (8 wks) vs post (8 wks):
# night adopters vs never-night customers. Plus the causal check from the experiment.
did = q("""
WITH c AS (SELECT customer_id, experiment_group, night_orders_post > 0 AS night_user,
                  orders_pre / 8.0 AS day_pre_wk, day_orders_post / 8.0 AS day_post_wk FROM dim_customer)
SELECT night_user, count(*) customers, round(avg(day_pre_wk), 4) day_orders_wk_pre, round(avg(day_post_wk), 4) day_orders_wk_post,
       round(avg(day_post_wk) - avg(day_pre_wk), 4) change
FROM c GROUP BY 1 ORDER BY 1""")
did_val = did.loc[did.night_user, "change"].iloc[0] - did.loc[~did.night_user, "change"].iloc[0]
# bootstrap CI for the DiD
c = q("SELECT night_orders_post > 0 AS nu, day_orders_post / 8.0 - orders_pre / 8.0 AS d FROM dim_customer")
rng = np.random.default_rng(7)
a, b = c[c.nu].d.values, c[~c.nu].d.values
boots = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(2000)]
did["did_vs_non_night"] = [np.nan, did_val]
did["did_ci_low"], did["did_ci_high"] = [np.nan, np.percentile(boots, 2.5)], [np.nan, np.percentile(boots, 97.5)]
did.to_csv(OUT / "bonus_day_spillover.csv", index=False)
print(did.to_string(index=False), "\n")

# Bonus 2: 4-week night demand forecast
daily = q("""SELECT order_date, count(*) night_orders FROM fct_delivered WHERE is_night AND is_post_launch
             GROUP BY 1 ORDER BY 1""").set_index("order_date")["night_orders"]
daily.index = pd.DatetimeIndex(daily.index, freq="D")


def fit(y):
    return ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7,
                                initialization_method="estimated").fit()


# backtest: train on first 6 weeks, test last 2 weeks
train, test = daily[:-14], daily[-14:]
bt = fit(train).forecast(14)
naive = np.repeat(train[-7:].values.reshape(1, -1), 2, axis=0).ravel()
mape_hw = (abs(bt.values - test.values) / test.values).mean() * 100
mape_naive = (abs(naive - test.values) / test.values).mean() * 100
model = fit(daily)
fc = model.forecast(28)
resid_sd = np.std(model.resid[7:], ddof=1)
h = np.arange(1, 29)
fc_df = pd.DataFrame({"date": fc.index.date, "forecast": fc.values.round(0),
                      "lo80": (fc.values - 1.28 * resid_sd * np.sqrt(1 + h / 28)).round(0),
                      "hi80": (fc.values + 1.28 * resid_sd * np.sqrt(1 + h / 28)).round(0)})
fc_df["week"] = (np.arange(28) // 7) + 1
fc_weekly = fc_df.groupby("week")[["forecast", "lo80", "hi80"]].sum()
fc_df.to_csv(OUT / "bonus_forecast_daily.csv", index=False)
fc_weekly.to_csv(OUT / "bonus_forecast_weekly.csv")
print(f"Backtest MAPE (last 14 days): Holt-Winters {mape_hw:.1f}% vs seasonal-naive {mape_naive:.1f}%")
print(fc_weekly, "\n")
with open(OUT / "bonus_forecast_backtest.txt", "w") as f:
    f.write(f"Damped additive Holt-Winters, weekly seasonality, trained on {len(daily)} launch nights.\n"
            f"Backtest (train 42 nights, test 14): MAPE {mape_hw:.1f}% vs seasonal-naive {mape_naive:.1f}%\n"
            f"Last 4 actual weeks: {daily[-28:].resample('7D').sum().tolist()}\n")

fig, ax = plt.subplots(figsize=(11, 3.6))
ax.plot(daily.index, daily.values, color="#333", lw=1.2, label="Actual night orders / night")
ax.plot(fc.index, fc.values, color="#f47230", lw=1.5, label="Forecast (Holt-Winters, damped)")
ax.fill_between(fc.index, fc_df.lo80, fc_df.hi80, color="#f47230", alpha=0.15, label="80% interval")
ax.set(title="Night orders per night: 8 weeks actual and a 4 week forecast", ylabel="orders")
ax.legend(frameon=False, loc="lower right")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(FIG / "night_forecast.png", dpi=160)
print("done")

# Decision scenarios (for the CFO memo)
# Steady-state demand = control arm, weeks 5-8 after launch (novelty gone, Rs 25 fee).
sc = q("""
WITH users AS (SELECT city, count(*) AS users, count(*) FILTER (WHERE experiment_group='control') AS ctrl_users FROM dim_customer GROUP BY 1),
     ctrl AS (SELECT c.city, count(*) AS ctrl_night_orders, avg(o.cm_before_store) AS cm_pre
              FROM fct_delivered o JOIN dim_customer c USING (customer_id)
              WHERE o.is_night AND o.is_post_launch AND o.week_num >= 13 AND o.experiment_group = 'control' GROUP BY 1),
     cur AS (SELECT city, sum(cm) / 8 AS cm_week_now FROM fct_delivered WHERE is_night AND is_post_launch GROUP BY 1)
SELECT city, users,
       round(ctrl_night_orders / ctrl_users / 4.0 * users / 7, 0) AS night_orders_per_night,
       round(cm_pre, 2) AS cm_pre_per_order,
       round(cm_week_now, 0) AS night_cm_per_week_today,
       round((ctrl_night_orders / ctrl_users / 4.0 * users / 7 * cm_pre - 4 * 2300) * 7, 0) AS cm_per_week_fee25_4stores,
       round((0.85 * ctrl_night_orders / ctrl_users / 4.0 * users / 7 * cm_pre - 2 * 2300) * 7, 0) AS cm_per_week_fee25_2stores_85pct_demand
FROM users JOIN ctrl USING (city) JOIN cur USING (city) ORDER BY city""")
sc.to_csv(OUT / "decision_scenarios.csv", index=False)
print(sc.to_string(index=False))
print("totals:", sc[["night_cm_per_week_today", "cm_per_week_fee25_4stores", "cm_per_week_fee25_2stores_85pct_demand"]].sum().to_dict())
