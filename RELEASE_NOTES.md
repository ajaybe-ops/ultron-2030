# ULTRON-2030 v1.0.0 — Embodied Agent Protocol

This is not an assistant. It is an agent with boundaries, a self-model, and a byte-identical replay log.

ULTRON-2030 v1.0.0 closes the loop between a single embodied agent and a peer:
two instances connect over ULTRA-LINK-1, exchange commands and decisions, and
refuse each other with the same five-part grammar the local loop uses. A remote
command is evaluated against the responder's own margins, intention, and
self-model; no frame can write those fields. A floor breach is answered with
`REST`, a live lease with the same command at its expiry, and repetition with
`CONTESTED`. The multi-agent parity harness proves that every remote decision is
byte-identical to the responder's local decision and that the responder's state
is unchanged across the exchange.

The release keeps the three-runtime split honest: Python owns the agent and the
protocol, C owns the inverse-variance fusion kernel, and WebAssembly is the
verification path that renders the same refusal grammar in the browser. The Pi
rig, the dialogue layer, the self-model, the refusal machine, and SUBSTRATE-1
are all in the same release, and the limitations are written down rather than
implied away.

## Included

- Multi-agent protocol (`protocol/agent_link.py`) with command validation,
  digest-checked frames, per-sender sequence rejection, and structured
  counter-offers.
- Multi-agent parity harness (`lab/multi_parity.py`) and ten protocol tests.
- Native C fusion, WASM build, and browser replay verification.
- GridWorld and Raspberry Pi rig embodiments with fusion parity.
- Dialogue ingress/egress, refusal records, and optional speech output.
- Byte-identical session and refusal replay.

## Verification

```bash
python -m pytest -q
python -m compileall -q .
python -m sensorium.build_fast_fusion
bash wasm/build.sh
node --test site
```

Known limitations, including the in-process transport and the lack of
authentication, are in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
