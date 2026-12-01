"""Ingress: text in, structured command out.

The refusal machine never reads prose. It receives a `Command` with a verb, a
parameter map, a cost, and a tick. This module is the narrow, deterministic
door between the two: it recognises a small command grammar and refuses
everything else.

The grammar is intentionally strict. It does not infer intent from adjectives,
urgency, or politeness, and it does not guess when a token is missing. A
sentence the agent cannot parse is an error the dialogue layer reports, not a
command it pretends to understand.
"""

from __future__ import annotations

import re
from typing import Mapping

from negotiation.state import Command

__all__ = ["Ingress", "IngressError", "parse_command"]

#: Punctuation is stripped, not interpreted.
_PUNCTUATION = re.compile(r"[,.;:!?]+")


class IngressError(ValueError):
    """The text is not a command in the supported grammar."""


def _tokens(text: str) -> list[str]:
    cleaned = _PUNCTUATION.sub(" ", text.strip().lower())
    return [token for token in cleaned.split() if token]


def _integer(token: str, *, what: str) -> int:
    try:
        return int(token)
    except ValueError as exc:
        raise IngressError(f"{what} must be an integer, got {token!r}") from exc


def parse_command(text: str, tick: int = 0) -> Command:
    """Parse one command. Raises `IngressError` for anything else.

    Supported forms::

        move DX DY
        observe SLOT
        look at SLOT
        listen
        rest
    """
    if not isinstance(text, str):
        raise IngressError("command text must be a string")
    tokens = _tokens(text)
    if not tokens:
        raise IngressError("empty command")

    verb = tokens[0]
    if verb == "move":
        if len(tokens) != 3:
            raise IngressError("move requires exactly two integers: move DX DY")
        return Command(
            "MOVE",
            params={
                "dx": _integer(tokens[1], what="dx"),
                "dy": _integer(tokens[2], what="dy"),
            },
            tick=tick,
        )

    if verb == "observe":
        if len(tokens) != 2:
            raise IngressError("observe requires exactly one slot: observe SLOT")
        slot = _integer(tokens[1], what="slot")
        return Command("OBSERVE", params={"slot": slot}, tick=tick)

    if verb == "look":
        if len(tokens) != 3 or tokens[1] != "at":
            raise IngressError("look requires the form: look at SLOT")
        slot = _integer(tokens[2], what="slot")
        return Command("OBSERVE", params={"slot": slot}, tick=tick)

    if verb == "listen":
        if len(tokens) != 1:
            raise IngressError("listen takes no parameters")
        return Command("LISTEN", tick=tick)

    if verb == "rest":
        if len(tokens) != 1:
            raise IngressError("rest takes no parameters")
        return Command("REST", tick=tick)

    raise IngressError(
        f"unsupported command {verb!r}; supported verbs: move, observe, look, "
        "listen, rest"
    )


class Ingress:
    """A small wrapper so the grammar can be replaced without touching callers."""

    def __init__(self, grammar: Mapping[str, object] | None = None) -> None:
        # `grammar` is reserved for a future body-specific vocabulary. The
        # default is deliberately the only grammar this build claims.
        self.grammar = dict(grammar or {})

    def parse(self, text: str, tick: int = 0) -> Command:
        return parse_command(text, tick=tick)
