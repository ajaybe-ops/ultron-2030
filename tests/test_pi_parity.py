"""The Pi rig: port compliance, graceful degradation, and parity with the grid.

Parity here means two different things, and both are tested:

* the same readings must fuse to the same bytes, whichever adapter produced
  them, because the core is not allowed to care which body it is driving;
* the same command against the same margins must produce the same refusal
  record, because the refusal layer is embodiment-agnostic too.

The rig is built with injected sensors, so these tests run on a laptop. The
hardware path is exercised only for "does not raise when the packages are
missing", which is the path every CI runner takes.
"""

from __future__ import annotations

from body.embodiments import GridWorld, PiRig
from body.embodiments.gridworld import PROXIMITY_SLOT
from body.port import Body
from body.types import Margins, Snapshot
from cortex.goal import Goal
from cortex.intention.lease import intention_for_goal
from cortex.selfmodel import SelfModel
from negotiation import Command, Decision, RefusalState, decide, pressures_from_margins
from sensorium.fusion import GridWorldBundle, fuse


def _goal(verb: str = "MOVE") -> Goal:
    return Goal(
        verb=verb,
        drive="D2",
        value=0.8,
        cost_vector={"power": 0.001},
        reversibility=1.0,
        latency=2,
        expected_information_gain=0.2,
        target=("channel", 0),
    )


def _intention(verb: str = "MOVE"):
    return intention_for_goal(_goal(verb), 0)


def _model_with(verb: str) -> SelfModel:
    model = SelfModel()
    model.record(verb, True, "", 0)
    return model


def _mirror_rig(grid: GridWorld, snapshot: Snapshot) -> PiRig:
    """A rig fed the grid's own readings, so fusion can be compared exactly."""
    vision = [
        float(cell.value)
        for cell in snapshot.cells
        if cell.frame == "grid" and cell.freshness > 0.0
    ]
    proximity = snapshot.cell("proximity", PROXIMITY_SLOT).value
    return PiRig(
        seed=grid.seed,
        body_id=grid.body_id,
        t_wall0=grid.t_wall0,
        dt=grid.dt,
        sensors=("camera", "pir"),
        camera=vision,
        pir=proximity,
        residual=snapshot.residual,
    )


def test_pi_rig_satisfies_the_body_port() -> None:
    rig = PiRig(seed=4)

    assert isinstance(rig, Body)
    snapshot = rig.sense()
    assert isinstance(snapshot, Snapshot)
    assert snapshot.body_id == "rig-pi-0"
    assert snapshot.seq == 0
    assert snapshot.t_mono == 0.0
    assert snapshot.width == 5
    assert len(snapshot.residual) == snapshot.width
    assert {cell.frame for cell in snapshot.cells} == {"channel"}


def test_pi_and_gridworld_fuse_identical_readings_to_identical_bytes() -> None:
    grid = GridWorld(seed=7, body_id="parity-0", t_wall0=1_700_000_000.0)
    grid_snapshot = grid.sense()
    rig = _mirror_rig(grid, grid_snapshot)

    left = fuse(GridWorldBundle.from_snapshot(grid_snapshot, grid.margins()))
    right = fuse(rig.bundle())

    assert left.channels == right.channels
    assert left.mask == right.mask
    assert left.canonical_bytes() == right.canonical_bytes()


def test_pi_and_gridworld_refuse_the_same_command_identically() -> None:
    grid = GridWorld(seed=7)
    grid.disable_sensor("proximity")
    rig = PiRig(sensors=())

    assert grid.margins() == rig.margins()
    assert "sensor_liveness" in grid.margins().below_floor()

    command = Command("MOVE", cost={"power": 0.01}, tick=5)
    model = _model_with("MOVE").snapshot(0)
    grid_decision = decide(
        _intention("MOVE"),
        command,
        model,
        pressures_from_margins(grid.margins()),
    )
    rig_decision = decide(
        _intention("MOVE"),
        command,
        model,
        pressures_from_margins(rig.margins()),
    )

    assert grid_decision.outcome is Decision.REFUSE_WITH_REASON
    assert rig_decision.outcome is Decision.REFUSE_WITH_REASON
    assert grid_decision.state is RefusalState.REFUSING
    assert rig_decision.state is RefusalState.REFUSING
    assert grid_decision.record.evidence["margin"] == "sensor_liveness"
    assert (
        grid_decision.record.canonical_bytes()
        == rig_decision.record.canonical_bytes()
    )


def test_missing_camera_degrades_without_raising() -> None:
    rig = PiRig(sensors=("camera", "pir", "mic"))
    rig.disable_sensor("camera")

    snapshot = rig.sense()
    occupancy = snapshot.cell("channel", 0)

    assert occupancy.freshness == 0.0
    assert occupancy.modality_mask == 0
    assert occupancy.var > 0.0004
    assert rig.margins().sensor_liveness < 1.0
    assert "OBSERVE" not in {a.verb for a in rig.declare_affordances()}


def test_observe_without_a_camera_fails_and_does_not_advance_the_clock() -> None:
    rig = PiRig(sensors=("pir",))

    result = rig.actuate({"verb": "OBSERVE"})

    assert result.ok is False
    assert result.detail == "SENSOR_MISSING"
    assert rig.tick == 0
    assert result.margin_delta == {}


def test_unknown_verb_does_not_advance_the_clock() -> None:
    rig = PiRig()

    result = rig.actuate({"verb": "FLY", "altitude": 10})

    assert result.ok is False
    assert result.detail == "UNKNOWN_VERB"
    assert rig.tick == 0
    assert rig.margins() == PiRig().margins()


def test_step_returns_the_result_then_the_snapshot() -> None:
    rig = PiRig(seed=2)
    result, snapshot = rig.step({"verb": "MOVE", "dx": 1, "dy": 0})

    assert result.ok is True
    assert result.detail == "MOVED:1,0"
    assert snapshot.seq == 1
    assert snapshot.t_mono == rig.dt


def test_state_round_trips_byte_identically() -> None:
    rig = PiRig(seed=9, body_id="rig-pi-9")
    rig.actuate({"verb": "MOVE", "dx": 1, "dy": 1})
    rig.actuate({"verb": "REST"})
    # Capture before sensing: replay hands a fresh body the pre-sense state and
    # lets it compute the snapshot itself.
    state = rig.state_dict()
    recorded = rig.sense()

    clone = PiRig.from_state(state)

    assert clone.margins() == rig.margins()
    assert clone.state_dict() == state
    assert clone.sense().canonical_bytes() == recorded.canonical_bytes()


def test_hardware_dependencies_are_optional() -> None:
    available = PiRig.hardware_available()

    assert set(available) == {"picamera2", "RPi.GPIO"}
    assert all(isinstance(value, bool) for value in available.values())
    # Constructing a hardware rig on a laptop must not raise; it must report
    # what is missing instead.
    rig = PiRig(hardware=True)
    assert isinstance(rig.margins(), Margins)
    assert isinstance(rig.sense(), Snapshot)
