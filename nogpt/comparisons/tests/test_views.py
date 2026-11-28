from django.test import TestCase
from django.urls import reverse

from comparisons import services
from comparisons.models import Comparison
from nogpt.testing import make_user, test_settings
from submissions.models import Language, Submission

from . import samples


@test_settings
class ComparisonViewTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.python = Language.objects.get(slug="python")
        self.url = reverse("comparisons:create")

    def paste(self, reference=samples.BINARY_SEARCH, candidate=samples.BINARY_SEARCH_RENAMED, **extra):
        data = {
            "mode": "paste",
            "language": self.python.pk,
            "reference_title": "AI solution",
            "reference_code": reference,
            "candidate_title": "Student solution",
            "candidate_code": candidate,
        }
        data.update(extra)
        return self.client.post(self.url, data)

    def test_requires_login(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.paste().status_code, 302)
        self.assertFalse(Comparison.objects.exists())

    def test_paste_flow_runs_comparison_and_shows_results(self):
        self.client.force_login(self.alice)
        response = self.paste()
        comparison = Comparison.objects.get()
        self.assertRedirects(response, comparison.get_absolute_url())

        page = self.client.get(comparison.get_absolute_url())
        self.assertContains(page, "Structurally near-identical")
        self.assertContains(page, "How the score was calculated")
        self.assertContains(page, "Side-by-side comparison")
        self.assertContains(page, "do not prove")
        self.assertContains(page, 'class="del')

    def test_paste_flow_validates_input(self):
        self.client.force_login(self.alice)
        response = self.paste(candidate="   ")
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "cannot be empty", status_code=400)
        self.assertFalse(Submission.objects.exists())

    def test_unknown_mode_is_rejected(self):
        self.client.force_login(self.alice)
        response = self.client.post(self.url, {"mode": "other"})
        self.assertEqual(response.status_code, 400)

    def test_existing_flow_with_own_submissions(self):
        a = Submission.objects.create(owner=self.alice, title="A", language=self.python, code=samples.BINARY_SEARCH)
        b = Submission.objects.create(owner=self.alice, title="B", language=self.python, code=samples.WORD_STATS)
        self.client.force_login(self.alice)
        response = self.client.post(self.url, {"mode": "existing", "submission_a": a.pk, "submission_b": b.pk})
        comparison = Comparison.objects.get()
        self.assertRedirects(response, comparison.get_absolute_url())
        self.assertEqual(comparison.result.classification, "distinct")

    def test_existing_flow_rejects_other_users_submission(self):
        mine = Submission.objects.create(owner=self.alice, title="A", language=self.python, code="x = 1\n")
        theirs = Submission.objects.create(owner=self.bob, title="B", language=self.python, code="x = 1\n")
        self.client.force_login(self.alice)
        response = self.client.post(self.url, {"mode": "existing", "submission_a": mine.pk, "submission_b": theirs.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Comparison.objects.exists())

    def test_existing_flow_rejects_same_submission(self):
        mine = Submission.objects.create(owner=self.alice, title="A", language=self.python, code="x = 1\n")
        self.client.force_login(self.alice)
        response = self.client.post(self.url, {"mode": "existing", "submission_a": mine.pk, "submission_b": mine.pk})
        self.assertContains(response, "two different submissions", status_code=400)

    def test_failed_comparison_is_shown_with_error(self):
        self.client.force_login(self.alice)
        response = self.paste(reference="# comment only\n")
        comparison = Comparison.objects.get()
        self.assertEqual(comparison.status, Comparison.Status.FAILED)
        page = self.client.get(response["Location"])
        self.assertContains(page, "Comparison failed")
        self.assertContains(page, "no code")

    def test_code_in_diff_is_escaped(self):
        self.client.force_login(self.alice)
        evil = "x = '<script>alert(1)</script>'\n" * 3
        self.paste(reference=evil, candidate=evil, language=Language.objects.get(slug="text").pk)
        page = self.client.get(Comparison.objects.get().get_absolute_url())
        self.assertNotContains(page, "<script>alert(1)")
        self.assertContains(page, "&lt;script&gt;")


@test_settings
class ComparisonOwnershipTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.comparison = services.compare_snippets(
            owner=self.alice,
            language=Language.objects.get(slug="python"),
            reference=services.SnippetInput("Alice ref", samples.BINARY_SEARCH),
            candidate=services.SnippetInput("Alice work", samples.BINARY_SEARCH_RENAMED),
        )

    def test_other_user_gets_404(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(self.comparison.get_absolute_url()).status_code, 404)
        delete_url = reverse("comparisons:delete", args=[self.comparison.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 404)
        self.assertEqual(self.client.post(delete_url).status_code, 404)
        self.assertTrue(Comparison.objects.filter(pk=self.comparison.pk).exists())

    def test_other_user_list_and_dashboard_are_empty(self):
        self.client.force_login(self.bob)
        self.assertNotContains(self.client.get(reverse("comparisons:list")), "Alice")
        self.assertNotContains(self.client.get(reverse("dashboard:home")), "Alice")

    def test_existing_form_does_not_offer_other_users_submissions(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("comparisons:create"))
        self.assertNotContains(response, "Alice ref")

    def test_owner_can_view_and_delete(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(self.comparison.get_absolute_url()).status_code, 200)
        dashboard = self.client.get(reverse("dashboard:home"))
        self.assertEqual(dashboard.context["comparison_count"], 1)
        response = self.client.post(reverse("comparisons:delete", args=[self.comparison.pk]))
        self.assertRedirects(response, reverse("comparisons:list"))
        self.assertFalse(Comparison.objects.exists())
        self.assertEqual(Submission.objects.count(), 2)  # submissions are kept

    def test_deleting_submission_cascades_to_comparison(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("submissions:delete", args=[self.comparison.submission_a.pk]))
        self.assertFalse(Comparison.objects.exists())
