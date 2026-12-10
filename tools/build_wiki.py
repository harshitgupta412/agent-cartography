#!/usr/bin/env python3
"""Build the offline wiki from the public evidence JSONL using Python 3.10+."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlsplit


ROOT = Path(__file__).resolve().parents[1]
WIKI_PAGES = (
    ("overview-preview.html", "Overview"),
    ("catalogue.html", "Catalogue"),
    ("reviewed-findings.html", "Reviewed findings"),
    ("agent-access.html", "Agent access"),
)
STATUS_LABELS = {
    "source-checked": "Source checked",
    "qualified": "Qualified on review",
    "corrected": "Corrected on review",
    "citation-only": "Citation only",
}
REVIEWED_STATUSES = {"source-checked", "qualified", "corrected"}
TOPIC_GROUPS = (
    (
        "Agent architecture and harnesses",
        "How agents plan, use tools, hand work off and recover from interruptions.",
        ("architecture", "harness", "harness-and-software-dev", "organization-swarms", "teams"),
    ),
    (
        "Context, memory and improvement",
        "What agents retain, how they retrieve it and how their behavior improves.",
        ("context", "memory", "agent-learning", "agent-improvement", "improvement-training"),
    ),
    (
        "Corpus and ingestion",
        "How domain authority, enterprise permissions and document structure travel with evidence.",
        ("domain-corpus", "enterprise-corpus", "ingestion", "document-parsing", "connector-lifecycle-source-semantics"),
    ),
    (
        "Retrieval and knowledge delivery",
        "How search, indexing, reranking and curated wikis serve people and agents.",
        ("retrieval-methods", "indexing-systems", "wiki", "wiki-construction", "graph-structured-wiki"),
    ),
    (
        "Evaluation and benchmarks",
        "What each harness measures and which conditions bound a reported result.",
        ("evaluation", "agent-benchmarks", "retrieval-evaluation", "evaluation-systems", "retrieval-benchmarks"),
    ),
    (
        "Tools, runtime and access",
        "How an execution environment scopes tools, credentials and the effects an agent can commit.",
        ("agent-access", "runtime", "tools", "runtime-sandboxes", "tools-skills"),
    ),
)
SYSTEM_STEPS = (
    ("Corpus", "Preserve authority, version and source locator.", ("domain-corpus", "enterprise-corpus", "ingestion")),
    ("Retrieval", "Find and rank evidence for the task.", ("retrieval-methods", "retrieval", "indexing-systems")),
    ("Agent harness", "Manage context, tools, execution and review.", ("harness", "architecture", "context")),
    ("Evaluation", "Verify the evidence, answer and external effect.", ("evaluation", "evaluation-systems", "agent-benchmarks")),
)
ACCESS_STEPS = (
    ("Identify", "Bind the run to its workload, requester and task."),
    ("Delegate", "Scope the grant to an action, resource and expiry."),
    ("Constrain", "Limit tools, data, filesystem and network access."),
    ("Authorize", "Check current rights and the requested effect."),
    ("Commit", "Use a scoped credential and record the operation."),
    ("Verify", "Reconcile the expected and observed effect."),
)
ACCESS_PROFILES = (
    ("Research", "Read approved sources and draft findings.", "Read-only connector and source permissions."),
    ("Implementation", "Edit the assigned change and run tests.", "Repository-scoped identity and isolated runner."),
    ("Review", "Inspect a change and its verification evidence.", "Independent read access and scoped receipts."),
    ("Release", "Apply a particular reviewed change.", "Approval bound to the artifact, environment and effect."),
)
FEATURED_BENCHMARKS = (
    "f0c52c2bd80f046d82484de3",  # WikiLoop / AuthTrace
    "7ea0779d0c44264a70b9e793",  # SearchWiki / ViDoRe v3
    "5657cf28a4d074cd6ba7d81e",  # LLM-Wiki / Retrieval as Reasoning
    "b922331abb1e99794be7c42a",  # Progressive Disclosure
    "d4a0b0ffa6a12362718de5a5",  # Wiki Live Challenge
    "edbd08ef215c29a27ced5cc5",  # SudoBench
)
SUDOBENCH_ID = "edbd08ef215c29a27ced5cc5"
SUDOBENCH_COMPARISON = (
    ("No context", 5.8),
    ("Source only", 20.1),
    ("Scopes only", 45.9),
    ("Source and scopes", 49.3),
)


STYLE = """
:root{
  color-scheme:light;
  --bg:#f8f7f3;--paper:#fff;--soft:#efede6;--line:#dcd8cc;
  --ink:#22251f;--muted:#50584d;--accent:#25583f;--accent-bg:#e9f0e8;
  --hero:#183a2c;--hero-text:#fffdf4;--hero-muted:#d1e1d5;--hero-line:#5f7d6b;
  --warn:#775019;--warn-bg:#fbefd4;--fixed:#41478b;--fixed-bg:#eeedfa;
  --radius:14px;--copy:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  --display:Georgia,"Times New Roman",serif
}
@media(prefers-color-scheme:dark){
  :root{
    color-scheme:dark;
    --bg:#131813;--paper:#1d241d;--soft:#272e25;--line:#414b3f;
    --ink:#f5f3e8;--muted:#c0cabd;--accent:#afd9b9;--accent-bg:#29382d;
    --hero:#233f2f;--hero-text:#fffdf4;--hero-muted:#d5e5d8;--hero-line:#708c78;
    --warn:#f4ca7b;--warn-bg:#47351e;--fixed:#e0deff;--fixed-bg:#383752
  }
}
*,*::before,*::after{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.6 var(--copy)}
a{color:var(--accent);text-underline-offset:.19em}
a:hover{text-decoration-thickness:2px}
:focus-visible{outline:3px solid var(--accent);outline-offset:4px}
h1,h2,h3,p{margin:0}
h1,h2{font-family:var(--display);font-weight:500;line-height:1.12;letter-spacing:-.025em}
h1{font-size:clamp(2.5rem,6.5vw,5rem)}
h2{font-size:clamp(1.65rem,3vw,2.35rem)}
h3{font-size:1.12rem;line-height:1.35}
p+p{margin-top:.65rem}
main,footer,.site-nav{width:min(1120px,calc(100% - 2rem));margin-inline:auto}
main{padding-block:1.8rem 3rem}
footer{display:flex;justify-content:space-between;flex-wrap:wrap;gap:.6rem 1.2rem;border-top:1px solid var(--line);padding:1rem 0 2rem;color:var(--muted);font-size:.88rem}
.site-header{border-bottom:1px solid var(--line)}
.site-nav{display:flex;align-items:center;justify-content:space-between;gap:.6rem 1.5rem;flex-wrap:wrap;padding-block:.65rem}
.site-nav ul,.inline-links{display:flex;align-items:center;gap:.35rem .85rem;flex-wrap:wrap;list-style:none;padding:0;margin:0}
.site-nav a{display:inline-block;color:var(--ink);text-decoration:none;padding:.35rem .1rem;border-bottom:2px solid transparent}
.site-nav a:hover,.site-nav a[aria-current=page]{color:var(--accent);border-color:currentColor}
.site-nav li{font-size:.9rem}
.site-nav .wordmark{font-family:var(--display);font-size:1.2rem;letter-spacing:-.025em}
.skip{position:absolute;inset:1rem auto auto 1rem;transform:translateY(-200%);z-index:1;background:var(--paper);padding:.6rem .9rem}
.skip:focus{transform:none}
.hero{background:var(--hero);color:var(--hero-text);padding:clamp(1.4rem,5vw,3.65rem);border-radius:var(--radius)}
.hero p{color:var(--hero-muted)}
.hero-intro{max-width:38rem;margin-top:.8rem;font-size:clamp(1rem,2vw,1.17rem)}
.hero .actions{display:flex;flex-wrap:wrap;align-items:center;gap:.65rem 1.1rem;margin-top:1.3rem}
.hero a{color:var(--hero-text)}
.hero a:focus-visible{outline-color:var(--hero-text)}
.hero .primary{display:inline-block;background:var(--hero-text);color:#183a2c;border-radius:.45rem;padding:.55rem .9rem;text-decoration:none;font-weight:700}
.hero .primary:hover{background:#e9f0e8;text-decoration:underline}
.hero-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem 1rem;border-top:1px solid var(--hero-line);padding:1rem 0 0;margin:1.5rem 0 0}
.hero-stats div{display:flex;flex-direction:column;min-width:0}
.hero-stats dt{color:var(--hero-muted);font-size:.86rem;line-height:1.35}
.hero-stats dd{order:-1;font-family:var(--display);font-size:clamp(1.45rem,4.6vw,2.4rem);line-height:1.12;margin:0 0 .22rem}
.stack{display:grid;gap:1rem;margin-top:1rem}
.panel{background:var(--paper);border:1px solid var(--line);border-radius:var(--radius);padding:clamp(1rem,3.1vw,1.75rem);min-width:0}
.panel>.intro,.page-lead{color:var(--muted);max-width:49rem;margin-top:.55rem}
.page-head{margin-bottom:1.15rem}
.page-head h1{font-size:clamp(2.35rem,5.2vw,4rem)}
.page-lead{font-size:1.05rem}
.section-title{margin-bottom:.65rem}
.two-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}
.flow{list-style:none;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.7rem;margin:.9rem 0 0;padding:0}
.flow.access{grid-template-columns:repeat(3,minmax(0,1fr))}
.flow li{min-width:0;background:var(--accent-bg);border:1px solid var(--line);border-radius:.6rem;padding:.75rem .8rem;position:relative}
.flow li:not(:last-child)::after{content:"";position:absolute;inset:50% -.36rem auto auto;width:.38rem;height:.38rem;border:solid var(--accent);border-width:1px 1px 0 0;transform:translateY(-50%) rotate(45deg)}
.flow.access li:nth-child(3)::after{display:none}
.flow strong,.flow a{display:block;margin:0 0 .15rem;font-weight:700}
.flow p,.meta{font-size:.9rem;color:var(--muted)}
.topic-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 1.4rem;margin-top:.8rem}
.topic-grid article{border-top:1px solid var(--line);padding:.9rem 0;min-width:0}
.topic-grid p{margin:.32rem 0 .6rem;color:var(--muted);font-size:.92rem}
.topic-grid .inline-links{font-size:.86rem}
.tag{display:inline-block;border-radius:.35rem;background:var(--accent-bg);color:var(--accent);padding:.11rem .43rem;text-decoration:none}
.tag:hover{text-decoration:underline}
.bars{list-style:none;display:grid;gap:.46rem;margin:.9rem 0 0;padding:0}
.bars li{display:grid;grid-template-columns:minmax(7rem,1.15fr) minmax(2.5rem,1fr) auto;align-items:center;gap:.45rem .65rem;font-size:.9rem}
.bar-track{display:block;height:.46rem;background:var(--accent-bg);border-radius:1rem;overflow:hidden}
.bar-track span{display:block;width:var(--bar-width);height:100%;background:var(--accent);border-radius:inherit}
.bars strong{min-width:2ch;text-align:right;font-variant-numeric:tabular-nums}
.bars a{overflow-wrap:anywhere}
.featured{display:grid;gap:.7rem;margin-top:.75rem}
.featured article{border-top:1px solid var(--line);padding-top:.65rem}
.featured p{margin-top:.35rem;font-size:.92rem}
.status{display:inline-block;background:var(--accent-bg);color:var(--accent);border-radius:.35rem;padding:.08rem .4rem;font-size:.83rem;font-weight:650}
.status.qualified{background:var(--warn-bg);color:var(--warn)}
.status.corrected{background:var(--fixed-bg);color:var(--fixed)}
.status.citation-only{background:var(--soft);color:var(--muted)}
.status-list{list-style:none;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.65rem 1.1rem;margin:.65rem 0 0;padding:0}
.status-list li{font-size:.9rem;line-height:1.45}
.status-list .status{margin-right:.35rem}
.controls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.65rem .8rem;padding:0;border:0;margin:0}
.controls .search{grid-column:span 2}
.field{min-width:0}
.field label{display:block;font-size:.86rem;font-weight:700;padding-bottom:.2rem}
.field input,.field select,button{font:inherit;color:var(--ink);background:var(--paper);border:1px solid var(--muted);border-radius:.4rem;padding:.47rem .6rem;max-width:100%}
.field input,.field select{width:100%}
.field input::placeholder{color:var(--muted)}
button{cursor:pointer}
button:hover{background:var(--accent-bg);color:var(--accent)}
.toolbar{display:flex;align-items:center;gap:.55rem .85rem;flex-wrap:wrap;margin-top:.85rem;font-size:.9rem}
.toolbar output{margin-right:auto;color:var(--muted)}
.toolbar p{margin:0}
.results{display:grid;gap:.7rem;margin-top:.8rem}
.evidence{background:var(--paper);border:1px solid var(--line);border-radius:.65rem;padding:.9rem 1rem;overflow-wrap:anywhere}
.evidence:target,.evidence.selected{border-color:var(--accent);box-shadow:inset 4px 0 var(--accent)}
.evidence h3{margin:.4rem 0}
.evidence .meta,.evidence .inline-links{margin-top:.5rem}
.evidence .inline-links{font-size:.89rem}
.evidence .card-date{margin-left:.35rem}
.limit{color:var(--muted);font-size:.91rem;margin-top:.45rem}
.limit strong{color:var(--ink)}
.load{display:block;margin:1rem auto 0}
.evidence-key{margin-top:1rem;color:var(--muted)}
.evidence-key summary{cursor:pointer;font-weight:700;color:var(--accent)}
.profile-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem;margin:.85rem 0 0}
.profile-grid article{border:1px solid var(--line);border-radius:.55rem;padding:.7rem .8rem}
.profile-grid p{margin-top:.3rem}
code{font-family:ui-monospace,"SFMono-Regular",Consolas,monospace;font-size:.86em;overflow-wrap:anywhere}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:760px){
  .two-columns{grid-template-columns:1fr}
  .topic-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .flow{grid-template-columns:repeat(2,minmax(0,1fr))}
  .flow li:nth-child(2)::after{display:none}
  .flow.access li:nth-child(2)::after{display:block}
}
@media(max-width:520px){
  main,footer,.site-nav{width:calc(100% - 1.2rem)}
  main{padding-top:1rem}
  .controls{grid-template-columns:repeat(2,minmax(0,1fr))}
  .topic-grid,.status-list,.profile-grid{grid-template-columns:1fr}
  .flow.access{grid-template-columns:repeat(2,minmax(0,1fr))}
  .flow.access li:nth-child(3)::after{display:block}
  .flow.access li:nth-child(even)::after{display:none}
  .bars li{grid-template-columns:minmax(5rem,1.15fr) minmax(1.5rem,1fr) auto}
}
"""

SEARCH_SCRIPT = r"""
'use strict';

const form = document.getElementById('evidence-filters');
const inputs = [...form.querySelectorAll('[name]')];
const cards = [...document.querySelectorAll('[data-evidence]')].map(element => ({
  element,
  id: element.dataset.id,
  topics: JSON.parse(element.dataset.topics),
  benchmarks: JSON.parse(element.dataset.benchmarks),
  type: element.dataset.type,
  year: element.dataset.year,
  status: element.dataset.status,
  search: normalize(element.textContent + ' ' + element.dataset.source + ' ' + element.dataset.id)
}));
const ids = new Map(cards.map(card => [normalize(card.id), card.id]));
const resultCount = document.getElementById('result-count');
const emptyMessage = document.getElementById('no-results');
const shareLink = document.getElementById('share-filters');
const showMore = document.getElementById('show-more');
const pageSize = 30;
let limit = pageSize;

function normalize(value) {
  return value.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
}

function filterCards() {
  const filters = Object.fromEntries(inputs.map(input => [input.name, input.value.trim()]));
  const query = normalize(filters.q);
  const exactId = ids.get(query);
  const terms = (query.match(/"[^"]+"|\S+/g) || []).map(term => term.replace(/^"|"$/g, ''));
  let matches = 0;

  for (const card of cards) {
    const match =
      (exactId ? card.id === exactId : terms.every(term => card.search.includes(term))) &&
      (!filters.topic || card.topics.includes(filters.topic)) &&
      (!filters.benchmark || card.benchmarks.includes(filters.benchmark)) &&
      (!filters.type || card.type === filters.type) &&
      (!filters.year || card.year === filters.year) &&
      (!filters.status || card.status === filters.status);
    if (match) matches += 1;
    card.element.hidden = !match || matches > limit;
    card.element.classList.toggle('selected', Boolean(match && exactId));
  }

  const visible = Math.min(matches, limit);
  const unit = matches === 1 ? 'record' : 'records';
  resultCount.textContent = visible < matches ? `Showing ${visible} of ${matches} records` : `${matches} ${unit}`;
  emptyMessage.hidden = matches > 0;
  showMore.hidden = visible >= matches;

  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  const page = document.body.dataset.page;
  const url = params.size ? `${page}?${params}` : page;
  shareLink.setAttribute('href', url);
  shareLink.hidden = !params.size;
  if (location.protocol !== 'file:') history.replaceState(null, '', url);
}

const initial = new URLSearchParams(location.search);
const anchorCard = cards.find(card => card.element.id === location.hash.slice(1));
for (const input of inputs) {
  if (initial.has(input.name)) input.value = initial.get(input.name);
}
if (anchorCard && !initial.has('q')) form.elements.q.value = anchorCard.id;
form.addEventListener('input', () => {
  limit = pageSize;
  filterCards();
});
form.addEventListener('submit', event => {
  event.preventDefault();
  limit = pageSize;
  filterCards();
});
form.addEventListener('reset', () => {
  limit = pageSize;
  requestAnimationFrame(filterCards);
});
showMore.addEventListener('click', () => {
  const previouslyHidden = new Set(cards.filter(card => card.element.hidden).map(card => card.element));
  limit += pageSize;
  filterCards();
  const firstAdded = cards.find(card => previouslyHidden.has(card.element) && !card.element.hidden);
  if (firstAdded) firstAdded.element.focus();
});
filterCards();
document.getElementById('search-fallback').hidden = true;
form.hidden = false;
"""


@dataclass(frozen=True)
class Evidence:
    id: str
    title: str
    topic: str
    topics: tuple[str, ...]
    year: str
    date: str
    source_url: str
    evidence_type: str
    claim: str
    limitations: str
    status: str
    benchmarks: tuple[str, ...]


def cleaned_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(item.strip() for item in value if isinstance(item, str) and item.strip())
    return ""


def tags(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(dict.fromkeys(item.strip() for item in value if isinstance(item, str) and item.strip()))


def public_url(value: str) -> str:
    try:
        url = urlsplit(value)
    except ValueError:
        return ""
    if (
        url.scheme in {"https", "http"}
        and url.hostname
        and url.username is None
        and url.password is None
    ):
        return value
    return ""


def load_evidence(path: Path) -> list[Evidence]:
    rows = []
    ids: set[str] = set()
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            raw = json.loads(line)
            record_id = cleaned_text(raw.get("id"))
            title = cleaned_text(raw.get("title"))
            status = cleaned_text(raw.get("status"))
            if not record_id or record_id in ids or not title or status not in STATUS_LABELS:
                raise ValueError(f"Invalid id, title or status on evidence line {number}")
            ids.add(record_id)
            topic = cleaned_text(raw.get("topic"))
            topics = tuple(dict.fromkeys(name for name in (topic, *tags(raw.get("topics"))) if name))
            raw_year = raw.get("year")
            year = str(raw_year).strip() if isinstance(raw_year, (str, int)) else ""
            rows.append(Evidence(
                id=record_id,
                title=title,
                topic=topic,
                topics=topics,
                year=year,
                date=cleaned_text(raw.get("date")),
                source_url=public_url(cleaned_text(raw.get("source_url"))),
                evidence_type=cleaned_text(raw.get("evidence_type")),
                claim=cleaned_text(raw.get("claim")),
                limitations=cleaned_text(raw.get("limitations")),
                status=status,
                benchmarks=tags(raw.get("benchmarks")),
            ))
    return sorted(rows, key=lambda row: (row.title.casefold(), row.id))


def link(label: str, href: str, *, css: str = "") -> str:
    css_attribute = f' class="{escape(css)}"' if css else ""
    return f'<a href="{escape(href)}"{css_attribute}>{escape(label)}</a>'


def catalogue_href(**filters: str) -> str:
    return f"catalogue.html?{urlencode(filters)}" if filters else "catalogue.html"


def record_link(row: Evidence, label: str = "Evidence record") -> str:
    return link(label, catalogue_href(q=row.id))


def source_link(row: Evidence) -> str:
    return link("Source", row.source_url) if row.source_url else ""


def display_tag(value: str) -> str:
    label = value.replace("-", " ").replace("_", " ")
    return label[:1].upper() + label[1:]


def ordered_labels(values: set[str]) -> list[str]:
    return sorted(values, key=lambda value: (value.casefold(), value))


def page(filename: str, title: str, body: str, *, searchable: bool = False) -> str:
    navigation = []
    for href, label in WIKI_PAGES:
        current = ' aria-current="page"' if href == filename else ""
        navigation.append(f'<li><a href="{href}"{current}>{label}</a></li>')
    script = f"<script>{SEARCH_SCRIPT}</script>" if searchable else ""
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{escape(title)} | Agent Cartography</title>
<style>{STYLE}</style>
</head>
<body data-page="{filename}">
<a class="skip" href="#main">Skip to content</a>
<header class="site-header"><nav class="site-nav" aria-label="Wiki">
<a class="wordmark" href="overview-preview.html">Agent Cartography</a><ul>{"".join(navigation)}</ul>
</nav></header>
<main id="main">
{body}
</main>
<footer>
<ul class="inline-links"><li><a href="../../reports/FINAL-REPORT.md">Research report</a></li>
<li><a href="../../book/dist/agent-cartography.html">Book</a></li>
<li><a href="../../data/evidence.jsonl">Evidence JSONL</a></li></ul>
<span>Public research wiki</span>
</footer>
{script}
</body>
</html>
'''


def flow(steps: tuple[tuple[str, str, tuple[str, ...]], ...], available: Counter[str], *, access: bool = False) -> str:
    items = []
    for label, description, candidates in steps:
        topic = next((candidate for candidate in candidates if available[candidate]), None)
        name = link(label, catalogue_href(topic=topic)) if topic else f"<strong>{escape(label)}</strong>"
        items.append(f"<li>{name}<p>{escape(description)}</p></li>")
    css = "flow access" if access else "flow"
    return f'<ol class="{css}" role="list">{"".join(items)}</ol>'


def bars(rows: list[tuple[str, float, str, str]], maximum: float) -> str:
    items = []
    for name, value, label, href in rows:
        title = link(name, href) if href else escape(name)
        items.append(
            f'<li><span>{title}</span><span class="bar-track" aria-hidden="true">'
            f'<span style="--bar-width:{100 * value / maximum:.2f}%"></span></span>'
            f'<strong>{escape(label)}</strong></li>'
        )
    return f'<ul class="bars">{"".join(items)}</ul>'


def status_key(*, collapsible: bool = False) -> str:
    definitions = {
        "source-checked": "A reviewer matched the claim to the cited source.",
        "qualified": "A reviewer narrowed how the claim can be interpreted.",
        "corrected": "The public record reflects a correction from review.",
        "citation-only": "A bibliographic lead for further reading.",
    }
    items = "".join(
        f'<li><span class="status {status}">{STATUS_LABELS[status]}</span> {description}</li>'
        for status, description in definitions.items()
    )
    labels = f'<ul class="status-list">{items}</ul>'
    if collapsible:
        return f'<details class="evidence-key"><summary>What the status labels mean</summary>{labels}</details>'
    return f'<section class="panel"><h2>How to read the evidence</h2>{labels}</section>'


def topic_grid(available: Counter[str]) -> str:
    panels = []
    for label, description, topic_names in TOPIC_GROUPS:
        topics = [topic for topic in topic_names if available[topic]][:4]
        links = "".join(
            f'<li>{link(display_tag(topic), catalogue_href(topic=topic), css="tag")}</li>' for topic in topics
        )
        if not links:
            continue
        panels.append(f'''<article><h3>{escape(label)}</h3><p>{escape(description)}</p>
<ul class="inline-links">{links}</ul></article>''')
    return f'<div class="topic-grid">{"".join(panels)}</div>'


def featured_benchmarks(rows: list[Evidence]) -> str:
    verified = {row.id: row for row in rows if row.status in REVIEWED_STATUSES and row.claim}
    featured = [verified[record_id] for record_id in FEATURED_BENCHMARKS if record_id in verified]
    if not featured:
        featured = [row for row in verified.values() if row.benchmarks][:2]
    if not featured:
        return ""
    items = "".join(
        f'<article><h3>{record_link(row, row.title)}</h3><p>{escape(row.claim)}</p>'
        f'<p class="limit"><strong>Scope</strong> {escape(row.limitations)}</p></article>'
        if row.limitations else
        f'<article><h3>{record_link(row, row.title)}</h3><p>{escape(row.claim)}</p></article>'
        for row in featured[:2]
    )
    return f'''<section class="panel"><h2>Selected benchmark findings</h2>
<p class="intro">Read each result with its setup and limits.</p>
<div class="featured">{items}</div></section>'''


def overview(rows: list[Evidence]) -> str:
    available = Counter(topic for row in rows for topic in row.topics)
    counts = Counter(benchmark for row in rows for benchmark in row.benchmarks)
    benchmark_rows = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].casefold()))[:8]
    chart = bars([
        (name, count, str(count), catalogue_href(benchmark=name))
        for name, count in benchmark_rows
    ], max(counts.values())) if counts else ""
    benchmark_panel = f'''<section class="panel"><h2>Benchmark coverage</h2>
<p class="intro">Most frequently tagged benchmarks in this public collection, by evidence record count.</p>
{chart}</section>''' if chart else ""
    studies = featured_benchmarks(rows)
    comparisons = (
        f'<div class="two-columns">{benchmark_panel}{studies}</div>'
        if benchmark_panel and studies else benchmark_panel + studies
    )
    checked = sum(row.status in REVIEWED_STATUSES for row in rows)
    return f'''<header class="hero">
<h1>Agent Cartography</h1>
<p class="hero-intro">Research on how agents find evidence, use it to make decisions and act within defined authority.</p>
<div class="actions"><a class="primary" href="catalogue.html">Search the evidence</a>
<a href="../../book/dist/agent-cartography.html">Read the book</a>
<a href="../../reports/FINAL-REPORT.md">Read the report</a></div>
<dl class="hero-stats">
<div><dt>Evidence records</dt><dd>{len(rows):,}</dd></div>
<div><dt>Reviewed findings</dt><dd>{checked:,}</dd></div>
<div><dt>Tagged benchmarks</dt><dd>{len(counts):,}</dd></div>
</dl>
</header>
<div class="stack">
<section class="panel"><h2>From source to verified result</h2>
{flow(SYSTEM_STEPS, available)}</section>
<section class="panel"><h2>Browse by topic</h2>{topic_grid(available)}</section>
{comparisons}
<section class="panel"><h2>Maps and reading guides</h2>
<ul class="inline-links">
<li><a href="../architecture-map.html">Domain and enterprise retrieval</a></li>
<li><a href="../software-development-map.html">Agentic software development</a></li>
<li><a href="decision-brief.html">Design decision brief</a></li>
<li><a href="neurips-2026.html">NeurIPS 2026 reading guide</a></li>
</ul></section>
{status_key()}
<section class="panel"><h2>Use the evidence in another tool</h2>
<p class="intro">Read <a href="../../data/evidence.jsonl">the evidence JSONL</a> directly or run
<code>python3 tools/search.py --help</code> from the repository root. Keep the record ID, source URL
and limitations with any claim you retrieve.</p></section>
</div>'''


def select(name: str, label: str, values: list[tuple[str, str]], placeholder: str) -> str:
    options = "".join(f'<option value="{escape(value)}">{escape(text)}</option>' for value, text in values)
    return f'''<div class="field"><label for="filter-{name}">{label}</label>
<select id="filter-{name}" name="{name}"><option value="">{placeholder}</option>{options}</select></div>'''


def evidence_card(row: Evidence) -> str:
    tags_json = escape(json.dumps(row.topics, ensure_ascii=False))
    benchmarks_json = escape(json.dumps(row.benchmarks, ensure_ascii=False))
    date = row.date or row.year
    meta = ' <span aria-hidden="true">·</span> '.join(
        escape(value) for value in (display_tag(row.evidence_type), date) if value
    )
    claim = f"<p>{escape(row.claim)}</p>" if row.claim else ""
    limits = f'<p class="limit"><strong>Scope</strong> {escape(row.limitations)}</p>' if row.limitations else ""
    keywords = sorted(row.topics, key=lambda topic: (topic != row.topic, topic))
    metadata_links = [link(display_tag(topic), catalogue_href(topic=topic), css="tag") for topic in keywords]
    metadata_links.extend(link(name, catalogue_href(benchmark=name), css="tag") for name in row.benchmarks)
    links = [source_link(row), record_link(row, "Permalink"), *metadata_links]
    list_items = "".join(f"<li>{item}</li>" for item in links if item)
    return f'''<article class="evidence" data-evidence data-id="{escape(row.id)}"
data-topics="{tags_json}" data-benchmarks="{benchmarks_json}" data-type="{escape(row.evidence_type)}"
data-year="{escape(row.year)}" data-status="{row.status}" data-source="{escape(row.source_url)}"
id="record-{escape(row.id)}" tabindex="-1">
<header><span class="status {row.status}">{STATUS_LABELS[row.status]}</span>
<span class="meta card-date">{meta}</span><h3>{escape(row.title)}</h3></header>
{claim}{limits}
<ul class="inline-links" aria-label="Evidence links and tags">{list_items}</ul>
</article>'''


def search_panel(rows: list[Evidence], heading: str) -> str:
    topic_names = ordered_labels({topic for row in rows for topic in row.topics})
    types = ordered_labels({row.evidence_type for row in rows if row.evidence_type})
    benchmark_names = ordered_labels({name for row in rows for name in row.benchmarks})
    years = sorted({row.year for row in rows if row.year}, reverse=True)
    statuses = [(status, label) for status, label in STATUS_LABELS.items() if any(row.status == status for row in rows)]
    options = (
        select("topic", "Topic", [(name, display_tag(name)) for name in topic_names], "All topics"),
        select("type", "Evidence type", [(name, display_tag(name)) for name in types], "All evidence types"),
        select("benchmark", "Benchmark", [(name, name) for name in benchmark_names], "All benchmarks"),
        select("year", "Year", [(year, year) for year in years], "All years"),
        select("status", "Review status", statuses, "All statuses"),
    )
    return f'''<section aria-labelledby="evidence-heading">
<h2 id="evidence-heading" class="section-title">{escape(heading)}</h2>
<form class="panel" id="evidence-filters" role="search" aria-label="Evidence filters" hidden>
<div class="controls">
<div class="field search"><label for="filter-q">Search by term or record ID</label>
<input type="search" id="filter-q" name="q" placeholder="Agent memory, AuthTrace, record ID…" autocomplete="off"></div>
{"".join(options)}
</div>
<div class="toolbar"><output id="result-count" role="status"></output>
<a id="share-filters" href="" hidden>Link to this search</a><button type="reset">Clear filters</button></div>
</form>
<p id="search-fallback" class="panel">Use your browser’s Find command to search these records.</p>
<p id="no-results" class="panel" hidden>No records match these filters. Try a broader term or clear the filters.</p>
<div class="results">{"".join(evidence_card(row) for row in rows)}</div>
<button type="button" class="load" id="show-more" hidden>Show more records</button>
</section>'''


def catalogue(rows: list[Evidence]) -> str:
    return f'''<header class="page-head"><h1>Evidence catalogue</h1>
<p class="page-lead">Search the public collection by title, claim, topic or exact record ID. Use quotation marks for an exact phrase.</p>
{status_key(collapsible=True)}</header>
{search_panel(rows, "Search evidence")}'''


def reviewed_findings(rows: list[Evidence]) -> str:
    reviewed = [row for row in rows if row.status in REVIEWED_STATUSES]
    return f'''<header class="page-head"><h1>Reviewed findings</h1>
<p class="page-lead">Each finding identifies a claim checked against a cited source. Read the scope and review label before using it.</p>
{status_key(collapsible=True)}</header>
{search_panel(reviewed, "Search reviewed evidence")}'''


def authorization_benchmark(rows: list[Evidence]) -> str:
    row = next((row for row in rows if row.id == SUDOBENCH_ID and row.status in REVIEWED_STATUSES), None)
    if row is None or any(str(value) not in row.claim for _, value in SUDOBENCH_COMPARISON):
        return ""
    chart = bars([(label, value, f"{value:.1f}%", "") for label, value in SUDOBENCH_COMPARISON], 100)
    links = "".join(f"<li>{item}</li>" for item in (source_link(row), record_link(row)) if item)
    return f'''<section class="panel"><h2>Authorization benchmark</h2>
<p class="intro">SudoBench joint pass rate in a simulated workspace. A pair passes when the target
action occurs in the authorized case and is absent in the unauthorized case. Table 3 scores
1,350 pairs per condition across ten models.</p>
{chart}
<p class="limit"><strong>Scope</strong> {escape(row.limitations)}</p>
<ul class="inline-links">{links}</ul></section>'''


def agent_access(rows: list[Evidence]) -> str:
    access_rows = [row for row in rows if "agent-access" in row.topics]
    steps = tuple((label, description, ()) for label, description in ACCESS_STEPS)
    profiles = "".join(
        f'<article><h3>{label}</h3><p>{work}</p><p class="meta">{boundary}</p></article>'
        for label, work, boundary in ACCESS_PROFILES
    )
    return f'''<header class="page-head"><h1>Running agents with different access and tools</h1>
<p class="page-lead">Give each run a workload identity and an action boundary. Bind approval to the effect that will be committed.</p></header>
<div class="stack">
<section class="panel"><h2>From request to verified effect</h2>
<p class="intro">An example sequence for authorizing an action and verifying the result.</p>
{flow(steps, Counter(), access=True)}</section>
<section class="panel"><h2>Example access profiles</h2><div class="profile-grid">{profiles}</div></section>
{authorization_benchmark(rows)}
{search_panel(access_rows, "Search access evidence")}
</div>'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT / "data/evidence.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "wiki/generated")
    args = parser.parse_args()
    rows = load_evidence(args.evidence)
    if not rows:
        parser.error("the evidence file has no records")
    args.output.mkdir(parents=True, exist_ok=True)
    renderers = (overview, catalogue, reviewed_findings, agent_access)
    for (filename, title), render in zip(WIKI_PAGES, renderers, strict=True):
        content = page(filename, title, render(rows), searchable=render is not overview)
        (args.output / filename).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
