"""ULTRA-LINK-1: the multi-agent refusal protocol.

Two ULTRON-2030 instances connect as peers. A peer may send a `Command`; it may
not send a margin, an intention, a self-model, or a pressure. The receiving
agent evaluates the command against its *own* state with the same
`negotiation.refusal.decide` function the local loop uses, and answers with the
same `RefusalRecord` and the same five-part utterance.

That is the whole security model: a remote peer has no writable surface. The
link is a command channel with a decision channel back, not a remote control.

The wire format is JSON-compatible and digest-checked. The digest detects
corruption and accidental mutation; it is not a signature, and this module does
not claim authentication or confidentiality. See `docs/LIMITATIONS.md`.

The transport is deliberately synchronous and in-process for v1.0.0. A real
socket transport can carry `LinkMessage.to_dict()` without changing the refusal
path; it would add authentication, framing, and reconnection, none of which are
pretended to exist here.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from body.types import Margins, canonical_bytes
from cortex.intention.lease import Intention
from cortex.selfmodel import SelfModelSnapshot
from negotiation.machine import RefusalMachine
from negotiation.refusal import pressures_from_margins
from negotiation.state import Command, DrivePressure, RefusalRecord

__all__ = [
    "ALLOWED_VERBS",
    "PROTOCOL",
    "AgentLink",
    "CounterOffer",
    "LinkMessage",
    "Negotiation",
    "ProtocolError",
    "counter_offer_for",
    "negotiate",
]

PROTOCOL = "ultra-link-1"

#: The command vocabulary the protocol accepts at the boundary. A body may
#: narrow this set; it may not widen it without a matching ingress grammar.
ALLOWED_VERBS: frozenset[str] = frozenset(
    {"MOVE", "OBSERVE", "PROBE", "LISTEN", "REST"}
)

_KINDS = frozenset({"COMMAND", "DECISION"})


class ProtocolError(RuntimeError):
    """A frame is malformed, forged, replayed, or outside the command grammar."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _finite_non_negative(value: Any, *, what: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ProtocolError(f"{what} must be a number") from exc
    if not math.isfinite(number) or number < 0.0:
        raise ProtocolError(f"{what} must be finite and >= 0, got {value!r}")
    return number


def validate_command(
    command: Command, *, verbs: Iterable[str] = ALLOWED_VERBS
) -> Command:
    """Reject malformed or economically impossible commands at the boundary.

    This is intentionally stricter than `Command` itself. The dataclass is a
    local value object; the link boundary is where an untrusted peer speaks.
    A negative cost is not a discount, it is an attempt to buy headroom the
    sender does not own, so it is refused before `decide()` ever sees it.
    """
    if not isinstance(command, Command):
        raise ProtocolError("command must be a Command")
    allowed = frozenset(verbs)
    if command.verb not in allowed:
        raise ProtocolError(
            f"verb {command.verb!r} is not in the link grammar "
            f"{sorted(allowed)}"
        )
    if command.tick < 0:
        raise ProtocolError("command tick must be >= 0")
    if command.target is not None:
        target = command.target
        if (
            not isinstance(target, tuple)
            or len(target) != 2
            or not isinstance(target[0], str)
            or not target[0]
            or not _is_int(target[1])
        ):
            raise ProtocolError(f"target must be (frame, slot), got {target!r}")
    for name, value in command.cost.items():
        if not isinstance(name, str) or not name:
            raise ProtocolError("cost keys must be non-empty strings")
        _finite_non_negative(value, what=f"cost[{name!r}]")

    params = command.params
    if command.verb == "MOVE":
        if set(params) != {"dx", "dy"}:
            raise ProtocolError("MOVE requires exactly dx and dy")
        for name in ("dx", "dy"):
            if not _is_int(params[name]):
                raise ProtocolError(f"MOVE {name} must be an integer")
    elif command.verb == "OBSERVE":
        if set(params) != {"slot"} or not _is_int(params["slot"]):
            raise ProtocolError("OBSERVE requires exactly one integer slot")
    elif command.verb in {"LISTEN", "REST"}:
        if params:
            raise ProtocolError(f"{command.verb} takes no parameters")
    else:
        try:
            canonical_bytes(dict(params))
        except (TypeError, ValueError) as exc:
            raise ProtocolError(f"{command.verb} parameters are not JSON data") from exc

    # The message body must be canonicalisable before a digest can be trusted.
    try:
        canonical_bytes(command.to_dict())
    except (TypeError, ValueError) as exc:
        raise ProtocolError("command is not canonicalisable") from exc
    return command


@dataclass(frozen=True, slots=True)
class CounterOffer:
    """A concrete next move, derived from a refusal record's own fields.

    It is not a second decision. It is the record's `alternative` and
    `counter_offer` made executable: `REST` for a floor breach, or the same
    command at or after the protecting lease's expiry.
    """

    command: Mapping[str, Any]
    not_before: int
    basis: str

    def __post_init__(self) -> None:
        if not isinstance(self.command, Mapping):
            raise ProtocolError("counter command must be a mapping")
        validate_command(Command.from_dict(self.command))
        if not _is_int(self.not_before) or self.not_before < 0:
            raise ProtocolError("counter not_before must be an integer >= 0")
        if not self.basis:
            raise ProtocolError("counter basis must be non-empty")

    def to_command(self) -> Command:
        return Command.from_dict(self.command)

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": dict(self.command),
            "not_before": int(self.not_before),
            "basis": self.basis,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CounterOffer":
        return cls(
            command=dict(data["command"]),
            not_before=int(data["not_before"]),
            basis=str(data["basis"]),
        )


def counter_offer_for(record: RefusalRecord) -> CounterOffer | None:
    """Turn a refusal into the next command its record already implies."""
    if record.accepted:
        return None

    command = Command.from_dict(record.command)
    margin = record.evidence.get("margin")
    value = record.evidence.get("margin_value")
    floor = record.evidence.get("margin_floor")
    if margin and value is not None and floor is not None:
        spend = float(command.cost.get(str(margin), 0.0))
        # Offer REST both when the margin is already below its floor and when
        # executing this command would take it below the floor. The second case
        # has no live lease to wait for, so REST is the only safe next command
        # the record can justify.
        if float(value) < float(floor) or float(value) - spend < float(floor):
            tick = int(command.tick) + 1
            rest = Command("REST", tick=tick)
            return CounterOffer(
                command=rest.to_dict(),
                not_before=tick,
                basis=f"restore:{margin}",
            )

    lease = record.evidence.get("lease_until")
    if lease is None and record.intention:
        lease = record.intention.get("lease_until")
    if lease is not None:
        tick = max(int(command.tick) + 1, int(lease))
        revised = Command(
            verb=command.verb,
            params=dict(command.params),
            cost=dict(command.cost),
            tick=tick,
            target=command.target,
            repeat=False,
            new_information=False,
        )
        return CounterOffer(
            command=revised.to_dict(),
            not_before=tick,
            basis=f"after:{record.state}",
        )
    return None


@dataclass(frozen=True, slots=True)
class LinkMessage:
    """One frame on the link. `digest` covers every field except itself."""

    sender: str
    receiver: str
    seq: int
    kind: str
    tick: int
    command: Mapping[str, Any] | None = None
    decision: Mapping[str, Any] | None = None
    counter: Mapping[str, Any] | None = None
    in_reply_to: int | None = None
    error: str | None = None
    digest: str = ""
    protocol: str = PROTOCOL

    def __post_init__(self) -> None:
        if self.protocol != PROTOCOL:
            raise ProtocolError(f"unknown protocol {self.protocol!r}")
        for field_name in ("sender", "receiver"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value:
                raise ProtocolError(f"{field_name} must be a non-empty string")
        if self.sender == self.receiver:
            raise ProtocolError("sender and receiver must differ")
        if not _is_int(self.seq) or self.seq < 1:
            raise ProtocolError("seq must be an integer >= 1")
        if self.kind not in _KINDS:
            raise ProtocolError(f"unknown message kind {self.kind!r}")
        if not _is_int(self.tick) or self.tick < 0:
            raise ProtocolError("tick must be an integer >= 0")
        if self.in_reply_to is not None and (
            not _is_int(self.in_reply_to) or self.in_reply_to < 1
        ):
            raise ProtocolError("in_reply_to must be an integer >= 1")
        if self.kind == "COMMAND":
            if not isinstance(self.command, Mapping):
                raise ProtocolError("COMMAND requires a command mapping")
            if self.decision is not None or self.counter is not None:
                raise ProtocolError("COMMAND may not carry a decision or counter")
        else:
            if not isinstance(self.decision, Mapping):
                raise ProtocolError("DECISION requires a decision mapping")
            if self.command is not None:
                raise ProtocolError("DECISION may not carry a command")
            if self.counter is not None:
                CounterOffer.from_dict(self.counter)
        if self.error is not None and not isinstance(self.error, str):
            raise ProtocolError("error must be a string or null")

    # --------------------------------------------------------------- identity

    def _body(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "sender": self.sender,
            "receiver": self.receiver,
            "seq": int(self.seq),
            "kind": self.kind,
            "tick": int(self.tick),
            "command": dict(self.command) if self.command is not None else None,
            "decision": dict(self.decision) if self.decision is not None else None,
            "counter": dict(self.counter) if self.counter is not None else None,
            "in_reply_to": self.in_reply_to,
            "error": self.error,
        }

    def compute_digest(self) -> str:
        return hashlib.sha256(canonical_bytes(self._body())).hexdigest()

    def verify(self) -> None:
        if not self.digest or self.digest != self.compute_digest():
            raise ProtocolError("message digest does not match its body")

    def to_dict(self) -> dict[str, Any]:
        data = self._body()
        data["digest"] = self.digest
        return data

    @classmethod
    def create(
        cls,
        *,
        sender: str,
        receiver: str,
        seq: int,
        kind: str,
        tick: int,
        command: Mapping[str, Any] | None = None,
        decision: Mapping[str, Any] | None = None,
        counter: Mapping[str, Any] | None = None,
        in_reply_to: int | None = None,
        error: str | None = None,
    ) -> "LinkMessage":
        body = {
            "protocol": PROTOCOL,
            "sender": sender,
            "receiver": receiver,
            "seq": int(seq),
            "kind": kind,
            "tick": int(tick),
            "command": dict(command) if command is not None else None,
            "decision": dict(decision) if decision is not None else None,
            "counter": dict(counter) if counter is not None else None,
            "in_reply_to": in_reply_to,
            "error": error,
        }
        digest = hashlib.sha256(canonical_bytes(body)).hexdigest()
        return cls(digest=digest, **body)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, verify: bool = True) -> "LinkMessage":
        try:
            message = cls(
                sender=str(data["sender"]),
                receiver=str(data["receiver"]),
                seq=int(data["seq"]),
                kind=str(data["kind"]),
                tick=int(data["tick"]),
                command=data.get("command"),
                decision=data.get("decision"),
                counter=data.get("counter"),
                in_reply_to=data.get("in_reply_to"),
                error=data.get("error"),
                digest=str(data.get("digest", "")),
                protocol=str(data.get("protocol", PROTOCOL)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"malformed frame: {exc}") from exc
        if verify:
            message.verify()
        return message

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )

    @classmethod
    def from_json(cls, text: str) -> "LinkMessage":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProtocolError("frame is not valid JSON") from exc
        if not isinstance(data, Mapping):
            raise ProtocolError("frame must be a JSON object")
        return cls.from_dict(data)

    @property
    def record(self) -> RefusalRecord | None:
        if self.decision is None:
            return None
        try:
            return RefusalRecord.from_dict(self.decision)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"decision is not a RefusalRecord: {exc}") from exc

    @property
    def counter_offer(self) -> CounterOffer | None:
        if self.counter is None:
            return None
        return CounterOffer.from_dict(self.counter)


class AgentLink:
    """One agent's sovereign endpoint on the link.

    The only remote input is a `Command`. Margins, intention, self-model, and
    pressures are read from local state at decision time; nothing in a frame
    can overwrite them. The local clock, not the sender's tick, decides whether
    a protecting lease has expired.
    """

    def __init__(
        self,
        agent_id: str,
        *,
        margins: Margins | Callable[[], Margins],
        intention: Intention | None = None,
        self_model: SelfModelSnapshot | None = None,
        substrate: Any = None,
        verbs: Iterable[str] = ALLOWED_VERBS,
        allowed_peers: Iterable[str] | None = None,
        clock: int = 0,
        machine: RefusalMachine | None = None,
    ) -> None:
        if not isinstance(agent_id, str) or not agent_id:
            raise ProtocolError("agent_id must be a non-empty string")
        self.agent_id = agent_id
        self._margins_source = (
            margins if callable(margins) else (lambda: margins)
        )
        self._intention = intention
        self._self_model = self_model
        self._clock = int(clock)
        self._verbs = frozenset(verbs)
        self._allowed_peers = (
            None if allowed_peers is None else frozenset(allowed_peers)
        )
        self._peer: AgentLink | None = None
        self._next_seq = 0
        self._last_seen: dict[str, int] = {}
        self._transcript: list[LinkMessage] = []
        self.substrate = substrate
        self.machine = machine if machine is not None else RefusalMachine(substrate)
        if machine is not None and substrate is not None:
            self.machine.attach(substrate)

    # ------------------------------------------------------------- local state

    @property
    def margins(self) -> Margins:
        value = self._margins_source()
        if not isinstance(value, Margins):
            raise ProtocolError("margins source must return Margins")
        return value

    @property
    def self_model(self) -> SelfModelSnapshot | None:
        return self._self_model

    @property
    def clock(self) -> int:
        return self._clock

    @property
    def pressures(self) -> tuple[DrivePressure, ...]:
        return pressures_from_margins(self.margins)

    def current_intention(self) -> Intention | None:
        """The intention that is live on *this agent's* clock, or None."""
        if self._intention is None:
            return None
        if self._clock >= int(self._intention.lease_until):
            return None
        return self._intention

    @property
    def transcript(self) -> tuple[LinkMessage, ...]:
        return tuple(self._transcript)

    def advance(self, ticks: int = 1) -> int:
        """Move this agent's local clock. Peers cannot do this for it."""
        if not _is_int(ticks) or ticks < 0:
            raise ProtocolError("ticks must be an integer >= 0")
        self._clock += ticks
        return self._clock

    # ---------------------------------------------------------------- connect

    def connect(self, peer: "AgentLink") -> "AgentLink":
        """Connect two endpoints in both directions."""
        if not isinstance(peer, AgentLink):
            raise ProtocolError("peer must be an AgentLink")
        if peer is self or peer.agent_id == self.agent_id:
            raise ProtocolError("an agent cannot connect to itself")
        if self._peer is not None and self._peer is not peer:
            raise ProtocolError(f"{self.agent_id} is already connected")
        if peer._peer is not None and peer._peer is not self:
            raise ProtocolError(f"{peer.agent_id} is already connected")
        if (
            self._allowed_peers is not None
            and peer.agent_id not in self._allowed_peers
        ):
            raise ProtocolError(f"{peer.agent_id} is not an allowed peer")
        if (
            peer._allowed_peers is not None
            and self.agent_id not in peer._allowed_peers
        ):
            raise ProtocolError(f"{self.agent_id} is not an allowed peer")
        self._peer = peer
        peer._peer = self
        return peer

    def disconnect(self) -> None:
        peer = self._peer
        self._peer = None
        if peer is not None and peer._peer is self:
            peer._peer = None

    # ------------------------------------------------------------------- send

    def send(self, command: Command, *, peer: "AgentLink | None" = None) -> LinkMessage:
        """Send one command and return the peer's decision frame."""
        target = peer if peer is not None else self._peer
        if target is None:
            raise ProtocolError("not connected")
        if target._peer is not self:
            raise ProtocolError("peer is not connected to this agent")
        if (
            self._allowed_peers is not None
            and target.agent_id not in self._allowed_peers
        ):
            raise ProtocolError(f"{target.agent_id} is not an allowed peer")
        validate_command(command, verbs=self._verbs)

        message = LinkMessage.create(
            sender=self.agent_id,
            receiver=target.agent_id,
            seq=self._new_seq(),
            kind="COMMAND",
            tick=command.tick,
            command=command.to_dict(),
        )
        self._transcript.append(message)
        response = target.receive_message(message)
        self._transcript.append(response)
        return response

    def receive_message(self, message: LinkMessage) -> LinkMessage:
        """Evaluate one command from the connected peer and answer it."""
        peer = self._peer
        if peer is None:
            raise ProtocolError("not connected")
        if not isinstance(message, LinkMessage):
            raise ProtocolError("message must be a LinkMessage")
        message.verify()
        if message.receiver != self.agent_id:
            raise ProtocolError("message is addressed to another agent")
        if message.sender != peer.agent_id:
            raise ProtocolError("message sender is not the connected peer")
        if (
            self._allowed_peers is not None
            and message.sender not in self._allowed_peers
        ):
            raise ProtocolError(f"{message.sender} is not an allowed peer")
        if message.kind != "COMMAND":
            raise ProtocolError("only COMMAND frames are accepted")
        last = self._last_seen.get(message.sender, 0)
        if message.seq <= last:
            raise ProtocolError(
                f"replayed or out-of-order seq {message.seq} from {message.sender}"
            )
        if message.command is None:
            raise ProtocolError("COMMAND frame has no command")
        try:
            command = Command.from_dict(message.command)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"malformed command: {exc}") from exc
        validate_command(command, verbs=self._verbs)

        self._last_seen[message.sender] = message.seq
        self._append_record(
            direction="in",
            rule="link.in",
            message=message,
        )

        intention = self.current_intention()
        record = self.machine.receive(
            command,
            intention,
            self.self_model,
            self.pressures,
        )
        counter = counter_offer_for(record)
        response = LinkMessage.create(
            sender=self.agent_id,
            receiver=message.sender,
            seq=self._new_seq(),
            kind="DECISION",
            tick=message.tick,
            decision=record.to_dict(),
            counter=counter.to_dict() if counter is not None else None,
            in_reply_to=message.seq,
        )
        self._transcript.append(message)
        self._transcript.append(response)
        self._append_record(direction="out", rule="link.out", message=response)
        return response

    # ---------------------------------------------------------------- records

    def records(self) -> tuple[Any, ...]:
        """Link frames persisted in this agent's substrate, in log order."""
        if self.substrate is None:
            return ()
        return tuple(
            record
            for record in self.substrate.read_all()
            if record.kind == "link"
        )

    def _append_record(self, *, direction: str, rule: str, message: LinkMessage) -> None:
        if self.substrate is None:
            return
        self.substrate.append(
            {
                "t_mono": float(self._clock),
                "t_wall": float(self._clock),
                "kind": "link",
                "provenance": {
                    "rule": rule,
                    "source": "protocol.agent_link",
                    "protocol": PROTOCOL,
                    "peer": message.sender,
                },
                "payload": {
                    "direction": direction,
                    "local_tick": int(self._clock),
                    "message": message.to_dict(),
                },
            }
        )

    def _new_seq(self) -> int:
        self._next_seq += 1
        return self._next_seq


@dataclass(frozen=True, slots=True)
class Negotiation:
    """The frames exchanged while a command is refused and re-offered."""

    opened: LinkMessage
    messages: tuple[LinkMessage, ...]
    final: LinkMessage

    @property
    def accepted(self) -> bool:
        record = self.final.record
        return bool(record is not None and record.accepted)

    @property
    def rounds(self) -> int:
        return len(self.messages)

    @property
    def records(self) -> tuple[RefusalRecord, ...]:
        out = []
        for message in self.messages:
            record = message.record
            if record is not None:
                out.append(record)
        return tuple(out)


def negotiate(
    initiator: AgentLink,
    responder: AgentLink,
    command: Command,
    *,
    rounds: int = 2,
    advance: bool = True,
) -> Negotiation:
    """Send a command, follow structured counter-offers, return the transcript.

    `advance=True` moves *both* simulation clocks to each counter's
    `not_before`. In deployment the peers own separate clocks; this helper is
    for tests and offline harnesses, and it never lets the initiator set the
    responder's clock directly.
    """
    if rounds < 0:
        raise ProtocolError("rounds must be >= 0")
    opened = initiator.send(command)
    messages = [opened]
    response = opened
    for _ in range(rounds):
        record = response.record
        if record is not None and record.accepted:
            break
        counter = response.counter_offer
        if counter is None:
            break
        if advance:
            wait = counter.not_before - max(initiator.clock, responder.clock)
            if wait > 0:
                initiator.advance(wait)
                responder.advance(wait)
        response = initiator.send(counter.to_command())
        messages.append(response)
    return Negotiation(opened=opened, messages=tuple(messages), final=response)
