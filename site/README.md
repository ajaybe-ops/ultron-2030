# site — browser replay engine

`replay.js` is the browser-side half of the replay guarantee. It accepts a
`RefusalRecord` (see [docs/60-sensorium.md](../docs/60-sensorium.md)), fuses the
record's evidence channels through `fast_fusion.wasm`, and returns the five-part
utterance:

```
STATE · INVARIANT or CAPABILITY · EVIDENCE · ALTERNATIVE · COUNTER-OFFER
```

There is no HTML or CSS in this phase. The module is the logic a future page
will call from a Replay button:

```js
import { replayRefusal, logRefusal } from "./replay.js";

const result = await replayRefusal(record);
console.log(result.grammar);
console.log(result.backend); // "wasm" or "js"
```

`fast_fusion.wasm` is built from `sensorium/fast_fusion.c`; see
[wasm/README.md](../wasm/README.md). If the WASM file is missing, `replay.js`
falls back to an identical pure-JavaScript loop so a fresh checkout still
works.

Run the tests with Node 20 or newer:

```bash
node --test
```
