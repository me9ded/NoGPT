"""NoGPT code-comparison engine.

This package is deliberately independent of Django: it takes two strings and a
language slug and returns a :class:`ComparisonReport`. It can be used and
tested without a database or an HTTP request.

Example::

    from comparisons.engine import compare

    report = compare(reference_code, student_code, "python")
    report.classification   # e.g. "structural"
    report.overall_score    # e.g. 0.92
    report.summary          # plain-English explanation
"""

from .engine import ENGINE_VERSION, compare
from .errors import EmptyInputError, EngineError, InputTooLargeError, UnsupportedLanguageError
from .languages import LANGUAGES, LanguageSpec, get_language
from .report import (
    CLASSIFICATIONS,
    DISCLAIMER,
    ComparisonReport,
    DiffRow,
    MatchBlock,
    MetricResult,
)

__all__ = [
    "CLASSIFICATIONS",
    "DISCLAIMER",
    "ENGINE_VERSION",
    "LANGUAGES",
    "ComparisonReport",
    "DiffRow",
    "EmptyInputError",
    "EngineError",
    "InputTooLargeError",
    "LanguageSpec",
    "MatchBlock",
    "MetricResult",
    "UnsupportedLanguageError",
    "compare",
    "get_language",
]
