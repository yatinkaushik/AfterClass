import re

BLOCKED_PATTERNS = [
    r"\bkill\s+yourself\b",
    r"\bkys\b",
    r"\bsend\s+nudes\b",
    r"\bblackmail\b",
    r"\bextort\b",
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in BLOCKED_PATTERNS]


def check_text_safety(text: str) -> tuple[bool, str | None]:
    """Local safety guardrail for messages, bios, and activity posts."""
    if not text:
        return True, None
    for pat in _COMPILED:
        if pat.search(text):
            return False, "Content violates AfterClass campus safety guidelines."
    return True, None
