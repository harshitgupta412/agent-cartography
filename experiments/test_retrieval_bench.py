import unittest
import math
import importlib.util
import retrieval_bench as b


class BenchTests(unittest.TestCase):
    def setUp(self):
        self.corpus = {'a': 'revision A applies to valve 14',
                       'b': 'revision B applies to pump 14',
                       'c': 'valve maintenance valve valve'}

    def test_bm25_finds_rare_identifier(self):
        search = b.BM25(self.corpus)
        self.assertEqual(search.rank('pump', 2), ['b'])
        self.assertEqual(search.rank('unknown', 2), [])

    def test_scan_is_deterministic_and_does_not_return_nonmatches(self):
        self.assertEqual(b.scan_rank(self.corpus, 'revision pump', 3), ['b', 'a'])
        self.assertEqual(b.scan_rank(self.corpus, 'unknown', 3), [])

    def test_rrf_fuses_duplicate_candidates(self):
        self.assertEqual(b.rrf([['a', 'b'], ['b', 'c']], 3)[:1], ['b'])
        self.assertEqual(set(b.rrf([['a', 'b'], ['b', 'c']], 3)), {'a', 'b', 'c'})

    def test_metrics_cover_rank_and_graded_relevance(self):
        scores = b.metrics(['a', 'irrelevant', 'b'], {'a': 1, 'b': 2}, 2)
        self.assertEqual(scores['recall'], 0.5)
        self.assertEqual(scores['mrr'], 1.0)
        self.assertAlmostEqual(scores['ndcg'], 1 / (3 + 1 / math.log2(3)))
        self.assertEqual(scores['hit'], 1.0)

    def test_weighted_fusion_uses_separate_normalization_and_stable_ranks(self):
        lex = {'a': 100.0, 'b': 10.0}
        dense = {'b': .99, 'c': .50}
        self.assertEqual(b.convex_rank(lex, dense, 3, 1.0)[0], 'a')
        self.assertEqual(b.convex_rank(lex, dense, 3, 0.0)[0], 'b')
        self.assertEqual(b.convex_rank({'x': 1}, {'y': 1}, 2, .5), ['x', 'y'])

    def test_self_exclusion_preserves_remaining_ranks(self):
        self.assertEqual(b.without_self(['q', 'a', 'b'], 'q', 2), ['a', 'b'])

    def test_bm25_score_order_matches_rank(self):
        search = b.BM25(self.corpus)
        self.assertEqual(b.ranked(search.scores('revision pump'), 3), search.rank('revision pump', 3))

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'optional dense dependency')
    def test_cosine_scores_validate_numeric_inputs(self):
        import numpy as np
        matrix = np.array([[1, 0], [0, 1], [-1, 0]], dtype=np.float32)
        vector = np.array([1, 0], dtype=np.float32)
        np.testing.assert_allclose(b.cosine_scores(matrix, vector), [1, 0, -1])
        with self.assertRaises(ValueError):
            b.cosine_scores(matrix, np.array([np.nan, 0], dtype=np.float32))
        with self.assertRaises(ValueError):
            b.cosine_scores(matrix, np.array([10, 0], dtype=np.float32))

    def test_unanswerable_is_separate(self):
        self.assertRaises(ValueError, b.metrics, ['a'], {'a': 0}, 2)


if __name__ == '__main__':
    unittest.main()
