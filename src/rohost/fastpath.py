"""Instant local replies for trivial small talk.

A "hello" should not wait on a full Copilot run. Greetings, thanks and
goodbyes are answered locally in Rohost's own voice; anything with actual
content returns None and goes to Copilot as usual.
"""
from __future__ import annotations

import re

_GREETINGS = {
    "hello", "hi", "hey", "hola", "namaste", "namaskar", "yo", "hii",
    "heyy", "hello there", "hi there", "hey there", "hello rohost",
    "hi rohost", "hey rohost", "good morning", "good afternoon",
    "good evening", "morning", "evening",
}
_HOW_ARE_YOU = {
    "how are you", "how are you doing", "how is it going",
    "hows it going", "whats up", "what is up", "sup",
}
_THANKS = {
    "thanks", "thank you", "thankyou", "thanks a lot", "thank you so much",
    "great thanks", "perfect thanks", "awesome thanks",
}
_BYES = {
    "bye", "goodbye", "good bye", "see you", "see you later", "good night",
    "gn", "bye rohost",
}
_ACKS = {"ok", "okay", "cool", "great", "nice", "perfect", "awesome", "done"}


def _normalise(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("'", "")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def quick_reply(text: str) -> str | None:
    """Return an instant reply for trivial small talk, else None."""
    msg = _normalise(text)
    if not msg or len(msg) > 40:
        return None
    if msg in _GREETINGS:
        return ("Hello! I'm Rohost, running right here on your machine. "
                "What can I do for you?")
    if msg in _HOW_ARE_YOU:
        return ("All good and ready to work. What would you like me to "
                "take care of?")
    if msg in _THANKS:
        return "You're welcome. Anything else you'd like me to handle?"
    if msg in _BYES:
        return ("Bye for now. I'll keep an eye on your goals and "
                "schedules in the background.")
    if msg in _ACKS:
        return "Got it. Tell me what you'd like to do next."
    return None
