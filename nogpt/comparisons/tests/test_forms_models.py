from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from comparisons.engine import CLASSIFICATIONS
from comparisons.forms import ExistingComparisonForm, PasteComparisonForm
from comparisons.models import Comparison, ComparisonResult, SimilarityMetric
from nogpt.testing import make_user, test_settings
from submissions.models import Language, Submission


class Fixtures(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.python = Language.objects.get(slug="python")
        self.java = Language.objects.get(slug="java")

    def submission(self, owner=None, language=None, title="s", code="x = 1\n"):
        return Submission.objects.create(
            owner=owner or self.alice, title=title, language=language or self.python, code=code
        )


class ExistingComparisonFormTests(Fixtures):
    def form(self, a, b, user=None):
        return ExistingComparisonForm({"submission_a": a.pk, "submission_b": b.pk}, user=user or self.alice)

    def test_valid_pair(self):
        self.assertTrue(self.form(self.submission(), self.submission(code="y = 2\n")).is_valid())

    def test_same_submission_is_rejected(self):
        a = self.submission()
        form = self.form(a, a)
        self.assertFalse(form.is_valid())
        self.assertIn("Choose two different submissions.", form.non_field_errors())

    def test_language_mismatch_is_rejected(self):
        form = self.form(self.submission(), self.submission(language=self.java, code="int x;"))
        self.assertFalse(form.is_valid())
        self.assertIn("Both submissions must use the same language.", form.non_field_errors())

    def test_other_users_submission_is_invalid_choice(self):
        form = self.form(self.submission(), self.submission(owner=self.bob))
        self.assertFalse(form.is_valid())
        self.assertIn("submission_b", form.errors)

    def test_choice_label_format(self):
        s = self.submission(title="Homework")
        label = ExistingComparisonForm(user=self.alice).fields["submission_a"].label_from_instance(s)
        self.assertEqual(label, f"Homework (Python, #{s.pk})")


class PasteComparisonFormTests(Fixtures):
    def data(self, **overrides):
        data = {
            "language": self.python.pk,
            "reference_title": "ref",
            "reference_code": "    x = 1\n",
            "candidate_title": "cand",
            "candidate_code": "y = 2\n",
        }
        data.update(overrides)
        return data

    def test_whitespace_is_preserved(self):
        form = PasteComparisonForm(self.data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["reference_code"], "    x = 1\n")

    def test_inactive_language_is_rejected(self):
        self.java.is_active = False
        self.java.save()
        form = PasteComparisonForm(self.data(language=self.java.pk))
        self.assertFalse(form.is_valid())
        self.assertIn("language", form.errors)

    def test_blank_code_is_rejected(self):
        form = PasteComparisonForm(self.data(candidate_code="   \n"))
        self.assertFalse(form.is_valid())
        self.assertIn("candidate_code", form.errors)


class ComparisonModelTests(Fixtures):
    def assertCleanFails(self, comparison, message):
        with self.assertRaises(ValidationError) as ctx:
            comparison.clean()
        self.assertIn(message, ctx.exception.messages)

    def test_self_comparison_is_rejected(self):
        a = self.submission()
        self.assertCleanFails(
            Comparison(owner=self.alice, submission_a=a, submission_b=a), "Choose two different submissions."
        )

    def test_cross_owner_comparison_is_rejected(self):
        comparison = Comparison(
            owner=self.alice, submission_a=self.submission(), submission_b=self.submission(owner=self.bob)
        )
        self.assertCleanFails(comparison, "You can only compare your own submissions.")

    def test_language_mismatch_is_rejected(self):
        comparison = Comparison(
            owner=self.alice,
            submission_a=self.submission(),
            submission_b=self.submission(language=self.java, code="int x;"),
        )
        self.assertCleanFails(comparison, "Both submissions must use the same language.")

    def test_valid_comparison_and_str(self):
        comparison = Comparison(
            owner=self.alice,
            submission_a=self.submission(title="A"),
            submission_b=self.submission(title="B", code="y = 2\n"),
        )
        comparison.clean()
        self.assertEqual(str(comparison), "A vs B")


class ResultModelTests(Fixtures):
    def setUp(self):
        super().setUp()
        comparison = Comparison.objects.create(
            owner=self.alice, submission_a=self.submission(), submission_b=self.submission(code="y\n")
        )
        self.result = ComparisonResult.objects.create(
            comparison=comparison,
            overall_score=Decimal("0.8765"),
            classification="similar_logic",
            summary="s",
            score_method="m",
        )

    def test_result_properties(self):
        self.assertEqual(self.result.percent, 88)
        self.assertEqual(self.result.classification_meaning, CLASSIFICATIONS["similar_logic"][1])
        self.assertIn("Similar logic", str(self.result))

    def metric(self, **kwargs):
        defaults = {"result": self.result, "name": "m", "label": "M", "weight": Decimal("0.5"), "explanation": "e"}
        defaults.update(kwargs)
        return SimilarityMetric.objects.create(**defaults)

    def test_metric_percent(self):
        self.assertEqual(self.metric(score=Decimal("0.5")).percent, 50)
        self.assertIsNone(self.metric(name="n", score=None, available=False).percent)

    def test_feature_rows(self):
        metric = self.metric(details={"a_features": {"for_loops": 2, "calls": 1}, "b_features": {"for_loops": 3}})
        self.assertEqual(metric.feature_rows, [("For loops", 2, 3), ("Calls", 1, 0)])
        self.assertEqual(self.metric(name="n").feature_rows, [])


@test_settings
class CreateViewPreselectTests(Fixtures):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)
        self.url = reverse("comparisons:create")

    def test_default_mode_is_paste(self):
        self.assertEqual(self.client.get(self.url).context["mode"], "paste")

    def test_query_params_preselect_existing_mode(self):
        a, b = self.submission(), self.submission(code="y\n")
        response = self.client.get(self.url, {"submission_a": a.pk, "submission_b": b.pk})
        self.assertEqual(response.context["mode"], "existing")
        self.assertEqual(response.context["existing_form"].initial, {"submission_a": a.pk, "submission_b": b.pk})

    def test_non_numeric_query_params_are_ignored(self):
        response = self.client.get(self.url, {"submission_a": "abc", "submission_b": "1; DROP"})
        self.assertEqual(response.context["mode"], "paste")
        self.assertFalse(response.context["has_submissions"])
