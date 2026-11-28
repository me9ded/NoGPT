"""Language-agnostic tokenization built on Pygments.

Whitespace and comments are discarded (so formatting and commenting do not
affect similarity). Each remaining token gets two forms:

* ``value``      – the literal source text (used for lexical similarity);
* ``normalized`` – identifiers become ``ID``, strings ``STR`` and numbers
  ``NUM`` (used to detect renamed variables / changed constants).

Keywords, operators, punctuation and built-in names (``print``, ``len``, ...)
keep their value in both forms because they carry meaning.
"""

import bisect
import re
from dataclasses import dataclass
from functools import lru_cache

from pygments.lexer import Lexer
from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, Keyword, Literal, Name, Number, Operator, Punctuation, String, Text, Whitespace, _TokenType

_WORDS = re.compile(r"\w+|[^\w\s]")


@dataclass(frozen=True)
class Token:
    kind: str  # keyword | name | builtin | string | number | operator | punct | other
    value: str
    normalized: str
    line: int  # 1-based line number where the token starts


@lru_cache(maxsize=None)
def _lexer(name: str) -> Lexer:
    # stripnl/ensurenl off so character offsets map to the original text.
    return get_lexer_by_name(name, stripnl=False, ensurenl=False)


def _classify(ttype: _TokenType) -> str | None:
    """Map a Pygments token type to our coarse kind, or None to drop it."""
    if ttype in Whitespace or ttype in Comment or ttype in String.Doc:
        return None
    if ttype in Keyword:
        return "keyword"
    if ttype in Name.Builtin:
        return "builtin"
    if ttype in Name:
        return "name"
    if ttype in Number:
        return "number"
    if ttype in String or ttype in Literal:
        return "string"
    if ttype in Operator:
        return "operator"
    if ttype in Punctuation:
        return "punct"
    return "other"


def _normalize(kind: str, value: str) -> str:
    if kind == "name":
        return "ID"
    if kind == "string":
        return "STR"
    if kind == "number":
        return "NUM"
    return value


def tokenize(code: str, pygments_lexer: str) -> list[Token]:
    """Tokenize ``code`` with the named Pygments lexer."""
    line_starts = [0] + [m.end() for m in re.finditer("\n", code)]

    def line_of(offset: int) -> int:
        return bisect.bisect_right(line_starts, offset)

    tokens: list[Token] = []
    for offset, ttype, value in _lexer(pygments_lexer).get_tokens_unprocessed(code):
        kind = _classify(ttype)
        if kind is None or not value.strip():
            continue

        # Adjacent string fragments (quote, body, quote) form one literal.
        if kind == "string" and tokens and tokens[-1].kind == "string" and _contiguous(code, offset):
            prev = tokens[-1]
            tokens[-1] = Token("string", prev.value + value, "STR", prev.line)
            continue

        if kind == "other" or ttype in Text:
            # Plain-text lexers emit large chunks; split into words/symbols.
            for match in _WORDS.finditer(value):
                word = match.group()
                sub_kind = "name" if word[0].isalpha() or word[0] == "_" else (
                    "number" if word[0].isdigit() else "punct"
                )
                tokens.append(
                    Token(sub_kind, word, _normalize(sub_kind, word), line_of(offset + match.start()))
                )
            continue

        stripped = value.strip()
        lead = len(value) - len(value.lstrip())
        tokens.append(Token(kind, stripped, _normalize(kind, stripped), line_of(offset + lead)))
    return tokens


def _contiguous(code: str, offset: int) -> bool:
    """True if no whitespace separates this token from the previous character."""
    return offset > 0 and not code[offset - 1].isspace()
