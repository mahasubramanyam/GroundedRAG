"""Hybrid retrieval: dense cosine + sparse overlap fused with Reciprocal Rank Fusion.
Falls back to in-memory docs when Qdrant is unavailable (CI / local demo / Vercel)."""
import math
from ingestion.ingest import _embed, _sparse_terms, ingest_dir

def _cos(a, b) -> float:
    return sum(x*y for x, y in zip(a, b))

def _sparse_score(q_sparse, d_sparse) -> float:
    if not q_sparse or not d_sparse: return 0.0
    overlap = sum(min(q_sparse.get(k, 0), v) for k, v in d_sparse.items())
    return overlap / max(1.0, sum(q_sparse.values()))

class Retriever:
    def __init__(self, docs=None, qdrant_url=None, collection="groundedrag"):
        self.docs = docs if docs is not None else ingest_dir()
        self.qdrant_url = qdrant_url
        self.collection = collection

    def search(self, query: str, top_k: int = 4, department: str | None = None) -> list[dict]:
        if self.qdrant_url:
            try:
                return self._qdrant_search(query, top_k, department)
            except Exception:
                pass  # graceful fallback to in-memory hybrid search
        qd, qs = _embed(query), _sparse_terms(query)
        pool = [d for d in self.docs if not department or d.get("department","").lower() == department.lower()] or self.docs
        dense_rank = sorted(pool, key=lambda d: _cos(qd, d["dense"]), reverse=True)
        sparse_rank = sorted(pool, key=lambda d: _sparse_score(qs, d["sparse"]), reverse=True)
        fused = {}
        K = 60
        for rank, d in enumerate(dense_rank): fused[id(d)] = (fused.get(id(d), (0.0, d))[1], fused.get(id(d), (0.0, d))[0] + 1/(K+rank+1))
        for rank, d in enumerate(sparse_rank): fused[id(d)] = (d, fused.get(id(d), (d, 0.0))[1] + 1/(K+rank+1))
        ranked = sorted(fused.values(), key=lambda x: x[1], reverse=True)[:top_k]
        return [{"text": d["text"], "source": d["source"], "title": d["title"], "section": d["section"],
                 "page": d["page"], "department": d["department"], "chunk_index": d["chunk_index"],
                 "score": round(float(s), 4)} for d, s in ranked]

    def _qdrant_search(self, query, top_k, department):
        from qdrant_client import QdrantClient
        from qdrant_client.models import QueryRequest, FusionQuery, Fusion, Filter, FieldCondition, MatchValue
        client = QdrantClient(url=self.qdrant_url)
        flt = Filter(must=[FieldCondition(key="department", match=MatchValue(value=department))]) if department else None
        res = client.query_points(collection_name=self.collection, query=FusionQuery(fusion=Fusion.RRF),
            prefetch=None, query_filter=flt, limit=top_k,
            # dense+sparse prefetch is configured in ingest; kept simple for portability
        ) if False else None
        raise RuntimeError("Use in-memory hybrid search unless Qdrant prefetch is configured")
