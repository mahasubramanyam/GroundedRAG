"""LLM-as-a-Judge style evaluation (offline heuristic judge; swap in a real judge LLM in prod).
Scores Faithfulness, Answer Relevance, Context Recall per golden item. Exit 1 if any gate fails."""
import json, sys
from pathlib import Path
from retrieval.retriever import Retriever
from api.main import _mock_answer
from guardrails.output_guard import validate_output

def run(path="evals/golden_dataset.json"):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    r = Retriever()
    rows = []
    for item in data:
        ctxs = r.search(item["question"], top_k=4)
        ans = _mock_answer(item["question"], ctxs)
        v = validate_output(ans, ctxs)
        recall = 1.0 if ctxs and ctxs[0]["source"] == item["expected_source"] else (0.5 if any(c["source"]==item["expected_source"] for c in ctxs) else 0.0)
        relevance = sum(1 for k in item["expected_keywords"] if k.lower() in (ans+" ".join(c["text"] for c in ctxs)).lower()) / max(1, len(item["expected_keywords"]))
        rows.append({"question": item["question"], "faithfulness": v["faithfulness"],
                     "answer_relevance": round(relevance, 3), "context_recall": recall,
                     "top_source": ctxs[0]["source"] if ctxs else None})
    agg = {k: round(sum(r[k] for r in rows)/len(rows), 3) if rows else 0 for k in ("faithfulness","answer_relevance","context_recall")}
    print(json.dumps({"aggregate": agg, "rows": rows}, indent=2))
    gates = {"faithfulness": 0.8, "answer_relevance": 0.5, "context_recall": 0.5}
    failed = [k for k, g in gates.items() if agg[k] < g]
    if failed:
        print(f"EVAL GATE FAILED: {failed} below {gates}", file=sys.stderr); sys.exit(1)
    print("EVAL GATE PASSED")
    return agg

if __name__ == "__main__":
    run()
