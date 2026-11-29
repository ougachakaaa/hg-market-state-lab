"""Adjacent-session Futures Basis contract transitions."""

from dataclasses import replace
from datetime import date, datetime

import pytest

from futures_basis_slot_fixtures import AFTER, daily, metadata, proof
from market_algorithms.futures import SLOTS, SlotResolutionError, resolve_daily_slots
from market_research.descriptive.cases.futures_basis import (
    CandidateSessions,
    detect_contract_transitions,
)

DAY = date(2026, 11, 19)


def sessions(*days: date) -> CandidateSessions:
    return CandidateSessions(days, "synthetic-final-cffex-calendar-export")


@pytest.mark.parametrize("next_day", [date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 30)])
def test_next_candidate_roll_and_identity_across_weekend_or_holiday(next_day: date) -> None:
    old = metadata()
    old = (replace(old[0], delist_date=DAY), *old[1:])
    previous = resolve_daily_slots("IM", DAY, old, evidence=proof(DAY, old))
    new = metadata(AFTER)
    new = (new[0], replace(new[1], list_date=next_day), *new[2:])
    current = resolve_daily_slots("IM", next_day, new, evidence=proof(next_day, new))
    result = detect_contract_transitions("IM", sessions(DAY, next_day), (previous, current))
    assert [t.slot for t in result.transitions] == ["M0", "M1"]
    assert [(t.previous_contract_code, t.contract_code) for t in result.transitions] == [
        ("IM2611.CFX", "IM2612.CFX"),
        ("IM2612.CFX", "IM2701.CFX"),
    ]
    assert previous.mappings[1].contract == current.mappings[0].contract
    for transition in result.transitions:
        assert (transition.product_code, transition.previous_date, transition.trade_date) == (
            "IM",
            DAY,
            next_day,
        )
        assert transition.previous_evidence is previous.evidence
        assert transition.evidence is current.evidence
        assert transition.previous_metadata.contract_code == transition.previous_contract_code
        assert transition.metadata.contract_code == transition.contract_code
    assert result.absence_boundaries == ()


def test_year_rollover_and_all_slot_event_order() -> None:
    a, b, c = date(2026, 12, 30), date(2027, 1, 4), date(2027, 4, 1)
    previous = daily(a, AFTER)
    current = daily(b, ("202701", "202702", "202703", "202706"))
    later = daily(c, ("202704", "202705", "202706", "202709"))
    result = detect_contract_transitions("IM", sessions(a, b, c), (previous, current, later))
    assert [(t.trade_date, t.slot) for t in result.transitions] == [
        (b, "M0"),
        (b, "M1"),
        (c, "M0"),
        (c, "M1"),
        (c, "Q1"),
        (c, "Q2"),
    ]


def test_proven_empty_and_distinct_absence_boundaries() -> None:
    a, b, c, d = (date(2026, 11, n) for n in (16, 17, 18, 19))
    absent = daily(a, ())
    assert len(absent.mappings) == 4
    assert all(m.contract_code is None and m.status == "not_applicable" for m in absent.mappings)
    assert all(m.reason == "no_active_contract" for m in absent.mappings)
    active = daily(b)
    empty = daily(c, ())
    still_empty = daily(d, ())
    result = detect_contract_transitions(
        "IM", sessions(a, b, c, d), (absent, active, empty, still_empty)
    )
    assert result.transitions == ()
    assert [(x.trade_date, x.slot, x.kind) for x in result.absence_boundaries] == [
        *((b, slot, "appeared") for slot in SLOTS),
        *((c, slot, "disappeared") for slot in SLOTS),
    ]
    boundary = result.absence_boundaries[0]
    assert boundary.previous_resolution is absent.mappings[0]
    assert boundary.resolution is active.mappings[0]
    assert boundary.previous_resolution.evidence is absent.evidence
    assert boundary.resolution.evidence is active.evidence


def test_stable_identity_and_per_day_metadata_versions_do_not_roll() -> None:
    next_day = date(2026, 11, 20)
    previous = daily(DAY)
    revised = tuple(replace(c, delist_date=date(2029, 1, 1)) for c in metadata())
    current = resolve_daily_slots("IM", next_day, revised, evidence=proof(next_day, revised))
    result = detect_contract_transitions("IM", sessions(DAY, next_day), (previous, current))
    assert result.transitions == result.absence_boundaries == ()
    assert previous.mappings[0].contract != current.mappings[0].contract
    assert previous.evidence.source_export_ref != current.evidence.source_export_ref


@pytest.mark.parametrize(
    "dates,results",
    [
        ((date(2026, 11, 19), date(2026, 11, 20), date(2026, 11, 23)), (0, 2)),
        ((date(2026, 11, 19), date(2026, 11, 20)), (1, 0)),
        ((date(2026, 11, 19), date(2026, 11, 20)), (0, 2)),
        ((date(2026, 11, 19), date(2026, 11, 19)), (0, 0)),
        ((date(2026, 11, 20), date(2026, 11, 19)), (1, 0)),
        ((datetime(2026, 11, 19),), (0,)),
        ((), (0,)),
    ],
)
def test_candidate_gaps_and_invalid_order_fail_whole_call(
    dates: tuple[date, ...], results: tuple[int, ...]
) -> None:
    available = (daily(DAY), daily(date(2026, 11, 20)), daily(date(2026, 11, 23), AFTER))
    with pytest.raises(SlotResolutionError) as exc:
        detect_contract_transitions("IM", sessions(*dates), tuple(available[i] for i in results))
    assert exc.value.category == "invalid_resolution_sequence"


def test_transition_input_revalidates_caller_constructed_daily_results() -> None:
    original = daily(DAY)
    variants = [
        replace(original, product_code="IF"),
        replace(original, mappings=tuple(reversed(original.mappings))),
        replace(original, mappings=original.mappings[:3]),
        replace(
            original,
            mappings=(
                replace(original.mappings[0], status="not_applicable"),
                *original.mappings[1:],
            ),
        ),
        replace(
            original,
            mappings=(
                replace(
                    original.mappings[0],
                    evidence=replace(original.evidence, source_export_ref="wrong"),
                ),
                *original.mappings[1:],
            ),
        ),
    ]
    for result in variants:
        with pytest.raises(SlotResolutionError):
            detect_contract_transitions("IM", sessions(DAY), (result,))
    with pytest.raises(SlotResolutionError):
        detect_contract_transitions("IM", CandidateSessions((DAY,), ""), (original,))
    with pytest.raises(SlotResolutionError):
        detect_contract_transitions("IM", sessions(DAY), (daily(DAY, product="IF"),))
    assert detect_contract_transitions("IM", sessions(), ()).transitions == ()
    assert detect_contract_transitions("IM", sessions(DAY), (original,)).transitions == ()


def test_mapping_evidence_cannot_exploit_bool_integer_equality() -> None:
    original = daily(DAY)
    bad_evidence = replace(original.evidence, complete=1)  # type: ignore[arg-type]
    tampered = replace(
        original,
        mappings=(replace(original.mappings[0], evidence=bad_evidence), *original.mappings[1:]),
    )
    with pytest.raises(SlotResolutionError, match="invalid mapping evidence"):
        detect_contract_transitions("IM", sessions(DAY), (tampered,))
