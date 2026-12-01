from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from nogpt.middleware import ContentSecurityPolicyMiddleware, build_policy


class BuildPolicyTests(SimpleTestCase):
    @override_settings(GOOGLE_LOGIN_ENABLED=False)
    def test_form_action_is_self_only_without_google(self):
        policy = build_policy()
        self.assertTrue(policy.endswith("form-action 'self'"))
        self.assertNotIn("accounts.google.com", policy)

    @override_settings(GOOGLE_LOGIN_ENABLED=True)
    def test_google_is_allowed_as_form_action_when_enabled(self):
        self.assertIn("form-action 'self' https://accounts.google.com", build_policy())

    def test_policy_is_strict(self):
        policy = build_policy()
        for directive in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "frame-ancestors 'none'"):
            with self.subTest(directive=directive):
                self.assertIn(directive, policy)
        self.assertNotIn("unsafe-inline", policy)


class ContentSecurityPolicyMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def run_middleware(self, path, response=None):
        middleware = ContentSecurityPolicyMiddleware(lambda request: response or HttpResponse("ok"))
        return middleware(self.factory.get(path))

    def test_header_is_added(self):
        response = self.run_middleware("/")
        self.assertEqual(response["Content-Security-Policy"], build_policy())

    def test_existing_header_is_not_overridden(self):
        custom = HttpResponse("ok")
        custom["Content-Security-Policy"] = "default-src 'none'"
        response = self.run_middleware("/", custom)
        self.assertEqual(response["Content-Security-Policy"], "default-src 'none'")

    def test_admin_paths_are_skipped(self):
        response = self.run_middleware("/admin/login/")
        self.assertNotIn("Content-Security-Policy", response)
