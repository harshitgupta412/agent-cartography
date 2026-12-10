# Retrieval evaluations

## Public evidence search

The standard-library CLI retrieved 13/15 at 10 and 13/15 at 5 on the 879-record public export. MRR@10 was 0.7889. The author selected 15 known targets and froze their topics and queries before scoring. A hit requires the designated record to appear. Other results may be relevant. The two misses were phrased as control questions about paired authorization and network egress. [Cases](public-known-items.jsonl) · [Results and snapshot digests](public-search.json)

Run the same check from the repository root:

```sh
python3 tools/evaluate_search.py
```

## Research wiki diagnostics

The larger 16,282-card research snapshot was tested separately using BM25, BGE-small-en-v1.5 dense retrieval, and equal-weight reciprocal rank fusion. The 25-query general set and the 15-query agent-access set measure known-source navigation in their own settings. These aggregate values describe the research snapshot that informed the release. [Scoped aggregate results](research-snapshot.json)

## ArguAna experiment

A held-out sample of 200 public ArguAna counterargument queries was used to compare an unindexed token scan, BM25, local dense retrieval, and two fusion settings. The experiment uses a separate 100-query development split for the tuned arm. Its retrieval task and denominators differ from the wiki checks. The results include accuracy, recall, timings, and illustrative index sizes. [Method, results, and reproduction](../../experiments/RESULTS.md) · [Aggregate JSON](arguana.json)
