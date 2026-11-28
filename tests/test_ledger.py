"""Ledger tests: negative knowledge must suppress, not merely report."""

from __future__ import annotations

from pathlib import Path

from body.embodiments.gridworld import GridWorld
from cortex.arbitration.filters import affordance_filter
from cortex.goal import Goal
from cortex.ledger import CapabilityLedger
from substrate.format.substrate import Substrate


def observe_goal() -> Goal:
    return Goal(
        verb="OBSERVE",
        drive="D1",
        value=1.0,
        cost_vector={"compute": 0.002},
        reversibility=1.0,
        latency=1,
        expected_information_gain=1.0,
        target=("grid", 5),
    )


def test_two_failures_suppress_the_verb() -> None:
    ledger = CapabilityLedger()
    body = GridWorld(seed=1)
    assert affordance_filter(observe_goal(), ledger, body) is True

    ledger.record("OBSERVE", False, "OUT_OF_RANGE", 0, {})
    assert affordance_filter(observe_goal(), ledger, body) is True

    ledger.record("OBSERVE", False, "OUT_OF_RANGE", 1, {})
    failure = ledger.recurring_failure("OBSERVE", {})
    assert failure is not None
    assert failure.signature == "OUT_OF_RANGE"
    assert failure.count == 2
    assert affordance_filter(observe_goal(), ledger, body) is False


def test_success_clears_a_recurring_failure() -> None:
    ledger = CapabilityLedger()
    ledger.record("OBSERVE", False, "OUT_OF_RANGE", 0, {})
    ledger.record("OBSERVE", False, "OUT_OF_RANGE", 1, {})
    assert ledger.can("OBSERVE") is False

    ledger.record("OBSERVE", True, "OBSERVED:5", 2, {})
    assert ledger.can("OBSERVE") is True
    assert ledger.recurring_failure("OBSERVE", {}) is None


def test_different_signatures_do_not_add_up() -> None:
    ledger = CapabilityLedger()
    ledger.record("MOVE", False, "BLOCKED", 0, {})
    ledger.record("MOVE", False, "NO_OP", 1, {})
    assert ledger.can("MOVE") is True
    assert ledger.recurring_failure("MOVE", {}) is None


def test_ledger_round_trips_through_the_substrate(tmp_path: Path) -> None:
    path = tmp_path / "ledger"
    substrate = Substrate(path)
    ledger = CapabilityLedger(substrate=substrate)
    ledger.record("MOVE", False, "BLOCKED", 0, {})
    ledger.record("MOVE", False, "BLOCKED", 1, {})

    rebuilt = CapabilityLedger.from_substrate(substrate)
    failure = rebuilt.recurring_failure("MOVE", {})
    assert failure is not None
    assert (failure.signature, failure.tick, failure.count) == ("BLOCKED", 1, 2)
    assert len(rebuilt.attempts("MOVE")) == 2


def test_ledger_records_the_body_clock_not_the_tick_index(tmp_path: Path) -> None:
    path = tmp_path / "ledger"
    substrate = Substrate(path)
    ledger = CapabilityLedger(substrate=substrate)

    ledger.record(
        "MOVE",
        True,
        "MOVED:1,0",
        7,
        {},
        t_mono=3.5,
        t_wall=1_700_000_003.5,
    )

    record = next(r for r in substrate.read_all() if r.kind == "ledger")
    assert record.t_mono == 3.5
    assert record.t_wall == 1_700_000_003.5


def test_session_ledger_timestamps_match_the_tick_snapshot(
    tmp_path: Path, low_power_body: GridWorld
) -> None:
    from runtime.session import run_session

    path = tmp_path / "session"
    run_session(path, low_power_body, 3)
    records = Substrate(path).read_all()
    ticks = {r.payload["tick"]: r for r in records if r.kind == "tick"}
    ledger_records = [r for r in records if r.kind == "ledger"]

    assert ledger_records
    for record in ledger_records:
        tick = ticks[record.payload["tick"]]
        snapshot = tick.payload["snapshot"]
        assert record.t_mono == snapshot["t_mono"]
        assert record.t_wall == snapshot["t_wall"]
    # The body runs at dt=0.5, so a ledger record at tick 1 is stamped 1.0;
    # the point is that the clock, not the index, decides the stamp. Tick 0 is
    # enough to prove the two are not interchangeable.
    assert any(
        record.t_mono != float(record.payload["tick"]) for record in ledger_records
    )
