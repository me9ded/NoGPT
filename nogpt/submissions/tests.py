import hashlib

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from comparisons.models import Comparison
from nogpt.testing import make_user, test_settings

from .forms import SubmissionForm
from .models import Language, Submission, validate_code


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


class ValidateCodeTests(TestCase):
    def assertInvalid(self, code, error_code):
        with self.assertRaises(ValidationError) as ctx:
            validate_code(code)
        self.assertEqual(ctx.exception.code, error_code)

    def test_empty_and_none_are_rejected(self):
        self.assertInvalid("", "empty")
        self.assertInvalid(None, "empty")

    def test_null_bytes_are_rejected(self):
        self.assertInvalid("x = 1\x00\n", "binary")

    @override_settings(NOGPT_MAX_SUBMISSION_CHARS=10, NOGPT_MAX_SUBMISSION_LINES=1000)
    def test_char_limit_boundary(self):
        validate_code("x" * 10)
        self.assertInvalid("x" * 11, "too_long")

    @override_settings(NOGPT_MAX_SUBMISSION_CHARS=1000, NOGPT_MAX_SUBMISSION_LINES=3)
    def test_line_limit_boundary(self):
        validate_code("a\nb\nc")
        self.assertInvalid("a\nb\nc\nd", "too_many_lines")


class SubmissionModelTests(TestCase):
    def setUp(self):
        self.user = make_user("alice@example.com")

    def create(self, code="x = 1\n", title="t"):
        return Submission.objects.create(owner=self.user, title=title, language=python(), code=code)

    def test_sha256_matches_normalized_code(self):
        submission = self.create(code="x = 1\r\n")
        self.assertEqual(submission.sha256, hashlib.sha256(b"x = 1\n").hexdigest())

    def test_sha256_is_recomputed_on_change(self):
        submission = self.create()
        original = submission.sha256
        submission.code = "x = 2\n"
        submission.save()
        self.assertNotEqual(submission.sha256, original)

    def test_identical_code_has_identical_hash(self):
        self.assertEqual(self.create().sha256, self.create().sha256)

    def test_line_count_and_str(self):
        submission = self.create(code="a\nb\nc", title="Homework")
        self.assertEqual(submission.line_count, 3)
        self.assertEqual(str(submission), "Homework")

    def test_clean_rejects_inactive_language(self):
        java = Language.objects.get(slug="java")
        java.is_active = False
        java.save()
        submission = Submission(owner=self.user, title="t", language=java, code="int x;")
        with self.assertRaises(ValidationError) as ctx:
            submission.clean()
        self.assertIn("language", ctx.exception.message_dict)


class SubmissionFormTests(TestCase):
    def test_inactive_languages_are_not_offered(self):
        Language.objects.filter(slug="java").update(is_active=False)
        slugs = set(SubmissionForm().fields["language"].queryset.values_list("slug", flat=True))
        self.assertNotIn("java", slugs)
        self.assertIn("python", slugs)

    def test_code_whitespace_is_preserved(self):
        form = SubmissionForm(
            {"title": "t", "language": python().pk, "kind": "candidate", "code": "\n    x = 1\n\n"}
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["code"], "\n    x = 1\n\n")


@test_settings
class SubmissionListDetailTests(TestCase):
    def setUp(self):
        self.user = make_user("alice@example.com")
        self.client.force_login(self.user)

    def create(self, title, code):
        return Submission.objects.create(owner=self.user, title=title, language=python(), code=code)

    def test_list_is_paginated(self):
        for i in range(25):
            self.create(f"s{i}", f"x = {i}\n")
        url = reverse("submissions:list")
        first = self.client.get(url)
        self.assertEqual(len(first.context["submissions"]), 20)
        self.assertTrue(first.context["is_paginated"])
        second = self.client.get(url, {"page": 2})
        self.assertEqual(len(second.context["submissions"]), 5)

    def test_detail_lists_related_comparisons(self):
        a = self.create("A", "a = 1\n")
        b = self.create("B", "b = 2\n")
        c = self.create("C", "c = 3\n")
        related = Comparison.objects.create(owner=self.user, submission_a=b, submission_b=a)
        Comparison.objects.create(owner=self.user, submission_a=b, submission_b=c)
        response = self.client.get(a.get_absolute_url())
        self.assertEqual(list(response.context["comparisons"]), [related])
