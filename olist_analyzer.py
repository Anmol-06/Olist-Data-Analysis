import functools
import logging
import time
import os
import pandas as pd
import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger=logging.getLogger(__name__)

class SchemaValidationError(Exception):
    """Raised when a CSV is missing one or more expected columns."""
    pass


class DataLoadError(Exception):
    """Raised when one or more files fail to load or validate."""
    pass


def timer(func):
    """Decorator that logs how long a function or method took to run."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed = time.perf_counter() - start
            logger.info("'%s' took %.4fs", func.__name__, elapsed)
    return wrapper

FILES={
    "orders":"olist_orders_dataset.csv",
    "customers":"olist_customers_dataset.csv",
    "geolocation":"olist_geolocation_dataset.csv",
    "items":"olist_order_items_dataset.csv",
    "payments":"olist_order_payments_dataset.csv",
    "reviews":"olist_order_reviews_dataset.csv",
    "products":"olist_products_dataset.csv",
    "sellers":"olist_sellers_dataset.csv",
    "translation":"product_category_name_translation.csv",
}

DATE_COLUMNS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "items": ["shipping_limit_date"],
    "reviews": ["review_creation_date", "review_answer_timestamp"],
}

EXPECTED_COLUMNS={
    "orders":{
        "order_id",
        "customer_id",
        "order_status",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    },
    "customers":{
        "customer_id",
        "customer_unique_id",
        "customer_zip_code_prefix",
        "customer_city",
        "customer_state",
    },
    "geolocation":{
        "geolocation_zip_code_prefix",
        "geolocation_lat",
        "geolocation_lng",
        "geolocation_city",
        "geolocation_state",
    },
    "items":{
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "shipping_limit_date",
        "price",
        "freight_value",
    },
    "payments":{
        "order_id",
        "payment_sequential",
        "payment_type",
        "payment_installments",
        "payment_value",
    },
    "reviews":{
        "review_id",
        "order_id",
        "review_score",
        "review_comment_title",
        "review_comment_message",
        "review_creation_date",
        "review_answer_timestamp",
    },
    "products":{
        "product_id",
        "product_category_name",
        "product_name_lenght",
        "product_description_lenght",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    },
    "sellers":{
        "seller_id",
        "seller_zip_code_prefix",
        "seller_city",
        "seller_state",
    },
    "translation":{
        "product_category_name",
        "product_category_name_english",
    },
}

class OlistAnalyzer:
    """Reusable pipeline and analysis toolkit for the Olist e-commerce dataset."""

    def __init__(self,data_folder):
        """Initialize the analyzer for a folder containing the 9 Olist CSV files."""
        self.data_folder=data_folder
        self.tables={}
        self.master=None
        logger.info(f"Analyzer created for folder: {data_folder}")

    def _validate(self,name,df):
        missing=EXPECTED_COLUMNS[name]-set(df.columns)
        if missing:    #In Python, built-in collections (set, list, dict, tuple, str) have an implicit truth value when used inside an if statement: Non-Empty=True, Empty=False
            msg=( f"Table '{name}' is missing expected columns: {sorted(missing)}")
            logger.error(msg)
            return msg
        return None

    @timer
    def load(self):
        """Load all 9 CSV files and validate required columns, collecting all errors before raising DataLoadError."""
        load_errors=[]
        for name,filename in FILES.items():
            path=os.path.join(self.data_folder,filename)
            try:
                df=pd.read_csv(path)
            except (FileNotFoundError, pd.errors.EmptyDataError, pd.errors.ParserError) as e:
                msg= f"Failed to load '{name}'({type(e).__name__}): {e}"
                logger.error(msg)
                load_errors.append(msg)
                continue
            schema_error=self._validate(name,df)
            if schema_error:
                load_errors.append(schema_error)
                continue
            self.tables[name]=df
            logger.info("Loaded %s %s",name,df.shape)
        if load_errors:
            self.tables.clear()
            summary=(
                f"Load failed with {len(load_errors)} error(s):\n - "
                + "\n - ".join(load_errors)
            )                
            raise DataLoadError(summary)

    def _convert_dates(self):
        for name, cols in DATE_COLUMNS.items():
            for col in cols:
                self.tables[name][col]=pd.to_datetime(self.tables[name][col])
        logger.info("Date columns converted")

    def _clean_orders(self):
        orders=self.tables["orders"]
        before=len(orders)

        bad=(
            (orders["order_status"]=="delivered")&
            (
                orders["order_approved_at"].isna()|
                orders["order_delivered_carrier_date"].isna()|
                orders["order_delivered_customer_date"].isna()
            )
        )

        self.tables["orders"]=orders[~bad].reset_index(drop=True)
        logger.info("Orders cleaned: %d -> %d rows",before,len(self.tables["orders"]))

    def _clean_reviews(self):
        reviews=self.tables["reviews"]
        before=len(reviews)

        self.tables["reviews"]=(
            reviews
            .sort_values("review_answer_timestamp")
            .drop_duplicates(subset="order_id",keep="last")
            .reset_index(drop=True)
        )
        logger.info("Reviews cleaned: %d -> %d rows",before,len(self.tables["reviews"]))

    def _clean_products(self):
        products = self.tables["products"]
        translation = self.tables["translation"]
        before = len(products)

        products["product_category_name"] = products["product_category_name"].fillna("unknown")

        products = products.merge(translation, on="product_category_name", how="left")

        products["product_category_name_english"] = (
            products["product_category_name_english"]
            .fillna(products["product_category_name"])
        )

        self.tables["products"] = products
        logger.info("Products cleaned: %d -> %d rows", before, len(products))

    def _aggregate_payments(self):
        payments = self.tables["payments"]
        before = len(payments)

        self.tables["payments"] = (
            payments
            .groupby("order_id")
            .agg(
                total_payment=("payment_value", "sum"),
                max_payment_instalment=("payment_installments", "max"),
                payment_type=("payment_type", "first"),
            )
            .reset_index()
        )
        logger.info("Payments aggregated: %d -> %d rows", before, len(self.tables["payments"]))

    @timer
    def clean(self):
        """Convert date columns, clean orders/reviews/products, and aggregate payments to order level."""
        self._convert_dates()
        self._clean_orders()
        self._clean_reviews()
        self._clean_products()
        self._aggregate_payments()

    @timer
    def build_master(self):
        """Left-join orders, customers, reviews, items, products, and aggregated payments into self.master."""
        t = self.tables
        master = t["orders"]

        steps = [
            ("customers", "customer_id"),
            ("reviews", "order_id"),
            ("items", "order_id"),
            ("products", "product_id"),
            ("payments", "order_id"),    
        ]

        for name, key in steps:
            master = master.merge(t[name], on=key, how= "left")
            logger.info("Merged %s on %s -> %s", name, key, master.shape)

        self.master = master

    def _require_master(self):
        if self.master is None:
            raise RuntimeError("Master table not built. Run build_master() first.")

    @timer
    def engineer_features(self):
        """Add delivery, delay, late flag, value, freight ratio, purchase time, and review category features."""
        self._require_master()
        m = self.master

        m["delivery_days"] = (
            m["order_delivered_customer_date"] - m["order_purchase_timestamp"]
        ).dt.total_seconds() / 86400

        m["delay_days"] = (
            m["order_delivered_customer_date"] - m["order_estimated_delivery_date"]
        ).dt.total_seconds() / 86400

        m["is_late"] = (m["order_status"] == "delivered") & (m["delay_days"] > 0)

        logger.info("Delivery features added, Late Rate: %.4f%%",m[m['order_status']=='delivered']['is_late'].mean()*100)

        m['order_value']=m['price']+m['freight_value']

        m['freight_ratio']=m['freight_value']/m['price']

        logger.info("Value features added.")

        m['purchase_month']=m['order_purchase_timestamp'].dt.to_period('M')

        m['purchase_weekday']=m['order_purchase_timestamp'].dt.day_name()

        m['purchase_hour']=m['order_purchase_timestamp'].dt.hour

        logger.info("Purchase time features added.")

        conditions=[
            (m['review_score']>=1)&(m['review_score']<=2),
            m['review_score']==3,
            (m['review_score']>=4)&(m['review_score']<=5),
        ]

        choices=[
            'negative',
            'neutral',
            'positive'
        ]

        m['review_category']=np.select(conditions,choices,default=None)

        logger.info("Review Category features added.")

    def save(self, path="outputs/cleaned_master_featured.csv"):
        """Save the engineered master table to CSV, creating parent directories if needed."""
        self._require_master()
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.master.to_csv(path, index=False)
        logger.info("Saved master table to %s (%d rows)", path, len(self.master))

    @timer
    def run(self, save=True):
        """Run the full pipeline (load, clean, build_master, engineer_features, optional save) and return self."""
        # Run the full pipeline: raw CSVs -> featured master table.
        self.load()
        self.clean()
        self.build_master()
        self.engineer_features()
        if save:
            self.save()
        return self

    def late_delivery_impact(self):
        """Compare order-level review scores and negative % for on-time vs late delivered orders (all dates)."""
        self._require_master()
        m = self.master
        orders = m[(m["order_status"] == "delivered") & (m["review_score"].notna())
        ].drop_duplicates("order_id")

        result = orders.groupby("is_late").agg(
            orders=("order_id", "count"),
            avg_score=("review_score", "mean"),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        )
        return result

    def state_report(self, date_from="2017-01", date_to="2018-08", min_orders=100):
        """Return order-level late rate and average delivery days by customer state for a date window."""
        self._require_master()
        m = self.master
        orders = m[
            (m["order_status"] == "delivered") &
            (m["purchase_month"] >= pd.Period(date_from)) &
            (m["purchase_month"] <= pd.Period(date_to))
        ].drop_duplicates("order_id")

        result = orders.groupby("customer_state").agg(
            orders=("order_id", "count"),
            is_late_percentage=("is_late", lambda x: x.mean() * 100),
            avg_delivery_days=("delivery_days", "mean"),
        )

        result = result[result["orders"] >= min_orders]
        return result.sort_values("is_late_percentage", ascending=False)

    def _filter_window(
        self,
        date_from="2017-01",
        date_to="2018-08",
        delivered_only=True,
        reviewed_only=False,
        order_level=False,
    ):
        """Return a filtered copy of the master table for the requested window and grain."""
        self._require_master()
        m = self.master
        mask = (m["purchase_month"] >= pd.Period(date_from)) & (
            m["purchase_month"] <= pd.Period(date_to)
        )
        if delivered_only:
            mask &= m["order_status"] == "delivered"
        if reviewed_only:
            mask &= m["review_score"].notna()
        df = m[mask]
        if order_level:
            df = df.drop_duplicates("order_id")
        return df.copy()

    def monthly_summary(self, date_from="2017-01", date_to="2018-08"):
        """Return monthly order count (nunique), total revenue (item-level order_value), and revenue per order."""
        items = self._filter_window(date_from=date_from, date_to=date_to, delivered_only=True, order_level=False)
        result = items.groupby("purchase_month").agg(
            orders=("order_id", "nunique"),
            revenue=("order_value", "sum"),
        )
        result["revenue_per_order"] = result["revenue"] / result["orders"]
        logger.info("Computed monthly_summary for %s to %s (%d months)", date_from, date_to, len(result))
        return result

    def monthly_late_rate(self, date_from="2017-01", date_to="2018-08"):
        """Return order-level late delivery percentage by purchase month."""
        orders = self._filter_window(date_from=date_from, date_to=date_to, delivered_only=True, order_level=True)
        result = orders.groupby("purchase_month").agg(
            orders=("order_id", "count"),
            late_orders=("is_late", "sum"),
            is_late_percentage=("is_late", lambda x: x.mean() * 100),
        )
        logger.info("Computed monthly_late_rate for %s to %s (%d months)", date_from, date_to, len(result))
        return result

    def delivery_time_stats(self, date_from="2017-01", date_to="2018-08"):
        """Return order-level delivery time summary statistics and raw Series for delivered orders."""
        orders = self._filter_window(date_from=date_from, date_to=date_to, delivered_only=True, order_level=True)
        days = orders["delivery_days"].dropna()
        stats = {
            "orders": int(len(days)),
            "mean": float(days.mean()),
            "median": float(days.median()),
            "std": float(days.std()),
            "p90": float(days.quantile(0.90)),
            "p95": float(days.quantile(0.95)),
            "pct_over_30_days": float((days > 30).mean() * 100),
            "max": float(days.max()),
            "min": float(days.min()),
            "series": days,
        }
        return stats

    def delay_severity(self, date_from="2017-01", date_to="2018-08"):
        """Return order counts, average review score, and negative % by delay bracket."""
        orders = self._filter_window(
            date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=True
        )
        bins = [-np.inf, 0, 3, 7, 14, np.inf]
        labels = [
            "On-time / early",
            "1 to 3 days late",
            "4 to 7 days late",
            "8 to 14 days late",
            "Over 14 days late",
        ]
        orders["delay_bin"] = pd.cut(orders["delay_days"], bins=bins, labels=labels)
        result = orders.groupby("delay_bin", observed=False).agg(
            orders=("order_id", "count"),
            avg_score=("review_score", "mean"),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        )
        logger.info("Computed delay_severity (%d reviewed orders)", int(result["orders"].sum()))
        return result

    def state_review_summary(self, date_from="2017-01", date_to="2018-08", min_orders=100):
        """Combine order-level late % (all delivered orders) with average review score (reviewed orders) by state."""
        st_all = self.state_report(date_from=date_from, date_to=date_to, min_orders=min_orders)
        rev_orders = self._filter_window(
            date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=True
        )
        st_rev = rev_orders.groupby("customer_state").agg(
            reviewed_orders=("order_id", "count"),
            avg_score=("review_score", "mean"),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        )
        result = st_all.join(st_rev, how="inner")
        slope, intercept = np.polyfit(result["is_late_percentage"], result["avg_score"], 1)
        result["predicted_score"] = slope * result["is_late_percentage"] + intercept
        result["residual"] = result["avg_score"] - result["predicted_score"]
        corr = float(result["is_late_percentage"].corr(result["avg_score"]))
        logger.info(
            "Computed state_review_summary: %d states (min_orders=%d), r=%.4f, slope=%.4f",
            len(result), min_orders, corr, slope,
        )
        return result, {"corr": corr, "slope": float(slope), "intercept": float(intercept)}

    def category_summary(self, date_from="2017-01", date_to="2018-08", min_items=100):
        """Return item-level category review scores, late %, negative %, and linear-trend residuals."""
        items = self._filter_window(
            date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=False
        )
        result = items.groupby("product_category_name_english").agg(
            order_items=("order_id", "count"),
            avg_score=("review_score", "mean"),
            is_late_percentage=("is_late", lambda x: x.mean() * 100),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        )
        result = result[result["order_items"] >= min_items].copy()
        slope, intercept = np.polyfit(result["is_late_percentage"], result["avg_score"], 1)
        result["predicted_score"] = slope * result["is_late_percentage"] + intercept
        result["residual"] = result["avg_score"] - result["predicted_score"]
        corr = float(result["is_late_percentage"].corr(result["avg_score"]))
        logger.info(
            "Computed category_summary: %d categories (min_items=%d), r=%.4f, slope=%.4f",
            len(result), min_items, corr, slope,
        )
        return result.sort_values("avg_score"), {"corr": corr, "slope": float(slope), "intercept": float(intercept)}

    def independence_check(self, by="state", date_from="2017-01", date_to="2018-08", min_count=100):
        """Pivot mean review score and counts by on-time vs late status to hold lateness fixed."""
        if by == "state":
            df = self._filter_window(
                date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=True
            )
            index_col = "customer_state"
        elif by == "category":
            df = self._filter_window(
                date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=False
            )
            index_col = "product_category_name_english"
        else:
            raise ValueError(f"Unsupported 'by' value: {by!r}. Use 'state' or 'category'.")

        piv = df.pivot_table(
            index=index_col, columns="is_late", values="review_score", aggfunc=["mean", "count"]
        )
        total = piv[("count", False)].fillna(0) + piv[("count", True)].fillna(0)
        piv = piv[total >= min_count].copy()
        piv["gap"] = piv[("mean", False)] - piv[("mean", True)]
        return piv.sort_values(("mean", False))

    def seller_summary(
        self,
        date_from="2017-01",
        date_to="2018-08",
        min_items=50,
        neg_threshold=20.0,
        low_late_cut=8.0,
        high_late_cut=10.0,
    ):
        """Compute seller-level Pareto shares on a common unfiltered denominator and classify problem sellers."""
        items = self._filter_window(
            date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=False
        )
        all_sellers = items.groupby("seller_id").agg(
            order_items=("order_id", "count"),
            avg_score=("review_score", "mean"),
            negative_percentage=("review_score", lambda x: (x <= 2).mean() * 100),
            is_late_percentage=("is_late", lambda x: x.mean() * 100),
        )
        all_sellers["negative_count"] = all_sellers["order_items"] * all_sellers["negative_percentage"] / 100
        total_neg = all_sellers["negative_count"].sum()
        total_items = all_sellers["order_items"].sum()
        all_sellers["negative_share"] = all_sellers["negative_count"] / total_neg * 100
        all_sellers["item_share"] = all_sellers["order_items"] / total_items * 100
        all_sellers["diff"] = all_sellers["negative_share"] - all_sellers["item_share"]

        filtered = all_sellers[all_sellers["order_items"] >= min_items].sort_values(
            "negative_count", ascending=False
        ).copy()
        filtered["negative_share_cumsum"] = filtered["negative_share"].cumsum()

        problem = filtered[
            (filtered["diff"] > 0) & (filtered["negative_percentage"] > neg_threshold)
        ].copy()
        conditions = [
            problem["is_late_percentage"] > high_late_cut,
            problem["is_late_percentage"] >= low_late_cut,
        ]
        problem["action"] = np.select(conditions, ["logistics fix", "mixed"], default="quality fix")

        action_summary = problem.groupby("action").agg(
            sellers=("order_items", "count"),
            items=("order_items", "sum"),
            negative_share=("negative_share", "sum"),
            avg_late=("is_late_percentage", "mean"),
            avg_score=("avg_score", "mean"),
        )
        logger.info(
            "Computed seller_summary: %d sellers >= %d items, %d problem sellers (%.2f%% of negatives)",
            len(filtered), min_items, len(problem), problem["negative_share"].sum(),
        )
        return {
            "all_sellers": all_sellers,
            "filtered_sellers": filtered,
            "problem_sellers": problem,
            "action_summary": action_summary,
        }

    def freight_effect(self, date_from="2017-01", date_to="2018-08", bins=5):
        """Return item-level review score and negative % across freight_ratio quintiles, overall and split by is_late."""
        items = self._filter_window(
            date_from=date_from, date_to=date_to, delivered_only=True, reviewed_only=True, order_level=False
        )
        items = items[items["freight_ratio"].notna() & np.isfinite(items["freight_ratio"])].copy()
        labels = ["Low", "Mid-low", "Mid", "Mid-high", "High"][:bins]
        bin_series, edges = pd.qcut(items["freight_ratio"], q=bins, labels=labels, retbins=True)
        items["freight_bin"] = bin_series

        overall = items.groupby("freight_bin", observed=False).agg(
            items=("order_id", "count"),
            avg_score=("review_score", "mean"),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
            is_late_percentage=("is_late", lambda x: x.mean() * 100),
        )
        split = items.groupby(["is_late", "freight_bin"], observed=False).agg(
            items=("order_id", "count"),
            avg_score=("review_score", "mean"),
            pct_negative=("review_score", lambda x: (x <= 2).mean() * 100),
        )
        return {"overall": overall, "split": split, "edges": [float(e) for e in edges]}

    def payment_summary(self, date_from="2017-01", date_to="2018-08", bins=5):
        """Return order-level payment method shares and mean max_payment_instalment by order-value quintile."""
        orders = self._filter_window(date_from=date_from, date_to=date_to, delivered_only=True, order_level=True)
        orders_pay = orders[orders["total_payment"].notna()].copy()
        shares = orders_pay["payment_type"].value_counts(normalize=True) * 100
        labels = ["Low", "Mid-low", "Mid", "Mid-high", "High"][:bins]
        bin_series, edges = pd.qcut(orders_pay["total_payment"], q=bins, labels=labels, retbins=True)
        orders_pay["value_bin"] = bin_series
        all_inst = orders_pay.groupby("value_bin", observed=False)["max_payment_instalment"].mean()
        cc_inst = (
            orders_pay[orders_pay["payment_type"] == "credit_card"]
            .groupby("value_bin", observed=False)["max_payment_instalment"]
            .mean()
        )
        installments = pd.DataFrame({
            "all_methods": all_inst,
            "credit_card_only": cc_inst,
        })
        return {
            "shares": shares,
            "installments": installments,
            "edges": [float(e) for e in edges],
            "orders_with_payment": int(len(orders_pay)),
            "missing_payment_orders": int(orders["total_payment"].isna().sum()),
        }

    def purchase_timing(self, date_from="2017-01", date_to="2018-08"):
        """Return weekday x hour order count heatmap matrix and marginal weekday/hour totals."""
        orders = self._filter_window(date_from=date_from, date_to=date_to, delivered_only=True, order_level=True)
        weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        heatmap = (
            pd.crosstab(orders["purchase_weekday"], orders["purchase_hour"])
            .reindex(index=weekday_order, columns=range(24), fill_value=0)
        )
        return {
            "heatmap": heatmap,
            "by_weekday": heatmap.sum(axis=1),
            "by_hour": heatmap.sum(axis=0),
            "total_orders": int(len(orders)),
        }