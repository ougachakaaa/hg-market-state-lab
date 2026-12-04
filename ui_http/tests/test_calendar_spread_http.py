"""Composed HTTP acceptance: real Auth, synthetic public Snapshot query inputs only."""

import asyncio
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from data_snapshot.products import futures_calendar_spread as daily_product
from http_support.auth import ORIGIN, authenticated_client
from ui_http.app import create_app
from ui_http.products.futures_calendar_spread import transport
from ui_http.products.futures_calendar_spread.endpoint import (
    get_daily_execution,
    get_daily_price_query,
    get_daily_query,
    get_history_execution,
    get_history_query,
)
from ui_http.products.futures_calendar_spread.schemas import BasisHistoryResponse, DailyResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_snapshot" / "tests"))
from calendar_spread_fixtures import AFTER, DAY, Services  # noqa: E402
from test_calendar_spread_history import HistoryExports, distinct_prices  # noqa: E402

DAILY = "/data/futures-calendar-spread"
EXECUTION = DAILY + "/query"
HISTORY = DAILY + "/history"
PRICE_DAILY = DAILY + "/daily"
HISTORY_EXECUTION = HISTORY + "/query"
HISTORY_BODY = {
    "product_code": "IM", "price_basis": "settle", "start_date": DAY.isoformat(),
    "end_date": AFTER.isoformat(),
}
DAILY_BODY = {"product_code": "IM", "trade_date": DAY.isoformat()}
QUERY = "?product_code=IM&trade_date=" + DAY.isoformat()


def request_path(client, path):
    if path == DAILY:
        return client.get(DAILY + QUERY)
    return client.post(path, json=DAILY_BODY)


def daily(services):
    return daily_product.query_daily_spreads(
        services.product,
        services.end,
        calendar_service=services,
        futures_service=services,
    )


@pytest.fixture
def product():
    app = create_app()
    dq = Mock(side_effect=lambda code, day: daily(Services(day, day, code)))
    app.dependency_overrides[get_daily_query] = lambda: dq
    app.dependency_overrides[get_daily_execution] = lambda: dq
    return app, authenticated_client(app), dq


def error(response, status, kind, param=None):
    assert response.status_code == status, response.text
    assert response.json()["error"]["kind"] == kind
    assert response.json()["error"]["param"] == param
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers
    assert all(x not in response.text for x in ("/private", "secret", "Traceback", "sqlite"))


@pytest.mark.parametrize("empty", [False, True])
def test_history_http_projects_public_result(product, empty):
    app, client, _ = product
    exports = HistoryExports()
    if empty:
        exports.futures_rows = ()
    result = exports.history()
    query = Mock(return_value=result)
    app.dependency_overrides[get_history_query] = lambda: query
    response = client.get(HISTORY, params={"product_code": "IM"})
    query.assert_called_once_with("IM", price_basis="close")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == BasisHistoryResponse.model_validate(result).model_dump(mode="json")
    assert response.json()["coverage_status"] == "partial"
    assert bool(response.json()["series"]) != empty


@pytest.mark.parametrize(("query", "param"), [
    ("", "product_code"),
    ("?product_code=im", "product_code"),
    ("?product_code=IM&product_code=IM", "product_code"),
    ("?product_code=IM&trade_date=2024-10-18", None),
    ("?product_code=IM&unknown=1", None),
])
def test_history_http_parameters_and_auth(product, query, param):
    app, client, _ = product
    operation = Mock()
    app.dependency_overrides[get_history_query] = lambda: operation
    assert TestClient(app).get(HISTORY + query).status_code == 401
    error(client.get(HISTORY + query), 400, "invalid_request", param)
    error(client.request("GET", HISTORY + "?product_code=IM", content="{}"), 400, "invalid_request")
    operation.assert_not_called()


def test_history_http_errors_and_response_limit(product, monkeypatch):
    app, client, _ = product
    query = Mock(side_effect=daily_product.CalendarSpreadQueryError(
        "input_contract_error", "history", "index", "secret sqlite",
        reason_code="malformed_export",
    ))
    app.dependency_overrides[get_history_query] = lambda: query
    path = HISTORY + "?product_code=IM"
    response = client.get(path)
    error(response, 502, "input_contract_error")
    assert response.json()["error"]["reason_code"] == "malformed_export"
    query.side_effect = None
    result = HistoryExports().history()
    query.return_value = replace(result, selectable_trade_dates=())
    error(client.get(path), 500, "internal_error")
    query.return_value = replace(result, underlying_index_code="000300.SH")
    error(client.get(path), 500, "internal_error")
    query.return_value = result
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 100)
    error(client.get(path), 413, "response_too_large")


def test_history_shares_daily_worker_capacity(product):
    app, client, daily_query = product
    entered = threading.Barrier(3)
    release = threading.Event()
    result = HistoryExports().history()

    def history_query(_code, *, price_basis):
        assert price_basis == "close"
        entered.wait(timeout=5)
        assert release.wait(timeout=5)
        return result

    app.dependency_overrides[get_history_query] = lambda: history_query
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(client.get, HISTORY + "?product_code=IM") for _ in range(2)]
        try:
            entered.wait(timeout=5)
            error(client.get(DAILY + QUERY), 503, "transport_busy")
            error(client.get(PRICE_DAILY + QUERY + "&price_basis=close"), 503, "transport_busy")
            daily_query.assert_not_called()
        finally:
            release.set()
        assert [future.result(timeout=5).status_code for future in pending] == [200, 200]
    assert client.get(DAILY + QUERY).status_code == 200


def test_daily_six_pairs_metrics_identity_zero_and_cookie(product):
    _, client, query = product
    response = client.get(DAILY + QUERY)
    assert response.status_code == 200, response.text
    result = DailyResponse.model_validate_json(response.content)
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" in response.headers
    query.assert_called_once_with("IM", DAY)
    assert len(result.day.observations) == 6
    assert result.accounting.valid_count == 6
    first = result.day.observations[0]
    assert (first.near_slot, first.far_slot) == ("M0", "M1")
    assert first.near.contract_code == "IM2410.CFX"
    assert first.far.contract_code == "IM2411.CFX"
    assert first.near.delist_date == DAY
    assert first.near.close == 110 and first.far.close == 100
    metrics = first.metrics
    assert metrics.signed_spread.value == 10
    assert metrics.signed_spread.unit == "index_points"
    assert metrics.annualized_point_spread.unit == "index_points_per_365_natural_days"
    assert metrics.annualized_spread_ratio.unit == "decimal_ratio"
    assert result.day.observations[2].metrics.signed_spread.value == 0
    assert first.delta_days == 31 and first.near_dte_days == 0
    assert first.expiry_stage == "0_7"
    assert result.request.trade_date == DAY
    assert result.source_context.limitations
    assert not any(
        word in response.text
        for word in (
            "source_evidence",
            "futures_export",
            "source_export_ref",
            "observation_set",
            "resolution",
        )
    )


@pytest.mark.parametrize("mode", ["closed", "empty", "excluded"])
def test_daily_availability_is_200(product, mode):
    _, client, query = product
    day = date(2024, 10, 19) if mode == "closed" else DAY
    services = Services(day, day)
    if mode == "empty":
        services.set_rows(())
    if mode == "excluded":
        services.set_rows(
            replace(row, close=0.0) if row.delivery_month == "202410" else row
            for row in services.futures.records
        )
    result = daily(services)
    query.side_effect = None
    query.return_value = result
    response = client.get(DAILY + "?product_code=IM&trade_date=" + day.isoformat())
    assert response.status_code == 200, response.text
    payload = response.json()
    if mode == "closed":
        assert payload["day"] == {
            "trade_date": day.isoformat(),
            "status": "closed",
            "reason": "non_trading_day",
            "observations": [],
        }
    else:
        assert len(payload["day"]["observations"]) == 6
        row = payload["day"]["observations"][0]
        assert row["metrics"] is None
        assert row["outcome"] == ("excluded" if mode == "excluded" else "not_applicable")
        if mode == "excluded":
            assert row["near"]["close"] == 0
        else:
            assert row["near"] is None


@pytest.mark.parametrize(
    "query,param",
    [
        ("", "product_code"),
        ("?product_code=IM", "trade_date"),
        ("?trade_date=2024-10-18", "product_code"),
        ("?product_code=im&trade_date=2024-10-18", "product_code"),
        ("?product_code=IM&trade_date=20241018", "trade_date"),
        ("?product_code=IM&trade_date=2024-10-18T00:00:00", "trade_date"),
        ("?product_code=IM&trade_date=2024-2-3", "trade_date"),
        ("?product_code=IM&trade_date=2024-02-30", "trade_date"),
        (QUERY + "&bad=1", None),
        (QUERY + "&product_code=IF", "product_code"),
        (QUERY + "&trade_date=2024-10-18", "trade_date"),
    ],
)
def test_daily_closed_query_parsing(product, query, param):
    _, client, dq = product
    error(client.get(DAILY + query), 400, "invalid_request", param)
    dq.assert_not_called()


def test_get_body_and_chunked_request_bounds(product):
    _, client, dq = product
    error(client.request("GET", DAILY + QUERY, content=b"{}"), 400, "invalid_request")
    error(
        client.post(
            EXECUTION,
            content=iter([b" " * 8192] * 3),
            headers={"Content-Type": "application/json"},
        ),
        413,
        "request_too_large",
    )
    dq.assert_not_called()


@pytest.mark.parametrize(
    "raw,param",
    [
        (b"{", None),
        (b"[]", None),
        (b"null", None),
        (b'{"product_code":"IM","product_code":"IF"}', "product_code"),
        (b'{"extra": {"x":1,"x":2}}', None),
    ],
)
def test_daily_execution_duplicate_and_malformed_json(product, raw, param):
    _, client, dq = product
    error(
        client.post(EXECUTION, content=raw, headers={"Content-Type": "application/json"}),
        400,
        "invalid_request",
        param,
    )

    dq.assert_not_called()


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/problem+json"},
        {"Content-Type": "application/json; charset=latin1"},
        {"Content-Type": "application/json; charset=utf-8; charset=utf-8"},
        {"Content-Type": "application/json", "Content-Encoding": "gzip"},
    ],
)
def test_daily_execution_media_type(product, headers):
    _, client, dq = product
    response = client.post(EXECUTION, content=json.dumps(DAILY_BODY), headers=headers)
    error(response, 400, "invalid_request")
    dq.assert_not_called()


@pytest.mark.parametrize("query", ["?bad=1", "?metric=x&metric=y", "?product_code=IM"])
def test_daily_execution_rejects_all_query_parameters(product, query):
    _, client, dq = product
    error(
        client.post(EXECUTION + query, json=DAILY_BODY),
        400, "invalid_request",
    )

    dq.assert_not_called()


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
@pytest.mark.parametrize(
    "category,status",
    [
        ("invalid_request", 400),
        ("incomplete_inputs", 409),
        ("upstream_unavailable", 503),
        ("input_contract_error", 502),
        ("slot_resolution_error", 422),
        ("calculation_failure", 422),
        ("statistical_failure", 422),
    ],
)
def test_classified_errors_safe_and_no_renewal(product, path, category, status):
    _, client, query = product
    query.side_effect = daily_product.CalendarSpreadQueryError(
        category,
        "/private/db.sqlite",
        "secret",
        "/private/provider secret traceback",
    )
    response = request_path(client, path)
    error(response, status, category)
    assert "reason_code" not in response.json()["error"]


def test_auth_precedes_parsing_dependencies_and_same_origin(product):
    app, client, dq = product
    deps = Mock(side_effect=AssertionError("Anonymous dependency"))
    app.dependency_overrides[get_daily_query] = deps
    app.dependency_overrides[get_daily_execution] = deps
    anonymous = TestClient(app, base_url=ORIGIN)
    error(anonymous.request("GET", DAILY + "?bad=1", content=b"{"), 401, "authentication_required")
    error(anonymous.post(EXECUTION, content=b"{"), 401, "authentication_required")
    error(
        client.post(EXECUTION, json=DAILY_BODY, headers={"Origin": "https://evil"}),
        403, "origin_forbidden",
    )
    deps.assert_not_called()
    dq.assert_not_called()


def test_typed_composed_openapi_business_422_and_other_operations(product):
    app, client, _ = product
    response = client.get("/openapi.json")
    assert response.status_code == 200
    doc = response.json()
    for path, method, op, schema in (
        (DAILY, "get", "query_futures_calendar_spread", "DailyResponse"),
        (EXECUTION, "post", "execute_futures_calendar_spread", "DailyResponse"),
        (PRICE_DAILY, "get", "query_futures_calendar_spread_daily_by_price", "DailyPriceResponse"),
    ):
        operation = doc["paths"][path][method]
        assert operation["operationId"] == op
        assert operation["security"] == [{"CookieSession": []}]
        assert set(map(str, [200, 400, 401, 403, 409, 413, 422, 500, 502, 503])) <= set(
            operation["responses"]
        )
        assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/" + schema,
        }
        assert (
            "ErrorResponse"
            in operation["responses"]["422"]["content"]["application/json"]["schema"]["$ref"]
        )
    params = doc["paths"][DAILY]["get"]["parameters"]
    assert {p["name"] for p in params} == {"product_code", "trade_date"}
    assert all(p["required"] for p in params)
    business_422 = {
        (path, method): operation["responses"]["422"]["content"]["application/json"]["schema"]
        for path, methods in doc["paths"].items()
        for method, operation in methods.items()
        if "422" in operation["responses"]
    }
    assert business_422 == {
        (DAILY, "get"): {"$ref": "#/components/schemas/DailyErrorResponse"},
        (EXECUTION, "post"): {"$ref": "#/components/schemas/DailyErrorResponse"},
        (PRICE_DAILY, "get"): {"$ref": "#/components/schemas/DailyErrorResponse"},
        ("/research/v2/futures-basis/annualized-basis-distribution", "post"): {
            "$ref": "#/components/schemas/AnnualizedBasisDistributionErrorResponse",
        },
    }
    assert "HTTPValidationError" not in doc["components"]["schemas"]
    assert doc["components"]["securitySchemes"]["CookieSession"]["in"] == "cookie"


def test_limits_and_no_partial_200(product, monkeypatch):
    _, client, dq = product
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 100)
    error(client.get(DAILY + QUERY), 413, "response_too_large")
    assert dq.call_count == 1


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
@pytest.mark.parametrize("nonfinite", [float("nan"), float("inf"), float("-inf")])
def test_unexpected_and_nonfinite_projection_is_atomic(product, path, nonfinite):
    _, client, query = product
    query.side_effect = RuntimeError("/private/db.sqlite secret")

    def request():
        return request_path(client, path)

    error(request(), 500, "internal_error")
    query.side_effect = None
    services = Services()
    original = daily(services)
    day = original.day
    observation = day.observations[0]
    metrics = replace(
        observation.metrics,
        signed_spread=replace(observation.metrics.signed_spread, value=nonfinite),
    )
    broken_day = replace(
        day, observations=(replace(observation, metrics=metrics), *day.observations[1:])
    )
    query.return_value = replace(
        original,
        observation_set=replace(
            original.observation_set,
            days=(*original.observation_set.days[:-1], broken_day),
        ),
    )
    error(request(), 500, "internal_error")


def test_workers_hold_capacity_through_serialization_and_free_after_failure(product):
    app, client, dq = product
    entered = threading.Barrier(3)
    release = threading.Event()
    thread_ids = []
    business = daily(Services())

    @app.get("/test-event-loop")
    async def event_loop():
        return {"thread": threading.get_ident()}

    def slow(*args, **kwargs):
        thread_ids.append(threading.get_ident())
        # There must be no running event loop in the business worker.
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        entered.wait(timeout=10)
        assert release.wait(timeout=10)
        return business

    dq.side_effect = slow
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(client.post, EXECUTION, json=DAILY_BODY) for _ in range(2)]
        try:
            entered.wait(timeout=10)
            error(client.post(EXECUTION, json=DAILY_BODY), 503, "transport_busy")
            # Another application shares the same capacity.
            other = create_app()
            other.dependency_overrides[get_daily_execution] = lambda: dq
            second_client = TestClient(other, base_url=ORIGIN, headers={"Origin": ORIGIN})
            second_client.cookies.update(client.cookies)
            error(second_client.post(EXECUTION, json=DAILY_BODY), 503, "transport_busy")
            assert client.get("/test-event-loop").json()["thread"] not in thread_ids
        finally:
            release.set()
        assert all(p.result(timeout=10).status_code == 200 for p in pending)
    dq.side_effect = RuntimeError("private")
    error(client.post(EXECUTION, json=DAILY_BODY), 500, "internal_error")
    dq.side_effect = None
    dq.return_value = business
    assert client.post(EXECUTION, json=DAILY_BODY).status_code == 200


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
def test_lossless_finite_projection_and_only_auth_storage(product, path, tmp_path):
    app, client, query = product
    assert get_daily_query() is daily_product.query_daily_spreads
    assert get_daily_execution() is daily_product.execute_daily_spreads
    business = daily(Services())
    original_day = business.day
    original = original_day.observations[0]
    values = (-0.0, 1.2345678901234567, 1.7976931348623157e308)
    metrics = replace(
        original.metrics,
        signed_spread=replace(original.metrics.signed_spread, value=values[0]),
        annualized_point_spread=replace(original.metrics.annualized_point_spread, value=values[1]),
        annualized_spread_ratio=replace(original.metrics.annualized_spread_ratio, value=values[2]),
    )
    day = replace(
        original_day,
        observations=(replace(original, metrics=metrics), *original_day.observations[1:]),
    )
    business = replace(
        business,
        observation_set=replace(
            business.observation_set,
            days=(*business.observation_set.days[:-1], day),
        ),
    )
    query.side_effect = None
    query.return_value = business
    # DI returns a completed public Result: no service construction, acquisition,
    # observation construction or numerical call is necessary in the adapter.
    from market_statistics import api

    with pytest.MonkeyPatch.context() as patch:

        def forbidden(*args, **kwargs):
            pytest.fail("HTTP attempted business computation or source access")

        patch.setattr(daily_product.queries, "prepare_inputs", forbidden)
        patch.setattr(daily_product.queries, "construct_spread_days", forbidden)
        patch.setattr(api, "compute", forbidden)
        response = request_path(client, path)
    assert response.status_code == 200, response.text
    result_day = response.json()["day"]
    projected = result_day["observations"][0]["metrics"]
    actual = tuple(
        projected[name]["value"]
        for name in (
            "signed_spread",
            "annualized_point_spread",
            "annualized_spread_ratio",
        )
    )
    assert actual == values
    assert "-0.0" in response.text
    # Conftest configures isolated Auth and Backtesting roots under tmp_path.
    # These read-only requests create only the actual Auth DB, no Run/persistence.
    assert {p.name for p in tmp_path.iterdir()} == {"http-auth.sqlite3"}


def test_capacity_includes_projection_encoding(product, monkeypatch):
    _, client, dq = product
    entered = threading.Event()
    release = threading.Event()
    original_dump = DailyResponse.model_dump
    monkeypatch.setattr(transport, "_CAPACITY", threading.BoundedSemaphore(1))

    def slow_dump(self, *args, **kwargs):
        entered.set()
        assert release.wait(timeout=10)
        return original_dump(self, *args, **kwargs)

    monkeypatch.setattr(DailyResponse, "model_dump", slow_dump)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.get, DAILY + QUERY)
        try:
            assert entered.wait(timeout=10)
            error(client.get(DAILY + QUERY), 503, "transport_busy")
            assert dq.call_count == 1
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
def test_incomplete_business_projection_cannot_return_200(product, path):
    _, client, query = product
    business = daily(Services())
    day = business.day
    broken = replace(
        business,
        observation_set=replace(
            business.observation_set,
            days=(
                *business.observation_set.days[:-1],
                replace(day, observations=day.observations[:-1]),
            ),
        ),
    )
    query.side_effect = None
    query.return_value = broken
    response = request_path(client, path)
    error(response, 500, "internal_error")


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
@pytest.mark.parametrize("reason,kind,status", [
    ("cache_incomplete", "incomplete_inputs", 409),
    ("final_export_incomplete", "incomplete_inputs", 409),
    ("credential_missing", "upstream_unavailable", 503),
    ("cache_incompatible", "upstream_unavailable", 503),
    ("operation_unavailable", "upstream_unavailable", 503),
    ("malformed_export", "input_contract_error", 502),
    ("malformed_ensure_result", "input_contract_error", 502),
    ("upstream_request_rejected", "input_contract_error", 502),
])
def test_reason_projection(product, path, reason, kind, status):
    _, client, query = product
    query.side_effect = daily_product.CalendarSpreadQueryError(
        kind, "input_preparation", "secret", "/private/db.sqlite secret", reason_code=reason,
    )
    response = request_path(client, path)
    error(response, status, kind)
    assert response.json()["error"]["reason_code"] == reason
    assert response.json()["error"]["detail"] != "/private/db.sqlite secret"


@pytest.mark.parametrize("kind,reason", [
    ("incomplete_inputs", "credential_missing"), ("upstream_unavailable", "unknown"),
    ("transport_busy", None), ("unknown", None), ("invalid_request", "malformed_export"),
])
def test_unknown_failure_contract_is_internal(product, kind, reason):
    _, client, dq = product
    dq.side_effect = daily_product.CalendarSpreadQueryError(
        kind, "secret", "secret", "/private/db.sqlite secret", reason_code=reason,
    )
    response = client.post(EXECUTION, json=DAILY_BODY)
    error(response, 500, "internal_error")
    assert "reason_code" not in response.json()["error"]


@pytest.mark.parametrize("body", [
    {}, {"product_code": "IM"}, DAILY_BODY | {"extra": 1},
    DAILY_BODY | {"product_code": True}, DAILY_BODY | {"product_code": "im"},
    DAILY_BODY | {"trade_date": None}, DAILY_BODY | {"trade_date": 20241018},
    DAILY_BODY | {"trade_date": "20241018"}, DAILY_BODY | {"trade_date": "2024-02-30"},
    DAILY_BODY | {"trade_date": "2024-10-18T00:00:00"},
])
def test_daily_execution_strict_body(product, body):
    _, client, dq = product
    response = client.post(EXECUTION, json=body)
    assert response.status_code == 400
    dq.assert_not_called()


def test_daily_read_and_execution_dependencies_are_independent(product):
    app, client, dq = product
    result = daily_product.execute_daily_spreads(
        "IM", DAY, calendar_service=Services(), futures_service=Services(),
    )
    execution = Mock(return_value=result)
    app.dependency_overrides[get_daily_execution] = lambda: execution
    response = client.post(EXECUTION, json=DAILY_BODY)
    assert response.status_code == 200, response.text
    assert response.json() == DailyResponse.model_validate(result).model_dump(mode="json")
    assert response.json()["request"]["operation"] == "query_daily_spreads"
    execution.assert_called_once_with("IM", DAY)
    dq.assert_not_called()
    assert client.get(DAILY + QUERY).status_code == 200
    dq.assert_called_once_with("IM", DAY)


@pytest.mark.parametrize("route", [EXECUTION, HISTORY, HISTORY_EXECUTION])
def test_cancelled_requests_hold_shared_capacity(product, route):
    import httpx

    app, client, dq = product
    entered = threading.Barrier(3)
    release = threading.Event()
    completed = threading.Event()
    business = daily(Services())
    count = 0
    lock = threading.Lock()

    def slow(*args, **kwargs):
        nonlocal count
        entered.wait(timeout=10)
        assert release.wait(timeout=10)
        with lock:
            count += 1
            if count == 2:
                completed.set()
        return history_result if len(args) == 1 else business

    dq.side_effect = slow
    history_result = HistoryExports().history()
    app.dependency_overrides[get_history_query] = lambda: slow
    app.dependency_overrides[get_history_execution] = lambda: slow

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
            headers={"Origin": ORIGIN}, cookies=client.cookies,
        ) as caller:
            data = HISTORY_BODY if route == HISTORY_EXECUTION else DAILY_BODY
            other = (
                caller.get(HISTORY + "?product_code=IM") if route == HISTORY
                else caller.post(route, json=data)
            )
            tasks = [asyncio.create_task(caller.get(DAILY + QUERY)), asyncio.create_task(other)]
            try:
                await asyncio.to_thread(entered.wait, 10)
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                error(await caller.get(DAILY + QUERY), 503, "transport_busy")
                error(await caller.post(EXECUTION, json=DAILY_BODY), 503, "transport_busy")

            finally:
                release.set()
                assert await asyncio.to_thread(completed.wait, 10)
            # Capacity includes projection/encoding after the fake business call returns.
            for _ in range(1000):
                if transport._CAPACITY._value == 2:
                    break
                await asyncio.sleep(0.01)
            assert transport._CAPACITY._value == 2
            dq.side_effect = None
            dq.return_value = business
            assert (await caller.get(DAILY + QUERY)).status_code == 200

    asyncio.run(scenario())


def test_daily_execution_streamed_body_and_response_bounds(product, monkeypatch):
    _, client, dq = product
    error(client.post(
        EXECUTION, content=iter([b" " * 8192] * 3),
        headers={"Content-Type": "application/json"},
    ), 413, "request_too_large")
    dq.assert_not_called()
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 100)
    error(client.post(EXECUTION, json=DAILY_BODY), 413, "response_too_large")
    dq.assert_called_once_with("IM", DAY)


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
@pytest.mark.parametrize("availability,reason,category,close", [
    ("available", None, None, 0.0),
    ("not_applicable", "non_trading_day", None, None),
    ("unavailable", "cache_incomplete", None, None),
    ("error", "final_export_incomplete", "incomplete_inputs", None),
    ("error", "credential_missing", "upstream_unavailable", None),
    ("error", "cache_incompatible", "upstream_unavailable", None),
    ("error", "operation_unavailable", "upstream_unavailable", None),
    ("error", "malformed_export", "input_contract_error", None),
    ("error", "malformed_ensure_result", "input_contract_error", None),
    ("error", "upstream_request_rejected", "input_contract_error", None),
])
def test_daily_reference_projection_all_states(
    product, path, availability, reason, category, close,
):
    _, client, query = product
    original = daily(Services())
    reference = daily_product.DailyUnderlyingIndexReference(
        "000852.SH", DAY, close, availability, reason, category,
    )
    query.side_effect = None
    from data_snapshot.products.futures_calendar_spread.daily_spot import (
        construct_daily_spot_comparisons,
    )

    query.return_value = replace(original, underlying_index=reference,
        futures_spot_comparisons=construct_daily_spot_comparisons(
            original.day, original.prepared_inputs, reference, original.underlying_index_evidence))
    response = request_path(client, path)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["underlying_index"] == {
        "index_code": "000852.SH", "trade_date": DAY.isoformat(), "close": close,
        "availability": availability, "reason_code": reason, "failure_category": category,
    }
    assert len(payload["day"]["observations"]) == 6
    assert payload["day"] == DailyResponse.model_validate(original).model_dump(mode="json")["day"]
    assert not any(
        word in response.text for word in ('"attempts":', '"ensure_result":', '"exception":')
    )


def test_daily_reference_optional_but_non_null_and_complete():
    from pydantic import ValidationError

    payload = DailyResponse.model_validate(daily(Services())).model_dump(mode="json")
    reference = payload.pop("underlying_index")
    payload.pop("futures_spot_comparisons")
    legacy = DailyResponse.model_validate_json(json.dumps(payload))
    assert "underlying_index" not in legacy.model_dump()
    assert "underlying_index" not in json.loads(legacy.model_dump_json())
    DailyResponse.model_validate_json(json.dumps({**payload, "underlying_index": reference}))
    for bad in (None, {}, {"index_code": "000852.SH"}):
        with pytest.raises(ValidationError):
            DailyResponse.model_validate_json(json.dumps({**payload, "underlying_index": bad}))
    for field in reference:
        incomplete = {k: v for k, v in reference.items() if k != field}
        with pytest.raises(ValidationError):
            DailyResponse.model_validate_json(
                json.dumps({**payload, "underlying_index": incomplete})
            )


@pytest.mark.parametrize("field,value", [
    ("index_code", "000300.SH"), ("trade_date", AFTER.isoformat()),
    ("availability", "missing"), ("reason_code", "cache_incomplete"),
    ("failure_category", "upstream_unavailable"), ("close", 0.0), ("extra", "forbidden"),
])
def test_daily_reference_rejects_bad_association_and_states(field, value):
    from pydantic import ValidationError

    result = daily(Services())  # proven SSE closure requires null Close
    payload = DailyResponse.model_validate(result).model_dump(mode="json")
    payload["underlying_index"][field] = value
    with pytest.raises(ValidationError):
        DailyResponse.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
@pytest.mark.parametrize("defect", ["null", "missing", "wrong_identity", "wrong_date"])
def test_online_reference_defects_cannot_be_200(product, path, defect):
    from types import SimpleNamespace

    _, client, query = product
    result = daily(Services())
    if defect == "null":
        result = replace(result, underlying_index=None)
    elif defect == "missing":
        result = SimpleNamespace(**{key: getattr(result, key) for key in (
            "case", "definition_version", "request", "day", "accounting", "source_context",
        )})
    else:
        changes = (
            {"index_code": "000300.SH"} if defect == "wrong_identity" else {"trade_date": AFTER}
        )
        result = replace(result, underlying_index=replace(result.underlying_index, **changes))
    query.side_effect = None
    query.return_value = result
    error(request_path(client, path), 500, "internal_error")


def test_daily_reference_openapi_omission_and_non_null():
    schemas = create_app().openapi()["components"]["schemas"]
    daily_schema = next(v for v in schemas.values() if v.get("title") == "DailyResponse")
    assert "underlying_index" not in daily_schema["required"]
    field = daily_schema["properties"]["underlying_index"]
    assert "$ref" in field and "anyOf" not in field and "default" not in field
    reference = schemas[field["$ref"].rsplit("/", 1)[1]]
    assert reference["additionalProperties"] is False
    assert set(reference["required"]) == {
        "index_code", "trade_date", "close", "availability", "reason_code", "failure_category",
    }


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
def test_formal_reference_acquisition_permissions(product, path):
    from test_calendar_spread_daily_index import ReferenceServices

    _, client, query = product
    fake = ReferenceServices(cold=("sse", "index"))
    query.side_effect = lambda code, day: fake.run(execution=path == EXECUTION)
    response = request_path(client, path)
    assert response.status_code == 200, response.text
    reference = response.json()["underlying_index"]
    if path == DAILY:
        assert reference["availability"] == "unavailable"
        assert fake.events[-1] == ("sse", "export")
    else:
        assert reference["availability"] == "available"
        assert fake.events.count(("sse", "ensure")) == 1
        assert fake.events.count(("index", "ensure")) == 1


@pytest.mark.parametrize("path", [DAILY, EXECUTION])
def test_daily_spot_online_projection_and_internal_evidence_boundary(product, path):
    from test_calendar_spread_daily_index import ReferenceServices

    _, client, query = product
    result = ReferenceServices().run()
    query.side_effect = None
    query.return_value = result
    response = request_path(client, path)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert [i["slot"] for i in payload["futures_spot_comparisons"]] == ["M0", "M1", "Q1", "Q2"]
    assert len(payload["day"]["observations"]) == 6
    first = payload["futures_spot_comparisons"][0]
    assert first["signed_spread"] == 110 - 3500.123456789
    assert first["annualized_point_spread"] is None
    assert first["remaining_days"] == 0 and first["reason"] == "expiry_day"
    assert first["underlying_index"] == payload["underlying_index"]
    assert not any(word in response.text for word in (
        '"source_evidence":', '"reference_evidence":', '"calculation_exception":',
    ))


@pytest.mark.parametrize(
    "defect", ["null", "missing_reference", "order", "contract", "date", "expiry", "category"],
)
def test_daily_spot_rejects_invalid_wire_associations(defect):
    from pydantic import ValidationError

    from test_calendar_spread_daily_index import ReferenceServices
    from ui_http.products.futures_calendar_spread.endpoint import project_daily

    payload = project_daily(ReferenceServices().run()).model_dump(mode="json")
    item = payload["futures_spot_comparisons"][0]
    if defect == "null":
        payload["futures_spot_comparisons"] = None
    elif defect == "missing_reference":
        payload.pop("underlying_index")
    elif defect == "order":
        payload["futures_spot_comparisons"].reverse()
    elif defect == "contract":
        item["futures"]["contract_code"] = "invented"
    elif defect == "date":
        item["trade_date"] = AFTER.isoformat()
    elif defect == "expiry":
        item["annualized_spread_ratio"] = 0
    else:
        item["failure_category"] = "calculation_failure"
    with pytest.raises(ValidationError):
        DailyResponse.model_validate_json(json.dumps(payload))


def test_daily_spot_omission_preserved_for_both_generations_of_legacy_bundle():
    payload = DailyResponse.model_validate(daily(Services())).model_dump(mode="json")
    payload.pop("futures_spot_comparisons")
    for with_reference in (True, False):
        if not with_reference:
            payload.pop("underlying_index")
        legacy = DailyResponse.model_validate_json(json.dumps(payload))
        assert "futures_spot_comparisons" not in legacy.model_dump()
        assert json.loads(legacy.model_dump_json()) == payload


def test_price_aware_http_history_and_daily(product, monkeypatch):
    app, client, _ = product
    exports = HistoryExports()
    distinct_prices(exports)

    def query(code, day, *, price_basis):
        return daily_product.query_daily_spreads_by_price(
            code, day, price_basis=price_basis, calendar_service=exports,
            futures_service=exports, index_service=exports,
        )

    daily_query = Mock(side_effect=query)
    history_query = Mock(side_effect=exports.history)
    app.dependency_overrides[get_daily_price_query] = lambda: daily_query
    app.dependency_overrides[get_history_query] = lambda: history_query

    path = PRICE_DAILY + QUERY + "&price_basis=settle"
    assert TestClient(app).get(path).status_code == 401
    daily_query.assert_not_called()
    response = client.get(path)
    assert response.status_code == 200, response.text
    day = response.json()
    assert day["request"] == {
        **DAILY_BODY, "price_basis": "settle", "operation": "query_daily_spreads_by_price",
    }
    assert response.headers["cache-control"] == "no-store"
    assert (day["futures_price_field"], day["index_price_field"]) == ("settle", "close")
    assert day["underlying_index"]["price"] == 100
    assert day["day"]["observations"][0]["near"]["price"] == 115
    assert day["futures_spot_comparisons"][0]["signed_spread"] == 15
    assert '"close":' not in response.text
    assert "source_evidence" not in response.text

    response = client.get(HISTORY, params={"product_code": "IM", "price_basis": "settle"})
    assert response.status_code == 200, response.text
    history_query.assert_called_once_with("IM", price_basis="settle")
    hist = response.json()
    assert (hist["price_basis"], hist["futures_price_field"], hist["index_price_field"]) == (
        "settle", "settle", "close",
    )
    point = hist["series"][0]["observations"][0]
    assert (point["slot"], point["futures_price"], point["underlying_price"]) == ("M0", 115, 100)
    assert "unresolved_slots" not in hist
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 100)
    error(client.get(path), 413, "response_too_large")


@pytest.mark.parametrize(("path", "suffix", "param"), [
    (HISTORY, "?product_code=IM&price_basis=Close", "price_basis"),
    (HISTORY, "?product_code=IM&price_basis=high&price_basis=high", "price_basis"),
    (PRICE_DAILY, QUERY, "price_basis"),
    (PRICE_DAILY, QUERY + "&price_basis=delivery_settlement_price", "price_basis"),
    (PRICE_DAILY, QUERY + "&price_basis=open&price_basis=close", "price_basis"),
    (PRICE_DAILY, QUERY + "&price_basis=high&unexpected=1", None),
    (DAILY, QUERY + "&price_basis=settle", None),
])
def test_price_parameter_validation_and_legacy_boundary(product, path, suffix, param):
    app, client, old_query = product
    operation = Mock()
    app.dependency_overrides[get_daily_price_query] = lambda: operation
    app.dependency_overrides[get_history_query] = lambda: operation
    error(client.get(path + suffix), 400, "invalid_request", param)
    operation.assert_not_called()
    old_query.assert_not_called()
    error(client.post(EXECUTION, json={**DAILY_BODY, "price_basis": "settle"}),
          400, "invalid_request")


@pytest.mark.parametrize(("mode", "expected"), [
    ("missing", ("unavailable", "cache_incomplete")),
    ("malformed", ("error", "malformed_export")),
])
def test_price_read_keeps_pairs_when_index_reference_is_unavailable(product, mode, expected):
    app, client, _ = product
    exports = HistoryExports()
    if mode == "missing":
        exports.index_rows = ()
    else:
        exports.index_rows = tuple(replace(row, high=float("nan")) for row in exports.index_rows)

    def query(code, day, *, price_basis):
        return daily_product.query_daily_spreads_by_price(
            code, day, price_basis=price_basis, calendar_service=exports,
            futures_service=exports, index_service=exports,
        )

    app.dependency_overrides[get_daily_price_query] = lambda: query
    response = client.get(PRICE_DAILY + QUERY + "&price_basis=high")
    assert response.status_code == 200, response.text
    result = response.json()
    ref = result["underlying_index"]
    assert (ref["availability"], ref["reason_code"]) == expected
    assert ref["price"] is None
    assert result["accounting"]["valid_count"] == len(result["day"]["observations"]) == 6
    assert all(
        row["reason"] == "index_reference_unavailable" and row["signed_spread"] is None
        for row in result["futures_spot_comparisons"]
    )


def test_history_execution_checks_dates_and_response_identity(product, monkeypatch):
    app, client, _ = product
    services = HistoryExports()
    dates = {"start_date": DAY, "end_date": AFTER}
    result = daily_product.query_basis_history(
        "IM", price_basis="settle", **dates,
        calendar_service=services, futures_service=services, index_service=services,
    )
    query, execution = Mock(return_value=result), Mock(return_value=result)
    app.dependency_overrides[get_history_query] = lambda: query
    app.dependency_overrides[get_history_execution] = lambda: execution
    assert client.get(HISTORY, params=HISTORY_BODY).json() == client.post(
        HISTORY_EXECUTION, json=HISTORY_BODY,
    ).json()
    query.assert_called_once_with("IM", price_basis="settle", **dates)
    execution.assert_called_once_with("IM", price_basis="settle", **dates)
    assert client.post(HISTORY_EXECUTION, json=HISTORY_BODY).json()["read_window"] == {
        name: value.isoformat() for name, value in dates.items()
    }
    execution.return_value = services.history(price_basis="settle")
    error(client.post(HISTORY_EXECUTION, json=HISTORY_BODY), 500, "internal_error")
    execution.return_value = result
    monkeypatch.setattr(transport, "MAX_RESPONSE_BYTES", 100)
    error(client.post(HISTORY_EXECUTION, json=HISTORY_BODY), 413, "response_too_large")


def test_history_execution_rejects_bad_requests_and_exposes_read_only_metadata(product):
    app, client, _ = product
    execution, query = Mock(), Mock()
    app.dependency_overrides[get_history_execution] = lambda: execution
    app.dependency_overrides[get_history_query] = lambda: query
    assert TestClient(app).post(HISTORY_EXECUTION, content="{").status_code == 401
    assert client.post(HISTORY_EXECUTION, json=HISTORY_BODY, headers={
        "Origin": "http://example.org",
    }).status_code == 403
    error(client.post(HISTORY_EXECUTION, json={**HISTORY_BODY, "start_date": "20241018"}),
          400, "invalid_request", "start_date")
    error(client.post(HISTORY_EXECUTION, json={**HISTORY_BODY, "price_basis": None}),
          400, "invalid_request", "price_basis")
    error(client.post(HISTORY_EXECUTION, content=json.dumps(HISTORY_BODY)[:-1]
                      + ',"start_date":"2024-10-18"}',
                      headers={"Content-Type": "application/json"}),
          400, "invalid_request", "start_date")
    error(client.post(HISTORY_EXECUTION + "?product_code=IM", json=HISTORY_BODY),
          400, "invalid_request")
    error(client.get(HISTORY, params={"product_code": "IM", "end_date": DAY}),
          400, "invalid_request")
    metadata = client.get(HISTORY + "/metadata")
    assert metadata.status_code == 200
    assert metadata.json()["listing_dates"]["IC"] == "2015-04-16"
    assert metadata.headers["cache-control"] == "no-store"
    execution.assert_not_called()
    query.assert_not_called()
