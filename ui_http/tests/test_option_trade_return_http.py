from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from market_research_v2.studies.equity_index_options.trade_return import data
from ui_http.app import create_app
from ui_http.products.option_trade_return import endpoint

HOST = "http://127.0.0.1:8011"
ENTRY = date(2025, 10, 16)
EXIT = date(2025, 10, 17)
GROUP = dict(
    group_id="A",
    name="Same name",
    call_put="CALL",
    dte_range=[1, 1],
    moneyness_range=[0, 0.2],
    premium_cost_range="UNLIMITED",
)
BODY = dict(
    product_code="MO",
    entry_start_date=str(ENTRY),
    entry_end_date=str(ENTRY),
    observation_end_date=str(EXIT),
    groups=[GROUP],
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LAB_AUTH_MODE", "local")
    return TestClient(
        create_app(),
        base_url=HOST,
        client=("127.0.0.1", 54000),
        headers={"Origin": HOST},
    )


@pytest.fixture
def market(monkeypatch):
    state = SimpleNamespace(missing=set(), offline=False)
    rows = [
        dict(
            contract_code=f"MO2510-C-{strike}.CFX",
            product_code="MO",
            exchange="CFFEX",
            underlying_index_code="000852.SH",
            settlement_month="202510",
            strike=float(strike),
            call_put="CALL",
            list_date=date(2025, 1, 1),
            expiry=EXIT,
            delist_date=EXIT,
            last_exercise_date=EXIT,
            volume=5.0,
            per_unit=100.0,
            opt_multiplier=100.0,
            quote_unit="\u6307\u6570\u70b9",
            open=7.0,
            high=9.0,
            low=5.0,
            close=8.0,
            settle=0.0,
        )
        for strike in range(100, 115)
    ]

    def calendar(self, start, end):
        days = {
            day: day.weekday() < 5
            for offset in range((end - start).days + 1)
            if (day := start + timedelta(days=offset)) not in state.missing and not state.offline
        }
        return data.CalendarFacts(
            days, tuple(day for day, opened in days.items() if opened)
        ), state.offline

    def options(self, opened):
        for day in opened:
            self.chains[day] = tuple(SimpleNamespace(**row, trade_date=day) for row in rows)

    def entries(self, start, end, opened):
        options(self, opened)
        self.index_close.update(dict.fromkeys(opened, 100.0))

    monkeypatch.setattr(data.MarketFacts, "read_calendar", calendar)
    monkeypatch.setattr(data.MarketFacts, "prepare_entry", entries)
    monkeypatch.setattr(data.MarketFacts, "read_index", lambda *_: None)
    monkeypatch.setattr(
        data.MarketFacts, "prepare_exit", lambda self, dates, *_, **__: options(self, dates)
    )
    return state


def test_metadata_security_and_published_shapes(client):
    reply = client.get(endpoint.PATH + "/metadata")
    assert reply.status_code == 200
    assert reply.headers["Cache-Control"] == "no-store"
    value = reply.json()
    assert {p["product_code"]: p["settlement_readiness"] for p in value["products"]} == {
        "MO": "verified",
        "IO": "DATA_READINESS_NOT_VERIFIED",
        "HO": "DATA_READINESS_NOT_VERIFIED",
    }
    assert {c["id"] for c in value["conditions"]} == {
        "UNDERLYING_RETURN_RANGE",
        "DTE_CROSS_BELOW",
        "DTE_AT_MOST",
        "AT_EXPIRY",
    }
    assert {p["id"] for p in value["price_functions"]} == {"OPEN", "HIGH", "LOW", "CLOSE"}
    assert value["default_entry_price"] == "CLOSE"
    assert value["limits"]["default_detail_limit"] == 10
    assert not {
        "max_window_calendar_days",
        "max_lookback_trading_days",
        "max_warmup_calendar_days",
    }.intersection(value["limits"])
    entry = next(condition for condition in value["conditions"] if condition["position"] == "entry")
    assert entry["parameters"][0]["maximum"] is None
    crossing = next(row for row in value["conditions"] if row["id"] == "DTE_CROSS_BELOW")
    assert crossing["position"] == "entry"
    assert crossing["parameters"][0]["minimum"] == 1
    assert (
        client.post(
            endpoint.PATH, json=BODY, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    schema = create_app().openapi()
    for suffix, method, operation in (
        ("/metadata", "get", "get_option_trade_return_metadata"),
        ("", "post", "execute_option_trade_return"),
    ):
        path = schema["paths"][endpoint.PATH + suffix][method]
        assert path["security"] and path["operationId"] == operation
        assert path["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert endpoint.PATH + "/sweep" not in schema["paths"]
    assert "expiry_slot" not in schema["components"]["schemas"]["ResearchGroupBody"]["properties"]
    assert client.post(endpoint.PATH + "/sweep", json=BODY).status_code == 404


def test_crossing_and_moneyness_grouping_roundtrip(client, market):
    crossing = {"id": "DTE_CROSS_BELOW", "parameters": {"target_dte": 1}}
    group = GROUP | {"moneyness_range": "UNLIMITED", "entry_conditions": [crossing]}
    body = BODY | {"groups": [group], "grouping": {"dimension": "entry_moneyness"}}
    response = client.post(endpoint.PATH, json=body)
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["request"]["grouping"] == {"dimension": "entry_moneyness", "bin_width": 0.01}
    result = value["groups"][0]
    assert result["effective_group"]["entry_conditions"] == [crossing]
    assert result["effective_group"]["moneyness_range"] == "UNLIMITED"
    assert result["accounting"]["completed"] == 15
    assert result["trades"]["delivered"] == 10
    bins = result["moneyness_bins"]
    assert len(bins) == 15 and sum(row["sample_count"] for row in bins) == 15
    assert (bins[0]["lower"], bins[0]["upper"]) == (0, 0.01)
    trace = client.post(endpoint.PATH, json=body | {"trace": {"group_id": "A", "limit": 1}}).json()
    assert trace["groups"][0]["trades"]["delivered"] == 1
    assert trace["groups"][0]["moneyness_bins"] == bins


@pytest.mark.parametrize("invalid", [0, -1, True, 1.5, None])
def test_invalid_crossing_does_not_discard_valid_peers(client, market, invalid):
    group = GROUP | {
        "group_id": "invalid",
        "entry_conditions": [
            {"id": "DTE_CROSS_BELOW", "parameters": {"target_dte": invalid}},
        ],
    }
    response = client.post(endpoint.PATH, json=BODY | {"groups": [group, GROUP]})
    assert response.status_code == 200
    invalid_result, valid_result = response.json()["groups"]
    assert invalid_result["status"] == "failed"
    assert valid_result["status"] == "success"


@pytest.mark.parametrize(
    "override",
    [
        {"entry_start_date": "2025-10-16T00:00:00"},
        {"entry_end_date": "2025-10-18"},
        {"observation_end_date": "9999-12-31"},
        {"product_code": "INVALID"},
        {"extra": True},
        {"groups": [GROUP, GROUP]},
        {"groups": [GROUP | {"group_id": " "}]},
        {"groups": [GROUP, None]},
        {"groups": []},
        {"trace": {"group_id": "unknown"}},
        {"comparison": {"left_group_id": "A", "right_group_id": "A"}},
    ],
)
def test_invalid_request(client, override):
    reply = client.post(endpoint.PATH, json=BODY | override)
    assert reply.status_code == 400
    assert reply.json()["error"]["kind"] == "invalid_request"
    assert reply.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "invalid",
    [
        {"entry_price": "UNKNOWN"},
        {"exit_condition": {"id": "UNKNOWN"}},
        {"exit_condition": {"id": "AT_EXPIRY", "parameters": {"extra": 1}}},
        {"exit_condition": {"id": "DTE_AT_MOST", "parameters": {"max_dte": -1}}},
        {"exit_condition": {"id": "DTE_AT_MOST", "parameters": {"max_dte": "2"}}},
        {"entry_conditions": [{"id": "UNKNOWN", "parameters": {}}]},
        {"dte_range": [True, 3]},
        {
            "entry_conditions": [
                {
                    "id": "UNDERLYING_RETURN_RANGE",
                    "parameters": {
                        "lookback_trading_days": 0,
                        "bounds": [-1, 0],
                    },
                }
            ]
        },
        {"expiry_slot": "M0"},
    ],
)
def test_wrong_group_fields_do_not_discard_its_peers(client, market, invalid):
    groups = [GROUP, GROUP | {"group_id": "bad"} | invalid, GROUP | {"group_id": "B"}]
    reply = client.post(endpoint.PATH, json=BODY | {"groups": groups})
    assert reply.status_code == 200, reply.text
    first, bad, last = reply.json()["groups"]
    assert [first["group_id"], bad["group_id"], last["group_id"]] == ["A", "bad", "B"]
    assert first["name"] == last["name"]
    assert bad["status"] == "failed"
    assert bad["effective_group"] is None
    assert bad["failure"]["kind"] == "invalid_request"
    assert first["status"] == last["status"] == "success"


def test_one_group_bounded_detail_and_fresh_replay(client, market):
    reply = client.post(endpoint.PATH, json=BODY)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    group = body["groups"][0]
    assert group["analysis"]["sample_count"] == group["accounting"]["completed"] == 15
    assert group["analysis"]["full_loss_rate"] == 1
    assert group["trades"]["total"] == 15 and group["trades"]["delivered"] == 10
    assert group["trades"]["truncated"]
    response = client.post(
        endpoint.PATH,
        json=BODY
        | {
            "trace": {
                "group_id": "A",
                "offset": 10,
                "limit": 10,
            }
        },
    )
    later = response.json()
    assert response.status_code == 200, later
    replay = later["groups"][0]
    assert later["execution_id"] != body["execution_id"]
    assert replay["analysis"] == group["analysis"]
    assert replay["trades"]["delivered"] == 5
    assert not {
        row["entry"]["coordinate"]["contract_code"] for row in replay["trades"]["items"]
    } & {row["entry"]["coordinate"]["contract_code"] for row in group["trades"]["items"]}
    assert replay["trades"]["items"][0]["exit_price"]["fact"]["field"] == "settle"


def test_one_request_with_four_groups_and_pair(client, market):
    groups = [
        GROUP | {"group_id": group_id, "entry_price": price}
        for group_id, price in (
            ("A", "OPEN"),
            ("B", "HIGH"),
            ("C", "LOW"),
            ("D", "CLOSE"),
        )
    ]
    reply = client.post(
        endpoint.PATH,
        json=BODY
        | {
            "groups": groups,
            "comparison": {"left_group_id": "A", "right_group_id": "D"},
        },
    )
    assert reply.status_code == 200, reply.text
    payload = reply.json()
    assert [g["group_id"] for g in payload["groups"]] == ["A", "B", "C", "D"]
    pair = payload["comparison"]
    assert pair["common_completed"] == 15 and pair["interpretation"] == "research_definition"


def test_partial_coverage_and_common_outage(client, market):
    market.missing.add(ENTRY - timedelta(days=1))
    response = client.post(endpoint.PATH, json=BODY | {"entry_start_date": "2025-10-15"})
    assert response.status_code == 200, response.text
    group = response.json()["groups"][0]
    assert group["status"] == "partial" and group["accounting"]["candidate_count"] is None
    assert group["analysis"]["sample_count"] == 15
    assert group["analysis"]["incomplete_coverage"]
    assert group["diagnostic_counts"] == [
        {"stage": "entry_calendar", "reason": "coverage_insufficient", "count": 1}
    ]
    market.offline = True
    reply = client.post(endpoint.PATH, json=BODY)
    assert reply.status_code == 503 and reply.json()["error"]["kind"] == "upstream_unavailable"


def test_resource_boundaries_and_busy(client):
    assert client.post(endpoint.PATH, json=BODY | {"groups": [GROUP] * 9}).status_code == 422
    large = client.post(endpoint.PATH, content=b" " * (64 * 1024 + 1))
    assert large.status_code == 422
    assert endpoint._SLOT.acquire(blocking=False)
    try:
        reply = client.post(endpoint.PATH, json=BODY)
        assert reply.status_code == 409 and reply.json()["error"]["kind"] == "execution_busy"
        assert client.get(endpoint.PATH + "/metadata").status_code == 200
    finally:
        endpoint._SLOT.release()
