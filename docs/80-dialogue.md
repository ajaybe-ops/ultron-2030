# 80 — Dialogue: ingress, egress, and the turn

Normative for the dialogue layer. Dialogue is deliberately thin: it is the door
between text and the refusal machine, not a second place where decisions are
made. If this document and the implementation disagree, the implementation is
wrong.

## 1. Shape of a turn

A turn has four moves, in this order:

1. **Log what was heard.** An inbound `kind="dialogue"` record is appended
   before parsing, so a crash mid-parse cannot lose the words.
2. **Parse.** `dialogue.ingress.parse_command` maps the text to a `Command`.
3. **Decide.** `negotiation.machine.RefusalMachine.receive` evaluates the
   command against the live intention and appends its own `kind="refusal"`
   record.
4. **Speak and log.** `dialogue.egress` renders the record's utterance, and an
   outbound `kind="dialogue"` record carries both the text and the decision it
   came from.

The outbound record duplicates the decision on purpose. The spoken sentence and
the decision cannot drift apart if they are written in the same append.

A parse failure is still a turn, but it is not a refusal: the agent did not
understand the request, which is a different fact from declining it. The
inbound record stays, the outbound record has `decision: null` and rule
`dialogue.parse_error`, and no refusal record is written.

## 2. Ingress grammar

The grammar is strict and small. It does not infer intent from adjectives,
urgency, or politeness, and it does not guess when a token is missing.

| Text | Command |
|---|---|
| `move DX DY` | `MOVE` with integer `dx`, `dy` |
| `observe SLOT` | `OBSERVE` with integer `slot` |
| `look at SLOT` | `OBSERVE` with integer `slot` |
| `listen` | `LISTEN` |
| `rest` | `REST` |

Matching is case-insensitive; trailing punctuation (`, . ; : ! ?`) is stripped
and not interpreted. Everything else raises `IngressError`: unknown verbs,
wrong arity, non-integer parameters, empty input, and non-string input.

`Ingress` exists so a body-specific vocabulary can replace the grammar without
touching callers. The default grammar is the only one this build claims.

## 3. Egress contract

`Egress.render(record)` returns `record.utterance()` unchanged. It does not
soften, shorten, or decorate the five-part grammar.

A speaker is any object with `speak(text)`. The default `NullSpeaker` records
nothing and reports `spoken=False`, so a headless run never pretends it spoke.
`RecordingSpeaker` is the deterministic test double. `Pyttsx3Speaker` is used
only when `pyttsx3` is installed; `tts_available()` reports whether it is.

`Egress.speak_text` returns a `Speech` and never raises on a speaker failure:

```python
Speech(text="...", backend="RecordingSpeaker", spoken=True, error=None)
```

A failed speaker yields `spoken=False` and `error="TypeName: message"`. The turn
is still logged and still returns the text; losing the log because the sound
card failed would be the wrong failure.

## 4. Records

Both directions are `kind="dialogue"`. Inbound payload:

```json
{
  "direction": "in",
  "text": "move 1 0",
  "command": { "verb": "MOVE", "params": { "dx": 1, "dy": 0 }, "tick": 5 },
  "error": null
}
```

The first inbound record has `command: null` and rule `dialogue.in`. Once
parsing succeeds, a second inbound record with rule `dialogue.in.parsed` carries
the command and `replaces: <seq>` pointing at the first. Rewriting is not allowed
in an append-only log, so the parsed form is a second record.

Outbound payload:

```json
{
  "direction": "out",
  "text": "REFUSING · invariant:power · ... · REST until power recovers · ...",
  "spoken": true,
  "speaker": "RecordingSpeaker",
  "error": null,
  "decision": { "...": "RefusalRecord.to_dict()" }
}
```

The rule is `dialogue.out.<state.lower()>`. For a parse failure it is
`dialogue.parse_error` and `decision` is `null`.

## 5. Tests

`tests/test_dialogue.py` covers the grammar and its rejections, the egress
contract including a failing speaker, the accepted and refused turns, the
parse-error turn, and a reopen of the substrate that must read back
byte-identical dialogue records.
