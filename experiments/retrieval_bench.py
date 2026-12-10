#!/usr/bin/env python3
"""Offline ranked retrieval baselines on a local BEIR-style corpus and qrels."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import statistics
import time


def terms(text):
    return re.findall(r"\w+", text.casefold())


def ranked(scores, k):
    return sorted(scores, key=lambda doc: (-scores[doc], doc))[:k]


class BM25:
    def __init__(self, corpus):
        self.lengths = {}
        self.postings = defaultdict(dict)
        for doc, text in corpus.items():
            counts = Counter(terms(text))
            self.lengths[doc] = sum(counts.values())
            for term, freq in counts.items():
                self.postings[term][doc] = freq
        self.avgdl = max(1, statistics.mean(self.lengths.values()))
        self.n = len(corpus)

    def scores(self, query, k1=1.2, b=0.75):
        scores = defaultdict(float)
        for term in sorted(set(terms(query))):
            posting = self.postings.get(term, {})
            df = len(posting)
            if not df:
                continue
            idf = math.log1p((self.n - df + 0.5) / (df + 0.5))
            for doc, freq in posting.items():
                norm = k1 * (1 - b + b * self.lengths[doc] / self.avgdl)
                scores[doc] += idf * freq * (k1 + 1) / (freq + norm)
        return dict(scores)

    def rank(self, query, k, k1=1.2, b=0.75):
        return ranked(self.scores(query, k1, b), k)


def scan_rank(corpus, query, k):
    """Unindexed exact word overlap scan; no IDF, no semantic expansion, no agent."""
    wanted = set(terms(query))
    scores = {}
    for doc, text in corpus.items():
        overlap = len(wanted.intersection(terms(text)))
        if overlap:
            scores[doc] = overlap
    return ranked(scores, k)


def rrf(rankings, k):
    """Reciprocal rank fusion, equal weights, constant 60."""
    scores = defaultdict(float)
    for ranking in rankings:
        for i, doc in enumerate(dict.fromkeys(ranking), 1):
            scores[doc] += 1 / (60 + i)
    return ranked(scores, k)


def without_self(ranking, query_id, k):
    return [doc for doc in ranking if doc != query_id][:k]


def convex_rank(lexical, dense, k, alpha):
    """Per-query min-max score normalization; alpha weights lexical scores."""
    if not 0 <= alpha <= 1:
        raise ValueError('alpha outside [0, 1]')
    if alpha == 1:
        return ranked(lexical, k)
    if alpha == 0:
        return ranked(dense, k)
    def normalize(scores):
        if not scores:
            return {}
        low, high = min(scores.values()), max(scores.values())
        if low == high:
            return {d: 1.0 for d in scores}
        return {d: (s - low) / (high - low) for d, s in scores.items()}
    a, b = normalize(lexical), normalize(dense)
    weights = {doc: alpha * a.get(doc, 0.0) + (1 - alpha) * b.get(doc, 0.0)
               for doc in a.keys() | b.keys()}
    return ranked(weights, k)


def metrics(ranking, relevance, k):
    positive = {d: s for d, s in relevance.items() if s > 0}
    if not positive:
        raise ValueError('no positive qrels: measure no-answer separately')
    top = list(dict.fromkeys(ranking))[:k]
    grades = [positive.get(doc, 0) for doc in top]
    hits = sum(grade > 0 for grade in grades)
    first = next((i for i, grade in enumerate(grades, 1) if grade > 0), None)
    def dcg(values):
        return sum((2 ** grade - 1) / math.log2(i + 2) for i, grade in enumerate(values))
    ideal = dcg(sorted(positive.values(), reverse=True)[:k])
    return {'recall': hits / len(positive), 'mrr': 1 / first if first else 0,
            'ndcg': dcg(grades) / ideal, 'hit': float(hits > 0)}


def read_jsonl(path, document=False):
    result = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            id_ = str(row['_id'])
            if id_ in result:
                raise ValueError(f'duplicate ID {id_} in {path}')
            text = row['text']
            result[id_] = ((row.get('title') or '') + '\n' + text) if document else text
    if not result:
        raise ValueError(f'empty file: {path}')
    return result


def read_qrels(path):
    result = defaultdict(dict)
    with open(path, encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            q, d, s = row['query-id'], row['corpus-id'], int(row['score'])
            if d in result[q] and result[q][d] != s:
                raise ValueError(f'conflicting qrel: {q} / {d}')
            result[q][d] = s
    return dict(result)


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def sha256_tree(path):
    # Hash relative paths + file digests so the local model snapshot is reproducible.
    digest = hashlib.sha256()
    for p in sorted(Path(path).rglob('*')):
        if p.is_file():
            digest.update(str(p.relative_to(path)).encode() + b'\0')
            digest.update(sha256(p).encode() + b'\n')
    return digest.hexdigest()


def cosine_scores(matrix, vector):
    """Dot products over already unit-normalized vectors, with numeric guards."""
    import numpy as np
    if not np.isfinite(vector).all() or not np.isclose(np.linalg.norm(vector), 1.0, atol=1e-4):
        raise ValueError('query embedding is not finite and unit-normalized')
    # Explicit row-wise dot reduction avoids spurious BLAS floating-point warnings
    # observed on this macOS/NumPy build; verify every actual score.
    scores = np.einsum('ij,j->i', matrix, vector)
    if not np.isfinite(scores).all() or np.any(np.abs(scores) > 1.0001):
        raise ValueError('non-finite or out-of-range cosine score')
    return scores


class Dense:
    def __init__(self, corpus, model_dir, document_prefix, query_prefix, device=None):
        if not Path(model_dir).is_dir():
            raise ValueError('--model-dir must be a local model directory')
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        from sentence_transformers import SentenceTransformer
        import numpy as np
        self.np = np
        self.ids = sorted(corpus)
        self.model = SentenceTransformer(model_dir, local_files_only=True, trust_remote_code=False, device=device, token=False)
        self.matrix = self.model.encode([document_prefix + corpus[id_] for id_ in self.ids],
                                        normalize_embeddings=True, show_progress_bar=True)
        if not np.isfinite(self.matrix).all() or not np.allclose(np.linalg.norm(self.matrix, axis=1), 1.0, atol=1e-4):
            raise ValueError('document embeddings are not finite and unit-normalized')
        self.prefix = query_prefix

    def scores(self, query, k, exclude=None):
        v = self.model.encode(self.prefix + query, normalize_embeddings=True)
        scores = cosine_scores(self.matrix, v)
        order = self.np.argsort(-scores, kind='stable')[:k + (exclude is not None)]
        eligible = [i for i in order if self.ids[int(i)] != exclude][:k]
        return {self.ids[int(i)]: float(scores[i]) for i in eligible}

    def rank(self, query, k):
        return list(self.scores(query, k))[:k]


def timed(function, *args):
    start = time.perf_counter()
    value = function(*args)
    return value, time.perf_counter() - start


def summarize(items, k):
    elapsed = sorted(item['seconds'] for item in items)
    return {**{key + f'@{k}': statistics.mean(item['metrics'][key] for item in items)
               for key in ('recall', 'mrr', 'ndcg', 'hit')},
            'p50_query_seconds': statistics.median(elapsed),
            'p95_query_seconds': elapsed[math.ceil(.95 * len(elapsed)) - 1]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path, help='directory containing corpus.jsonl, queries.jsonl, qrels/test.tsv')
    parser.add_argument('--split', default='test')
    parser.add_argument('--k', type=int, default=10)
    parser.add_argument('--candidate-depth', type=int, default=100)
    parser.add_argument('--max-queries', type=int, default=None)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--model-dir', help='optional local sentence-transformers snapshot; NO network/token access')
    parser.add_argument('--document-prefix', default='')
    parser.add_argument('--query-prefix', default='')
    parser.add_argument('--results', type=Path, required=True)
    args = parser.parse_args()
    if args.k < 1 or args.candidate_depth < args.k or (args.max_queries is not None and args.max_queries < 1):
        parser.error('k > 0, candidate-depth >= k, max-queries > 0')
    paths = [args.dataset / 'corpus.jsonl', args.dataset / 'queries.jsonl',
             args.dataset / 'qrels' / f'{args.split}.tsv']
    corpus, queries, qrels = read_jsonl(paths[0], True), read_jsonl(paths[1]), read_qrels(paths[2])
    for q, labels in qrels.items():
        if q not in queries or any(d not in corpus for d in labels):
            raise ValueError(f'qrel refers to missing query/document: {q}')
    qids = sorted(q for q, grades in qrels.items() if any(s > 0 for s in grades.values()))
    no_positive = len(qrels) - len(qids)
    if not qids:
        raise ValueError('no queries with positive qrels')
    if args.max_queries and args.max_queries < len(qids):
        qids = sorted(random.Random(args.seed).sample(qids, args.max_queries))
    bm25, bm25_build = timed(BM25, corpus)
    methods = ['scan', 'bm25']
    dense = None
    builds = {'bm25': bm25_build, 'scan': 0.0}
    if args.model_dir:
        dense, builds['dense'] = timed(Dense, corpus, args.model_dir, args.document_prefix, args.query_prefix)
        methods += ['dense', 'hybrid_rrf']
    per_method = {m: [] for m in methods}
    for q in qids:
        ranks = {}
        ranks['scan'] = timed(scan_rank, corpus, queries[q], args.k + 1)
        ranks['scan'] = (without_self(ranks['scan'][0], q, args.k), ranks['scan'][1])
        depth = args.candidate_depth if dense else args.k
        ranks['bm25'] = timed(bm25.rank, queries[q], depth + 1)
        ranks['bm25'] = (without_self(ranks['bm25'][0], q, depth), ranks['bm25'][1])
        if dense:
            ranks['dense'] = timed(dense.rank, queries[q], args.candidate_depth + 1)
            ranks['dense'] = (without_self(ranks['dense'][0], q, args.candidate_depth), ranks['dense'][1])
            fused, fusion_time = timed(rrf, [ranks['bm25'][0], ranks['dense'][0]], args.k)
            # Estimate serial hybrid latency as constituent search times plus fusion.
            ranks['hybrid_rrf'] = (fused, fusion_time + ranks['bm25'][1] + ranks['dense'][1])
        for name, (doc_ids, seconds) in ranks.items():
            per_method[name].append({'query_id': q, 'ranked_ids': doc_ids[:args.k],
                                     'seconds': seconds, 'metrics': metrics(doc_ids, qrels[q], args.k)})
    report = {'dataset': str(args.dataset), 'input_sha256': {str(p): sha256(p) for p in paths},
              'model_dir': args.model_dir, 'model_sha256': sha256_tree(args.model_dir) if dense else None,
              'document_prefix': args.document_prefix, 'query_prefix': args.query_prefix,
              'corpus_size': len(corpus), 'evaluated_queries': len(qids), 'query_ids': qids,
              'excluded_qrels_with_no_positive': no_positive, 'k': args.k, 'seed': args.seed,
              'candidate_depth': args.candidate_depth, 'build_seconds': builds,
              'summary': {m: summarize(items, args.k) for m, items in per_method.items()},
              'per_query': per_method,
              'caveat': 'Unindexed in-memory word scan, not bash agent. Exact dense cosine, BM25 single analyzer, RRF serial time estimate. Qrel metrics not final answer quality.'}
    args.results.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report['summary'], indent=2))


if __name__ == '__main__':
    main()
