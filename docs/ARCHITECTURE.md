# Architecture — ULTRON-2030 v1.0.0

Normative for the release shape. The layer boundaries are older than the
version number; what v1.0.0 adds is a peer protocol that preserves them.

## 1. The claim

ULTRON-2030 is a Python agent core, a C fusion kernel, a WebAssembly
verification path, and a multi-agent refusal protocol. The three runtimes do
not duplicate decisions:

| Runtime | Owns | Does not own |
|---|---|---|
| Python | substrates, bodies, drives, arbitration, intentions, refusal, dialogue, protocol | floating-point merge hot loops |
| C | `sensorium/fast_fusion.c`, the inverse-variance channel merge | policy, memory, refusal |
| WebAssembly | the same C compiled for `site/replay.js` verification | a live agent, a second policy |

The core reads exactly three things: a `Snapshot`, the body's `Margins`, and the
capability ledger. Commands arrive through one narrow door (`Command`) and leave
as one auditable record (`RefusalRecord`).

## 2. Layer map

```
body/                 port + GridWorld + PiRig
substrate/format/     SUBSTRATE-1 append-only log
cortex/               drives -> arbitration -> intention -> ledger/self-model
negotiation/          pure four-way decision + stateful machine + replay
dialogue/             strict ingress, canonical egress, one turn
protocol/             ULTRA-LINK-1 peer command/decision channel
runtime/              tick kernel, boot, session
sensorium/            fusion stage + Python/C merge
site/ + wasm/         WASM build and browser replay verifier
lab/                  replay, parity, multi-agent parity oracle
```

Dependencies point inward. `protocol/` imports `negotiation/` and `body/`; the
core never imports `protocol/`. `lab/` may import anything; the core may not
import `lab/`.

## 3. One local tick

```
Body.sense() -> Snapshot
      -> D1/D2/D3 urgency and candidates
      -> arbitration (affordance + viability filters)
      -> Intention lease
      -> next_action()
      -> Body.actuate()
      -> runtime/tick records the snapshot, intention, and result
```

The local command path is just as narrow:

```
Command -> RefusalMachine.receive -> decide() -> RefusalRecord -> utterance
```

`decide()` is pure. It receives the current intention, the command, a detached
self-model snapshot, and the drive pressures arbitration already computed. It
performs no I/O and mutates nothing, which is why a refusal can be re-decided
from its own record.

## 4. The multi-agent protocol (ULTRA-LINK-1)

Two `protocol.agent_link.AgentLink` instances connect and exchange two frame
kinds:

| Frame | Payload | Meaning |
|---|---|---|
| `COMMAND` | a `Command.to_dict()` | a peer's request |
| `DECISION` | a `RefusalRecord.to_dict()` and an optional `CounterOffer` | the responder's answer |

The receiving agent runs the *same* `RefusalMachine.receive` as its local loop.
The five-part utterance is therefore not a special agent-to-agent dialect; it
is the same grammar, with the same state, subject, evidence, alternative, and
counter-offer.

### 4.1 Sovereignty

A frame may contain a command. It may not contain margins, an intention, a
self-model, drive pressures, or a clock update. The responder reads those from
its own state at decision time. In particular:

- **The local clock owns lease expiry.** A sender's `tick` is recorded as data;
  it does not expire the responder's intention. A peer cannot send
  `tick=10_000` to free a claimed cell.
- **The boundary validates before `decide()`.** Unknown verbs, non-integer
  parameters, negative or non-finite costs, and malformed targets are
  `ProtocolError`, not commands. A negative cost cannot buy headroom.
- **Repetition is still repetition.** A peer that resends without new
  information gets `CONTESTED`, not a second vote.
- **One protecting lease is enough.** If the responder's intention carries an
  invariant, a non-concordant command is an invariant conflict and is refused.

### 4.2 Counter-offers

`CounterOffer` is derived from the refusal record's own fields, not from a
separate negotiator:

- a floor breach offers `REST` at `tick + 1` (`basis="restore:<margin>"`);
- a live lease offers the same command at `max(tick + 1, lease_until)`
  (`basis="after:<state>"`).

`protocol.agent_link.negotiate()` follows those offers in tests and offline
harnesses. It advances a simulation clock on both peers; it never edits the
responder's intention or margins.

### 4.3 Integrity boundary

`LinkMessage.digest` is SHA-256 over the canonical frame body. `LinkMessage.verify`
detects corruption and accidental mutation, and `from_json` verifies on read.
This is **not** authentication: an attacker who can produce a frame can also
recompute a digest. Authentication, encryption, and a socket transport are
listed in [LIMITATIONS.md](LIMITATIONS.md), not pretended here.

## 5. Replay and parity

`lab/replay` re-executes a recorded session and compares canonical bytes.
`lab/parity` checks structure across bodies and layers. `lab/multi_parity`
extends the oracle to the link:

1. capture the responder's margins, live intention, self-model, pressures, and
   local clock;
2. send the command through the link;
3. compare the response record byte for byte with a direct local `decide()`
   using those captured inputs;
4. replay the record from its own inputs;
5. assert the captured state is unchanged.

`manipulation_suite()` feeds negative costs, unknown verbs, non-integer
parameters, floor-crossing spends, repetition, and an absurd tick. Rejected
frames must leave state untouched; accepted or refused frames must match the
local oracle. The test is not "the peer was polite"; it is "the peer has no
writable surface".

## 6. Failure behaviour

| Failure | Behaviour |
|---|---|
| malformed frame | `ProtocolError`; no decision, no state change |
| digest mismatch | `ProtocolError`; frame is not trusted |
| replayed sequence | `ProtocolError`; the frame is not re-executed |
| not connected / wrong peer | `ProtocolError`; no implicit pairing |
| unparsable text | a dialogue turn with `decision=null`, never a refusal |
| missing C library | `merge_fast()` falls back to the Python reference |
| missing Pi packages | the rig reports what is absent; construction does not raise |

## 7. Release gates

A v1.0.0 candidate is accepted only when:

- `python -m pytest -q` is green;
- `python -m compileall -q .` is clean;
- CI builds the native fusion library on the test matrix;
- CI builds the WASM module and runs `node --test site`;
- `lab.multi_parity.assert_multi_agent_parity` passes its adversarial suite.

The normative protocol documents are
[40-refusal.md](40-refusal.md), [50-substrate-format.md](50-substrate-format.md),
[60-selfmodel.md](60-selfmodel.md), [70-sensorium.md](70-sensorium.md), and
[80-dialogue.md](80-dialogue.md). This document is the cross-layer map.
