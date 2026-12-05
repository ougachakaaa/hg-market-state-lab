"""Offline checks for audit evidence generation."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import archive
import pytest
from archive import get_month, read_month, reconcile_export
from cffex import FIELDS, compare
from source import BASIC, Probe, difference

from data_lake.domain import ExecutionFailure
from data_lake.results import CoverageResult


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


def archive_bytes(codes, *, day="20220722"):
    packed = BytesIO()
    text = "合约代码,今开盘\n" + "".join(f"{code},100\n" for code in codes)
    with ZipFile(packed, "w") as archive:
        archive.writestr(f"{day}_1.csv", text.encode("gb18030"))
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


@pytest.mark.parametrize("refresh_covers_day", [True, False])
def test_archive_retries_valid_cache_missing_required_day(
    tmp_path, monkeypatch, refresh_covers_day
):
    path = tmp_path / "202207.zip"
    code = "MO2208-C-6300"
    cached = archive_bytes([code])
    path.write_bytes(cached)
    fresh = archive_bytes([code], day="20220725") if refresh_covers_day else cached
    calls = []

    def fetch(url, *, timeout):
        calls.append(url)
        return BytesIO(fresh)

    monkeypatch.setattr(archive, "urlopen", fetch)
    _, daily, origin = get_month("202207", tmp_path, "MO", {"2022-07-25"})
    if refresh_covers_day:
        assert daily == {"2022-07-25": {code + ".CFX"}}
        assert "error" not in origin
        assert path.read_bytes() == fresh
        assert len(calls) == 1
    else:
        assert daily == {"2022-07-22": {code + ".CFX"}}
        assert origin["error"] == "ArchiveMissingRequiredDays"
        assert path.read_bytes() == cached
        assert len(calls) == 2


@pytest.mark.parametrize("exchange_has_day", [True, False])
def test_empty_legacy_success_after_listing_is_visible_even_without_archive(exchange_has_day):
    before, listing, following = "2022-07-21", "2022-07-22", "2022-07-25"
    code = "MO2208-C-6300.CFX"
    view = SimpleNamespace(
        coverage=CoverageResult(3, 3, 0, 0, 0, True),
        records=(SimpleNamespace(trade_date=date.fromisoformat(following), contract_code=code),),
    )
    exchange = {before: set(), following: {code}}
    if exchange_has_day:
        exchange[listing] = {code}
    report = reconcile_export(view, "MO", exchange, {before, listing, following})
    assert report["empty_success_days_after_listing"] == [listing]
    assert report["post_listing_days_without_export"] == [listing]
    if exchange_has_day:
        assert report["export_mismatches"][listing]["exchange_only"] == [code]


def test_comparison_distinguishes_missing_contracts_from_value_differences():
    values = dict.fromkeys(FIELDS, Decimal("0"))
    report = compare(
        {"matched": values, "missing": values},
        {"matched": {**values, "close": Decimal("1.2")}, "unexpected": values},
    )
    assert report["missing"] == ["missing"]
    assert report["unexpected"] == ["unexpected"]
    assert report["differences"] == {"close": {"count": 1, "examples": [("matched", "0", "1.2")]}}
