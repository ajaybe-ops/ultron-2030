# Contributing to ULTRON-2030

The rules here are enforced by the test suite more than by review. Read them
before opening a pull request; they are short and they do not bend.

## Ground rules

1. **Standard library and pytest only for Python.** No Python runtime
   dependencies. The C fusion loop is optional: a checkout without a compiler
   must still pass every test through the pure-Python fallback. The browser
   client is dependency-free JavaScript.
2. **Every new behaviour gets a test.** A behaviour without a test is a claim
   without evidence, and this repository does not ship claims.
3. **Replay must stay byte-identical.** Run `python -m pytest -q`. The 200-tick
   agent session and its replay are part of the suite. If they fail, fix the
   change, not the test.
4. **Every module has a docstring** that says why it exists, not what its
   functions are named. No TODOs and no commented-out code.
5. **No new abstractions without a home.** If a shared type is genuinely
   missing, add it to `body/types.py` with a docstring explaining why it could
   not live where it was first needed.
6. **Do not edit `MANIFESTO.md`, `CONSTITUTION.md`, or the normative files in
   `docs/`** to make a test pass. If the code and the document disagree, say so
   in the pull request.
7. **Do not change the SUBSTRATE-1 on-disk format** without a new format string
   and a migration note. Old logs must remain readable.

## Running the checks

```bash
python -m pytest -q
```

Build and check the compiled sensorium, then the browser replay engine:

```bash
python -m sensorium.build_fast_fusion   # native ctypes library
bash wasm/build.sh                      # emcc, zig, or wat2wasm
node --test site
```

The C parity test is skipped when no native library is present. CI builds the
library on Ubuntu and Windows, so a skipped parity test locally is not a pass
for a release.

To verify a specific recorded session:

```python
from lab.parity import assert_agent_parity
assert_agent_parity("run/agent-001")
```

## Adding a drive

1. Create `cortex/drives/<name>.py` with `urgency(snapshot, margins, ledger,
   state)` and `candidates(snapshot, margins, ledger, state)`.
2. Add any persistent memory to `DriveState` in `cortex/drives/state.py`, with
   `to_dict`/`from_dict`. Unserialised memory cannot be replayed.
3. Append the module to `DRIVES` in `cortex/arbitration/engine.py` and add its
   key to `fresh_states()`.
4. Add tests in `tests/test_drives.py` for the urgency formula on a hand-built
   snapshot, and for the candidate set.

A drive that has nothing to say is allowed. D3 is quiet in the gridworld and
still runs every tick; that is the design, not a gap.

## Adding a body

1. Subclass `body.port.Body` and implement `sense`, `actuate`,
   `declare_affordances`, and `margins`.
2. Make `state_dict()` and `from_state()` exact. Replay reconstructs the body
   from the previous tick's state and nothing else.
3. Register the class in `DEFAULT_BODIES` in `lab/replay/__init__.py`.
4. Do not import the body from the core. If a core module needs to know the
   class name, the change is in the wrong layer.

## Reporting a replay divergence

Include the tick index, the field path, and the expected and actual values.
`ReplayDivergence` carries all four. A divergence is a bug in the code that
introduced it, never in the harness.

## Adding a sensorium backend

The reference merge is `sensorium/fusion/merge.py`. The C loop in
`sensorium/fast_fusion.c` must perform the same operations in the same order,
with floating-point contraction disabled. A backend is correct only when
`tests/test_fast_fusion.py` shows byte-identical output for the deterministic
sweep; "close enough" is a replay divergence waiting to happen. The WASM module
is built from the same C source and consumed by `site/replay.js`.

## Adding a peer protocol feature

1. Put the frame in `protocol/agent_link.py`; validate it at the boundary
   before `decide()` sees it.
2. Never add a remote setter for margins, intention, self-model, pressures, or
   clock. A peer may send a command, not state.
3. Add the adversarial case to `lab.multi_parity.manipulation_suite()` and keep
   `assert_multi_agent_parity` green.
4. Record the packet in SUBSTRATE-1 as `kind="link"` if it changes the decision
   path, and extend `docs/ARCHITECTURE.md`.

## Out of scope for now

Refusal override and withdrawal (`negotiation/`), a networked authenticated
transport for `protocol/`, physical validation of the Pi rig
(`body/embodiments/pi_rig/`), and voice input or a UI remain. The rig and the
dialogue layer are implemented and tested with injected sensors and typed text;
a physical rig and a microphone are still needed to exercise the hardware and
speech-recognition paths. Pull requests that add a fourth drive or another new
embodiment before the refusal machine's override path exists are premature.

## Commit messages

One line, active voice, and what changed in the behaviour. "Add viability
filter" is good. "Fix stuff" is not.
