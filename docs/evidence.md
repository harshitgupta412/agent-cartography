# Evidence and citation IDs

The [catalogue](../wiki/generated/catalogue.html) and [command-line search](../tools/search.py) use the same [JSON Lines data](../data/evidence.jsonl). The [snapshot summary](../data/coverage.json) gives the record count and a SHA-256 digest of the released data.

Each row includes a stable citation `id`, title, primary source URL when available, topic and benchmark terms, evidence type, and any publication date supported by the record. Bounded `claim` and `limitations` fields record what the cited source supports in its stated setting. One source can support several separate observations.

| Status | How to read it |
| --- | --- |
| Source-checked | The observation was checked against the cited source. |
| Qualified | A correction to scope, revision, denominator or conditions is included in the exported statement. |
| Corrected | The released statement uses the checked correction instead of the earlier reading. |
| Citation-only | The stable reference is retained with the metadata available for public navigation. |

Source checks verify what a publication, documentation page or first-party report says. Independent replication requires a separate experiment. Compare measurements within compatible workloads, configurations and scoring rules. Product documentation supports feature descriptions as of the research cutoff.

The offline catalogue supports text search and filters for topic, evidence type, benchmark and year. Add `?q=RECORD_ID` to the catalogue URL to link to a particular citation. Use `python3 tools/search.py --record-id RECORD_ID --json` for the equivalent programmatic read.

The records cover selected public evidence used in the [report](../reports/FINAL-REPORT.md), with additional source-checked agent-access observations. The [evaluation notes](../data/evaluations/README.md) describe the public search check and earlier research diagnostics.
