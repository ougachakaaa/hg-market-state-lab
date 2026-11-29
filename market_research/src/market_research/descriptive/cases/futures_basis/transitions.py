"""Adjacent CFFEX session identity changes for Futures Basis."""

from datetime import date
from typing import NoReturn

from market_algorithms.futures import (
    DailySlotResolution,
    DailyUniverseEvidence,
    SlotMapping,
    SlotResolutionError,
    resolve_daily_slots,
)

from .inputs import UNDERLYING
from .models import AbsenceBoundary, CandidateSessions, ContractTransition, TransitionResult


def detect_contract_transitions(
    product_code: str,
    candidate_sessions: CandidateSessions,
    resolutions: tuple[DailySlotResolution, ...],
) -> TransitionResult:
    """Require all candidates; report real changes separately from proven absence."""

    def fail(reason: str, day: object = None) -> NoReturn:
        raise SlotResolutionError(
            "invalid_resolution_sequence",
            product_code,
            day,
            reason,
            resolutions,
            candidate_sessions,
        )

    if not isinstance(product_code, str) or product_code not in UNDERLYING:
        fail("product_code: expected canonical IF/IH/IC/IM")
    if (
        not isinstance(candidate_sessions, CandidateSessions)
        or not isinstance(candidate_sessions.dates, tuple)
        or not isinstance(candidate_sessions.calendar_export_ref, str)
        or not candidate_sessions.calendar_export_ref
    ):
        fail("candidate_sessions: complete validated CFFEX dates and Calendar reference required")
    dates = candidate_sessions.dates
    if any(type(d) is not date for d in dates) or any(
        a >= b for a, b in zip(dates, dates[1:], strict=False)
    ):
        fail("candidate_sessions.dates: expected strictly increasing unique dates")
    if not isinstance(resolutions, tuple) or len(resolutions) != len(dates):
        fail("resolutions: exactly one result per CFFEX candidate required")
    # Validate the entire sequence before deriving any event, including public
    # dataclasses constructed manually or replaced by a caller.
    for index, (day, result) in enumerate(zip(dates, resolutions, strict=True)):
        if (
            not isinstance(result, DailySlotResolution)
            or result.product_code != product_code
            or type(result.trade_date) is not date
            or result.trade_date != day
            or not isinstance(result.mappings, tuple)
            or any(not isinstance(m, SlotMapping) for m in result.mappings)
        ):
            fail(f"resolutions[{index}]: invalid product/date/mappings", day)
        canonical = resolve_daily_slots(
            product_code,
            day,
            tuple(m.contract for m in result.mappings if m.contract is not None),
            evidence=result.evidence,
        )
        if any(
            not isinstance(m.evidence, DailyUniverseEvidence)
            or m.evidence.complete is not True
            or type(m.evidence.trade_date) is not date
            for m in result.mappings
        ):
            fail(f"resolutions[{index}]: invalid mapping evidence", day)
        if result != canonical:
            fail(
                f"resolutions[{index}]: mappings/status/evidence differ from resolved universe", day
            )

    transitions: list[ContractTransition] = []
    boundaries: list[AbsenceBoundary] = []
    for previous, current in zip(resolutions, resolutions[1:], strict=False):
        for old, new in zip(previous.mappings, current.mappings, strict=True):
            if old.contract is not None and new.contract is not None:
                if old.contract.contract_code != new.contract.contract_code:
                    transitions.append(
                        ContractTransition(
                            product_code,
                            new.slot,
                            previous.trade_date,
                            current.trade_date,
                            old.contract.contract_code,
                            new.contract.contract_code,
                            old.contract,
                            new.contract,
                            old.evidence,
                            new.evidence,
                        )
                    )
            elif (old.contract is None) != (new.contract is None):
                boundaries.append(
                    AbsenceBoundary(
                        product_code,
                        new.slot,
                        previous.trade_date,
                        current.trade_date,
                        "appeared" if old.contract is None else "disappeared",
                        old,
                        new,
                    )
                )
    return TransitionResult(product_code, candidate_sessions, tuple(transitions), tuple(boundaries))
