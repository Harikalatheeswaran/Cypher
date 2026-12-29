"""How hard is a password to guess, and what would make it harder?

The scoring is zxcvbn's: it looks for words, names, dates, keyboard runs and common substitutions, so
"P@ssw0rd123!" is recognised as weak although it ticks every "upper case, digit, symbol" box.
"""
from __future__ import annotations

import re
import secrets
from typing import Any

from zxcvbn import zxcvbn

MIN_LENGTH = 8
WEAK_BELOW = 3  # whoever has the encrypted file can guess offline, so "Fair" is not good enough
LABELS = ("Very weak", "Weak", "Fair", "Strong", "Very strong")
_ZXCVBN_MAX = 72  # longer input makes zxcvbn slow, and is strong either way

# Without 0/O, 1/l/I and similar pairs that are misread from paper.
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_GROUPS, _GROUP_LENGTH = 4, 5


def assess(password: str, name: str = "") -> dict[str, Any]:
    """``name`` is the file or folder being encrypted: a password made from it is easy to guess."""
    if not password:
        return {"score": 0, "label": "", "guess_time": "", "advice": [], "long_enough": False, "weak": True}
    hints = [word for word in re.split(r"[\W_]+", name) if len(word) > 2]
    result = zxcvbn(password[:_ZXCVBN_MAX], user_inputs=[*hints, "cypher"])
    long_enough = len(password) >= MIN_LENGTH
    score = result["score"] if long_enough else min(result["score"], 1)

    advice = []
    if not long_enough:
        missing = MIN_LENGTH - len(password)
        advice.append(f"Add at least {missing} more character{'s' if missing > 1 else ''}.")
    if score < 3:
        feedback = result["feedback"]
        advice += [text for text in (feedback["warning"], *feedback["suggestions"]) if text]
    if password != password.strip():
        advice.append("It starts or ends with a space. You will need to type that space again.")
    return {
        "score": score,
        "label": LABELS[score],
        "guess_time": str(result["crack_times_display"]["offline_slow_hashing_1e4_per_second"]),
        "advice": advice[:3],
        "long_enough": long_enough,
        "weak": score < WEAK_BELOW,
    }


def generate() -> str:
    """Four groups of five random characters, about 115 bits."""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(_GROUP_LENGTH)) for _ in range(_GROUPS))
