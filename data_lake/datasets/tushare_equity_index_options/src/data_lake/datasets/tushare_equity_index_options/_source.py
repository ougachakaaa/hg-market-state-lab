"""Dataset Source adapter: provider requests, pagination and target partitioning."""

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from data_lake._serialization import Json
from data_lake.domain import ExecutionFailure, Unit
from data_lake.providers.tushare import Executor
from data_lake.providers.tushare._executor import CancellableExecutor

from ._domain import (
    LISTING_DATES,
    UNDERLYING,
    ContractIndex,
    check_listing,
    contract_identity,
    day,
    fail,
    freeze_catalog,
    identity,
    normalize_daily,
    reconcile_catalog,
)


def rows(response: Any) -> list[dict[str, Any]]:
    try:
        result = response.to_dict(orient="records")
    except Exception:
        return fail("Source response cannot be partitioned")
    if not isinstance(result, list) or any(not isinstance(row, dict) for row in result):
        fail("Source response cannot be partitioned")
    return result


def fetch_page(
    executor: Executor, endpoint: str, offset: int, limit: int, params: dict[str, object]
) -> list[dict[str, Any]]:
    try:
        page = rows(executor.call(endpoint, offset=offset, limit=limit, **params))
    except ExecutionFailure as exc:
        selectors = " ".join(
            f"{key}={params[key]}"
            for key in ("opt_code", "start_date", "end_date")
            if key in params
        )
        raise ExecutionFailure(
            f"{exc.reason}; endpoint={endpoint} offset={offset} {selectors}".rstrip(), exc.code
        ) from None
    if len(page) > limit:
        fail(f"Source exceeded page limit; endpoint={endpoint} offset={offset}")
    return page


def exhaust(
    executor: Executor,
    endpoint: str,
    *,
    limit: int = 4000,
    verify_boundaries: bool = False,
    **params: object,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen_pages: set[str] = set()
    page_bound = 256 if verify_boundaries else 10000
    for _ in range(page_bound):
        offset = len(result)
        page = fetch_page(executor, endpoint, offset, limit, params)
        if verify_boundaries and offset:
            overlap = fetch_page(executor, endpoint, offset - 1, 2, params)
            expected = [result[-1], *page[:1]]
            if [row.get("ts_code") for row in overlap] != [row.get("ts_code") for row in expected]:
                fail(f"Inconsistent catalog page boundary; endpoint={endpoint} offset={offset}")
        if not page:
            return result
        signature = repr(page)
        if signature in seen_pages:
            fail(f"Source pagination repeated a page; endpoint={endpoint} offset={offset}")
        seen_pages.add(signature)
        result.extend(page)
    return fail(f"Source page bound reached; endpoint={endpoint} offset={len(result)}")


BASIC_FIELDS = (
    "ts_code,symbol,name,exchange,opt_code,opt_type,exercise_type,per_unit,"
    "opt_multiplier,quote_unit,s_month,maturity_date,exercise_price,call_put,"
    "list_date,delist_date,last_edate,last_ddate"
)


DAILY_FIELDS = (
    "ts_code,trade_date,exchange,pre_settle,pre_close,open,high,low,close,settle,vol,amount,oi"
)


class DailySource:
    def __init__(self, executor: Executor) -> None:
        self.executor = CancellableExecutor(executor)
        self.catalog: dict[str, dict[str, dict[str, Any]]] | None = None
        self.catalog_error: ExecutionFailure | None = None
        self.product_errors: dict[str, ExecutionFailure] = {}
        self.unrelated: set[str] = set()
        self.bases: dict[str, dict[str, Json]] = {}
        self.indices: dict[str, ContractIndex] = {}

    def cancel(self) -> None:
        self.executor.cancel()

    def _load_catalog(self, products: set[str]) -> None:
        if self.catalog_error is not None:
            raise self.catalog_error
        if self.catalog is None:
            try:
                raw = exhaust(
                    self.executor,
                    "opt_basic",
                    exchange="CFFEX",
                    fields=BASIC_FIELDS,
                    verify_boundaries=True,
                )
                if not raw:
                    fail("Empty CFFEX catalog response; endpoint=opt_basic offset=0")
                catalog, self.product_errors = reconcile_catalog(raw, unrelated=self.unrelated)
            except ExecutionFailure as exc:
                self.catalog_error = exc
                raise
            self.catalog = {product: {} for product in UNDERLYING}
            for meta in catalog:
                self.catalog[meta["product_code"]][meta["contract_code"]] = meta

        for product in sorted(products - self.bases.keys() - self.product_errors.keys()):
            try:
                catalog = self._verify_product(product, self.catalog[product])
            except ExecutionFailure as exc:
                self.product_errors[product] = ExecutionFailure(
                    f"{exc.reason}; product={product}", exc.code
                )
                continue
            self.bases[product] = freeze_catalog(catalog)
            self.indices[product] = ContractIndex(catalog)

    def _verify_product(
        self, product: str, exchange_catalog: dict[str, dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        opt_code = "OP" + UNDERLYING[product]
        raw = exhaust(
            self.executor,
            "opt_basic",
            exchange="CFFEX",
            opt_code=opt_code,
            fields=BASIC_FIELDS,
            limit=1500,
            verify_boundaries=True,
        )
        if not raw:
            fail("Empty product catalog response; endpoint=opt_basic offset=0")
        normalized, errors = reconcile_catalog(raw)
        if errors:
            raise errors.get(product) or next(iter(errors.values()))
        if len(normalized) != len(raw) or any(
            meta["product_code"] != product for meta in normalized
        ):
            fail("Catalog product filter returned unrelated contracts")
        partition = {meta["contract_code"]: meta for meta in normalized}
        missing = exchange_catalog.keys() - partition.keys()
        extra = partition.keys() - exchange_catalog.keys()
        changed = sorted(
            code
            for code in partition.keys() & exchange_catalog.keys()
            if partition[code] != exchange_catalog[code]
        )
        if missing or extra or changed:
            fail(
                f"Catalog paths disagree; partition_missing={len(missing)} {sorted(missing)[:3]} "
                f"partition_extra={len(extra)} {sorted(extra)[:3]} "
                f"metadata_conflicts={len(changed)} {changed[:3]}"
            )
        check_listing(product, exchange_catalog)
        return exchange_catalog

    def fetch(self, units: tuple[Unit, ...]) -> dict[str, object]:
        identities = {unit.key: identity(unit) for unit in units}
        self._load_catalog({product for product, _ in identities.values()})
        active = {
            key: pair for key, pair in identities.items() if pair[0] not in self.product_errors
        }
        results: dict[str, object] = {
            key: self.product_errors[product]
            for key, (product, _) in identities.items()
            if key not in active
        }
        if not active:
            return results
        days = sorted({target for _, target in active.values()})
        try:
            response = exhaust(
                self.executor,
                "opt_daily",
                exchange="CFFEX",
                start_date=days[0].strftime("%Y%m%d"),
                end_date=days[-1].strftime("%Y%m%d"),
                fields=DAILY_FIELDS,
            )
        except ExecutionFailure as exc:
            results.update(dict.fromkeys(active, exc))
            return results
        selected_days = {target.isoformat(): target for target in days}
        partitions: dict[tuple[str, date], list[dict[str, Any]]] = {
            pair: [] for pair in active.values()
        }
        errors = self._partition(response, selected_days, partitions)
        for unit in units:
            if unit.key not in active:
                continue
            product, target = active[unit.key]
            try:
                if (product, target) in errors:
                    raise errors[product, target]
                expected = self.indices[product].at(target)
                if not expected and target.isoformat() >= LISTING_DATES[product]:
                    fail(
                        "Catalog has no active contract after listing;"
                        f" product={product} date={target}"
                    )
                results[unit.key] = normalize_daily(
                    unit, partitions[product, target], expected, self.bases[product]
                )
            except ExecutionFailure as exc:
                results[unit.key] = exc
        return results

    def _partition(
        self,
        response: list[dict[str, Any]],
        selected_days: dict[str, date],
        partitions: dict[tuple[str, date], list[dict[str, Any]]],
    ) -> dict[tuple[str, date], ExecutionFailure]:
        errors: dict[tuple[str, date], ExecutionFailure] = {}
        selected_products = {product for product, _ in partitions}
        for raw in response:
            try:
                source_day = day(raw.get("trade_date"))
            except ExecutionFailure:
                source_day = None
            target = selected_days.get(source_day) if source_day is not None else None
            if source_day is not None and target is None:
                continue

            code = raw.get("ts_code")
            match = contract_identity(code)
            exchange_valid = raw.get("exchange") == "CFFEX"
            product = match[1] if match else None
            if match and exchange_valid:
                if code in self.unrelated:
                    continue
                if product in UNDERLYING and target is not None:
                    key = product, target
                    if key in partitions:
                        partitions[key].append(raw)
                    continue

            prefix = re.match(r"^[A-Z]+", code) if isinstance(code, str) else None
            candidate = prefix[0] if prefix and prefix[0] in UNDERLYING else None
            if not match and candidate not in selected_products:
                # A broken code alone cannot rule out the selected products.
                candidate = None
            for key in partitions:
                product, day_to_fail = key
                if (target is not None and target != day_to_fail) or (
                    candidate and product != candidate
                ):
                    continue
                kind = (
                    "Invalid daily trade date"
                    if source_day is None
                    else "Unclassifiable daily contract"
                )
                context = f"; product={product} date={day_to_fail}"
                if match:
                    context += f" contract={code}"
                errors.setdefault(key, ExecutionFailure(kind + context, "completeness"))
        return errors


def batches(units: tuple[Unit, ...]) -> Iterable[tuple[Unit, ...]]:
    grouped: dict[date, list[Unit]] = {}
    for unit in units:
        _, target = identity(unit)
        grouped.setdefault(target, []).append(unit)
    window: list[date] = []
    for target_day in sorted(grouped):
        if window and (len(window) == 3 or (target_day - window[0]).days >= 31):
            yield tuple(unit for target in window for unit in grouped[target])
            window.clear()
        window.append(target_day)
    if window:
        yield tuple(unit for target in window for unit in grouped[target])
