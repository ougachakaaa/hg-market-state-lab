"""Execute the real Daily Product and router with Research imports blocked."""

import subprocess
import sys
from importlib.abc import MetaPathFinder
from pathlib import Path
from types import ModuleType


def test_daily_calendar_spread_works_without_research(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).resolve()), str(tmp_path / "absent.env")],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


class _BlockResearch(MetaPathFinder):
    namespaces = {"market_research", "market_research_v2"}

    def __init__(self) -> None:
        self.attempts: list[str] = []

    def find_spec(self, fullname, path=None, target: ModuleType | None = None):
        if fullname.split(".")[0] in self.namespaces:
            self.attempts.append(fullname)
            raise ModuleNotFoundError("Research is unavailable in this process", name=fullname)
        return None


def _acceptance() -> None:
    from dataclasses import replace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from data_lake import EnsureResult
    from data_lake.datasets.tushare_trade_calendar import TradeCalendarRange
    from data_snapshot.products.futures_calendar_spread import (
        DailySpreadsResult,
        execute_daily_spreads,
        query_daily_spreads,
    )
    from ui_http.auth import create_service
    from ui_http.auth._http import install_auth
    from ui_http.products.futures_calendar_spread.endpoint import (
        ROUTE_PATH,
        get_daily_execution,
        get_daily_query,
        router,
    )

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_snapshot/tests"))
    from calendar_spread_fixtures import DAY, Services, coverage

    class ColdCalendar(Services):
        def __init__(self) -> None:
            super().__init__()
            self.ensure_calls: list[TradeCalendarRange] = []

        def export(self, request):
            result = super().export(request)
            if isinstance(request, TradeCalendarRange) and request.exchange == "CFFEX":
                if not self.ensure_calls:
                    return replace(result, coverage=coverage(1, 1), records=())
            return result

        def ensure(self, request):
            assert request == TradeCalendarRange("CFFEX", DAY, DAY)
            self.ensure_calls.append(request)
            return EnsureResult(1, 0, 1, 1, 0, 1, True, ())

    read_service = Services()
    execute_service = ColdCalendar()

    def query(product_code, trade_date) -> DailySpreadsResult:
        return query_daily_spreads(
            product_code, trade_date, calendar_service=read_service, futures_service=read_service
        )

    def execute(product_code, trade_date) -> DailySpreadsResult:
        return execute_daily_spreads(
            product_code, trade_date, calendar_service=execute_service,
            futures_service=execute_service,
        )

    read = query("IM", DAY)
    executed = execute("IM", DAY)
    assert read.day == executed.day
    assert read.futures_spot_comparisons == executed.futures_spot_comparisons
    assert len(read.day.observations) == 6
    assert len(read.futures_spot_comparisons) == 4
    assert len(execute_service.ensure_calls) == 1

    app = FastAPI()
    install_auth(app, auth_routes=True)
    app.include_router(router)
    app.dependency_overrides[get_daily_query] = lambda: query
    app.dependency_overrides[get_daily_execution] = lambda: execute
    execute_service = ColdCalendar()

    auth = create_service()
    auth.register("consumer", "synthetic-test-password")
    pending, = auth.list_pending()
    auth.approve(pending.id)
    origin = "https://testserver"
    request = {"product_code": "IM", "trade_date": DAY.isoformat()}
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        assert client.get(ROUTE_PATH, params=request).status_code == 401
        login = client.post(
            "/auth/login", json={"username": "consumer", "password": "synthetic-test-password"}
        )
        assert login.status_code == 200, login.text
        get = client.get(ROUTE_PATH, params=request)
        post = client.post(ROUTE_PATH + "/query", json=request)
        for response in (get, post):
            assert response.status_code == 200, response.text
            assert response.headers["Cache-Control"] == "no-store"
        assert get.json()["day"] == post.json()["day"]
        assert get.json()["futures_spot_comparisons"] == post.json()["futures_spot_comparisons"]
    assert len(execute_service.ensure_calls) == 1


if __name__ == "__main__":
    import lab_config

    blocker = _BlockResearch()
    assert blocker.namespaces.isdisjoint(sys.modules)
    sys.meta_path.insert(0, blocker)
    lab_config.ENV_FILE = Path(sys.argv[1])
    _acceptance()
    assert not blocker.attempts
