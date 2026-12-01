"""Conversation: the loop that connects text, refusal, and speech.

One turn has four moves: log what was heard, parse it into a `Command`, hand it
to the refusal machine, and speak the record that comes back. Both directions
are appended to SUBSTRATE-1 as `kind="dialogue"` records. The outbound record
carries the full decision, so the spoken sentence and the decision it came from
cannot drift apart.

A parse failure is also a turn. It is logged, reported plainly, and never
turned into a refusal; the agent did not understand the request, which is a
different fact from declining it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from dialogue.egress import Egress, Speech
from dialogue.ingress import Ingress, IngressError
from negotiation.machine import RefusalMachine
from negotiation.state import Command, DrivePressure, RefusalRecord
from substrate.format.substrate import Record, Substrate

__all__ = ["Conversation", "Turn", "INGRESS_HELP"]

#: What the agent says when the text is not a command it knows. This is not a
#: refusal and does not use the five-part grammar.
INGRESS_HELP = (
    "I could not parse that as a command. I understand: move DX DY, "
    "observe SLOT, look at SLOT, listen, rest."
)


@dataclass(frozen=True, slots=True)
class Turn:
    """The result of one exchange, with both log records attached."""

    command: Command | None
    record: RefusalRecord | None
    speech: Speech
    error: str | None
    inbound: Record
    outbound: Record

    @property
    def utterance(self) -> str:
        return self.speech.text

    @property
    def ok(self) -> bool:
        return self.error is None and self.record is not None


class Conversation:
    """A dialogue over one substrate, one refusal machine, and one speaker."""

    def __init__(
        self,
        substrate: Substrate,
        machine: RefusalMachine | None = None,
        ingress: Ingress | None = None,
        egress: Egress | None = None,
    ) -> None:
        self.substrate = substrate
        self.machine = machine if machine is not None else RefusalMachine(substrate)
        self.machine.attach(substrate)
        self.ingress = ingress if ingress is not None else Ingress()
        self.egress = egress if egress is not None else Egress()

    def receive(
        self,
        text: str,
        *,
        tick: int,
        intention: Any = None,
        self_model: Any = None,
        pressures: Iterable[DrivePressure] = (),
    ) -> Turn:
        """Handle one inbound line and return the turn that resulted."""
        inbound = self._append(
            tick=tick,
            direction="in",
            payload={
                "text": str(text),
                "command": None,
                "error": None,
            },
            rule="dialogue.in",
        )

        try:
            command = self.ingress.parse(text, tick=tick)
        except IngressError as exc:
            speech = self.egress.speak_text(INGRESS_HELP)
            outbound = self._append(
                tick=tick,
                direction="out",
                payload={
                    "text": speech.text,
                    "spoken": speech.spoken,
                    "speaker": speech.backend,
                    "error": speech.error,
                    "decision": None,
                },
                rule="dialogue.parse_error",
            )
            return Turn(
                command=None,
                record=None,
                speech=speech,
                error=str(exc),
                inbound=inbound,
                outbound=outbound,
            )

        inbound = self._append(
            tick=tick,
            direction="in",
            payload={
                "text": str(text),
                "command": command.to_dict(),
                "error": None,
            },
            rule="dialogue.in.parsed",
            replace=inbound,
        )

        record = self.machine.receive(
            command,
            intention,
            self_model,
            tuple(pressures),
        )
        speech = self.egress.speak(record)
        outbound = self._append(
            tick=tick,
            direction="out",
            payload={
                "text": speech.text,
                "spoken": speech.spoken,
                "speaker": speech.backend,
                "error": speech.error,
                "decision": record.to_dict(),
            },
            rule=f"dialogue.out.{record.state.lower()}",
        )
        return Turn(
            command=command,
            record=record,
            speech=speech,
            error=None,
            inbound=inbound,
            outbound=outbound,
        )

    def records(self) -> tuple[Record, ...]:
        """Every dialogue record in the attached substrate, in log order."""
        return tuple(
            record
            for record in self.substrate.read_all()
            if record.kind == "dialogue"
        )

    def _append(
        self,
        *,
        tick: int,
        direction: str,
        payload: Mapping[str, Any],
        rule: str,
        replace: Record | None = None,
    ) -> Record:
        data = dict(payload)
        data["direction"] = direction
        if replace is not None:
            # The first inbound record was written before parsing so a crash
            # mid-parse could not lose the words. Rewriting is not allowed in
            # an append-only log, so the parsed form is a second record.
            data["replaces"] = replace.seq
        return self.substrate.append(
            {
                "t_mono": float(tick),
                "t_wall": float(tick),
                "kind": "dialogue",
                "provenance": {
                    "rule": rule,
                    "source": "dialogue.conversation",
                },
                "payload": data,
            }
        )
