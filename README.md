# Zippto Night Owl

Zippto started midnight to 4 AM grocery delivery in 4 cities and gave free delivery to a random half of users. The CFO thinks nights burn cash, Growth thinks they build a habit. This repo is my analysis of 16 weeks of orders to settle it.

| What | Where |
|---|---|
| Live dashboard | `[<paste your Streamlit Cloud link here>](https://zippto-night-owl-shivam.streamlit.app/)` |
| Full report (PDF) | [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf) |
| One page CFO memo | [report/CFO_Memo.pdf](report/CFO_Memo.pdf) |
| The 12 answers with their SQL | [outputs/answers.md](outputs/answers.md), queries in [sql/03_answers.sql](sql/03_answers.sql) |

## What I found

1. Night orders cover their own costs (₹48.7 each after rider and packaging) but not the night stores. After the ₹2,300 per store per night, each night order loses ₹21.5, about ₹79k a week in total. Bengaluru and Mumbai are close to break even, Gurugram and Hyderabad lose around ₹51 per order.
2. Free delivery raised night orders by 14.9% (95% CI 10.0% to 19.7%) but cut night margin per user by 31%. The lift started at 37% in week 1 and was gone by week 8.
3. 86% of night customers come back at night, but they do not order more during the day.
4. My recommendation: keep nights, bring back the ₹25 fee and go from 4 night stores per city to 2. That should turn the ₹79k weekly loss into roughly ₹53k profit.

## How the repo is laid out

```
run_pipeline.py                       runs cleaning, builds the tables, answers the 12 questions, exports data for the dashboard
sql/01_load_and_clean.sql             all the data cleaning, with a row count log
sql/02_marts.sql                      order level margin table, store nights, customer table
sql/03_answers.sql                    one query per question
analysis/experiment.py                randomisation checks, effects with confidence intervals, weekly novelty check
analysis/unit_economics_and_bonus.py  margin by hour band and city, break even, scenarios, day spillover, forecast
app/streamlit_app.py                  the dashboard
report/                               report, memo, charts and the PDFs
outputs/                              every result as CSV or markdown
data/clean/                           cleaned data the dashboard reads
```

## Running it yourself

```bash
pip install -r requirements.txt
python run_pipeline.py --raw path/to/dataset/folder
python analysis/experiment.py
python analysis/unit_economics_and_bonus.py
python report/build_pdf.py
streamlit run app/streamlit_app.py
```

`build_pdf.py` uses Edge or Chrome to print the PDFs. The Ask the data tab can turn plain English questions into SQL if you add `ANTHROPIC_API_KEY` to the app's secrets on Streamlit Cloud. Without a key you can still type SQL there.

## Main cleaning decisions

1. legacy_pos stores times in UTC (102,224 rows). I converted them to IST before applying the night window, otherwise 1 AM orders get counted as evening orders.
2. I removed duplicates first, on the raw file, after fixing times and city names. 3,702 rows went. Where an order came from both systems I kept the app copy.
3. Refunds are separate rows with negative amounts. I moved them to their own table and counted each one at the time of its original order.
4. Contribution margin follows the brief and leaves refunds out. The report also shows margin with refunds taken off, as a check.
