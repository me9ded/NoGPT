"""Application services: the only place that runs the engine and persists results.

Views call these functions; they contain no HTTP logic and can be used from
management commands, tests or a future background worker.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from submissions.models import Language, Submission

from . import engine
from .models import Comparison, ComparisonResult, SimilarityMetric

logger = logging.getLogger(__name__)

GENERIC_FAILURE = "The comparison could not be completed because of an internal error."


def _dec(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(round(value, 4)))


def run_comparison(*, owner, submission_a: Submission, submission_b: Submission) -> Comparison:
    """Create a comparison between two of ``owner``'s submissions and run it.

    Raises ``PermissionDenied`` if either submission belongs to someone else
    and ``django.core.exceptions.ValidationError`` for invalid pairs. Engine input errors and
    unexpected failures are recorded on the returned comparison with
    ``status=failed`` (unexpected failures are also logged with a traceback).
    """
    if submission_a.owner_id != owner.pk or submission_b.owner_id != owner.pk:
        raise PermissionDenied("You can only compare your own submissions.")

    comparison = Comparison(owner=owner, submission_a=submission_a, submission_b=submission_b)
    comparison.full_clean()
    comparison.save()

    try:
        report = engine.compare(
            submission_a.code,
            submission_b.code,
            submission_a.language.slug,
            max_chars=settings.NOGPT_MAX_SUBMISSION_CHARS,
            max_lines=settings.NOGPT_MAX_SUBMISSION_LINES,
        )
    except engine.EngineError as exc:
        _mark_failed(comparison, str(exc))
        return comparison
    except Exception:
        logger.exception("Comparison %s failed unexpectedly", comparison.pk)
        _mark_failed(comparison, GENERIC_FAILURE)
        return comparison

    _store_report(comparison, report)
    return comparison


def _mark_failed(comparison: Comparison, message: str) -> None:
    comparison.status = Comparison.Status.FAILED
    comparison.error_message = message
    comparison.completed_at = timezone.now()
    comparison.save(update_fields=["status", "error_message", "completed_at"])


@transaction.atomic
def _store_report(comparison: Comparison, report: engine.ComparisonReport) -> None:
    data = report.to_dict()
    result = ComparisonResult.objects.create(
        comparison=comparison,
        overall_score=_dec(report.overall_score),
        classification=report.classification,
        summary=report.summary,
        score_method=report.score_method,
        warnings=report.warnings,
        token_counts=report.token_counts,
        matches=data["matches"],
        diff=data["diff"],
    )
    SimilarityMetric.objects.bulk_create(
        SimilarityMetric(
            result=result,
            name=metric.name,
            label=metric.label,
            score=_dec(metric.score),
            weight=_dec(metric.weight),
            available=metric.available,
            explanation=metric.explanation,
            details=metric.details,
        )
        for metric in report.metrics
    )
    comparison.status = Comparison.Status.COMPLETED
    comparison.engine_version = report.engine_version
    comparison.completed_at = timezone.now()
    comparison.save(update_fields=["status", "engine_version", "completed_at"])


@dataclass
class SnippetInput:
    title: str
    code: str


@transaction.atomic
def compare_snippets(
    *, owner, language: Language, reference: SnippetInput, candidate: SnippetInput
) -> Comparison:
    """Save two pasted snippets as submissions, then compare them."""
    submissions = []
    for snippet, kind in ((reference, Submission.Kind.REFERENCE), (candidate, Submission.Kind.CANDIDATE)):
        submission = Submission(
            owner=owner, title=snippet.title, language=language, kind=kind, code=snippet.code
        )
        submission.full_clean()
        submission.save()
        submissions.append(submission)
    return run_comparison(owner=owner, submission_a=submissions[0], submission_b=submissions[1])

