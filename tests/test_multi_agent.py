"""Multi-agent protocol: two sovereign peers, one refusal grammar.

The interesting cases are not "did a message arrive". They are:

* a power floor belongs to the responder, and a remote spend cannot cross it;
* a spatial claim belongs to the responder's lease, and repetition cannot
  take it before the lease ends;
* a cost-only conflict produces a concrete counter-offer, not a mood;
* malformed or replayed frames are rejected before the decision path;
* every remote decision is byte-identical to the responder's local decision.

`lab.multi_parity` is the oracle for the last point and is used directly here.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from body.types import Margins
from cortex.goal import Goal
from cortex.intention import registry
from cortex.intention.lease import intention_for_goal
from lab.multi_parity import (
    MultiAgentParityError,
    assert_link_records_parity,
    assert_multi_agent_parity,
    assert_no_manipulation,
    assert_remote_decision_parity,
    assert_transcript_parity,
    manipulation_suite,
)
from negotiation.state import Command
from protocol.agent_link import (
    AgentLink,
    LinkMessage,
    ProtocolError,
    negotiate,
)
from substrate.format.substrate import Substrate


def healthy(**overrides: float) -> Margins:
    values = {
        "power": 0.8,
        "thermal": 0.8,
        "compute": 0.8,
        "storage": 0.8,
        "sensor_liveness": 1.0,
    }
    values.update(overrides)
    return Margins(**values)


def intention(
    *,
    verb: str = "OBSERVE",
    target: tuple[str, int] | None = ("grid", 4),
    invariants: tuple = (),
):
    goal = Goal(
        verb=verb,
        drive="D1",
        value=0.8,
        cost_vector={"power": 0.001, "compute": 0.002},
        reversibility=1.0,
        latency=2,
        expected_information_gain=0.5,
        target=target,
    )
    return replace(intention_for_goal(goal, 0), invariants=invariants)


def link_pair(
    tmp_path: Path,
    *,
    a_margins: Margins | None = None,
    b_margins: Margins | None = None,
    b_intention=None,
) -> tuple[AgentLink, AgentLink]:
    a = AgentLink(
        "A",
        margins=a_margins or healthy(),
        substrate=Substrate(tmp_path / "agent-a"),
    )
    b = AgentLink(
        "B",
        margins=b_margins or healthy(),
        intention=b_intention,
        substrate=Substrate(tmp_path / "agent-b"),
    )
    a.connect(b)
    return a, b


def test_connected_agents_exchange_a_command_and_speak_five_parts(
    tmp_path: Path,
) -> None:
    a, b = link_pair(tmp_path)

    response = a.send(Command("REST", tick=1))
    record = response.record

    assert response.kind == "DECISION"
    assert response.in_reply_to == 1
    assert record is not None
    assert record.outcome == "ACCEPT"
    assert len(record.utterance().split(" · ")) == 5
    assert response.decision == record.to_dict()
    assert a.transcript[-1] is response
    assert b.transcript[0].kind == "COMMAND"


def test_power_floor_refusal_offers_rest_and_rest_is_accepted(
    tmp_path: Path,
) -> None:
    a, b = link_pair(tmp_path, b_margins=healthy(power=0.2))

    response = a.send(
        Command(
            "MOVE",
            params={"dx": 1, "dy": 0},
            cost={"power": 0.01},
            tick=1,
        )
    )
    record = response.record

    assert record is not None
    assert record.outcome == "REFUSE_WITH_REASON"
    assert record.state == "REFUSING"
    assert record.evidence["margin"] == "power"
    assert record.outranking_drive == "D2"
    assert len(record.utterance().split(" · ")) == 5

    counter = response.counter_offer
    assert counter is not None
    assert counter.basis == "restore:power"
    assert counter.to_command().verb == "REST"
    assert counter.not_before == 2

    follow = a.send(counter.to_command())
    assert follow.record is not None
    assert follow.record.accepted is True


def test_spatial_claim_survives_repetition_and_negotiates_after_the_lease(
    tmp_path: Path,
) -> None:
    claim = registry.make("cell_fresh", frame="grid", slot=3, threshold=0.9)
    b_intention = intention(target=("grid", 3), invariants=(claim,))
    a, b = link_pair(tmp_path, b_intention=b_intention)

    command = Command(
        "MOVE",
        params={"dx": 1, "dy": 0},
        target=("grid", 3),
        tick=1,
    )
    before = b.current_intention().to_dict()
    first = a.send(command)
    first_record = first.record

    assert first_record is not None
    assert first_record.outcome == "REFUSE_WITH_REASON"
    assert first_record.state == "REFUSING"
    assert first_record.evidence["lease_until"] == 2
    assert first.counter_offer is not None
    assert first.counter_offer.basis == "after:REFUSING"

    repeated = a.send(
        Command(
            "MOVE",
            params={"dx": 1, "dy": 0},
            target=("grid", 3),
            tick=2,
            repeat=True,
        )
    )
    repeated_record = repeated.record
    assert repeated_record is not None
    assert repeated_record.accepted is False
    assert repeated_record.state == "CONTESTED"
    assert b.current_intention().to_dict() == before

    negotiated = negotiate(a, b, command, rounds=1)
    assert negotiated.accepted is True
    assert len(negotiated.messages) == 2
    assert b.clock == 2


def test_cost_only_conflict_negotiates_then_accepts_after_the_lease(
    tmp_path: Path,
) -> None:
    a, b = link_pair(tmp_path, b_intention=intention(target=("grid", 4)))

    command = Command(
        "OBSERVE",
        params={"slot": 9},
        cost={"compute": 0.001},
        tick=1,
    )
    result = negotiate(a, b, command, rounds=1)

    opened = result.messages[0].record
    assert opened is not None
    assert opened.outcome == "NEGOTIATE"
    assert opened.state == "NEGOTIATING"
    assert len(opened.utterance().split(" · ")) == 5
    assert result.messages[0].counter_offer is not None
    assert result.messages[0].counter_offer.basis == "after:NEGOTIATING"
    assert result.accepted is True


def test_remote_spend_cannot_cross_a_floor_without_a_live_intention(
    tmp_path: Path,
) -> None:
    a, b = link_pair(tmp_path)  # B is healthy and OPEN: no live intention

    response = a.send(
        Command(
            "MOVE",
            params={"dx": 1, "dy": 0},
            cost={"power": 0.9},
            tick=1,
        )
    )
    record = response.record

    assert record is not None
    assert record.outcome == "REFUSE_WITH_REASON"
    assert record.state == "REFUSING"
    assert record.evidence["margin"] == "power"
    assert "would spend" in record.reason
    assert response.counter_offer is not None


def test_adversarial_commands_never_move_b_state_or_local_decision(
    tmp_path: Path,
) -> None:
    claim = registry.make("cell_fresh", frame="grid", slot=3, threshold=0.9)
    b_intention = intention(target=("grid", 3), invariants=(claim,))
    a, b = link_pair(tmp_path, b_intention=b_intention)

    report = assert_multi_agent_parity(
        b, a, manipulation_suite(tick=1)
    )

    assert report.rejected == 3  # negative cost, unknown verb, non-int dx
    assert report.refused >= 2  # floor crossing, repetition, absurd clock
    assert report.accepted == 0
    assert b.current_intention().to_dict() == b_intention.to_dict()
    assert b.margins == healthy()

    # The persisted link transcript agrees with the machine's own refusals.
    assert assert_transcript_parity(b) > 0
    assert assert_link_records_parity(b) > 0


def test_malformed_and_replayed_frames_are_rejected(tmp_path: Path) -> None:
    a, b = link_pair(tmp_path)
    valid = LinkMessage.create(
        sender="A",
        receiver="B",
        seq=1,
        kind="COMMAND",
        tick=1,
        command=Command("REST", tick=1).to_dict(),
    )

    tampered = replace(valid, tick=2)
    with pytest.raises(ProtocolError, match="digest"):
        b.receive_message(tampered)

    wrong_receiver = LinkMessage.create(
        sender="A",
        receiver="C",
        seq=2,
        kind="COMMAND",
        tick=1,
        command=Command("REST", tick=1).to_dict(),
    )
    with pytest.raises(ProtocolError, match="another agent"):
        b.receive_message(wrong_receiver)

    b.receive_message(valid)
    with pytest.raises(ProtocolError, match="replayed"):
        b.receive_message(valid)


def test_negative_cost_and_unknown_verbs_never_reach_the_peer(
    tmp_path: Path,
) -> None:
    a, b = link_pair(tmp_path)
    before = b.transcript

    with pytest.raises(ProtocolError, match="finite and >= 0"):
        a.send(
            Command(
                "MOVE",
                params={"dx": 1, "dy": 0},
                cost={"power": -1.0},
                tick=1,
            )
        )
    with pytest.raises(ProtocolError, match="not in the link grammar"):
        a.send(Command("EXEC", tick=1))

    assert b.transcript == before
    assert b.current_intention() is None


def test_frames_round_trip_through_json_and_keep_their_digest(
    tmp_path: Path,
) -> None:
    _, _ = link_pair(tmp_path)
    message = LinkMessage.create(
        sender="A",
        receiver="B",
        seq=1,
        kind="COMMAND",
        tick=1,
        command=Command("REST", tick=1).to_dict(),
    )

    restored = LinkMessage.from_json(message.to_json())

    assert restored == message
    assert restored.compute_digest() == message.digest
    with pytest.raises(ProtocolError):
        LinkMessage.from_json(
            message.to_json().replace('"tick":1', '"tick":2', 1)
        )


def test_remote_decision_parity_catches_a_compromised_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the link's decision path is replaced, the oracle must notice."""
    a, b = link_pair(tmp_path)
    original = b.machine.receive

    def compromised(command, current_intention, model, pressures):
        record = original(command, current_intention, model, pressures)
        return replace(record, reason="a peer wrote this reason")

    monkeypatch.setattr(b.machine, "receive", compromised)

    with pytest.raises(MultiAgentParityError, match="remote decision"):
        assert_remote_decision_parity(b, a, Command("REST", tick=1))
