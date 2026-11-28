import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse


class Language(models.Model):
    """A programming language users can submit code in.

    ``slug`` must match a key in ``comparisons.engine.languages.LANGUAGES``;
    rows are seeded by a data migration.
    """

    slug = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=64)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


def validate_code(code: str) -> None:
    """Shared validation for submitted source code."""
    if code is None or not code.strip():
        raise ValidationError("Code cannot be empty or whitespace only.", code="empty")
    if "\x00" in code:
        raise ValidationError("Code must be text (it contains null bytes).", code="binary")
    max_chars = settings.NOGPT_MAX_SUBMISSION_CHARS
    if len(code) > max_chars:
        raise ValidationError(
            "Code is too long (%(length)s characters; the limit is %(limit)s).",
            code="too_long",
            params={"length": f"{len(code):,}", "limit": f"{max_chars:,}"},
        )
    max_lines = settings.NOGPT_MAX_SUBMISSION_LINES
    lines = code.count("\n") + 1
    if lines > max_lines:
        raise ValidationError(
            "Code has too many lines (%(lines)s; the limit is %(limit)s).",
            code="too_many_lines",
            params={"lines": f"{lines:,}", "limit": f"{max_lines:,}"},
        )


class SubmissionQuerySet(models.QuerySet):
    def owned_by(self, user):
        return self.filter(owner=user)


class Submission(models.Model):
    class Kind(models.TextChoices):
        CANDIDATE = "candidate", "Code to check"
        REFERENCE = "reference", "Reference code (e.g. AI-generated)"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions"
    )
    title = models.CharField(max_length=200)
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="submissions")
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.CANDIDATE)
    code = models.TextField(validators=[validate_code])
    sha256 = models.CharField(max_length=64, editable=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SubmissionQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "-created_at"], name="submission_owner_recent")]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        super().clean()
        if self.language_id and not self.language.is_active:
            raise ValidationError({"language": "This language is not currently supported."})

    def save(self, *args, **kwargs):
        self.code = self.code.replace("\r\n", "\n")
        self.sha256 = hashlib.sha256(self.code.encode("utf-8")).hexdigest()
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("submissions:detail", args=[self.pk])

    @property
    def line_count(self) -> int:
        return self.code.count("\n") + 1
