# Known limitations — v1.0.0

This file is the honest edge of the release. If a claim is not here, it is not
implemented. Nothing below is a placeholder for a feature that already exists
elsewhere.

## Multi-agent transport

- **In-process only.** `AgentLink` connects two objects synchronously. There is
  no socket server, framing layer, reconnection logic, or discovery protocol.
  The JSON frame format is transport-ready, but a network transport is not
  shipped.
- **No authentication or encryption.** `LinkMessage.digest` is an integrity
  check, not a signature. A peer that can write a frame can recompute the
  digest. There is no identity attestation, TLS, or key exchange. Do not expose
  the link to an untrusted network as-is.
- **Two peers per link.** Each `AgentLink` has one connected peer. There is no
  room, broadcast, multi-hop routing, or group negotiation.
- **No distributed clock or shared allocator.** Each agent has a local logical
  clock. Lease expiry is owned by the responder, which prevents a sender from
  advancing it. `negotiate()` advances both simulation clocks for tests; that
  is a harness convenience, not a consensus protocol.
- **Power leases are refusal-level.** A peer's power spend is evaluated against
  the responder's margins and refused if it would cross a floor. There is no
  shared battery ledger, reservation system, or accounting across more than one
  peer.
- **No durable link replay across restarts.** Link frames are written to
  SUBSTRATE-1 when a substrate is supplied, and the records are parity-checked,
  but there is no reconnect-and-resume handshake.

## Physical embodiment

- **The Pi rig is not validated on hardware in this environment.** Port
  compliance, injected camera/PIR/microphone readings, graceful degradation,
  state round-trips, and fusion parity are tested. `picamera2` and `RPi.GPIO`
  paths have not been exercised against a physical Pi here.
- **The hardware extras are Linux-only and optional.** `.[pi]` installs
  `picamera2` and `RPi.GPIO` on Linux; on other platforms the extra is a no-op.
  Importing and constructing the rig without them is supported.

## Voice and interface

- **Text in, optional speech out.** `dialogue/` accepts typed commands. It can
  speak a refusal through `pyttsx3` when `.[voice]` is installed and a speaker
  is available; `NullSpeaker` reports `spoken=False`.
- **No microphone, wake word, speech recognition, or UI.** The browser replay
  engine is logic only; there is no HTML or CSS page.

## Refusal protocol

- **No override token, withdrawal detection, or repair-debt accounting.**
  `YIELDED`, `WITHDRAWN`, and the debt ledger are specified but not
  implemented. The five-part grammar and the four-way decision are.
- **Spatial claims are leases, not a map authority.** A claim is protected by
  the responder's live intention and its invariant. When the lease expires, the
  claim is released; there is no global occupancy arbitration between peers.

## Tooling

- **`.[c-ext]` installs no compiler.** The native fusion backend is built with
  `python -m sensorium.build_fast_fusion` and needs a C compiler on the host.
  Without it, `merge_fast()` uses the Python reference and the C parity test is
  skipped rather than silently passing.
- **WASM is a verifier, not an agent.** `site/replay.js` loads the compiled
  merge kernel and renders a refusal record. It does not run drives, arbitration,
  or the protocol.
- **Replay covers recorded sessions and refusal records.** Link transcripts are
  persisted and checked, but there is no end-to-end replay of a whole
  multi-agent conversation from a single file yet.
