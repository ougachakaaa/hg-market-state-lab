"""Read the public Case request, result and sample traceability."""

from dataclasses import asdict
from math import isfinite
from typing import cast

from market_research_v2.studies.futures_basis import annualized_basis_distribution as case

from ..models import CheckError, MarketFact, Parameters, Sample, Selection


def select(parameters: Parameters) -> Selection:
    below, above = parameters.threshold_ratios()
    combination = case.Combination(
        id="basis_data_check",
        name="Basis Data Check",
        start_date=parameters.start_date,
        end_date=parameters.end_date,
        min_dte=parameters.min_dte,
        max_dte=parameters.max_dte,
    )
    defaults = case.AnnualizedBasisDistributionRequest((combination,))
    request = case.AnnualizedBasisDistributionRequest(
        combinations=(combination,),
        product=defaults.product if parameters.product is None else (
            cast(case.Product, parameters.product)
        ),
        price_type=defaults.price_type if parameters.price_type is None else (
            cast(case.PriceType, parameters.price_type)
        ),
        chart_mode="kde",
        lower_tail_exclusion_pct=0,
        upper_tail_exclusion_pct=0,
    )
    result = case.execute(request)
    if len(result.combinations) != 1 or result.rate_unit != "decimal_ratio":
        raise CheckError("Case returned an unexpected result shape or rate unit.")
    group = result.combinations[0]
    count = len(result.observations)
    references = group.sample_references
    if (
        group.id != combination.id
        or group.original_sample_count != count
        or group.sample_count != count
        or len(references) != count
        or group.lower_excluded_count != 0
        or group.upper_excluded_count != 0
        or result.lower_tail_exclusion_pct != 0
        or result.upper_tail_exclusion_pct != 0
    ):
        raise CheckError("Case returned incomplete sample traceability.")

    seen_indices: set[int] = set()
    seen_futures: set[MarketFact] = set()
    samples = []
    for reference in references:
        index = reference.observation_index
        if (
            type(index) is not int
            or not 0 <= index < count
            or index in seen_indices
            or reference.selection != "retained"
        ):
            raise CheckError("Case returned an invalid sample reference.")
        seen_indices.add(index)
        observation = result.observations[index]
        rate = observation.annualized_basis_rate
        futures = MarketFact("futures", observation.contract_code, observation.trade_date)
        if futures in seen_futures or not isfinite(rate):
            raise CheckError("Case returned duplicate identities or a non-finite rate.")
        seen_futures.add(futures)
        if (below is not None and rate < below) or (above is not None and rate > above):
            samples.append(Sample(
                asdict(observation),
                result.price_type,
                futures,
                MarketFact("index", observation.underlying_index_code, observation.trade_date),
            ))

    return Selection(result.product, {
        **asdict(parameters),
        "product": result.product,
        "price_type": result.price_type,
        "effective_window": asdict(group.effective_window),
        "below_ratio": below,
        "above_ratio": above,
        "original_sample_count": count,
        "execution_date": result.execution_date,
        "rate_unit": result.rate_unit,
        "case_status": group.status,
    }, tuple(samples))
