from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from market_research_v2.studies.futures_basis.conditional_forward_return import (
    ForwardReturnError,
    data,
)
from ui_http.app import create_app
from ui_http.products.conditional_forward_return import endpoint

HOST = "http://127.0.0.1:8011"
BODY = {"basis_lower_pp": -20, "basis_upper_pp": -15, "forward_horizon": 5}
DAY = date(2024, 6, 9)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LAB_AUTH_MODE", "local")
    monkeypatch.delenv("LAB_AUTH_ORIGIN", raising=False)
    return TestClient(
        create_app(),
        base_url=HOST,
        client=("127.0.0.1", 54000),
        headers={"Origin": HOST},
    )


def test_metadata_is_protected_and_projects_defaults(client, monkeypatch):
    monkeypatch.setattr(data, "today", lambda: DAY)
    monkeypatch.setattr(
        data.MarketData,
        "upper_bound",
        lambda self, day, *, ensure: date(2024, 6, 7),
    )
    reply = client.get(endpoint.PATH + "/metadata")
    assert reply.status_code == 200
    assert reply.headers["Cache-Control"] == "no-store"
    meta = reply.json()
    assert meta["default_product"] == "IM" and meta["observation_upper_bound"] == "2024-06-07"
    assert meta["max_forward_horizon"] == 250
    blocked = client.post(endpoint.PATH, json=BODY, headers={"Origin": "https://other.example"})
    assert blocked.status_code == 403
    schema = create_app().openapi()["paths"]
    assert schema[endpoint.PATH]["post"]["security"]
    assert schema[endpoint.PATH + "/metadata"]["get"]["security"]


def test_execute_maps_parameters_and_serializes_empty_groups(client, monkeypatch):
    monkeypatch.setattr(data, "today", lambda: DAY)
    monkeypatch.setattr(data.MarketData, "calendar", lambda *args: ())
    execute = endpoint.execute
    received = []

    def record(request):
        received.append(request)
        return execute(request)

    monkeypatch.setattr(endpoint, "execute", record)
    result = client.post(
        endpoint.PATH,
        json={
            **BODY,
            "product": "IC",
            "start_date": DAY.isoformat(),
            "end_date": DAY.isoformat(),
            "min_dte": 3,
            "max_dte": 15,
        },
    )
    assert result.status_code == 200
    assert result.headers["Cache-Control"] == "no-store"
    assert received == [endpoint.ForwardReturnRequest(-20, -15, 5, "IC", DAY, DAY, 3, 15)]
    body = result.json()
    assert body["conditional"]["status"] == body["benchmark"]["status"] == "empty"
    assert body["conditional"]["statistics"] is None and body["trace"] == []
    assert body["unavailable_reason"] == "conditional_empty"


@pytest.mark.parametrize(
    ("override", "parameter"),
    [
        ({"forward_horizon": 251}, "forward_horizon"),
        ({"forward_horizon": 1.0}, "forward_horizon"),
        ({"basis_lower_pp": True}, "basis_lower_pp"),
        ({"start_date": "2024-06-09T00:00:00"}, "start_date"),
        ({"min_dte": "8"}, "min_dte"),
        ({"combinations": []}, None),
    ],
)
def test_rejects_invalid_transport(client, monkeypatch, override, parameter):
    monkeypatch.setattr(endpoint, "execute", lambda request: pytest.fail("unexpected execute"))
    result = client.post(endpoint.PATH, json={**BODY, **override})
    assert result.status_code == 400
    assert result.json()["error"]["kind"] == "invalid_request"
    assert result.json()["error"]["param"] == parameter


@pytest.mark.parametrize(
    ("kind", "status"),
    [
        ("coverage_insufficient", 409),
        ("resource_limit_exceeded", 422),
        ("calculation_failed", 422),
        ("upstream_unavailable", 503),
    ],
)
def test_failure_projection(client, monkeypatch, kind, status):
    def fail(request):
        raise ForwardReturnError(kind, "safe detail", stage="futures", coverage=data.Coverage())

    monkeypatch.setattr(endpoint, "execute", fail)
    result = client.post(endpoint.PATH, json=BODY)
    error = result.json()["error"]
    assert result.status_code == status
    assert (error["kind"], error["detail"], error["stage"]) == (kind, "safe detail", "futures")
    assert error["coverage"]["index"]["status"] == "not_requested"


def test_execute_keeps_retained_and_excluded_trace_in_the_same_response(client, monkeypatch):
    friday = date(2024, 6, 7)
    tuesday = date(2024, 6, 11)
    expiry = date(2024, 6, 28)

    def quote(code, day, close, delist_date):
        return SimpleNamespace(
            contract_code=code,
            trade_date=day,
            close=close,
            delist_date=delist_date,
            list_date=date(2024, 1, 1),
            underlying_index_code="000852.SH",
        )

    rows = [
        quote("IM2406.CFX", friday, 99, expiry),
        quote("IM2406.CFX", tuesday, 104, expiry),
        quote("IM2407.CFX", friday, 100, date(2024, 6, 10)),
    ]
    monkeypatch.setattr(data, "today", lambda: date(2024, 6, 12))
    monkeypatch.setattr(
        data.MarketData,
        "calendar",
        lambda _, window: (friday,) if window.start_date == friday else (tuesday,),
    )
    monkeypatch.setattr(
        data.MarketData,
        "futures",
        lambda *args: (
            {(row.contract_code, row.trade_date): row for row in rows},
            "000852.SH",
        ),
    )
    monkeypatch.setattr(
        data.MarketData,
        "index",
        lambda *args: {friday: SimpleNamespace(close=100), tuesday: SimpleNamespace(close=104)},
    )

    result = client.post(
        endpoint.PATH,
        json={
            **BODY,
            "forward_horizon": 1,
            "start_date": friday.isoformat(),
            "end_date": friday.isoformat(),
        },
    )
    assert result.status_code == 200
    body = result.json()
    valid, excluded = body["trace"]
    assert valid["conditional_member"]
    assert valid["terminal_trade_date"] == tuesday.isoformat()
    assert valid["returns"]["futures_return"] == pytest.approx(5 / 99)
    assert valid["returns"]["basis_contribution"] == pytest.approx(1 / 99)
    assert valid["returns"]["index_contribution"] == pytest.approx(4 / 99)
    assert excluded["returns"] is None and excluded["forward_status"] == "terminal_beyond_lifecycle"
    assert body["benchmark"]["forward_exclusions"]["terminal_beyond_lifecycle"] == 1
    assert body["conditional"]["statistics"]["futures_return"]["median"] == pytest.approx(5 / 99)
