from django.test import TestCase
from django.urls import reverse

from comparisons.models import Comparison
from nogpt.testing import make_user, test_settings
from submissions.models import Language, Submission


@test_settings
class LandingTests(TestCase):
    def test_anonymous_user_sees_landing_page(self):
        response = self.client.get(reverse("dashboard:landing"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/landing.html")

    def test_authenticated_user_is_redirected_to_dashboard(self):
        self.client.force_login(make_user("alice@example.com"))
        response = self.client.get(reverse("dashboard:landing"))
        self.assertRedirects(response, reverse("dashboard:home"))


@test_settings
class HomeTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.python = Language.objects.get(slug="python")

    def submission(self, owner, title="s", code="x = 1\n"):
        return Submission.objects.create(owner=owner, title=title, language=self.python, code=code)

    def comparison(self, owner, status):
        a = self.submission(owner, code="a = 1\n")
        b = self.submission(owner, code="b = 2\n")
        return Comparison.objects.create(owner=owner, submission_a=a, submission_b=b, status=status)

    def test_empty_dashboard(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["submission_count"], 0)
        self.assertEqual(response.context["comparison_count"], 0)
        self.assertEqual(response.context["failed_count"], 0)

    def test_counts_only_include_own_data(self):
        self.comparison(self.alice, Comparison.Status.COMPLETED)
        self.comparison(self.alice, Comparison.Status.FAILED)
        self.comparison(self.alice, Comparison.Status.FAILED)
        self.comparison(self.bob, Comparison.Status.FAILED)

        self.client.force_login(self.alice)
        context = self.client.get(reverse("dashboard:home")).context
        self.assertEqual(context["submission_count"], 6)
        self.assertEqual(context["comparison_count"], 3)
        self.assertEqual(context["failed_count"], 2)
        self.assertTrue(all(c.owner == self.alice for c in context["recent_comparisons"]))

    def test_recent_submissions_are_capped_and_newest_first(self):
        for i in range(7):
            self.submission(self.alice, title=f"sub {i}")
        self.client.force_login(self.alice)
        recent = list(self.client.get(reverse("dashboard:home")).context["recent_submissions"])
        self.assertEqual(len(recent), 5)
        self.assertEqual(recent[0].title, "sub 6")
