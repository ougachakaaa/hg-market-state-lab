"""Immutable Futures Basis transition evidence and results."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from market_algorithms.futures import ContractMetadata, DailyUniverseEvidence, Slot, SlotMapping


@dataclass(frozen=True, slots=True)
class CandidateSessions:
    dates: tuple[date, ...]
    calendar_export_ref: str


@dataclass(frozen=True, slots=True)
class ContractTransition:
    product_code: str
    slot: Slot
    previous_date: date
    trade_date: date
    previous_contract_code: str
    contract_code: str
    previous_metadata: ContractMetadata
    metadata: ContractMetadata
    previous_evidence: DailyUniverseEvidence
    evidence: DailyUniverseEvidence


@dataclass(frozen=True, slots=True)
class AbsenceBoundary:
    product_code: str
    slot: Slot
    previous_date: date
    trade_date: date
    kind: Literal["appeared", "disappeared"]
    previous_resolution: SlotMapping
    resolution: SlotMapping


@dataclass(frozen=True, slots=True)
class TransitionResult:
    product_code: str
    candidate_sessions: CandidateSessions
    transitions: tuple[ContractTransition, ...]
    absence_boundaries: tuple[AbsenceBoundary, ...]
