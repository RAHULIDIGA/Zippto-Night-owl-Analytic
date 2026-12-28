
link----  https://zippto-night-owl-analytic-bb6t6z54j5np3stuskyfcn.streamlit.app/


# 🌙 Zippto Night Owl Analytics

### Evaluating Late-Night Grocery Delivery Demand, Profitability & Customer Behaviour

<p align="center">
  <strong>An AI-assisted data analytics hackathon project</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.x-blue?logo=python" alt="Python"/>
  <img src="https://img.shields.io/badge/SQL-DuckDB-orange?logo=databricks" alt="SQL"/>
  <img src="https://img.shields.io/badge/Analytics-Pandas-150458?logo=pandas" alt="Pandas"/>
  <img src="https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit" alt="Streamlit"/>
  <img src="https://img.shields.io/badge/AI--Assisted-Google%20Antigravity-purple" alt="AI assisted"/>
</p>

---

## 📌 Project Overview

**Zippto Night Owl Analytics** is a data analytics project developed for the India AI Open Round 2 hackathon challenge.

The project evaluates the business performance of a late-night grocery delivery service operating between **12:00 AM and 4:00 AM IST** across four Indian cities.

The central business question is:

> Can late-night grocery delivery generate sustainable customer demand while remaining financially profitable?

To investigate this, I worked with a dataset containing approximately 340,000 raw order records across 16 weeks, supported by customer, store, rider, refund, experiment and operational cost information.

Using Python, SQL, DuckDB, statistical analysis and Streamlit, I developed an analytical workflow to investigate data quality, customer behaviour, delivery performance, unit economics and the impact of free delivery.

### Project at a glance

| Attribute | Details |
|---|---|
| Project | Zippto Night Owl Analytics |
| Challenge | India AI Open Round 2 |
| Domain | Data Analytics / Business Intelligence |
| Analysis period | 3 August – 22 November 2026 |
| Night service launch | 28 September 2026 |
| Night delivery window | 12 AM – 4 AM IST |
| Cities | Bengaluru, Mumbai, Gurugram, Hyderabad |
| Raw order rows | 340,249 |
| Assigned experiment users | 42,000 |
| Primary decision | MODIFY the current operating model |

---

## 🎯 Business Problem

Zippto introduced a late-night grocery delivery service across four cities. To encourage adoption, a randomized experiment assigned some customers free night delivery, while the remaining customers continued paying the standard ₹25 delivery fee.

The business needed to understand five things:

1. **Demand:** Are customers actually ordering groceries at night?
2. **Customer behaviour:** Do night customers return and place repeat orders?
3. **Operations:** Are late-night orders delivered on time?
4. **Profitability:** Does each night order generate positive contribution?
5. **Experiment:** Does free delivery increase customer activity enough to justify its cost?

The objective was not simply to measure order volume. It was to determine whether the service could become a sustainable business operation.

---

## 📊 Key Business Findings

The documented analysis produced the following results.

| KPI | Result | Interpretation |
|---|---:|---|
| Cleaned delivered orders | 316,981 | Delivered transactions after cleaning |
| Night-order share | 16.89% | Meaningful late-night demand |
| Night repeat rate | 85.72% | Strong observed repeat behaviour |
| Night AOV | ₹475.08 | Lower than daytime AOV |
| Day AOV | ₹575.30 | Higher average basket value |
| Night on-time delivery | 80.31% | Better than daytime result |
| Day on-time delivery | 66.58% | Lower observed on-time rate |
| Night contribution/order | -₹21.52 | Negative after fixed night-store cost |
| Day contribution/order | +₹97.17 | Positive contribution |
| Night refund rate | 2.72% | Higher than daytime refund rate |
| Duplicate rows removed | 3,702 | Data-quality correction |
| Raw UTC timestamp rows | 102,224 | Required timezone normalization |

### Free-delivery experiment

| Metric | Free delivery | Control |
|---|---:|---:|
| Assigned users | 21,098 | 20,902 |
| Night conversion | 21.53% | 21.18% |
| Night orders per assigned user | 0.7467 | 0.6501 |
| Night AOV | ₹475.54 | ₹474.54 |
| Variable contribution/user | ₹27.82 | ₹40.30 |

**Main finding:** Free delivery increased night-order frequency by approximately **14.85%**, but did not produce a statistically significant improvement in night conversion. It also reduced variable contribution per assigned user by ₹12.48.

---

## 🏗️ Technical Architecture

The project follows a structured analytics workflow.

```text
              RAW DATA SOURCES
                     |
                     v
          DATA PROFILING & CLEANING
              Python / Pandas
                     |
                     v
           ANALYTICAL DATA MODEL
                 DuckDB
                     |
                     v
             SQL BUSINESS LAYER
           Reusable Views and Queries
                     |
          +----------+----------+
          |                     |
          v                     v
    UNIT ECONOMICS        EXPERIMENT ANALYSIS
    Python / SQL          SciPy / Statsmodels
          |                     |
          +----------+----------+
                     |
                     v
           ANALYTICS AGGREGATES
                     |
                     v
           STREAMLIT DASHBOARD
              Plotly Charts
                     |
                     v
          BUSINESS RECOMMENDATIONS
```

### Technology Stack

| Technology | Purpose |
|---|---|
| Python | Main analytics and processing language |
| Pandas | Data cleaning, transformation and aggregation |
| NumPy | Numerical calculations |
| DuckDB | Local analytical database |
| SQL | Business queries and reusable views |
| SciPy | Statistical tests |
| Statsmodels | Statistical analysis |
| Plotly | Data visualization |
| Streamlit | Interactive dashboard |
| Pytest | Validation and testing |
| Git & GitHub | Version control and project hosting |
| Google Antigravity | AI-assisted development |

---

## 🧹 Data Cleaning & Quality Management

Data quality was an important part of this project because incorrect records could affect financial calculations, customer metrics and experiment results.

The cleaning workflow addressed the following issues:

### 1. Duplicate records

A total of 3,702 duplicate rows were identified and removed:

- 1,133 exact duplicates.
- 2,569 hidden duplicates involving cross-system or city variations.

### 2. Timestamp normalization

The raw dataset contained a mixture of UTC and IST timestamps.

- 102,224 rows were identified as UTC.
- Timestamps were normalized to the Asia/Kolkata timezone.
- Night/day classification was performed after timezone normalization.

This was important because UTC-to-IST conversion can move transactions across midnight and change their night/day classification.

### 3. City-name standardization

Multiple city-name variations were mapped into four standardized city names to prevent incorrect grouping and aggregation.

### 4. Test-order removal

900 unique QA/test order rows were excluded from the business analysis.

### 5. Refund attribution

Refund records were linked to their original orders using the base order identifier, ensuring that refunds were attributed to the original order's city, date and daypart.

### Data-quality principle

The raw source data was treated separately from the cleaned analytical data. Cleaning decisions and before/after counts were documented so that the transformations could be reviewed.

---

## 💰 Unit Economics Analysis

One of the most important objectives was to understand whether Night Owl was financially sustainable.

The analysis distinguishes between variable contribution and fully allocated contribution.

### Contribution calculation

The documented baseline calculation is:

```text
Gross Contribution
    = 22% × (GMV - Discount) + Delivery Fee

Variable Contribution
    = Gross Contribution
      - Rider Cost
      - Packaging Cost

Allocated Contribution
    = Variable Contribution
      - Allocated Night Store Cost
```

### Cost assumptions

| Cost component | Assumption |
|---|---:|
| Gross merchandise margin | 22% |
| Packaging cost | ₹7/order |
| Night store operating cost | ₹2,300/store-night |
| Rider cost | Varies by hour |

### Why are night orders unprofitable?

Night orders produce positive variable contribution, but fixed night-store costs make the fully allocated contribution negative.

The model includes a complete grid of 16 night-enabled stores across 56 post-launch nights:

```text
16 stores × 56 nights = 896 store-nights

896 × ₹2,300 = ₹20,60,800
```

This ensures that fixed operating costs are included even for store-nights with zero orders.

| Metric | Night | Day |
|---|---:|---:|
| Contribution per order | -₹21.52 | +₹97.17 |

The result suggests that the current night footprint does not have sufficient order density to cover its fixed operating costs.

---

## 🧪 Free-Delivery Experiment Analysis

The project evaluates the impact of free night delivery using a randomized treatment/control experiment.

### Experiment design

- Treatment group: free night delivery.
- Control group: standard ₹25 delivery fee.
- Total assigned users: 42,000.
- Primary analysis: Intent-to-Treat (ITT).

### Why Intent-to-Treat?

Users were analysed according to their original assigned experiment group, including users who did not place any night orders.

This avoids analysing only customers who converted and helps preserve the randomized comparison.

### Statistical checks

The experiment analysis includes:

- Sample-ratio mismatch testing.
- Pre-launch city balance.
- Pre-launch order and GMV balance.
- Conversion comparison.
- Orders-per-assigned-user comparison.
- Average order value.
- Contribution margin per assigned user.
- Statistical significance testing.
- User-level bootstrap confidence intervals.
- Weekly lift and novelty-decay analysis.

### Important findings

| Experiment result | Finding |
|---|---|
| Night conversion lift | +1.67% relative; not statistically significant |
| Night order frequency lift | +14.85%; statistically significant |
| Night AOV difference | Approximately ₹0.99 |
| Variable contribution/user difference | -₹12.48 |
| Week 16 relative lift | Approximately -0.03% |

**Interpretation:** Free delivery increased ordering frequency, but the promotion did not demonstrate a significant conversion improvement, and its financial contribution was weaker than the control group.

---

## 📈 Dashboard

The project includes a Streamlit dashboard supported by Plotly visualizations.

The dashboard source is available in `app.py`.

The analytics workflow generates aggregate datasets used to present business performance.

The intended dashboard analysis areas include:

- Executive overview and KPI monitoring.
- City-level performance.
- Night versus day comparisons.
- Hourly and weekly economics.
- Customer repeat behaviour.
- Data-quality reporting.
- Experiment performance.
- Business-question results.

**Run the dashboard locally:**

```bash
streamlit run app.py
```

A public dashboard URL should be added here only after a deployment has been completed and verified.

---

## 📁 Repository Structure

```text
Zippto-Night-owl-Analytic/
│
├── app.py
├── README.md
├── requirements.txt
│
├── .streamlit/
│   └── config.toml
│
├── assets/
│   ├── chart_city_pricing_cm.png
│   ├── chart_hourly_cm.png
│   ├── chart_night_waterfall.png
│   ├── chart_weekly_lift_decay.png
│   └── chart_weekly_volume.png
│
├── data/
│   └── processed/
│       └── aggregates/
│           ├── city_night_economics.csv
│           ├── experiment_metrics.csv
│           ├── hourly_economics.csv
│           ├── daily_cube.csv
│           ├── weekly_summary.csv
│           └── ...
│
├── docs/
│   ├── ai_judgment.md
│   ├── build_status.md
│   ├── data_dictionary.md
│   └── data_relationships.md
│
├── reports/
│   ├── answers.csv
│   ├── answers.md
│   ├── data_quality_report.csv
│   ├── data_quality_report.json
│   ├── experiment_summary.json
│   ├── unit_economics_summary.json
│   ├── final_report.md
│   ├── final_report.pdf
│   └── cfo_memo.pdf
│
├── sql/
│   ├── 00_schema_and_views.sql
│   ├── q01_delivered_orders_all_16_weeks.sql
│   ├── q02_net_gmv_by_city_since_launch.sql
│   ├── q03_night_order_share_since_launch.sql
│   ├── q04_aov_night_vs_day_since_launch.sql
│   ├── q05_on_time_pct_night_vs_day.sql
│   ├── q06_contribution_margin_night_vs_day.sql
│   ├── q07_worst_city_night_cm.sql
│   ├── q08_night_repeat_rate.sql
│   ├── q09_refund_rate_night_vs_day.sql
│   ├── q10_duplicate_order_rows_removed.sql
│   ├── q11_raw_utc_timestamp_rows.sql
│   └── q12_experiment_night_orders_per_assigned_user.sql
│
├── src/
│   ├── profile_raw.py
│   ├── data_cleaning.py
│   ├── build_duckdb.py
│   ├── business_questions.py
│   ├── unit_economics.py
│   ├── experiment_analysis.py
│   ├── dashboard_data.py
│   ├── generate_charts_and_reports.py
│   └── run_pipeline.py
│
└── tests/
    ├── independent_audit.py
    └── test_validation.py
```

---

## 🚀 Run the Project Locally

### Prerequisites

- Python 3.10 or later (use the version compatible with the project dependencies).
- Git.
- Visual Studio Code or another Python editor.

### 1. Clone the repository

```bash
git clone https://github.com/RAHULIDIGA/Zippto-Night-owl-Analytic.git
cd Zippto-Night-owl-Analytic
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the analytics pipeline

The full pipeline requires the original raw challenge files in the expected `data/raw/` location.

```bash
python src/run_pipeline.py
```

### 5. Generate charts and reports

```bash
python src/generate_charts_and_reports.py
```

### 6. Run validation tests

```bash
pytest -v tests/test_validation.py
```

### 7. Start the dashboard

```bash
streamlit run app.py
```

---

## 🧠 AI-Assisted Development & Transparency

This project was developed as part of a hackathon with a limited development timeframe.

I deliberately chose to experiment with AI-assisted development to understand how effectively AI tools could help build an end-to-end analytics project under time constraints.

I used **Google Antigravity and AI assistance** for:

- Project planning and initial architecture.
- Python and SQL code scaffolding.
- Data-cleaning workflow development.
- Analytical query drafting.
- Dashboard structure and visualization development.
- Debugging and documentation.

### What I learned about AI-assisted development

AI can significantly accelerate development, but generated code and analytical outputs should never be trusted without validation.

During this project, important review areas included:

- Hidden cross-system duplicate identification.
- The order of operations in duplicate counting.
- DuckDB timestamp type handling.
- Refund attribution to original orders.
- The difference between variable contribution and fixed-cost-allocated contribution.

The project documentation also describes an independent audit that recalculated important outputs and reconciled dashboard aggregates.

**My honest disclosure:** This is an AI-assisted hackathon project. I do not claim that every line of code was independently written by me.

My next learning objective is to independently reproduce more of the Python, SQL, data-cleaning and statistical logic, understand every major component, and use AI as a productivity assistant rather than depend on it completely.

---

## 🏁 Business Recommendation

<blockquote>
<strong>Final decision: MODIFY — retain the demand opportunity, but redesign the operating and pricing model before expansion.</strong>
</blockquote>

The analysis shows that late-night delivery has meaningful demand and repeat customer behaviour. However, the current operating model produces negative fully allocated contribution.

The free-delivery experiment also shows that increased order frequency does not automatically translate into better profitability.

### Recommended next steps

1. End blanket free night delivery and test the standard ₹25 delivery fee.
2. Use Bengaluru as the first paid-delivery operating test.
3. Optimize Mumbai's order density and refund performance.
4. Evaluate a smaller night-store footprint in Hyderabad and Gurugram.
5. Investigate the higher night refund rate.
6. Conduct a longer controlled experiment before expanding the service.

These are analytical recommendations for future testing, not changes already implemented by Zippto.

---

## ⚠️ Limitations & Responsible Reporting

- The post-launch observation window covers only eight weeks.
- Long-term retention, customer lifetime value and seasonal effects are not established.
- Refund treatment involves assumptions, so alternative contribution scenarios are documented.
- City-level paid-delivery estimates are counterfactual scenarios, not observed post-change outcomes.
- The report presents documented project outputs; it is not a fresh execution of the raw-data pipeline.
- The original challenge data is not included as a public raw-data distribution. The full pipeline requires the original files supplied for the challenge.
- Results should be reproduced and verified against the original inputs before being used for real business decisions.

---

## 📚 Supporting Documentation

| Resource | Location |
|---|---|
| Detailed business report | `reports/final_report.pdf` |
| CFO memo | `reports/cfo_memo.pdf` |
| Business-question answers | `reports/answers.md` |
| SQL queries | `sql/` |
| Data dictionary | `docs/data_dictionary.md` |
| Data relationships | `docs/data_relationships.md` |
| AI judgment and validation | `docs/ai_judgment.md` |
| Data-quality results | `reports/data_quality_report.csv` |
| Experiment results | `reports/experiment_summary.json` |
| Unit economics | `reports/unit_economics_summary.json` |

---

## 👨‍💻 About the Author

**Rahul Idiga**

B.Tech – Computer Science and Engineering (AI & Data Engineering)

Interested in Data Analytics, Data Engineering, Business Intelligence, SQL, Python and cloud-based data solutions.

<p>
  <a href="https://github.com/RAHULIDIGA">GitHub</a> ·
  <a href="https://www.linkedin.com/in/rahul-idiga-46941a316/">LinkedIn</a> ·
  <a href="https://leetcode.com/u/Rahulidiga/">LeetCode</a>
</p>

---

<p align="center">
  <strong>Built as an AI-assisted hackathon experiment.</strong><br/>
  Learning, validating, analysing and improving — one project at a time.
</p>
