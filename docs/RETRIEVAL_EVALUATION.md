# Phase 4 retrieval evaluation

The synthetic fixture contains 16 IT documents and 32 queries covering policies, incident escalation, troubleshooting, security, software updates, unrelated topics, and departmental restrictions. Relevance is judged by document and version. The fixture also lists sources that must be excluded for particular scopes, including a superseded version and an archived document. [Synthetic judgments](../tests/fixtures/retrieval_phase4.json)

The runner creates a new database on the configured loopback test cluster. It prepares representative Phase 3 chunks, runs the real embedding worker, and compares exact cosine ranking with a temporary HNSW cosine index. Query vectors are computed once and reused in both modes. The HNSW run discourages sequential scans, bitmap scans, and explicit sorts to exercise the index on this small corpus. It verifies an index scan in the actual ranking plan for each evaluated actor scope. The runner removes only its own scratch database after the run.

```powershell
.\.venv\Scripts\python.exe .\scripts\evaluate-retrieval.py --output .\docs\RETRIEVAL_EVALUATION_RESULTS.json
```

Set `NEXUSRAG_TEST_SERVER_URL` to the isolated cluster's `postgres` maintenance database before running the command. Prepare the pinned model cache as described in the [README](../README.md).

Recall@1, Recall@3, Recall@5, and MRR@5 use queries with at least one judged relevant source. Negative cases check forbidden sources and report the best observed similarity separately. The system ranks accessible passages even when there is no judged relevant passage. The end-to-end timing adds warm query encoding to SQL and result materialization. It excludes browser and network round-trip overhead. Index build time covers creation and commit. Results on this corpus describe local behavior and do not establish production performance. The application uses exact retrieval by default.

## Measured results · 2 December 2026

Windows Python 3.13.18 ran the pinned MiniLM ONNX profile with one inference thread against PostgreSQL 17.12 and pgvector 0.8.7. The corpus contained 16 documents and 17 stored passages, including inactive sources for the exclusion checks. There were 25 judged-positive queries and seven with no judged relevant passage.

| Metric | Exact | HNSW |
| --- | ---: | ---: |
| Recall@1 | 96% | 96% |
| Recall@3 | 100% | 100% |
| Recall@5 | 100% | 100% |
| MRR@5 | 0.98 | 0.98 |
| SQL median / p95 | 7.197 / 11.810 ms | 10.869 / 20.621 ms |
| Retrieval median / p95 | 15.649 / 21.372 ms | 18.179 / 29.496 ms |

The HNSW build took 15.396 ms and shared all five ranked neighbors with exact search for this corpus. Index scans were verified for administrator, Engineering, and Finance scopes. Neither run returned a forbidden document or version in the corresponding evaluation cases. The measured quality and latency support using exact search for the current corpus. [Per-query results](RETRIEVAL_EVALUATION_RESULTS.json)

## Phase 5A keyword and hybrid results · 3 December 2026

The Phase 5A run reused the 16-document, 32-query fixture and the cached CPU ONNX model on disposable PostgreSQL 17 with pgvector 0.8.7. It measured keyword and hybrid search on revision `20261203_0004`. The exact semantic figures come from the saved Phase 4 run. Timings describe these local runs on a small corpus.

| Metric | Keyword | Hybrid RRF | Saved exact semantic |
| --- | ---: | ---: | ---: |
| Recall@1 | 80% | 84% | 96% |
| Recall@3 | 96% | 100% | 100% |
| Recall@5 | 96% | 100% | 100% |
| MRR@5 | 0.8667 | 0.9200 | 0.9800 |
| Retrieval median / p95 | 14.360 / 33.264 ms | 53.804 / 165.078 ms | 15.649 / 21.372 ms |

Keyword and hybrid both excluded all forbidden and inactive sources. The UI keeps exact semantic search as the default because it ranked the expected source first more often on this fixture. Hybrid and Keyword are available as explicit choices. [Per-query results](HYBRID_RETRIEVAL_RESULTS.json)
