#!/usr/bin/env python3
"""Measure retrieval of designated evidence records on the public corpus."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from search import DEFAULT_DATA, load_records, search

CASES = DEFAULT_DATA.parent / "evaluations" / "public-known-items.jsonl"


def main() -> None:
    rows = load_records(DEFAULT_DATA)
    cases = load_records(CASES)
    by_id = {row["id"]: row for row in rows}
    ranks = []
    for case in cases:
        target = by_id[case["record_id"]]
        if case.get("topic") and case["topic"] not in target["topics"]:
            raise ValueError(f"Target unreachable under the assigned topic filter: {case['id']}")
        found = search(rows, case["query"], topic=case.get("topic"), limit=10)
        rank = next((idx for idx, row in enumerate(found, 1) if row["id"] == target["id"]), None)
        ranks.append({"case_id": case["id"], "rank": rank})
    observed = [row["rank"] for row in ranks]
    result = {
        "route": "weighted BM25",
        "corpus_records": len(rows),
        "queries": len(cases),
        "evidence_sha256": sha256(DEFAULT_DATA.read_bytes()).hexdigest(),
        "case_set_sha256": sha256(CASES.read_bytes()).hexdigest(),
        "hits_at_5": sum(rank is not None and rank <= 5 for rank in observed),
        "hits_at_10": sum(rank is not None for rank in observed),
        "mrr_at_10": round(mean(1 / rank if rank else 0 for rank in observed), 4),
        "ranks": ranks,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
