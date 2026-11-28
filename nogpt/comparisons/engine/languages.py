"""Registry of supported languages.

Adding a language is a matter of adding a :class:`LanguageSpec` with a Pygments
lexer name. Token-based metrics then work automatically. A structural analyzer
(a function returning a :class:`~.structure.StructureProfile`) can optionally be
registered for deeper, syntax-aware comparison.
"""

from collections.abc import Callable
from dataclasses import dataclass

from .errors import UnsupportedLanguageError
from .structure import StructureProfile, python_structure


@dataclass(frozen=True)
class LanguageSpec:
    slug: str
    name: str
    pygments_lexer: str
    structural_analyzer: Callable[[str], StructureProfile] | None = None

    @property
    def has_structural_analysis(self) -> bool:
        return self.structural_analyzer is not None


LANGUAGES: dict[str, LanguageSpec] = {
    spec.slug: spec
    for spec in (
        LanguageSpec("python", "Python", "python", python_structure),
        LanguageSpec("javascript", "JavaScript", "javascript"),
        LanguageSpec("java", "Java", "java"),
        LanguageSpec("c", "C", "c"),
        LanguageSpec("cpp", "C++", "cpp"),
        LanguageSpec("text", "Plain text / other", "text"),
    )
}


def get_language(slug: str) -> LanguageSpec:
    try:
        return LANGUAGES[slug]
    except KeyError:
        supported = ", ".join(sorted(LANGUAGES))
        raise UnsupportedLanguageError(
            f"Unsupported language {slug!r}. Supported: {supported}."
        ) from None
