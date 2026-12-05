"""Auth export is a narrow offline projection, with no runtime configuration."""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_auth_export_is_offline_and_complete(monkeypatch, tmp_path):
    for name in ("LAB_AUTH_JWT_SECRET", "LAB_AUTH_MODE", "LAB_AUTH_ORIGIN"):
        monkeypatch.delenv(name, raising=False)
    database = tmp_path / "must-not-exist.sqlite3"
    monkeypatch.setenv("LAB_AUTH_DB_PATH", str(database))
    exporter = runpy.run_path(str(ROOT / "ui_web/scripts/export_contracts.py"))
    document = exporter["create_auth_app"]().openapi()
    assert not database.exists()
    assert set(document["paths"]) == {
        "/auth/register", "/auth/login", "/auth/me", "/auth/logout", "/auth/mode",
    }
    assert set(document["components"]["schemas"]) == {
        "Accepted", "ActiveIdentity", "AuthErrorBody", "AuthErrorResponse", "Credentials",
    }
    assert document["components"]["securitySchemes"]["CookieSession"] == {
        "type": "apiKey", "in": "cookie", "name": "lab_access_token",
    }
    assert document["paths"]["/auth/me"]["get"]["security"] == [{"CookieSession": []}]
    for path in ("/auth/register", "/auth/login", "/auth/logout"):
        assert document["paths"][path]["post"]["security"] == []
    assert "429" in document["paths"]["/auth/login"]["post"]["responses"]


def test_backtesting_export_is_independent_protected_and_concrete(monkeypatch, tmp_path):
    root = tmp_path / "must-not-exist"
    monkeypatch.setenv("LAB_BACKTESTING_RUN_ROOT", str(root))
    exporter = runpy.run_path(str(ROOT / "ui_web/scripts/export_contracts.py"))
    document = exporter["create_backtesting_app"]().openapi()
    assert not root.exists()
    assert set(document["paths"]) == {
        "/backtesting/futures-roll/preflight", "/backtesting/futures-roll/runs",
        "/backtesting/futures-roll/runs/{run_id}",
        "/backtesting/futures-roll/runs/{run_id}/result",
    }
    for operations in document["paths"].values():
        for operation in operations.values():
            assert operation["security"] == [{"CookieSession": []}]
            assert "422" not in operation["responses"]
    assert "FuturesRollResult" in document["components"]["schemas"]
    assert "FuturesRollView" in document["components"]["schemas"]
    assert all(
        name.startswith(("FuturesRoll", "Auth"))
        for name in document["components"]["schemas"]
    )


def test_calendar_spread_exports_preserve_operations_security_and_local_schema_closure():
    exporter = runpy.run_path(str(ROOT / "ui_web/scripts/export_contracts.py"))
    for builder, path, method, operation_id in [
        (
            "create_calendar_spread_daily_app",
            "/data/futures-calendar-spread",
            "get",
            "query_futures_calendar_spread",
        ),
    ]:
        doc = exporter[builder]().openapi()
        expected = {path}
        if builder == "create_calendar_spread_daily_app":
            expected.add("/data/futures-calendar-spread/query")
            history_path = "/data/futures-calendar-spread/history"
            expected.update({
                history_path, history_path + "/query", history_path + "/metadata", path + "/daily",
            })
            execution = doc["paths"][history_path + "/query"]["post"]
            metadata = doc["paths"][history_path + "/metadata"]["get"]
            assert execution["operationId"] == "execute_futures_calendar_spread_history"
            assert metadata["operationId"] == "get_futures_calendar_spread_history_metadata"
            assert execution["security"] == metadata["security"] == [{"CookieSession": []}]
            schema = doc["components"]["schemas"]["BasisHistoryExecutionRequest"]
            assert set(schema["required"]) == {
                "product_code", "price_basis", "start_date", "end_date",
            }
            history = doc["paths"][history_path]["get"]
            assert history["operationId"] == "query_futures_calendar_spread_history"
            assert history["security"] == [{"CookieSession": []}]
            assert [param["name"] for param in history["parameters"]] == [
                "product_code", "price_basis", "start_date", "end_date",
            ]
            assert set(history["responses"]) == {
                "200", "400", "401", "403", "413", "500", "502", "503",
            }
            assert history["responses"]["200"]["content"]["application/json"]["schema"] == {
                "$ref": "#/components/schemas/BasisHistoryResponse",
            }
            assert doc["paths"]["/data/futures-calendar-spread/query"]["post"]["operationId"] == (
                "execute_futures_calendar_spread"
            )
        assert set(doc["paths"]) == expected
        operation = doc["paths"][path][method]
        assert operation["operationId"] == operation_id
        assert operation["security"] == [{"CookieSession": []}]
        assert doc["components"]["securitySchemes"]["CookieSession"]["in"] == "cookie"
        assert {"200", "400", "401", "403", "409", "413", "422", "500", "502", "503"} <= set(
            operation["responses"]
        )
        assert "HTTPValidationError" not in doc["components"]["schemas"]
        needed = set()

        def collect(value, needed=needed, doc=doc):
            if isinstance(value, dict):
                ref = value.get("$ref", "")
                if ref.startswith("#/components/schemas/"):
                    name = ref.rsplit("/", 1)[1]
                    if name not in needed:
                        needed.add(name)
                        collect(doc["components"]["schemas"][name])
                for child in value.values():
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)

        collect(doc["paths"])
        assert needed == set(doc["components"]["schemas"])


def test_option_trade_return_exports_peer_groups_and_bounded_details():
    exporter = runpy.run_path(str(ROOT / "ui_web/scripts/export_contracts.py"))
    document = exporter["create_option_trade_return_app"]().openapi()
    path = "/research/v2/equity-index-options/trade-return"
    assert set(document["paths"]) == {path, path + "/metadata"}
    schema = document["components"]["schemas"]
    group = schema["OptionTradeReturnBody"]["properties"]["groups"]["items"]
    assert group["title"] == "ResearchGroupBody"
    assert {"group_id", "dte_range", "moneyness_range"} <= set(group["required"])
    assert group["additionalProperties"] is False
    for suffix, method in (("", "post"), ("/metadata", "get")):
        assert document["paths"][path + suffix][method]["security"] == [{"CookieSession": []}]
    assert {"ConditionDescription", "PriceDescription", "GroupAnalysis", "IntervalCountResult",
            "PairedAnalysis", "GroupTrade", "GroupDiagnostic"} <= set(schema)
    assert "sweep_option_trade_return" not in str(document)
