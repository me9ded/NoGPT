"""Project-wide middleware."""

from django.conf import settings

# Everything is served from our own origin; no inline scripts or styles are used.
# form-action allows the redirect to Google's consent screen when Google sign-in
# is enabled.
_BASE_POLICY = {
    "default-src": "'self'",
    "script-src": "'self'",
    "style-src": "'self'",
    "img-src": "'self' data:",
    "font-src": "'self'",
    "connect-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'self'",
    "frame-ancestors": "'none'",
    "form-action": "'self'",
}


def build_policy() -> str:
    policy = dict(_BASE_POLICY)
    if getattr(settings, "GOOGLE_LOGIN_ENABLED", False):
        policy["form-action"] += " https://accounts.google.com"
    return "; ".join(f"{directive} {value}" for directive, value in policy.items())


class ContentSecurityPolicyMiddleware:
    """Adds a strict Content-Security-Policy header unless a view already set one."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.policy = build_policy()

    def __call__(self, request):
        response = self.get_response(request)
        # The Django admin relies on a few inline styles; keep it functional.
        if request.path.startswith("/admin/"):
            return response
        response.headers.setdefault("Content-Security-Policy", self.policy)
        return response
