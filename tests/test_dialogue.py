"""Dialogue: strict ingress, canonical egress, and the turn that joins them.

The layer is tested at three seams, because each can fail independently:

* ingress must parse only the small grammar and report everything else;
* egress must say the record's own utterance, unchanged, and report a speaker
  failure instead of raising;
* the conversation must write both directions to SUBSTRATE-1, so a refusal that
  was spoken can be reconstructed from the log alone.

A parse error is a turn too, but it is never a refusal: the agent did not
understand the request, which is a different fact from declining it.
"""

from __future__ import annotations

from pathlib import Path

from body.types import Margins
from dialogue import (
    INGRESS_HELP,
    Conversation,
    Egress,
    Ingress,
    IngressError,
    NullSpeaker,
    RecordingSpeaker,
    Speech,
    parse_command,
)
from negotiation import Command, RefusalState, pressures_from_margins
from substrate.format.substrate import Substrate


def low_power() -> Margins:
    return Margins(
        power=0.2,
        thermal=0.8,
        compute=0.8,
        storage=0.8,
        sensor_liveness=1.0,
    )


# ------------------------------------------------------------------ ingress


def test_parse_accepts_the_five_supported_forms() -> None:
    assert parse_command("move 1 -2", tick=4) == Command(
        "MOVE", params={"dx": 1, "dy": -2}, tick=4
    )
    assert parse_command("observe 7", tick=4) == Command(
        "OBSERVE", params={"slot": 7}, tick=4
    )
    assert parse_command("look at 7", tick=4) == Command(
        "OBSERVE", params={"slot": 7}, tick=4
    )
    assert parse_command("listen", tick=4) == Command("LISTEN", tick=4)
    assert parse_command("rest", tick=4) == Command("REST", tick=4)


def test_parse_is_case_and_punctuation_insensitive_without_inferring_more() -> None:
    assert parse_command("  Move 1, 0.  ") == Command(
        "MOVE", params={"dx": 1, "dy": 0}
    )
    assert parse_command("Look at 3!") == Command("OBSERVE", params={"slot": 3})


def test_parse_rejects_anything_outside_the_grammar() -> None:
    bad = [
        "",
        "   ",
        "please move 1 0",
        "move 1",
        "move 1 0 2",
        "move one zero",
        "observe",
        "observe 1 2",
        "look 3",
        "look at",
        "listen now",
        "rest please",
        "fly 10",
        None,
    ]
    for text in bad:
        try:
            parse_command(text)  # type: ignore[arg-type]
        except IngressError:
            continue
        raise AssertionError(f"expected IngressError for {text!r}")


def test_ingress_wrapper_uses_the_same_grammar() -> None:
    assert Ingress().parse("rest", tick=2) == Command("REST", tick=2)


# ------------------------------------------------------------------- egress


def test_null_speaker_reports_that_it_did_not_speak() -> None:
    speech = Egress().speak_text("hello")

    assert speech == Speech(
        text="hello", backend="NullSpeaker", spoken=False, error=None
    )


def test_recording_speaker_receives_the_text_verbatim() -> None:
    speaker = RecordingSpeaker()
    egress = Egress(speaker)

    speech = egress.speak_text("STATE · subject · reason")

    assert speaker.lines == ["STATE · subject · reason"]
    assert speech.text == speaker.lines[0]
    assert speech.spoken is True
    assert speech.backend == "RecordingSpeaker"


def test_a_broken_speaker_is_reported_not_raised() -> None:
    class BrokenSpeaker:
        def speak(self, text: str) -> None:
            raise RuntimeError("no audio device")

    speech = Egress(BrokenSpeaker()).speak_text("hello")

    assert speech.spoken is False
    assert speech.error == "RuntimeError: no audio device"
    assert speech.text == "hello"


# ------------------------------------------------------------- conversation


def test_accepted_command_speaks_the_record_and_logs_both_directions(
    tmp_path: Path,
) -> None:
    speaker = RecordingSpeaker()
    substrate = Substrate(tmp_path / "log")
    conversation = Conversation(substrate, egress=Egress(speaker))

    turn = conversation.receive("rest", tick=3)

    assert turn.ok is True
    assert turn.error is None
    assert turn.command == Command("REST", tick=3)
    assert turn.record is not None
    assert turn.record.state == RefusalState.OPEN.value
    assert turn.utterance == turn.record.utterance()
    assert speaker.lines == [turn.record.utterance()]

    dialogue = conversation.records()
    assert [r.payload["direction"] for r in dialogue] == ["in", "in", "out"]
    assert dialogue[0].provenance["rule"] == "dialogue.in"
    assert dialogue[1].provenance["rule"] == "dialogue.in.parsed"
    assert dialogue[1].payload["replaces"] == dialogue[0].seq
    assert dialogue[1].payload["command"]["verb"] == "REST"
    assert dialogue[2].payload["decision"] == turn.record.to_dict()
    assert dialogue[2].payload["text"] == turn.record.utterance()

    assert [r.kind for r in substrate.read_all()] == [
        "dialogue",
        "dialogue",
        "refusal",
        "dialogue",
    ]


def test_refusal_is_spoken_with_its_reason_and_alternative(tmp_path: Path) -> None:
    speaker = RecordingSpeaker()
    conversation = Conversation(
        Substrate(tmp_path / "log"), egress=Egress(speaker)
    )

    turn = conversation.receive(
        "move 1 0",
        tick=5,
        pressures=pressures_from_margins(low_power()),
    )

    assert turn.record is not None
    assert turn.record.state == RefusalState.REFUSING.value
    assert turn.record.outranking_drive == "D2"
    assert turn.record.evidence["margin"] == "power"
    assert turn.utterance == turn.record.utterance()
    assert len(turn.utterance.split(" · ")) == 5
    assert "power" in turn.utterance
    assert "REST" in turn.utterance
    assert speaker.lines == [turn.utterance]
    assert turn.outbound.provenance["rule"] == "dialogue.out.refusing"


def test_parse_error_is_a_turn_but_not_a_refusal(tmp_path: Path) -> None:
    speaker = RecordingSpeaker()
    substrate = Substrate(tmp_path / "log")
    conversation = Conversation(substrate, egress=Egress(speaker))

    turn = conversation.receive("please open the pod bay doors", tick=9)

    assert turn.ok is False
    assert turn.command is None
    assert turn.record is None
    assert turn.error
    assert turn.utterance == INGRESS_HELP
    assert speaker.lines == [INGRESS_HELP]
    assert turn.outbound.provenance["rule"] == "dialogue.parse_error"
    assert turn.outbound.payload["decision"] is None

    # Only the two dialogue records: an unparsed sentence is not a decision.
    assert [r.kind for r in substrate.read_all()] == ["dialogue", "dialogue"]


def test_dialogue_survives_a_reopen_and_stays_byte_identical(tmp_path: Path) -> None:
    path = tmp_path / "log"
    first = Conversation(Substrate(path), egress=Egress(RecordingSpeaker()))
    turn = first.receive("observe 4", tick=11)

    reopened = Substrate(path)
    records = [r for r in reopened.read_all() if r.kind == "dialogue"]

    assert [r.encode() for r in records] == [
        r.encode() for r in first.records()
    ]
    assert records[-1].payload["decision"] == turn.record.to_dict()
    assert records[-1].payload["text"] == turn.record.utterance()


def test_conversation_reuses_an_attached_machine(tmp_path: Path) -> None:
    substrate = Substrate(tmp_path / "log")
    conversation = Conversation(substrate)
    conversation.receive("rest", tick=1)
    conversation.receive("move 1 0", tick=2, pressures=pressures_from_margins(low_power()))

    assert conversation.machine.state is RefusalState.REFUSING
    assert len(conversation.machine.records()) == 2
    assert conversation.machine.last is not None
    assert conversation.machine.last.state == RefusalState.REFUSING.value
