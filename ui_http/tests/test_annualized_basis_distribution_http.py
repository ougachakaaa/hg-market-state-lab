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
    get_metadata,
    metadata,
)
from market_research_v2.studies.futures_basis.annualized_basis_distribution.models import (
    Exclusions,
    Observation,
    Window,
    WindowCoverage,
)
from market_statistics import CalculationFailure
from ui_http.app import create_app
from ui_http.products.annualized_basis_distribution import endpoint

API = "http://127.0.0.1:8011"
BODY = {
    "combinations": [
        {"id": "a", "name": "Window A", "start_date": "2024-06-03", "end_date": "2024-06-03"}
    ]
}
FIRST = date(2024, 6, 3)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LAB_AUTH_MODE", "local")
    monkeypatch.delenv("LAB_AUTH_ORIGIN")
    monkeypatch.setattr(
        case,
        "prepare",
        lambda _product, _price, _windows, calendar: (
            [],
            Coverage((), (), None, Exclusions(), calendar),
        ),
    )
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
    assert set(operation["responses"]) == {"200", "400", "401", "403", "409", "422", "500", "503"}
    assert anonymous.get(endpoint.PATH + "/metadata").status_code == 401
    assert client.get(
        endpoint.PATH + "/metadata", headers={"Origin": "https://other.example"}
    ).status_code in (401, 403)
    assert operation["security"]
    schemas = schema["components"]["schemas"]
    body = schemas["HistogramBody"]
    assert not body["additionalProperties"] and body["required"] == ["combinations"]
    assert not schemas["KDEBody"]["additionalProperties"]
    assert schemas["KDEBody"]["required"] == ["combinations", "chart_mode"]
    assert schema["paths"][endpoint.PATH + "/metadata"]["get"]["security"]
    assert (
        schema["paths"][endpoint.PATH + "/metadata"]["get"]["operationId"]
        == "get_annualized_basis_distribution_metadata"
    )
    result_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    result = schemas[result_ref.rsplit("/", 1)[1]]
    assert result["discriminator"]["propertyName"] == "chart_mode"
    assert all(
        ref.rsplit("/", 1)[1] in schemas for ref in result["discriminator"]["mapping"].values()
    )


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
        ({"bandwidth_pp": 2}, "bandwidth_pp"),
        ({"chart_mode": "kde", "bin_width_pp": 2}, "bin_width_pp"),
        ({"chart_mode": "kde", "bandwidth_pp": None}, "bandwidth_pp"),
        ({"chart_mode": "kde", "bandwidth_pp": False}, "bandwidth_pp"),
        ({"lower_tail_exclusion_pct": None}, "lower_tail_exclusion_pct"),
        ({"upper_tail_exclusion_pct": "5"}, "upper_tail_exclusion_pct"),
        (
            {"lower_tail_exclusion_pct": 70, "upper_tail_exclusion_pct": 30},
            "upper_tail_exclusion_pct",
        ),
        ({"chart_mode": "other"}, "chart_mode"),
    ],
)
def test_strict_validation(client: TestClient, patch: dict[str, object], param: str | None) -> None:
    response = client.post(endpoint.PATH, json={**BODY, **patch})
    assert response.status_code == 400
    assert response.json()["error"]["kind"] == "invalid_request"
    error = response.json()["error"]
    assert error["param"] == param
    if param in ("min_dte", "start_date"):
        assert error["combination_id"] == "a"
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
            "start_date": "2024-06-03",
            "end_date": "2024-06-03",
            "min_dte": None,
            "max_dte": None,
            "effective_window": {"start_date": "2024-06-03", "end_date": "2024-06-03"},
            "observed_dte_range": None,
            "original_sample_count": 0,
            "lower_excluded_count": 0,
            "upper_excluded_count": 0,
            "lower_excluded_pct": None,
            "upper_excluded_pct": None,
            "effective_rate_range": None,
            "sample_references": [],
            "kde_density": None,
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
            [
                Observation(
                    "IM2406.CFX", "000852.SH", FIRST, date(2024, 6, 4), 1, 101, 100, 1, 0.01, 0.03
                ),
                Observation(
                    "IM2407.CFX", "000852.SH", FIRST, date(2024, 6, 5), 2, 99, 100, -1, -0.01, 0.02
                ),
            ],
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
                {"id": "a", "name": "A", "max_dte": 1, "end_date": FIRST.isoformat()},
                {
                    "id": "b",
                    "name": "B",
                    "min_dte": 2,
                    "start_date": FIRST.isoformat(),
                    "end_date": FIRST.isoformat(),
                },
            ]
        },
    )
    assert response.status_code == 200
    first, second = response.json()["combinations"]
    assert first["status"] == "statistics_failed" and first["sample_count"] == 1
    assert first["failure"]["method"] == "population_variance" and "private" not in response.text
    assert second["status"] == "ok" and second["descriptive"]["mean"] == 0.02
    assert sum(bin["count"] for bin in second["histogram"]) == 1
    assert first["sample_references"] == [
        {"observation_index": 0, "selection": "retained", "bin_index": None}
    ]
    assert second["sample_references"] == [
        {"observation_index": 1, "selection": "retained", "bin_index": 0}
    ]
    assert len(response.json()["observations"]) == 2
    kde = client.post(
        endpoint.PATH,
        json={
            **BODY,
            "chart_mode": "kde",
            "bandwidth_pp": 2,
            "combinations": [{**BODY["combinations"][0], "min_dte": 2}],
        },
    ).json()
    assert kde["chart_mode"] == "kde" and "histogram_edges" not in kde
    assert kde["density_unit"] == "inverse_decimal_ratio"
    assert len(kde["kde_grid"]) == len(kde["combinations"][0]["kde_density"]) == 513
    assert kde["observations"][0]["index_reference_price"] == 100
    assert kde["combinations"][0]["sample_references"] == [
        {"observation_index": 0, "selection": "retained", "bin_index": None},
    ]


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
            AnnualizedBasisDistributionError(
                "resource_limit_exceeded", "Too many samples.", combination_id="a"
            ),
            AnnualizedBasisDistributionError("calculation_failed", "Unrepresentable grid."),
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
        (422, "resource_limit_exceeded"),
        (422, "calculation_failed"),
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
            monkeypatch.setattr(endpoint, "get_metadata", lambda: get_metadata())
            monkeypatch.setattr(
                metadata,
                "resolve_end",
                lambda *args, **kwargs: (None, "coverage_insufficient", None),
            )
            assert client.get(endpoint.PATH + "/metadata").status_code == 200
            rejected = client.post(endpoint.PATH, json=BODY)
            assert rejected.status_code == 409
            assert rejected.json()["error"]["kind"] == "execution_busy"
        finally:
            release.set()
        assert first.result(5).status_code == 200
    assert client.post(endpoint.PATH, json=BODY).status_code == 200


def test_metadata_uses_read_only_case_path(client, monkeypatch):
    def read(execution_date, *, ensure):
        assert not ensure
        return FIRST, "available", None

    monkeypatch.setattr(metadata, "resolve_end", read)
    response = client.get(endpoint.PATH + "/metadata")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["previous_cffex_trading_day"] == FIRST.isoformat()
    assert response.json()["defaults"]["min_dte"] == 4
    assert response.json()["constraints"]["max_sample_references"] == 100_000
    assert client.get(endpoint.PATH + "/metadata?extra=1").status_code == 400
    assert client.request("GET", endpoint.PATH + "/metadata", json={}).status_code == 400
