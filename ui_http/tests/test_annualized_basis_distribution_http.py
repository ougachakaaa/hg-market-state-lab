from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event

import pytest
from fastapi.testclient import TestClient

from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    AnnualizedBasisDistributionResult,
    Coverage,
    case,
    data,
)
from market_research_v2.studies.futures_basis.annualized_basis_distribution.models import (
    Exclusions,
    Window,
    WindowCoverage,
)
from market_statistics import CalculationFailure
from ui_http.app import create_app
from ui_http.products.annualized_basis_distribution import endpoint

API = "http://127.0.0.1:8011"
BODY = {"combinations": [{"id": "a", "name": "Window A", "end_date": "2020-01-01"}]}
FIRST = date(2024, 6, 3)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LAB_AUTH_MODE", "local")
    monkeypatch.delenv("LAB_AUTH_ORIGIN")
    return TestClient(
        create_app(), base_url=API, client=("127.0.0.1", 54000), headers={"Origin": API}
    )


def test_access_gate_and_openapi(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    blocked = client.post(endpoint.PATH, json=BODY, headers={"Origin": "https://other.example"})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["kind"] == "origin_forbidden"
    monkeypatch.setenv("LAB_AUTH_MODE", "production")
    monkeypatch.setenv("LAB_AUTH_ORIGIN", "https://testserver")
    anonymous = TestClient(
        create_app(), base_url="https://testserver", headers={"Origin": "https://testserver"}
    )
    assert anonymous.post(endpoint.PATH, json=BODY).status_code == 401

    schema = create_app().openapi()
    operation = schema["paths"][endpoint.PATH]["post"]
    assert operation["operationId"] == "execute_annualized_basis_distribution"
    assert set(operation["responses"]) == {"200", "400", "401", "403", "409", "500", "503"}
    assert operation["security"]
    body = schema["components"]["schemas"]["AnnualizedBasisDistributionBody"]
    assert not body["additionalProperties"] and body["required"] == ["combinations"]


@pytest.mark.parametrize(
    ("patch", "param"),
    [
        ({"product": "im"}, "product"),
        ({"price_type": 1}, "price_type"),
        ({"bin_width_pp": "1"}, "bin_width_pp"),
        ({"bin_width_pp": True}, "bin_width_pp"),
        ({"bin_width_pp": None}, "bin_width_pp"),
        ({"combinations": []}, "combinations"),
        ({"combinations": [{"name": "A"}]}, "id"),
        ({"combinations": [{"id": "a", "name": "A", "min_dte": True}]}, "min_dte"),
        ({"combinations": [{"id": "a", "name": "A", "min_dte": 4.0}]}, "min_dte"),
        (
            {"combinations": [{"id": "a", "name": "A", "start_date": "2024-06-03T00:00:00"}]},
            "start_date",
        ),
        ({"combinations": [{"id": "a", "name": "A", "start_date": "2024-02-30"}]}, "start_date"),
        ({"combinations": [{"id": "a", "name": "A", "start_date": 1717372800}]}, "start_date"),
        ({"combinations": [{"id": "a", "name": "A", "extra": 1}]}, "combinations"),
        ({"unknown": 1}, None),
    ],
)
def test_strict_validation(client: TestClient, patch: dict[str, object], param: str | None) -> None:
    response = client.post(endpoint.PATH, json={**BODY, **patch})
    assert response.status_code == 400
    assert response.json()["error"]["kind"] == "invalid_request"
    assert response.json()["error"]["param"] == param
    assert response.headers["cache-control"] == "no-store"


def test_malformed_body_query_and_unsupported_content_type(client: TestClient) -> None:
    responses = [
        client.post(endpoint.PATH + "?extra=1", json=BODY),
        client.post(
            endpoint.PATH, content=b'{"combinations":', headers={"Content-Type": "application/json"}
        ),
        client.post(endpoint.PATH, content=b"\xff", headers={"Content-Type": "application/json"}),
        client.post(endpoint.PATH, content=b"{}", headers={"Content-Type": "text/plain"}),
        client.post(endpoint.PATH, json=[]),
    ]
    for response in responses:
        assert response.status_code == 400
        assert response.json()["error"]["kind"] == "invalid_request"


def test_legal_empty_and_invalid_width(client: TestClient) -> None:
    invalid = client.post(endpoint.PATH, json={**BODY, "bin_width_pp": 0})
    assert invalid.status_code == 400 and invalid.json()["error"]["kind"] == "invalid_bin_width"
    response = client.post(endpoint.PATH, json=BODY)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert (result["product"], result["price_type"], result["bin_width_pp"]) == ("IM", "close", 1)
    assert result["annualization_days"] == 365
    assert result["variance_unit"] == "decimal_ratio_squared"
    assert result["histogram_edges"] == []
    assert result["combinations"] == [
        {
            "id": "a",
            "name": "Window A",
            "start_date": None,
            "end_date": "2020-01-01",
            "min_dte": None,
            "max_dte": None,
            "effective_window": None,
            "sample_count": 0,
            "status": "empty",
            "descriptive": None,
            "histogram": None,
            "failure": None,
        }
    ]


def test_case_success_and_group_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = Window(FIRST, FIRST)
    monkeypatch.setattr(
        case,
        "prepare",
        lambda *args: (
            [data.Observation(FIRST, 1, 0.03), data.Observation(FIRST, 2, 0.02)],
            Coverage((), (), window, Exclusions()),
        ),
    )
    numerical_compute = case.compute

    def compute(sample, spec):
        if sample.values == (0.03,) and spec.method == "population_variance":
            raise CalculationFailure(spec.method, "private backend value")
        return numerical_compute(sample, spec)

    monkeypatch.setattr(case, "compute", compute)
    response = client.post(
        endpoint.PATH,
        json={
            "combinations": [
                {"id": "a", "name": "A", "max_dte": 1},
                {"id": "b", "name": "B", "min_dte": 2, "start_date": FIRST.isoformat()},
            ]
        },
    )
    assert response.status_code == 200
    first, second = response.json()["combinations"]
    assert first["status"] == "statistics_failed" and first["sample_count"] == 1
    assert first["failure"]["method"] == "population_variance" and "private" not in response.text
    assert second["status"] == "ok" and second["descriptive"]["mean"] == 0.02
    assert sum(bin["count"] for bin in second["histogram"]) == 1


def test_case_errors_and_slot_released_after_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execute = endpoint.execute
    coverage = Coverage(
        (WindowCoverage(FIRST, FIRST, 1, 0, 1, 0, 0, False),),
        (),
        None,
        Exclusions(),
    )
    failures = iter(
        [
            AnnualizedBasisDistributionError(
                "coverage_insufficient", "Incomplete.", coverage=coverage
            ),
            AnnualizedBasisDistributionError("upstream_unavailable", "Unavailable."),
            RuntimeError("/sensitive/raw/path"),
        ]
    )

    def fail_then_execute(
        request: AnnualizedBasisDistributionRequest,
    ) -> AnnualizedBasisDistributionResult:
        failure = next(failures, None)
        if failure is not None:
            raise failure
        return execute(request)

    monkeypatch.setattr(endpoint, "execute", fail_then_execute)
    for status, kind in [
        (409, "coverage_insufficient"),
        (503, "upstream_unavailable"),
        (500, "internal_error"),
    ]:
        response = client.post(endpoint.PATH, json=BODY)
        assert response.status_code == status
        error = response.json()["error"]
        assert error["kind"] == kind
        assert response.headers["cache-control"] == "no-store"
        if kind == "coverage_insufficient":
            assert error["coverage"]["futures"][0]["missing_units"] == 1
        else:
            assert error["coverage"] is None and "sensitive" not in response.text
    assert client.post(endpoint.PATH, json=BODY).status_code == 200


def test_concurrent_submission_is_busy_then_releases(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execute = endpoint.execute
    entered, release = Event(), Event()

    def slow(request: AnnualizedBasisDistributionRequest) -> AnnualizedBasisDistributionResult:
        entered.set()
        assert release.wait(5)
        return execute(request)

    monkeypatch.setattr(endpoint, "execute", slow)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(client.post, endpoint.PATH, json=BODY)
        try:
            assert entered.wait(5)
            rejected = client.post(endpoint.PATH, json=BODY)
            assert rejected.status_code == 409
            assert rejected.json()["error"]["kind"] == "execution_busy"
        finally:
            release.set()
        assert first.result(5).status_code == 200
    assert client.post(endpoint.PATH, json=BODY).status_code == 200
