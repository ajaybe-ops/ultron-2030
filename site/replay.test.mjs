import assert from "node:assert/strict";
import test from "node:test";

import {
  formatRefusal,
  fuseChannels,
  fuseReference,
  replayRefusal,
} from "./replay.js";

const RECORD = {
  state: "REFUSING",
  invariant: { name: "sensor_liveness", floor: 0.9 },
  evidence: {
    channels: [
      { value: 0.88, variance: 0.0004, mask: 4 },
      { value: 0.92, variance: 0.0009, mask: 2 },
    ],
    t_mono: 19.5,
    t_wall: 1700000019.5,
  },
  alternative: { verb: "OBSERVE", target: ["grid", 5] },
  counter_offer: { kind: "time", at_tick: 35 },
};

test("the refusal grammar always has exactly five parts", () => {
  const grammar = formatRefusal(RECORD, {
    value: 0.8923077041419938,
    variance: 0.0002769236508874602,
    mask: 6,
  });
  const parts = grammar.split(" · ");
  assert.equal(parts.length, 5);
  assert.deepEqual(parts, [
    "REFUSING",
    "sensor_liveness >= 0.9",
    "value=0.892308 var=0.000277 t=19.5 wall=1700000019.5",
    "OBSERVE grid:5",
    "time tick=35",
  ]);
});

test("a minimal record still renders five parts", () => {
  const parts = formatRefusal({}).split(" · ");
  assert.equal(parts.length, 5);
  assert.equal(parts[0], "REFUSING");
  assert.equal(parts[1], "UNMODELABLE");
});

test("WASM and the JavaScript reference agree on a deterministic sweep", async () => {
  const values = [];
  const variances = [];
  const masks = [];
  for (let index = 0; index < 97; index += 1) {
    values.push(((index * 37) % 101) / 100);
    variances.push(((index * 53) % 251) / 1000);
    masks.push((index * 7) & 0xff);
  }

  const reference = fuseReference(values, variances, masks);
  const fused = await fuseChannels(
    values.map((value, index) => ({
      value,
      variance: variances[index],
      mask: masks[index],
    })),
  );

  assert.equal(fused.value, reference.value);
  assert.equal(fused.variance, reference.variance);
  assert.equal(fused.mask, reference.mask);
});

test("replayRefusal is deterministic and reports its backend", async () => {
  const first = await replayRefusal(RECORD);
  const second = await replayRefusal(RECORD);

  assert.equal(first.grammar, second.grammar);
  assert.deepEqual(first.fused, second.fused);
  assert.equal(first.parts.length, 5);
  assert.equal(first.backend, "wasm");
});

test("an empty channel set uses the body prior", async () => {
  const fused = await fuseChannels([]);
  assert.equal(fused.value, 0.5);
  assert.equal(fused.variance, 0.25);
  assert.equal(fused.mask, 0);
});
