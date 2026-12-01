import json
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from tools.basis_data_check import artifact, compare, query
from tools.basis_data_check.main import main
from tools.basis_data_check.models import (
    CheckError,
    MarketFact,
    Parameters,
    Sample,
    Selection,
    SourceRows,
)
from tools.basis_data_check.result_adapters import annualized_basis_distribution as result_adapter
from tools.basis_data_check.source_adapters import akshare, data_lake

from data_lake import CoverageResult

DAY = date(2024, 9, 27)
NEXT = date(2024, 9, 30)
INDEX = MarketFact("index", "000852.SH", DAY)
FUTURES = MarketFact("futures", "IM2410.CFX", DAY)


@dataclass(frozen=True)
class Window:
    start_date: date = DAY
    end_date: date = NEXT


@dataclass(frozen=True)
class Observation:
    annualized_basis_rate: float
    contract_code: str
    underlying_index_code: str = INDEX.code
    trade_date: date = DAY
    futures_price: float = 100.2
    index_reference_price: float = 101.0
    dte: int = 21
    basis: float = -0.8
    basis_rate: float = -0.0079
    delist_date: date = date(2024, 10, 18)


def case_result(rates):
    observations = tuple(
        Observation(rate, f"IM24{month:02}.CFX") for month, rate in enumerate(rates, 1)
    )
    count = len(observations)
    group = SimpleNamespace(
        id="basis_data_check", effective_window=Window(), original_sample_count=count,
        sample_count=count, lower_excluded_count=0, upper_excluded_count=0,
        sample_references=[
            SimpleNamespace(observation_index=index, selection="retained")
            for index in range(count)
        ],
        status="statistics_failed", kde_density=None,
    )
    return SimpleNamespace(
        combinations=(group,), observations=observations, product="IM", price_type="close",
        rate_unit="decimal_ratio", lower_tail_exclusion_pct=0, upper_tail_exclusion_pct=0,
        execution_date=NEXT,
    )


@pytest.mark.parametrize(("below", "above", "expected"), [
    (-50, None, [-0.50000001, -0.9]),
    (None, 30, [0.30000001, 0.8]),
    (-50, 30, [-0.50000001, 0.30000001, -0.9, 0.8]),
    (None, 90, []),
])
def test_public_result_selection(monkeypatch, below, above, expected):
    def execute(request):
        assert (request.product, request.price_type, request.chart_mode) == ("IM", "close", "kde")
        assert request.lower_tail_exclusion_pct == request.upper_tail_exclusion_pct == 0
        assert len(request.combinations) == 1
        group = request.combinations[0]
        assert (group.start_date, group.end_date, group.min_dte, group.max_dte) == (
            DAY, NEXT, 4, 30,
        )
        return case_result([-0.50000001, -0.5, 0.3, 0.30000001, -0.9, 0.8])

    monkeypatch.setattr(result_adapter.case, "execute", execute)
    selection = result_adapter.select(Parameters(
        start_date=DAY, end_date=NEXT, min_dte=4, max_dte=30,
        below_pct=below, above_pct=above,
    ))
    assert selection.parameters["original_sample_count"] == 6
    assert [row.observation["annualized_basis_rate"] for row in selection.samples] == expected
    assert all(sample.index == INDEX for sample in selection.samples)


@pytest.mark.parametrize(("below", "above"), [
    (None, None), (float("nan"), None), (None, float("inf")), (0, 0), (5, -2), (True, None),
])
def test_invalid_threshold_rejected_before_case(monkeypatch, below, above):
    monkeypatch.setattr(result_adapter.case, "execute", lambda *_: pytest.fail("Case called"))
    with pytest.raises(CheckError):
        result_adapter.select(Parameters(below_pct=below, above_pct=above))


def test_invalid_traceability_aborts(monkeypatch):
    result = case_result([-0.7, -0.8])
    result.combinations[0].sample_references[1].observation_index = 0
    monkeypatch.setattr(result_adapter.case, "execute", lambda _: result)
    with pytest.raises(CheckError, match="invalid sample reference"):
        result_adapter.select(Parameters(below_pct=-50))


def samples():
    one = Sample({"futures_price": 100.2, "index_reference_price": 101.0}, "settle", FUTURES, INDEX)
    return (one, replace(one, futures=replace(FUTURES, code="IM2411.CFX")))


def test_external_request_dedup_duplicate_missing_and_identity(monkeypatch):
    one, two = samples()
    three = replace(
        two, index=replace(INDEX, trade_date=NEXT), futures=replace(two.futures, trade_date=NEXT),
    )
    calls = []

    def cffex(*, date):
        calls.append(("futures", date))
        if date == "20240930":
            raise RuntimeError("sensitive upstream details")
        return pd.DataFrame([
            {"symbol": "IM2410", "variety": "IM", "date": date, "settle": 100.2},
            {"symbol": "IM2411", "variety": "IM", "date": date, "settle": 100.1},
            {"symbol": "IM2411", "variety": "IM", "date": date, "settle": 100.2},
            {"symbol": "IM2412", "variety": "IM", "date": date, "settle": 100.2},
        ])

    def csi(**parameters):
        calls.append(("csi", parameters))
        return pd.DataFrame([
            {"日期": DAY, "指数代码": "000852", "收盘": 101.0},
            {"日期": NEXT, "指数代码": "000905", "收盘": 123.0},
        ])

    api = SimpleNamespace(
        __version__="1.20.70", futures_hist_daily_cffex=cffex, index_hist_csindex=csi,
    )
    monkeypatch.setattr(akshare, "import_module", lambda _: api)
    results = akshare.fetch(query.plan((one, two, three)))

    assert calls == [
        ("futures", "20240927"),
        ("futures", "20240930"),
        ("csi", {"symbol": "000852", "start_date": "20240927", "end_date": "20240930"}),
    ]
    assert results[one.futures].record_issue is None
    assert results[two.futures].record_issue == "duplicate_records"
    assert len(results[two.futures].records) == 2
    assert results[three.futures].record_issue == "source_request_failed:RuntimeError"
    assert results[one.index].records[0]["收盘"] == 101
    assert results[three.index].record_issue == "record_identity_unconfirmed"


def test_external_date_and_contract_must_match_exactly(monkeypatch):
    (one, two) = samples()
    api = SimpleNamespace(
        __version__="1.20.70",
        futures_hist_daily_cffex=lambda **_: pd.DataFrame([
            {"symbol": "IM2410", "variety": "IM", "date": "20240930", "settle": 100.2},
            {"symbol": "IM24111", "variety": "IM", "date": "20240927", "settle": 100.2},
        ]),
        index_hist_csindex=lambda **_: pd.DataFrame(),
    )
    monkeypatch.setattr(akshare, "import_module", lambda _: api)
    rows = akshare.fetch(query.plan((one, two)))
    assert rows[one.futures].record_issue == "record_identity_unconfirmed"
    assert rows[two.futures].record_issue == rows[INDEX].record_issue == "missing_record"


@pytest.mark.parametrize(("code", "symbol"), [
    ("000300.SH", "sh000300"), ("000016.SH", "sh000016"), ("000905.SH", "csi000905"),
])
def test_eastmoney_mapping_and_matching(monkeypatch, code, symbol):
    fact = replace(INDEX, code=code)

    def eastmoney(**parameters):
        assert parameters == {"symbol": symbol, "start_date": "20240927", "end_date": "20240927"}
        return pd.DataFrame([{"date": "2024-09-27", "close": 101}, {"date": "2024-09-30"}])

    api = SimpleNamespace(__version__="1.20.70", index_zh_daily_em=eastmoney)
    monkeypatch.setattr(akshare, "import_module", lambda _: api)
    actual = akshare.fetch(query.MarketQueries({}, {code: (fact,)}))[fact]
    assert actual.record_issue is None
    assert actual.provenance["source"] == "Eastmoney"
    assert len(actual.records) == 1


@dataclass(frozen=True)
class FuturesRow:
    contract_code: str = FUTURES.code
    trade_date: date = DAY
    product_code: str = "IM"
    exchange: str = "CFFEX"
    close: float = 100.1


@dataclass(frozen=True)
class IndexRow:
    index_code: str = INDEX.code
    trade_date: date = DAY
    close: float = 101.0


def test_data_lake_public_export_uses_valid_partial_facts(monkeypatch):
    one, two = samples()
    two = replace(two, index=replace(INDEX, trade_date=NEXT), futures=replace(
        two.futures, trade_date=NEXT,
    ))
    futures_calls, index_calls = [], []

    def futures(request):
        futures_calls.append(request)
        return SimpleNamespace(
            dataset="tushare_equity_index_futures", view="futures_daily", export_schema_version=2,
            scope=SimpleNamespace(product_codes=("IM",)), window=Window(),
            coverage=CoverageResult(2, 1, 1, 0, 0, False),
            records=(FuturesRow(), FuturesRow(contract_code="IM2409.CFX")),
        )

    def indices(request):
        index_calls.append(request)
        return SimpleNamespace(
            dataset="tushare_index_daily", view="index_daily", export_schema_version=1,
            scope=SimpleNamespace(index_codes=(INDEX.code,)), window=Window(),
            coverage=CoverageResult(2, 1, 1, 0, 0, False),
            records=(IndexRow(),),
        )

    monkeypatch.setattr(data_lake.futures_daily, "create_service",
                        lambda: SimpleNamespace(export=futures))
    monkeypatch.setattr(data_lake.index_daily, "create_service",
                        lambda: SimpleNamespace(export=indices))
    result = data_lake.fetch(query.plan((one, two)), "IM")
    assert futures_calls == [data_lake.futures_daily.FuturesDailyRange(("IM",), DAY, NEXT)]
    assert index_calls == [data_lake.index_daily.IndexDailyRange((INDEX.code,), DAY, NEXT)]
    assert result[one.futures].records[0]["close"] == 100.1
    assert result[one.index].records[0]["trade_date"] == DAY
    assert result[two.futures].record_issue == result[two.index].record_issue == "missing_record"
    assert result[two.index].provenance["coverage"]["missing_units"] == 1


def evidence(queries):
    return {
        **{fact: SourceRows({}, ({
            "open": 100, "high": 101, "low": 99, "close": 100, "settle": 100.2,
        },)) for fact in queries.futures},
        **{fact: SourceRows({}, ({
            "open": 100, "high": 101, "low": 99, "close": 101,
        },)) for fact in queries.indices},
    }


def test_full_fields_associations_status_priority_and_shared_facts():
    one, two = samples()
    selected = (one, two)
    original = evidence(query.plan(selected))
    external = dict(original)
    external[INDEX] = SourceRows({"price_fields": akshare.CSI_FIELDS}, ({
        "开盘": "100.00", "最高": 101, "最低": 99, "收盘": 101.0,
    },))
    assert compare.compare(selected, original, external)["summary"]["status_counts"]["MATCH"] == 2

    external[INDEX].records[0]["开盘"] = float("nan")
    external[one.futures] = SourceRows({}, ({**original[one.futures].records[0], "open": 100.01},))
    checked = compare.compare(selected, original, external)
    assert checked["summary"] == {
        "selected_sample_count": 2, "status_counts": {"MATCH": 0, "MISMATCH": 1, "UNVERIFIED": 1},
    }
    assert len(checked["market_facts"]) == 3
    futures, _, index = checked["market_facts"]
    assert set(futures["fields"]) == {"open", "high", "low", "close", "settle"}
    assert set(index["fields"]) == {"open", "high", "low", "close"}
    assert futures["fields"]["open"]["difference_right_minus_left"] == "0.01"
    assert index["fields"]["open"]["right_issue"] == "nonfinite_price"
    for found in checked["samples"]:
        assert found["association_checks"]["futures"]["field"] == "settle"
        assert found["association_checks"]["index"]["field"] == "close"

    changed = replace(two, observation={**two.observation, "futures_price": 99.2})
    checked = compare.compare((changed,), original, external)
    assert checked["samples"][0]["association_checks"]["futures"]["status"] == "MISMATCH"
    assert checked["samples"][0]["status"] == "MISMATCH"


def test_latest_only_pipeline_outcomes(tmp_path, monkeypatch, capsys):
    path = tmp_path / "latest.json"
    monkeypatch.setattr(
        result_adapter.case, "execute", lambda _: case_result([-0.7, -0.2]),
    )

    def original(queries, _):
        rows = evidence(queries)
        for fact in queries.futures:
            rows[fact].records[0]["close"] = 100.2
        return rows

    monkeypatch.setattr(data_lake, "fetch", original)
    for status in ("MATCH", "MISMATCH", "UNVERIFIED"):
        def external(queries, status=status):
            rows = original(queries, "IM")
            for fact in queries.futures:
                if status == "MISMATCH":
                    rows[fact].records[0]["high"] = Decimal("102.10")
                if status == "UNVERIFIED":
                    rows[fact].records[0]["settle"] = float("inf")
            return rows

        monkeypatch.setattr(akshare, "fetch", external)
        assert main(["--below-pct=-50"], path=path) == 0
        summary = json.loads(capsys.readouterr().out)
        payload = json.loads(path.read_text())
        assert len(payload["selected_samples"]) == len(payload["comparison"]["samples"]) == 1
        assert summary["status_counts"][status] == 1
        assert sum(summary["status_counts"].values()) == summary["selected_sample_count"] == 1
        assert list(tmp_path.iterdir()) == [path]
        assert not {"token", "run_id", "agent_session", "gpt_request"} & payload.keys()
        if status == "MISMATCH":
            assert payload["external_data"][0]["records"][0]["high"] == "102.10"
        if status == "UNVERIFIED":
            assert payload["external_data"][0]["records"][0]["settle"] == "inf"

    assert main(["--above-pct=90"], path=path) == 0
    payload = json.loads(path.read_text())
    assert payload["selected_samples"] == payload["external_data"] == payload["original_data"] == []
    old = path.read_bytes()
    capsys.readouterr()

    def case_failure(_):
        raise result_adapter.case.AnnualizedBasisDistributionError(
            "resource_limit_exceeded", "Reduce the window.",
        )

    monkeypatch.setattr(result_adapter.case, "execute", case_failure)
    assert main(["--below-pct=-50"], path=path) == 1
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "resource_limit_exceeded"
    assert failure["stage"] == "case_selection"
    assert "prior complete execution" in failure["artifact_note"]
    assert path.read_bytes() == old

    monkeypatch.setattr(result_adapter.case, "execute", lambda _: case_result([-0.7]))

    def interrupt(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(akshare, "fetch", interrupt)
    assert main(["--below-pct=-50"], path=path) == 130
    assert path.read_bytes() == old


def test_failed_replace_preserves_latest_and_cleans_temporary(tmp_path, monkeypatch):
    path = tmp_path / "latest.json"
    path.write_text("previous")

    def fail(_, __):
        raise OSError("replace failed")

    monkeypatch.setattr(type(path), "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        artifact.replace_latest({"fresh": True}, path)
    assert path.read_text() == "previous"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(("raw", "serialized", "issue"), [
    (float("nan"), "nan", "nonfinite_price"),
    (float("inf"), "inf", "nonfinite_price"),
    (np.float32("-inf"), "-inf", "nonfinite_price"),
    (pd.NA, "<NA>", "missing_price"),
    (pd.NaT, "NaT", "missing_price"),
    (np.datetime64("NaT", "ns"), "NaT", "missing_price"),
    (np.float32(100.2), "100.2", None),
    (np.int64(100), 100, None),
    (np.bool_(True), True, "invalid_price"),
])
def test_pandas_scalar_evidence_reaches_strict_artifact(tmp_path, raw, serialized, issue):
    selected = samples()[:1]
    original = evidence(query.plan(selected))
    expected = 100.2 if isinstance(raw, np.float32) and issue is None else 100
    original[FUTURES].records[0]["open"] = expected
    external = dict(original)
    external[FUTURES] = SourceRows({}, ({
        **original[FUTURES].records[0],
        "open": raw,
        "observed_at": pd.Timestamp("2024-09-27 15:00:00"),
        "elapsed": pd.Timedelta(seconds=1),
    },))
    comparison = compare.compare(selected, original, external)
    path = tmp_path / "latest.json"
    artifact.replace_latest(
        artifact.build(Selection("IM", {}, selected), original, external, comparison), path,
    )

    def reject_non_json(token):
        pytest.fail(f"Unexpected JSON constant: {token}")

    payload = json.loads(path.read_text(), parse_constant=reject_non_json)
    record = payload["external_data"][0]["records"][0]
    assert record["open"] == serialized
    assert record["observed_at"] == "2024-09-27T15:00:00"
    assert record["elapsed"] == "P0DT0H0M1S"
    field = payload["comparison"]["market_facts"][0]["fields"]["open"]
    assert field["right_raw"] == serialized
    assert field["right_issue"] == issue
    assert field["status"] == payload["comparison"]["samples"][0]["status"] == (
        "MATCH" if issue is None else "UNVERIFIED"
    )


def test_artifact_rejects_inconsistent_status_counts():
    selected = samples()
    selection = Selection("IM", {}, selected)
    rows = evidence(query.plan(selected))
    report = compare.compare(selected, rows, rows)
    report["summary"]["status_counts"]["MATCH"] -= 1
    with pytest.raises(CheckError, match="counts do not reconcile"):
        artifact.build(selection, rows, rows, report)
