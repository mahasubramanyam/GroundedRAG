"""GroundedRAG FastAPI service — guarded RAG pipeline with mock-LLM fallback.
Run: uvicorn api.main:app --reload  (works with zero external services)"""
import os, time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ingestion.ingest import ingest_dir
from retrieval.retriever import Retriever
from cache.semantic_cache import SemanticCache
from guardrails.input_guard import check_input
from guardrails.output_guard import validate_output

app = FastAPI(title="GroundedRAG", version="1.0.0",
              description="Enterprise RAG with semantic cache, guardrails & LLMOps tracing")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_retriever = Retriever()
_cache = SemanticCache(redis_url=os.getenv("REDIS_URL"))

class AskRequest(BaseModel):
    query: str
    department: str | None = None
    top_k: int = 4

def _mock_answer(query: str, contexts: list[dict]) -> str:
    if not contexts:
        return "I don't have verified information on that in the knowledge base."
    top = contexts[0]
    snippet = top["text"].replace("\n", " ")[:340]
    cites = "".join(f"[{i+1}]" for i in range(min(2, len(contexts))))
    return f"Based on {top['title']} ({top['source']}): {snippet} {cites}"

@app.get("/health")
def health():
    return {"status": "ok", "service": "GroundedRAG", "docs_indexed": len(_retriever.docs),
            "cache_backend": _cache.metrics()["backend"], "prompt_version": "v1.3"}

@app.get("/metrics")
def metrics():
    return {"cache": _cache.metrics(), "docs_indexed": len(_retriever.docs),
            "tracing": "MLflow/Langfuse hooks: enable via MLFLOW_TRACKING_URI / LANGFUSE_* env (see README)"}

@app.post("/ingest")
def ingest():
    global _retriever
    _retriever = Retriever()
    return {"ingested_chunks": len(_retriever.docs),
            "sources": sorted({d["source"] for d in _retriever.docs})}

@app.post("/ask")
def ask(req: AskRequest):
    t0 = time.perf_counter()
    guard = check_input(req.query)
    if guard["blocked"]:
        return {"answer": "Blocked: this request appears to be a prompt-injection / jailbreak attempt and was stopped by the input guardrail.",
                "blocked": True, "guard_reasons": guard["reasons"], "citations": [], "cache_hit": False,
                "latency_ms": round((time.perf_counter()-t0)*1000, 2), "faithfulness": 0.0}
    cached = _cache.lookup(guard["clean_text"])
    if cached:
        return {**cached, "blocked": False, "guard": guard}
    t_ret = time.perf_counter()
    contexts = _retriever.search(guard["clean_text"], top_k=req.top_k, department=req.department)
    retrieval_ms = round((time.perf_counter()-t_ret)*1000, 2)
    t_llm = time.perf_counter()
    answer = _mock_answer(guard["clean_text"], contexts)   # swap for Ollama/vLLM call in prod
    llm_ms = round((time.perf_counter()-t_llm)*1000, 2)
    verdict = validate_output(answer, contexts)
    tokens = len(answer.split()) * 2  # rough mock token estimate
    result = {"answer": answer, "blocked": False, "guard": guard, "contexts": contexts,
              "citations": [{"n": int(c), **contexts[int(c)-1]} for c in verdict["citations"] if c.isdigit() and int(c) <= len(contexts)],
              "faithfulness": verdict["faithfulness"], "grounded": verdict["grounded"],
              "cache_hit": False, "retrieval_ms": retrieval_ms, "llm_ms": llm_ms,
              "latency_ms": round((time.perf_counter()-t0)*1000, 2),
              "tokens_used": tokens, "cost_usd": round(tokens/1000*0.003, 6),
              "model": os.getenv("LLM_MODEL", "mock-llm (swap Ollama/vLLM in prod)"),
              "prompt_version": "v1.3"}
    _cache.store_result(guard["clean_text"], result, tokens_used=tokens)
    return result
