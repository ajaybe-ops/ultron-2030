# site — browser replay engine

`replay.js` is the browser-side half of the replay guarantee. It accepts a
`RefusalRecord` (see [docs/70-sensorium.md](../docs/70-sensorium.md)) and
returns the same five-part utterance as `RefusalRecord.utterance()`:

```
STATE · SUBJECT · REASON at tick N · ALTERNATIVE · COUNTER-OFFER
```

There is no HTML or CSS in this phase. The module is the logic a future page
will call from a Replay button:

```js
import { replayRefusal, logRefusal } from "./replay.js";

const result = await replayRefusal(record);
console.log(result.grammar);
console.log(result.backend); // "wasm", "js", or "none"
```

If the record carries `evidence.channels`, they are merged through
`fast_fusion.wasm` before the utterance is rendered. The merged cell is
returned as `result.merged`; the grammar stays identical to the Python one.
`fast_fusion.wasm` is built from `sensorium/fast_fusion.c`; see
[wasm/README.md](../wasm/README.md). If the WASM file is missing, `replay.js`
falls back to an identical pure-JavaScript merge so a fresh checkout still
works.

Run the tests with Node 20 or newer:

```bash
node --test
```
