"""Validated, price-free single-day futures Slot resolution."""

from dataclasses import dataclass
from datetime import date
from typing import Literal, NoReturn

Slot = Literal["M0", "M1", "Q1", "Q2"]
SLOTS: tuple[Slot, ...] = ("M0", "M1", "Q1", "Q2")


@dataclass(frozen=True, slots=True)
class ContractMetadata:
    contract_code: str
    product_code: str
    underlying_index_code: str
    delivery_month: str
    list_date: date
    delist_date: date


@dataclass(frozen=True, slots=True)
class DailyUniverseEvidence:
    product_code: str
    trade_date: date
    complete: bool
    active_contract_codes: tuple[str, ...]
    source_export_ref: str


@dataclass(frozen=True, slots=True)
class SlotMapping:
    slot: Slot
    contract: ContractMetadata | None
    evidence: DailyUniverseEvidence
    status: Literal["resolved", "not_applicable"]
    reason: Literal["no_active_contract"] | None

    @property
    def contract_code(self) -> str | None:
        return self.contract.contract_code if self.contract is not None else None


@dataclass(frozen=True, slots=True)
class DailySlotResolution:
    product_code: str
    trade_date: date
    mappings: tuple[SlotMapping, ...]
    evidence: DailyUniverseEvidence


class SlotResolutionError(Exception):
    """Explicit failure retaining the supplied identity and evidence for diagnosis."""

    def __init__(
        self,
        category: str,
        product_code: object,
        trade_date: object,
        reason: str,
        metadata: object,
        evidence: object,
    ) -> None:
        super().__init__(reason)
        self.category = category
        self.product_code = product_code
        self.trade_date = trade_date
        self.reason = reason
        self.metadata = metadata
        self.evidence = evidence


# Consumption of the published Futures FACTS.md mapping, not an instrument registry.
_UNDERLYING = {"IF": "000300.SH", "IH": "000016.SH", "IC": "000905.SH", "IM": "000852.SH"}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def expected_slot_months(
    front_year: int, front_month: int
) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int]]:
    """Return the expected M0, M1, Q1 and Q2 delivery months from a front month."""
    if type(front_year) is not int or not 1 <= front_year <= 9999:
        raise ValueError("front_year: expected calendar year in 1..9999")
    if type(front_month) is not int or not 1 <= front_month <= 12:
        raise ValueError("front_month: expected calendar month in 1..12")

    def year_month(index: int) -> tuple[int, int]:
        year, zero_based_month = divmod(index, 12)
        return year, zero_based_month + 1

    following = front_year * 12 + front_month
    first_quarter = following + (3 - ((following + 1) % 3))
    return (
        (front_year, front_month),
        year_month(following),
        year_month(first_quarter),
        year_month(first_quarter + 3),
    )


def resolve_daily_slots(
    product_code: str,
    trade_date: date,
    contracts: tuple[ContractMetadata, ...],
    *,
    evidence: DailyUniverseEvidence | None,
) -> DailySlotResolution:
    """Resolve one already-proven complete active set; never infer completeness."""

    def fail(category: str, reason: str) -> NoReturn:
        raise SlotResolutionError(category, product_code, trade_date, reason, contracts, evidence)

    if not isinstance(product_code, str) or product_code not in _UNDERLYING:
        fail("invalid_request", "product_code: expected canonical IF/IH/IC/IM")
    if type(trade_date) is not date:
        fail("invalid_request", "trade_date: expected date, not timestamp")
    if evidence is None:
        fail("missing_completeness_evidence", "evidence: complete active-universe proof required")
    if not isinstance(evidence, DailyUniverseEvidence):
        fail("invalid_evidence", "evidence: expected DailyUniverseEvidence")
    if (
        evidence.product_code != product_code
        or type(evidence.trade_date) is not date
        or evidence.trade_date != trade_date
        or evidence.complete is not True
        or not _text(evidence.source_export_ref)
    ):
        fail(
            "invalid_evidence",
            "evidence: wrong product/date, incomplete or missing Export reference",
        )
    codes = evidence.active_contract_codes
    if (
        not isinstance(codes, tuple)
        or any(not _text(code) for code in codes)
        or len(set(codes)) != len(codes)
    ):
        fail("invalid_evidence", "evidence.active_contract_codes: expected unique codes tuple")
    if not isinstance(contracts, tuple):
        fail("invalid_contract_metadata", "contracts: expected immutable metadata tuple")

    seen_codes: set[str] = set()
    months: dict[tuple[int, int], ContractMetadata] = {}
    for index, contract in enumerate(contracts):
        path = f"contracts[{index}]"
        if not isinstance(contract, ContractMetadata):
            fail("invalid_contract_metadata", f"{path}: expected ContractMetadata")
        month = contract.delivery_month
        if (
            not isinstance(month, str)
            or len(month) != 6
            or not month.isascii()
            or not month.isdecimal()
            or not 1 <= int(month[:4]) <= 9999
            or not 1 <= int(month[4:]) <= 12
        ):
            fail("invalid_contract_metadata", f"{path}.delivery_month: expected valid YYYYMM")
        if (
            contract.product_code != product_code
            or contract.underlying_index_code != _UNDERLYING[product_code]
            or contract.contract_code != f"{product_code}{month[2:]}.CFX"
        ):
            fail("invalid_contract_metadata", f"{path}: contract/product/underlying/month conflict")
        if (
            type(contract.list_date) is not date
            or type(contract.delist_date) is not date
            or not contract.list_date <= trade_date <= contract.delist_date
        ):
            fail("invalid_contract_metadata", f"{path}: invalid or inactive inclusive lifecycle")
        if contract.contract_code in seen_codes:
            fail("invalid_contract_metadata", f"{path}.contract_code: duplicate identity")
        seen_codes.add(contract.contract_code)
        maturity = (int(month[:4]), int(month[4:]))
        if maturity in months:
            fail("invalid_contract_metadata", f"{path}.delivery_month: duplicate month")
        months[maturity] = contract
    if seen_codes != set(codes):
        fail("invalid_evidence", "evidence.active_contract_codes: metadata membership mismatch")

    if not contracts:
        return DailySlotResolution(
            product_code,
            trade_date,
            tuple(
                SlotMapping(s, None, evidence, "not_applicable", "no_active_contract")
                for s in SLOTS
            ),
            evidence,
        )
    if len(contracts) != 4:
        fail(
            "invalid_month_structure", "contracts: nonempty active set must contain four contracts"
        )
    ordered = sorted(months)
    if tuple(ordered) != expected_slot_months(*ordered[0]):
        fail(
            "invalid_month_structure",
            "delivery_month: expected consecutive near and next two quarters",
        )
    return DailySlotResolution(
        product_code,
        trade_date,
        tuple(
            SlotMapping(slot, months[month], evidence, "resolved", None)
            for slot, month in zip(SLOTS, ordered, strict=True)
        ),
        evidence,
    )
