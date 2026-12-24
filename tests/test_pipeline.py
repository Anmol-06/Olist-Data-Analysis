"""Automated pytest suite for OlistAnalyzer.

Covers:
(a) schema validation flags a missing column
(b) DataLoadError raised on missing files using an isolated temp folder
(c) cleaned-table and master shapes when the raw Olist CSVs are present (skipped otherwise)
(d) is_late engineering logic on a tiny synthetic DataFrame
"""

from pathlib import Path
import sys

import pandas as pd
import pytest

# Ensure project root is importable when invoking plain `pytest`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from olist_analyzer import DataLoadError, EXPECTED_COLUMNS, OlistAnalyzer

DATA_FOLDER = Path("Brazilian E-Commerce Public Dataset by Olist")


def test_schema_validation_flags_missing_column():
    """_validate() should return a clear error message listing any missing required column."""
    analyzer = OlistAnalyzer("unused_folder")
    cols = sorted(EXPECTED_COLUMNS["orders"] - {"order_estimated_delivery_date"})
    df = pd.DataFrame(columns=cols)

    msg = analyzer._validate("orders", df)

    assert msg is not None
    assert "orders" in msg
    assert "order_estimated_delivery_date" in msg


def test_schema_validation_passes_when_complete():
    """_validate() should return None when every expected column is present."""
    analyzer = OlistAnalyzer("unused_folder")
    df = pd.DataFrame(columns=sorted(EXPECTED_COLUMNS["translation"]))

    assert analyzer._validate("translation", df) is None


def test_load_raises_dataloaderror_on_missing_files(tmp_path):
    """load() should collect missing-file errors, clear tables, and raise DataLoadError."""
    analyzer = OlistAnalyzer(str(tmp_path))

    with pytest.raises(DataLoadError) as exc_info:
        analyzer.load()

    err_text = str(exc_info.value)
    assert "Load failed with 9 error(s)" in err_text
    assert "FileNotFoundError" in err_text
    assert analyzer.tables == {}


def test_is_late_logic_synthetic():
    """engineer_features() should flag only delivered orders with delay_days > 0 as late."""
    analyzer = OlistAnalyzer("synthetic")
    analyzer.master = pd.DataFrame({
        "order_id": ["o1", "o2", "o3", "o4"],
        "order_status": ["delivered", "delivered", "delivered", "shipped"],
        "order_purchase_timestamp": pd.to_datetime([
            "2018-01-01 00:00",
            "2018-01-01 00:00",
            "2018-01-01 00:00",
            "2018-01-01 00:00",
        ]),
        "order_estimated_delivery_date": pd.to_datetime([
            "2018-01-10 00:00",
            "2018-01-10 00:00",
            "2018-01-10 00:00",
            "2018-01-10 00:00",
        ]),
        "order_delivered_customer_date": pd.to_datetime([
            "2018-01-10 12:00",   # 0.5 days late -> True
            "2018-01-10 00:00",   # exactly on time -> False
            "2018-01-08 12:00",   # early -> False
            "2018-01-12 00:00",   # not delivered -> False
        ]),
        "price": [100.0, 50.0, 200.0, 80.0],
        "freight_value": [20.0, 10.0, 30.0, 15.0],
        "review_score": [1.0, 5.0, 4.0, float("nan")],
    })

    analyzer.engineer_features()
    m = analyzer.master

    assert m["is_late"].tolist() == [True, False, False, False]
    assert m.loc[0, "delay_days"] == pytest.approx(0.5)
    assert m.loc[2, "delivery_days"] == pytest.approx(7.5)
    assert m.loc[0, "order_value"] == pytest.approx(120.0)
    assert m.loc[0, "freight_ratio"] == pytest.approx(0.20)
    assert m.loc[0, "review_category"] == "negative"
    assert m.loc[1, "review_category"] == "positive"
    assert pd.isna(m.loc[3, "review_category"])


@pytest.mark.skipif(not DATA_FOLDER.exists(), reason="Raw Olist CSV dataset not present locally")
def test_cleaned_pipeline_shapes_with_real_data():
    """Verify expected cleaned table and engineered master shapes on the full dataset."""
    analyzer = OlistAnalyzer(str(DATA_FOLDER)).run(save=False)

    assert len(analyzer.tables["orders"]) == 99418
    assert len(analyzer.tables["reviews"]) == 98673
    assert len(analyzer.tables["products"]) == 32951
    assert len(analyzer.tables["payments"]) == 99440
    assert analyzer.master.shape == (113401, 45)
    assert analyzer.master["order_id"].nunique() == 99418
