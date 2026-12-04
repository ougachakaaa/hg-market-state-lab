"""Handoff from a validated complete Futures product-day to Slot Resolution."""

from collections.abc import Sequence
from datetime import date

from data_lake.datasets.tushare_equity_index_futures import FuturesDailyRow
from market_algorithms.futures import (
    ContractMetadata,
    DailySlotResolution,
    DailyUniverseEvidence,
    resolve_daily_slots,
)


def resolve_product_day(
    product_code: str, day: date, rows: Sequence[FuturesDailyRow], source_export_ref: str,
) -> DailySlotResolution:
    metadata = tuple(
        ContractMetadata(
            row.contract_code, row.product_code, row.underlying_index_code,
            row.delivery_month, row.list_date, row.delist_date,
        )
        for row in rows
    )
    evidence = DailyUniverseEvidence(
        product_code, day, True, tuple(row.contract_code for row in rows), source_export_ref,
    )
    return resolve_daily_slots(product_code, day, metadata, evidence=evidence)
