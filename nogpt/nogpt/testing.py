"""Shared helpers for tests.

``test_settings`` makes the test suite independent of the developer's .env:
no HTTPS redirect, in-memory email, rate limits off (a dedicated test turns
them back on).
"""

from django.contrib.auth import get_user_model
from django.test import override_settings

PASSWORD = "Correct-Horse-42!"

test_settings = override_settings(
    SECURE_SSL_REDIRECT=False,
    SESSION_COOKIE_SECURE=False,
    CSRF_COOKIE_SECURE=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    ACCOUNT_RATE_LIMITS=False,
    ACCOUNT_EMAIL_VERIFICATION="optional",
    # Tests don't run collectstatic, so never require the static manifest.
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)


def make_user(email: str, password: str = PASSWORD):
    username = email.split("@")[0]
    return get_user_model().objects.create_user(username=username, email=email, password=password)
