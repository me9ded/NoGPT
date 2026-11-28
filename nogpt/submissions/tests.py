from django.test import TestCase, override_settings
from django.urls import reverse

from nogpt.testing import make_user, test_settings

from .models import Language, Submission


def python():
    return Language.objects.get(slug="python")


@test_settings
class SubmissionCreateTests(TestCase):
    def setUp(self):
        self.user = make_user("alice@example.com")
        self.client.force_login(self.user)
        self.url = reverse("submissions:create")

    def post(self, **overrides):
        data = {"title": "Homework 1", "language": python().pk, "kind": "candidate", "code": "print('hi')\n"}
        data.update(overrides)
        return self.client.post(self.url, data)

    def test_anonymous_users_are_redirected_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("account_login"), response["Location"])

    def test_valid_submission_is_saved_for_current_user(self):
        response = self.post(code="x = 1\r\ny = 2\r\n")
        submission = Submission.objects.get()
        self.assertRedirects(response, submission.get_absolute_url())
        self.assertEqual(submission.owner, self.user)
        self.assertEqual(submission.code, "x = 1\ny = 2\n")  # CRLF normalized
        self.assertEqual(len(submission.sha256), 64)

    def test_leading_indentation_is_preserved(self):
        self.post(code="    return x\n")
        self.assertEqual(Submission.objects.get().code, "    return x\n")

    def test_empty_and_whitespace_code_are_rejected(self):
        for code in ("", "   \n\t  "):
            with self.subTest(code=code):
                response = self.post(code=code)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "errorlist")
        self.assertFalse(Submission.objects.exists())

    @override_settings(NOGPT_MAX_SUBMISSION_CHARS=20)
    def test_oversized_code_is_rejected(self):
        response = self.post(code="x = 1\n" * 10)
        self.assertContains(response, "too long")
        self.assertFalse(Submission.objects.exists())

    @override_settings(NOGPT_MAX_SUBMISSION_LINES=3)
    def test_too_many_lines_is_rejected(self):
        response = self.post(code="x = 1\n" * 5)
        self.assertContains(response, "too many lines")

    def test_unknown_or_inactive_language_is_rejected(self):
        self.post(language=999_999)
        Language.objects.filter(slug="java").update(is_active=False)
        self.post(language=Language.objects.get(slug="java").pk)
        self.assertFalse(Submission.objects.exists())

    def test_missing_title_is_rejected(self):
        self.post(title="")
        self.assertFalse(Submission.objects.exists())


@test_settings
class SubmissionOwnershipTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.bob = make_user("bob@example.com")
        self.submission = Submission.objects.create(
            owner=self.alice, title="Alice's secret", language=python(), code="x = 1\n"
        )

    def test_owner_can_view(self):
        self.client.force_login(self.alice)
        response = self.client.get(self.submission.get_absolute_url())
        self.assertContains(response, "Alice&#x27;s secret")

    def test_other_user_gets_404_on_detail_and_delete(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(self.submission.get_absolute_url()).status_code, 404)
        delete_url = reverse("submissions:delete", args=[self.submission.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 404)
        self.assertEqual(self.client.post(delete_url).status_code, 404)
        self.assertTrue(Submission.objects.filter(pk=self.submission.pk).exists())

    def test_list_only_shows_own_submissions(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("submissions:list"))
        self.assertNotContains(response, "Alice")

    def test_delete_requires_post_and_owner(self):
        self.client.force_login(self.alice)
        delete_url = reverse("submissions:delete", args=[self.submission.pk])
        self.client.get(delete_url)
        self.assertTrue(Submission.objects.filter(pk=self.submission.pk).exists())
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse("submissions:list"))
        self.assertFalse(Submission.objects.filter(pk=self.submission.pk).exists())

    def test_code_is_html_escaped(self):
        self.submission.code = "<script>alert('x')</script>\n"
        self.submission.save()
        self.client.force_login(self.alice)
        response = self.client.get(self.submission.get_absolute_url())
        self.assertNotContains(response, "<script>alert")
        self.assertContains(response, "&lt;script&gt;")


class LanguageSeedTests(TestCase):
    def test_languages_match_engine_registry(self):
        from comparisons.engine import LANGUAGES

        self.assertEqual(set(Language.objects.values_list("slug", flat=True)), set(LANGUAGES))
