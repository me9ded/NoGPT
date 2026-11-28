"""Unit tests for the Django-independent comparison engine."""

from django.test import SimpleTestCase

from comparisons.engine import (
    CLASSIFICATIONS,
    DISCLAIMER,
    EmptyInputError,
    InputTooLargeError,
    UnsupportedLanguageError,
    compare,
)
from comparisons.engine.fingerprint import jaccard, winnow
from comparisons.engine.structure import python_structure
from comparisons.engine.tokens import tokenize

from . import samples


class TokenizerTests(SimpleTestCase):
    def test_comments_and_whitespace_are_dropped(self):
        tokens = tokenize("x = 1  # comment\n\n\ny = 'a b'\n", "python")
        self.assertEqual([t.value for t in tokens], ["x", "=", "1", "y", "=", "'a b'"])
        self.assertEqual([t.line for t in tokens], [1, 1, 1, 4, 4, 4])

    def test_identifiers_and_literals_are_normalized_but_builtins_kept(self):
        tokens = tokenize("total = len(items) + 3\n", "python")
        self.assertEqual([t.normalized for t in tokens], ["ID", "=", "len", "(", "ID", ")", "+", "NUM"])

    def test_docstrings_are_ignored(self):
        with_doc = tokenize('def f():\n    """Docs."""\n    return 1\n', "python")
        without = tokenize("def f():\n    return 1\n", "python")
        self.assertEqual([t.value for t in with_doc], [t.value for t in without])

    def test_plain_text_is_split_into_words(self):
        tokens = tokenize("hello, world 42", "text")
        self.assertEqual([t.value for t in tokens], ["hello", ",", "world", "42"])


class FingerprintTests(SimpleTestCase):
    def test_identical_sequences_have_identical_fingerprints(self):
        seq = list("abcdefghijklmnop")
        self.assertEqual(jaccard(winnow(seq), winnow(seq)), 1.0)

    def test_disjoint_sequences_share_nothing(self):
        self.assertEqual(jaccard(winnow(list("abcdefghij")), winnow(list("klmnopqrst"))), 0.0)

    def test_short_sequences_still_fingerprint(self):
        self.assertEqual(len(winnow(["a", "b"])), 1)


class StructureTests(SimpleTestCase):
    def test_names_do_not_affect_structure(self):
        a = python_structure(samples.BINARY_SEARCH)
        b = python_structure(samples.BINARY_SEARCH_RENAMED)
        self.assertTrue(a.parsed and b.parsed)
        self.assertEqual(a.features, b.features)

    def test_recursion_is_detected(self):
        profile = python_structure(samples.BINARY_SEARCH_RECURSIVE)
        self.assertEqual(profile.features["recursive_functions"], 1)
        self.assertEqual(profile.features["loops"], 0)

    def test_syntax_error_is_reported_not_raised(self):
        profile = python_structure("def broken(:\n")
        self.assertFalse(profile.parsed)
        self.assertIn("SyntaxError", profile.error)


class CompareTests(SimpleTestCase):
    def assertScoreBetween(self, value, low, high):
        self.assertGreaterEqual(value, low)
        self.assertLessEqual(value, high)

    def test_identical_code_is_exact(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH, "python")
        self.assertEqual(report.classification, "exact")
        self.assertEqual(report.overall_score, 1.0)
        self.assertTrue(report.metric("lexical").details["raw_identical"])
        self.assertTrue(all(row.tag == "equal" for row in report.diff))

    def test_formatting_and_comment_changes_are_exact(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_REFORMATTED, "python")
        self.assertEqual(report.classification, "exact")
        self.assertFalse(report.metric("lexical").details["raw_identical"])
        self.assertEqual(report.metric("lexical").score, 1.0)

    def test_renamed_variables_are_structural_match(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_RENAMED, "python")
        self.assertEqual(report.classification, "structural")
        # Literal tokens differ a lot, normalized tokens barely differ.
        self.assertLess(report.metric("lexical").score, 0.75)
        self.assertGreater(report.metric("normalized_tokens").score, 0.95)
        self.assertGreater(report.metric("structural").score, 0.95)
        self.assertTrue(report.matches)

    def test_different_implementation_of_same_algorithm_is_similar_logic(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_RECURSIVE, "python")
        self.assertEqual(report.classification, "similar_logic")
        self.assertScoreBetween(report.overall_score, 0.45, 0.85)

    def test_unrelated_programs_are_distinct(self):
        report = compare(samples.BINARY_SEARCH, samples.WORD_STATS, "python")
        self.assertEqual(report.classification, "distinct")
        self.assertLess(report.overall_score, 0.4)
        self.assertEqual(report.matches, [])

    def test_short_common_snippets_are_superficial(self):
        report = compare("print('hello')\n", "print('goodbye')\n", "python")
        self.assertEqual(report.classification, "superficial")
        self.assertTrue(any("fewer than" in w for w in report.warnings))

    def test_syntax_error_skips_structural_metric_with_warning(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH + "\ndef broken(:\n", "python")
        structural = report.metric("structural")
        self.assertFalse(structural.available)
        self.assertIsNone(structural.score)
        self.assertEqual(structural.weight, 0.0)
        self.assertTrue(any("could not be parsed" in w for w in report.warnings))
        # Remaining weights are renormalized to 1.
        self.assertAlmostEqual(sum(m.weight for m in report.metrics), 1.0, places=3)

    def test_non_python_language_uses_token_metrics_only(self):
        report = compare(samples.JS_ADD, samples.JS_ADD_RENAMED, "javascript")
        self.assertFalse(report.metric("structural").available)
        self.assertGreater(report.metric("normalized_tokens").score, 0.9)
        self.assertIn(report.classification, {"structural", "superficial"})

    def test_weights_sum_to_one_and_method_is_explained(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_RECURSIVE, "python")
        self.assertAlmostEqual(sum(m.weight for m in report.metrics), 1.0, places=3)
        self.assertIn("Weighted mean", report.score_method)
        expected = sum(m.weight * m.score for m in report.metrics)
        self.assertAlmostEqual(report.overall_score, expected, places=3)

    def test_report_is_json_serializable_and_has_disclaimer(self):
        import json

        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_RENAMED, "python")
        data = json.loads(json.dumps(report.to_dict()))
        self.assertEqual(data["disclaimer"], DISCLAIMER)
        self.assertIn(report.classification, CLASSIFICATIONS)

    def test_diff_rows_flag_matching_lines(self):
        report = compare(samples.BINARY_SEARCH, samples.BINARY_SEARCH_RENAMED, "python")
        self.assertTrue(any(row.a_in_match for row in report.diff))
        self.assertTrue(any(row.tag == "replace" for row in report.diff))

    def test_crlf_line_endings_are_normalized(self):
        report = compare(samples.BINARY_SEARCH.replace("\n", "\r\n"), samples.BINARY_SEARCH, "python")
        self.assertEqual(report.classification, "exact")


class CompareValidationTests(SimpleTestCase):
    def test_empty_input_is_rejected(self):
        for blank in ("", "   \n\t "):
            with self.subTest(blank=blank), self.assertRaises(EmptyInputError):
                compare(blank, "x = 1", "python")

    def test_comment_only_input_is_rejected(self):
        with self.assertRaises(EmptyInputError):
            compare("# just a comment\n", "x = 1\n", "python")

    def test_unsupported_language_is_rejected(self):
        with self.assertRaises(UnsupportedLanguageError):
            compare("x", "y", "cobol")

    def test_limits_are_enforced(self):
        with self.assertRaises(InputTooLargeError):
            compare("x = 1\n" * 10, "x = 1\n", "python", max_lines=5)
        with self.assertRaises(InputTooLargeError):
            compare("x" * 101, "x", "python", max_chars=100)
        with self.assertRaises(InputTooLargeError):
            compare("a, " * 50, "a", "python", max_tokens=20)
