# Zippto Night Owl: do nights burn cash or build a habit?

## Summary

Both sides are partly right.

The CFO is right that nights lose money today. A night order makes ₹48.7 after paying the rider and packaging, which is positive. But each night store costs ₹2,300 a night whether it gets 10 orders or 60, and once that is spread over the orders a night order ends up at minus ₹21.5. Across all four cities that is a loss of about ₹79,000 a week.

Growth is right that people who order at night keep doing it: 86% of night customers ordered at night more than once. What the data does not show is that nights grow the day business. Night customers did not order any more during the day than they did before launch.

The free delivery experiment worked in the sense that it got more orders (+14.9%), but it lost money doing it, and the extra orders faded out by week 8.

My recommendation is to keep nights running, bring back the ₹25 night fee for everyone, and cut each city from 4 night stores to 2. On my estimate that turns a ₹79k weekly loss into roughly ₹53k profit. The CFO memo at the end covers the reasoning and the risks.

I did the cleaning and all 12 answers in DuckDB SQL (`sql/`), the statistics in Python (`analysis/`) and the dashboard in Streamlit (`app/`). Running `python run_pipeline.py --raw <dataset folder>` rebuilds every number in this report.

## 1. Data quality

The raw orders file has 340,249 rows. I loaded every column as text first so nothing got converted silently, and every cleaning step writes its row counts to a `dq_log` table (also shown in the Data quality tab of the dashboard).

| # | Issue | Rows affected | Rows before → after | What I did |
|---|---|---|---|---|
| 1 | Timestamps in two time zones. `legacy_pos` writes UTC with a Z at the end (`2026-08-24T13:17:47Z`), the app writes plain IST | 102,224 (every legacy_pos row) | 340,249 → 340,249 | Added 5h30m to the UTC rows before working out the hour, the night flag and the date. If you skip this, an order placed at 1 AM IST shows up as 7:30 PM and gets counted as a day order. After the fix there are no night orders before launch and none at stores without night service |
| 2 | 13 spellings of 4 city names (Bombay, mumbai, "bengaluru " with a trailing space, Bangalore, BLR, Gurgaon, gurugram, hyderabad, Hyd and so on) | 102,359 | nothing removed | Mapped them to Bengaluru, Mumbai, Gurugram and Hyderabad, and took the final city from the store table. The two agree on every row |
| 3 | Duplicate rows. 1,133 are exact copies. The rest are the same order sent again from the other system, or with a different city spelling or time format | 3,702 (including 123 refund rows and 17 test rows) | 340,249 → 336,547 | Once times and cities are fixed, every duplicate pair has the same time, GMV and status. I kept one row per order id, taking the app version when both exist. I removed duplicates before anything else so all of them get counted |
| 4 | Test orders. The is_test flag, the T order ids, customer C_TEST_QA and a GMV of ₹1 always appear together | 917 raw, 900 after dedup | 336,547 → 335,647 | Removed |
| 5 | Refunds saved as extra order rows with negative GMV (id ending in -R, status REFUNDED) | 10,005 | 335,647 → 325,642 | Moved them to their own refund table and linked each one to its original order. Refunds are counted at the time of the original order, not the time the refund was logged. Some refunds get logged after midnight for evening orders, so using the refund time would push day refunds into night. Every refund links to a delivered order and none is bigger than its order |
| 6 | Cancelled orders | 8,661 | 325,642 → 316,981 | Left out of anything about delivered orders |
| | Checked but nothing to fix: customers missing from the experiment (only the test customer), discount bigger than GMV (0), negative delivery minutes (0), store nights with no orders (0 of 896) | | | |

That leaves 316,981 delivered orders over the 16 weeks. 173,726 of them are after launch and 29,343 of those are night orders.

## 2. Unit economics

For each delivered order I built the margin up step by step using the cost sheet:

GMV, less discount, times the 22% goods margin, plus the delivery fee gives net revenue. From that I take off the rider cost for that hour, ₹7 packaging and, for night orders, a share of the night store cost. What is left is the contribution margin (CM).

The night store cost is ₹2,300 × 16 stores × 56 nights = ₹20.6 lakh. I split each store's nightly cost across the orders that store got that night. The brief says to include nights with no orders, and the code adds those back, but in this data every store had at least 10 orders every night.

Margin per order by time of day, since launch (₹):

| Hour band | Orders | GMV | Net revenue | Rider | Packaging | CM before store cost | Store cost | CM | CM after refunds* |
|---|---|---|---|---|---|---|---|---|---|
| Night 00 to 04 | 29,343 | 475.1 | 113.7 | 58.0 | 7.0 | 48.7 | 70.2 | −21.5 | −34.4 |
| Morning 06 to 12 | 30,545 | 573.5 | 138.6 | 34.0 | 7.0 | 97.6 | 0 | 97.6 | 86.9 |
| Afternoon 12 to 17 | 39,435 | 579.4 | 139.9 | 34.0 | 7.0 | 98.9 | 0 | 98.9 | 88.4 |
| Evening 17 to 22 | 59,747 | 573.5 | 138.6 | 34.0 | 7.0 | 97.6 | 0 | 97.6 | 87.4 |
| Late 22 to 24 | 14,656 | 575.5 | 139.0 | 42.0 | 7.0 | 90.0 | 0 | 90.0 | 79.4 |

*The last column is a sensitivity check, not the brief's definition. It treats the refunded amount as lost cash. There are no orders at all between 4 and 6 AM.

Night orders by city:

| City | Night orders | Orders per store per night | CM before store cost | Store cost per order | CM per night order | Orders needed to break even at ₹25 fee |
|---|---|---|---|---|---|---|
| Bengaluru | 10,070 | 45.0 | 49.4 | 51.2 | −1.8 | 37.2 |
| Mumbai | 8,973 | 40.1 | 48.0 | 57.4 | −9.4 | 37.1 |
| Gurugram | 5,239 | 23.4 | 47.7 | 98.3 | −50.7 | 37.7 |
| Hyderabad | 5,061 | 22.6 | 49.7 | 101.8 | −52.1 | 36.3 |

So are night orders margin positive? Before the store cost, yes: ₹48.7 an order, or ₹62 when the customer pays the ₹25 fee. After the store cost, no: minus ₹21.5 an order and minus ₹6.3 lakh over the 8 weeks.

Three things make night orders thinner than day orders. Baskets are about ₹100 smaller, the rider costs ₹58 instead of ₹34, and half the customers pay no delivery fee because of the experiment. Whether a night store pays for itself comes down to volume. At the ₹25 fee a store needs about 37 orders a night. Bengaluru and Mumbai get there. Gurugram and Hyderabad, at about 23, are nowhere close.

![CM by band and city](figures/cm_by_band_city.png)

What different setups would earn per week. I used the control group's ordering in weeks 5 to 8 as normal demand, since the free delivery boost had faded by then (`outputs/decision_scenarios.csv`):

| City | Today | ₹25 fee, 4 stores | ₹25 fee, 2 stores, 85% of demand kept |
|---|---|---|---|
| Bengaluru | −2,227 | +8,174 | +29,488 |
| Mumbai | −10,553 | +2,233 | +24,438 |
| Gurugram | −33,172 | −28,095 | −1,341 |
| Hyderabad | −32,987 | −25,481 | +881 |
| Total | −78,939 | −43,169 | +53,466 |

## 3. The 12 questions

Each query is in `sql/03_answers.sql`. The appendix shows every query next to its output.

| Q | Question | Answer | How it is calculated |
|---|---|---|---|
| 1 | Delivered orders after cleaning (16 weeks) | 316,981 | `SELECT count(*) FROM fct_delivered` |
| 2 | Net GMV by city since launch, ranked | 1. Bengaluru ₹3,21,23,771.74, 2. Mumbai ₹2,91,64,027.49, 3. Gurugram ₹1,70,17,372.66, 4. Hyderabad ₹1,68,15,852.52 | GMV minus refunds by city, after launch |
| 3 | Share of orders since launch that are night orders | 16.89% (29,343 of 173,726) | night orders / all orders after launch |
| 4 | Average order value, night and day | Night ₹475.08, Day ₹575.30 | `avg(gmv)` by night/day |
| 5 | On time %, night and day | Night 80.31%, Day 66.58% | share with delivered minutes ≤ promised minutes |
| 6 | CM per order, night and day | Night −₹21.52, Day +₹97.17 | net revenue less rider, ₹7 packaging and store cost (empty store nights included) |
| 7 | City with the most negative CM per night order | Hyderabad at −₹52.14 (then Gurugram −50.65, Mumbai −9.41, Bengaluru −1.77) | CM per night order by city |
| 8 | Night repeat rate | 85.72% (7,687 of 8,968 night customers) | customers with 2+ night orders / customers with 1+ |
| 9 | Refund rate, night and day | Night 2.72%, Day 1.81% of GMV (4.62% vs 2.99% of orders had a refund) | refunds / GMV, counted at the original order's time |
| 10 | Duplicate rows removed | 3,702 (1,133 exact copies plus 2,569 resent from the other system; 123 of them refund rows, 17 test rows) | rows past the first for each order id |
| 11 | Raw rows with UTC timestamps | 102,224, all from legacy_pos | rows whose timestamp ends in Z |
| 12 | Night orders per assigned user in the experiment | Free delivery 0.7467 (15,754 / 21,098), Control 0.6501 (13,589 / 20,902), lift +14.85% | night orders since launch / every user assigned to the group |

## 4. The free delivery experiment

How it was set up. On 28 September customers were split 50/50 at random. The free delivery group pays nothing for night delivery instead of ₹25. Day delivery costs ₹15 for everyone, so only nights are affected. I measured everything per assigned customer, including the ones who never ordered at night (intention to treat, 42,000 people), and ran the tests on customer level data. Means and proportions use Welch and z tests, average order value uses a bootstrap that resamples customers (2,000 times), and the confidence intervals on the % lifts use the delta method.

Was the split fair? Yes. The groups are 21,098 and 20,902 (50.2%), and a sample ratio test gives p = 0.34. The city mix is the same (p = 0.49), and so are orders and spend per user before launch (3.41 vs 3.41 orders, p = 0.83; spend p = 0.53). Customers in the free delivery group joined on average 3 days later (p = 0.009), but that difference is tiny in practical terms (standardised difference 0.026).

| Metric (after launch, per assigned user unless noted) | Control | Free delivery | Difference [95% CI] | Lift [95% CI] | p |
|---|---|---|---|---|---|
| Conversion: share who placed a night order | 21.18% | 21.53% | +0.35 pts [−0.43, +1.14] | +1.7% [−2.1, +5.4] | 0.38 |
| Frequency: night orders per user | 0.650 | 0.747 | +0.097 [+0.067, +0.126] | +14.9% [+10.0, +19.7] | <0.001 |
| Night orders per night customer (descriptive only) | 3.07 | 3.47 | +0.40 | +13.0% | |
| AOV: GMV per night order | ₹474.5 | ₹475.5 | +₹1.0 [−4.2, +6.2] | +0.2% | 0.74 |
| Margin: night CM per order before store cost | ₹62.0 | ₹37.3 | −₹24.7 [−25.9, −23.6] | −39.9% | <0.001 |
| Margin: night CM per user | ₹40.3 | ₹27.8 | −₹12.5 [−14.2, −10.8] | −31.0% | <0.001 |
| Night GMV per user | ₹308.5 | ₹355.1 | +₹46.6 [+32.0, +61.1] | +15.1% | <0.001 |
| Day orders per user | 3.42 | 3.45 | +0.03 [−0.03, +0.09] | +1.0% | 0.28 |

What this means. Free delivery made people who already order at night order more often. It did not get new people to try night delivery, and it did not change basket size. For every 1,000 users it added 97 night orders, worth about ₹6,000 in margin, but gave away ₹18,700 in fees. Net, that is ₹12,500 lost per 1,000 users. I compared margin before the store cost because the stores cost the same whichever group a customer is in, so they do not affect the comparison.

I also tried CUPED, using pre-launch orders to reduce noise. It made no difference because how much someone ordered during the day before launch tells you almost nothing about whether they will order at night. I left it in the results rather than quietly dropping it.

Did the effect fade? Yes, clearly. The lift in night orders per user by week was +36.6%, +27.2%, +12.0%, +14.4%, +10.2%, +12.5%, +7.5% and 0.0% for weeks 1 to 8. That is a drop of about 4.3 points a week (p = 0.002). Weeks 1 to 4 averaged +22.4% [16.5, 28.2] and weeks 5 to 8 averaged +7.5% [2.3, 12.7]. By week 8 there is no measurable effect, so the 8 week average of 14.9% is higher than what free delivery would do in the long run.

![experiment weekly](figures/experiment_weekly.png)

By city the lift was +10.7% in Bengaluru, +21.9% in Gurugram, +10.5% in Hyderabad (not significant) and +18.1% in Mumbai. In none of them does the extra volume pay for the lost fee.

Could the result be wrong? These are the weak spots I see:

1. The novelty effect above. It means the real long run lift is probably smaller, which makes the case against free delivery stronger, not weaker.
2. Both groups share the same riders and stores. Extra orders from the free group could slow down deliveries for the control group. Night on time delivery is 80%, so capacity does not look tight, but the test cannot rule it out.
3. Counting every assigned customer includes people who never open the app at night, which waters down the effect per person who actually saw the offer. That does not change the decision, because the decision is about rolling it out to everyone.
4. I looked at 8 metrics. With a stricter cut off of 0.05 / 8 = 0.006, the frequency and margin results still hold and the others stay not significant.
5. I only used delivered orders. If cancellations were different between the groups, that could bias things. I did not check cancellations by group.
6. The margin result assumes the ₹25 fee is almost pure profit. If riders were paid out of the fee, the loss from free delivery would be smaller.

## 5. Dashboard

The Streamlit app is in `app/streamlit_app.py` (link in the README). You can filter by period (before launch, after launch, all 16 weeks), city, hour band, week and experiment group. The top of the page shows orders, GMV and net GMV, average order value, CM per order, repeat rate and on time %. The tabs are:

1. Overview: weekly trends, orders by hour and a city comparison.
2. Unit economics: the margin build up as a waterfall, a city by hour band heatmap and the break even table.
3. Drill down: a clickable treemap from city to store to hour band, plus tables that go from city to store to hour.
4. Experiment: the results table, the weekly lift chart and a view that follows your filters.
5. Data quality: the cleaning log.
6. 12 answers.
7. Ask the data (bonus).

## 6. Bonus work

Do night users order more during the day too? No. I compared how many day orders per week night customers placed before and after launch with the same change for customers who never ordered at night (a difference in differences). The gap is −0.007 orders a week, with a bootstrap CI of −0.014 to +0.001, so basically nothing. The experiment backs this up: free delivery raised night orders by 15% but day orders by only 1.0% (p = 0.28). Night orders are extra. They do not feed the day business and they do not eat into it either.

4 week night demand forecast. I fitted a Holt Winters model with a damped trend and a weekly pattern to the 56 nights since launch. Tested on the last 14 nights it was off by 3.1% on average, compared with 3.9% for simply repeating last week. It forecasts about 3,540 night orders a week for each of the next 4 weeks (80% range roughly 3,300 to 3,790). The forecast is flat because the early free delivery boost has gone, so plans should use this level rather than the launch weeks.

![forecast](figures/night_forecast.png)

Ask the data chat. One tab of the dashboard takes a question in plain English and sends it, along with the table layout, to Claude (`claude-opus-5-5`), which writes a single DuckDB query. The app shows you the SQL before running it, only runs one SELECT at a time, and lets you edit the query yourself. You can also just type SQL there without an API key.

## 7. How I used AI, and where it went wrong

Where it helped. I used Claude Code throughout. It wrote the first profiling queries, which is how I found the 13 city spellings, the UTC timestamps only coming from legacy_pos, the refund rows and the four test markers that always appear together. It drafted the cleaning SQL, the statistics code (Welch tests, bootstrap, delta method) and the first version of the dashboard. It also suggested comparing the experiment groups on margin before store cost, since store cost does not change with order volume.

How I checked it.

1. I followed the rows through every step: 340,249 → 336,547 → 335,647 → 325,642 → 316,981. Every removed row is accounted for in `dq_log`.
2. I worked out key numbers by hand. Store cost per night order should be 16 × 56 × ₹2,300 / 29,343 = ₹70.23, which matches Q6. I recalculated Q12 from the customer table and it matches the order table.
3. I compared outputs that should agree. The SQL box in the dashboard gives the same city margins as Q7, and the 14.85% lift in the experiment script is the same as Q12.
4. I sanity checked the data after each fix: every week has 7 days, and no night order lands before launch or at a store without night service once the UTC fix is in.

Where it was wrong.

1. Week numbers. The first version calculated the week as `CAST(days / 7 AS INT)`. In DuckDB dividing two integers with / gives a decimal, and casting it rounds instead of cutting off. That created a "week 17" that should not exist and pushed the last 3 days of every week into the next one. It also bent the weekly experiment chart: week 1 looked like +35% and the half week at the end looked like a collapse. I noticed because a 16 week dataset was showing 17 weeks, and fixed it with integer division (`//`).
2. Order of cleaning steps. The first draft removed test orders before removing duplicates. That gave 3,685 duplicates instead of 3,702, because 17 duplicated test rows never got counted. I moved deduplication to the very first step.
3. Refund timing. An early query seemed to show night orders before launch. They turned out to be refunds logged after midnight. Counting refunds by their own timestamp would have made the night refund rate look worse than it is, so refunds now follow the original order's time.
4. A suggestion that did not pan out. CUPED was suggested to tighten the confidence intervals. It did nothing here, and I reported that instead of claiming tighter intervals.

The appendix below has the SQL and output for each of the 12 questions, generated from `sql/03_answers.sql`.
