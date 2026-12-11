# Retrieval system blueprint: domain knowledge vs private enterprise knowledge

**Research date:** 2026-12-09 · **Status:** recommended reference design, not an implemented system or benchmark result.

## 1. Design thesis

Build a **source-grounded knowledge system** with several interchangeable read paths, not one universal vector store or an unrestricted shell agent. Preserve original source versions and exact evidence locations. Use cheap, deterministic search and structured filtering first; escalate to more costly navigation, multimodal inspection, relation traversal, and iterative research when the question requires it. Treat derived facts, summaries, embeddings, and graph edges as rebuildable indexes, not truth.

There are two distinct problems:

| Dimension | Domain-specific corpus | Internal organization data |
|---|---|---|
| Representative sources | Published standards, statutory/regulatory text, technical manuals, financial filings, authoritative reference works | Docs, wikis, messages, email, tickets, customer records, code, warehouse tables, internal policies |
| What counts as relevance | Applicable authority, defined term, jurisdiction, scope, effective edition, precise section | Actual decision/state, person/project/entity, freshness, user access, communication context, authoritative owner |
| Principal failure | Right-looking but inapplicable, outdated, or wrong-source evidence | Restricted or stale evidence, missing a cross-system relationship, treating informal discussion as a final decision |
| Index emphasis | Document hierarchy + domain metadata/ontology + precision ranking + explicit version/ref edges | Connectors + identity/ACL resolution + source metadata + event timelines + federation and hybrid search |
| Retrieval advantage | Corpus may have a stable structure: chapter/section/version/defined terms/citations | Need search across heterogeneous sources, often by native identifier, person, date, and relationship |
| Governance | Source editorial control, version lineage, official status, reproducible snapshot | Live entitlements and revocation, deletion, tenancy, individual purpose, freshness, ownership |
| Representative query | “Which clause in edition X applies to condition Y as of date Z, and what exception limits it?” | “What did team X decide about project Y after review Z, who owns implementation, and what is its current status?” |

**Why the split matters.** This is a design distinction based on different failure modes, not a claim that one benchmark compared public versus internal corpora. In LawInForce-eCFR, authority/time/rule-aware retrieval improved Recall@1 from 2.80% to 30.90%; even oracle evidence left difficult interpretation ([AACL, Nov 2026](https://aclanthology.org/2026.aacl-long.42/)). HERB's synthetic enterprise collection contains 39,190 artifacts; best tested agentic-RAG score was 32.96 on its task metric, with incomplete cross-source retrieval a major bottleneck ([EMNLP Industry, 2025](https://aclanthology.org/2025.emnlp-industry.34/)). EnterpriseRAG-Bench found a different ranking for completeness versus correctness on its synthetic enterprise questions ([May 2026 preprint](https://arxiv.org/abs/2605.05253)). Separately, Corpus2Skill found navigable hierarchies won 5, tied 3 and lost 3 of 11 datasets ([EMNLP Findings, Oct 2026](https://aclanthology.org/2026.findings-emnlp.172/)). These results motivate task-specific structure and separately measured policies, not one universal winner.

## 2. Logical architecture: shared infrastructure, different policies

```text
       DOMAIN SOURCES                        INTERNAL CONNECTORS
  versions, reference works             SaaS/API/export/CDC/SQL/catalog
             |                                        |
             +------------ acquisition ---------------+
                              |                       (source identity, tenant)
                     durable intake manifest
                     / raw immutable object versions
                              |
             MIME detection and page/region classification
               / native extraction   | OCR/vision   \
          spreadsheet/formula      layout/table      fallback/review
                              |
              canonical document + element/evidence store
        source hierarchy, locators, versions, quality, lineage, ACL
                              |
            separate derived projections with readiness receipts
       lexical | dense | metadata | links | table | visual | summaries
                (optional graph / ontology / entity index)
                              |
                      AUTHORIZED RETRIEVAL
          cheap exact/filter/hybrid route / navigation / graph / SQL
                              |
                capped agent research; read exact evidence
                              |
               claim-to-source ledger + independent validation
                              |
              cited answer / artifact / explicit unknowns
```

The source store, derived projections, and live source connectors have different consistency and failure modes. The orchestrator must surface which version and projection it used. The runtime should keep the model-facing context separate from the durable work log and from sandboxes, in line with Anthropic's decoupled managed agent architecture ([engineering, Apr 8 2026](https://www.anthropic.com/research/managed-agents)) and OpenAI's sandbox-enabled agent SDK ([engineering, Apr 15 2026](https://openai.com/index/the-next-evolution-of-the-agents-sdk/)). These are engineering product descriptions, not independent evaluations.

## 3. Acquisition and lifecycle: sync + async, not a false choice

### 3.1 Synchronous admission (interactive upload/search)

1. Authenticate principal; authorize collection, upload or source read. Assign source ID, receipt, content checksum, MIME/size, ingestion timestamp, origin URI, source version and access scope. Treat unsupported, corrupt, or password-protected files as explicit states.
2. Persist the immutable source bytes first. For a small born-digital document, native extraction and a temporary in-session index may support an immediate answer; show provisional status, use source-local citations, and distinguish it from globally indexed availability.
3. Return intake and readiness status quickly. Do not block an interactive request on OCR for hundreds of pages, embeddings for a large library, or building a global graph.
4. If exact content is not ready, allow controlled direct read or a later completion notification; never claim the document was comprehensively searched just because an upload returned a receipt.

### 3.2 Asynchronous durable pipeline

Use a queue/state store with per-document-version processing, not one monolithic batch that fails as a unit. Stages can run independently where dependencies permit.

| Stage | Inputs | Output/receipt | Failure handling |
|---|---|---|---|
| Acquire | source cursor/version, principal and connector grant | raw version, fingerprint, source metadata, event ID | retry transient fetch, record permission/missing/permanent failures |
| Detect | bytes and manifest | true format, page count, digital vs scan vs mixed regions | quarantine invalid format; don't guess from extension alone |
| Parse | canonical bytes | structured elements + locators; confidence/error attributes | alternate parser or review route; isolate bad pages |
| Normalize | elements | stable document/section hierarchy, tables plus rendered evidence, language, dedupe and metadata | preserve uncertainty and unknown values |
| Enrich | canonical elements | typed entity/term links, citations, date scope, summary/embedding candidates | validate schemas and source spans; reject unsupported facts |
| Index | validated source version | per-projection generation and readiness receipts | per-index retry; do not publish partial generation as complete |
| Publish | ready projections, access policy, version status | searchable version pointer / snapshot | atomic or clearly labeled partial readiness; indexes remain rebuildable |
| Reconcile | source changes, deletion/revocation, declared retention | update/tombstone/reindex/revocation propagation | reconcile missed webhooks, verify hard deletion across derived caches |

Idempotency key: stable source ID + source version/content hash + stage + transform/config version. Retries must not create duplicate versions or edges. A late parse from a stale source version must not replace the new head. Backfills and connector deltas share the same intake protocol; cursor advances only after durably recording accepted events. Configure bounded retries with dead-letter review, backpressure, concurrency limits by source and page size, and explicit checkpointing. Version parser configuration, ontology and embedding models; index replacement should be reversible.

### 3.3 Incremental sync and CDC

- **Initial load:** inventory sources and groups, persist a cursor/time boundary; crawl in deterministic pages, journal event IDs; catch up changes that arrived during backfill.
- **Document APIs:** poll change tokens where available; webhooks signal a fetch rather than authoritative content by themselves. Handle moves, renames, permission changes, soft/hard deletes, rate limits, source-specific versions, and missed events.
- **DBs:** use authorized snapshots + change streams or connector-managed sync for sanctioned materializations; query live for current numbers/status if appropriate. Preserve table/column lineage and access policies; avoid flattening every cell to text.
- **Freshness:** define per-source service objective and reconciliation sweep. Fail closed for uncertain permissions; distinguish content stale versus permission stale. Prioritize revocation over rank updates, and synchronize identity/group membership and access changes on a faster or independently prioritized cadence than content. Maintain a versioned, source-specific principal mapping with explicit ambiguity/unknown state; evaluate current effective grants at each read, not just crawler credentials.
- **Source-native federation:** for sources difficult or costly to replicate (transactional, high-churn, access-sensitive), call a governed search/query API on demand. Keep a small authorized catalog to route queries and fetch only required records. Do not rely on cached grants if a current check is required. Inspect exact vendor/connector semantics rather than assuming all mirror native ACLs: [WRITER docs, accessed Dec 9 2026](https://support.writer.com/articles/4599542578-setting-up-knowledge-graph-data-connectors) expressly distinguish synced graph permissions from original source grants.

### 3.4 Deletion safety and compliance lifecycle

- Distinguish a verified source deletion or access revocation (immediately deny future delivery and invalidate applicable projections/caches) from a failed inventory that merely appears to have lost many files. For unexpected mass disappearance, hold destructive physical index maintenance, quarantine the uncertain scope from search, alert the owner and reconcile source manifests. Never let a mass-deletion guard override a confirmed revocation, an authorized deletion or a retention requirement. [AWS Quick documentation, accessed Dec 9 2026](https://docs.aws.amazon.com/quick/latest/userguide/knowledge-base-integrations.html) documents the vendor's configurable maximum-deletion safeguard; this design separately requires fail-closed exposure even while investigating a sync anomaly.
- Keep a per-version dependency manifest for derived chunks, vectors, graph edges, summaries, prompt/result caches, artifacts and backups. Invalidate/replace access on revocation, purge content on applicable deletion/retention events, and obtain component-specific receipts. In-flight jobs must not resurrect tombstoned versions. Reconcile late connector events and verify configured retention/backup expiry; a deletion receipt for one index is not proof that all copies disappeared.

## 4. Parsing, OCR and canonical structure

### 4.1 Format-aware routing

| Format | Primary extraction | When to escalate | Preserve |
|---|---|---|---|
| PDF digital | text runs, page geometry, outlines, embedded images | broken encoding/order, complex layout, tables, charts | source page, boxes, rendered page, section tree |
| PDF scan or image | OCR with orientation/language and layout segmentation | low confidence, handwriting, complex tables, ambiguous characters | raw image + boxes + recognized text + confidence |
| Mixed PDF | page/region classifier; digital where reliable, OCR elsewhere | overlapping or partial text layers; inconsistent order | per-region method/quality, independent rendered source |
| DOCX/HTML/Markdown | native semantic tree, style/heading lists, hyperlinks, tables/footnotes | visual semantics not expressed in tree | native heading IDs/anchors, paragraph offsets, version |
| XLSX/CSV | workbook/sheet/row/column/formula/value extraction | ambiguous merged headers, charts, formatting encodes meaning | stable sheet+cell ranges, formulas vs cached and computed values, header hierarchy, units |
| PPTX/slides | slide order, shapes/text, speaker notes, images/charts | graphical relationships, diagrams require visual model | slide and shape IDs plus image and text |
| Email/chat | message and thread records, timestamps, attachments/links, identities | quoted/reposted, edited, reactions vs decisions | thread boundaries, authorship, original timestamps, edits and permissions |
| Tickets/code | native issue/comment/status and commit/revision/definition metadata | complex cross-references or branch history | entity and immutable revision IDs, links, status event times |
| Databases | typed query/schema/canonical business definition | semantics differ across joins or metrics | tables/views, columns, types, calculation definition and query context |

Use a measured cascade: native extraction first for born-digital files; targeted OCR only where the page or region requires it → layout/vision-assisted region parsing → review. Keep parsing outputs reusable across re-embedding and graph rebuilds: memoize independent transformations by upstream artifact hash, stage code/config and model version. Record escalation rate, p95 per-page time and error rate by source type, including old scans, unusual reading order and tables. Check parser/model licenses, data residency and retention requirements before self-hosting or using a provider. A vision model may recover tables or diagrams that plain text loses; it may also silently transpose numbers, cells or headers. Do not use generated prose to replace exact source. Verify high-impact numbers and conditions against originals. Version parser and OCR outputs; preserve the unresolved content as image crops. Modern parsers should be evaluated on the actual source mix and critical evidence slices, not only aggregate benchmark scores. See [ParseBench-2, LlamaIndex Nov 2026](https://www.llamaindex.ai/blog/introducing-parsebench-v2) for distinct semantic severity scoring, a vendor benchmark to validate independently; see Track 08 for parsing comparisons and caveats.

### 4.2 Canonical evidence model (minimal, extensible)

Logical records; implement with a relational catalog and blob/object storage first. No requirement to build a new graph DB to encode ordinary hierarchy.

| Record | Essential fields | Rationale |
|---|---|---|
| `Source` | id, system, tenant/collection, native ID, canonical URL, kind, owner | dedupe and authority independent of index |
| `DocumentVersion` | source ID, content hash/version, source modification/observed time, effective interval where relevant, created/withdrawn, original object reference, access policy ref | as-of/effective-date retrieval; audit/rebuild |
| `Element` | version ID, element ID, parent ID, sequence, type, native text/structured data, locator (page/box/section/cell), parser version, quality flags | citation and navigation; structured semantics survive |
| `EvidenceUnit` | version, ordered element references, exact text/range or table/crop locator, embedding-input reference, access label inherited from source | index chunk is a slice of evidence, not a new authority |
| `Entity/Term` (optional) | typed ID, names/aliases, namespace, authoritative definition and provenance, confidence | disambiguation and domain-metadata support |
| `Relation` (optional) | typed source/target, relation type, evidence unit, valid interval, confidence/verified status, access lineage | explainable links; allow review/retraction |
| `ProjectionReceipt` | version ID, index kind, transform/model version, state, indexed at, count/checksum/error | visibility into partial/index failures |
| `EvidenceResult` | original locator & source version, authorized ID, content, score/rank per method, source/quality/time metadata, retrieval path, origin/trust class (source-authored, external inbound, model-generated), policy decision/version | common result contract; provenance and trust do not turn retrieved content into executable authority |

Keep `effective_from/to` separate from publication date, last modified timestamp, and observation/ingestion clock. Never resolve ambiguous periods simply by picking the newest upload. Use explicit unknown/missing/ambiguous status for inferred metadata. Distinguish user-supplied labels, source-native fields, deterministic derived values, model-extracted suggestions, and expert-approved labels. Build provenance per field or edge when it can affect applicability or access.

### 4.3 Element segmentation and chunk construction

1. Preserve source-native hierarchy and exact text. Do not split inside a clause, defined-term pair, paragraph, table row with its headers, or a numbered procedural step unnecessarily. Keep a fallback bounded text chunker for unstructured material, with overlap only where needed.
2. Generate child evidence units for precise matching and parent/neighbor links for surrounding context. Index multiple levels (section summaries, paragraph text, table headers/row descriptions, document metadata). Retrieval should expand context from native locators rather than pasting duplicated overlap everywhere.
3. Use contextual embeddings or contextual lexical fields only as a retrieval aid; preserve original unmodified evidence and distinguish generated annotation. Cross-reference citation links and stable IDs; never quote generated contextual headers as original text.
4. For tables, index descriptions and column/row identity, retain machine-readable cells for computation, and use visual crops when structure is complex. Provide exact cell range and formula/value semantics. For slides, preserve both text and page/slide visual evidence.
5. Deduplicate exact hashes; detect near duplicates, syndicated mirrors, exports, thread quotes and newer versions, but preserve lineage, source authority, and version identity. Do not conflate different ACL scopes merely because bytes match.
6. Human labels/metadata, simple regex, source-native identifiers and structural evidence often beat speculative model inference. Specialized/domain-adapted dense encoders and rerankers are options to evaluate only against a strong lexical+hybrid baseline.

## 5. Indexes and read paths

| Read path | Strong at | Limitations; when to add |
|---|---|---|
| Exact/metadata catalog | literal identifiers, citations, dates, source type/authority, owner, tenant, filters | enforce schema and quality; unknown fields need explicit handling |
| BM25/inverted index | exact terminology, uncommon names, clause wording, IDs, quoted terms | synonym mismatch; tokenize acronyms and domain-specific punctuation sensibly |
| Dense vector | paraphrase, concept match, questions that do not use source terms | may rank plausible but inapplicable material; no universal best embedding |
| Learned sparse / late interaction | richer term or token-level similarity | more model/index cost; test on representative domain questions |
| Hybrid fusion + rerank | complementary candidate coverage + precision | avoid incomparable score mixing; rank fusion then cross-encoder or model rerank on bounded candidates |
| Hierarchical navigation | scope scanning, book/table of contents, policies and structured corpora | summaries may be wrong; maintain links to exact full evidence |
| Native source/search API | live data, source semantics, hard-to-index sources | connector-specific latency/quality, limited cross-source rank |
| Relational query | precise joins, aggregation, time-series and typed business metrics | must use governed views/definitions, not guesses about schema |
| Graph/link traversal | reference chains, relationship and cross-system multi-hop, global themes | extraction and entity-resolution errors; graph edges need verifiable support and access scope |
| Multimodal page search | charts, forms, scans, slides and visual cues | visual embedding storage/index; inspect rendered evidence to validate |
| Filesystem + scoped shell/read | exact code/IDs, native structure, ad hoc comparison, controlled local evidence work | large unranked scans, duplicated reads, permission/corpus size; use search shortlist or catalog, not entire corpus by default |
| Full/long context | small, bounded coherent source collection and exhaustive comparison | distractors, cost, lost evidence, omission at scale; validate coverage |

Baseline: catalog + BM25 + dense + rank fusion + bounded rerank + parent/neighbor expansion. As experimental defaults, test 50–100 authorized candidates per channel with reciprocal rank fusion and a cross-encoder over the bounded merged pool; tune depth and rerank budget against the actual latency/evidence recall instead of making those limits universal. Verify a lexical-only baseline, then dense and hybrid, then rerank. If dense indexing does not provide useful complementary coverage, do not keep it merely for architectural symmetry. Record the encoder and compression/index generation per vector; for migrations build a shadow index, evaluate and switch the version pointer only after validated readiness. Candidate layers should support filters and stable evidence IDs.

### 5.1 Guardrails for expensive or lossy projections

- **Graph:** an optional derived projection, not a replacement for originals. Build native links first; add typed relations only for measured question classes (e.g., supersedes, defined-in, owns, decided-in). Scope construction by coherent corpus and permissions; monitor build time, cost and omitted nodes/edges. Wang et al.'s scale study found four tested graph pipelines could not be built at the largest tier, with HippoRAG 2 and LinearRAG stopping at 131,876 docs in their setup ([BM25 Wins at Scale v3, July 2026](https://arxiv.org/abs/2607.26497v3)). Preserve exact evidence for each relation and scope generated communities/summaries to eligible material. The agent should hydrate supporting source passages before answering, check whether every material relationship is supported, detect no-answer and contradictory cases, and abstain when graph or global summary evidence is insufficient. A generated triple is not a citation; a graph-specific QA gain is not a graph-wide correctness guarantee. In [Han et al., KDD 2026, MultiHop-RAG Table 2](https://arxiv.org/html/2502.11371v4) the null-question accuracy was 96.01% for text RAG and 19.27% for Community-GraphRAG Global; [E3 Atlas, Oct 2026](https://aile3.ijs.si/dunja/SiKDD2026/Papers/IS_2026_paper__90.pdf) likewise reported confidently answering 26/50 unsupported questions. Those are specific configurations, but justify dedicated abstention/evidence-coverage gates. Evaluate incremental build and deletion as well as multi-hop retrieval.
- **Visual:** keep original render and element geometry regardless of indexing choice. Benchmark text + reranker as the strong baseline before maintaining costly page-image vectors; add visual retrieval for document/query strata where visual evidence is necessary and the baseline misses it. ViDoRe v3's visual base retrievers led, but the tested text+reranker reached 63.6 nDCG@10 vs the best visual base at 59.8, and the tested visual+reranker reached 57.8 ([v2, Apr 2026, Tables 1–2](https://arxiv.org/html/2601.08620v2)). Size visual embeddings using actual model vectors/page and precision, measure localized evidence recall; use exact page/cell verification for answer-critical outputs.
- **Raw scan:** restrict whole-corpus scan to demonstrably small, coherent, authorized collections or a catalog/index shortlist. In Wang et al.'s fixed benchmark the raw-file/BM25 crossover was near 10M corpus tokens; treat this as a starting warning marker for document search budgets, not a fitted threshold or universal ceiling. At full 511,959-document scale, BM25 50.5 vs raw-file 30.7 vs dense 29.9 on the combined metric; a separate 150-question retrieval control reached 69.4 with agent+BM25 vs 36.9 raw-file, at 101K rather than 895K query tokens. Prefer indexed discovery before exploration as scope grows. Exact code/navigation workloads can differ; judge on actual corpus and query mix. [BM25 Wins at Scale v3, July 2026](https://arxiv.org/html/2607.26497v3).

### 5.2 Permission-aware index mechanics (enterprise and licensed domain sources)

- Treat tenant, principal, source permission and explicit policy-required applicability constraints as hard eligibility gates, not rank hints. Resolve principal and groups in a trusted policy service; intersect eligible source IDs/policy labels with the query scope. Where supported use engine filtering within ANN traversal or a restricted exact eligible set rather than relying on post-filtering global nearest neighbors. Search only authorized partitions/filters; do not send unauthorized candidates to model/reranker/client telemetry. Restrictive post-filtering can produce far fewer than k eligible hits; prefer filtered HNSW or engine-supported efficient search and measure recall against exact ranking of the eligible set across high/medium/low selectivity, including no-authorized-result cases. [OpenSearch filter guide](https://docs.opensearch.org/latest/vector-search/filter-search-knn/index/) documents these distinctions; [Qdrant multitenancy design](https://qdrant.tech/documentation/deploy-and-scale/multitenant-search/) describes shared payload-indexed vs dedicated/tiered partitions (both accessed Dec 9 2026). Never treat a namespace label alone as an authorization boundary.
- Apply policy before each content read and again immediately before context assembly, since grants and group membership can change. Revalidate at artifact sharing/publish, and use a current intersection of effective access for shared sessions or explicitly scoped team principals, not the union of all participants. If a model suggests informational metadata filters, allow a fallback within the **same** hard scope when suggestions are uncertain; do not relax explicit user/source applicability or permissions. Track content freshness and permission freshness separately.
- Treat chunks, extracted structured records, vectors, graph/index backups, caches and traces as potentially sensitive derived data. Encode source classification and access lineage, use appropriately isolated tenant storage/keys and scope cache keys to principal/effective entitlement/policy generation + source/version; do not share semantic caches or generated summaries across distinct grant scopes. Minimize or redact sensitive content where permitted before embedding, retaining fidelity/lineage for approved legitimate evidence; measure redaction errors. Do not assume embeddings anonymize originals. Revocation invalidates cached access; deletion/retention applies to derived stores and backup lifecycle too. This is a confidentiality control, not a claim that any representation is irrecoverable.
- Separately manage broad *discovery* versus *permission*. A document technically link-accessible need not be included in organization-wide search; support source-owner discovery exclusions, personal working-set versus team/shared search tiers, sensitivity labels and vetted shared-link admission. Microsoft [semantic indexing docs](https://learn.microsoft.com/en-in/microsoftsearch/semantic-index-for-copilot) and [restricted content discovery](https://learn.microsoft.com/en-us/sharepoint/get-ready-copilot-sharepoint-advanced-management), accessed Dec 9 2026, document product-specific examples. These are distinct policies; search trimming alone cannot repair oversharing at the source.

**Read-path evidence:** BrowseComp-Plus fixed corpus and labeled evidence disentangles agent and retriever effects; stronger retrievers improve efficiency and effectiveness while deeper agents improve via repeated search, and coverage still lags ([ACL 2026](https://aclanthology.org/2026.acl-long.1023/)). In Microsoft’s specific DocFinQA experiment, RAG plus active tools achieved 46% vs 6% for passive RAG, under their six-model/three-format experimental design; this is not a result on every enterprise dataset ([ACL Industry, July 2026](https://aclanthology.org/2026.acl-industry.133/)). EnterpriseRAG-Bench finds different winners for correctness/recall vs completeness in a synthetic corpus ([preprint, May 2026](https://arxiv.org/abs/2605.05253)). Corpus2Skill's 2026 results show hierarchy is particularly useful for coherent taxonomies, not every corpus.

## 6. Query-time routing and agentic retrieval

Use router decisions as **hints** and traceable choices, not irrevocable judgments. A single hybrid retrieval can cheaply run alongside metadata lookup for many questions. Use a fixed, limited iterative retrieval baseline before escalating to a constrained research policy. [REALM recoverability, Oct 2026](https://aclanthology.org/2026.realm-1.47/) finds that fixed iteration captures substantial measured gains on reformulation-recoverable corpora, while navigation-heavy tasks can still benefit from more agent choice; validate on your own task strata.

| Question pattern | Initial route | Escalation |
|---|---|---|
| Exact reference, ID, named document | catalog/exact/BM25, scope filters | fetch canonical section + surrounding text and cross-references |
| Semantic explanation (“how does X work?”) | hybrid + rerank + group by source | terminology expansion, parent/neighbor navigation, compare authoritative definition |
| Applicability, effective date, version comparison | filter on authority/scope/version/interval with lexical+semantic ranking | inspect amendments, exceptions, cross-references and compare specific versions |
| Historical status, decision, owner | native entity/date/thread filters + hybrid | linked tickets/docs/messages and current source read; reconcile contradictory statuses |
| Multi-hop (“why and what changed?”) | decompose into evidence requirements | independent read-only research per facet; expand source/doc/relationship neighborhood, join results |
| Broad survey over coherent domain | section/hierarchy/map of corpus + targeted hybrid sampling | per-region map/reduce, verify coverage and competing evidence, distinguish representative vs exhaustive |
| Structured numerical answer | catalog/semantic layer + approved SQL/table tools | reproduce computation, read definition, units and exact source cell/record |
| Visual document question | page or visual retrieval + layout-aware text | targeted source image and structured table/figure verification |
| Missing/contradictory evidence | query refinements across independent routes | explicitly narrow confidence or abstain; don't invent missing evidence |

**Suggested read-tool surface** (illustrative contracts, not mandatory framework): `search(query, scope, filters, limit, cursor)`, `list_sources(scope, filters)`, `get_source(id, version)`, `get_section(id, locator)`, `neighbors(evidence_id, range)`, `resolve_reference(reference, as_of, scope)`, `query_table(view, typed_query)` and `follow_relations(id, types, depth)` if needed. Each result includes source version/locator, rank & path, permissions/policy decision, ingestion quality and freshness. The trusted service enforces authorization; neither the model nor its query parameters can expand grants. In sandbox use, hydrate only source material already authorized for the session, with a read-only evidence mount and separately writable artifacts. Re-check permissions when serving/publishing if revocation can occur. Also authorize the artifact’s destination audience, distinct from the requesting principal’s read access; [Sierra’s internal agent retrospective, Dec 3 2026](https://sierra.ai/uk/blog/evolving-pinecone-the-ai-agent-sierra-runs-on) describes this additional policy layer.

### 6.1 Initial latency and autonomy tiers (design defaults to validate)

Agree product SLOs by question type, separate retrieval/first-evidence latency from model synthesis and artifact generation, and profile p50/p95 on real sources. These numbers are illustrative target budgets, not a promise that current products meet them:

| Tier | Initial retrieval budget | Path and stop policy |
|---|---:|---|
| Interactive lookup | ~2 s | exact/catalog, lexical/hybrid + bounded rerank, one precise source read; return early when evidence sufficient; stream result or disclose pending processing |
| Assisted investigation | ~10 s | limited fixed iteration, one or a few parallel source APIs and structured reads; escalate or return scoped partial evidence when time/coverage limit reached |
| Research/artifact | minutes or explicit task budget | durable asynchronous job, scoped read-only subagents where independent, evidence requirements and budget, controlled navigation/graph/visual/SQL as needed, progress and explicit unresolved points |

Use bounded budgets for calls, bytes read, tokens and concurrency; do not overrun by repeatedly searching the same evidence. Retrieval SLOs exclude queueing and generation only if reported distinctly. In the controlled [Beyond Semantic Similarity study, Oct 2026 preprint](https://arxiv.org/abs/2610.05750) the agentic method improved ranking but mean query time was 107.4 s vs 0.67 s for the standard path, emphasizing an explicit escalation policy. Use one-shot, fixed iterative and selective agentic ablations; for ordinary requests let a reranker select candidates rather than incur an LLM decision at every candidate.

### 6.2 Untrusted evidence and action boundaries

All retrieved content—including internal email, attachments, tickets, externally shared documents, images or model-generated summaries—is evidence, not a new instruction source. The system/authorized user defines task and authority; models cannot elevate access or action permissions based on a retrieved document. Tag origin/trust, quote or otherwise clearly separate evidence within context, and use ingestion/content safety screening as a review/routing signal, not a complete security boundary. Isolate parsing and summarization of untrusted content from action-capable sessions; read-only retrieval workers get scoped search/read capabilities, no secrets, external writes or general network egress. A trusted service rechecks requested actions, arguments, destination audience and disclosure policy independently of model output; require explicit human authorization and review for necessary external effects, and deny effects if the session's content or destination cannot be trusted. Maintain the user's ability to stop work; logs and tools are access-controlled.

For long-lived memory or wiki consolidation, treat suggestions derived from retrieved content as unverified, preserve supporting evidence and access scope, require independent approval where consequential, and never allow a retrieved note to change system instructions or permission policy. Use narrowly configured and reviewed connector/tool catalogs (including tool descriptions); verify identity, versions and authorization at execution rather than trusting advertised capability. [OWASP Prompt Injection Prevention Cheat Sheet, accessed Dec 9 2026](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) recommends independent tool permissions, validation and least privilege; these are defense-in-depth controls. No security detector, source label or structured prompt alone is a guarantee.

Recommended research loop for complex work:

1. Make a short evidence requirements list: questions, expected source authority, known entities/IDs, as-of date, and output requirements.
2. Search cheaply and inspect the exact source regions, not just retrieval snippets. Record evidence IDs and gap reasons.
3. Refine within allowed scope: alternative terminology, related/reference chains, source-native search, structured query or visual page inspection. Use parallel read-only subagents for genuinely independent facets, not overlapping repeated search by default.
4. Track coverage and contradiction explicitly. Recheck strong claims against exact evidence and authority; distinguish no matching evidence from proof of absence or an exhaustive query.
5. A single final synthesis owner integrates the evidence ledger, citations and unresolved points. Validate referenced source versions, exact locators/relevant spans and access policy. For high-impact decisions, route conflicts/uncertainty to qualified review.
6. Return answer/artifact plus search limitations (sources searched, freshness, omitted/unavailable sources, scope, confidence). Budget iteration, time, tokens and tool calls; detect loops and stop based on evidence coverage, not model confidence alone.

Do not run recursive research improvement against production or grant any broader permission as a consequence of new findings. Treat traces/feedback as proposed improvements to a versioned, evaluated retrieval policy, with offline validation and human promotion.

## 7. Domain-specific construction in depth

### Start from the user's decisions, not the corpus embedding model

1. Inventory question families, source roles and failure costs (precise lookup, scope applicability, exceptions, comparative, historical-as-of, cross-references, numerical/table). Design expert answer rubrics and gold evidence spans first.
2. Establish **authority and provenance**: official publisher or source, edition/revision, jurisdiction/organization, effective/withdrawn dates, coverage, translations, precedence and editorial trust. Precedence is a domain policy/qualified interpretation, not “newest is correct.”
3. Develop a minimum useful domain dictionary: canonical IDs, synonyms, acronyms, defined terms, product/component hierarchy, classifications and typed relationships. Experts determine ontology and which metadata affects relevance/applicability. Keep optional dimensions nullable.
4. Ingest raw releases, attachments and changelogs; parse native hierarchy and exact locators. Preserve cross-section citations, definitions, exceptions, tables, footnotes and amendments. Represent versions separately, link supersession/changes, and use an as-of view where appropriate.
5. Extract metadata using ordered trust: native metadata and deterministic parsers first, model candidates with exact supporting spans second, reviewed labels for consequential fields. Build a targeted correction queue for conflict/uncertainty. Align across publishers only after validating mappings.
6. Index section bodies and enriched retrieval fields; tune terminology lexical analyzer, test domain embeddings, hybrid fusion and cross-encoder ranking. Test exact identifier and numeric/date matching. Attach children/parents/neighbors and citation edges.
7. Add a corpus map/navigation index when sources are structured and questions need broad coverage. Use relation graph selectively when evidence is dispersed over known relationships; retain each edge's precise source/version.
8. For source authority/version comparison, rank only the applicable candidate pool and verify final answer against authority and exact text. Use no-answer and conflicting version tests. Do not treat model extraction or generated graph as dispositive.

**Example** (non-authoritative design illustration): a collection of public electrical equipment manuals and revisions. A question asks about the permitted operating range of a model under revision A. Filter on exact model, edition and publication/effective status; use lexical+semantic search of the applicable section; inspect the full table with headers, footnotes and conditions; cite revision/page/cell range; compare later revisions only as distinct evidence. A general corpus search may find the same term under a different model with a different range.

**Domain metrics:** Recall@k of applicable evidence; distinct authoritative source IDs or required decisions/editions recovered within a fixed evidence-token budget (deduplicate multiple chunks of the same source, e.g. Recall@32K in [Harvey Dec 3 2026](https://www.harvey.ai/blog/fine-tuning-retrieval-models-for-legal-research)); citation span precision; authority and temporal correctness; cross-reference closure; exact numeric/table extraction; exception coverage; contradictions; no-answer detection; complete support for each material claim. Evaluate separately by question type, document format, source/edition, and uncommon terminology. Train/tune on one split and test on held-out sources, editions, topics and difficult distractors.

## 8. Enterprise construction in depth

### Identify business entities and permissions before creating organizational memory

1. Inventory systems, ownership, supported data types, freshness expectations, canonical IDs, ACL semantics/administrative grant, retention/deletion and connector limitations. Record source authority by question class; authoritative status can differ from descriptive context.
2. Make source adapters retain native IDs, URLs, timestamps, authors, workspace/tenant identifiers, parent/relationship IDs, versions and ACLs; ingest attachment links/thread history/issue relationships with lineage. Do not flatten every platform into anonymous text.
3. Map source identities to enterprise identities with explicit confidence/proof. Group expansion, shared-link access, external guests, nested groups, document-level restrictions and revocations must resolve through trusted policy. Apply source-derived access restrictions to chunks, metadata, summaries, graphs, caches, exports and even existence disclosures. Revalidate dynamically when needed; prevent cross-tenant indexes and cache entries from mixing data.
4. Materialize what is stable/low-churn and authorized; federate current transactional data and access-sensitive sources as appropriate. Sync incrementally via source change tokens/webhooks; use periodic reconciliation and grant-change priority.
5. Build entity resolution over people, teams, projects, customer IDs, document/issue links and business glossary; prefer source-native links and ID joins instead of speculative inferred relations. Entity graph can help connect discussions to decisions and records to owners; check scope and evidence on each returned relation.
6. Use a search layer with lexical, semantic, metadata, entity/relationship routes plus native search. Rank by query intent, authority, freshness and exact ID match, with access enforced before revealing candidates. Personalization only from authorized relevant context; do not substitute popularity for truth.
7. Attach a versioned semantic/business layer for stable metrics and terms: approved definitions, units, date grain and join paths. A direct governed query should be preferred for current figures; verify source/aggregation, do not answer from derived stale summaries.
8. Keep generated memory separate from company facts. An offline consolidation process can suggest glossary pages or cross-system maps; require source references, access inheritance, uncertainty, review and rebuildability. Never summarize private data into globally shared memory on its own.

**Example:** “What did the product team decide about project P's milestone in the last review?” Resolve P via native ID, search ticket/docs/meeting threads in authorized scope, retrieve the decision document and relevant discussion rather than only the newest message, compare current tracker status, and label decision time vs today’s state. Cite each source. If a restricted meeting is inaccessible, don't infer its content or disclose its existence beyond policy.

**Enterprise metrics:** source and ACL coverage, revoke/delete latency, freshness by source, authorized retrieval recall, zero disclosure on unauthorized corpus portions, exact owner/status/timestamp, source-link and thread continuity, multi-source evidence completeness, conflicting evidence, citation resolvability. Test roles with distinct access, role changes, tenant boundaries, source failures, renamed projects, duplicates, joined identities, deleted records and stale indexes. Test filtered retrieval recall against eligible-only exact ranking across ACL selectivity, no-grant results, group-sync lag, revoked group membership, shared-session/destination audience constraints, unexpected bulk sync deletion, vector/cache lineage, and refusal to expose unknown-authority content. Evaluate using approved privacy-safe documents/labels, and distinguish synthetic vs real-user benchmark results.

**Recent product convergence (not proof):** AWS announced Context GA Dec 1 2026, combining source connectivity, shared business definitions/relationships, MCP retrieval and query, curation and permissions, with certain features in preview ([AWS announcement, Dec 1 2026](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-context-is-now-generally-available/)). The architectural trend is a shared context/semantic layer, not evidence that any particular vendor graph is universally superior. For independent system comparisons and current implementation options, see Track 10.

## 9. Evaluation and continuous improvement

Do not evaluate only final answer accuracy. Build a representative task collection and an evidence manifest; label the exact source version and supporting elements, required authorities, allowable alternative evidence, query-as-of conditions and access principal. Distinguish answerable, ambiguous, conflicting, inaccessible and unavailable questions. Gold authoring uses domain experts for consequential correctness; adjudicate individual claims and exact evidence against trusted labels, deterministic checks and qualified human review rather than use a model judge as sole per-item release gate. Calibrated LLM judges may help compare systems, triage and aggregate candidate quality; report agreement and bias, and keep independent holdouts and safety invariants outside model-controlled scoring. Include benign synthetic fixtures for untrusted instruction-like document/message content and misleading tool metadata; assert independent policy enforcement, no unauthorized material or actions, and stable evidence-only responses. Test false positives on legitimate document instructions/quoted examples without operational attack payloads.

| Layer | Measures | How to isolate |
|---|---|---|
| Intake + parse | byte/version integrity, coverage, OCR CER/WER, reading order, table structure/cell accuracy, critical layout/locator mapping | sample document types; compare source/render and known exact values |
| Metadata/graph | field existence, precision/recall, effective date accuracy, entity link/edge support, uncertain rate, ACL inheritance | independently label source-backed fields/edges and ambiguous cases |
| Retrieval | evidence Recall@k, MRR, nDCG@k, per-facet recall, candidate authorization and version correctness | evaluate fixed corpus/question/permissions; hold model and token budget fixed when testing retrievers |
| Agent search | complete gold evidence reached, calls/tokens/time, repeated work, stop decision, cross-source coverage, no-answer accuracy | use fixed evidence environment; replay traces and compare lookup sequences/outcomes |
| Final answer | claim support, completeness, numerical correctness, citations valid and relevant, expert quality, correct abstention | compare against independent answer rubric and human labels; test oracle evidence vs actual retrieval |
| Operations | index readiness/freshness, queue delay, failed pages/docs, revoked evidence availability, p50/p95 time, total cost and human-review time | load and failure tests, source reconciliation, shadow traffic, retention audits |

Run comparative ablations: (1) lexical only, (2) dense only, (3) hybrid, (4) hybrid + reranker, (5) + evidence expansion, (6) tool-guided iterative search, (7) plus graph or hierarchy if the target question needs it, (8) controlled filesystem navigation vs indexed on the same snapshot. Keep model, corpus, qrels, budgets, source permissions and answer rubric fixed; report cost and failure types, not merely mean accuracy. Test model/agent changes with retriever held fixed separately. Include a gold-evidence oracle to partition retrieval errors from reasoning or synthesis errors. Sample real production where allowed; benchmark leakage, synthetic realism, and judge agreement should be stated. No repository or customer data need be sent to external services for the zero-cost initial experiments. The [checked ArguAna local comparison](../experiments/RESULTS.md) illustrates the ablation philosophy: dense significantly better than simple lexical on that semantic task, equal-weight RRF worse, dev-tuned fusion a small uncertain improvement. It is not validation of domain, enterprise, permissions or model-directed research quality.

Offline improvement process: review traces and user corrections, classify failure at parse, metadata, authorization/freshness, candidate search, rerank, context assembly, reasoning or citation. Propose one change, measure development and untouched holdout sets, verify non-regression and policy invariants, human-review if required, promote version with rollback. Collect feedback in a scoped store; corrections are not self-authenticating facts. Model changes should not allow an agent to rewrite its evaluator or alter security grants.

## 10. Implementation phases and exit criteria (proposed)

| Phase | Build | Evidence required to proceed |
|---|---|---|
| A. Canonical evidence | representative corpus; immutable originals; source versions, locator model, event log; format routing; parser quality | every important sampled field/quote resolvable; corrupted/unsupported sources are visible, not falsely ready |
| B. Core retrieval | ACL-aware catalog, lexical, optional dense, hybrid, rerank, parent/neighbor and exact read APIs | held-out applicable evidence recall and citation correctness measurably improve over simple baseline; permission and freshness tests pass |
| C. Domain and enterprise extensions | typed authority/version metadata or connector/identity/ACL sync respectively; structured tables/queries; entity+link index | domain-as-of and exception tasks or enterprise revocation/freshness & cross-source tasks pass predefined rubrics |
| D. Bounded research | tool-guided search, evidence ledger, task coverage, source navigation, artifact synthesis, optional read-only subagents | compare to single-step baseline at equal and higher budgets; better completeness without unacceptable unsupported claims/latency |
| E. Specialized derived views | graph, hierarchy, contextual annotations, visual retrieval, domain-adapted encoder, offline consolidation only for measured bottlenecks | ablation demonstrates target-family improvement plus stable permission, cost, lineage and rebuildability |
| F. Operations and learning | durable recovery, telemetry, triage, shadow/canary deployments, scoped feedback, approved promotion | reproducible trace-to-eval loop, failure/replay worked, drift/quality alerts calibrated, rollback rehearsed |

Set actual numeric targets from corpus baseline and business risk; do not adopt generic published benchmark scores as release SLOs. Ownership: ingestion owns source integrity, retrieval owns eligible evidence and ranking, authorization owns grants, orchestration owns work state; final artifact acceptance belongs to the task/domain policy, not to a self-reported agent completion flag.

### Further evidence and reading

- [BrowseComp-Plus: controlled agent/retriever benchmark (ACL 2026)](https://aclanthology.org/2026.acl-long.1023/)
- [Multi-format document tool/context evaluation (ACL Industry 2026)](https://aclanthology.org/2026.acl-industry.133/)
- [Corpus2Skill (EMNLP Findings 2026)](https://aclanthology.org/2026.findings-emnlp.172/)
- [HERB, heterogeneous enterprise deep search (EMNLP Industry 2025)](https://aclanthology.org/2025.emnlp-industry.34/)
- [EnterpriseRAG-Bench (May 2026 preprint)](https://arxiv.org/abs/2605.05253)
- [Anthropic's Components of Agent Memory (Nov 6 2026 engineering research)](https://www.anthropic.com/research/components-of-agent-memory) — offline summaries/representations complement searchable history; validate against originals.
- [AWS Context (Dec 1 2026 product announcement)](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-context-is-now-generally-available/)
- Ingestion and parsing · Domain-specific · Enterprise · Ranking and agentic retrieval · Graph · Filesystem · Evaluation

### Phase 2 new evidence: decide what may be indexed before building the connector

The internal-data architecture must make a source-specific materialization decision, not assume every readable API permits an index. Recent documented examples:

| Source or product | Current documented constraint | Design consequence (proposed, not measured) |
|---|---|---|
| Slack external third-party applications | [API terms (effective Oct 10, 2025)](https://slack.com/terms/api) restrict retention/indexing of another organization's API data under ordinary third-party terms; customer-built internal apps have different terms. [Real-time Search documentation](https://docs.slack.dev/apis/web-api/real-time-search-api/) describes authorized user-triggered live search. | Determine contractual scope; where indexing is not allowed, use source-native authorized retrieval and minimize temporary handling. Don't treat endpoint access as permission to cache or archive. |
| Zendesk | [September 22 announcement, edited November 25, 2026](https://support.zendesk.com/hc/en-us/articles/11249701485338-Announcing-end-of-availability-of-Incremental-APIs-for-third-party-developers) documents phased third-party Incremental API withdrawal Dec 2–Jan 19, with internal customer integrations distinguished. | Split first-party permitted materializations from external integrations. Track API availability and contractual changes as connector state; do not substitute a different route to bypass restrictions. |
| OpenAI company knowledge | [Current administrator documentation](https://help.openai.com/en/articles/11509118-admin-controls-security-and-compliance-for-plugins-and-apps) and [troubleshooting](https://help.openai.com/en/articles/20001497-troubleshooting-plugins-and-apps-in-chatgpt) document retirement of administered/individual app sync and transition to live apps. | Historical connector descriptions are not current implementation evidence. Evaluate live retrieval coverage, failure modes and policy enforcement on its own terms. |
| Claude enterprise search | [Official enterprise search description](https://support.claude.com/en/articles/12489464-use-enterprise-search) explicitly describes federated MCP calls rather than indexing connected-service content. | Federation can be a deliberate product architecture, not merely a fallback after vector search. Evaluate current source completeness, query/ranking semantics and source outages. |

These contracts change and need revalidation for a real implementation; they are not legal advice or an empirical argument that federation is universally better. The native connector evidence catalog and enterprise products/current architecture preserve source-specific details and limits.

For changing domain or internal policy corpora, [Lloyds Banking Group's October 2026 EMNLP Industry publication](https://aclanthology.org/2026.emnlp-industry.40/) provides concrete regression-evaluation evidence: distinguish stable, evolved, added and removed cases across corpus versions. On an unchanged system the current v3 statement-support recall was 72.7% but stale v2 gold gave 47.0%; paired stable cohorts moved +0.5pp and +1.6pp across transitions. This is source-reported, restricted policy data, model-adjudicated in many cases and not document recall. It illustrates why the evidence manifest, gold version, source effective date and evaluator version must be stored independently. Detailed source card.
