"""Limits shared by research validation, market preparation and HTTP delivery."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ResourceLimits:
    max_groups: int = 8
    max_window_calendar_days: int = 732
    max_entry_conditions: int = 4
    max_lookback_trading_days: int = 252
    max_warmup_calendar_days: int = 550
    max_option_records: int = 250_000
    max_candidate_checks: int = 1_000_000
    max_qualified_coordinates: int = 200_000
    max_http_body_bytes: int = 64 * 1024
    default_detail_limit: int = 10
    max_detail_limit: int = 100
    max_bins: int = 20


LIMITS = ResourceLimits()
