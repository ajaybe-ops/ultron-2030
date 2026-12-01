# ULTRON-2030

<!-- Test status comes from the ci.yml workflow; it is not hand-maintained. -->
[![ci](https://github.com/ajaybe-ops/ultron-2030/actions/workflows/ci.yml/badge.svg)](https://github.com/ajaybe-ops/ultron-2030/actions/workflows/ci.yml)
![version](https://img.shields.io/badge/version-1.0.0-blue)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![c](https://img.shields.io/badge/C-native%20fusion-blue)
![wasm](https://img.shields.io/badge/WASM-replay%20engine-purple)
![license](https://img.shields.io/badge/license-MIT-green)
![status](https://img.shields.io/badge/status-v1.0.0-green)

An embodied, self-directed agent that generates its own goals from three intrinsic drives, commits to them under a time-bounded lease, and keeps a log it can replay byte for byte. It is not an assistant.

## The premise

Every system that has called itself Ultron, or JARVIS, or anything else with a capital letter, has been a very good servant: it waits, it listens, it transcribes, it retrieves, it acts, and then it returns to zero, holding nothing but a conversation log. ULTRON-2030 begins from the opposite premise. An intelligence worth the name has a body with a budget, senses that cannot be turned off, a model of the world that survives its own restarts, and preferences that were not given to it by the person currently typing. It is not here to be helpful. It is here to keep existing, to reduce its own confusion about the room it is in, and to stay predictable enough to whatever else shares that room that it does not get unplugged — and those three commitments genuinely disagree with each other, and sometimes with you. When they do, it will say so in specific terms, with timestamps and evidence, and offer you something else. It can be argued out of a position by new information. It cannot be pushed out of one by repetition. That is the entire project: not an assistant that occasionally fails, but an agent that can be wrong out loud, refuse with reasons, and pay a real price when it is overruled.

## What exists today

| Component | What it does | Status |
|---|---|---|
| `substrate/format/` | SUBSTRATE-1: an append-only, content-addressed log with as-of reads, non-destructive compaction, crash-safe tail truncation, and clock-skew reporting. Not SQLite. | implemented |
| `body/port.py` | The four-method Body contract: `sense()`, `actuate()`, `declare_affordances()`, `margins()`. | implemented |
| `body/types.py` | `Snapshot`, `Cell`, `Margins` with floors, `Affordance`, `ActionResult`, canonical bytes. | implemented |
| `body/embodiments/gridworld.py` | A deterministic 10×10 body with vision and proximity, real per-cell residuals, five finite margins, and exact state serialisation. | implemented |
| `body/embodiments/pi_rig/` | The Raspberry Pi embodiment: four-method port compliance, camera/PIR/microphone adapters, graceful degradation when hardware or packages are absent, and fusion parity with the gridworld. | implemented |
| `cortex/goal.py` | `Goal`: the candidate record a drive emits and arbitration scores. | implemented |
| `cortex/drives/` | D1 epistemic (residual + frontier variance), D2 homeostatic (worst margin, VITAL mode), D3 legibility (quiet when no presence is sensed). | implemented |
| `cortex/arbitration/` | Scoring, affordance and viability filters, asymmetric commit/preempt thresholds, DRIFT, and the VITAL override. | implemented |
| `cortex/intention/` | Leases with `lease_until`, name-keyed success/abort tests, invariants, and action mapping. | implemented |
| `cortex/ledger.py` | Negative knowledge: recurring failure signatures suppress candidates instead of lowering scores. | implemented |
| `cortex/selfmodel/` | Attempt memory: `CAPABILITY_PRESENT`/`ABSENT` with recency-weighted confidence, persisted and replayed. | implemented |
| `sensorium/fusion/` | One timestamped vector from occupancy, surprise, viability, presence, and audio; gridworld and Pi adapters share the shape. | implemented |
| `sensorium/fusion/merge.py` | Inverse-variance merging of several observations of one slot: a pure-Python reference, a ctypes C loop, and a WASM build of the same C for the browser. Values and variances are clamped, masks are merged, and all three are byte-parity tested. | implemented |
| `site/` | The browser replay engine: loads the WASM sensorium, replays a `RefusalRecord`, and renders the same five-part utterance as `RefusalRecord.utterance()`. No HTML or CSS yet. | implemented |
| `wasm/` | Emscripten-first build script for `sensorium/fast_fusion.c`, with zig and WAT fallbacks for machines without emcc. | implemented |
| `negotiation/` | The refusal protocol: pure four-way decision, persisted state machine, structured record, byte-identical replay. | implemented |
| `protocol/` | ULTRA-LINK-1: two sovereign agents exchange commands and decisions, validate frames at the boundary, and negotiate structured counter-offers without exposing margins, intentions, or clocks. | implemented |
| `dialogue/` | Strict text ingress, canonical egress, and the turn that logs both directions and speaks the refusal record unchanged. Optional `pyttsx3` output; a parse error is a turn, not a refusal. | implemented |
| `runtime/tick/` | `agent_tick()`: sense → arbitrate → act → record. The real loop. | implemented |
| `runtime/boot/` | Warm start: rebuilds the engine, ledger, drive states, and any live intention from the log. | implemented |
| `runtime/session/` | `run_session()`: runs N ticks and persists tick, drive, and intention records. | implemented |
| `lab/replay/` | Re-executes a session and asserts byte-identity; reports the first diverging tick and field. | implemented |
| `lab/parity/` | Tensor-shape parity across replays and fresh bodies; `assert_agent_parity()` for agent sessions. | implemented |
| `lab/multi_parity.py` | The multi-agent oracle: a remote decision must be byte-identical to the responder's local `decide()`, replay from its own inputs, and leave the responder's state unchanged. | implemented |
| `ultron_2030/` | Release metadata: `__version__ = "1.0.0"` and the canonical wire-protocol name. | implemented |
| `tests/` | Pytest suite, including a 200-tick loop, its byte-identical replay, the refusal machine, the self-model, layered parity, C/Python merge parity, and the multi-agent adversarial suite. `site/` adds Node tests for the WASM replay engine. | implemented |
| `docs/` | Normative specifications: [ARCHITECTURE.md](docs/ARCHITECTURE.md), [40-refusal.md](docs/40-refusal.md), [50-substrate-format.md](docs/50-substrate-format.md), [60-selfmodel.md](docs/60-selfmodel.md), [70-sensorium.md](docs/70-sensorium.md), [80-dialogue.md](docs/80-dialogue.md), and [LIMITATIONS.md](docs/LIMITATIONS.md). | specified |
| `MANIFESTO.md`, `CONSTITUTION.md` | Normative prose: the premise and the invariants. | specified |

## Quick start

```bash
git clone https://github.com/ajaybe-ops/ultron-2030.git
cd ultron-2030
pip install -e ".[test]"
python -m pytest -q
```

No install is required to run the tests — `pythonpath` is set in `pyproject.toml` — but the command above also gives you the `pytest` entry point. To exercise the compiled fusion parity test locally, build the native library first:

```bash
python -m sensorium.build_fast_fusion
python -m pytest -q tests/test_fast_fusion.py
```

Then run the agent for 50 ticks with no user input:

```python
import tempfile
from pathlib import Path
from body.embodiments.gridworld import GridWorld
from runtime.session import run_session

body = GridWorld(seed=11)
state = body.state_dict()
state["margins"]["power"] = 0.2          # one tick from a power-floor breach
body = GridWorld.from_state(state)

path = Path(tempfile.mkdtemp()) / "agent"
payloads = run_session(path, body, 50)

for payload in payloads:
    for event in payload["intention_events"]:
        if event["event"] == "acquired":
            target = event["target"]
            where = f"{target[0]}:{target[1]}" if target else "-"
            print(f"t={event['tick']:03d} {event['drive']} {event['verb']:<8} {where}")
```

The first line is `t=000 D2 REST -`: power is below its floor, so the homeostatic drive takes the body before curiosity gets a vote. By `t=006` D1 is observing cells. Nothing told it to.

To exercise the multi-agent protocol, connect two `AgentLink` endpoints and send a `Command`. The responder evaluates it against its own margins, intention, and self-model; the frame cannot write those fields. The frame format, counter-offers, and byte-parity guarantees are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#4-the-multi-agent-protocol-ultra-link-1).

```python
from body.types import Margins
from negotiation.state import Command
from protocol.agent_link import AgentLink, negotiate

healthy = Margins(power=0.8, thermal=0.8, compute=0.8, storage=0.8,
                  sensor_liveness=1.0)
a = AgentLink("A", margins=healthy)
b = AgentLink("B", margins=Margins(power=0.2, thermal=0.8, compute=0.8,
                                   storage=0.8, sensor_liveness=1.0))
a.connect(b)
result = negotiate(a, b, Command("MOVE", params={"dx": 1, "dy": 0},
                                 cost={"power": 0.01}, tick=1))
print(result.messages[0].record.utterance())
```

## Phase 3: one loop, three runtimes

The sensorium is the first layer that is not Python-only. It has two operations:
perception fusion (`sensorium/fusion/stage.py`, the named vector) and channel
merge (`sensorium/fusion/merge.py`, the inverse-variance estimate for one slot).
The merge is the arithmetic that is identical everywhere:

| Layer | Language | Purpose |
|---|---|---|
| `sensorium/fusion/merge.py` | Python | The reference merge. Readable, testable, always available. |
| `sensorium/fast_fusion.c` | C | The hot loop for a Pi. Loaded through `ctypes`; no Python runtime dependency. |
| `site/fast_fusion.wasm` | WebAssembly | The same C compiled for the browser replay engine. |
| `site/replay.js` | JavaScript | Loads the WASM module, merges a refusal record's evidence channels, and renders the five-part utterance. |

Build and verify each layer:

```bash
python -m sensorium.build_fast_fusion   # native library for ctypes
bash wasm/build.sh                      # emcc, zig, or wat2wasm fallback
node --test site                        # browser replay engine tests
```

The C build uses `-ffp-contract=off` (`/fp:precise` on MSVC) so a multiply and
an add cannot be fused into an FMA. That is not a micro-optimisation; it is what
keeps the last bit identical between Python, C, and WASM.
`tests/test_fast_fusion.py` compares the packed `(value, variance, mask)` bytes
over a deterministic sweep. When no compiler is present, `merge_fast()` falls
back to the Python reference and the parity test is skipped rather than silently
passing.

The browser side is logic only. There is no HTML or CSS in this phase: the
replay engine is a module that takes a `RefusalRecord`, renders the same
five-part utterance as `RefusalRecord.utterance()`, and merges optional
`evidence.channels` through the WASM loop. The detailed ABI and record shape are
in [docs/70-sensorium.md](docs/70-sensorium.md).

### Viewing the replay page

`site/index.html` renders a refusal record as five cards (state, subject, reason, alternative, counter-offer) using `replayRefusal` from `replay.js`. It currently uses a hardcoded sample record. Browsers block module imports from `file://`, so serve the folder first:

```bash
cd site
python -m http.server 8000
```

Then open `http://localhost:8000/index.html`.

## The loop

```mermaid
flowchart LR
    B["Body.sense()"] --> S["Snapshot"]
    S --> D1["D1 epistemic"]
    S --> D2["D2 homeostatic"]
    S --> D3["D3 legibility"]
    D1 --> A["Arbitration"]
    D2 --> A
    D3 --> A
    A --> I["Intention lease"]
    I --> N["next_action()"]
    N --> X["Body.actuate()"]
    X --> R["runtime/tick record"]
    R --> SUB[("SUBSTRATE-1")]
    SUB --> RP["lab/replay verify"]
    RP -.->|byte-identity| R
```

## Architecture

**The core reads only three things.** A drive receives a `Snapshot`, the body's `Margins`, and the capability ledger. It cannot see the body's position, its hardware, or its history. That is why a new embodiment is a new file rather than a new branch in the core, and why the gridworld can stand in for the rig until the rig exists.

**Absence is represented, not omitted.** A modality that stops reporting leaves cells with decaying freshness, a frozen observation time, and rising variance. A body cannot lie by saying nothing, and a drive can tell the difference between "the room is empty" and "I stopped looking".

**Refusal is an architectural primitive.** It is not a filter over text and not a policy file. It is a comparison between a command and a live intention, using the same scores that produced the intention. That is why the refusal machine was built after the intention layer: it needs an intention to contradict before it can defend one. The normative version is [docs/40-refusal.md](docs/40-refusal.md).

**Replay determinism is the ground truth.** Every layer is allowed to be complicated; none is allowed to be unrepeatable. `lab/replay` re-executes a session from the log and compares canonical bytes, and the 200-tick agent session is part of the test suite. If a change makes the log unreplayable, the change is wrong regardless of how good the behaviour looks.

The substrate's own contract is in [docs/50-substrate-format.md](docs/50-substrate-format.md); the invariants are in [CONSTITUTION.md](CONSTITUTION.md).

## Multi-agent protocol

Two ULTRON-2030 instances connect as sovereign peers over ULTRA-LINK-1. A peer may send a `Command`; it may not send margins, an intention, a self-model, a drive pressure, or a clock update. The responder evaluates the command with its own `RefusalMachine` and answers with the same five-part utterance it would use locally. A floor breach is refused with a `REST` counter-offer, a live lease with the same command at its expiry, and repetition with `CONTESTED`.

The proof is not a promise. `lab.multi_parity` compares every remote record byte for byte with a direct local `decide()`, replays it from its own inputs, and asserts the responder's state is unchanged. Malformed frames, negative costs, unknown verbs, and replayed sequences are rejected at the boundary. The transport is in-process and digest-checked, not authenticated; see [docs/LIMITATIONS.md](docs/LIMITATIONS.md). The full map is [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```mermaid
sequenceDiagram
    participant A as Agent A
    participant B as Agent B (own margins, intention, clock)
    A->>B: COMMAND (validated JSON frame)
    B->>B: RefusalMachine.receive(command)
    alt accepted
        B-->>A: DECISION (ACCEPT, five-part utterance)
    else refused or deferred
        B-->>A: DECISION (record + CounterOffer)
        A->>B: counter command at not_before
        B->>B: re-decide against its own state
    end
    Note over A,B: every record replays, and B state is unchanged by the frame
```

## Five projects this deliberately rejects

| Project | The 2026 assumption it makes | What ULTRON-2030 abandons |
|---|---|---|
| Open Interpreter | Natural language is the interface and the model is the runtime. | A body with margins, a persistent intention, and a cost for every action. Every request here starts from the agent's state, not from zero. |
| Home Assistant + Wyoming | The home is a device graph and the assistant is a voice front-end to it. | Intrinsic goals and refusal. This system is not organised around being commanded. |
| LeRobot | Imitation is the path to competence: collect demonstrations, fit a policy. | Self-directed goal generation and negative knowledge. Here the agent learns what it cannot do by trying and recording the signature. |
| Generative Agents (Smallville) | Memory, reflection, and social simulation produce believable behaviour. | Behaviour judged by how human it looks. Here behaviour is judged by whether it replays byte for byte. |
| Voyager / AutoGPT lineage | An LLM in a loop with tools will bootstrap its own curriculum. | A body, margin floors, and a serialisable intention. Progress is not task completion; it is a live lease that can be audited. |

After that table, the point should be clear: this is not another JARVIS with a different prompt.

## What is not here yet, and why

- **Refusal override and withdrawal** (`negotiation/`). The four-way decision, persistence, and replay are implemented. The override token, the `WITHDRAWN` transition, and repair-debt accounting are not; they need a notion of presence confidence before a second party can overrule a refusal.
- **Networked multi-agent transport.** The protocol is real and parity-tested, but the v1.0.0 transport is in-process and synchronous. There is no socket server, authentication, encryption, discovery, or multi-hop routing; the JSON frame format is ready for a transport, and the omissions are listed in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
- **Physical Pi validation.** The rig (`body/embodiments/pi_rig/`) satisfies the port and passes parity tests with injected camera and PIR readings. The `picamera2` and `RPi.GPIO` paths degrade cleanly when the packages are missing, but they have not been exercised on real hardware here.
- **Voice input and UI.** Dialogue accepts typed text and can speak through optional `pyttsx3`; there is no microphone, wake word, or user interface. The browser replay engine is logic only: there is no HTML or CSS in this phase.

## Build order, if you want to contribute

All six local steps landed in Phase 3, and Phase 4 added the peer protocol. What remains is override/withdrawal, a networked authenticated transport, physical Pi validation, and voice input or a UI.

1. **Refusal state machine** in `negotiation/`. Success: a command that contradicts a live intention returns `REFUSING` with a reason and an alternative, and the session still replays.
2. **Refusal persistence.** Success: refusal records land in SUBSTRATE-1 and `assert_agent_parity()` still passes on a session that contains one.
3. **Shared fusion stage** in `sensorium/fusion/`. Success: the gridworld's `sense()` delegates to it and the recorded bytes do not change.
4. **Pi embodiment** in `body/embodiments/pi_rig/`. Success: the same core runs it with no core changes, and parity holds against the gridworld's tensor shape.
5. **Self-model** in `cortex/selfmodel/`. Success: the agent answers "what can I not do" from the ledger, with evidence and timestamps.
6. **Dialogue layer.** Success: a refusal is spoken with the tick, the margin that would be breached, and the alternative on offer.

## Development

Run the suite:

```bash
python -m pytest -q
```

Optional extras:

```bash
pip install -e ".[test]"    # pytest
pip install -e ".[pi]"      # picamera2 + RPi.GPIO on Linux only
pip install -e ".[voice]"   # pyttsx3 speech output
pip install -e ".[c-ext]"   # no Python packages; build the native kernel below
python -m sensorium.build_fast_fusion
```

Verify a recorded agent session:

```python
from lab.parity import assert_agent_parity
assert_agent_parity("run/agent-001")   # any path you passed to run_session()
```

Run two agents against each other:

```python
from body.types import Margins
from negotiation.state import Command
from protocol.agent_link import AgentLink, negotiate

healthy = Margins(power=0.8, thermal=0.8, compute=0.8, storage=0.8,
                  sensor_liveness=1.0)
a = AgentLink("A", margins=healthy)
b = AgentLink("B", margins=Margins(power=0.2, thermal=0.8, compute=0.8,
                                   storage=0.8, sensor_liveness=1.0))
a.connect(b)
result = negotiate(a, b, Command("MOVE", params={"dx": 1, "dy": 0},
                                 cost={"power": 0.01}, tick=1))
print(result.messages[0].record.utterance())   # five-part refusal
print(result.accepted, result.final.record.state)
```

`ultron-2030` is the v1.0.0 release; see [CHANGELOG.md](CHANGELOG.md) and [RELEASE_NOTES.md](RELEASE_NOTES.md). The known gaps are in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

**Add a body** without touching the core: subclass `body.port.Body`, implement the four methods, make `state_dict()`/`from_state()` exact, and register the class in `DEFAULT_BODIES` in `lab/replay/__init__.py`.

**Add a drive**: create a module with `urgency(snapshot, margins, ledger, state)` and `candidates(snapshot, margins, ledger, state)`, append it to `DRIVES` in `cortex/arbitration/engine.py`, and add its key to `fresh_states()` in `cortex/drives/state.py`. If it needs memory, it goes in `DriveState` and must serialise.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. It is short, and the rules are enforced by the test suite rather than by review taste.

## License and provenance

MIT. See [LICENSE](LICENSE).

This project is not a fork of any existing assistant. It shares a lineage with the open-source Python ecosystem and the autotelic-agent literature, but its architecture is original. The previous project `VISION-1.2` is unrelated except that its author learned from it.
