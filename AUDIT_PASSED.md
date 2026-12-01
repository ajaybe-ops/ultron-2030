# AUDIT PASSED - ULTRON-2030 v1.0.0

This document certifies that the public `v1.0.0` release of ULTRON-2030 has
been audited end to end against its own release claims. Every check below was
executed against the live repository, the public remote, and the GitHub
Actions pipeline. No check was inferred, simulated, or skipped.

**Verdict: PASS.** The tag is correct, remote `main` contains it, CI is green
on the audited commit, the native C kernel builds from source on a clean
toolchain, and all Python, C, and browser tests pass.

## Audited state

| Item | Value |
|---|---|
| Release tag | `v1.0.0` (annotated object `9cf557a9166a38958d338464387e8b8b8b18057f`) |
| Tag target | `3b09458ec1eb654372280c616eca5742251329b7` |
| Audited `main` commit | `7d7ddd0c4385b45bc6acbc07446502a05e38a71f` |
| Local `main` vs `origin/main` | identical: ahead 0, behind 0 |
| Tag target reachable from `origin/main` | yes |
| CI run | https://github.com/ajaybe-ops/ultron-2030/actions/runs/46613356857 |
| CI result | `success`, 9 of 9 jobs green |
| Test count | 204 passed |
| Native backend | `c` (freshly compiled local library) |

## 1. Tag integrity and sync

```text
tag object:  9cf557a9166a38958d338464387e8b8b8b18057f
type:        annotated tag
tag target:  3b09458ec1eb654372280c616eca5742251329b7
tag message: ULTRON-2030 v1.0.0: Embodied Agent Protocol

local HEAD:  7d7ddd0c4385b45bc6acbc07446502a05e38a71f
origin/main: 7d7ddd0c4385b45bc6acbc07446502a05e38a71f
divergence:  ahead 0, behind 0

3b09458 is an ancestor of origin/main: yes
remote refs/tags/v1.0.0: 9cf557a9166a38958d338464387e8b8b8b18057f
```

The remote tag object is unchanged from the original release. The release
commit was never rewritten or re-tagged; later work reached `main` through
merge commits so the tag target stayed byte-identical.

History note: the branch is merge-based, not strictly linear (`git rev-list
--count --merges HEAD` returns 3). This is intentional. The merge policy was
chosen specifically to preserve the existing `v1.0.0` tag target, and the
audit verified ancestry rather than a linear shape.

## 2. Test suite

```text
python -m pytest -q
204 passed in 31.35s

python -m compileall -q .
clean
```

The suite count is 204 rather than the 202 named in the original checklist
because remote `main` added two homeostatic-urgency tests before the release
was merged; no tests were removed or skipped.

## 3. Native C build and language parity

The C library was compiled from `sensorium/fast_fusion.c` during this audit
with a compiler and toolchain not previously available to the repository:

```text
gcc.exe (MinGW-W64 x86_64-ucrt-posix-seh, built by Brecht Sanders, r3) 16.2.0

python -m sensorium.build_fast_fusion
+ gcc -O3 -ffp-contract=off -fPIC -shared -o sensorium/_fast_fusion.dll sensorium/fast_fusion.c
built sensorium/_fast_fusion.dll
```

The resulting artifact is a new binary, not the previously checked-in one:

```text
sensorium/_fast_fusion.dll  45,347 bytes  built during this audit
```

The freshly built library loads and is selected as the active backend:

```text
backend: c
library: ...\sensorium\_fast_fusion.dll

python -m pytest -q tests/test_fast_fusion.py tests/test_c_parity.py
22 passed
```

C/Python parity is proven by `tests/test_fast_fusion.py` and
`tests/test_c_parity.py`. WASM/JavaScript parity is proven separately by
`site/replay.test.mjs`. `lab/multi_parity.py` proves a third thing: that a
remote peer's decision is byte-identical to the responder's own local
`decide()` and that the responder's state is unchanged. All three claims are
true; they are not the same claim, and this audit does not conflate them.

## 4. WASM and browser replay

Local, against the checked-in WebAssembly artifact:

```text
node --test site/replay.test.mjs
tests 6
pass 6
fail 0
```

WebAssembly is compiled from the same C source by CI, where Emscripten is
available. The `WASM replay engine` and `C extension and WASM parity` jobs both
succeeded on the audited commit, which is the authoritative proof that the
WASM build works from source. No local Emscripten installation is required or
claimed.

## 5. Documentation honesty

- `docs/LIMITATIONS.md` exists and is linked from `README.md` in five places,
  including the architecture table and the explicit limitations section.
- It accurately states the release gaps: in-process-only transport, no
  authentication or encryption, digest checks that are integrity rather than
  signatures, one peer per link, no distributed clock, no durable reconnect,
  and no physical Pi validation.
- `README.md` describes the released architecture accurately: Python owns the
  agent and protocol, C owns the inverse-variance fusion kernel, WebAssembly is
  the browser verification path, and the multi-agent link is in-process.
- `RELEASE_v1.0.0.md` and `MANIFESTO.md` were cross-checked against the code
  and the test suite. No claim in the release documents contradicts the
  repository state.

## 6. CI pipeline

`.github/workflows/ci.yml` at the audited commit:

- triggers on every `push` and on pull requests to `main`;
- builds the native fusion library with `python -m sensorium.build_fast_fusion`
  before running tests on Ubuntu, Windows, and macOS across Python 3.11/3.12;
- builds `fast_fusion.wasm` from the C source with Emscripten;
- runs `tests/test_fast_fusion.py` and `tests/test_c_parity.py`;
- runs the browser replay tests via `node --test site/replay.test.mjs`;
- includes a lint job.

The audited run is green across all nine jobs:

```text
WASM replay engine                      success
C extension and WASM parity             success
test (ubuntu-latest, 3.11)              success
test (ubuntu-latest, 3.12)              success
test (windows-latest, 3.11)             success
test (windows-latest, 3.12)             success
test (macos-latest, 3.11)               success
test (macos-latest, 3.12)               success
lint (ubuntu-latest, 3.11)              success
```

This document and the Mermaid diagram fix were published after the audit in
`8a2f375`; that commit is also green, in run 46619270215. The audited commit
`7d7ddd0` remains an ancestor, and the tag target still precedes both.

## Reproduction

```powershell
git fetch origin --tags
git rev-parse HEAD
git rev-list -n 1 v1.0.0
git merge-base --is-ancestor 3b09458 origin/main

python -m sensorium.build_fast_fusion
python -m pytest -q
python -m pytest -q tests/test_fast_fusion.py tests/test_c_parity.py
node --test site/replay.test.mjs

gh run view 46613356857 --repo ajaybe-ops/ultron-2030
```

## Sign-off

ULTRON-2030 `v1.0.0` is verified as released: tagged correctly, synced to the
public remote, green in CI, buildable from source, and passing 204 Python
tests, 22 C/Python parity tests, and 6 WASM/JavaScript tests. The documented
limitations match the implementation. The release may be shared publicly as
audited.

Audit date: 2026-12-01
Audited commit: `7d7ddd0c4385b45bc6acbc07446502a05e38a71f`
