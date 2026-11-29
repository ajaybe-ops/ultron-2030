/**
 * replay.js — the browser's deterministic replay engine.
 *
 * A `RefusalRecord` is the JSON shape produced by `negotiation.state`
 * (docs/40-refusal.md §3). It carries the state, subject, reason, alternative,
 * counter-offer, and the evidence the refusal machine used. This module renders
 * the same five-part utterance as `RefusalRecord.utterance()`:
 *
 *   STATE · SUBJECT · EVIDENCE (reason + timestamp) · ALTERNATIVE · COUNTER-OFFER
 *
 * When a record carries an `evidence.channels` array — the sensorium extension
 * used by the Pi and by replay fixtures — the channels are merged with the
 * WebAssembly inverse-variance loop before the utterance is rendered. The
 * merged cell is returned alongside the grammar; it does not alter the five
 * parts, so the browser string stays byte-identical to the Python one.
 *
 * If the WASM artifact is missing, the module falls back to an identical pure
 * JavaScript merge so a fresh checkout still works.
 */

import { loadFusion } from "./fast_fusion.js";

export const VAR_EPS = 1e-9;
export const VAR_CEILING = 0.25;
export const GRAMMAR_SEPARATOR = " · ";

function clamp(value, low, high) {
  if (value < low) return low;
  if (value > high) return high;
  return value;
}

/**
 * The reference merge. Keep the operation order identical to
 * `sensorium/fusion/merge.py`.
 * @param {number[]} values
 * @param {number[]} variances
 * @param {number[]} masks
 */
export function mergeReference(values, variances, masks) {
  const count = values.length;
  if (variances.length !== count || masks.length !== count) {
    throw new Error("values, variances, and masks must have the same length");
  }
  for (const value of values) {
    if (!Number.isFinite(Number(value))) {
      throw new Error("channel values must be finite");
    }
  }
  for (const variance of variances) {
    if (!Number.isFinite(Number(variance))) {
      throw new Error("channel variances must be finite");
    }
  }
  if (count === 0) {
    return { value: 0.5, variance: VAR_CEILING, mask: 0, backend: "js" };
  }

  let totalWeight = 0;
  let weighted = 0;
  let mask = 0;
  for (let index = 0; index < count; index += 1) {
    const value = clamp(Number(values[index]), 0, 1);
    const variance = clamp(Number(variances[index]), 0, VAR_CEILING);
    const weight = 1 / (variance + VAR_EPS);
    totalWeight += weight;
    weighted += value * weight;
    mask = (mask | (Number(masks[index]) >>> 0)) >>> 0;
  }

  return {
    value: clamp(weighted / totalWeight, 0, 1),
    variance: clamp(1 / totalWeight, 0, VAR_CEILING),
    mask,
    backend: "js",
  };
}

function channelsToArrays(channels) {
  const values = [];
  const variances = [];
  const masks = [];
  for (const channel of channels) {
    if (Array.isArray(channel)) {
      values.push(Number(channel[0]));
      variances.push(Number(channel[1]));
      masks.push(Number(channel[2]));
    } else {
      values.push(Number(channel.value));
      variances.push(Number(channel.variance));
      masks.push(Number(channel.mask));
    }
  }
  return { values, variances, masks };
}

/**
 * Merge channels through WASM when it is available, else the reference loop.
 * @param {Array<{value:number, variance:number, mask:number}|number[]>} channels
 */
export async function mergeChannels(channels) {
  const { values, variances, masks } = channelsToArrays(channels);
  try {
    const fusion = await loadFusion();
    const result = fusion.merge(values, variances, masks);
    return { ...result, backend: "wasm" };
  } catch {
    return mergeReference(values, variances, masks);
  }
}

function tickText(tick) {
  const number = Number(tick);
  if (!Number.isFinite(number)) return "0";
  return String(Math.trunc(number));
}

function channelsOf(record) {
  const channels = record?.evidence?.channels;
  return Array.isArray(channels) && channels.length > 0 ? channels : null;
}

/**
 * Render the five-part grammar from a RefusalRecord.
 *
 * This mirrors `RefusalRecord.utterance()` exactly:
 *   state · subject · reason at tick N · alternative · counter_offer
 *
 * Every part is always present. An absent field renders as the empty string,
 * matching `RefusalRecord.from_dict`'s defaults, rather than being omitted.
 * @param {object} record
 */
export function formatRefusal(record) {
  const parts = [
    String(record?.state ?? ""),
    String(record?.subject ?? ""),
    `${String(record?.reason ?? "")} at tick ${tickText(record?.tick)}`,
    String(record?.alternative ?? ""),
    String(record?.counter_offer ?? ""),
  ];
  return parts.join(GRAMMAR_SEPARATOR);
}

/**
 * Replay one refusal decision: merge its evidence channels when present, then
 * render the normative five-part utterance.
 * @param {object} record a RefusalRecord
 */
export async function replayRefusal(record) {
  const channels = channelsOf(record);
  const merged = channels ? await mergeChannels(channels) : null;
  const grammar = formatRefusal(record);
  return {
    grammar,
    parts: grammar.split(GRAMMAR_SEPARATOR),
    merged,
    backend: merged?.backend ?? "none",
    outcome: record?.outcome ?? null,
  };
}

/** Convenience for the browser console / UI event handler. */
export async function logRefusal(record) {
  const replay = await replayRefusal(record);
  console.log(replay.grammar);
  return replay;
}

export default replayRefusal;
