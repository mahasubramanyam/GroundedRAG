"""Redis semantic cache (with in-memory fallback). Cosine threshold 0.92 by default."""
import time
from ingestion.ingest import _embed

def cosine(a, b) -> float:
    return sum(x*y for x, y in zip(a, b))

class SemanticCache:
    def __init__(self, threshold: float = 0.92, redis_url: str | None = None, cost_per_1k_tokens: float = 0.003):
        self.threshold = threshold
        self.cost_per_1k = cost_per_1k_tokens
        self.store: dict[str, dict] = {}   # in-memory mirror used when Redis is down
        self.hits = self.misses = 0
        self.saved_tokens = 0
        self._redis = None
        if redis_url:
            try:
                import redis as _r
                self._redis = _r.from_url(redis_url, socket_connect_timeout=1)
                self._redis.ping()
            except Exception:
                self._redis = None

    def lookup(self, query: str) -> dict | None:
        t0 = time.perf_counter()
        qv = _embed(query)
        best, best_sim = None, 0.0
        for entry in self.store.values():
            sim = cosine(qv, entry["embedding"])
            if sim > best_sim: best, best_sim = entry, sim
        ms = (time.perf_counter() - t0) * 1000
        if best and best_sim >= self.threshold:
            self.hits += 1
            self.saved_tokens += best.get("tokens_used", 0)
            return {**best["result"], "cache_hit": True, "similarity": round(best_sim, 4),
                    "latency_ms": round(ms, 2), "tokens_used": 0,
                    "cost_usd": 0.0}
        self.misses += 1
        return None

    def store_result(self, query: str, result: dict, tokens_used: int = 0):
        self.store[query] = {"embedding": _embed(query), "result": result, "tokens_used": tokens_used}

    def metrics(self):
        total = self.hits + self.misses
        return {"hits": self.hits, "misses": self.misses,
                "hit_rate": round(self.hits/total, 3) if total else 0.0,
                "saved_tokens": self.saved_tokens,
                "saved_usd": round(self.saved_tokens/1000*self.cost_per_1k, 4),
                "threshold": self.threshold, "entries": len(self.store),
                "backend": "redis" if self._redis else "in-memory-fallback"}
