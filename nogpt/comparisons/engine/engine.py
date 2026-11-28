"""Entry point: compare two pieces of source code.

Scoring
-------
Four metrics in [0, 1] are computed (see ``METRIC_WEIGHTS``):

* ``lexical``            – SequenceMatcher ratio over the literal token values.
* ``normalized_tokens``  – the same ratio after identifiers/literals are replaced
                           by placeholders, so renaming variables does not hide
                           similarity.
* ``fingerprint``        – Jaccard similarity of winnowed 5-gram fingerprints of
                           the normalized tokens (order-independent, MOSS-style).
* ``structural``         – SequenceMatcher ratio over AST node types (Python only).

The overall score is the weighted mean of the *available* metrics. When a metric
is unavailable (no structural analyzer for the language, or the code does not
parse) its weight is redistributed proportionally to the others.

The classification is rule-based rather than a fixed cut-off on the overall
score; see ``_classify``.
"""

from .diff import MIN_MATCH_TOKENS, matching_blocks, side_by_side, similarity, token_matcher
from .errors import EmptyInputError, InputTooLargeError
from .fingerprint import jaccard, winnow
from .languages import get_language
from .report import CLASSIFICATIONS, ComparisonReport, MetricResult
from .structure import StructureProfile
from .tokens import Token, tokenize

ENGINE_VERSION = "1.0.0"

METRIC_WEIGHTS = {
    "lexical": 0.20,
    "normalized_tokens": 0.30,
    "fingerprint": 0.25,
    "structural": 0.25,
}

# Inputs shorter than this (in meaningful tokens) are too small for similarity
# to be informative; any overlap is reported as superficial.
MIN_MEANINGFUL_TOKENS = 30

# Classification thresholds.
STRUCTURAL_MATCH = 0.85
SIMILAR_LOGIC = 0.45
FINGERPRINT_SHARED = 0.25
COMMON_PATTERN_FLOOR = 0.40

# Sequence alignment is super-linear in the number of tokens, so the token
# count is the real bound on work per comparison. ~6,000 tokens is roughly
# 1,500 lines of typical code and keeps the worst case to a few seconds.
DEFAULT_MAX_CHARS = 50_000
DEFAULT_MAX_LINES = 2_000
DEFAULT_MAX_TOKENS = 6_000

_METRIC_TEXT = {
    "lexical": (
        "Lexical similarity",
        "Share of the literal token sequence (keywords, names, operators, values) "
        "that lines up between the two inputs. Whitespace and comments are ignored.",
    ),
    "normalized_tokens": (
        "Normalized token similarity",
        "Same as lexical, but every identifier becomes ID and every literal STR/NUM, "
        "so renamed variables or changed constants still match.",
    ),
    "fingerprint": (
        "Fingerprint overlap",
        "Jaccard overlap of winnowed 5-token fingerprints (the MOSS technique). It "
        "finds shared fragments even when code is reordered.",
    ),
    "structural": (
        "Structural (AST) similarity",
        "Similarity of the syntax-tree shapes, ignoring names, values and formatting.",
    ),
}


def _validate(code: str, label: str, max_chars: int, max_lines: int) -> str:
    if code is None or not code.strip():
        raise EmptyInputError(f"{label} is empty.")
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    if len(code) > max_chars:
        raise InputTooLargeError(f"{label} has {len(code):,} characters; the limit is {max_chars:,}.")
    line_count = code.count("\n") + 1
    if line_count > max_lines:
        raise InputTooLargeError(f"{label} has {line_count:,} lines; the limit is {max_lines:,}.")
    return code


def _metric(name: str, score: float | None, details: dict | None = None, reason: str | None = None) -> MetricResult:
    label, explanation = _METRIC_TEXT[name]
    if reason:
        explanation = f"{explanation} Unavailable: {reason}"
    return MetricResult(
        name=name,
        label=label,
        score=None if score is None else round(score, 4),
        weight=0.0,
        available=score is not None,
        explanation=explanation,
        details=details or {},
    )


def _structural_metric(code_a: str, code_b: str, analyzer) -> tuple[MetricResult, list[str]]:
    if analyzer is None:
        return _metric("structural", None, reason="no syntax analyzer for this language yet."), []
    profile_a: StructureProfile = analyzer(code_a)
    profile_b: StructureProfile = analyzer(code_b)
    warnings = []
    for label, profile in (("Code A", profile_a), ("Code B", profile_b)):
        if not profile.parsed:
            warnings.append(f"{label} could not be parsed ({profile.error}); structural analysis skipped.")
    if not (profile_a.parsed and profile_b.parsed):
        return _metric("structural", None, reason="the code could not be parsed."), warnings
    score = similarity(profile_a.node_types, profile_b.node_types)
    details = {
        "a_features": profile_a.features,
        "b_features": profile_b.features,
        "a_nodes": len(profile_a.node_types),
        "b_nodes": len(profile_b.node_types),
    }
    return _metric("structural", score, details), warnings


def _apply_weights(metrics: list[MetricResult]) -> tuple[float, str]:
    available = [m for m in metrics if m.available]
    total = sum(METRIC_WEIGHTS[m.name] for m in available)
    overall = 0.0
    parts = []
    for metric in available:
        metric.weight = round(METRIC_WEIGHTS[metric.name] / total, 4)
        overall += metric.weight * metric.score
        parts.append(f"{metric.weight:.2f} × {metric.label.lower()} ({metric.score:.2f})")
    method = "Weighted mean of the available metrics: " + " + ".join(parts) + f" = {overall:.2f}."
    return round(overall, 4), method


def _classify(exact: bool, overall: float, scores: dict[str, float | None], min_tokens: int) -> tuple[str, str]:
    """Return (classification, reason)."""
    normalized = scores["normalized_tokens"]
    fingerprint = scores["fingerprint"]
    structural = scores["structural"]
    structure_or_tokens = structural if structural is not None else normalized

    if exact:
        return "exact", "Both inputs are identical after removing whitespace and comments."

    if min_tokens < MIN_MEANINGFUL_TOKENS:
        if overall >= COMMON_PATTERN_FLOOR:
            return "superficial", (
                f"The shorter input has only {min_tokens} meaningful tokens, which is too little "
                "code for similarity to indicate a shared implementation."
            )
        return "distinct", "The inputs are short and share little."

    if normalized >= STRUCTURAL_MATCH and structure_or_tokens >= STRUCTURAL_MATCH:
        return "structural", (
            "Token sequences match closely once names and literals are abstracted"
            + (" and the syntax trees are nearly the same." if structural is not None else ".")
        )

    if fingerprint >= FINGERPRINT_SHARED or (overall >= SIMILAR_LOGIC and structure_or_tokens >= 0.6):
        return "similar_logic", (
            "The inputs share fragments or overall structure, but differ in how parts are written."
        )

    if overall >= COMMON_PATTERN_FLOOR:
        return "superficial", (
            "Abstracted tokens overlap moderately, but almost no code fragments are shared. "
            "This is typical of unrelated code in the same language (common keywords and idioms)."
        )

    return "distinct", "The inputs share little beyond basic language syntax."


def compare(
    code_a: str,
    code_b: str,
    language: str,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    max_lines: int = DEFAULT_MAX_LINES,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> ComparisonReport:
    """Compare two source-code strings written in ``language`` (a registry slug).

    Raises :class:`~.errors.EngineError` subclasses for empty, oversized or
    unsupported input. Unparseable code is *not* an error: structural analysis
    is skipped and a warning is added to the report.
    """
    spec = get_language(language)
    code_a = _validate(code_a, "Code A", max_chars, max_lines)
    code_b = _validate(code_b, "Code B", max_chars, max_lines)

    tokens_a: list[Token] = tokenize(code_a, spec.pygments_lexer)
    tokens_b: list[Token] = tokenize(code_b, spec.pygments_lexer)
    warnings: list[str] = []
    for label, toks in (("Code A", tokens_a), ("Code B", tokens_b)):
        if not toks:
            raise EmptyInputError(f"{label} contains no code (only whitespace or comments).")
        if len(toks) > max_tokens:
            raise InputTooLargeError(
                f"{label} has {len(toks):,} tokens; the limit is {max_tokens:,}. "
                "Compare a smaller excerpt (for example, one function or file)."
            )

    raw_a = [t.value for t in tokens_a]
    raw_b = [t.value for t in tokens_b]
    norm_a = [t.normalized for t in tokens_a]
    norm_b = [t.normalized for t in tokens_b]

    exact = raw_a == raw_b
    fp_a, fp_b = winnow(norm_a), winnow(norm_b)
    shared_fp = len(fp_a & fp_b)

    normalized_matcher = token_matcher(tokens_a, tokens_b)
    metrics = [
        _metric("lexical", similarity(raw_a, raw_b), {"raw_identical": code_a == code_b}),
        _metric("normalized_tokens", normalized_matcher.ratio()),
        _metric(
            "fingerprint",
            jaccard(fp_a, fp_b),
            {"a_fingerprints": len(fp_a), "b_fingerprints": len(fp_b), "shared": shared_fp},
        ),
    ]
    structural, structural_warnings = _structural_metric(code_a, code_b, spec.structural_analyzer)
    metrics.append(structural)
    warnings.extend(structural_warnings)

    overall, method = _apply_weights(metrics)
    min_tokens = min(len(tokens_a), len(tokens_b))
    if min_tokens < MIN_MEANINGFUL_TOKENS:
        warnings.append(
            f"At least one input has fewer than {MIN_MEANINGFUL_TOKENS} meaningful tokens; "
            "scores for very short code are unreliable."
        )

    scores = {m.name: m.score for m in metrics}
    classification, reason = _classify(exact, overall, scores, min_tokens)
    label, meaning = CLASSIFICATIONS[classification]

    blocks = matching_blocks(tokens_a, tokens_b, normalized_matcher)
    summary = f"{label}: {reason} {meaning}".strip()
    if blocks:
        largest = max(blocks, key=lambda b: b.token_count)
        summary += (
            f" {len(blocks)} shared block(s) of at least {MIN_MATCH_TOKENS} tokens were found; the largest spans "
            f"lines {largest.a_start_line}–{largest.a_end_line} of A and "
            f"{largest.b_start_line}–{largest.b_end_line} of B."
        )

    return ComparisonReport(
        engine_version=ENGINE_VERSION,
        language=spec.slug,
        overall_score=overall,
        classification=classification,
        classification_label=label,
        summary=summary,
        score_method=method,
        metrics=metrics,
        matches=blocks,
        diff=side_by_side(code_a, code_b, blocks),
        token_counts={"a": len(tokens_a), "b": len(tokens_b)},
        warnings=warnings,
    )
