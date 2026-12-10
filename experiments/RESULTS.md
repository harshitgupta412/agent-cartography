# Zero-cost local retrieval experiment — ArguAna (Dec 9 2026)

**Status: completed and checked.** This is a rank-only local sanity check on a small public counterargument-retrieval corpus, **not** a public official leaderboard score, domain-specific/enterprise production validation, or evaluation of a model-driven shell agent. All corpus model computation ran locally on CPU. Public artifacts downloaded without credentials, paid services or API inference.

## Corpus, method and controls

- Dataset: [BEIR ArguAna](https://github.com/beir-cellar/beir) (foundational BEIR, NeurIPS 2021); [dataset card and CC BY-SA 4.0 license](https://huggingface.co/datasets/BeIR/arguana). The full 8,674-document corpus, 1,406 labeled query IDs, and supplied qrels were downloaded from the [official UKP ZIP](https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/arguana.zip). Archive MD5 `8ad3e3c2a5867cdced806d6503f29b99` matches the maintainer's README; SHA-256 `cfdf79adce27a401b3cd3ea267903134dbfab2c6afeb95d7fe5724a00bf7557b`.
- Data quality: **five** queries reference an absent positive document in the distributed corpus. Their query and missing document IDs are recorded explicitly in the result JSON and excluded before sampling. No corpus records or labels were changed. Of the remaining 1,401 positive-qrel queries, the fixed seed 42 selects 100 for development and 200 disjoint held-out for evaluation. Each method searches the same entire corpus; query-identical document IDs are removed from every candidate set (standard retrieval convention; no identical ID is positively labeled here). Remaining 1,101 eligible queries are not scored (one used as warmup). This is not an official all-test-query comparison, and possible model training overlap with the public benchmark is unknown.
- Model: [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (33.4M parameters, MIT license), pinned public snapshot revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`; SHA-256 of safetensors `3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad`. Documents use title + text; query uses text without instruction prefix because arguments are long; max sequence length 512, fp32 normalized vectors, exact dot-product search (not ANN). No remote code or online model calls; offline flags enforced during runs.
- **Scan:** unindexed exact casefolded word overlap across every corpus document at query time, stable tie-break by document ID. It is a deterministic scan baseline, not actual `grep`/Bash or a reasoning agent. **BM25:** same simple word analyzer, inverted postings, k1=1.2/b=.75. No stemming, learned sparse retrieval or reranking. **RRF:** equal-weight reciprocal ranks with constant 60 over top 200 candidates/channel. **Convex:** separately min-max normalize scores within each top-200 candidate set, missing candidate score 0, combine lexical weight alpha and dense weight (1-alpha). Tune alpha over 0 to 1 by 0.1 on development nDCG@10; alpha=0.1 wins (dev nDCG@10 0.5967). Freeze alpha before scoring held-out queries. No answer-generation model used.
- Hardware: Apple M4 Pro, 48 GB RAM; CPU only, four Torch threads; Python/ML library versions and actual input hashes recorded in the JSON. NumPy 2.2.6, PyTorch 2.8.0, sentence-transformers 3.4.1, transformers 4.53.3. One separate unscored query warms the methods. Query latency includes scoring/ranking and per-query dense embedding; neither corpus ingestion nor answer generation is included. Hybrid latency is a **serial estimate** (individual retrieval times plus fusion), not a parallel deployed service.

## Held-out results (200 queries)

Scores on 0–1 scale, higher is better. p50/p95 lower is better. Index bytes are **illustrative storage representations**, not RAM measurement or a production vector/lexical engine disk benchmark: compact JSON postings + doc lengths for BM25, fp32 dense matrix + serialized IDs for dense, sum for hybrid. Excludes common corpus storage and model weights (~127 MiB); scan maintains no search index.

| Retrieval arm | nDCG@10 ↑ | Recall@100 ↑ | p50 query ms ↓ | p95 query ms ↓ | Index MiB (illustrative) |
|---|---:|---:|---:|---:|---:|
| Unindexed word scan | 0.0534 | 0.315 | 246.9 | 255.3 | 0.00 |
| BM25 | 0.4083 | 0.915 | 36.5 | 49.0 | 35.92 |
| Dense (BGE small) | 0.5881 | 0.995 | 37.9 | 59.9 | 13.02 |
| Hybrid — equal RRF | 0.5409 | 0.990 | 75.0 | 108.9 | 48.93 |
| Hybrid — tuned convex | 0.6027 | 0.995 | 75.1 | 109.0 | 48.93 |

**Build time:** BM25 0.41 s, dense 139.3 s (including local model load and corpus embedding/validation); scan has no index build.

## Interpretation and uncertainty

- Dense retrieval substantially outperformed the simple lexical baselines on this specific semantic counterargument task. It surfaced positive evidence within 100 ranks in 199 of 200 queries, versus 183/200 BM25 and 63/200 word scan. This says nothing about exact-ID, regulatory applicability, or private enterprise search performance.
- Equal-weight RRF recovered fewer and ranked less accurately than dense alone; convex fusion tuned on separate queries reached the highest nDCG point estimate while retaining dense recall. But the small gain over dense alone is not statistically clear under the paired resampling below, and it adds a second index and retrieval path.
- The unindexed scan had high latency despite being an inexpensive deterministic word-count method. That result is not a comparison with a capable agent using scoped file navigation or adaptive search.
- Bootstrap: 5,000 paired query resamples (seed 20261209) from the same held-out set; percentile 95% exploratory intervals for mean nDCG difference. Query dependencies or qrel incompleteness can make these intervals optimistic; they are not transfer confidence intervals over domains.

| Contrast | Δ nDCG@10 | Paired bootstrap 95% interval |
|---|---:|---:|
| Dense (BGE small) − BM25 | +0.1798 | [+0.1256, +0.2346] |
| Hybrid — tuned convex − Dense (BGE small) | +0.0146 | [-0.0002, +0.0300] |
| Hybrid — equal RRF − Dense (BGE small) | -0.0472 | [-0.0908, -0.0024] |

## Numerical verification and provenance

A seeded normalized-float32 check verified the original matrix products against NumPy warnings observed during the first run. The repeat run used the same dataset, model and split. Only the verified aggregate result is included here. [Aggregate result](../data/evaluations/arguana.json) · [Runner](run_public_bench.py) · [Ranking and metrics](retrieval_bench.py) · [Tests](test_retrieval_bench.py)

## Reproduce locally

Download the public dataset and pinned model into `experiments/data/arguana` and `experiments/models/bge-small-en-v1.5` before reproducing this run. The model/data are public downloads with source/license caveats; do not redistribute corpus content without complying with its license. Approximately 157 MiB of local corpus/model material, plus JSON results, was downloaded/created. No API token was provided. From `experiments`:

```bash
cd experiments
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_retrieval_bench.py
OMP_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 OPENBLAS_NUM_THREADS=4 \
TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
python3 run_public_bench.py data/arguana models/bge-small-en-v1.5 \
  --dev 100 --test 200 --seed 42 --depth 200 --cpu-threads 4 --results arguana-reproduction.json
```

For a new machine, acquire the public archive at the source URL above and verify its MD5/SHA-256; fetch only the specified pinned model snapshot safetensors/config/tokenizer files from the public model repo, with no inference API or secret. The script rejects missing local model directories and enforces offline loading. It does not download or use private documents. Additional full public datasets, scoped agentic search, reranking, domain-version and internal-ACL experiments remain future work. See experiment design for those comparisons.
