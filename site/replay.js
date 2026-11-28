/**
 * replay.js — the browser's deterministic replay engine.
 *
 * A `RefusalRecord` is the JSON shape produced by the refusal protocol
 * (docs/40-refusal.md). It carries the channels the body used as evidence.
 * This module fuses those channels with the WASM sensorium, then renders the
 * normative five-part utterance:
 *
 *   STATE · INVARIANT or CAPABILITY · EVIDENCE · ALTERNATIVE · COUNTER-OFFER
 *
 * The arithmetic is the same inverse-variance merge as `sensorium/fusion.py`.
 * If the WASM artifact is missing, the module falls back to an identical pure
 * JavaScript loop so the replay button still works in a fresh checkout.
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
 * The reference loop. Keep the operation order identical to fusion.py.
 * @param {number[]} values
 * @param {number[]} variances
 * @param {number[]} masks
 */
export function fuseReference(values, variances, masks) {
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
 * Fuse channels through WASM when it is available, else the reference loop.
 * @param {Array<{value:number, variance:number, mask:number}|number[]>} channels
 */
export async function fuseChannels(channels) {
  const { values, variances, masks } = channelsToArrays(channels);
  try {
    const fusion = await loadFusion();
    const result = fusion.fuse(values, variances, masks);
    return { ...result, backend: "wasm" };
  } catch {
    return fuseReference(values, variances, masks);
  }
}

function formatNumber(value) {
  if (!Number.isFinite(value)) return "NaN";
  const fixed = Number(value).toFixed(6);
  return fixed.replace(/\.?0+$/, "") || "0";
}

function targetText(target) {
  if (target === null || target === undefined) return "-";
  if (Array.isArray(target)) return `${target[0]}:${target[1]}`;
  if (typeof target === "object") {
    return `${target.frame ?? "?"}:${target.slot ?? "?"}`;
  }
  return String(target);
}

function actionText(action) {
  if (action === null || action === undefined) return "REST";
  if (typeof action === "string") return action;
  const verb = action.verb ?? "REST";
  return action.target === null || action.target === undefined
    ? String(verb)
    : `${verb} ${targetText(action.target)}`;
}

function counterText(counter) {
  if (counter === null || counter === undefined) return "none";
  if (typeof counter === "string") return counter;
  const parts = [];
  if (counter.kind !== undefined) parts.push(String(counter.kind));
  if (counter.at_tick !== undefined) parts.push(`tick=${formatNumber(counter.at_tick)}`);
  if (counter.at_t_wall !== undefined) {
    parts.push(`wall=${formatNumber(counter.at_t_wall)}`);
  }
  if (counter.condition !== undefined) parts.push(String(counter.condition));
  return parts.length ? parts.join(" ") : "none";
}

function invariantText(record) {
  if (record.invariant && record.invariant.name) {
    const floor = record.invariant.floor;
    return floor === undefined
      ? String(record.invariant.name)
      : `${record.invariant.name} >= ${formatNumber(floor)}`;
  }
  if (record.capability) return `capability ${record.capability}`;
  return "UNMODELABLE";
}

function evidenceText(record, fused) {
  const evidence = record.evidence ?? {};
  const value = fused ? fused.value : evidence.value;
  const variance = fused ? fused.variance : evidence.variance;
  const bits = [];
  if (value !== undefined) bits.push(`value=${formatNumber(value)}`);
  if (variance !== undefined) bits.push(`var=${formatNumber(variance)}`);
  if (evidence.t_mono !== undefined) bits.push(`t=${formatNumber(evidence.t_mono)}`);
  if (evidence.t_wall !== undefined) bits.push(`wall=${formatNumber(evidence.t_wall)}`);
  if (evidence.signature !== undefined) bits.push(`signature=${evidence.signature}`);
  return bits.length ? bits.join(" ") : "no evidence";
}

/**
 * Render the five-part grammar. Every part is always present; omission is a bug.
 * @param {object} record
 * @param {{value:number, variance:number, mask:number}|null} fused
 */
export function formatRefusal(record, fused = null) {
  const parts = [
    String(record.state ?? "REFUSING"),
    invariantText(record),
    evidenceText(record, fused),
    actionText(record.alternative),
    counterText(record.counter_offer),
  ];
  return parts.join(GRAMMAR_SEPARATOR);
}

/**
 * Replay one refusal decision: fuse its evidence, then render the grammar.
 * @param {object} record a RefusalRecord
 */
export async function replayRefusal(record) {
  const channels = record?.evidence?.channels ?? [];
  const fused = channels.length ? await fuseChannels(channels) : null;
  const grammar = formatRefusal(record, fused);
  return {
    grammar,
    fused,
    backend: fused?.backend ?? "none",
    parts: grammar.split(GRAMMAR_SEPARATOR),
  };
}

/** Convenience for the browser console / UI event handler. */
export async function logRefusal(record) {
  const replay = await replayRefusal(record);
  console.log(replay.grammar);
  return replay;
}

export default replayRefusal;
