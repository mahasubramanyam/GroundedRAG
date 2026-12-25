"""Semantic chunking + (optional) Qdrant indexing. Works fully offline in mock mode."""
import hashlib, math, re
from pathlib import Path

def _embed(text: str, dim: int = 64) -> list[float]:
    """Deterministic hashing embedding — stand-in for sentence-transformers in mock mode.
    In production swap for a real dense model (see prompts/chunking_config.json)."""
    vec = [0.0]*dim
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 8) % 2 == 0 else -0.5
    n = math.sqrt(sum(v*v for v in vec)) or 1.0
    return [v/n for v in vec]

def _sparse_terms(text: str) -> dict[int, float]:
    out = {}
    for tok in re.findall(r"[a-z0-9]{3,}", text.lower()):
        idx = int(hashlib.md5(tok.encode()).hexdigest()[:8], 16) % 100_000
        out[idx] = out.get(idx, 0.0) + 1.0
    return out

def semantic_chunk(text: str, chunk_size: int = 420, overlap: int = 60) -> list[str]:
    """Split on paragraph boundaries, then pack toward chunk_size with overlap."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 <= chunk_size:
            cur = f"{cur}\n{p}".strip()
        else:
            if cur: chunks.append(cur)
            # long paragraph: hard-window with overlap
            while len(p) > chunk_size:
                chunks.append(p[:chunk_size]); p = p[chunk_size-overlap:]
            cur = p
    if cur: chunks.append(cur)
    return chunks

def parse_markdown(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ").strip() if text.strip() else path.stem
    dept = "General"
    m = re.search(r"Department:\s*([^\n|]+)", text)
    if m: dept = m.group(1).strip()
    docs = []
    for i, chunk in enumerate(semantic_chunk(text)):
        docs.append({"text": chunk, "source": path.name, "title": title,
                     "section": title, "page": 1, "department": dept, "chunk_index": i,
                     "dense": _embed(chunk), "sparse": _sparse_terms(chunk)})
    return docs

def ingest_dir(dirpath: str = "data/docs") -> list[dict]:
    docs = []
    for p in sorted(Path(dirpath).glob("*.md")):
        docs.extend(parse_markdown(p))
    return docs

def index_into_qdrant(docs: list[dict], url: str = "http://localhost:6333", collection: str = "groundedrag") -> int:
    from qdrant_client import QdrantClient   # lazy: only needed with a live Qdrant
    from qdrant_client.models import PointStruct, VectorParams, Distance, SparseVector, SparseVectorsConfig
    client = QdrantClient(url=url)
    client.recreate_collection(collection_name=collection, vectors_config={
        "dense": VectorParams(size=64, distance=Distance.COSINE)},
        sparse_vectors_config={"sparse": SparseVectorsConfig(index=None)})
    points = [PointStruct(id=i, vector={"dense": d["dense"],
                "sparse": SparseVector(indices=list(d["sparse"].keys()), values=list(d["sparse"].values()))},
                payload={k: d[k] for k in ("text","source","title","section","page","department","chunk_index")})
              for i, d in enumerate(docs)]
    client.upsert(collection_name=collection, points=points)
    return len(points)
