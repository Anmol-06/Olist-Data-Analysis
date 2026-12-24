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
    #Raised when a csv is missing an expected column
    pass

class DataLoadError(Exception):
    #Raised when one or more files fail to load or validate.
    pass

def timer(func):
    @functools.wraps(func)
    def wrapper(*args,**kwargs):
        start=time.perf_counter()
        try:
            return func(*args,**kwargs)
        finally:
            elapsed=time.perf_counter()-start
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
    def __init__(self,data_folder):
        self.data_folder=data_folder
        self.tables={}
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
        self._convert_dates()
        self._clean_orders()
        self._clean_reviews()
        self._clean_products()
        self._aggregate_payments()

    @timer
    def build_master(self):
        t = self.tables
        master = t["orders"]

        steps = [
            ("customers", "customer_id"),
            ("reviews", "order_id"),
            ("items", "order_id"),
            ("products", "product_id"),
            ("payments", "order_id"),    
        ]

        for name, key in     steps:
            master = master.merge(t[name], on=key, how=    "left")
            logger.info("Merged %s on %s -> %s", name, key, master.shape)

        self.master = master

    @timer
    def engineer_features(self):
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