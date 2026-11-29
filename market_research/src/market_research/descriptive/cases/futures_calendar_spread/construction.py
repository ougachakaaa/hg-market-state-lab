"""Project DataSnapshot Pair-day facts into the historical ObservationSet."""

from data_snapshot.products.futures_calendar_spread import (
    PreparedCalendarSpreadInputs,
    SpreadDayConstructionError,
    construct_spread_days,
)

from .observations import CalendarSpreadObservationSet, ObservationConstructionError


def construct_observations(
    prepared_inputs: PreparedCalendarSpreadInputs,
) -> CalendarSpreadObservationSet:
    try:
        result = construct_spread_days(prepared_inputs)
    except SpreadDayConstructionError as exc:
        raise ObservationConstructionError(
            exc.category, exc.dependency, str(exc), exc.prepared_inputs,
            exc.trade_date, exc.near_slot, exc.far_slot,
        ) from exc
    return CalendarSpreadObservationSet(result.prepared_inputs, result.days, result.accounting)
