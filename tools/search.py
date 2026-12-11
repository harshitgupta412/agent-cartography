#!/usr/bin/env python3
"""Search the released Agent Cartography evidence with local BM25 ranking."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from math import log
from pathlib import Path
import re

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "evidence.jsonl"
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
SEARCH_FIELDS = ("title", "claim", "limitations", "topic", "topics", "benchmarks", "source_url", "id")


def tokens(text: str) -> list[str]:
    return TOKEN.findall(text.casefold())


def load_records(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def corpus_text(record: dict) -> str:
    values = []
    for field in SEARCH_FIELDS:
        value = record.get(field)
        if isinstance(value, list):
            values.extend(value)
        elif value:
            values.append(str(value))
    return " ".join(values)


def search(
    records: list[dict],
    query: str = "",
    *,
    topic: str | None = None,
    evidence_type: str | None = None,
    status: str | None = None,
    year: int | None = None,
    benchmark: str | None = None,
    record_id: str | None = None,
    limit: int = 10,
) -> list[dict]:
    candidates = [
        record for record in records
        if (record_id is None or record["id"] == record_id)
        and (topic is None or topic in record["topics"])
        and (evidence_type is None or evidence_type.casefold() == (record.get("evidence_type") or "").casefold())
        and (status is None or status == record.get("status"))
        and (year is None or year == record.get("year"))
        and (benchmark is None or benchmark.casefold() in {item.casefold() for item in record.get("benchmarks", [])})
    ]
    query_terms = set(tokens(query))
    if not query_terms or not candidates:
        return candidates[:limit]

    indexed = []
    frequencies = Counter()
    for record in candidates:
        title = tokens(record["title"])
        terms = tokens(corpus_text(record)) + title * 2
        counts = Counter(terms)
        frequencies.update(query_terms.intersection(counts))
        indexed.append((record, counts, len(terms), title))
    average_length = sum(length for _, _, length, _ in indexed) / len(indexed)
    inverse_frequency = {
        term: log(1 + (len(indexed) - count + 0.5) / (count + 0.5))
        for term, count in frequencies.items()
    }
    ranked = []
    query_phrase = " ".join(tokens(query))
    for record, counts, length, title in indexed:
        matching = query_terms.intersection(counts)
        if not matching:
            continue
        denominator = 1.2 * (0.25 + 0.75 * length / average_length)
        score = sum(inverse_frequency[term] * counts[term] * 2.2 / (counts[term] + denominator) for term in matching)
        if query_phrase in " ".join(title):
            score *= 1.5
        ranked.append((score, record))
    ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [record for _, record in ranked[:limit]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--topic")
    parser.add_argument("--evidence-type")
    parser.add_argument("--status", choices=("source-checked", "qualified", "corrected", "citation-only"))
    parser.add_argument("--year", type=int)
    parser.add_argument("--benchmark")
    parser.add_argument("--record-id")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable ranked records.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("--limit must be between 1 and 1000")
    try:
        rows = search(load_records(args.data), args.query, topic=args.topic, evidence_type=args.evidence_type,
                      status=args.status, year=args.year, benchmark=args.benchmark, record_id=args.record_id,
                      limit=args.limit)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    ranked = [row | {"rank": rank} for rank, row in enumerate(rows, 1)]
    if args.json:
        print(json.dumps(ranked, indent=2, ensure_ascii=False))
        return
    for row in ranked:
        print(f"{row['rank']}. {row['title']} [{row['status']}] ({row['id']})")
        if row.get("claim"):
            print(f"   {row['claim']}")
        if row.get("source_url"):
            print(f"   {row['source_url']}")


if __name__ == "__main__":
    main()
