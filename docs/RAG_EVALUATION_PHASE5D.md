# Phase 5D RAG evaluation

## Reproduce the comparison

Set `NEXUSRAG_TEST_SERVER_URL` to a loopback PostgreSQL maintenance database with pgvector and use the existing MiniLM cache. The runner creates and removes one disposable database per invocation. It leaves the configured development and rollback databases in place.

```powershell
.\.venv\Scripts\python.exe .\scripts\evaluate-retrieval.py --compare --output .\docs\RETRIEVAL_COMPARISON_PHASE5D.json
.\.venv\Scripts\python.exe .\scripts\evaluate-retrieval.py --rag-fixture --output .\docs\RAG_DETERMINISTIC_PHASE5D.json
.\.venv\Scripts\python.exe .\scripts\evaluate-retrieval.py --rag --ollama-executable (Get-Command ollama.exe).Source --output .\docs\RAG_BENCHMARK_PHASE5D.json
```

The comparison uses the same 16-document, 32-query fixture, one warmed MiniLM model, the same PostgreSQL database, the same access scopes, and five distinct published versions per query when available. It rotates mode order across queries and shares each query encoding between semantic and hybrid. Keyword latency excludes encoding. Timings include SQL execution and row materialization. The harness measures one pass, so local timing variance and the small corpus limit extrapolation.

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR@5 | Search median / p95 | Labeled forbidden hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact semantic | 96% | 100% | 100% | 0.9800 | 31.058 / 51.129 ms | 0 |
| Keyword | 80% | 96% | 96% | 0.8667 | 12.710 / 20.370 ms | 0 |
| Hybrid | 84% | 100% | 100% | 0.9200 | 49.219 / 94.150 ms | 0 |

Keep exact semantic search as the default for the assistant and search UI. Keyword remains available for model-independent search. Hybrid remains an explicit choice. The matched comparison uses version-level candidates. The earlier Phase 4 exact and HNSW results remain separate. [Matched per-query results](RETRIEVAL_COMPARISON_PHASE5D.json)

## Cross-encoder options

The publisher lists AVX2 quantized ONNX files of 19.5 MB for MS MARCO MiniLM-L4-v2 and 23.2 MB for L6-v2. Their full-precision ONNX files are 76.8 MB and 91 MB respectively. These are artifact sizes. Actual CPU latency and peak memory depend on sequence length, candidate count, thread count, and ONNX runtime memory. A future local trial would also require the matching tokenizer files and an explicit download approval. [L4 artifacts](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L4-v2/tree/main/onnx) · [L6 artifacts](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/main/onnx)

Neither cross-encoder was present in the workspace cache. Publisher throughput is measured on a V100 GPU and does not establish results on this Windows host. Reranking remains disabled. A trial would score a bounded pool of authorized passages and compare first-hit quality, p95, and peak memory with the exact baseline before changing defaults. [Publisher comparison](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L4-v2#performance)

## RAG scoring and resource limits

The real pilot exercises the authenticated answers endpoint with synthetic questions and sources. Automated correctness checks match labeled facts and expected source versions. Faithfulness and the unsupported-claim proxy check rendered answer text against exact cited spans. Citation validation checks the document, version, chunk and offsets. The harness also checks provider-facing context for authorization and current-version scope, abstention, and injection cases. These checks do not grade paraphrase equivalence or establish human-reviewed correctness. The case file can support separate human review.

The deterministic provider passed **7 of 7** cases through the authenticated API, with real PostgreSQL and MiniLM retrieval. The provider follows the fixture labels, so its results verify the pipeline and scoring checks rather than Gemma quality. The suite includes irrelevant evidence, forbidden or archived sources, updated versions, and hostile questions and documents. The targeted scorer, answer, authorization, and retrieval regression run passed **15 tests**. The prior Phase 5B live-model test was deselected in favor of the dedicated pilot. [Deterministic case results](RAG_DETERMINISTIC_PHASE5D.json)

The Windows pilot launches its own loopback Ollama process against the existing D: cache, with cloud disabled, below-normal process priority, one inference slot, a 1,024-token context, a 180-second request ceiling, and up to 60 seconds of retention exclusively for the pilot. It repeats the same question once to compare cold and warm execution. Prompt-cache reuse may contribute to the warm measurement. The process-local peak is the sampled sum of Ollama tree working sets. Samples are 0.5 seconds apart. The runner requires 1,024 MiB available after preparing the fixture and stops its own process after four consecutive samples below 256 MiB. The development runtime settings stay in place.

The initial trial reached the memory guard before completing the cold answer. Available host memory fell to 43.9 MiB and the sampled Ollama working set reached 547.2 MiB before termination. With the managed application paused, the retry found 890 MiB available and stopped before loading. The application restarted and passed smoke. The query-staged retry, which releases MiniLM before loading Gemma, found 529 MiB available while the application was running and also stopped at preflight. The runner keeps the query-staged approach for future attempts and records query encoding separately, with estimated totals that add it to the measured answer pipeline. The three attempts produced no completed Phase 5D Gemma answers, cold or warm. [Interrupted trial and retry preflights](RAG_BENCHMARK_PHASE5D.json)

The earlier Phase 5C browser answer measured 1.52 s retrieval, 47.03 s Ollama load, 7.23 s decode, 70.83 s model wall time, and 76.06 s total. That result has no peak memory measurement and comes from a different run. Phase 5D has no human-reviewed scores.

## Linux and hosted CI

Run the deterministic scorer and authorization suite on Linux with a disposable pgvector server and the pinned MiniLM CPU cache. The current hosted workflow lacks that database and does not opt into real-model tests. Add a separately gated Gemma job with an existing pinned cache, a Linux process-tree memory sampler, and time and memory limits before comparing hosted latency. Hosted execution and Linux memory measurements remain pending.
