import pytest
from fastapi.testclient import TestClient

from market_research_v2.studies.equity_index_options.trade_return import (
    Accounting,
    Candidate,
    CombinationResult,
    EntryObservation,
    ExitResult,
    ReturnMetrics,
    TradeOutcome,
    TradeReturnFailure,
    TradeReturnResult,
    case,
    data,
)
from ui_http.app import create_app
from ui_http.products.option_trade_return import endpoint

HOST = "http://127.0.0.1:8011"
FIXED = dict(
    product_code="MO",
    entry_start_date="2025-10-16",
    entry_end_date="2025-10-16",
    observation_end_date="2025-10-17",
)
BODY = FIXED | dict(call_put="CALL", expiry_slot="M0", strike_rank="ATM")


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


def test_metadata_security_and_published_shapes(client):
    reply = client.get(endpoint.PATH + "/metadata")
    assert reply.status_code == 200
    assert reply.headers["Cache-Control"] == "no-store"
    assert {
        row["product_code"]: row["settlement_readiness"] for row in reply.json()["products"]
    } == {
        "MO": "verified",
        "IO": "DATA_READINESS_NOT_VERIFIED",
        "HO": "DATA_READINESS_NOT_VERIFIED",
    }
    assert (
        client.post(
            endpoint.PATH, json=BODY, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    schema = create_app().openapi()["paths"]
    for suffix, method, operation in (
        ("/metadata", "get", "get_option_trade_return_metadata"),
        ("", "post", "execute_option_trade_return"),
        ("/sweep", "post", "sweep_option_trade_return"),
    ):
        path = schema[endpoint.PATH + suffix][method]
        assert path["security"] and path["operationId"] == operation
        assert path["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]


@pytest.mark.parametrize(
    ("suffix", "body"),
    [
        ("", BODY | {"entry_start_date": "2025-10-16T00:00:00"}),
        ("", BODY | {"extra": True}),
        ("", BODY | {"strike_rank": 1}),
        ("", BODY | {"strike_rank": "OTM 0"}),
        ("/sweep", FIXED | {"axes": None}),
        ("/sweep", FIXED | {"axes": [{"name": "expiry_slot", "values": ["M0", "M0"]}]}),
    ],
)
def test_invalid_request(client, suffix, body):
    reply = client.post(endpoint.PATH + suffix, json=body)
    assert reply.status_code == 400 and reply.json()["error"]["kind"] == "invalid_request"
    assert reply.headers["Cache-Control"] == "no-store"


def test_sweep_preserves_bad_combination_and_submitted_axes(client, monkeypatch):
    monkeypatch.setattr(
        data.MarketFacts,
        "calendar",
        lambda *_: data.CalendarFacts({}, ()),
    )
    axes = [
        {"name": "expiry_slot", "values": ["M0", "X"]},
        {"name": "call_put", "values": ["PUT"]},
        {"name": "strike_rank", "values": ["ATM"]},
    ]
    reply = client.post(endpoint.PATH + "/sweep", json=FIXED | {"axes": axes})
    assert reply.status_code == 200
    result = reply.json()
    assert result["request"]["axes"] == axes
    good, bad = result["combinations"]
    assert good["status"] == "empty" and good["applied_parameters"]["call_put"] == "PUT"
    assert bad["combination_id"] == 1 and bad["parameters"]["expiry_slot"] == "X"
    assert bad["failure"]["kind"] == "invalid_request" and bad["applied_parameters"] is None


def test_successful_response_links_sample_to_combination(client, monkeypatch):
    def execute(request):
        today, expiry = request.entry_start_date, request.observation_end_date
        sample = TradeOutcome(
            EntryObservation(
                "MO",
                "000852.SH",
                "MO2510-C-7200.CFX",
                today,
                "CALL",
                "M0",
                "ATM",
                "202510",
                7200,
                expiry,
                expiry,
                expiry,
                7195,
                10,
                1,
                5 / 7195,
                100,
                12,
            ),
            ExitResult(expiry, 0, 1, 1),
            ReturnMetrics(-10, -1000, -1, -10 / 7195, 10 / 7195, 0),
        )
        summary = case.summarize([sample])
        group = CombinationResult(
            0,
            request,
            request,
            "success",
            accounting=Accounting(1, 1, 0, 0, 0, 0, 0, 0, today, today),
            candidates=(
                Candidate(
                    today, "completed", contract_code=sample.entry.contract_code, sample_index=0
                ),
            ),
            statistics=summary,
            benchmark="same_combination_statistics",
        )
        return TradeReturnResult(
            "equity_index_options.trade_return", request, today, (group,), (sample,), ()
        )

    monkeypatch.setattr(endpoint, "execute", execute)
    reply = client.post(endpoint.PATH, json=BODY)
    assert reply.status_code == 200
    result = reply.json()
    group = result["combinations"][0]
    candidate = group["candidates"][0]
    sample = result["samples"][candidate["sample_index"]]
    assert result["request"] == BODY | {"entry_rule": "UNCONDITIONAL", "exit_rule": "AT_EXPIRY"}
    assert sample["entry"]["entry_date"] == candidate["entry_date"]
    assert sample["entry"]["contract_code"] == candidate["contract_code"]
    assert sample["exit"]["exit_value"] == 0
    assert group["statistics"]["total_loss_rate"] == 1
    assert group["benchmark"] == "same_combination_statistics"


@pytest.mark.parametrize(
    ("kind", "status"),
    [
        ("coverage_insufficient", 409),
        ("upstream_unavailable", 503),
        ("resource_limit_exceeded", 422),
    ],
)
def test_case_error_and_slot_released(client, monkeypatch, kind, status):
    def fail(_):
        raise endpoint.TradeReturnError(
            TradeReturnFailure(kind, "Required facts are unavailable.", stage="calendar")
        )

    monkeypatch.setattr(endpoint, "execute", fail)
    with endpoint._SLOT:
        busy = client.post(endpoint.PATH + "/sweep", json=FIXED)
        assert busy.status_code == 409 and busy.json()["error"]["kind"] == "execution_busy"
    for _ in range(2):
        reply = client.post(endpoint.PATH, json=BODY)
        assert reply.status_code == status
        assert reply.json()["error"]["stage"] == "calendar"
    assert client.get(endpoint.PATH + "/metadata?extra=1").status_code == 400
