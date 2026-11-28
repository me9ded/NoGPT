from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.urls import reverse

from .engine import CLASSIFICATIONS

_unit_interval = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("1"))]


class ComparisonQuerySet(models.QuerySet):
    def owned_by(self, user):
        return self.filter(owner=user)


class Comparison(models.Model):
    """A request to compare two submissions owned by the same user."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comparisons"
    )
    submission_a = models.ForeignKey(
        "submissions.Submission", on_delete=models.CASCADE, related_name="comparisons_as_a"
    )
    submission_b = models.ForeignKey(
        "submissions.Submission", on_delete=models.CASCADE, related_name="comparisons_as_b"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    error_message = models.TextField(blank=True)
    engine_version = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    objects = ComparisonQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "-created_at"], name="comparison_owner_recent")]
        constraints = [
            models.CheckConstraint(
                condition=~Q(submission_a=F("submission_b")), name="comparison_distinct_submissions"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.submission_a} vs {self.submission_b}"

    def clean(self):
        super().clean()
        if not (self.submission_a_id and self.submission_b_id):
            return
        if self.submission_a_id == self.submission_b_id:
            raise ValidationError("Choose two different submissions.")
        if self.owner_id and (
            self.submission_a.owner_id != self.owner_id or self.submission_b.owner_id != self.owner_id
        ):
            raise ValidationError("You can only compare your own submissions.")
        if self.submission_a.language_id != self.submission_b.language_id:
            raise ValidationError("Both submissions must use the same language.")

    def get_absolute_url(self) -> str:
        return reverse("comparisons:detail", args=[self.pk])


class ComparisonResult(models.Model):
    comparison = models.OneToOneField(Comparison, on_delete=models.CASCADE, related_name="result")
    overall_score = models.DecimalField(max_digits=5, decimal_places=4, validators=_unit_interval)
    classification = models.CharField(
        max_length=20, choices=[(slug, label) for slug, (label, _) in CLASSIFICATIONS.items()]
    )
    summary = models.TextField()
    score_method = models.TextField()
    warnings = models.JSONField(default=list, blank=True)
    token_counts = models.JSONField(default=dict)
    matches = models.JSONField(default=list, blank=True)
    diff = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.get_classification_display()} ({self.overall_score})"

    @property
    def classification_meaning(self) -> str:
        return CLASSIFICATIONS[self.classification][1]

    @property
    def percent(self) -> int:
        return round(float(self.overall_score) * 100)


class SimilarityMetric(models.Model):
    result = models.ForeignKey(ComparisonResult, on_delete=models.CASCADE, related_name="metrics")
    name = models.CharField(max_length=40)
    label = models.CharField(max_length=80)
    score = models.DecimalField(
        max_digits=5, decimal_places=4, null=True, blank=True, validators=_unit_interval
    )
    weight = models.DecimalField(max_digits=5, decimal_places=4, validators=_unit_interval)
    available = models.BooleanField(default=True)
    explanation = models.TextField()
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["result", "name"], name="metric_unique_per_result"),
        ]

    def __str__(self) -> str:
        return f"{self.label}: {self.score}"

    @property
    def percent(self) -> int | None:
        return None if self.score is None else round(float(self.score) * 100)

    @property
    def feature_rows(self) -> list[tuple[str, int, int]]:
        """(label, count in A, count in B) for structural metrics; empty otherwise."""
        a = self.details.get("a_features") or {}
        b = self.details.get("b_features") or {}
        return [(key.replace("_", " ").capitalize(), a[key], b.get(key, 0)) for key in a]
