from django.test import SimpleTestCase

from comparisons.engine import (
    CLASSIFICATIONS,
    LANGUAGES,
    EmptyInputError,
    EngineError,
    InputTooLargeError,
    MatchBlock,
    UnsupportedLanguageError,
    compare,
    get_language,
)
from comparisons.engine.diff import matching_blocks, side_by_side, similarity
from comparisons.engine.tokens import tokenize

from . import samples


class SimilarityTests(SimpleTestCase):
    def test_edge_cases(self):
        self.assertEqual(similarity([], []), 1.0)
        self.assertEqual(similarity([1, 2, 3], [1, 2, 3]), 1.0)
        self.assertEqual(similarity([1, 2], [3, 4]), 0.0)
        self.assertEqual(similarity([1, 2], []), 0.0)


class MatchingBlocksTests(SimpleTestCase):
    def test_short_runs_are_dropped(self):
        a = tokenize("x = 1\n", "python")
        self.assertEqual(matching_blocks(a, a), [])
        self.assertEqual(len(matching_blocks(a, a, min_tokens=1)), 1)

    def test_blocks_map_to_source_lines(self):
        a = tokenize(samples.BINARY_SEARCH, "python")
        b = tokenize("# header\n\n" + samples.BINARY_SEARCH, "python")
        blocks = matching_blocks(a, b)
        self.assertEqual(len(blocks), 1)
        block = blocks[0]
        self.assertEqual(block.token_count, len(a))
        self.assertEqual((block.a_start_line, block.b_start_line), (1, 3))
        self.assertEqual(block.b_end_line - block.a_end_line, 2)


class SideBySideTests(SimpleTestCase):
    def test_indentation_changes_align_as_equal(self):
        rows = side_by_side("if x:\n    y = 1\n", "if x:\n  y  =  1\n", [])
        self.assertEqual([r.tag for r in rows], ["equal", "equal"])

    def test_uneven_replace_produces_padding_rows(self):
        rows = side_by_side("a\nb\nc\n", "a\nX\n", [])
        self.assertEqual([r.tag for r in rows], ["equal", "replace", "delete"])
        padding = rows[-1]
        self.assertEqual((padding.a_line, padding.a_text), (3, "c"))
        self.assertIsNone(padding.b_line)
        self.assertEqual(padding.b_text, "")

    def test_insert_rows(self):
        rows = side_by_side("a\n", "a\nb\n", [])
        self.assertEqual(rows[-1].tag, "insert")
        self.assertIsNone(rows[-1].a_line)
        self.assertEqual(rows[-1].b_line, 2)

    def test_match_flags_follow_blocks(self):
        block = MatchBlock(a_start_line=2, a_end_line=2, b_start_line=1, b_end_line=1, token_count=12)
        rows = side_by_side("a\nb\n", "a\nb\n", [block])
        self.assertEqual([(r.a_in_match, r.b_in_match) for r in rows], [(False, True), (True, False)])


class LanguageRegistryTests(SimpleTestCase):
    def test_known_language(self):
        spec = get_language("python")
        self.assertEqual(spec.name, "Python")
        self.assertTrue(spec.has_structural_analysis)

    def test_only_python_has_structural_analysis(self):
        structural = {slug for slug, spec in LANGUAGES.items() if spec.has_structural_analysis}
        self.assertEqual(structural, {"python"})

    def test_unknown_language_lists_supported(self):
        with self.assertRaises(UnsupportedLanguageError) as ctx:
            get_language("cobol")
        for slug in LANGUAGES:
            self.assertIn(slug, str(ctx.exception))

    def test_every_language_tokenizes(self):
        for slug, spec in LANGUAGES.items():
            with self.subTest(slug=slug):
                self.assertTrue(tokenize("x = foo(1);\n", spec.pygments_lexer))


class ReportTests(SimpleTestCase):
    def setUp(self):
        self.report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_REFORMATTED, "python")

    def test_metric_lookup(self):
        self.assertEqual(self.report.metric("lexical").name, "lexical")
        with self.assertRaises(KeyError):
            self.report.metric("nope")

    def test_classification_is_known(self):
        self.assertIn(self.report.classification, CLASSIFICATIONS)
        self.assertEqual(self.report.classification_label, CLASSIFICATIONS[self.report.classification][0])

    def test_scores_are_in_unit_interval(self):
        self.assertGreaterEqual(self.report.overall_score, 0)
        self.assertLessEqual(self.report.overall_score, 1)
        for metric in self.report.metrics:
            if metric.available:
                self.assertGreaterEqual(metric.score, 0)
                self.assertLessEqual(metric.score, 1)

    def test_comparison_is_symmetric_in_score(self):
        reverse = compare(samples.BINARY_SEARCH_REFORMATTED, samples.BINARY_SEARCH, "python")
        self.assertAlmostEqual(self.report.overall_score, reverse.overall_score, places=6)


class ErrorHierarchyTests(SimpleTestCase):
    def test_engine_errors_are_value_errors(self):
        for error in (EmptyInputError, InputTooLargeError, UnsupportedLanguageError):
            with self.subTest(error=error.__name__):
                self.assertTrue(issubclass(error, EngineError))
                self.assertTrue(issubclass(error, ValueError))
