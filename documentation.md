# Olist Data Analysis — Complete Learning Cheat Sheet & Reference (`documentation.md`)

> A simple, honest, practical reference built directly from my notebook notes (`olist-data-analysis.ipynb`), real mistakes, real doubts, and the refactored `OlistAnalyzer` pipeline. Every reported finding matches [`reports/metrics.json`](reports/metrics.json).

---

## 1. How to Use This Document & Project Map

Use this guide in two ways:
- **Revising concepts quickly?** Jump to **Section 3 (Ranked Concepts)** or **Section 4 (40+ Code Patterns)**.
- **Stuck on a "why did we do it this way?" question?** Jump to **Section 5 (My Doubts & Answers)** or **Section 7 (Mental Models)**.

### Project Map (7 Phases)

| Phase | Goal | Key Output |
|---|---|---|
| **1. Robust loading** | Load 9 CSVs safely with validation, logging, custom exceptions, and timing | `OlistAnalyzer.load()`, `@timer`, `DataLoadError`, `SchemaValidationError` |
| **2. Cleaning & merging** | Clean nulls/dupes/translations, aggregate payments, left-join into one master table | `99,418` orders → `113,401 × 36` rows |
| **3. Feature engineering** | Turn raw dates, prices, and scores into analyzable columns | `113,401 × 45` master table |
| **4. Exploratory analysis** | Answer all 9 manager questions + the independence check | `late_delivery_impact()`, `state_report()`, category/seller/freight/payment/timing tables |
| **5. Visualization** | Build honest, readable charts with clear units and annotations | 14 charts in `reports/figures/` |
| **6. Refactor to OOP** | Package everything into a reusable, one-call pipeline | `OlistAnalyzer(folder).run()` |
| **7. Business report** | Communicate findings, recommendations, owners, metrics, and caveats | `reports/Olist_Delivery_and_Review_Analysis_Report.pdf` |

---

## 2. Phase-by-Phase Journey

### Phase 1: Loading & Inspecting (9 Raw CSVs)
- **What I did:** Loaded all 9 CSVs (`orders`, `customers`, `geolocation`, `items`, `payments`, `reviews`, `products`, `sellers`, `translation`), checking `.shape`, `.dtypes`, `.isna().sum()`, and `.duplicated().sum()`. Later refactored loading into `OlistAnalyzer.load()` with schema validation.
- **Why:** Catch missing files, empty CSVs, bad schemas, and text-stored dates before doing any math.
- **Decision:** Keep all 9 raw tables in a dict (`self.tables`) keyed by short names, driven by `FILES`, `DATE_COLUMNS`, and `EXPECTED_COLUMNS` constants.
- **Mistake & fix:** Initially wrote `logging` calls with more arguments than `%s` placeholders (raises a logging `TypeError`). Fixed by matching every `%s`/`%d`/`%.4f` placeholder one-to-one with its argument.

### Phase 2: Cleaning & Merging
- **What I did:**
  - **Orders (`99,441 → 99,418`):** Converted 5 date columns with `pd.to_datetime`. Dropped 23 rows marked `delivered` that were missing approval (14), carrier (2), or customer delivery date (8, with 1 overlap). Kept canceled/shipped nulls.
  - **Reviews (`99,224 → 98,673`):** Sorted by date and dropped duplicate `order_id` rows keeping `"last"`. *(Note: the notebook originally sorted by `review_creation_date`, while `OlistAnalyzer._clean_reviews()` sorts by `review_answer_timestamp`; 33 of 98,673 orders differ in score, with negligible effect on aggregates.)*
  - **Products (`32,951 → 32,951`):** Kept all 611 rows with missing values. Filled missing `product_category_name` with `"unknown"` (`1,602` item rows, ~1.4%). Merged the translation file and filled 2 untranslated categories (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`) with their Portuguese names.
  - **Payments (`103,886 → 99,440`):** Aggregated to one row per `order_id` (`total_payment = sum`, `max_payment_instalment = max`, `payment_type = first`) before merging.
  - **Geolocation (`1,000,163` rows):** Found `261,831` exact duplicates. Dropped duplicates in EDA; left unmerged from master (still multiple rows per zip prefix — needs zip-level aggregation if used later).
  - **Merges (all `how="left"` from `orders`):**
    - `+ customers` on `customer_id` → `(99,418, 12)`
    - `+ reviews` on `order_id` → `(99,418, 18)`
    - `+ items` on `order_id` → `(113,401, 24)` *(predicted growth 13,984 matched actual 13,983)*
    - `+ products` on `product_id` → `(113,401, 33)`
    - `+ payments` on `order_id` → `(113,401, 36)`
- **Mistake & fix:** First deduplicated `reviews` on `review_creation_date` instead of `order_id`, leaving only 636 rows (one per day). Reloaded and deduplicated on `order_id`.

### Phase 3: Feature Engineering (`36 → 45` columns)
- **What I did:**
  - `delivery_days` = `(order_delivered_customer_date - order_purchase_timestamp).dt.total_seconds() / 86400`
  - `delay_days` = `(order_delivered_customer_date - order_estimated_delivery_date).dt.total_seconds() / 86400`
  - `is_late` = `(order_status == "delivered") & (delay_days > 0)`
  - `order_value` = `price + freight_value` (item-level)
  - `freight_ratio` = `freight_value / price` (median ~0.23, max 26.24, zero `inf` values)
  - `purchase_month` = `.dt.to_period("M")`, `purchase_weekday` = `.dt.day_name()`, `purchase_hour` = `.dt.hour`
  - `review_category` via `np.select` (`1–2 → negative`, `3 → neutral`, `4–5 → positive`, `default=None` so missing reviews stay null)
- **Mistakes & fixes:**
  1. `.dt.days` truncated 13 hours to `0` → switched to `.dt.total_seconds() / 86400`.
  2. `.dt.day_name` without `()` saved the method object instead of strings → added `()`.
  3. `np.select` failed with default `0` (mixing int and str) → used `default=None`.

### Phase 4: Exploratory Analysis (9 Manager Questions + Independence Check)
- **Core result (all dates, delivered, reviewed, order-level, `n = 95,809`):** On-time `88,149` orders avg **4.29** (**9.2%** negative) vs. late `7,660` orders avg **2.56** (**54.1%** negative). Gap **1.73 pts** (~**5.9x** negative risk).
- **Delay severity (windowed, `n = 95,545`):** Non-linear cliff — `1–3d` late: 19.1% neg → `4–7d` late: **61.3%** neg (avg **2.31**) → `8–14d`: **78.1%** → `>14d`: **78.8%**. The **5,022** orders arriving 4+ days late (**65.6%** of late orders) account for **3,636 of 4,140** late negative reviews (**87.8%**).
- **Q1 Growth:** Delivered orders grew **9.5x** (748 in Jan 2017 → 7,069 in Jan 2018), Black Friday spike 7,288 / R$ 1.15M, 2018 plateau ~6,597/mo. Revenue per order flat (R$ 146–170) → volume-driven.
- **Q2 Late rate over time:** Normal 3–5%; Nov 2017 **14.3%** (volume); Feb–Mar 2018 **16.0% / 21.4%** (no volume spike; cause unknown); Jun 2018 **1.4%**; Aug 2018 **10.4%**.
- **Q3/Q5 States (`min_orders=100`, 24 states):** Worst late %: AL 24.0, MA 19.7, PI 16.0, CE 15.4, SE 15.4. Slowest raw speed: RR 29.9d (n=40), AP 27.2d (n=67), AM 26.4d (n=145). SP: 8.7d, 5.9% late. Correlation **r = −0.88**, slope **−0.022**.
- **Q4 Categories (`min_items=100`, 53 categories):** Correlation **r = −0.11**. Worst: `office_furniture` (3.52, 25.3% neg, 8.9% late, 1,649 items). Best: `books_general_interest` (4.51), `books_technical` (4.39), `food_drink` (4.36), `luggage_accessories` (4.35).
- **Independence check (holding lateness fixed):** State on-time scores are flat (**4.15–4.40** under `review_answer_timestamp`; RN is `4.396`, vs `4.393` under `review_creation_date` → lateness effect; late penalty typically 1.5–2.0 pts, range **1.1–2.4** across 22 states with 30+ late orders). Category on-time scores spread **3.62–4.60** (→ product/seller effect; late penalty roughly **0.9–2.3** across 33 categories with 30+ late items).
- **Q6 Freight:** Quintiles dip only ~**0.12 pts** on-time (`4.27 → 4.15`) and ~**0.13 pts** late (`2.60 → 2.47`), starting above ratio ~**0.28** (~14x weaker than lateness).
- **Q7 Payments:** Credit card **75.9%**, boleto **19.9%**, voucher **2.7%**, debit **1.5%** (first method only). Mean max installments by order-value quintile: all methods `1.57 → 4.72`, credit card only `1.81 → 5.59`.
- **Q8 Sellers (`min_items=50`, 455 sellers):** Damage is spread widely (worst seller `7c67e144...` = **2.45%**; top 21 = 25%). **78 problem sellers** = **22.1%** of negatives: 44 logistics-fix (10.6%, avg late **16.0%**), 9 mixed (6.1%, avg late 9.1%), 25 quality-fix (5.4%, avg late 4.1%). In `office_furniture` only, `7c67e144...` holds 1,217 of 1,649 items (73.8% overall; 80.3% of the 1,516 items from sellers with 20+ items).
- **Q9 Timing (`n = 96,188`):** Mon 15,660 > Tue 15,448 > Wed 15,039; Sat lowest (10,511). Hours plateau 10:00–22:00 (peaks 16:00 = 6,458, 14:00 = 6,367, 11:00 = 6,366); overnight **03:00–05:00** each see fewer than 300 orders (259, 200, 182).
- **Delivery-time distribution:** Mean **12.54 days**, median **10.21 days**, **4.68%** > 30 days, max **209.6 days**.

### Phase 5–7: Visualization, Refactor & Report
- Built 14 consistent charts (color-blind-friendly palette, honest axes, source notes, `adjustText` for scatter labels), saved in `reports/figures/`.
- Refactored analysis methods onto `OlistAnalyzer` with defaults (`date_from`, `date_to`, `min_orders`, etc.) and docstrings.
- Compiled the polished 16-page PDF report (`reports/Olist_Delivery_and_Review_Analysis_Report.pdf`) and automated checks in `tests/test_pipeline.py` (pytest).

---

## 3. Concepts Ranked by Importance

### Most Important (learn these cold)
1. **Row-level vs. order-level grain** — Always ask what one row represents before aggregating. `m.drop_duplicates("order_id")` for order-level; keep all rows for item-level sums.
2. **Checking join-key uniqueness before merging** — Prevents silent row multiplication. `assert df["id"].is_unique` or `df["id"].duplicated().sum()`.
3. **Validating nulls against domain context** — Missing delivery dates on `canceled` orders are valid; on `delivered` orders they are bugs.
4. **Boolean-mean trick for percentages** — `(series <= 2).mean() * 100` turns True/False into a percentage cleanly.
5. **Named aggregation (`groupby().agg(...)`)** — Clear output column names in one readable step.
6. **Holding a variable fixed (independence check)** — `pivot_table(..., columns="is_late")` checks whether a pattern survives after controlling for lateness.
7. **Common denominators for shares** — Compute `negative_share` and `item_share` *before* filtering out small sellers.
8. **Fail early with clear errors** — Schema validation + custom exceptions + collecting all errors before raising once.
9. **Honest visualization** — Bar charts start at 0; cap long tails transparently and state the true max.

### Good to Know (level-up habits)
- **Decorators (`@timer` + `@functools.wraps`)** — Measure step latency without cluttering business logic.
- **Structured `logging` vs. `print`** — Timestamps, levels, and clean control over output.
- **`pd.qcut` vs. `pd.cut`** — Equal-count quantiles vs. fixed domain boundaries.
- **Linear fit & residuals (`np.polyfit`)** — Spot outliers that perform worse or better than a trend predicts.
- **Pareto `cumsum()`** — Always sort descending first; explain why filtered totals stop below 100%.
- **`.copy()` & `observed=`** — Avoid `SettingWithCopyWarning` and pandas categorical groupby warnings.
- **Automated testing (`pytest`)** — Fast synthetic tests plus temp-folder failure tests.

---

## 4. Cheat Sheet: 50+ Patterns Used in This Project

### Loading & Inspecting (1–6)
1. Load CSV: `df = pd.read_csv(path)`
2. Dimensions: `df.shape`
3. Column list without `...`: `df.columns.tolist()`
4. Data types & non-nulls: `df.info()` or `df.dtypes`
5. Null counts per column: `df.isna().sum()`
6. Duplicate count: `df.duplicated().sum()` / `df["order_id"].duplicated().sum()`

### Cleaning (7–14)
7. Parse dates: `df[col] = pd.to_datetime(df[col])`
8. Filter bad rows (with parentheses!): `bad = (df["status"] == "delivered") & (df["date"].isna())`
9. Remove bad rows cleanly: `df = df[~bad].reset_index(drop=True)`
10. Fill missing text: `df["cat"] = df["cat"].fillna("unknown")`
11. Fallback fill from another column: `df["en"] = df["en"].fillna(df["pt"])`
12. Exact deduplication: `df = df.drop_duplicates()`
13. Latest record per key: `df.sort_values("ts").drop_duplicates(subset="order_id", keep="last")`
14. Safe slice copy: `sub = df[mask].copy()`

### Merging (15–19)
15. Pre-check key uniqueness: `df["order_id"].nunique() == len(df)`
16. Left join (never silently drop base orders): `m = orders.merge(customers, on="customer_id", how="left")`
17. Print shape after every merge: `logger.info("Merged %s -> %s", name, m.shape)`
18. Aggregate "many" table before joining: `payments.groupby("order_id").agg(total_payment=("payment_value", "sum"))`
19. Find unmatched left-join rows: `m[m["price"].isna()]`

### GroupBy & Aggregation (20–27)
20. Named aggregation: `df.groupby("month").agg(orders=("order_id", "nunique"), rev=("order_value", "sum"))`
21. Boolean-mean percentage: `pct_late=("is_late", lambda x: x.mean() * 100)`
22. Conditional percentage: `pct_neg=("review_score", lambda x: (x <= 2).mean() * 100)`
23. Value shares (%): `df["payment_type"].value_counts(normalize=True) * 100`
24. Keep NaNs in counts: `df["col"].value_counts(dropna=False)`
25. Pivot with multiple functions: `df.pivot_table(index="state", columns="is_late", values="score", aggfunc=["mean", "count"])`
26. Select MultiIndex column: `piv[("mean", False)]`
27. Categorical groupby cleanly: `df.groupby("bin", observed=False)["score"].mean()`

### Datetime & Features (28–33)
28. Fractional days (no truncation): `(end - start).dt.total_seconds() / 86400`
29. Year-month period: `df["ts"].dt.to_period("M")`
30. Period window filter: `(df["m"] >= pd.Period("2017-01")) & (df["m"] <= pd.Period("2018-08"))`
31. Weekday name (needs `()`!): `df["ts"].dt.day_name()`
32. Hour of day: `df["ts"].dt.hour`
33. Conditional labeling: `np.select([cond1, cond2], ["a", "b"], default=None)`

### Binning, Stats & Pareto (34–38)
34. Equal-sized quintiles: `pd.qcut(s, q=5, labels=["Low","Mid-low","Mid","Mid-high","High"])`
35. Fixed domain bins: `pd.cut(s, bins=[-np.inf, 0, 3, 7, 14, np.inf], labels=...)`
36. Correlation & linear fit: `r = x.corr(y); slope, intercept = np.polyfit(x, y, 1)`
37. Largest outlier residuals: `df.reindex(df["residual"].abs().nlargest(8).index)`
38. Pareto cumulative share: `df.sort_values("neg_count", ascending=False)["neg_share"].cumsum()`

### Plotting (39–45)
39. Stacked shared-axis subplots: `fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True)`
40. Currency formatter: `mticker.FuncFormatter(lambda v, _: f"R$ {v/1e6:.2f}M")`
41. Twin axis: `ax2 = ax1.twinx()`
42. Bar labels: `ax.bar_label(bars, fmt="%.1f%%", padding=3)`
43. Reference lines & bands: `ax.axvline(x, ls="--"); ax.axvspan(x1, x2, alpha=0.16)`
44. Weekday × hour heatmap: `pd.crosstab(day, hour).reindex(index=week_order, columns=range(24), fill_value=0)` → `sns.heatmap(cmap="YlOrRd")`
45. Fixed-width histogram bins: `bins=np.arange(0, 61, 1)`

### Python & OOP Engineering (46–51)
46. Set-based schema validation: `missing = EXPECTED_COLUMNS[name] - set(df.columns)`
47. Custom exception: `class DataLoadError(Exception): pass`
48. Decorator preserving metadata: `@functools.wraps(func)` inside `def timer(func):`
49. Fluent `run()` return: `return self` so callers can chain `OlistAnalyzer(dir).run().state_report()`
50. Guard helper: `if self.master is None: raise RuntimeError(...)`
51. Entry point guard: `if __name__ == "__main__": main()`

---

## 5. My Doubts and the Answers (Complete Log)

### Loading & Cleaning

| Doubt | Answer & Intuition |
|---|---|
| Pandas loads text as `object`/string. When do I convert dtypes? | Convert dates (`pd.to_datetime`) so you can subtract and extract months/hours. Leave free text (IDs, cities, comments) as strings. |
| Are nulls always errors? | No! Check them against context (`order_status`). Null delivery dates on `canceled`/`shipped` orders are valid; 23 `delivered` rows missing dates are real errors. |
| Why drop duplicates? | Duplicates inflate counts and silently multiply rows during merges. `geolocation` had `261,831` exact duplicate rows. |
| Why keep products with missing categories as `"unknown"` instead of dropping? | Dropping removes real items from `order_items` (`1,602` rows, ~1.4%). Filling dimensions with made-up numbers would lie; `"unknown"` is honest. |
| What about the 2 categories missing from translation? | `pc_gamer` and `portateis_cozinha_e_preparadores_de_alimentos` had no English row, so `.fillna(products["product_category_name"])` kept their Portuguese names. |
| Reviews: keep latest per order or average them? | Keep latest (`sort_values` + `drop_duplicates(subset="order_id", keep="last")`). It reflects the customer's final verdict and keeps scores on the clean 1–5 integer scale (averaging creates 3.5). |
| Why did I get 636 reviews on my first dedupe try? | I deduplicated on `review_creation_date` instead of `order_id` — leaving one review per *day* instead of per *order*. |
| Can I overwrite `df` while exploring? | Don't! Save filtered subsets to new variables (`bad_rows = ...`) so you never accidentally corrupt your working table. |
| Filtering *for* bad rows vs removing them? | `df[bad]` shows the bad rows; `df[~bad]` keeps everything *except* the bad rows. Watch `reset_index(drop=True)` so index-based drops stay aligned. |
| Why do `&` and `|` need parentheses around every condition? | Operator precedence! In Python, `&` binds tighter than `==`, so always write `(a == 1) & (b == 2)`. Use `~` (bitwise NOT), not `-`, for boolean negation. |

### Merging

| Doubt | Answer & Intuition |
|---|---|
| Why `how="left"` on every merge? | Starting from `orders`, left joins guarantee no order is silently dropped if a secondary table has no matching row (like the 1 order with no payment). |
| How do I prevent surprise row growth? | Check join-key uniqueness before each merge, predict row growth (`99,418 → 113,401` matched expected +13,983/13,984), and log `.shape` before and after. |
| Why aggregate `payments` first? | An order can have multiple payment rows (e.g., voucher + card). Merging raw `payments` would multiply item rows (many-to-many join!). |
| What is `order_item_id`? | An item's **position within an order** (`1, 2, 3...`), NOT a global ID. (`order_id`, `order_item_id`) uniquely identifies an item row. |
| `customer_id` vs `customer_unique_id`? | `customer_id` changes per order; `customer_unique_id` identifies the real person across repeat purchases. |
| `order_value` vs `total_payment`? | `order_value` (`price + freight_value`) is **item-level** — sum it across all rows for revenue. `total_payment` is **order-level** — it repeats on every item row, so never sum it across item rows! They differ slightly due to vouchers, interest, and rounding. |

### Feature Engineering

| Doubt | Answer & Intuition |
|---|---|
| Why was `delivery_days` min `0` with `.dt.days`? | `.dt.days` truncates whole days (13 hours became `0`). Use `.dt.total_seconds() / 86400` for fractional days (true min is `0.53` days). |
| Is `is_late` right, and why is late rate separate? | Yes! `is_late` is a per-row True/False flag; late rate is a summary percentage over the right population. |
| Why 7.7% vs 7.9% vs 8.1% vs 8.13%? | **7.68%**: all item rows (diluted by non-delivered orders). **7.91%**: delivered item rows (double-counts multi-item orders). **8.11%**: delivered orders, all dates. **8.13%**: delivered orders, Jan 2017–Aug 2018 (cleanest!). |
| Why `to_period('M')` instead of `.dt.month`? | `.dt.month` drops the year and mixes Jan 2017 with Jan 2018. `to_period('M')` keeps year+month together. |
| Why did `.dt.day_name` look weird? | Without parentheses `()`, it stored the bound method object instead of calling it to return strings like `"Monday"`. |
| Why did `np.select` throw a type error? | Default is integer `0`, which clashes with string choices (`"negative"`, `"neutral"`, `"positive"`). Fixed with `default=None`. |
| Why 768 missing reviews vs 961 missing `review_category`? | Same grain lesson: `768` unique **orders** lack a review, spanning `961` **item rows**. |
| `freight_ratio` vs `freight_value`? | Customers judge shipping relative to item price: R$ 20 on R$ 30 (`0.67`) hurts; R$ 20 on R$ 500 (`0.04`) barely registers. Check for `price == 0` / `inf` (none found). |

### Analysis Thinking

| Doubt | Answer & Intuition |
|---|---|
| Why compare two groups instead of just one? | "54% of late orders are negative" only shocks once compared with "9% of on-time orders are negative." |
| `normalize='index'` vs `'columns'`? | Ask: **"What should add up to 100%?"** Index = each row sums to 100% (e.g., on-time vs. late breakdown). |
| When to dedupe and when NOT to? | Dedupe for **order-level** metrics (`is_late`, `review_score`, `total_payment`, states, timing). Keep all rows for **item-level** metrics (revenue sum of `order_value`, categories, sellers, freight). |
| Why exclude partial months? | Sep–Dec 2016 and Sep–Oct 2018 only have partial records and create fake cliffs at both ends of trend charts. |
| Average of state averages vs overall rate? | Tiny states (RR: 40 orders) would weigh the same as SP (40,393 orders). Always compute overall benchmarks from the underlying order-level table. |
| Correlation vs causation? | Correlation (`r = -0.88`) proves association, not cause. Combine it with order-level comparison and an independence check, and state caveats honestly. |
| Why `np.polyfit`, slope, residuals, and outlier-only labels? | Fit a line (`slope, intercept`), subtract predicted from actual (`residual`), and label only top outliers (`nlargest(8)`) so 53 dots remain readable. |
| Why `pivot_table` split by `is_late`? | **Controlling for a variable**: hold lateness fixed and read the **on-time column first**. If it's flat (states: 4.15–4.40, late penalty typically 1.5–2.0 pts, range 1.1–2.4 across 22 states with 30+ late orders), lateness drives the gap. If it varies (categories: 3.62–4.60, range 0.9–2.3 across 33 categories with 30+ late items), something else does. |
| Why MultiIndex columns from `aggfunc=['mean','count']`? | Pandas creates tuple columns like `('mean', False)` and `('count', True)`. Select them with tuples. |
| Pareto `cumsum()` mistakes? | Sort **descending** first! And if you filter to 50+ item sellers *after* computing shares on the full denominator, `cumsum` stops at `78.8%` because small sellers (<50 items) hold the other `21.2%`. |
| Why compare `negative_share` to `item_share` on the same denominator? | Huge sellers naturally accumulate more negatives. `diff = negative_share - item_share > 0` spots sellers who are *disproportionately* bad, not just big. |
| Why 8% and 10% late thresholds (with a "mixed" band)? | 8% comes from the `8.13%` platform rate; 10% adds a buffer so borderline sellers (like `7c67e144...` at `9.5%` late, `29.3%` neg.) aren't blindly labeled "logistics fix." Always disclose judgment calls! |
| `qcut` vs `cut`? | `qcut` = equal *counts* (quintiles, great for skewed money/freight data). `cut` = fixed *boundaries* (great for meaningful brackets like `1–3`, `4–7`, `8–14` days late). |
| Why `observed=` and `.copy()`? | Silences pandas warnings when grouping categorical bins and when assigning columns onto filtered slices. |
| Truncated bar axes vs line plots, `FuncFormatter`, and `twinx()`? | Bar height implies total magnitude, so starting above 0 exaggerates drops — keep bar charts zero-based. Line plots with markers may use non-zero axes when labeled clearly (and matched in span across panels). Use `FuncFormatter` for clean currency labels (e.g., `R$ 1.2M`) and `twinx()` only when two metrics on different scales share one x-axis (like score 1–5 and % negative 0–100). |

### Python Engineering

| Doubt | Answer & Intuition |
|---|---|
| What are `__init__` and `self`? | `__init__` sets up a new instance's state (`data_folder`, `tables`, `master`). `self` is that specific instance passed into every method. |
| Project layout: where do `main.py`, `olist_analyzer.py`, `venv`, `requirements.txt`, and `.gitignore` belong? | Keep `olist_analyzer.py` and `main.py` at the repo root so imports are clean and anyone can run `python main.py`. Keep raw CSVs in a separate data folder (**code/data separation**), use `venv` locally (never commit it!), pin packages in `requirements.txt`, and exclude `venv/`, `__pycache__/`, `outputs/`, `test_data/`, `.pytest_cache/`, and large CSVs in `.gitignore`. Always pass the data folder as a parameter so the class works on next quarter's folder too. |
| What should I hardcode vs. leave as a parameter (and what is the "lean plan")? | **Top-level constants** are fine for things that define the schema (`FILES`, `EXPECTED_COLUMNS`, `DATE_COLUMNS`, default thresholds). **Never hardcode** machine-specific folder paths or dataset counts like `99,418`. Under the **lean plan**, the class owns the reusable pipeline plus core analysis methods, while exploratory charts stay in the notebook (or report script). |
| Can notebook code be reused directly inside the class? | Not copy-pasted blindly — clean it first! Strip exploratory `.head()` / `print()` cells, replace global variable names with `self.tables[...]`, parameterize date windows/thresholds, add logging and guards, and keep one responsibility per method. |
| How does `@timer` work line by line? | `@timer` is shorthand for `load = timer(load)`. `def wrapper(*args, **kwargs):` accepts any function signature (crucial because a method like `load(self)` passes `self` through `args` — without `*args, **kwargs`, Python raises `TypeError: wrapper() takes 0 positional arguments`). Inside `wrapper`, `start = time.perf_counter()`, `try: return func(*args, **kwargs)`, and `finally:` logs the elapsed seconds even if `func` crashes. `@functools.wraps(func)` preserves `func.__name__` and docstring. |
| `logging` vs `print`? | `logging` gives timestamps, severity (`INFO`/`ERROR`), and configurability. Bug avoided: never pass more args than `%s` placeholders. |
| Custom exceptions & collecting errors? | `SchemaValidationError` / `DataLoadError` name domain failures clearly. Catch `(FileNotFoundError, EmptyDataError, ParserError)`, collect *all* errors in a list, clear `self.tables`, then raise once so the user fixes everything in one pass. Test failure paths with `test_data/` and `pytest` temp dirs! |
| Set subtraction & truthiness? | `missing = expected - set(df.columns)` finds missing columns in one line. Non-empty sets are truthy (`if missing:`), empty sets are falsy. |
| `_private`, `run()` returning `self`, `_require_master()`, `__main__`? | `_` signals internal helper. `return self` enables chaining. `_require_master()` fails fast with a helpful message if someone calls `state_report()` before `build_master()`. `if __name__ == "__main__":` lets other scripts import `OlistAnalyzer` without triggering `main()`. |
| Why put pipeline in a `.py` class and charts in the notebook/report? | Separating reusable data logic from exploratory visuals makes it easy to re-run next quarter, test with `pytest`, and import into any reporting script or dashboard. |

---

## 6. Mistakes Log (What Went Wrong → Fix → Prevention)

1. **Deduplicating reviews on `review_creation_date`** → left 636 rows (one per day) → fixed to `order_id`. *Rule: verify unique count matches expected entities.*
2. **Using `.dt.days` for `delivery_days`** → truncated 13 hours to `0` → fixed with `.dt.total_seconds() / 86400`.
3. **Forgetting `()` on `.dt.day_name`** → stored method object → added `()`.
4. **`np.select` default type mismatch** → mixed int `0` with strings → used `default=None`.
5. **Deduping before summing revenue** → would understate multi-item orders → sum item-level `order_value` over all rows.
6. **Row-level late rate in Q2 first pass** → multi-item orders counted multiple times (Mar 2018: 20.5% vs true 21.4%) → dedupe on `order_id` first.
7. **Average of state averages as benchmark line** → weighted RR (40) equal to SP (40,393) → compute overall rate directly from order-level table (`8.13%`).
8. **Wrong `fmt='%.1f%%'` on delivery days** → printed `"12.5%"` instead of `"12.5"` days.
9. **Scatter title copy-paste & stale regression slope** → state title left on category plot; recomputed `slope`/`intercept` per table.
10. **Pareto `cumsum()` sorted ascending** → showed 78.8% on the wrong row → sort descending first.
11. **Single 8% seller late-rate cut** → flagged `7c67e144...` (9.5% late, 29.3% neg) as pure "logistics fix" → added 8–10% "mixed" band.
12. **Truncated bar chart y-axis for freight** → exaggerated a 0.12-pt dip → switched to matched-span line plots.
13. **Extra arguments in `logging.info(...)`** → matched placeholder count strictly.
14. **Histogram `bins=50` over 0–210 days** → wide ugly bars → used `bins=np.arange(0, 61, 1)` and stated the 60-day cap and 209.6-day max.
15. **Filtering FOR bad rows instead of removing them** → `orders = orders[bad]` left shape `(23, 8)` instead of `(99418, 8)` → invert with `~bad`.
16. **Using `orders[-bad]` instead of `orders[~bad]`** → `-` is arithmetic minus, not boolean NOT (deprecated/broken in pandas) → use `~`.
17. **Missing parentheses with `&` / `|`** → `'delivered' & ...` raised a precedence error → wrap every condition in `(...)`.
18. **Overwriting `df` / `payments` while exploring** → lost columns needed later → assign exploratory slices to new variables.
19. **`reset_index(drop=True)` before dropping by original index** → misaligned indexes → filter with boolean mask or drop before resetting.
20. **Typos `set_xlable` / `set_ylable`** → `AttributeError` → spell `set_xlabel` / `set_ylabel`.
21. **Wrong x-axis label after swapping crosstab orientation** → double-check which dimension sits on rows vs columns.
22. **Overall benchmark taken from row-level `merged_table`** → diluted by non-delivered rows and multi-item orders → compute from delivered, deduped, windowed orders (`8.13%`).
23. **Wrong crosstab `normalize` orientation** → always ask "what should add up to 100%?" (`index` for rows, `columns` for columns).
24. **Category scatter reusing stale `x` / `slope` / `intercept` from state scatter** → recompute fit variables immediately before plotting each chart.

---

## 7. Mental Models & Rules of Thumb

1. **"Is this column item-level or order-level?"**
2. **"Count orders, not rows."** (Except when summing item-level revenue, categories, sellers, or freight.)
3. **"Compare against a benchmark."** (Late vs. on-time, state vs. 8.13%, seller negative share vs. item share.)
4. **"Hold a variable fixed to test independence."** (Split by `is_late` and read the on-time column first.)
5. **"Who is behind this number?"** (`office_furniture` looked bad until one seller, `7c67e144...`, explained ~74% of its items.)
6. **"What should add up to 100%?"** (Guides `normalize='index'` vs `'columns'` and share denominators.)
7. **"Check the denominator."** (Compute shares before filtering out small groups.)
8. **"Fail early with a clear message."** (Validate schemas, guard `_require_master()`, raise informative custom exceptions.)
9. **"Write the failing test first, on purpose."** (`test_data/` and pytest failure-path tests prove error handling actually works.)

---

## 8. Glossary

- **Negative review:** Review score of 1 or 2 stars (out of 5).
- **Late order:** Delivered order where `order_delivered_customer_date > order_estimated_delivery_date` (`delay_days > 0`).
- **Residual:** Actual value minus predicted value from a trend line (`actual - predicted`).
- **Pareto / cumulative share:** Running total of negative-review shares after sorting entities descending by negative count.
- **Quintile:** One of five equal-sized buckets (~20% of records each), created via `pd.qcut`.
- **MultiIndex:** Hierarchical row or column labels (e.g., `('mean', False)` from `pivot_table` with multiple `aggfunc`).
- **Controlling for a variable:** Splitting data by a suspected driver (`is_late`) so differences within each group reveal independent effects.
- **Freight ratio:** `freight_value / price` — shipping cost relative to what the customer paid for the item.
- **Grain:** What a single row represents (one order vs. one order item).
- **Observational data:** Historical records without random assignment — supports association, not definitive causal proof.
