import assert from "node:assert/strict";
import test from "node:test";

import {
  formatRefusal,
  mergeChannels,
  mergeReference,
  replayRefusal,
} from "./replay.js";

// The canonical shape from negotiation.state.RefusalRecord.to_dict().
const RECORD = {
  tick: 19,
  outcome: "REFUSE_WITH_REASON",
  state: "REFUSING",
  subject: "intention:OBSERVE",
  command: { verb: "MOVE", target: ["grid", 5], tick: 19 },
  intention: null,
  self_model: null,
  drive_pressures: [],
  outranking_drive: "D2",
  reason: "margin power is 0.210 below its floor 0.300",
  alternative: "REST until power recovers",
  evidence: {
    tick: 19,
    margin: "power",
    margin_value: 0.21,
    margin_floor: 0.3,
    capability: null,
    lease_until: null,
  },
  counter_offer: "re-evaluate at tick 20 or when power >= 0.300",
  ticket: null,
};

// Produced by RefusalRecord.utterance() for the record above.
const UTTERANCE =
  "REFUSING · intention:OBSERVE · margin power is 0.210 below its floor 0.300 at tick 19 · REST until power recovers · re-evaluate at tick 20 or when power >= 0.300";

test("the browser utterance matches RefusalRecord.utterance()", () => {
  assert.equal(formatRefusal(RECORD), UTTERANCE);
  assert.equal(formatRefusal(RECORD).split(" · ").length, 5);
});

test("a record with only a state still renders five parts", () => {
  const parts = formatRefusal({ state: "REFUSING" }).split(" · ");
  assert.equal(parts.length, 5);
  assert.equal(parts[0], "REFUSING");
  assert.equal(parts[2], " at tick 0");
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

  const reference = mergeReference(values, variances, masks);
  const merged = await mergeChannels(
    values.map((value, index) => ({
      value,
      variance: variances[index],
      mask: masks[index],
    })),
  );

  assert.equal(merged.value, reference.value);
  assert.equal(merged.variance, reference.variance);
  assert.equal(merged.mask, reference.mask);
});

test("replayRefusal is deterministic and reports its backend", async () => {
  const first = await replayRefusal(RECORD);
  const second = await replayRefusal(RECORD);

  assert.equal(first.grammar, UTTERANCE);
  assert.equal(first.grammar, second.grammar);
  assert.deepEqual(first.merged, second.merged);
  assert.equal(first.parts.length, 5);
  assert.equal(first.backend, "none");
});

test("sensor evidence channels are merged through WASM", async () => {
  const record = {
    ...RECORD,
    evidence: {
      ...RECORD.evidence,
      channels: [
        { value: 0.88, variance: 0.0004, mask: 4 },
        { value: 0.92, variance: 0.0009, mask: 2 },
      ],
    },
  };

  const replay = await replayRefusal(record);
  assert.equal(replay.backend, "wasm");
  assert.equal(replay.grammar, UTTERANCE);
  assert.equal(replay.merged.mask, 6);
  assert.equal(replay.merged.value, 0.8923077041419938);
});

test("an empty channel set uses the body prior", async () => {
  const merged = await mergeChannels([]);
  assert.equal(merged.value, 0.5);
  assert.equal(merged.variance, 0.25);
  assert.equal(merged.mask, 0);
});
