"""Ownership, runtime registration and isolation of the public Slot resolver."""

import ast
import tomllib
from pathlib import Path

from market_algorithms import futures
from market_research.descriptive.cases import futures_basis

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "market_algorithms/src/market_algorithms"
SLOT_API = {
    "SLOTS",
    "ContractMetadata",
    "DailySlotResolution",
    "DailyUniverseEvidence",
    "Slot",
    "SlotMapping",
    "SlotResolutionError",
    "resolve_daily_slots",
}


def test_futures_algorithms_have_no_io_or_business_dependencies() -> None:
    allowed = {"dataclasses", "datetime", "math", "typing"}
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name in allowed for alias in node.names), path
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                assert node.module in allowed, path
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"open", "exec", "eval", "__import__"}, path


def test_single_day_api_is_owned_by_the_public_algorithm_boundary() -> None:
    assert futures.DailySlotResolution.__module__ == "market_algorithms.futures.slots"
    assert futures.resolve_daily_slots.__module__ == "market_algorithms.futures.slots"
    assert all(hasattr(futures, name) and not hasattr(futures_basis, name) for name in SLOT_API)
    assert futures_basis.detect_contract_transitions.__module__.endswith(".transitions")

    consumers = ("market_algorithms", "market_backtesting", "market_research", "data_snapshot")
    implementations = [
        path.relative_to(ROOT).as_posix()
        for source in consumers
        for path in (ROOT / source / "src").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef) and node.name == "resolve_daily_slots"
    ]
    assert implementations == ["market_algorithms/src/market_algorithms/futures/slots.py"]


def test_calendar_spread_has_one_public_algorithm_implementation() -> None:
    assert futures.compute_calendar_spread.__module__ == "market_algorithms.futures.calendar_spread"
    consumers = (
        "market_algorithms", "data_snapshot", "market_research", "market_research_v2",
        "market_backtesting", "ui_http",
    )
    implementations = [
        path.relative_to(ROOT).as_posix()
        for source in consumers
        for path in (ROOT / source / "src").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef) and node.name == "compute_calendar_spread"
    ]
    assert implementations == ["market_algorithms/src/market_algorithms/futures/calendar_spread.py"]


def test_root_toolchain_registers_market_algorithms() -> None:
    module = ROOT / "market_algorithms"
    assert not any((module / name).exists() for name in ("pyproject.toml", "poetry.lock", ".venv"))
    tooling = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]
    source, tests = "market_algorithms/src", "market_algorithms/tests"
    assert {"include": "market_algorithms", "from": source} in tooling["poetry"]["packages"]
    pytest = tooling["pytest"]["ini_options"]
    assert tests in pytest["testpaths"]
    assert source in pytest["pythonpath"]
    assert {source, tests} <= set(tooling["ruff"]["src"])
    assert {source, tests} <= set(tooling["mypy"]["files"])
    assert {source, tests} <= set(tooling["mypy"]["mypy_path"])
    assert "market_algorithms" in tooling["ruff"]["lint"]["isort"]["known-first-party"]
