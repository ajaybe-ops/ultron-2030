# Changelog

All notable changes to ULTRON-2030. The project uses one release line for
v1.0.0; earlier phases are recorded as the baseline that produced it.

## v1.0.0 — 2026-12-01

### Phase 4 — Multi-agent refusal protocol

- Added `protocol/agent_link.py` implementing ULTRA-LINK-1: two sovereign
  `AgentLink` peers exchanging `COMMAND` and `DECISION` frames.
- Remote commands run through the responder's own `RefusalMachine.receive`;
  no frame can write margins, intention, self-model, pressures, or clock.
- Added `CounterOffer`: a floor breach offers `REST`; a live lease offers the
  same command at `max(tick + 1, lease_until)`.
- Added boundary validation for unknown verbs, non-integer parameters,
  malformed targets, and negative or non-finite costs.
- Added digest-checked, JSON-compatible frames, per-sender sequence rejection,
  and persisted `kind="link"` records in SUBSTRATE-1.
- Added `lab/multi_parity.py`: remote decisions are compared byte for byte with
  the responder's local `decide()`, replay from their own inputs, and leave the
  responder's state unchanged.
- Added `tests/test_multi_agent.py` covering accepted turns, power-floor
  refusal, spatial claims, cost-only negotiation, adversarial commands,
  malformed/replayed frames, and a compromised-machine oracle test.

### Phase 5 — Final hardening and release

- Bumped `pyproject.toml` and `ultron_2030/__init__.py` to `1.0.0`.
- Declared extras: `.[test]`, `.[pi]`, `.[c-ext]`, `.[voice]`.
- Added `docs/ARCHITECTURE.md`, `docs/LIMITATIONS.md`, `CHANGELOG.md`, and
  `RELEASE_NOTES.md`.
- Added `RELEASE_v1.0.0.md` as the canonical GitHub release text, and refreshed
  the README version badge and multi-agent Quick Start.
- Updated `README.md` and `MANIFESTO.md` for the v1.0.0 architecture.
- Added a CI parity job that builds the native fusion library, builds the WASM
  module, runs the Python fusion/C parity tests, and runs `node --test site`.
- Added release metadata tests that keep pyproject, the package version, the
  protocol name, and the extra declarations in agreement.

## Phase 3 baseline (pre-1.0.0)

- SUBSTRATE-1: append-only, content-addressed log with as-of reads,
  non-destructive compaction, crash-safe tail truncation, and clock-skew
  reporting.
- Body port: `sense`, `actuate`, `declare_affordances`, `margins`.
- GridWorld and Raspberry Pi rig embodiments, with exact state serialisation
  and structural/fusion parity.
- Drives D1 epistemic, D2 homeostatic, D3 legibility.
- Arbitration with affordance and viability filters, asymmetric commit/preempt,
  DRIFT, and the VITAL override.
- Intention leases with success/abort specs, invariants, and action mapping.
- Capability ledger and self-model with `CAPABILITY_PRESENT`/`ABSENT`.
- Refusal machine: pure four-way decision, persisted state machine, five-part
  utterance, and byte-identical refusal replay.
- Shared sensorium fusion stage; Python reference merge, ctypes C loop, and a
  WASM build of the same C with byte parity.
- Browser replay engine (`site/`) that loads the WASM kernel and renders the
  same five-part utterance.
- Dialogue layer: strict ingress grammar, canonical egress, optional
  `pyttsx3`, and dialogue records that log both directions.
- Runtime tick kernel, boot, session runner, replay verification, and layered
  parity harnesses.
- CI across Linux, Windows, and macOS, plus a WASM replay job and a
  `compileall` lint job.

## Phase 2 (pre-1.0.0)

- Drives, arbitration, intention leases, the capability ledger, and the agent
  loop: sense → arbitrate → act → record.
- Warm boot from the log, session recording, and byte-identical replay of agent
  sessions.

## Phase 1 (pre-1.0.0)

- SUBSTRATE-1 format and durability rules.
- The four-method body port and the deterministic 10×10 gridworld.
- Snapshot, cell, margin, affordance, and action-result types with canonical
  bytes and digests.

## Notes

- Known gaps are tracked in [docs/LIMITATIONS.md](docs/LIMITATIONS.md), not
  hidden in the changelog.
- The C backend is optional at import time and required only for C parity; the
  Python reference is always available.
