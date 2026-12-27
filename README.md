# 🌙 Zippto Night Owl Analytics
### Are Late-Night Grocery Deliveries Making or Losing Money?

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-DuckDB-yellow?style=for-the-badge&logo=databricks&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![AI Assisted](https://img.shields.io/badge/Development-AI_Assisted-purple?style=for-the-badge)

**An end-to-end Data Analytics project exploring late-night grocery delivery profitability, customer behaviour, unit economics, and randomized free-delivery experimentation.**

---

## 📌 Project Overview

Zippto is a fictional 10-minute grocery delivery platform that introduced midnight-to-4 AM delivery across four cities.

To encourage adoption, the company randomly assigned half of its users to a free-delivery experiment, while the remaining users continued with the standard delivery experience.

This created an important business question:

**Does late-night delivery create long-term customer habits and business value, or does it generate additional operational costs that outweigh its revenue?**

The objective of this project is to analyze approximately 300,000 orders across 16 weeks, investigate customer purchasing patterns, evaluate delivery economics, and provide data-driven recommendations to business stakeholders.

## 🎯 Business Objectives

- Understand late-night versus daytime ordering behaviour.
- Evaluate revenue and profitability across cities.
- Calculate contribution margin after discounts and operational costs.
- Analyze customer repeat-purchase behaviour.
- Investigate refund rates and delivery performance.
- Evaluate the free-delivery experiment.
- Identify whether the night delivery strategy should continue, change, or stop.
- Present findings through an interactive business intelligence dashboard.

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Data analysis and transformation |
| Pandas | Data cleaning and manipulation |
| NumPy | Numerical computations |
| DuckDB | Analytical database and SQL queries |
| SQL | Business metrics and aggregations |
| SciPy | Statistical hypothesis testing |
| Statsmodels | Statistical analysis and confidence intervals |
| Plotly | Interactive visualizations |
| Streamlit | Interactive analytics dashboard |
| Git & GitHub | Version control and project documentation |
| Google Antigravity | AI-assisted development environment |

## 🏗️ Project Architecture

```text
              Raw Dataset
                   |
                   v
           Data Exploration
                   |
                   v
          Python + Pandas
             Data Cleaning
                   |
                   v
            Cleaned Data
                   |
                   v
             DuckDB + SQL
          Analytical Queries
                   |
          +--------+--------+
          |                 |
          v                 v
     Unit Economics     A/B Testing
          |                 |
          +--------+--------+
                   |
                   v
           Streamlit Dashboard
                   |
                   v
          Business Insights
                   |
                   v
           CFO Recommendation
```

## 🧹 Data Quality & Preparation

The project addresses real-world data quality challenges, including:

- Duplicate order records.
- Inconsistent city naming conventions.
- Mixed UTC and IST timestamps.
- Negative refund transactions.
- Test orders.
- Missing and inconsistent values.
- Referential integrity between datasets.

A reproducible cleaning workflow is used to preserve raw data, document transformations, and validate the cleaned datasets.

All night-order classifications are based on normalized IST timestamps.

## 📊 Business Questions & Analysis

The analysis addresses 12 business questions:

| # | Business Question |
|---|---|
| 01 | How many delivered orders remain after cleaning? |
| 02 | What is the net GMV by city? |
| 03 | What percentage of orders are placed at night? |
| 04 | How does average order value compare between night and day? |
| 05 | What is the on-time delivery percentage? |
| 06 | What is the contribution margin per order? |
| 07 | Which city has the lowest night contribution margin? |
| 08 | What percentage of night customers are repeat customers? |
| 09 | How do night and day refund rates compare? |
| 10 | How many duplicate order rows were removed? |
| 11 | How many raw records originally contained UTC timestamps? |
| 12 | How does free delivery affect night orders per assigned user? |

Each question is supported by SQL analysis and documented business definitions.

## 💰 Unit Economics

A major focus of this project is understanding the actual profitability of late-night delivery.

The contribution margin calculation follows:

**Net Revenue**

GMV − Discounts − Refunds

**Contribution**

Net Revenue − Rider Cost − Packaging Cost − Night Store Cost

**Contribution Margin per Order**

Total Contribution ÷ Delivered Orders

The analysis considers hourly rider expenses, packaging expenses, and store-night operating costs, including store-nights without orders.

## 🧪 A/B Experiment Analysis

The project investigates the impact of free delivery using the randomized treatment and control groups.

Key measurements include:

- Conversion rate.
- Night orders per assigned user.
- Average order value.
- Contribution margin.
- Treatment lift.
- Statistical significance.
- 95% confidence intervals.
- Weekly performance and potential novelty effects.

The analysis aims to distinguish genuine behavioural improvements from short-term promotional effects.

## 📈 Interactive Dashboard

The Streamlit dashboard is designed to help stakeholders explore:

1. Executive Overview.
2. Night vs Day Economics.
3. Customer Behaviour.
4. Experiment Results.
5. Data Quality.
6. Business Questions and Answers.
7. CFO Decision Summary.

Interactive filters include city, week, hour band, and experiment group.

**Live Dashboard:** [Add your deployed dashboard URL]

## 🤖 AI-Assisted Development: An Experiment

One of the interesting aspects of this project was not only the business problem but also the development approach.

I deliberately used this assignment as an opportunity to experiment with Generative AI development tools.

My objective was to explore a question:

**Can AI tools meaningfully accelerate the development of an end-to-end Data Analytics project while maintaining analytical accuracy and business understanding?**

I used Google Antigravity as my primary AI-assisted development environment to experiment with:

- Understanding dataset structures and schemas.
- Generating Python data-cleaning workflows.
- Creating SQL queries for business questions.
- Developing statistical analysis workflows.
- Building dashboard components.
- Preparing technical documentation.
- Identifying errors and debugging code.

### Why did I choose this approach?

Given the limited development time, I wanted to test how effectively AI could accelerate a real-world analytics workflow.

Rather than spending the entire development period writing every component manually, I experimented with AI-assisted coding and reviewed the generated implementation.

### What did I learn?

- AI can significantly accelerate repetitive coding and documentation tasks.
- Generated SQL and Python code still require independent verification.
- Understanding business definitions is more important than simply generating queries.
- Incorrect assumptions about timestamps, refunds, and cost allocation can produce misleading business conclusions.
- Statistical analysis requires human judgment and careful interpretation.

### My future learning direction

This project is an AI-assisted development experiment, not a claim that I independently wrote every line of code.

Going forward, I want to strengthen my ability to build analytical solutions independently, write SQL and Python from scratch, understand statistical methods deeply, and make business decisions based on my own analytical reasoning.

**My goal is to use AI as a productivity tool while developing the technical judgment required to work independently as a Data Analyst.**

## 📁 Repository Structure

```text
zippto-night-owl-analytics/
│
├── app.py
├── requirements.txt
├── README.md
│
├── data/
│   └── processed/
│
├── src/
│   └── data_cleaning.py
│
├── sql/
│   ├── q01_delivered_orders.sql
│   ├── q02_net_gmv_city.sql
│   ├── q03_night_order_share.sql
│   ├── q04_average_order_value.sql
│   ├── q05_on_time_delivery.sql
│   ├── q06_contribution_margin.sql
│   ├── q07_city_night_margin.sql
│   ├── q08_night_repeat_rate.sql
│   ├── q09_refund_rate.sql
│   ├── q10_duplicate_orders.sql
│   ├── q11_utc_timestamps.sql
│   └── q12_experiment_analysis.sql
│
├── notebooks/
│   ├── data_exploration.ipynb
│   └── experiment_analysis.ipynb
│
├── reports/
│   ├── final_report.pdf
│   ├── cfo_memo.pdf
│   └── answers.csv
│
├── docs/
│   ├── data_dictionary.md
│   ├── data_quality_report.md
│   └── ai_judgment.md
│
└── tests/
```

*Repository structure may evolve during development.*

## 🚀 Running the Project Locally

Clone the repository:

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd zippto-night-owl-analytics
```

Create a virtual environment:

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the dashboard:

```bash
streamlit run app.py
```

## 📑 Project Deliverables

- [ ] Data cleaning and quality report.
- [ ] SQL queries for all 12 business questions.
- [ ] Contribution margin analysis.
- [ ] A/B experiment analysis.
- [ ] Interactive dashboard.
- [ ] One-page CFO recommendation memo.
- [ ] Final project report.
- [ ] AI usage and validation documentation.

## ⚠️ Important Notes

This is a portfolio and business analytics case study based on the supplied Zippto assignment dataset. Business recommendations must be interpreted within the limitations of the available data, cost assumptions, and experiment design.

The numerical findings should be taken from the validated project outputs, not assumed from the assignment description.

---
### AI-Assisted Development: A Hackathon Experiment

This project was developed as part of a hackathon challenge within a limited timeframe. Due to the short development window, I decided to experiment with AI-assisted development tools, particularly **Google Antigravity**, to understand how effectively AI could help build an end-to-end data analytics solution.

My intention was not just to complete the challenge, but also to explore the capabilities and limitations of AI in practical data analytics work.

I used AI assistance for tasks such as:
- Structuring the project and planning the workflow.
- Generating and refining Python and SQL code.
- Exploring data-cleaning approaches and analytical methods.
- Developing the dashboard and organizing the project documentation.
- Debugging errors and improving the implementation.

**My honest approach:** This is an AI-assisted hackathon project, and I do not claim that every line of code was independently written by me. AI-generated outputs need to be reviewed, tested, and validated, especially when they involve business metrics and financial calculations.

**What I want to learn next:** I plan to revisit the project, understand each component in depth, independently implement more of the Python and SQL logic, and strengthen my analytical and statistical skills. My goal is to use AI as a productivity tool while developing the ability to build and explain solutions independently.

For me, this project is both a hackathon submission and a practical experiment to understand how AI can support real-world analytics engineering.


## 👨‍💻 Author

**Rahul Idiga**

B.Tech – Computer Science Engineering (AI & Data Engineering)

Interested in Data Analytics, Data Engineering, Business Intelligence, and Cloud Technologies.

- **GitHub:** [RahulIdiga9380](https://github.com/Rahuldiga9380)
- **LinkedIn:** [Rahul Idiga](https://www.linkedin.com/in/rahul-idiga-46941a316/)
- **LeetCode:** [Rahulidiga](https://leetcode.com/u/Rahulidiga/)

---

*Built as an AI-assisted analytics experiment to explore the intersection of Generative AI, data analytics, statistical reasoning, and business decision-making.*
