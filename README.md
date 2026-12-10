# Agent Cartography

An evidence-graded field guide to designing, evaluating, and grounding AI agents. It covers agent architectures and harnesses, delegation and human oversight, context and memory, tools and sandboxes, document ingestion and retrieval, and the different evidence requirements of domain and enterprise knowledge systems.

**Research cutoff:** December 10, 2026.

## Read and explore

| Format | Start here |
| --- | --- |
| Visual wiki | [Overview](wiki/generated/overview-preview.html) · [Evidence catalogue](wiki/generated/catalogue.html) · [Reviewed findings](wiki/generated/reviewed-findings.html) · [Agent access](wiki/generated/agent-access.html) |
| Field guide | [HTML](book/dist/agent-cartography.html) · [PDF](book/dist/agent-cartography.pdf) · [EPUB](book/dist/agent-cartography.epub) |
| Research synthesis | [Full report](reports/FINAL-REPORT.md) · [NeurIPS 2026 conference update](reports/FINAL-REPORT.md#part-iv) |
| Data | [Evidence records (JSON Lines)](data/evidence.jsonl) · [Snapshot summary](data/coverage.json) · [Local evaluation methods and results](data/evaluations/) |

Clone the repository or download and unzip it. Open `wiki/generated/overview-preview.html` or `book/dist/agent-cartography.html` in your browser. The visual wiki and book work offline using the files in the checkout. Following links to original publications requires internet access.

```bash
git clone https://github.com/harshitgupta412/agent-cartography.git
cd agent-cartography
```

## Search and rebuild the wiki

From the repository root, use Python 3.10 or later. The search and build tools use the standard library and require no credentials or external services.

```bash
python3 tools/search.py 'delegation' --topic agent-access
python3 tools/build_wiki.py
```

The catalogue and command-line search use the same evidence records. Add `--json` to the search command for machine-readable results. The build refreshes the HTML in `wiki/generated/` using the checked-in public data.

## How to read the evidence

The catalogue publishes selected observations and citations from the synthesis. Use each record’s status to see whether the observation was source-checked, qualified, or corrected. Citation-only records point to a source for further reading. A source check asks whether the cited publication or documentation supports the observation under the stated conditions. Independent replication requires rerunning the underlying work. Vendor and lab reports describe their own systems and test settings. Compare benchmark figures only after checking the task, model, harness, budget, and scoring conditions. The local evaluations cover specific retrieval and wiki-search settings. Their scope and limitations are documented with the [evaluation results](data/evaluations/).

## License

Original code is available under the [MIT License](LICENSE). Original research writing, visual material, and evidence annotations are available under [CC BY 4.0](LICENSES/CC-BY-4.0.md). Third-party sources and materials retain their original terms. See [Third-party materials](THIRD-PARTY.md) for attribution.

For a citation, see [CITATION.cff](CITATION.cff). To suggest corrections, see [Contributing](CONTRIBUTING.md).
