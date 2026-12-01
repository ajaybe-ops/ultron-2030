"""The Raspberry Pi rig: a physical body behind the same four-method port.

The rig is the second embodiment. It is deliberately boring: a camera, a PIR
sensor, a microphone, and two motors. It produces the same five named channels
as the gridworld, so the core cannot tell which body it is driving.

Hardware is optional. `picamera2` and `RPi.GPIO` are imported behind
`try/except ImportError`; when either is absent the corresponding sensor is
marked missing, its channel decays instead of disappearing, and
`Margins.sensor_liveness` falls. Nothing raises. A rig with no camera is still a
rig; it is a rig that cannot see.

The simulated mode exists so the port can be exercised on a laptop. It is
labelled as simulated in `state_dict()` and never claims to be hardware.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from body.port import Body
from body.types import (
    Affordance,
    ActionResult,
    Cell,
    Margins,
    Snapshot,
    modality_bit,
)
from sensorium.fusion.bundle import (
    CHANNELS,
    CHANNEL_MODALITY,
    Reading,
    StaticBundle,
)

try:  # pragma: no cover - depends on the host
    from picamera2 import Picamera2 as _Picamera2
except ImportError:  # pragma: no cover - the normal laptop path
    _Picamera2 = None

try:  # pragma: no cover - depends on the host
    import RPi.GPIO as _GPIO
except ImportError:  # pragma: no cover - the normal laptop path
    _GPIO = None

__all__ = [
    "CHANNEL_FRAME",
    "DEFAULT_SENSORS",
    "PiRig",
    "SENSOR_VARIANCE",
    "STATE_KIND",
]

STATE_KIND = "rig-pi-1"
CHANNEL_FRAME = "channel"

#: The sensors a rig may declare. Order is the order of the liveness fraction.
DEFAULT_SENSORS: tuple[str, ...] = ("camera", "pir", "mic")

#: Per-sensor observation variance. Camera is sharpest; audio is noisiest.
SENSOR_VARIANCE: dict[str, float] = {
    "camera": 0.0004,
    "pir": 0.0009,
    "mic": 0.0025,
}

#: Which sensor feeds each named channel. `surprise` and `viability` are
#: derived: surprise from the residual, viability from the margins.
_CHANNEL_SENSOR: dict[str, str | None] = {
    "occupancy": "camera",
    "surprise": None,
    "viability": None,
    "presence": "pir",
    "audio": "mic",
}

_PRIOR_VALUE = 0.5
_PRIOR_VAR = 0.25
_PRIOR_FRESHNESS = 0.0
_UNOBSERVED_DECAY = 0.82
_UNOBSERVED_VAR_GROWTH = 1.12
_UNOBSERVED_VAR_BIAS = 0.004
_VAR_CEILING = 0.25
_MASK = (1 << 64) - 1
_SYNTHETIC_PIXELS = 16


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return float(sum(values) / len(values))


def _mix(seed: int, *parts: int) -> int:
    """Deterministic 64-bit mix; the stand-in for a seeded RNG."""
    h = (1469598103934665603 ^ (int(seed) & _MASK)) & _MASK
    for part in parts:
        h ^= int(part) & _MASK
        h = (h * 1099511628211) & _MASK
        h ^= h >> 29
        h &= _MASK
    return h


def _flatten(frames: Sequence[Sequence[float]] | Sequence[float]) -> list[float]:
    pixels: list[float] = []
    for row in frames:
        if isinstance(row, (int, float)):
            pixels.append(float(row))
        else:
            pixels.extend(float(value) for value in row)
    return pixels


class PiRig(Body):
    """Camera + PIR + microphone + motors, with optional real hardware.

    Construction is pure and deterministic. `state_dict()` is exact enough that
    `from_state()` reproduces the next `sense()` byte for byte, which is what
    replay needs from a body that is allowed to be more than four methods wide.
    """

    def __init__(
        self,
        seed: int = 0,
        body_id: str = "rig-pi-0",
        t_wall0: float = 1_700_000_000.0,
        dt: float = 0.5,
        *,
        sensors: Sequence[str] | None = None,
        hardware: bool = False,
        camera: Sequence[Sequence[float]] | Sequence[float] | None = None,
        pir: float = 0.0,
        mic_energy: float | None = None,
        residual: Sequence[float] | None = None,
        margins: Margins | None = None,
    ) -> None:
        if dt <= 0:
            raise ValueError("dt must be positive")
        declared = tuple(DEFAULT_SENSORS if sensors is None else sensors)
        unknown = [name for name in declared if name not in DEFAULT_SENSORS]
        if unknown:
            raise ValueError(f"unknown sensor(s): {unknown}")

        self.seed = int(seed)
        self.body_id = body_id
        self.t_wall0 = float(t_wall0)
        self.dt = float(dt)
        self.hardware = bool(hardware)
        self.simulated = not self.hardware

        self.tick = 0
        self.x = 0
        self.y = 0
        self.last_action = "INIT"

        self._declared = declared
        self._present = {name: name in declared for name in DEFAULT_SENSORS}
        self._missing: dict[str, str] = {}
        self._picam: Any = None
        self._gpio_ready = False

        if camera is None:
            self._camera: list[float] | None = None
        else:
            self._camera = _flatten(camera)
        self._pir = _clamp(pir)
        self._mic = None if mic_energy is None else _clamp(mic_energy)
        self._residual: list[float] | None = (
            None if residual is None else [float(value) for value in residual]
        )

        base = margins or Margins(
            power=1.0,
            thermal=1.0,
            compute=0.9,
            storage=0.95,
            sensor_liveness=1.0,
        )
        self._power = float(base.power)
        self._thermal = float(base.thermal)
        self._compute = float(base.compute)
        self._storage = float(base.storage)
        self._margins = self._make_margins()

        self._last: list[tuple[float, float, float, float]] = [
            (_PRIOR_VALUE, _PRIOR_VAR, 0.0, _PRIOR_FRESHNESS)
            for _ in CHANNELS
        ]
        self._cache: Snapshot | None = None
        self._cache_tick = -1

        if self.hardware:
            self._init_hardware()

    # ------------------------------------------------------------- hardware

    def _init_hardware(self) -> None:
        """Bring up whatever the host actually has; mark the rest missing."""
        if "camera" in self._declared:
            if _Picamera2 is None:
                self._present["camera"] = False
                self._missing["camera"] = "picamera2 not installed"
            else:
                try:  # pragma: no cover - requires a Pi camera
                    self._picam = _Picamera2()
                    self._picam.start()
                except Exception as exc:  # pragma: no cover - host specific
                    self._picam = None
                    self._present["camera"] = False
                    self._missing["camera"] = f"picamera2: {exc}"

        if "pir" in self._declared or "mic" in self._declared:
            if _GPIO is None:
                for name in ("pir", "mic"):
                    if name in self._declared:
                        self._present[name] = False
                        self._missing[name] = "RPi.GPIO not installed"
            else:
                try:  # pragma: no cover - requires a Pi
                    _GPIO.setmode(_GPIO.BCM)
                    self._gpio_ready = True
                except Exception as exc:  # pragma: no cover - host specific
                    for name in ("pir", "mic"):
                        if name in self._declared:
                            self._present[name] = False
                            self._missing[name] = f"RPi.GPIO: {exc}"

        self._margins = self._make_margins()

    @staticmethod
    def hardware_available() -> dict[str, bool]:
        """Which optional hardware packages imported on this host."""
        return {
            "picamera2": _Picamera2 is not None,
            "RPi.GPIO": _GPIO is not None,
        }

    # ------------------------------------------------------------------- clock

    @property
    def t_mono(self) -> float:
        return self.tick * self.dt

    @property
    def t_wall(self) -> float:
        return self.t_wall0 + self.t_mono

    # -------------------------------------------------------------------- port

    def sense(self) -> Snapshot:
        """Return the five-channel snapshot, decaying what cannot be sensed."""
        if self._cache is not None and self._cache_tick == self.tick:
            return self._cache

        now = self.t_mono
        cells: list[Cell] = []
        residual: list[float] = []
        updated: list[tuple[float, float, float, float]] = []

        surprise_value = self._surprise_value()
        viability_value = min(self._margins.as_dict().values())

        for index, name in enumerate(CHANNELS):
            previous = self._last[index]
            sensor = _CHANNEL_SENSOR[name]

            if name == "surprise":
                value = surprise_value
                var = 0.0004
                mask = modality_bit(CHANNEL_MODALITY[name])
                present = True
            elif name == "viability":
                value = viability_value
                var = 0.0001
                mask = modality_bit(CHANNEL_MODALITY[name])
                present = True
            elif sensor is not None and self._present.get(sensor, False):
                value = self._sensor_value(sensor)
                var = SENSOR_VARIANCE[sensor]
                mask = modality_bit(CHANNEL_MODALITY[name])
                present = True
            else:
                value = previous[0]
                var = min(
                    _VAR_CEILING,
                    previous[1] * _UNOBSERVED_VAR_GROWTH + _UNOBSERVED_VAR_BIAS,
                )
                mask = 0
                present = False

            if present:
                freshness = 1.0
                observed_at = now
                residual_value = abs(value - previous[0])
            else:
                freshness = previous[3] * _UNOBSERVED_DECAY
                observed_at = previous[2]
                residual_value = 0.0

            cells.append(
                Cell(
                    frame=CHANNEL_FRAME,
                    slot=index,
                    value=_clamp(value),
                    var=var,
                    observed_at=observed_at,
                    freshness=freshness,
                    modality_mask=mask,
                )
            )
            residual.append(residual_value)
            updated.append((value, var, observed_at, freshness))

        self._last = updated
        snapshot = Snapshot(
            t_mono=now,
            t_wall=self.t_wall,
            seq=self.tick,
            body_id=self.body_id,
            cells=tuple(cells),
            residual=tuple(residual),
        )
        self._cache = snapshot
        self._cache_tick = self.tick
        return snapshot

    def actuate(self, action: Mapping[str, Any]) -> ActionResult:
        """Perform MOVE, OBSERVE, LISTEN, or REST; report cost and outcome."""
        verb = str(action.get("verb", "")).upper().strip()
        params = {k: v for k, v in action.items() if k != "verb"}
        before = self._margins.as_dict()
        tick_before = self.tick

        if verb == "MOVE":
            ok, detail = self._do_move(action)
        elif verb == "OBSERVE":
            ok, detail = self._do_observe()
        elif verb == "LISTEN":
            ok, detail = self._do_listen()
        elif verb == "REST":
            ok, detail = self._do_rest()
        else:
            return ActionResult(
                ok=False,
                verb=verb or "UNKNOWN",
                params=params,
                t_mono=self.t_mono,
                detail="UNKNOWN_VERB",
                margin_delta={},
            )

        after = self._margins.as_dict()
        delta = (
            {name: after[name] - before[name] for name in after}
            if self.tick != tick_before
            else {}
        )
        return ActionResult(
            ok=ok,
            verb=verb,
            params=params,
            t_mono=self.t_mono,
            detail=detail,
            margin_delta=delta,
        )

    def declare_affordances(self) -> Sequence[Affordance]:
        """Only the verbs this rig can perform right now.

        A missing camera removes OBSERVE; a missing microphone removes LISTEN.
        The core is allowed to rely on this list, so the list may not lie.
        """
        verbs: list[Affordance] = [
            Affordance(
                verb="MOVE",
                params=("dx", "dy"),
                cost={"power": 0.012, "thermal": 0.018},
                description="Drive the motors one step in x and y.",
            )
        ]
        if self._present.get("camera", False):
            verbs.append(
                Affordance(
                    verb="OBSERVE",
                    params=(),
                    cost={"power": 0.001, "thermal": 0.002, "compute": 0.002},
                    description="Capture one camera frame.",
                )
            )
        if self._present.get("mic", False):
            verbs.append(
                Affordance(
                    verb="LISTEN",
                    params=(),
                    cost={"compute": 0.001},
                    description="Sample microphone energy for one window.",
                )
            )
        verbs.append(
            Affordance(
                verb="REST",
                params=(),
                cost={"compute": 0.0},
                description="Hold position; recover power and thermal headroom.",
            )
        )
        return tuple(verbs)

    def margins(self) -> Margins:
        return self._margins

    # ------------------------------------------------------------- perception

    def bundle(self) -> StaticBundle:
        """The rig's current readings, in the shared five-channel shape.

        Absent modalities are omitted rather than zero-filled; fusion applies
        the documented defaults and never shifts the vector.
        """
        snapshot = self.sense()
        readings: dict[str, Reading] = {}
        for index, name in enumerate(CHANNELS):
            cell = snapshot.cells[index]
            if cell.freshness <= 0.0:
                continue
            readings[name] = Reading(
                value=cell.value,
                weight=cell.freshness,
                observed_at=cell.observed_at,
            )
        return StaticBundle(
            body_id=snapshot.body_id,
            t_mono=snapshot.t_mono,
            t_wall=snapshot.t_wall,
            seq=snapshot.seq,
            data=readings,
        )

    def _sensor_value(self, sensor: str) -> float:
        if sensor == "camera":
            pixels = self._camera_pixels()
            return _mean(pixels)
        if sensor == "pir":
            return _clamp(self._pir)
        if sensor == "mic":
            return _clamp(self._mic if self._mic is not None else 0.0)
        raise ValueError(f"unknown sensor {sensor!r}")

    def _camera_pixels(self) -> list[float]:
        if self._camera is not None:
            return self._camera
        if not self.simulated:
            return []
        return [
            ((_mix(self.seed, self.tick, slot, 41) % 1001) / 1000.0)
            for slot in range(_SYNTHETIC_PIXELS)
        ]

    def _surprise_value(self) -> float:
        if self._residual is not None:
            return _mean([abs(float(value)) for value in self._residual])
        return 0.0

    # --------------------------------------------------------------- actuators

    def _do_move(self, action: Mapping[str, Any]) -> tuple[bool, str]:
        try:
            dx = int(action.get("dx", 0))
            dy = int(action.get("dy", 0))
        except (TypeError, ValueError):
            return False, "BAD_PARAMS"
        if not (-1 <= dx <= 1 and -1 <= dy <= 1):
            return False, "OUT_OF_RANGE"
        if dx == 0 and dy == 0:
            return False, "NO_OP"

        self._advance()
        steps = max(abs(dx), abs(dy))
        self.x = max(-100, min(100, self.x + dx))
        self.y = max(-100, min(100, self.y + dy))
        self._burn(power=0.012 * steps, thermal=0.018 * steps, compute=0.0005)
        self._drive_motors(dx, dy)
        self.last_action = "MOVE"
        return True, f"MOVED:{self.x},{self.y}"

    def _do_observe(self) -> tuple[bool, str]:
        if not self._present.get("camera", False):
            return False, "SENSOR_MISSING"
        self._advance()
        self._burn(power=0.001, thermal=0.002, compute=0.002)
        self._capture_frame()
        self.last_action = "OBSERVE"
        return True, "OBSERVED"

    def _do_listen(self) -> tuple[bool, str]:
        if not self._present.get("mic", False):
            return False, "SENSOR_MISSING"
        self._advance()
        self._burn(compute=0.001)
        self.last_action = "LISTEN"
        return True, "LISTENED"

    def _do_rest(self) -> tuple[bool, str]:
        self._advance()
        self._recover(power=0.05, thermal=0.05, compute=0.01)
        self.last_action = "REST"
        return True, "RESTED"

    # -------------------------------------------------------- hardware shims

    def _capture_frame(self) -> None:
        if self._picam is None:
            return
        try:  # pragma: no cover - requires a Pi camera
            frame = self._picam.capture_array()
            self._camera = _flatten(frame.tolist())
        except Exception:  # pragma: no cover - host specific
            self._present["camera"] = False
            self._missing["camera"] = "capture failed"
            self._margins = self._make_margins()

    def _drive_motors(self, dx: int, dy: int) -> None:
        if not self._gpio_ready or _GPIO is None:
            return
        try:  # pragma: no cover - requires a Pi
            _GPIO.output(17, dx > 0)
            _GPIO.output(27, dy > 0)
        except Exception:  # pragma: no cover - host specific
            self._gpio_ready = False

    # ----------------------------------------------------------------- helpers

    def _advance(self) -> None:
        self.tick += 1
        self._cache = None
        self._cache_tick = -1

    def _make_margins(self) -> Margins:
        return Margins(
            power=_clamp(self._power),
            thermal=_clamp(self._thermal),
            compute=_clamp(self._compute),
            storage=_clamp(self._storage),
            sensor_liveness=self._sensor_liveness(),
        )

    def _sensor_liveness(self) -> float:
        if not self._declared:
            return 0.0
        present = sum(
            1 for name in self._declared if self._present.get(name, False)
        )
        return present / len(self._declared)

    def _burn(
        self,
        power: float = 0.0,
        thermal: float = 0.0,
        compute: float = 0.0,
        storage: float = 0.0,
    ) -> None:
        self._power = _clamp(self._power - power)
        self._thermal = _clamp(self._thermal - thermal)
        self._compute = _clamp(self._compute - compute)
        self._storage = _clamp(self._storage - max(storage, 0.0002))
        self._margins = self._make_margins()

    def _recover(
        self,
        power: float = 0.0,
        thermal: float = 0.0,
        compute: float = 0.0,
    ) -> None:
        self._power = _clamp(self._power + power)
        self._thermal = _clamp(self._thermal + thermal)
        self._compute = _clamp(self._compute + compute)
        self._margins = self._make_margins()

    # -------------------------------------------------------- body-local extras

    def disable_sensor(self, name: str) -> None:
        """Kill a sensor on purpose; liveness drops and its channel goes stale."""
        if name not in DEFAULT_SENSORS:
            raise ValueError(f"unknown sensor {name!r}")
        self._present[name] = False
        self._missing.setdefault(name, "disabled")
        self._margins = self._make_margins()
        self._cache = None

    def enable_sensor(self, name: str) -> None:
        if name not in DEFAULT_SENSORS:
            raise ValueError(f"unknown sensor {name!r}")
        self._present[name] = True
        self._missing.pop(name, None)
        self._margins = self._make_margins()
        self._cache = None

    def step(self, action: Mapping[str, Any]) -> tuple[ActionResult, Snapshot]:
        """Actuate, then sense, in the order the tick kernel uses."""
        result = self.actuate(dict(action))
        return result, self.sense()

    def state_dict(self) -> dict[str, Any]:
        """Exact body state for replay reconstruction (not part of the port)."""
        return {
            "kind": STATE_KIND,
            "seed": self.seed,
            "body_id": self.body_id,
            "t_wall0": self.t_wall0,
            "dt": self.dt,
            "tick": self.tick,
            "x": self.x,
            "y": self.y,
            "hardware": self.hardware,
            "last_action": self.last_action,
            "declared": list(self._declared),
            "present": dict(self._present),
            "missing": dict(self._missing),
            "power": self._power,
            "thermal": self._thermal,
            "compute": self._compute,
            "storage": self._storage,
            "margins": self._margins.as_dict(),
            "camera": list(self._camera) if self._camera is not None else None,
            "pir": self._pir,
            "mic": self._mic,
            "residual": list(self._residual) if self._residual is not None else None,
            "last": [[v, var, at, fresh] for (v, var, at, fresh) in self._last],
        }

    @classmethod
    def from_state(cls, state: Mapping[str, Any]) -> "PiRig":
        if state.get("kind") != STATE_KIND:
            raise ValueError(f"not a {STATE_KIND} state: {state.get('kind')!r}")
        body = cls(
            seed=int(state["seed"]),
            body_id=str(state["body_id"]),
            t_wall0=float(state["t_wall0"]),
            dt=float(state["dt"]),
            sensors=tuple(state.get("declared", DEFAULT_SENSORS)),
            hardware=bool(state.get("hardware", False)),
            camera=state.get("camera"),
            pir=float(state.get("pir", 0.0)),
            mic_energy=state.get("mic"),
            residual=state.get("residual"),
        )
        body.tick = int(state["tick"])
        body.x = int(state["x"])
        body.y = int(state["y"])
        body.last_action = str(state["last_action"])
        body._present = {
            name: bool(state.get("present", {}).get(name, False))
            for name in DEFAULT_SENSORS
        }
        body._missing = {str(k): str(v) for k, v in dict(state.get("missing", {})).items()}
        body._power = float(state["power"])
        body._thermal = float(state["thermal"])
        body._compute = float(state["compute"])
        body._storage = float(state["storage"])
        body._margins = Margins.from_dict(state["margins"])
        body._last = [
            (float(v), float(var), float(at), float(fresh))
            for (v, var, at, fresh) in state["last"]
        ]
        body._cache = None
        body._cache_tick = -1
        return body
