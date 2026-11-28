"""Result types produced by the engine. All are plain, JSON-serializable dataclasses."""

from dataclasses import asdict, dataclass, field

DISCLAIMER = (
    "Similarity scores describe how alike two pieces of code are. They do not "
    "prove that either was written by an AI or copied: short programs, standard "
    "algorithms, course templates and common idioms naturally look alike."
)

# slug -> (label, meaning)
CLASSIFICATIONS: dict[str, tuple[str, str]] = {
    "exact": (
        "Exact match",
        "The code is identical once whitespace, formatting and comments are ignored.",
    ),
    "structural": (
        "Structurally near-identical",
        "Same structure and token sequence; differences are limited to names, "
        "literal values, formatting or small edits.",
    ),
    "similar_logic": (
        "Similar logic, different implementation",
        "The programs share substantial structure or code fragments but are "
        "written differently in important ways.",
    ),
    "superficial": (
        "Superficial similarity",
        "The overlap is explained by common language patterns or very short "
        "inputs rather than shared implementation.",
    ),
    "distinct": (
        "Distinct implementations",
        "No meaningful similarity beyond what unrelated code typically shares.",
    ),
}


@dataclass
class MetricResult:
    name: str
    label: str
    score: float | None  # 0..1, None when unavailable
    weight: float  # effective weight used in the overall score (0 when unavailable)
    available: bool
    explanation: str
    details: dict = field(default_factory=dict)


@dataclass
class MatchBlock:
    """A run of identical normalized tokens shared by both inputs."""

    a_start_line: int
    a_end_line: int
    b_start_line: int
    b_end_line: int
    token_count: int


@dataclass
class DiffRow:
    """One row of a side-by-side diff. Line numbers are None on padding rows."""

    tag: str  # equal | replace | delete | insert
    a_line: int | None
    a_text: str
    b_line: int | None
    b_text: str
    a_in_match: bool = False
    b_in_match: bool = False


@dataclass
class ComparisonReport:
    engine_version: str
    language: str
    overall_score: float
    classification: str
    classification_label: str
    summary: str
    score_method: str
    metrics: list[MetricResult]
    matches: list[MatchBlock]
    diff: list[DiffRow]
    token_counts: dict[str, int]
    warnings: list[str]
    disclaimer: str = DISCLAIMER

    def metric(self, name: str) -> MetricResult:
        for metric in self.metrics:
            if metric.name == name:
                return metric
        raise KeyError(name)

    def to_dict(self) -> dict:
        return asdict(self)
