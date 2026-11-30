"""Loopback browser fixture: real Auth, deterministic product public providers.

Only the explicit browser verification command imports this test factory. Runtime
composition is unchanged; no market Source or default market cache is touched.
"""

from datetime import date

from fastapi import FastAPI

from data_snapshot.products.mo_option_premium import service
from http_support.fake_chain_service import FakeChainReadProvider
from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    Coverage,
    case,
    metadata,
)
from market_research_v2.studies.futures_basis.annualized_basis_distribution.models import (
    Exclusions,
    Observation,
)
from test_mo_option_premium_api import premium_plane
from ui_http import create_app as create_runtime
from ui_http.products.mo_option_chain.endpoint import get_chain_read_provider
from ui_http.products.mo_option_premium.endpoint import get_premium_plane_provider

SESSION = date(2024, 6, 3)


def basis_observations(product, price_type, windows, calendar):
    return (
        [
            Observation(
                "IM2406.CFX", "000852.SH", SESSION, date(2024, 6, 21),
                18, 99, 100, -1, -0.01, -0.01 * 365 / 18,
            ),
            Observation(
                "IM2407.CFX", "000852.SH", SESSION, date(2024, 7, 19),
                46, 101, 100, 1, 0.01, 0.01 * 365 / 46,
            ),
        ],
        Coverage((), (), windows[0], Exclusions(), calendar),
    )


def create_app() -> FastAPI:
    metadata.resolve_end = lambda execution_date, *, ensure: (SESSION, "available", None)
    case.prepare = basis_observations
    application = create_runtime()
    application.dependency_overrides[get_chain_read_provider] = lambda: FakeChainReadProvider()
    application.dependency_overrides[get_premium_plane_provider] = lambda: (
        lambda query: service.PremiumPlaneResult(plane=premium_plane())
    )
    return application
