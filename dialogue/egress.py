"""Egress: a refusal record out, an utterance spoken.

The utterance itself is owned by `RefusalRecord.utterance()`; this module does
not rewrite it, soften it, or add adjectives. Egress renders that text and hands
it to a speaker. The speaker is injectable so tests can mock text-to-speech and
so a headless run can use the null speaker without pretending it spoke.

`pyttsx3` is optional. If it is not installed, `Pyttsx3Speaker` is simply not
available; the rest of the layer still works.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from negotiation.state import RefusalRecord

try:  # pragma: no cover - depends on the host
    import pyttsx3 as _pyttsx3
except ImportError:  # pragma: no cover - the normal laptop path
    _pyttsx3 = None

__all__ = [
    "Egress",
    "NullSpeaker",
    "Pyttsx3Speaker",
    "RecordingSpeaker",
    "Speech",
    "Speaker",
    "tts_available",
]


@runtime_checkable
class Speaker(Protocol):
    """Anything that can say one line out loud."""

    def speak(self, text: str) -> None:
        ...


class NullSpeaker:
    """A sink that records nothing and claims nothing."""

    def speak(self, text: str) -> None:  # noqa: ARG002 - deliberate no-op
        return None


class RecordingSpeaker:
    """A deterministic speaker used by tests and by dry runs."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def speak(self, text: str) -> None:
        self.lines.append(text)


class Pyttsx3Speaker:
    """Real text-to-speech when `pyttsx3` is installed."""

    def __init__(self) -> None:
        if _pyttsx3 is None:  # pragma: no cover - guarded by available()
            raise RuntimeError("pyttsx3 is not installed")
        self._engine = _pyttsx3.init()

    def speak(self, text: str) -> None:  # pragma: no cover - needs audio
        self._engine.say(text)
        self._engine.runAndWait()


def tts_available() -> bool:
    """Whether a real TTS engine can be constructed on this host."""
    return _pyttsx3 is not None


@dataclass(frozen=True, slots=True)
class Speech:
    """One attempt to say one thing, including whether it was actually said."""

    text: str
    backend: str
    spoken: bool
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "text": self.text,
            "backend": self.backend,
            "spoken": bool(self.spoken),
            "error": self.error,
        }


class Egress:
    """Render refusal records and speak them through an injected speaker."""

    def __init__(self, speaker: Speaker | None = None) -> None:
        self.speaker: Speaker = speaker if speaker is not None else NullSpeaker()

    @property
    def backend(self) -> str:
        return type(self.speaker).__name__

    def render(self, record: RefusalRecord) -> str:
        """The canonical five-part utterance, unchanged."""
        return record.utterance()

    def speak_text(self, text: str) -> Speech:
        """Say arbitrary text, reporting failure instead of raising."""
        try:
            self.speaker.speak(text)
        except Exception as exc:  # pragma: no cover - speaker specific
            return Speech(
                text=text,
                backend=self.backend,
                spoken=False,
                error=f"{type(exc).__name__}: {exc}",
            )
        spoken = not isinstance(self.speaker, NullSpeaker)
        return Speech(text=text, backend=self.backend, spoken=spoken)

    def speak(self, record: RefusalRecord) -> Speech:
        return self.speak_text(self.render(record))
