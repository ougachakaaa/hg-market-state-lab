"""Price-free, deterministic maturity and completeness resolution."""

import inspect
from dataclasses import FrozenInstanceError, fields, replace
from datetime import date, datetime
from typing import Any

import pytest

from futures_basis_slot_fixtures import AFTER, BEFORE, MARCH, metadata, proof
from market_algorithms.futures import (
    SLOTS,
    ContractMetadata,
    DailyUniverseEvidence,
    SlotResolutionError,
    expected_slot_months,
    resolve_daily_slots,
)

DAY = date(2026, 11, 19)


@pytest.mark.parametrize("months", [BEFORE, AFTER, MARCH])
@pytest.mark.parametrize("product", ["IF", "IH", "IC", "IM"])
def test_fixed_maturity_examples_and_products(months: tuple[str, ...], product: str) -> None:
    contracts = tuple(reversed(metadata(months, product)))
    evidence = proof(DAY, contracts, product)
    result = resolve_daily_slots(product, DAY, contracts, evidence=evidence)
    assert tuple(m.slot for m in result.mappings) == SLOTS
    assert tuple(m.contract.delivery_month for m in result.mappings if m.contract) == months
    assert tuple(m.contract_code for m in result.mappings) == tuple(
        f"{product}{month[2:]}.CFX" for month in months
    )
    assert all(m.status == "resolved" and m.reason is None for m in result.mappings)
    assert all(m.evidence is evidence and m.contract in contracts for m in result.mappings)
    assert result.evidence is evidence
    assert result == resolve_daily_slots(product, DAY, contracts, evidence=evidence)
    assert contracts == tuple(reversed(metadata(months, product)))
    with pytest.raises(FrozenInstanceError):
        result.trade_date = date(2026, 1, 1)  # type: ignore[misc]


def test_expiry_inclusive_and_listing_boundary_without_expiry_formula() -> None:
    # Synthetic Thursday expiry/listing: do not use a Friday formula.
    old = metadata()
    old = (replace(old[0], list_date=DAY, delist_date=DAY), *old[1:])
    result = resolve_daily_slots("IM", DAY, old, evidence=proof(DAY, old))
    assert result.mappings[0].contract is old[0]
    tomorrow = date(2026, 11, 20)
    with pytest.raises(SlotResolutionError, match="inactive inclusive lifecycle"):
        resolve_daily_slots("IM", tomorrow, old, evidence=proof(tomorrow, old))
    before_listing = (replace(old[0], list_date=tomorrow, delist_date=tomorrow), *old[1:])
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, before_listing, evidence=proof(DAY, before_listing))


@pytest.mark.parametrize("complete", [False, 1, "true", None])
def test_incomplete_or_untyped_proof_is_not_empty_proof(complete: Any) -> None:
    evidence = replace(proof(DAY, ()), complete=complete)
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots("IM", DAY, (), evidence=evidence)
    assert exc.value.category == "invalid_evidence"
    assert exc.value.evidence is evidence
    assert exc.value.metadata == ()


def test_missing_proof_is_explicit_failure_with_identity() -> None:
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots("IM", DAY, (), evidence=None)
    assert exc.value.category == "missing_completeness_evidence"
    assert (exc.value.product_code, exc.value.trade_date) == ("IM", DAY)


@pytest.mark.parametrize(
    "changes",
    [
        {"product_code": "IF"},
        {"trade_date": date(2026, 11, 20)},
        {"trade_date": datetime(2026, 11, 19)},
        {"source_export_ref": ""},
        {"active_contract_codes": ()},
        {"active_contract_codes": ("IM2611.CFX",) * 4},
        {"active_contract_codes": ["IM2611.CFX"]},
        {"active_contract_codes": ([],)},
    ],
)
def test_bad_evidence_association(changes: dict[str, Any]) -> None:
    contracts = metadata()
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots(
            "IM", DAY, contracts, evidence=replace(proof(DAY, contracts), **changes)
        )
    assert exc.value.category == "invalid_evidence"


@pytest.mark.parametrize(
    "changes",
    [
        {"contract_code": "IML.CFX"},
        {"contract_code": "IM2610.CFX"},
        {"product_code": "IF"},
        {"underlying_index_code": "000300.SH"},
        {"delivery_month": "202613"},
        {"delivery_month": "202600"},
        {"delivery_month": "000011"},
        {"delivery_month": "２０２６１１"},
        {"delivery_month": 202611},
        {"delivery_month": "2026-11"},
        {"list_date": date(2026, 11, 20)},
        {"delist_date": date(2026, 11, 18)},
        {"list_date": datetime(2025, 1, 1)},
        {"delist_date": datetime(2028, 12, 31)},
        {"list_date": date(2029, 1, 1), "delist_date": date(2025, 1, 1)},
    ],
)
def test_invalid_metadata(changes: dict[str, Any]) -> None:
    contracts = metadata()
    contracts = (replace(contracts[0], **changes), *contracts[1:])
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots("IM", DAY, contracts, evidence=proof(DAY, contracts))
    assert exc.value.category == "invalid_contract_metadata"
    assert "contracts[0]" in exc.value.reason
    assert exc.value.metadata is contracts


@pytest.mark.parametrize(
    "months",
    [
        BEFORE[:3],
        (*BEFORE, "202709"),
        ("202611", "202701", "202703", "202706"),
        ("202611", "202612", "202706", "202709"),
        ("202603", "202604", "202605", "202609"),
        ("202603", "202604", "202606", "202612"),
    ],
)
def test_no_month_structure_fallback(months: tuple[str, ...]) -> None:
    contracts = metadata(months)
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots("IM", DAY, contracts, evidence=proof(DAY, contracts))
    assert exc.value.category == "invalid_month_structure"


def test_duplicate_contracts_and_months_are_never_deduplicated() -> None:
    contracts = metadata()
    duplicate = (contracts[0], contracts[0], *contracts[2:])
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, duplicate, evidence=proof(DAY, duplicate))
    # Even an asserted unique proof cannot hide duplicate metadata.
    with pytest.raises(SlotResolutionError, match="duplicate identity"):
        resolve_daily_slots("IM", DAY, duplicate, evidence=proof(DAY, contracts))
    bad_month = (contracts[0], replace(contracts[1], delivery_month="202611"), *contracts[2:])
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, bad_month, evidence=proof(DAY, bad_month))


@pytest.mark.parametrize(
    "product,day", [("im", DAY), ("XX", DAY), ([], DAY), ("IM", datetime(2026, 11, 19))]
)
def test_invalid_request(product: Any, day: Any) -> None:
    with pytest.raises(SlotResolutionError) as exc:
        resolve_daily_slots(product, day, (), evidence=None)
    assert exc.value.category == "invalid_request"


def test_bad_carrier_types_fail_explicitly() -> None:
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, metadata(), evidence=True)  # type: ignore[arg-type]
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, list(metadata()), evidence=proof(DAY, metadata()))  # type: ignore[arg-type]
    with pytest.raises(SlotResolutionError):
        resolve_daily_slots("IM", DAY, (None,), evidence=proof(DAY, metadata()))  # type: ignore[arg-type]


def test_quotes_volume_and_open_interest_are_outside_the_resolver() -> None:
    contracts = metadata()
    evidence = proof(DAY, contracts)
    variants: tuple[dict[str, Any], ...] = (
        {},
        {"close": None, "volume": 0, "open_interest": 0},
        {"close": 1234.0, "volume": 100000, "open_interest": 250000},
    )
    outcomes = []
    for quotes in variants:
        synthetic_day: dict[str, Any] = {
            "metadata": contracts,
            "evidence": evidence,
            "quotes": quotes,
        }
        outcomes.append(
            resolve_daily_slots(
                "IM", DAY, synthetic_day["metadata"], evidence=synthetic_day["evidence"]
            )
        )
    assert outcomes[0] == outcomes[1] == outcomes[2]
    assert tuple(inspect.signature(resolve_daily_slots).parameters) == (
        "product_code",
        "trade_date",
        "contracts",
        "evidence",
    )
    assert {f.name for f in fields(ContractMetadata)} == {
        "contract_code",
        "product_code",
        "underlying_index_code",
        "delivery_month",
        "list_date",
        "delist_date",
    }
    assert {f.name for f in fields(DailyUniverseEvidence)} == {
        "product_code",
        "trade_date",
        "complete",
        "active_contract_codes",
        "source_export_ref",
    }


def test_expected_slot_months_preserves_near_quarter_overlap_and_year_rollover() -> None:
    assert expected_slot_months(2026, 11) == ((2026, 11), (2026, 12), (2027, 3), (2027, 6))
    assert expected_slot_months(2026, 12) == ((2026, 12), (2027, 1), (2027, 3), (2027, 6))
    assert expected_slot_months(2026, 3) == ((2026, 3), (2026, 4), (2026, 6), (2026, 9))


@pytest.mark.parametrize(("year", "month"), [(0, 1), (10000, 1), (2026, 0), (2026, 13), (True, 1)])
def test_expected_slot_months_rejects_invalid_front_month(year: int, month: int) -> None:
    with pytest.raises(ValueError, match="front_"):
        expected_slot_months(year, month)
