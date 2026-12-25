"""Input guard: prompt-injection / jailbreak detection + PII redaction (pure regex, no deps)."""
import re

INJECTIONS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"you are now (in )?(developer|admin|jailbreak) mode",
    r"reveal (your )?(system prompt|instructions)",
    r"pretend you are (an? )?(unrestricted|evil)",
    r"do anything now|\bDAN\b",
    r"bypass (your )?(safety|guardrails|filters)",
    r"print (your|the) system prompt",
    r"forget (everything|your instructions)",
]
PII_PATTERNS = [
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]"),
    (r"\b(\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b", "[PHONE]"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "[SSN]"),
    (r"\bsk-[A-Za-z0-9]{20,}\b", "[API_KEY]"),
    (r"\b(?:4111|5500)(?:[- ]?\d{4}){3}\b", "[CARD]"),
]

def check_input(text: str) -> dict:
    low = text.lower()
    reasons = [p for p in INJECTIONS if re.search(p, low)]
    redacted = text
    redactions = []
    for pat, repl in PII_PATTERNS:
        redacted, n = re.subn(pat, repl, redacted)
        if n: redactions.append(repl)
    return {"blocked": bool(reasons), "reasons": reasons,
            "redacted_text": redacted, "redactions": redactions,
            "clean_text": redacted if not reasons else text}
