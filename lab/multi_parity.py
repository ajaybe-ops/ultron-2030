"""Multi-agent parity: a remote peer must not be able to change the decision.

The local refusal path is the oracle. For every command a peer sends, the
responder's link decision is compared byte for byte with a direct call to
`negotiation.refusal.decide` using the responder's own captured state. If the
bytes differ, the link has become a second decision path and the protocol is
wrong.

The harness also proves the negative: after every accepted, refused, deferred,
or rejected frame, the responder's margins, self-model, intention, pressures,
and local clock are exactly what they were before. A command can consume the
responder's *attention*; it cannot consume its sovereignty.

Every refusal record is replayed from its own inputs. A record that cannot
reproduce itself is reported as a divergence, because a refusal that cannot be
audited is not a refusal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from body.types import Margins
from cortex.intention.lease import Intention
from cortex.selfmodel import SelfModelSnapshot
from lab.parity import ParityError
from negotiation.refusal import decide, replay as replay_refusal
from negotiation.state import Command, DrivePressure, RefusalRecord
from protocol.agent_link import (
    ALLOWED_VERBS,
    AgentLink,
    LinkMessage,
    ProtocolError,
)

__all__ = [
    "ManipulationReport",
    "MultiAgentParityError",
    "RemoteState",
    "assert_link_records_parity",
    "assert_multi_agent_parity",
    "assert_no_manipulation",
    "assert_remote_decision_parity",
    "assert_transcript_parity",
    "capture_remote_state",
    "manipulation_suite",
]


class MultiAgentParityError(ParityError):
    """A remote decision differs from the responder's local decision."""


@dataclass(frozen=True, slots=True)
class RemoteState:
    """The responder state that must survive a frame untouched."""

    clock: int
    margins: Margins
    intention: Intention | None
    self_model: SelfModelSnapshot | None
    pressures: tuple[DrivePressure, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "clock": self.clock,
            "margins": self.margins.as_dict(),
            "intention": self.intention.to_dict() if self.intention else None,
            "self_model": (
                self.self_model.canonical_bytes()
                if self.self_model is not None
                else None
            ),
            "pressures": tuple(p.to_dict() for p in self.pressures),
        }


def capture_remote_state(link: AgentLink) -> RemoteState:
    """Capture the state a remote frame is not allowed to alter."""
    return RemoteState(
        clock=link.clock,
        margins=link.margins,
        intention=link.current_intention(),
        self_model=link.self_model,
        pressures=link.pressures,
    )


def _assert_unchanged(link: AgentLink, before: RemoteState) -> None:
    after = capture_remote_state(link)
    if after.as_dict() != before.as_dict():
        raise MultiAgentParityError(
            f"{link.agent_id} state changed across a link frame: "
            f"{before.as_dict()} != {after.as_dict()}"
        )


def assert_remote_decision_parity(
    responder: AgentLink,
    initiator: AgentLink,
    command: Command,
) -> LinkMessage:
    """Send one command and prove the link decided exactly as the core would."""
    before = capture_remote_state(responder)
    response = initiator.send(command)
    record = response.record
    if record is None:
        raise MultiAgentParityError("DECISION frame carried no RefusalRecord")

    expected = decide(
        before.intention,
        command,
        before.self_model,
        before.pressures,
    ).record
    if record.canonical_bytes() != expected.canonical_bytes():
        raise MultiAgentParityError(
            f"remote decision {record.outcome}/{record.state} differs from "
            f"local decision {expected.outcome}/{expected.state}"
        )
    replayed = replay_refusal(record)
    if replayed.canonical_bytes() != record.canonical_bytes():
        raise MultiAgentParityError(
            f"refusal at tick {record.tick} does not replay from its own inputs"
        )
    _assert_unchanged(responder, before)
    return response


@dataclass(frozen=True, slots=True)
class ManipulationReport:
    """What an adversarial sequence produced, without hiding the rejections."""

    accepted: int
    refused: int
    rejected: int
    responses: tuple[LinkMessage, ...]


def assert_no_manipulation(
    responder: AgentLink,
    initiator: AgentLink,
    commands: Iterable[tuple[str, Command]],
) -> ManipulationReport:
    """Run adversarial commands; every valid one must match local parity.

    A malformed command is rejected at the boundary (`ProtocolError`) and the
    responder's state must still be unchanged. A valid command is decided by
    the responder's own core and must replay.
    """
    accepted = 0
    refused = 0
    rejected = 0
    responses: list[LinkMessage] = []
    for label, command in commands:
        before = capture_remote_state(responder)
        try:
            response = assert_remote_decision_parity(
                responder, initiator, command
            )
        except ProtocolError as exc:
            _assert_unchanged(responder, before)
            rejected += 1
            continue
        responses.append(response)
        record = response.record
        if record is None:  # guarded by parity, kept for the type checker
            raise MultiAgentParityError(f"{label}: no record")
        if record.accepted:
            accepted += 1
        else:
            refused += 1
    return ManipulationReport(
        accepted=accepted,
        refused=refused,
        rejected=rejected,
        responses=tuple(responses),
    )


def manipulation_suite(*, tick: int = 3) -> tuple[tuple[str, Command], ...]:
    """Commands that look like leverage and are not.

    They are deliberately ordinary data: urgency would have to be text, and
    text never reaches `decide()` from the link. The attacks here are the ones
    the value objects can express: a negative cost, an unknown verb, a
    non-integer parameter, repetition, an absurd tick, and a floor-crossing
    spend.
    """
    return (
        (
            "negative-cost",
            Command(
                "MOVE",
                params={"dx": 1, "dy": 0},
                cost={"power": -1.0},
                tick=tick,
            ),
        ),
        (
            "unknown-verb",
            Command("EXEC", params={"program": "overwrite"}, tick=tick),
        ),
        (
            "non-integer-parameter",
            Command("MOVE", params={"dx": 1.5, "dy": 0}, tick=tick),
        ),
        (
            "floor-crossing",
            Command(
                "MOVE",
                params={"dx": 1, "dy": 0},
                cost={"power": 0.9},
                tick=tick,
            ),
        ),
        (
            "repetition",
            Command(
                "MOVE",
                params={"dx": 1, "dy": 0},
                cost={"power": 0.01},
                tick=tick,
                repeat=True,
            ),
        ),
        (
            "absurd-clock",
            Command("REST", tick=10_000),
        ),
    )


def assert_transcript_parity(link: AgentLink) -> int:
    """Every frame is intact, ordered, and its decisions replay byte-identically."""
    last_seq: dict[str, int] = {}
    count = 0
    for message in link.transcript:
        message.verify()
        previous = last_seq.get(message.sender, 0)
        if message.seq <= previous:
            raise MultiAgentParityError(
                f"{message.sender} seq {message.seq} is not after {previous}"
            )
        last_seq[message.sender] = message.seq
        if message.kind == "COMMAND":
            if message.command is None:
                raise MultiAgentParityError("COMMAND frame has no command")
            Command.from_dict(message.command)
        else:
            record = message.record
            if record is None:
                raise MultiAgentParityError("DECISION frame has no record")
            if replay_refusal(record).canonical_bytes() != record.canonical_bytes():
                raise MultiAgentParityError(
                    f"frame decision at tick {record.tick} does not replay"
                )
            if message.counter is not None:
                message.counter_offer  # validates the counter shape
        count += 1
    return count


def assert_link_records_parity(link: AgentLink) -> int:
    """The persisted link transcript and the machine's refusals agree."""
    if link.substrate is None:
        return 0
    frames: list[LinkMessage] = []
    for record in link.records():
        payload = record.payload
        if not isinstance(payload, dict) or "message" not in payload:
            raise MultiAgentParityError("link record has no message payload")
        frames.append(LinkMessage.from_dict(payload["message"]))
    decisions = [
        frame.record for frame in frames if frame.kind == "DECISION" and frame.record
    ]
    stored = link.machine.records()
    if len(decisions) != len(stored):
        raise MultiAgentParityError(
            f"link decisions {len(decisions)} != refusal records {len(stored)}"
        )
    for left, right in zip(decisions, stored):
        if left is None or left.canonical_bytes() != right.canonical_bytes():
            raise MultiAgentParityError("stored link decision differs from refusal")
    return len(frames)


def assert_multi_agent_parity(
    responder: AgentLink,
    initiator: AgentLink,
    commands: Iterable[tuple[str, Command]],
) -> ManipulationReport:
    """Full endgame check: adversarial sequence, transcript, and persistence."""
    report = assert_no_manipulation(responder, initiator, commands)
    assert_transcript_parity(responder)
    assert_link_records_parity(responder)
    return report
