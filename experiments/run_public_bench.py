#!/usr/bin/env python3
"""Small reproducible CPU experiment: held-out ArguAna retrieval (local only)."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import math
import os
import platform
import random
import statistics
import time
import retrieval_bench as b


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('model', type=Path)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--dev', type=int, default=100)
    parser.add_argument('--test', type=int, default=200)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--depth', type=int, default=200)
    parser.add_argument('--cpu-threads', type=int, default=4)
    parser.add_argument('--query-prefix', default='')
    args = parser.parse_args()
    if min(args.dev, args.test, args.cpu_threads) <= 0 or args.depth < 100:
        parser.error('positive query counts/threads; depth >= 100')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    import torch
    torch.set_num_threads(args.cpu_threads)
    paths = [args.dataset/'corpus.jsonl', args.dataset/'queries.jsonl', args.dataset/'qrels/test.tsv']
    corpus, queries, qrels = b.read_jsonl(paths[0], True), b.read_jsonl(paths[1]), b.read_qrels(paths[2])
    missing_gold = {}
    for q, grades in qrels.items():
        if q not in queries or grades.get(q, 0) > 0:
            raise ValueError('missing query or positive identical ID: ' + q)
        absent = sorted(d for d, score in grades.items() if score > 0 and d not in corpus)
        if absent:
            missing_gold[q] = absent
    ids = sorted(q for q, grades in qrels.items() if q not in missing_gold and any(s > 0 for s in grades.values()))
    print(f'Excluded {len(missing_gold)} queries with absent labeled positive documents',flush=True)
    random.Random(args.seed).shuffle(ids)
    if len(ids) <= args.dev + args.test:
        parser.error('need disjoint dev/test and at least one warmup query')
    dev_ids, test_ids, warmup = ids[:args.dev], ids[args.dev:args.dev+args.test], ids[args.dev+args.test]
    print(f'Corpus {len(corpus)} documents; dev {len(dev_ids)}; held-out {len(test_ids)}; CPU {args.cpu_threads}',flush=True)
    bm25, build_bm25 = b.timed(b.BM25, corpus)
    lexical_bytes = len(json.dumps({'lengths': bm25.lengths, 'postings': bm25.postings}, separators=(',',':')).encode())
    dense, build_dense = b.timed(b.Dense, corpus, str(args.model), '', args.query_prefix, 'cpu')
    dense_bytes = int(dense.matrix.nbytes + len(json.dumps(dense.ids, separators=(',',':')).encode()))
    index_size = {'scan': 0, 'bm25': lexical_bytes, 'dense': dense_bytes,
                  'hybrid_rrf': lexical_bytes+dense_bytes, 'hybrid_convex': lexical_bytes+dense_bytes}
    depth = args.depth
    def lexical(q):
        scores = bm25.scores(queries[q]); scores.pop(q, None)
        return {d:scores[d] for d in b.ranked(scores, depth)}
    def dense_scores(q):
        return dense.scores(queries[q], depth, q)
    def scan(q):
        return b.without_self(b.scan_rank(corpus, queries[q], 101), q, 100)
    # One unscored warmup, after corpus embeddings are constructed.
    lexical(warmup); dense_scores(warmup); scan(warmup)
    weights = [i/10 for i in range(11)]
    dev_scores = {a: [] for a in weights}
    for i,q in enumerate(dev_ids,1):
        l,d=lexical(q),dense_scores(q)
        for a in weights:
            dev_scores[a].append(b.metrics(b.convex_rank(l,d,100,a),qrels[q],10)['ndcg'])
        if i%25==0: print(f'Dev {i}/{len(dev_ids)}',flush=True)
    mean_dev = {a:statistics.mean(v) for a,v in dev_scores.items()}
    alpha=max(weights,key=lambda a:(mean_dev[a], -abs(a-.5),-a))
    print(f'Tuned lexical weight on dev: {alpha}',flush=True)
    records={name:[] for name in index_size}
    for i,q in enumerate(test_ids,1):
        l,lt=b.timed(lexical,q);d,dt=b.timed(dense_scores,q);raw,st=b.timed(scan,q)
        lex_order=list(l); dense_order=list(d)
        fused,ft=b.timed(b.rrf,[lex_order,dense_order],100)
        convex,ct=b.timed(b.convex_rank,l,d,100,alpha)
        for method, ranking, seconds in [('scan',raw,st),('bm25',lex_order[:100],lt),('dense',dense_order[:100],dt),
                ('hybrid_rrf',fused,lt+dt+ft),('hybrid_convex',convex,lt+dt+ct)]:
            assert q not in ranking and len(ranking)<=100
            records[method].append({'query_id':q,'ranked_ids':ranking,'seconds':seconds,
                'ndcg@10':b.metrics(ranking,qrels[q],10)['ndcg'],'recall@100':b.metrics(ranking,qrels[q],100)['recall']})
        if i%25==0: print(f'Test {i}/{len(test_ids)}',flush=True)
    summary={}
    for name,rows in records.items():
        t=sorted(row['seconds'] for row in rows)
        summary[name]={'ndcg@10':statistics.mean(row['ndcg@10'] for row in rows),
            'recall@100':statistics.mean(row['recall@100'] for row in rows),
            'p50_seconds':statistics.median(t),'p95_seconds':t[math.ceil(.95*len(t))-1],
            'illustrative_index_bytes':index_size[name]}
    report={'dataset':str(args.dataset),'input_sha256':{str(p):b.sha256(p) for p in paths},
            'model':str(args.model),'model_weights_sha256':b.sha256(args.model/'model.safetensors'),
            'max_sequence_length':dense.model.max_seq_length,'query_prefix':args.query_prefix,
            'device':'cpu','cpu_threads':args.cpu_threads,'platform':platform.platform(),
            'versions':{p:importlib.metadata.version(p) for p in ('numpy','torch','sentence-transformers','transformers')},
            'corpus_docs':len(corpus),'eligible_queries_with_positive_qrels':len(ids),
            'excluded_missing_gold':missing_gold,'candidate_depth':depth,'seed':args.seed,
            'dev_ids':dev_ids,'test_ids':test_ids,'warmup_id':warmup,'self_ids_excluded':True,
            'tuning_ndcg@10':mean_dev,'selected_lexical_alpha':alpha,
            'index_build_seconds':{'scan':0,'bm25':build_bm25,'dense':build_dense},
            'summary':summary,'per_query':records,
            'caveat':'Local held-out subset of BEIR; full corpus. Rank-only, not end-to-end RAG. Unindexed word overlap (not agent). Dense exact fp32 normalized cosine. Hybrid latency serial estimate. Index bytes are BM25 postings+lengths compact JSON, dense matrix+IDs, excludes model/raw corpus and production overhead.'}
    args.results.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    main()
