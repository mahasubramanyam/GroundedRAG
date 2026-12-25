# Engineering Architecture Handbook
Department: Engineering

## System Architecture
Obsidian AI runs a hybrid retrieval stack: dense embeddings plus sparse BM25-style vectors stored in Qdrant. Queries fuse both signals (RRF) so exact codes and semantic paraphrases both retrieve well.

## Semantic Caching
Verified answers are cached in Redis by embedding cosine similarity (threshold 0.92). A cache hit returns in under 20ms with zero tokens billed. Thresholds are tuned per tenant to balance freshness vs cost.

## Deployment & Rollback
Services deploy via blue-green release on Kubernetes. Automated canary analysis rolls back within 5 minutes if error rate exceeds 1% or p95 latency rises 30%.

## On-Call
Primary on-call responds within 15 minutes for SEV-1 incidents. Runbooks live next to each service in the `runbooks/` directory.
