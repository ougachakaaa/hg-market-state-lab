"""Offline checks for audit evidence generation."""

from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

import pytest
from archive import read_month
from cffex import FIELDS, compare
from source import BASIC, Probe, difference

from data_lake.domain import ExecutionFailure


class Frame:
    def __init__(self, records):
        self.records = records

    def to_dict(self, *, orient):
        assert orient == "records"
        return self.records


class Executor:
    def __init__(self, *, honor_offset=True):
        self.records = [{"ts_code": f"MO{i}"} for i in range(27)]
        self.honor_offset = honor_offset

    def call(self, endpoint, *, offset, limit, **kwargs):
        assert endpoint == BASIC
        start = offset if self.honor_offset else 0
        return Frame(self.records[start : start + min(limit, 18)])


def test_probe_checks_overlapping_pages_and_exhausts_short_pages():
    executor = Executor()
    probe = Probe(executor)
    assert probe.overlap(BASIC, fields="ts_code") == {
        "sizes": [11, 11, 18],
        "first_agrees": True,
        "shifted_agrees": True,
    }
    assert probe.exhaust(BASIC, fields="ts_code") == executor.records
    assert [item["offset"] for item in probe.requests[-3:]] == [0, 18, 27]


def test_probe_rejects_a_repeated_page_and_counts_duplicates():
    probe = Probe(Executor(honor_offset=False))
    assert not probe.overlap(BASIC, fields="ts_code")["shifted_agrees"]
    with pytest.raises(ExecutionFailure, match="Repeated source page"):
        probe.exhaust(BASIC, fields="ts_code")
    row = {"trade_date": "20220722", "ts_code": "MO2208-C-6300.CFX"}
    assert difference([row, row], [row])["left_only_or_extra"] == [
        ("('20220722', 'MO2208-C-6300.CFX')", 1)
    ]


def archive_bytes(codes):
    packed = BytesIO()
    text = "合约代码,今开盘\n" + "".join(f"{code},100\n" for code in codes)
    with ZipFile(packed, "w") as archive:
        archive.writestr("20220722_1.csv", text.encode("gb18030"))
    return packed.getvalue()


def test_exchange_archive_enforces_daily_identity():
    assert read_month(archive_bytes(["MO2208-C-6300 ", "IM2208"]), "202207", "MO") == {
        "2022-07-22": {"MO2208-C-6300.CFX"}
    }
    with pytest.raises(ValueError, match="Duplicate CFFEX contract"):
        read_month(archive_bytes(["MO2208-C-6300", "MO2208-C-6300"]), "202207", "MO")


@pytest.mark.parametrize("product", ["IO", "HO", "MO"])
def test_archive_selects_product_and_rejects_invalid_selected_codes(product):
    codes = [f"{family}2212-C-3000" for family in ("IO", "HO", "MO")]
    assert read_month(archive_bytes(codes), "202207", product) == {
        "2022-07-22": {f"{product}2212-C-3000.CFX"}
    }
    with pytest.raises(ValueError, match="Malformed CFFEX"):
        read_month(archive_bytes([f"{product}2213-C-3000"]), "202207", product)


def test_comparison_distinguishes_missing_contracts_from_value_differences():
    values = dict.fromkeys(FIELDS, Decimal("0"))
    report = compare(
        {"matched": values, "missing": values},
        {"matched": {**values, "close": Decimal("1.2")}, "unexpected": values},
    )
    assert report["missing"] == ["missing"]
    assert report["unexpected"] == ["unexpected"]
    assert report["differences"] == {"close": {"count": 1, "examples": [("matched", "0", "1.2")]}}
