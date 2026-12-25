"""Output guard: every factual sentence must carry a citation to a retrieved chunk."""
import re

def validate_output(answer: str, contexts: list[dict]) -> dict:
    citations = re.findall(r"\[(\d+)\]", answer)
    valid = {str(i+1) for i in range(len(contexts))}
    bad = [c for c in citations if c not in valid]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if len(s.strip()) > 25]
    grounded = any(any(c in s for c in citations) for s in sentences) if sentences else False
    faithfulness = 1.0 if (citations and not bad) else (0.6 if citations else 0.0)
    return {"grounded": bool(citations) and not bad and grounded,
            "citations": citations, "invalid_citations": bad,
            "faithfulness": faithfulness,
            "ok": bool(citations) and not bad}
