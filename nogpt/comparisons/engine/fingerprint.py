"""Document fingerprinting by winnowing (Schleimer, Wilkerson & Aiken, 2003).

This is the technique behind MOSS. Every run of ``k`` consecutive normalized
tokens is hashed. Within each sliding window of ``w`` hashes the minimum is kept
as a fingerprint. Two programs that share a run of at least ``k + w - 1``
tokens are guaranteed to share a fingerprint, regardless of where that run
appears. That makes the metric robust to reordered functions or blocks.
"""

import zlib
from collections.abc import Sequence

DEFAULT_K = 5
DEFAULT_WINDOW = 4


def _kgram_hashes(tokens: Sequence[str], k: int) -> list[int]:
    return [
        zlib.crc32("\x1f".join(tokens[i : i + k]).encode("utf-8"))
        for i in range(len(tokens) - k + 1)
    ]


def winnow(tokens: Sequence[str], k: int = DEFAULT_K, window: int = DEFAULT_WINDOW) -> set[int]:
    if not tokens:
        return set()
    if len(tokens) < k:
        return {zlib.crc32("\x1f".join(tokens).encode("utf-8"))}
    hashes = _kgram_hashes(tokens, k)
    if len(hashes) <= window:
        return {min(hashes)}
    fingerprints: set[int] = set()
    for start in range(len(hashes) - window + 1):
        fingerprints.add(min(hashes[start : start + window]))
    return fingerprints


def jaccard(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)
