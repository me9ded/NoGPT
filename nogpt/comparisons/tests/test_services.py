from decimal import Decimal
from unittest import mock

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from comparisons import services
from comparisons.models import Comparison, ComparisonResult, SimilarityMetric
from nogpt.testing import make_user
from submissions.models import Language, Submission

from . import samples


class ServiceTestCase(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.python = Language.objects.get(slug="python")

    def submission(self, code, owner=None, language=None, title="s"):
        return Submission.objects.create(
            owner=owner or self.alice, title=title, language=language or self.python, code=code
        )


class RunComparisonTests(ServiceTestCase):
    def test_result_and_metrics_are_persisted(self):
        a = self.submission(samples.BINARY_SEARCH)
        b = self.submission(samples.BINARY_SEARCH_RENAMED)
        comparison = services.run_comparison(owner=self.alice, submission_a=a, submission_b=b)

        comparison.refresh_from_db()
        self.assertEqual(comparison.status, Comparison.Status.COMPLETED)
        self.assertIsNotNone(comparison.completed_at)
        self.assertEqual(comparison.engine_version, "1.0.0")

        result = ComparisonResult.objects.get(comparison=comparison)
        self.assertEqual(result.classification, "structural")
        self.assertGreater(result.overall_score, Decimal("0.85"))
        self.assertTrue(result.matches)
        self.assertTrue(result.diff)
        self.assertEqual(
            set(result.metrics.values_list("name", flat=True)),
            {"lexical", "normalized_tokens", "fingerprint", "structural"},
        )
        weights = sum(m.weight for m in result.metrics.filter(available=True))
        self.assertAlmostEqual(float(weights), 1.0, places=3)

    def test_other_users_submission_is_forbidden(self):
        mine = self.submission(samples.BINARY_SEARCH)
        theirs = self.submission(samples.BINARY_SEARCH, owner=self.bob)
        with self.assertRaises(PermissionDenied):
            services.run_comparison(owner=self.alice, submission_a=mine, submission_b=theirs)
        self.assertFalse(Comparison.objects.exists())

    def test_language_mismatch_is_rejected(self):
        a = self.submission(samples.BINARY_SEARCH)
        b = self.submission("let x = 1;", language=Language.objects.get(slug="javascript"))
        with self.assertRaises(ValidationError):
            services.run_comparison(owner=self.alice, submission_a=a, submission_b=b)

    def test_same_submission_twice_is_rejected(self):
        a = self.submission(samples.BINARY_SEARCH)
        with self.assertRaises(ValidationError):
            services.run_comparison(owner=self.alice, submission_a=a, submission_b=a)

    def test_database_rejects_self_comparison(self):
        a = self.submission(samples.BINARY_SEARCH)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comparison.objects.create(owner=self.alice, submission_a=a, submission_b=a)

    def test_engine_input_error_is_recorded_as_failure(self):
        a = self.submission("# only a comment\n")
        b = self.submission(samples.BINARY_SEARCH)
        comparison = services.run_comparison(owner=self.alice, submission_a=a, submission_b=b)
        self.assertEqual(comparison.status, Comparison.Status.FAILED)
        self.assertIn("no code", comparison.error_message)
        self.assertFalse(ComparisonResult.objects.exists())

    def test_unexpected_error_is_logged_and_recorded(self):
        a = self.submission(samples.BINARY_SEARCH)
        b = self.submission(samples.BINARY_SEARCH_RENAMED)
        with mock.patch("comparisons.services.engine.compare", side_effect=RuntimeError("boom")), \
                self.assertLogs("comparisons.services", level="ERROR") as logs:
            comparison = services.run_comparison(owner=self.alice, submission_a=a, submission_b=b)
        self.assertEqual(comparison.status, Comparison.Status.FAILED)
        self.assertEqual(comparison.error_message, services.GENERIC_FAILURE)
        self.assertIn("boom", "\n".join(logs.output))


class CompareSnippetsTests(ServiceTestCase):
    def test_creates_reference_and_candidate_submissions(self):
        comparison = services.compare_snippets(
            owner=self.alice,
            language=self.python,
            reference=services.SnippetInput("AI answer", samples.BINARY_SEARCH),
            candidate=services.SnippetInput("Student", samples.BINARY_SEARCH_RECURSIVE),
        )
        self.assertEqual(comparison.submission_a.kind, Submission.Kind.REFERENCE)
        self.assertEqual(comparison.submission_b.kind, Submission.Kind.CANDIDATE)
        self.assertEqual(comparison.result.classification, "similar_logic")
        self.assertEqual(SimilarityMetric.objects.filter(result=comparison.result).count(), 4)

    def test_invalid_snippet_creates_nothing(self):
        with self.assertRaises(ValidationError):
            services.compare_snippets(
                owner=self.alice,
                language=self.python,
                reference=services.SnippetInput("ok", samples.BINARY_SEARCH),
                candidate=services.SnippetInput("blank", "   "),
            )
        self.assertFalse(Submission.objects.exists())
        self.assertFalse(Comparison.objects.exists())
