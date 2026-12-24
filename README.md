# Olist Delivery Performance & Customer Review Analysis

![Python](https://img.shields.io/badge/Python-3.14%20tested-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-3.1.2-150458?logo=pandas&logoColor=white)
![License: MIT](https://img.shields.io/badge/Code%20License-MIT-green.svg)
![Dataset: CC BY-NC-SA 4.0](https://img.shields.io/badge/Dataset-CC%20BY--NC--SA%204.0-lightgrey.svg)

**Status:** Completed learning project (first Python data analysis project).

An end-to-end, reproducible analytics project investigating why customer review scores fluctuate across **Olist** (a Brazilian online marketplace with ~100k orders from 2016–2018). Built as a realistic operational investigation, the repo combines exploratory analysis in Jupyter, a reusable object-oriented pipeline (`OlistAnalyzer`), computed metrics (`reports/metrics.json`), 14 publication-quality charts, a 16-page PDF report, pytest tests, and a full learning cheat sheet (`documentation.md`).

### Table of Contents
- [About This Project](#about-this-project)
- [The Scenario](#the-scenario)
- [Project Journey (7 Phases)](#project-journey-7-phases)
- [Headline Findings](#headline-findings)
- [Full Report](#full-report)
- [Tech Stack & Skills Demonstrated](#tech-stack--skills-demonstrated)
- [Repository Structure](#repository-structure)
- [How to Run](#how-to-run)
- [Reuse Next Quarter](#reuse-next-quarter)
- [Testing Error Handling](#testing-error-handling)
- [What I Learned](#what-i-learned)
- [Limitations & Possible Next Steps](#limitations--possible-next-steps)
- [Dataset Credit & Author](#dataset-credit--author)

---

## About This Project

This is a self-directed learning project and my **first Python data analysis project**. I wanted hands-on practice with Python, pandas, NumPy, Matplotlib/Seaborn, OOP, and clean-code habits on messy, real-world relational data rather than toy datasets.

I framed the work around a realistic manager email so every analysis step had a clear purpose: each chart and table answers a business question. I learned by doing—working from hints instead of ready-made solutions—made real mistakes along the way (deduplicating on the wrong column, mixing row-level and order-level metrics, truncating chart axes, a logging bug), and documented each fix inside both the notebook and [`documentation.md`](documentation.md). Those mistakes are part of the project's value.

---

## The Scenario

> *"Our growth looks good, but customer review scores have been inconsistent. We suspect late deliveries, but we're not sure. Some product categories and regions also seem to perform worse than others. I need a report in 2 weeks: what's going wrong, where, and what should we do about it? Also, build something reusable, because we'll want to run this analysis again next quarter."*
>
> — Head of Operations

---

## Project Journey (7 Phases)

1. **Robust data loading:** Built `OlistAnalyzer` with custom exceptions (`SchemaValidationError`, `DataLoadError`), structured logging, a `@timer` decorator, and schema validation that collects every error before raising once.
2. **Cleaning and merging:** Cleaned 9 relational CSV tables (handling valid vs. invalid nulls, latest review per order, missing category translations, aggregated payments) and verified row counts after every left join (`99,418` orders → `113,401` item rows).
3. **Feature engineering:** Added fractional `delivery_days`, `delay_days`, `is_late`, `order_value`, `freight_ratio`, purchase time columns (`purchase_month`, `purchase_weekday`, `purchase_hour`), and `review_category` (`113,401 × 45`).
4. **Exploratory analysis:** Answered all 9 manager questions plus a direct independence check (holding lateness fixed to test whether states and categories hurt reviews on their own).
5. **Visualization:** Built 14 consistent, color-blind-friendly charts with honest axes, clear units, and source notes.
6. **Reusable refactoring:** Packaged cleaning, merging, feature engineering, and parameterized analysis methods into `OlistAnalyzer` with a one-call `.run()` method.
7. **Business summary & recommendations:** Compiled findings, prioritized actions, owners, success metrics, and limitations into a consulting-style PDF report.

---

## Headline Findings

*(Window: delivered orders, **Jan 2017 – Aug 2018**, unless noted. Partial months Sep–Dec 2016 and Sep–Oct 2018 are excluded from trends and windowed tables.)*

- **A late order is about 5.9x as likely to receive a negative review (54.1% vs. 9.2%):** Across 95,809 delivered, reviewed orders (all dates, order-level), late orders average **2.56** stars versus **4.29** when on time — a **1.73-point** gap.
- **The damage cliff starts at 4+ days late:** Negative reviews jump from **19.1%** (1–3 days late) to **61.3%** (4–7 days late, avg **2.31**), then plateau near **78%** (8–14 days: **78.1%**, >14 days: **78.8%**). The **5,022** orders arriving 4+ days late (**65.6%** of late orders) hold **3,636 of 4,140** late negative reviews (**87.8%**).
- **Lateness is intermittent, not steady:** Baseline months sit around 3–5% late (windowed overall: **8.13%**), spiking to **14.3%** in Nov 2017 (Black Friday volume surge) and **16.0% / 21.4%** in Feb–Mar 2018 (no volume spike; cause unknown), then rising again to **10.4%** in Aug 2018.
- **States = logistics problem; categories = product/seller problem:** Across 24 reliable states (100+ orders), late % correlates strongly with review score (**r = −0.88**), led by AL (24.0%), MA (19.7%), PI (16.0%), CE (15.4%), and SE (15.4%). On-time scores are flat across states (**4.15–4.40** under `review_answer_timestamp`; RN = 4.396, vs. 4.393 under `review_creation_date`). Across 53 categories (100+ items), correlation is only **r = −0.11**, and on-time scores span **3.62** (`office_furniture`) to **4.60** (`books_general_interest`).
- **Damage across sellers is widely spread:** The worst single seller (`7c67e144...`) causes only **2.45%** of all negatives. **78 problem sellers** (out of 455 with 50+ items) cause **22.1%** of negatives: **44 logistics-fix** (10.6%, avg late **16.0%**), **9 mixed** (6.1%, led by `7c67e144...` in `office_furniture`), and **25 quality-fix** (5.4%).

| Late vs. On-Time Sentiment | Delay-Severity Cliff |
| :---: | :---: |
| ![Late vs On-time review sentiment](reports/figures/03_late_vs_ontime_sentiment.png) | ![Delay severity cliff](reports/figures/04_delay_severity.png) |

| Independence Check: States vs. Categories |
| :---: |
| ![Independence check comparing states and categories](reports/figures/09_independence_check.png) |

---

## Full Report

Read the complete 16-page consulting-style report here:
**[Olist Delivery and Review Analysis Report (PDF)](reports/Olist_Delivery_and_Review_Analysis_Report.pdf)**

Every number in the PDF and the headline findings is computed by code and stored in [`reports/metrics.json`](reports/metrics.json). *(The doubts and answers in `documentation.md` are hand-written learning notes.)*

---

## Tech Stack & Skills Demonstrated

- **Data & analysis:** Python, pandas (merges, named aggregations, `pivot_table`, MultiIndex, `cut`/`qcut`, `crosstab`, `Period`), NumPy (`np.select`, `np.polyfit`, vectorized calculations)
- **Visualization:** Matplotlib, Seaborn, `adjustText` (color-blind-friendly palettes, twin axes, honest axes, annotations, heatmaps)
- **Software engineering:** OOP (`OlistAnalyzer`), decorators (`@timer` with `functools.wraps`), structured `logging`, custom exceptions (`SchemaValidationError`, `DataLoadError`), set-based schema validation, parameterized methods, `pytest` unit/integration tests
- **Reporting & reproducibility:** Automated metrics export (`reports/metrics.json`), 14 publication-ready PNG figures, and a styled 16-page PDF report included in `reports/`

---

## Repository Structure

```text
Olist-Data-Analysis/
├── reports/
│   ├── Olist_Delivery_and_Review_Analysis_Report.pdf
│   ├── metrics.json                                # Single source of truth for all reported figures
│   └── figures/                                    # 14 generated PNG charts (200 dpi)
├── tests/
│   └── test_pipeline.py                            # pytest suite for validation, errors, shapes, is_late
├── olist_analyzer.py                               # Reusable pipeline + parameterized analysis class
├── main.py                                         # Quick CLI runner for core pipeline outputs
├── olist-data-analysis.ipynb                       # Full exploratory notebook with notes and TOC
├── documentation.md                                # Complete learning cheat sheet & doubts log
├── requirements.txt                                # Pinned dependencies
├── LICENSE                                         # MIT (code) + CC BY-NC-SA 4.0 note (dataset)
├── .gitignore                                      # Excludes venv, raw/output CSVs, caches, local scripts
├── .gitattributes                                  # Line-ending normalization rules
└── README.md
```

*(Raw CSVs in `Brazilian E-Commerce Public Dataset by Olist/` and generated CSVs in `outputs/` are excluded from git via `.gitignore`. Local report-builder scripts `build_report.py` and `pdf_builder.py` are also currently listed in `.gitignore` — see "How to Run" below.)*

---

## How to Run

### 1. Clone and set up a virtual environment

*Tested on **Python 3.14.0**, **pandas 3.1.2**, and **NumPy 2.5.5**.*

```bash
git clone https://github.com/Anmol-06/Olist-Data-Analysis.git
cd Olist-Data-Analysis

python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Download the dataset

Download the **Brazilian E-Commerce Public Dataset by Olist** from Kaggle (`olistbr/brazilian-ecommerce`) and extract the 9 CSV files into:

```text
Brazilian E-Commerce Public Dataset by Olist/
```

*(Optional alternative: install `kagglehub` with `pip install kagglehub` and download via Python. `kagglehub` and `adjustText` are already pinned in `requirements.txt`.)*

### 3. Run the pipeline and tests

```bash
python main.py          # Runs OlistAnalyzer end-to-end, saves outputs/, and prints core checks
pytest                  # Runs validation, error-handling, shape, and is_late tests
```

*(If `build_report.py` and `pdf_builder.py` are present locally, `python build_report.py` regenerates `reports/metrics.json`, `reports/figures/*.png`, and `reports/Olist_Delivery_and_Review_Analysis_Report.pdf`. Both scripts are currently git-ignored in `.gitignore`. You can also open `olist-data-analysis.ipynb` to explore every chart, note, and analysis step interactively.)*

---

## Reuse Next Quarter

Pass any folder containing updated Olist CSVs with the same schema. **Call `.run()` first** (to load, clean, merge, and engineer features) before calling `state_report(...)` or any other analysis method:

```python
from olist_analyzer import OlistAnalyzer

analyzer = OlistAnalyzer("path/to/next_quarter_csvs").run()

# Core late-delivery impact
print(analyzer.late_delivery_impact())

# Re-run regional report for a new date window
print(analyzer.state_report(date_from="2018-09", date_to="2018-11", min_orders=50))

# Other parameterized methods
monthly = analyzer.monthly_summary(date_from="2017-01", date_to="2018-08")
cats, cat_fit = analyzer.category_summary(min_items=100)
sellers = analyzer.seller_summary(min_items=50, low_late_cut=8.0, high_late_cut=10.0)
```

---

## Testing Error Handling

`OlistAnalyzer.load()` validates all 9 files and collects every missing-file, empty-file, parser, or missing-column error before clearing `self.tables` and raising a single `DataLoadError` summary. You can test the failure path in two ways:

1. **Automated tests (no raw data required):** `pytest` creates temporary broken folders and asserts both missing-column validation and `DataLoadError` behavior.
2. **Local broken copy:** Point `OlistAnalyzer("test_data").load()` at a deliberately broken copy of the dataset (missing `translation`, 0-byte `orders` and `products`) to inspect the full multi-error log output.

*(If you only cloned the repo, run `pytest`—no dataset download is required for the error-handling and synthetic logic tests.)*

---

## What I Learned

- **Check the grain before computing anything:** Item-level (`order_value`, categories, sellers, freight) vs. order-level (`is_late`, `review_score`, `total_payment`, states, timing) changes answers dramatically.
- **Test independence, not just correlation:** Holding `is_late` fixed revealed that states hurt reviews through lateness while categories hurt reviews independently.
- **Not every null is an error:** 23 `delivered` rows missing delivery dates were bugs; nulls on `canceled` or `shipped` orders were valid.
- **Honest thresholds and charts matter:** A single 8% cut overstated logistics blame for sellers; adding an 8–10% "mixed" band gave a fairer diagnosis. Non-zero axes on bar charts exaggerate small drops, so line plots with stated spans were used instead.
- **Full notes:** See [`documentation.md`](documentation.md) for the complete phase-by-phase notes, 50+ pandas/Python patterns, mistakes log, and Q&A table.

---

## Limitations & Possible Next Steps

**Key limitations:** Observational data (association, not causation); no carrier-level tracking data (Feb–Mar 2018 spike cause unknown); partial months excluded; `payment_type` uses the first method per order only; self-selected reviews; 23 delivered orders dropped; 1 delivered order lacks a payment record; data ends August 2018.

**Next steps:**
- Statistical hypothesis tests (`scipy.stats`) for delay-bracket gaps and state/category differences
- RFM customer segmentation using `customer_unique_id`
- Interactive geolocation map aggregating the deduplicated `geolocation` table by zip prefix
- Expanded pytest coverage across all parameterized analysis methods
- A lightweight web app where a manager uploads CSVs, enters a question, and receives a generated report

---

## Dataset Credit & Author

- **Dataset:** *Brazilian E-Commerce Public Dataset by Olist*, Kaggle (`olistbr/brazilian-ecommerce`), licensed under **CC BY-NC-SA 4.0** (credit the source; non-commercial use).
- **Code license:** MIT (see [`LICENSE`](LICENSE)).
- **Author:** Anmol Kumar Gorain — [GitHub](https://github.com/Anmol-06) · [LinkedIn](https://www.linkedin.com/in/anmol-kumar-gorain/)
