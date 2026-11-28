"""Matching blocks and side-by-side line diffs."""

from collections.abc import Sequence
from difflib import SequenceMatcher

from .report import DiffRow, MatchBlock
from .tokens import Token

# Shorter shared runs are usually coincidental (e.g. "for ID in range ( ID )").
MIN_MATCH_TOKENS = 12


def similarity(a: Sequence, b: Sequence) -> float:
    """SequenceMatcher ratio, 2*M / (len(a)+len(b)), with junk heuristics off."""
    if not a and not b:
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def token_matcher(tokens_a: list[Token], tokens_b: list[Token]) -> SequenceMatcher:
    """Matcher over normalized tokens; reused for the score and the matching blocks."""
    return SequenceMatcher(
        None, [t.normalized for t in tokens_a], [t.normalized for t in tokens_b], autojunk=False
    )


def matching_blocks(
    tokens_a: list[Token],
    tokens_b: list[Token],
    matcher: SequenceMatcher | None = None,
    min_tokens: int = MIN_MATCH_TOKENS,
) -> list[MatchBlock]:
    """Shared runs of normalized tokens, mapped back to source line ranges."""
    matcher = matcher or token_matcher(tokens_a, tokens_b)
    blocks = []
    for match in matcher.get_matching_blocks():
        if match.size < min_tokens:
            continue
        blocks.append(
            MatchBlock(
                a_start_line=tokens_a[match.a].line,
                a_end_line=tokens_a[match.a + match.size - 1].line,
                b_start_line=tokens_b[match.b].line,
                b_end_line=tokens_b[match.b + match.size - 1].line,
                token_count=match.size,
            )
        )
    return blocks


def _canonical_line(line: str) -> str:
    return " ".join(line.split())


def _covered_lines(blocks: list[MatchBlock], side: str) -> set[int]:
    lines: set[int] = set()
    for block in blocks:
        start, end = (
            (block.a_start_line, block.a_end_line) if side == "a" else (block.b_start_line, block.b_end_line)
        )
        lines.update(range(start, end + 1))
    return lines


def side_by_side(code_a: str, code_b: str, blocks: list[MatchBlock]) -> list[DiffRow]:
    """Line diff that ignores indentation/spacing differences when aligning lines."""
    lines_a = code_a.splitlines()
    lines_b = code_b.splitlines()
    matched_a = _covered_lines(blocks, "a")
    matched_b = _covered_lines(blocks, "b")

    matcher = SequenceMatcher(
        None,
        [_canonical_line(line) for line in lines_a],
        [_canonical_line(line) for line in lines_b],
        autojunk=False,
    )
    rows: list[DiffRow] = []
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        span = max(a2 - a1, b2 - b1)
        for offset in range(span):
            ia, ib = a1 + offset, b1 + offset
            has_a, has_b = ia < a2, ib < b2
            row_tag = tag
            if tag == "replace" and not (has_a and has_b):
                row_tag = "delete" if has_a else "insert"
            rows.append(
                DiffRow(
                    tag=row_tag,
                    a_line=ia + 1 if has_a else None,
                    a_text=lines_a[ia] if has_a else "",
                    b_line=ib + 1 if has_b else None,
                    b_text=lines_b[ib] if has_b else "",
                    a_in_match=has_a and (ia + 1) in matched_a,
                    b_in_match=has_b and (ib + 1) in matched_b,
                )
            )
    return rows
