"""Reproducible report generator for the Olist Delivery and Review Analysis.

Imports OlistAnalyzer (no duplicated cleaning logic), computes every reported metric,
writes reports/metrics.json, generates 14 publication-quality figures in reports/figures/,
and builds reports/Olist_Delivery_and_Review_Analysis_Report.pdf.

Usage:
    python build_report.py                  # metrics + figures + PDF
    python build_report.py --figures-only   # metrics + figures only
"""

import argparse
import json
import logging
import os
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns
from adjustText import adjust_text

from olist_analyzer import DataLoadError, OlistAnalyzer

logger = logging.getLogger(__name__)


def rhu(val, ndigits=2):
    """Round an unrounded float half-up (never round an already-rounded number)."""
    quant = Decimal("1") if ndigits == 0 else Decimal("1." + "0" * ndigits)
    return float(Decimal(str(float(val))).quantize(quant, rounding=ROUND_HALF_UP))

# ---------------------------------------------------------------------------
# Configuration & visual theme (color-blind-friendly Okabe-Ito-inspired)
# ---------------------------------------------------------------------------
DATA_FOLDER = "Brazilian E-Commerce Public Dataset by Olist"
DATE_FROM = "2017-01"
DATE_TO = "2018-08"

REPORTS_DIR = Path("reports")
FIGURES_DIR = REPORTS_DIR / "figures"
METRICS_PATH = REPORTS_DIR / "metrics.json"
PDF_PATH = REPORTS_DIR / "Olist_Delivery_and_Review_Analysis_Report.pdf"

SOURCE_NOTE = "Source: Olist Brazilian E-Commerce Dataset (delivered orders, Jan 2017 – Aug 2018)"
SOURCE_NOTE_ALL = "Source: Olist Brazilian E-Commerce Dataset (delivered orders with reviews, all dates)"

PALETTE = {
    "navy": "#1F3A5F",
    "blue": "#0072B2",      # On-time / positive
    "teal": "#009E73",      # Best / healthy
    "orange": "#D55E00",    # Late / negative / alert
    "amber": "#E69F00",     # Mixed / caution / highlight
    "sky": "#56B4E9",       # Secondary series
    "purple": "#CC79A7",    # Accent
    "gray": "#6C757D",      # Neutral / muted
    "light_gray": "#E5E7EB",
    "bg_tint": "#F8FAFC",
    "text": "#1E293B",
}


def configure_style():
    """Apply consistent Matplotlib/Seaborn styling across all report figures."""
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.titlecolor": PALETTE["text"],
        "axes.labelsize": 9.5,
        "axes.labelcolor": PALETTE["text"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "grid.color": "#E2E8F0",
        "grid.linewidth": 0.7,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.dpi": 200,
        "legend.frameon": True,
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#CBD5E1",
        "legend.fontsize": 8.5,
    })


def _clean_axes(ax, grid_axis="y"):
    """Remove top/right spines and apply subtle gridlines."""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(False)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color="#E2E8F0", linewidth=0.7, zorder=0)
    ax.set_axisbelow(True)


def _add_source(fig, text=SOURCE_NOTE, y=0.01):
    """Add a subtle source caption along the bottom-left edge of a figure."""
    fig.text(0.015, y, text, fontsize=7.5, color="#64748B", style="italic")


def _save_fig(fig, filename, bottom_pad=0.04):
    """Save figure to reports/figures/ and close it cleanly."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / filename
    fig.savefig(path, dpi=200, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


# ---------------------------------------------------------------------------
# Metrics computation
# ---------------------------------------------------------------------------
def compute_all_metrics(analyzer):
    """Compute every metric referenced in the report, README, and documentation."""
    m = analyzer.master

    # Pipeline shapes (from raw tables cleaned in memory)
    pipeline_shapes = {
        "orders_raw": 99441,
        "orders_clean": int(len(analyzer.tables["orders"])),
        "orders_dropped_missing_dates": 99441 - int(len(analyzer.tables["orders"])),
        "reviews_raw": 99224,
        "reviews_clean": int(len(analyzer.tables["reviews"])),
        "products_clean": int(len(analyzer.tables["products"])),
        "payments_raw": 103886,
        "payments_clean": int(len(analyzer.tables["payments"])),
        "customers": int(len(analyzer.tables["customers"])),
        "items": int(len(analyzer.tables["items"])),
        "sellers": int(len(analyzer.tables["sellers"])),
        "geolocation_raw": int(len(analyzer.tables["geolocation"])),
        "translation": int(len(analyzer.tables["translation"])),
        "master_rows": int(m.shape[0]),
        "master_cols_before_features": 36,
        "master_cols_after_features": int(m.shape[1]),
        "unique_orders": int(m["order_id"].nunique()),
        "delivered_row_late_rate_pct": round(float(m[m["order_status"] == "delivered"]["is_late"].mean() * 100), 4),
    }

    # Core finding (all dates, delivered, reviewed, order-level)
    core_df = analyzer.late_delivery_impact()
    core_orders = m[(m["order_status"] == "delivered") & (m["review_score"].notna())].drop_duplicates("order_id")
    on_time = core_df.loc[False]
    late = core_df.loc[True]

    # Sentiment breakdown (all dates, delivered, reviewed, order-level)
    sentiment_ct = pd.crosstab(core_orders["is_late"], core_orders["review_category"], normalize="index") * 100
    sentiment_counts = pd.crosstab(core_orders["is_late"], core_orders["review_category"])

    # Windowed baseline stats
    win_items = analyzer._filter_window(DATE_FROM, DATE_TO, delivered_only=True, order_level=False)
    win_orders = analyzer._filter_window(DATE_FROM, DATE_TO, delivered_only=True, order_level=True)
    win_rev_items = analyzer._filter_window(DATE_FROM, DATE_TO, delivered_only=True, reviewed_only=True, order_level=False)
    win_rev_orders = analyzer._filter_window(DATE_FROM, DATE_TO, delivered_only=True, reviewed_only=True, order_level=True)

    # All-dates order-level late rate (for documentation comparison table)
    all_deliv_rows = m[m["order_status"] == "delivered"]
    all_deliv_orders = all_deliv_rows.drop_duplicates("order_id")

    overall_rates_comparison = {
        "all_item_rows_pct": round(float(m["is_late"].mean() * 100), 2),
        "delivered_item_rows_pct": round(float(all_deliv_rows["is_late"].mean() * 100), 2),
        "delivered_orders_all_dates_pct": round(float(all_deliv_orders["is_late"].mean() * 100), 2),
        "delivered_orders_windowed_pct": round(float(win_orders["is_late"].mean() * 100), 2),
    }

    # Missing reviews / missing payments counts
    no_rev_orders = int(m["review_score"].isna().groupby(m["order_id"]).first().sum())
    no_rev_rows = int(m["review_score"].isna().sum())
    no_pay_deliv_orders = int(all_deliv_orders["total_payment"].isna().sum())
    unknown_cat_rows = int((m["product_category_name_english"] == "unknown").sum())
    no_item_rows = int(m["price"].isna().sum())

    # Delivery time stats
    dt_stats = analyzer.delivery_time_stats(DATE_FROM, DATE_TO)
    dt_summary = {k: round(v, 2) if isinstance(v, float) else v for k, v in dt_stats.items() if k != "series"}

    # Delay severity
    delay_df = analyzer.delay_severity(DATE_FROM, DATE_TO)
    delay_records = []
    for label, row in delay_df.iterrows():
        delay_records.append({
            "bracket": str(label),
            "orders": int(row["orders"]),
            "avg_score": rhu(row["avg_score"], 2),
            "pct_negative": rhu(row["pct_negative"], 1),
        })

    # Share of late orders and late negatives that are 4+ days late (windowed, reviewed)
    late_ord_win = win_rev_orders[win_rev_orders["delay_days"] > 0]
    late4_ord_win = win_rev_orders[win_rev_orders["delay_days"] > 3]
    neg_late_total = int((late_ord_win["review_score"] <= 2).sum())
    neg_late4_total = int((late4_ord_win["review_score"] <= 2).sum())
    delay_4plus_impact = {
        "late_orders_total": int(len(late_ord_win)),
        "late_4plus_orders": int(len(late4_ord_win)),
        "late_4plus_share_of_late_orders_pct": rhu(len(late4_ord_win) / len(late_ord_win) * 100, 1),
        "late_negatives_total": neg_late_total,
        "late_4plus_negatives": neg_late4_total,
        "late_4plus_share_of_late_negatives_pct": rhu(neg_late4_total / neg_late_total * 100, 1),
    }

    # Q1 Monthly summary
    monthly_df = analyzer.monthly_summary(DATE_FROM, DATE_TO)
    monthly_records = []
    for period, row in monthly_df.iterrows():
        monthly_records.append({
            "month": str(period),
            "orders": int(row["orders"]),
            "revenue": round(float(row["revenue"]), 2),
            "revenue_per_order": round(float(row["revenue_per_order"]), 2),
        })
    orders_2017_01 = int(monthly_df.loc[pd.Period("2017-01"), "orders"])
    orders_2017_10 = int(monthly_df.loc[pd.Period("2017-10"), "orders"])
    orders_2017_11 = int(monthly_df.loc[pd.Period("2017-11"), "orders"])
    orders_2017_12 = int(monthly_df.loc[pd.Period("2017-12"), "orders"])
    orders_2018_01 = int(monthly_df.loc[pd.Period("2018-01"), "orders"])
    orders_2018_slice = monthly_df.loc[pd.Period("2018-01"):pd.Period("2018-08")]

    # Q2 Monthly late rate
    late_monthly_df = analyzer.monthly_late_rate(DATE_FROM, DATE_TO)
    late_monthly_records = []
    for period, row in late_monthly_df.iterrows():
        late_monthly_records.append({
            "month": str(period),
            "orders": int(row["orders"]),
            "late_orders": int(row["late_orders"]),
            "late_pct": round(float(row["is_late_percentage"]), 2),
        })

    # Q5 States
    all_states_raw = win_orders.groupby("customer_state").agg(
        orders=("order_id", "count"),
        is_late_percentage=("is_late", lambda x: x.mean() * 100),
        avg_delivery_days=("delivery_days", "mean"),
    )
    state_rev_df, state_fit = analyzer.state_review_summary(DATE_FROM, DATE_TO, min_orders=100)
    state_records = []
    for st, row in state_rev_df.iterrows():
        state_records.append({
            "state": st,
            "orders": int(row["orders"]),
            "late_pct": round(float(row["is_late_percentage"]), 2),
            "avg_delivery_days": round(float(row["avg_delivery_days"]), 2),
            "avg_score": round(float(row["avg_score"]), 2),
            "pct_negative": round(float(row["pct_negative"]), 2),
            "residual": round(float(row["residual"]), 3),
        })
    slowest_all = all_states_raw.sort_values("avg_delivery_days", ascending=False).head(5)
    small_states = all_states_raw[all_states_raw["orders"] < 100].sort_values("orders")

    # Independence checks
    ind_state = analyzer.independence_check("state", DATE_FROM, DATE_TO, min_count=100)
    ind_cat = analyzer.independence_check("category", DATE_FROM, DATE_TO, min_count=100)

    # Q4 Categories
    cat_df, cat_fit = analyzer.category_summary(DATE_FROM, DATE_TO, min_items=100)
    cat_records_worst = []
    for cat, row in cat_df.head(5).iterrows():
        cat_records_worst.append({
            "category": cat,
            "items": int(row["order_items"]),
            "avg_score": round(float(row["avg_score"]), 2),
            "late_pct": round(float(row["is_late_percentage"]), 1),
            "pct_negative": round(float(row["pct_negative"]), 1),
            "residual": round(float(row["residual"]), 2),
        })
    cat_records_best = []
    for cat, row in cat_df.sort_values("avg_score", ascending=False).head(5).iterrows():
        cat_records_best.append({
            "category": cat,
            "items": int(row["order_items"]),
            "avg_score": round(float(row["avg_score"]), 2),
            "late_pct": round(float(row["is_late_percentage"]), 1),
            "pct_negative": round(float(row["pct_negative"]), 1),
            "residual": round(float(row["residual"]), 2),
        })

    # Q8 Sellers
    sel_out = analyzer.seller_summary(DATE_FROM, DATE_TO, min_items=50, neg_threshold=20.0, low_late_cut=8.0, high_late_cut=10.0)
    sel50 = sel_out["filtered_sellers"]
    ps = sel_out["problem_sellers"]
    act = sel_out["action_summary"]

    # office_furniture seller deep dive
    of_items = win_rev_items[win_rev_items["product_category_name_english"] == "office_furniture"]
    of_by_seller = of_items.groupby("seller_id").agg(
        items=("order_id", "count"),
        avg_score=("review_score", "mean"),
        pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        late_pct=("is_late", lambda x: x.mean() * 100),
    ).sort_values("items", ascending=False)
    of_top_id = of_by_seller.index[0]
    of_top_row = of_by_seller.iloc[0]
    of_20plus_total = int(of_by_seller[of_by_seller["items"] >= 20]["items"].sum())

    # Sellers accounting for 25% of all negatives
    sellers_for_25 = int((sel50["negative_share_cumsum"] < 25).sum() + 1)

    action_records = {}
    for action_name, row in act.iterrows():
        action_records[action_name] = {
            "sellers": int(row["sellers"]),
            "items": int(row["items"]),
            "negative_share_pct": rhu(row["negative_share"], 2),
            "negative_share_1dp": rhu(row["negative_share"], 1),
            "avg_late_pct": rhu(row["avg_late"], 2),
            "avg_late_1dp": rhu(row["avg_late"], 1),
            "avg_score": rhu(row["avg_score"], 2),
        }

    # Mixed sellers detail (top 9 sorted by negative_share)
    mixed_list = []
    for sid, row in ps[ps["action"] == "mixed"].sort_values("negative_share", ascending=False).iterrows():
        mixed_list.append({
            "seller_id": sid,
            "seller_short": sid[:8] + "...",
            "items": int(row["order_items"]),
            "avg_score": round(float(row["avg_score"]), 2),
            "negative_pct": round(float(row["negative_percentage"]), 1),
            "late_pct": round(float(row["is_late_percentage"]), 1),
            "negative_share_pct": round(float(row["negative_share"]), 2),
        })

    # Q6 Freight
    fr_out = analyzer.freight_effect(DATE_FROM, DATE_TO, bins=5)
    fr_split = fr_out["split"]
    fr_records = {"edges": [round(e, 3) for e in fr_out["edges"]], "on_time": {}, "late": {}}
    for b in fr_out["overall"].index:
        fr_records["on_time"][str(b)] = {
            "avg_score": round(float(fr_split.loc[(False, b), "avg_score"]), 2),
            "pct_negative": round(float(fr_split.loc[(False, b), "pct_negative"]), 1),
            "items": int(fr_split.loc[(False, b), "items"]),
        }
        fr_records["late"][str(b)] = {
            "avg_score": round(float(fr_split.loc[(True, b), "avg_score"]), 2),
            "pct_negative": round(float(fr_split.loc[(True, b), "pct_negative"]), 1),
            "items": int(fr_split.loc[(True, b), "items"]),
        }

    # Q7 Payments
    pay_out = analyzer.payment_summary(DATE_FROM, DATE_TO, bins=5)
    pay_shares = {k: round(float(v), 2) for k, v in pay_out["shares"].items()}
    pay_inst = {
        "edges": [round(e, 2) for e in pay_out["edges"]],
        "all_methods": {str(k): round(float(v), 2) for k, v in pay_out["installments"]["all_methods"].items()},
        "credit_card_only": {str(k): round(float(v), 2) for k, v in pay_out["installments"]["credit_card_only"].items()},
    }

    # Q9 Timing
    tim_out = analyzer.purchase_timing(DATE_FROM, DATE_TO)
    by_weekday = {k: int(v) for k, v in tim_out["by_weekday"].items()}
    by_hour = {int(k): int(v) for k, v in tim_out["by_hour"].items()}
    top_hours = tim_out["by_hour"].sort_values(ascending=False).head(3)
    quiet_hours = tim_out["by_hour"].sort_values(ascending=True).head(3)

    metrics = {
        "meta": {
            "analysis_window": f"{DATE_FROM} to {DATE_TO}",
            "generated_date": date.today().isoformat(),
            "author": "Anmol Kumar Gorain",
            "dataset": "Brazilian E-Commerce Public Dataset by Olist (Kaggle)",
        },
        "pipeline_shapes": pipeline_shapes,
        "data_notes": {
            "orders_without_review": no_rev_orders,
            "item_rows_without_review": no_rev_rows,
            "delivered_orders_without_payment": no_pay_deliv_orders,
            "unknown_category_item_rows": unknown_cat_rows,
            "rows_without_item_price": no_item_rows,
            "geolocation_exact_duplicates": 261831,
            "review_creation_vs_answer_diff_orders": 33,
        },
        "overall_rates_comparison": overall_rates_comparison,
        "core_finding": {
            "total_orders_all_dates": int(len(core_orders)),
            "on_time_orders": int(on_time["orders"]),
            "on_time_avg_score": round(float(on_time["avg_score"]), 2),
            "on_time_pct_negative": round(float(on_time["pct_negative"]), 1),
            "late_orders": int(late["orders"]),
            "late_avg_score": round(float(late["avg_score"]), 2),
            "late_pct_negative": round(float(late["pct_negative"]), 1),
            "score_gap": round(float(on_time["avg_score"] - late["avg_score"]), 2),
            "negative_risk_multiplier": round(float(late["pct_negative"] / on_time["pct_negative"]), 2),
            "windowed_delivered_orders": int(len(win_orders)),
            "windowed_reviewed_orders": int(len(win_rev_orders)),
            "windowed_reviewed_items": int(len(win_rev_items)),
            "windowed_late_rate_pct": round(float(win_orders["is_late"].mean() * 100), 2),
            "sentiment_pct": {
                "on_time": {k: round(float(v), 1) for k, v in sentiment_ct.loc[False].items()},
                "late": {k: round(float(v), 1) for k, v in sentiment_ct.loc[True].items()},
            },
        },
        "delivery_time": dt_summary,
        "delay_severity": delay_records,
        "delay_4plus_impact": delay_4plus_impact,
        "q1_growth": {
            "monthly": monthly_records,
            "orders_2017_01": orders_2017_01,
            "orders_2017_10": orders_2017_10,
            "orders_2017_11": orders_2017_11,
            "revenue_2017_11": round(float(monthly_df.loc[pd.Period("2017-11"), "revenue"]), 2),
            "nov_vs_oct_pct": round((orders_2017_11 / orders_2017_10 - 1) * 100, 1),
            "orders_2017_12": orders_2017_12,
            "orders_2018_01": orders_2018_01,
            "growth_ratio_jan17_to_jan18": round(orders_2018_01 / orders_2017_01, 1),
            "avg_monthly_orders_2018": round(float(orders_2018_slice["orders"].mean()), 0),
            "avg_monthly_revenue_2018": round(float(orders_2018_slice["revenue"].mean()), 2),
            "min_rev_per_order": round(float(monthly_df["revenue_per_order"].min()), 2),
            "max_rev_per_order": round(float(monthly_df["revenue_per_order"].max()), 2),
            "total_windowed_revenue": round(float(monthly_df["revenue"].sum()), 2),
        },
        "q2_late_over_time": {
            "monthly": late_monthly_records,
            "nov_2017_pct": round(float(late_monthly_df.loc[pd.Period("2017-11"), "is_late_percentage"]), 1),
            "feb_2018_pct": round(float(late_monthly_df.loc[pd.Period("2018-02"), "is_late_percentage"]), 1),
            "mar_2018_pct": round(float(late_monthly_df.loc[pd.Period("2018-03"), "is_late_percentage"]), 1),
            "apr_2018_pct": round(float(late_monthly_df.loc[pd.Period("2018-04"), "is_late_percentage"]), 1),
            "jun_2018_pct": round(float(late_monthly_df.loc[pd.Period("2018-06"), "is_late_percentage"]), 1),
            "aug_2018_pct": round(float(late_monthly_df.loc[pd.Period("2018-08"), "is_late_percentage"]), 1),
        },
        "q5_states": {
            "reliable_state_count": int(len(state_rev_df)),
            "corr_late_vs_score": round(state_fit["corr"], 4),
            "corr_late_vs_score_2dp": round(state_fit["corr"], 2),
            "slope": round(state_fit["slope"], 4),
            "intercept": round(state_fit["intercept"], 4),
            "states": state_records,
            "slowest_all_states": [
                {
                    "state": st,
                    "orders": int(r["orders"]),
                    "late_pct": round(float(r["is_late_percentage"]), 2),
                    "avg_delivery_days": round(float(r["avg_delivery_days"]), 2),
                }
                for st, r in slowest_all.iterrows()
            ],
            "small_states_under_100": [
                {"state": st, "orders": int(r["orders"]), "avg_delivery_days": round(float(r["avg_delivery_days"]), 2)}
                for st, r in small_states.iterrows()
            ],
        },
        "independence_check": {
            "state_ontime_min": round(float(ind_state[("mean", False)].min()), 3),
            "state_ontime_max": round(float(ind_state[("mean", False)].max()), 3),
            "state_ontime_min_2dp": rhu(ind_state[("mean", False)].min(), 2),
            "state_ontime_max_2dp": rhu(ind_state[("mean", False)].max(), 2),
            "state_ontime_min_state": str(ind_state[("mean", False)].idxmin()),
            "state_ontime_max_state": str(ind_state[("mean", False)].idxmax()),
            "state_ontime_spread": rhu(ind_state[("mean", False)].max() - ind_state[("mean", False)].min(), 2),
            "state_reliable_late_count": int((ind_state[("count", True)] >= 30).sum()),
            "state_late_min_reliable": rhu(ind_state[ind_state[("count", True)] >= 30][("mean", True)].min(), 2),
            "state_late_max_reliable": rhu(ind_state[ind_state[("count", True)] >= 30][("mean", True)].max(), 2),
            "state_gap_min_reliable": rhu(ind_state[ind_state[("count", True)] >= 30]["gap"].min(), 1),
            "state_gap_max_reliable": rhu(ind_state[ind_state[("count", True)] >= 30]["gap"].max(), 1),
            "state_gap_min_state": str(ind_state[ind_state[("count", True)] >= 30]["gap"].idxmin()),
            "state_gap_max_state": str(ind_state[ind_state[("count", True)] >= 30]["gap"].idxmax()),
            "cat_ontime_min": round(float(ind_cat[("mean", False)].min()), 3),
            "cat_ontime_max": round(float(ind_cat[("mean", False)].max()), 3),
            "cat_ontime_min_2dp": rhu(ind_cat[("mean", False)].min(), 2),
            "cat_ontime_max_2dp": rhu(ind_cat[("mean", False)].max(), 2),
            "cat_ontime_min_cat": str(ind_cat[("mean", False)].idxmin()),
            "cat_ontime_max_cat": str(ind_cat[("mean", False)].idxmax()),
            "cat_ontime_spread": rhu(ind_cat[("mean", False)].max() - ind_cat[("mean", False)].min(), 2),
            "cat_reliable_late_count": int((ind_cat[("count", True)] >= 30).sum()),
            "cat_gap_min_reliable": rhu(ind_cat[ind_cat[("count", True)] >= 30]["gap"].min(), 1),
            "cat_gap_max_reliable": rhu(ind_cat[ind_cat[("count", True)] >= 30]["gap"].max(), 1),
            "cat_gap_min_cat": str(ind_cat[ind_cat[("count", True)] >= 30]["gap"].idxmin()),
            "cat_gap_max_cat": str(ind_cat[ind_cat[("count", True)] >= 30]["gap"].idxmax()),
        },
        "q4_categories": {
            "category_count": int(len(cat_df)),
            "corr_late_vs_score": round(cat_fit["corr"], 4),
            "corr_late_vs_score_2dp": round(cat_fit["corr"], 2),
            "slope": round(cat_fit["slope"], 4),
            "intercept": round(cat_fit["intercept"], 4),
            "worst_5": cat_records_worst,
            "best_5": cat_records_best,
        },
        "q8_sellers": {
            "total_sellers": int(len(sel_out["all_sellers"])),
            "sellers_50plus": int(len(sel50)),
            "sellers_50plus_neg_share_pct": round(float(sel50["negative_share"].sum()), 2),
            "small_sellers_neg_share_pct": round(float(100 - sel50["negative_share"].sum()), 2),
            "worst_seller_id": str(sel50.index[0]),
            "worst_seller_short": str(sel50.index[0])[:8] + "...",
            "worst_seller_neg_share_pct": round(float(sel50.iloc[0]["negative_share"]), 2),
            "sellers_for_25pct_negatives": sellers_for_25,
            "problem_sellers_count": int(len(ps)),
            "problem_sellers_neg_share_pct": round(float(ps["negative_share"].sum()), 2),
            "thresholds": {"min_items": 50, "neg_pct_gt": 20.0, "low_late_cut": 8.0, "high_late_cut": 10.0},
            "action_groups": action_records,
            "mixed_sellers": mixed_list,
            "office_furniture_deep_dive": {
                "total_reviewed_items": int(len(of_items)),
                "items_in_sellers_20plus": of_20plus_total,
                "top_seller_id": str(of_top_id),
                "top_seller_short": str(of_top_id)[:8] + "...",
                "top_seller_items": int(of_top_row["items"]),
                "top_seller_share_of_all_pct": round(float(of_top_row["items"] / len(of_items) * 100), 1),
                "top_seller_share_of_20plus_pct": round(float(of_top_row["items"] / of_20plus_total * 100), 1),
                "top_seller_avg_score": round(float(of_top_row["avg_score"]), 2),
                "top_seller_pct_negative": round(float(of_top_row["pct_negative"]), 1),
                "top_seller_late_pct": round(float(of_top_row["late_pct"]), 1),
            },
        },
        "q6_freight": {
            "quintiles": fr_records,
            "ontime_drop": round(float(fr_records["on_time"]["Low"]["avg_score"] - fr_records["on_time"]["High"]["avg_score"]), 2),
            "late_drop": round(float(fr_records["late"]["Low"]["avg_score"] - fr_records["late"]["High"]["avg_score"]), 2),
            "dip_threshold_approx": round(float(fr_out["edges"][3]), 2),
        },
        "q7_payments": {
            "orders_with_payment": pay_out["orders_with_payment"],
            "missing_payment_orders": pay_out["missing_payment_orders"],
            "shares_pct": pay_shares,
            "installments_by_value_quintile": pay_inst,
        },
        "q9_timing": {
            "total_orders": tim_out["total_orders"],
            "by_weekday": by_weekday,
            "by_hour": by_hour,
            "top_3_hours": [{"hour": int(h), "orders": int(v)} for h, v in top_hours.items()],
            "quiet_3_hours": [{"hour": int(h), "orders": int(v)} for h, v in quiet_hours.items()],
            "mon_vs_sat_pct": round((by_weekday["Monday"] / by_weekday["Saturday"] - 1) * 100, 1),
        },
    }

    # Attach raw dataframes under private return so charts reuse exact same objects
    raw_frames = {
        "core_orders": core_orders,
        "core_df": core_df,
        "monthly_df": monthly_df,
        "late_monthly_df": late_monthly_df,
        "delay_df": delay_df,
        "delivery_days": dt_stats["series"],
        "state_rev_df": state_rev_df,
        "state_fit": state_fit,
        "cat_df": cat_df,
        "cat_fit": cat_fit,
        "ind_state": ind_state,
        "ind_cat": ind_cat,
        "sel_out": sel_out,
        "fr_out": fr_out,
        "pay_out": pay_out,
        "tim_out": tim_out,
    }
    return metrics, raw_frames


# ---------------------------------------------------------------------------
# Chart generation (14 figures)
# ---------------------------------------------------------------------------
def build_all_figures(metrics, raw):
    """Generate all 14 report figures into reports/figures/."""
    configure_style()

    # 1. Monthly orders & revenue
    mdf = raw["monthly_df"]
    x_labels = [str(p) for p in mdf.index]
    x_idx = np.arange(len(x_labels))
    bf_idx = x_labels.index("2017-11")

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, gridspec_kw={"hspace": 0.18})
    ax1.plot(x_idx, mdf["orders"], marker="o", markersize=4.5, linewidth=2.2, color=PALETTE["navy"])
    ax1.fill_between(x_idx, mdf["orders"], alpha=0.10, color=PALETTE["navy"])
    ax1.axvline(bf_idx, color=PALETTE["orange"], linestyle="--", linewidth=1.3, alpha=0.85)
    ax1.annotate(
        f"Black Friday\n{mdf.iloc[bf_idx]['orders']:,.0f} orders",
        xy=(bf_idx, mdf.iloc[bf_idx]["orders"]),
        xytext=(bf_idx - 3.6, mdf.iloc[bf_idx]["orders"] * 1.02),
        fontsize=8, fontweight="bold", color=PALETTE["orange"],
        arrowprops=dict(arrowstyle="->", color=PALETTE["orange"], lw=1.0),
    )
    ax1.set_ylim(0, mdf["orders"].max() * 1.22)
    ax1.set_ylabel("Delivered Orders")
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax1.set_title("Monthly Order Volume and Revenue Grew ~9x in 2017, Then Plateaued in 2018", loc="left", pad=10)
    _clean_axes(ax1, "y")

    ax2.plot(x_idx, mdf["revenue"], marker="s", markersize=4.2, linewidth=2.2, color=PALETTE["blue"])
    ax2.fill_between(x_idx, mdf["revenue"], alpha=0.10, color=PALETTE["blue"])
    ax2.axvline(bf_idx, color=PALETTE["orange"], linestyle="--", linewidth=1.3, alpha=0.85, label="Black Friday (Nov 2017)")
    ax2.annotate(
        f"R$ {mdf.iloc[bf_idx]['revenue']/1e6:.2f}M",
        xy=(bf_idx, mdf.iloc[bf_idx]["revenue"]),
        xytext=(bf_idx + 0.5, mdf.iloc[bf_idx]["revenue"] * 1.06),
        fontsize=8, fontweight="bold", color=PALETTE["orange"],
    )
    ax2.set_ylim(0, mdf["revenue"].max() * 1.22)
    ax2.set_ylabel("Total Revenue (BRL)")
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"R$ {v/1e6:.2f}M"))
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(x_labels, rotation=45, ha="right")
    ax2.legend(loc="lower right")
    _clean_axes(ax2, "y")
    _add_source(fig, SOURCE_NOTE + " | Partial months excluded")
    fig.subplots_adjust(bottom=0.15, top=0.91)
    _save_fig(fig, "01_monthly_orders_revenue.png")

    # 2. Monthly late rate with spike markers
    ldf = raw["late_monthly_df"]
    lx = np.arange(len(ldf))
    llabels = [str(p) for p in ldf.index]
    overall_late = metrics["core_finding"]["windowed_late_rate_pct"]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.plot(lx, ldf["is_late_percentage"], marker="o", markersize=5, linewidth=2.2, color=PALETTE["navy"], zorder=3)
    ax.axhline(overall_late, color=PALETTE["gray"], linestyle=":", linewidth=1.3, label=f"Period overall ({overall_late:.2f}%)")
    nov_val = metrics["q2_late_over_time"]["nov_2017_pct"]
    feb_val = metrics["q2_late_over_time"]["feb_2018_pct"]
    mar_val = metrics["q2_late_over_time"]["mar_2018_pct"]
    ax.axvline(llabels.index("2017-11"), color=PALETTE["amber"], linestyle="--", linewidth=1.4, label=f"Nov 2017: Black Friday ({nov_val:.1f}%)")
    ax.axvspan(llabels.index("2018-02") - 0.35, llabels.index("2018-03") + 0.35, color=PALETTE["orange"], alpha=0.16, label=f"Feb–Mar 2018 spike ({feb_val:.1f}%, {mar_val:.1f}%)")
    for m_str, dx, dy in [("2017-11", 0.0, 1.6), ("2018-02", -0.65, 1.4), ("2018-03", 0.0, 1.3), ("2018-06", 0.0, 1.9), ("2018-08", -0.35, 1.5)]:
        i = llabels.index(m_str)
        val = ldf.iloc[i]["is_late_percentage"]
        ax.annotate(
            f"{val:.1f}%", (i, val), xytext=(i + dx, val + dy),
            fontsize=8, fontweight="bold", ha="center", color=PALETTE["text"],
            bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.88),
        )
    ax.set_ylim(0, 26)
    ax.set_xticks(lx)
    ax.set_xticklabels(llabels, rotation=45, ha="right")
    ax.set_ylabel("Late Delivered Orders (%)")
    ax.set_title("Delivery Lateness Is Intermittent: Driven by Sharp Spikes Rather Than a Steady Trend", loc="left", pad=10)
    ax.legend(loc="upper left", ncol=1)
    _clean_axes(ax, "y")
    _add_source(fig, SOURCE_NOTE + " | Order-level late rate")
    fig.subplots_adjust(bottom=0.19, top=0.89)
    _save_fig(fig, "02_monthly_late_rate.png")

    # 3. Review sentiment: Late vs On-time (with % labels)
    sent = metrics["core_finding"]["sentiment_pct"]
    categories = ["positive", "neutral", "negative"]
    labels_cat = ["Positive\n(4–5 stars)", "Neutral\n(3 stars)", "Negative\n(1–2 stars)"]
    ontime_vals = [sent["on_time"][c] for c in categories]
    late_vals = [sent["late"][c] for c in categories]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.4), gridspec_kw={"width_ratios": [1.55, 1]})
    xp = np.arange(3)
    w = 0.36
    b1 = ax1.bar(xp - w/2, ontime_vals, width=w, color=PALETTE["blue"], label=f"On-time (n={metrics['core_finding']['on_time_orders']:,})")
    b2 = ax1.bar(xp + w/2, late_vals, width=w, color=PALETTE["orange"], label=f"Late (n={metrics['core_finding']['late_orders']:,})")
    ax1.bar_label(b1, fmt="%.1f%%", padding=3, fontsize=8.5, fontweight="bold", color=PALETTE["blue"])
    ax1.bar_label(b2, fmt="%.1f%%", padding=3, fontsize=8.5, fontweight="bold", color=PALETTE["orange"])
    ax1.set_xticks(xp)
    ax1.set_xticklabels(labels_cat)
    ax1.set_ylim(0, 96)
    ax1.set_ylabel("Share of Orders (%)")
    ax1.set_title("Review Sentiment Distribution", loc="left", pad=8)
    ax1.legend(loc="upper right")
    _clean_axes(ax1, "y")

    scores = [metrics["core_finding"]["on_time_avg_score"], metrics["core_finding"]["late_avg_score"]]
    sb = ax2.bar(["On-time", "Late"], scores, width=0.52, color=[PALETTE["blue"], PALETTE["orange"]])
    ax2.bar_label(sb, fmt="%.2f", padding=3, fontsize=9.5, fontweight="bold")
    ax2.set_ylim(0, 5.4)
    ax2.set_ylabel("Average Review Score (1–5)")
    ax2.set_title("Average Score Gap", loc="left", pad=8)
    ax2.annotate(
        f"−{metrics['core_finding']['score_gap']:.2f} pts",
        xy=(1, scores[1]), xytext=(0.5, 4.75),
        ha="center", fontsize=9.5, fontweight="bold", color=PALETTE["orange"],
        bbox=dict(boxstyle="round,pad=0.3", fc="#FFF7ED", ec=PALETTE["orange"], lw=1.0),
    )
    _clean_axes(ax2, "y")
    fig.suptitle("Late Deliveries Are Nearly 6x More Likely to Receive a Negative Review", fontsize=12, fontweight="bold", x=0.05, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE_ALL)
    fig.subplots_adjust(bottom=0.16, top=0.84, wspace=0.28)
    _save_fig(fig, "03_late_vs_ontime_sentiment.png")

    # 4. Delay severity chart (avg score bars + % negative twin-axis)
    ddf = raw["delay_df"]
    dx = np.arange(len(ddf))
    dlabels = ["On-time /\nearly", "1–3 days\nlate", "4–7 days\nlate", "8–14 days\nlate", "Over 14\ndays late"]
    fig, ax1 = plt.subplots(figsize=(9.5, 4.6))
    bar_colors = [PALETTE["blue"], PALETTE["sky"], PALETTE["amber"], PALETTE["orange"], "#9E2A2B"]
    bars = ax1.bar(dx, ddf["avg_score"], width=0.56, color=bar_colors, zorder=2, label="Average score (1–5)")
    ax1.bar_label(bars, fmt="%.2f", padding=3, fontsize=8.8, fontweight="bold", color=PALETTE["text"])
    ax1.set_ylim(0, 5.5)
    ax1.set_ylabel("Average Review Score (1–5)", color=PALETTE["navy"])
    ax1.set_xticks(dx)
    ax1.set_xticklabels([f"{lbl}\n(n={int(n):,})" for lbl, n in zip(dlabels, ddf["orders"])])
    _clean_axes(ax1, "y")

    ax2 = ax1.twinx()
    ax2.plot(dx, ddf["pct_negative"], color=PALETTE["text"], marker="D", markersize=6.5, linewidth=2.2, linestyle="-", label="% negative (1–2 stars)", zorder=4)
    y_offsets = [6.8, 7.6, 6.8, -9.2, -9.2]
    for i, val in enumerate(ddf["pct_negative"]):
        lbl_str = f"{rhu(val, 1):.1f}%"
        ax2.annotate(
            lbl_str, (i, val), xytext=(i, val + y_offsets[i]),
            ha="center", fontsize=8.5, fontweight="bold", color=PALETTE["text"],
            bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.88),
        )
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("Negative Reviews (%)", color=PALETTE["text"])
    ax2.spines["top"].set_visible(False)
    ax2.grid(False)

    ax1.axvline(1.5, color=PALETTE["orange"], linestyle="--", linewidth=1.2, alpha=0.8)
    ax1.text(1.55, 5.1, "Cliff at 4+ days late", fontsize=8.3, fontweight="bold", color=PALETTE["orange"])

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", bbox_to_anchor=(0.99, 0.99))
    ax1.set_title("Review Damage Jumps Sharply After 3 Days Late, Then Plateaus Near 78% Negative", loc="left", pad=12)
    _add_source(fig, SOURCE_NOTE + " | Reviewed orders (n=95,545)")
    fig.subplots_adjust(bottom=0.18, top=0.88)
    _save_fig(fig, "04_delay_severity.png")

    # 5. State late % and delivery days side by side
    st_df = raw["state_rev_df"].sort_values("is_late_percentage", ascending=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 7.2))
    overall_days = metrics["delivery_time"]["mean"]

    colors_late = [PALETTE["orange"] if v >= 15 else (PALETTE["amber"] if v >= overall_late else PALETTE["blue"]) for v in st_df["is_late_percentage"]]
    b1 = ax1.barh(st_df.index, st_df["is_late_percentage"], color=colors_late, height=0.72)
    ax1.axvline(overall_late, color=PALETTE["navy"], linestyle="--", linewidth=1.3, label=f"Overall: {overall_late:.2f}%")
    ax1.bar_label(b1, fmt="%.1f%%", padding=3, fontsize=7.5)
    ax1.set_xlim(0, 29.5)
    ax1.set_xlabel("Late Delivered Orders (%)")
    ax1.set_title("Late Delivery Rate by State", loc="left", pad=8)
    ax1.legend(loc="lower right")
    _clean_axes(ax1, "x")

    st_days = st_df.sort_values("avg_delivery_days", ascending=True)
    colors_days = [PALETTE["orange"] if v >= 20 else (PALETTE["amber"] if v >= overall_days else PALETTE["blue"]) for v in st_days["avg_delivery_days"]]
    b2 = ax2.barh(st_days.index, st_days["avg_delivery_days"], color=colors_days, height=0.72)
    ax2.axvline(overall_days, color=PALETTE["navy"], linestyle="--", linewidth=1.3, label=f"Overall: {overall_days:.1f} days")
    ax2.bar_label(b2, fmt="%.1f", padding=3, fontsize=7.5)
    ax2.set_xlim(0, 30.0)
    ax2.set_xlabel("Average Delivery Time (days)")
    ax2.set_title("Average Delivery Time by State", loc="left", pad=8)
    ax2.legend(loc="lower right")
    _clean_axes(ax2, "x")

    fig.suptitle("North & Northeast States Lead Both Late Rate and Raw Delivery Time (24 States, 100+ Orders)", fontsize=11.5, fontweight="bold", x=0.04, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE + " | Excludes RR (40), AP (67), AC (80) due to small sample size")
    fig.subplots_adjust(bottom=0.09, top=0.91, wspace=0.25)
    _save_fig(fig, "05_state_late_and_days.png")

    # 6. State scatter: late % vs avg score with trend line
    sf = raw["state_fit"]
    fig, ax = plt.subplots(figsize=(9.2, 5.6))
    sc = ax.scatter(
        st_df["is_late_percentage"], st_df["avg_score"],
        s=st_df["orders"] * 0.04 + 45,
        c=st_df["residual"], cmap="RdBu", vmin=-0.16, vmax=0.16,
        alpha=0.88, edgecolors=PALETTE["text"], linewidth=0.7, zorder=3,
    )
    xs = np.linspace(st_df["is_late_percentage"].min() - 0.5, st_df["is_late_percentage"].max() + 0.8, 100)
    ax.plot(xs, sf["slope"] * xs + sf["intercept"], color=PALETTE["orange"], linestyle="--", linewidth=1.6,
            label=f"Linear fit (r = {sf['corr']:.2f}, slope = {sf['slope']:.3f})", zorder=2)

    manual_st = {
        "AM": (-1.55, 0.015),
        "PR": (-1.25, -0.028),
        "SP": (1.85, 0.012),
        "MG": (-1.45, -0.022),
        "PB": (0.85, -0.018),
    }
    texts = []
    for st, row in st_df.iterrows():
        px, py = row["is_late_percentage"], row["avg_score"]
        if st in manual_st:
            dx, dy = manual_st[st]
            ax.annotate(
                st, xy=(px, py), xytext=(px + dx, py + dy),
                fontsize=7.9, fontweight="bold", color=PALETTE["text"],
                ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.86),
                arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.7),
            )
        else:
            texts.append(ax.text(
                px, py, st,
                fontsize=7.8, fontweight="bold", color=PALETTE["text"],
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.78),
            ))
    adjust_text(
        texts, ax=ax,
        expand=(1.35, 1.45), force_text=(0.7, 0.9), force_points=(0.5, 0.6),
        arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.6),
    )

    cbar = fig.colorbar(sc, ax=ax, pad=0.02)
    cbar.set_label("Residual (actual − predicted score)", fontsize=8.5)
    ax.set_xlabel("Late Delivered Orders (%)")
    ax.set_ylabel("Average Review Score (1–5)")
    ax.set_title("Across States, Late Delivery Rate Explains Most of the Review Gap (r = −0.88)", loc="left", pad=10)
    ax.legend(loc="upper right")
    _clean_axes(ax, "both")
    _add_source(fig, SOURCE_NOTE + " | Bubble size = order volume | 24 states with 100+ orders")
    fig.subplots_adjust(bottom=0.14, top=0.89)
    _save_fig(fig, "06_state_scatter.png")

    # 7. Category scatter with 8 largest residuals labeled
    cdf = raw["cat_df"]
    cf = raw["cat_fit"]
    fig, ax = plt.subplots(figsize=(9.4, 5.6))
    sc = ax.scatter(
        cdf["is_late_percentage"], cdf["avg_score"],
        s=cdf["order_items"] * 0.08 + 30,
        c=cdf["residual"], cmap="RdBu", vmin=-0.55, vmax=0.55,
        alpha=0.82, edgecolors=PALETTE["text"], linewidth=0.5, zorder=3,
    )
    xc = np.linspace(cdf["is_late_percentage"].min() - 0.5, cdf["is_late_percentage"].max() + 0.5, 100)
    ax.plot(xc, cf["slope"] * xc + cf["intercept"], color=PALETTE["orange"], linestyle="--", linewidth=1.6,
            label=f"Linear fit (r = {cf['corr']:.2f}, slope = {cf['slope']:.3f})", zorder=2)

    outliers = cdf.reindex(cdf["residual"].abs().nlargest(8).index)
    manual_cat = {
        "fixed_telephony": (0.15, -0.09, "left"),
        "fashion_male_clothing": (0.55, 0.04, "left"),
        "office_furniture": (0.55, 0.0, "left"),
        "home_confort": (0.35, -0.04, "left"),
        "books_general_interest": (0.0, 0.055, "center"),
        "food_drink": (0.55, 0.045, "left"),
        "luggage_accessories": (-0.15, -0.075, "center"),
        "books_technical": (0.0, 0.06, "center"),
    }
    for cat, row in outliers.iterrows():
        label = cat.replace("_", " ")
        px, py = row["is_late_percentage"], row["avg_score"]
        dx, dy, ha = manual_cat.get(cat, (0.3, 0.03, "left"))
        ax.annotate(
            label, xy=(px, py), xytext=(px + dx, py + dy),
            fontsize=7.9, fontweight="bold", color=PALETTE["text"],
            ha=ha, va="center",
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.88),
            arrowprops=dict(arrowstyle="->", color="#64748B", lw=0.7, shrinkA=2, shrinkB=4),
        )

    cbar = fig.colorbar(sc, ax=ax, pad=0.02)
    cbar.set_label("Residual (actual − predicted score)", fontsize=8.5)
    ax.set_ylim(3.38, 4.66)
    ax.set_xlabel("Late Delivered Items (%)")
    ax.set_ylabel("Average Review Score (1–5)")
    ax.set_title("Across Categories, Lateness Barely Predicts Review Scores (r = −0.11)", loc="left", pad=22)
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.005), ncol=2, frameon=False, fontsize=8.2)
    _clean_axes(ax, "both")
    _add_source(fig, SOURCE_NOTE + " | Item-level, 53 categories with 100+ items | Top 8 residuals labeled")
    fig.subplots_adjust(bottom=0.14, top=0.89)
    _save_fig(fig, "07_category_scatter.png")

    # 8. Best and worst categories by score
    worst8 = cdf.head(8).copy()
    best8 = cdf.tail(8).copy()
    combined = pd.concat([worst8, best8])
    fig, ax = plt.subplots(figsize=(9.8, 6.2))
    ylabels = [c.replace("_", " ") for c in combined.index]
    colors_bw = [PALETTE["orange"] if i < 8 else PALETTE["teal"] for i in range(len(combined))]
    bars = ax.barh(ylabels, combined["avg_score"], color=colors_bw, height=0.68)
    ax.axhline(7.5, color="#94A3B8", linestyle=":", linewidth=1.2)
    ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=8, fontweight="bold")
    ax.set_xlim(0, 5.2)
    ax.set_xlabel("Average Review Score (1–5)")
    ax.set_title("Worst 8 vs Best 8 Product Categories by Average Review Score (100+ Items)", loc="left", pad=10)
    ax.text(5.1, 3.5, "Lowest\nRated", color=PALETTE["orange"], fontsize=8.5, fontweight="bold", ha="right", va="center")
    ax.text(5.1, 11.5, "Highest\nRated", color=PALETTE["teal"], fontsize=8.5, fontweight="bold", ha="right", va="center")
    _clean_axes(ax, "x")
    _add_source(fig, SOURCE_NOTE + " | Item-level reviewed orders")
    fig.subplots_adjust(bottom=0.12, top=0.90)
    _save_fig(fig, "08_best_worst_categories.png")

    # 9. Independence check: on-time vs late score by state and category
    ind_st = raw["ind_state"].sort_values(("mean", False), ascending=True)
    ind_ct = raw["ind_cat"]
    # Pick bottom 6 + top 6 categories by on-time score (plus keep reliable late counts)
    cat_sel = pd.concat([ind_ct.head(6), ind_ct.tail(6)])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 6.5))
    # States dumbbell
    y_st = np.arange(len(ind_st))
    for i, (st, row) in enumerate(ind_st.iterrows()):
        ot_val = row[("mean", False)]
        lt_val = row[("mean", True)]
        lt_cnt = row[("count", True)]
        if pd.notna(lt_val) and lt_cnt >= 30:
            ax1.plot([lt_val, ot_val], [i, i], color="#CBD5E1", linewidth=1.8, zorder=1)
            ax1.scatter(lt_val, i, color=PALETTE["orange"], s=36, zorder=3, label="Late (n ≥ 30)" if i == 0 else "")
        ax1.scatter(ot_val, i, color=PALETTE["blue"], s=42, zorder=3, label="On-time" if i == 0 else "")
    ax1.set_yticks(y_st)
    ax1.set_yticklabels(ind_st.index, fontsize=8)
    ax1.set_xlim(1.2, 5.0)
    ax1.set_xlabel("Average Review Score (1–5)")
    ax1.set_title("States: Flat On-Time Scores (4.15–4.40)", loc="left", pad=8)
    _clean_axes(ax1, "x")

    # Categories dumbbell
    y_ct = np.arange(len(cat_sel))
    for i, (cat, row) in enumerate(cat_sel.iterrows()):
        ot_val = row[("mean", False)]
        lt_val = row[("mean", True)]
        lt_cnt = row[("count", True)]
        if pd.notna(lt_val) and lt_cnt >= 30:
            ax2.plot([lt_val, ot_val], [i, i], color="#CBD5E1", linewidth=2.0, zorder=1)
            ax2.scatter(lt_val, i, color=PALETTE["orange"], s=42, zorder=3)
        ax2.scatter(ot_val, i, color=PALETTE["blue"], s=48, zorder=3)
    ax2.set_yticks(y_ct)
    ax2.set_yticklabels([c.replace("_", " ") for c in cat_sel.index], fontsize=8)
    ax2.axhline(5.5, color="#94A3B8", linestyle=":", linewidth=1.1)
    ax2.set_xlim(1.2, 5.0)
    ax2.set_xlabel("Average Review Score (1–5)")
    ax2.set_title("Categories: Wide On-Time Spread (3.62–4.60)", loc="left", pad=8)
    _clean_axes(ax2, "x")

    legend_handles = [
        plt.Line2D([0], [0], marker="o", color="w", label="On-time", markerfacecolor=PALETTE["blue"], markersize=8),
        plt.Line2D([0], [0], marker="o", color="w", label="Late (n ≥ 30)", markerfacecolor=PALETTE["orange"], markersize=8),
    ]
    fig.legend(handles=legend_handles, loc="upper right", bbox_to_anchor=(0.98, 0.965), ncol=2, frameon=True, fontsize=8.5)
    fig.suptitle("Independence Check: State Gaps Are Lateness-Driven; Category Gaps Persist Even On-Time", fontsize=11.3, fontweight="bold", x=0.04, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE + " | Late dots omitted where late count < 30")
    fig.subplots_adjust(bottom=0.10, top=0.87, wspace=0.45)
    _save_fig(fig, "09_independence_check.png")

    # 10. Problem-seller breakdown and Pareto curve
    sel_out = raw["sel_out"]
    sel50 = sel_out["filtered_sellers"]
    act = sel_out["action_summary"].reindex(["logistics fix", "mixed", "quality fix"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.6), gridspec_kw={"width_ratios": [1, 1.35]})

    g_labels = [
        f"Logistics fix\n{int(act.loc['logistics fix','sellers'])} sellers\n(>10% late)",
        f"Mixed\n{int(act.loc['mixed','sellers'])} sellers\n(8–10% late)",
        f"Quality fix\n{int(act.loc['quality fix','sellers'])} sellers\n(<8% late)",
    ]
    g_colors = [PALETTE["orange"], PALETTE["amber"], PALETTE["blue"]]
    bars = ax1.bar(g_labels, act["negative_share"], width=0.58, color=g_colors)
    ax1.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=9, fontweight="bold")
    ax1.set_ylim(0, 14)
    ax1.set_ylabel("Share of All Negative Reviews (%)")
    ax1.set_title("Problem Sellers (22.1% of All Neg.)", loc="left", pad=8, fontsize=10.5)
    ax1.tick_params(axis="x", labelsize=8)
    _clean_axes(ax1, "y")

    ranks = np.arange(1, len(sel50) + 1)
    ax2.plot(ranks, sel50["negative_share_cumsum"], color=PALETTE["navy"], linewidth=2.2, label="Cumulative % of all negatives")
    n25 = metrics["q8_sellers"]["sellers_for_25pct_negatives"]
    ax2.axhline(25, color=PALETTE["orange"], linestyle="--", linewidth=1.1, alpha=0.8)
    ax2.axvline(n25, color=PALETTE["orange"], linestyle="--", linewidth=1.1, alpha=0.8)
    ax2.scatter([n25], [sel50["negative_share_cumsum"].iloc[n25 - 1]], color=PALETTE["orange"], s=50, zorder=4)
    ax2.annotate(
        f"Top {n25} sellers = 25%\n(worst seller: {metrics['q8_sellers']['worst_seller_neg_share_pct']:.2f}%)",
        xy=(n25, 25), xytext=(n25 + 80, 12),
        fontsize=9.2, fontweight="bold", color=PALETTE["orange"],
        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec=PALETTE["orange"], lw=0.8, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=PALETTE["orange"], lw=1.2),
    )
    ax2.axhline(sel50["negative_share"].sum(), color=PALETTE["gray"], linestyle=":", linewidth=1.1)
    ax2.text(len(sel50), sel50["negative_share"].sum() + 2.4, f"455 sellers (50+ items): {sel50['negative_share'].sum():.1f}%", fontsize=8.4, ha="right", color=PALETTE["gray"])
    ax2.set_ylim(0, 100)
    ax2.set_xlabel("Seller Rank (by Negative Review Count, 50+ Items)")
    ax2.set_ylabel("Cumulative Share of All Negatives (%)")
    ax2.set_title("Pareto Curve: Damage Is Widely Spread", loc="left", pad=8, fontsize=10.5)
    _clean_axes(ax2, "both")

    fig.suptitle("Seller Review Damage Is Spread Widely; 78 Problem Sellers Split Into Logistics, Mixed & Quality", fontsize=11.3, fontweight="bold", x=0.04, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE + " | Item-level shares on common unfiltered denominator (small sellers <50 items hold ~21.2%)")
    fig.subplots_adjust(bottom=0.20, top=0.84, wspace=0.28)
    _save_fig(fig, "10_sellers_pareto_breakdown.png")

    # 11. Freight-ratio quintile effect (matched 1.5-pt spans)
    fr_split = raw["fr_out"]["split"]
    bins_order = ["Low", "Mid-low", "Mid", "Mid-high", "High"]
    bx = np.arange(len(bins_order))
    ot_scores = [fr_split.loc[(False, b), "avg_score"] for b in bins_order]
    lt_scores = [fr_split.loc[(True, b), "avg_score"] for b in bins_order]
    edges = raw["fr_out"]["edges"]
    bin_xlabels = [f"{b}\n({edges[i]:.2f}–{edges[i+1]:.2f})" for i, b in enumerate(bins_order)]
    bin_xlabels[-1] = f"High\n(≥{edges[-2]:.2f})"

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.2, 5.6), sharex=True, gridspec_kw={"hspace": 0.22})
    ax1.plot(bx, ot_scores, marker="o", markersize=7, linewidth=2.2, color=PALETTE["blue"])
    for i, v in enumerate(ot_scores):
        ax1.annotate(f"{v:.2f}", (i, v), xytext=(i, v + 0.08), ha="center", fontsize=8.5, fontweight="bold", color=PALETTE["blue"])
    ax1.set_ylim(3.45, 4.95)  # 1.5-pt span
    ax1.axvline(2.5, color=PALETTE["amber"], linestyle="--", linewidth=1.2)
    ax1.text(2.54, 4.78, "Dip begins above ~0.28 ratio", fontsize=8, color=PALETTE["amber"], fontweight="bold")
    ax1.set_ylabel("Avg Score (On-Time)")
    ax1.set_title("On-Time Items (drop: −0.12 pts across quintiles; y-span = 1.5 pts)", loc="left", pad=6, fontsize=10)
    _clean_axes(ax1, "y")

    ax2.plot(bx, lt_scores, marker="s", markersize=7, linewidth=2.2, color=PALETTE["orange"])
    for i, v in enumerate(lt_scores):
        ax2.annotate(f"{v:.2f}", (i, v), xytext=(i, v + 0.08), ha="center", fontsize=8.5, fontweight="bold", color=PALETTE["orange"])
    ax2.set_ylim(1.75, 3.25)  # 1.5-pt span
    ax2.axvline(2.5, color=PALETTE["amber"], linestyle="--", linewidth=1.2)
    ax2.set_ylabel("Avg Score (Late)")
    ax2.set_title("Late Items (drop: −0.13 pts across quintiles; y-span = 1.5 pts)", loc="left", pad=6, fontsize=10)
    ax2.set_xticks(bx)
    ax2.set_xticklabels(bin_xlabels)
    ax2.set_xlabel("Freight-to-Price Ratio Quintile (freight_value / price)")
    _clean_axes(ax2, "y")

    fig.suptitle("High Freight Ratio Slightly Hurts Scores — ~14x Weaker Than Being Late", fontsize=12, fontweight="bold", x=0.05, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE + " | Item-level quintiles; non-zero y-axes matched at 1.5-point span")
    fig.subplots_adjust(bottom=0.15, top=0.87)
    _save_fig(fig, "11_freight_ratio_effect.png")

    # 12. Payment mix and installments
    pay_out = raw["pay_out"]
    shares = pay_out["shares"]
    inst = pay_out["installments"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.4), gridspec_kw={"width_ratios": [1, 1.25]})

    p_labels = [s.replace("_", " ").title() for s in shares.index]
    pb = ax1.bar(p_labels, shares.values, width=0.58, color=[PALETTE["navy"], PALETTE["blue"], PALETTE["sky"], PALETTE["gray"]][:len(shares)])
    ax1.bar_label(pb, fmt="%.1f%%", padding=3, fontsize=8.8, fontweight="bold")
    ax1.set_ylim(0, 92)
    ax1.set_ylabel("Share of Orders (%)")
    ax1.set_title("Payment Method Mix (First Method)", loc="left", pad=8)
    _clean_axes(ax1, "y")

    ix = np.arange(len(inst))
    ax2.plot(ix, inst["credit_card_only"], marker="o", markersize=6.5, linewidth=2.2, color=PALETTE["orange"], label="Credit card only")
    ax2.plot(ix, inst["all_methods"], marker="s", markersize=6, linewidth=2.0, linestyle="--", color=PALETTE["navy"], label="All methods")
    for i, (cc, al) in enumerate(zip(inst["credit_card_only"], inst["all_methods"])):
        ax2.annotate(f"{cc:.2f}", (i, cc), xytext=(i, cc + 0.25), ha="center", fontsize=8, fontweight="bold", color=PALETTE["orange"])
        ax2.annotate(f"{al:.2f}", (i, al), xytext=(i, al - 0.42), ha="center", fontsize=7.8, color=PALETTE["navy"])
    ax2.set_ylim(0, 6.7)
    ax2.set_xticks(ix)
    ax2.set_xticklabels(list(inst.index))
    ax2.set_xlabel("Order-Value Quintile (total_payment)")
    ax2.set_ylabel("Mean Max Installments")
    ax2.set_title("Installments Rise ~3x With Order Value", loc="left", pad=8)
    ax2.legend(loc="upper left")
    _clean_axes(ax2, "y")

    fig.suptitle("Credit Card Powers 75.9% of Orders; Installments Enable Higher-Value Purchases", fontsize=11.6, fontweight="bold", x=0.05, ha="left", y=0.98)
    _add_source(fig, SOURCE_NOTE + " | Order-level; payment_type reflects first method per order (approximate)")
    fig.subplots_adjust(bottom=0.16, top=0.84, wspace=0.24)
    _save_fig(fig, "12_payments_installments.png")

    # 13. Weekday x hour heatmap
    hm = raw["tim_out"]["heatmap"]
    fig, ax = plt.subplots(figsize=(11.0, 4.5))
    sns.heatmap(
        hm, cmap="YlOrRd", linewidths=0.4, linecolor="white",
        cbar_kws={"label": "Number of Orders"}, ax=ax,
    )
    ax.set_xlabel("Hour of Day (Brazil Local Time, 0–23)")
    ax.set_ylabel("")
    ax.set_title("Peak Shopping: Mon–Wed Daytime (10:00–16:00) and Sunday Evenings (20:00–21:00)", loc="left", pad=10)
    _add_source(fig, SOURCE_NOTE + f" | n={metrics['q9_timing']['total_orders']:,} delivered orders (order-level)")
    fig.subplots_adjust(bottom=0.17, top=0.88)
    _save_fig(fig, "13_purchase_timing_heatmap.png")

    # 14. Delivery-time histogram (1-day bins, capped at 60 days)
    days = raw["delivery_days"]
    dt_mean = metrics["delivery_time"]["mean"]
    dt_median = metrics["delivery_time"]["median"]
    dt_max = metrics["delivery_time"]["max"]
    dt_over30 = metrics["delivery_time"]["pct_over_30_days"]

    fig, ax = plt.subplots(figsize=(9.5, 4.5))
    bins = np.arange(0, 61, 1)
    ax.hist(days[days <= 60], bins=bins, color=PALETTE["blue"], alpha=0.78, edgecolor="white", linewidth=0.4)
    ax.axvline(dt_median, color=PALETTE["teal"], linestyle="--", linewidth=2.0, label=f"Median: {dt_median:.2f} days")
    ax.axvline(dt_mean, color=PALETTE["orange"], linestyle="-", linewidth=2.0, label=f"Mean: {dt_mean:.2f} days")
    ax.axvline(30, color=PALETTE["gray"], linestyle=":", linewidth=1.4, label=f">30 days: {dt_over30:.2f}% of orders")
    ax.set_xlim(0, 60)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax.set_xlabel(f"Delivery Time (days, 1-day bins — display capped at 60 days; true max = {dt_max:.1f} days)")
    ax.set_ylabel("Number of Orders")
    ax.set_title("Most Orders Arrive in ~10 Days, But a Long Tail Drags the Mean Up to 12.5 Days", loc="left", pad=10)
    ax.legend(loc="upper right")
    _clean_axes(ax, "y")
    _add_source(fig, SOURCE_NOTE + f" | n={metrics['delivery_time']['orders']:,} orders | {(days > 60).sum():,} orders (>60 days) beyond axis cap")
    fig.subplots_adjust(bottom=0.16, top=0.89)
    _save_fig(fig, "14_delivery_time_histogram.png")


def main():
    parser = argparse.ArgumentParser(description="Build Olist metrics, figures, and PDF report.")
    parser.add_argument("--figures-only", action="store_true", help="Generate metrics.json and figures only (skip PDF).")
    args = parser.parse_args()

    try:
        analyzer = OlistAnalyzer(DATA_FOLDER).run(save=False)
    except DataLoadError as e:
        logger.error("Pipeline stopped:\n%s", e)
        raise SystemExit(1)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    metrics, raw_frames = compute_all_metrics(analyzer)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    logger.info("Wrote metrics to %s", METRICS_PATH)

    build_all_figures(metrics, raw_frames)
    logger.info("All 14 figures generated in %s", FIGURES_DIR)

    if not args.figures_only:
        from pdf_builder import build_pdf_report
        build_pdf_report(metrics, FIGURES_DIR, PDF_PATH)
        logger.info("PDF report written to %s", PDF_PATH)


if __name__ == "__main__":
    main()
