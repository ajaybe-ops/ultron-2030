"""Dialogue: strict ingress, canonical egress, and the turn that joins them."""

from dialogue.conversation import INGRESS_HELP, Conversation, Turn
from dialogue.egress import (
    Egress,
    NullSpeaker,
    Pyttsx3Speaker,
    RecordingSpeaker,
    Speech,
    Speaker,
    tts_available,
)
from dialogue.ingress import Ingress, IngressError, parse_command

__all__ = [
    "Conversation",
    "Egress",
    "INGRESS_HELP",
    "Ingress",
    "IngressError",
    "NullSpeaker",
    "Pyttsx3Speaker",
    "RecordingSpeaker",
    "Speech",
    "Speaker",
    "Turn",
    "parse_command",
    "tts_available",
]
