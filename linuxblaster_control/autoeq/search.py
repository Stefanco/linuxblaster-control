"""Fuzzy search over headphone names: "hd600" finds "Sennheiser HD 600"."""

from collections.abc import Iterable
from typing import NamedTuple


def normalize(text: str) -> str:
    """Lowercase letters and digits only, so spaces and dashes don't matter."""
    return "".join(char for char in text.lower() if char.isalnum())


WORD_START_BONUS = 1_000  # more than any position difference between names


class Prepared(NamedTuple):
    """A name with its search form computed once (searching ~9000 names per keystroke)."""

    name: str
    normalized: str
    word_starts: frozenset[int]  # positions in `normalized` where a word of `name` begins


def prepare(name: str) -> Prepared:
    normalized, starts = [], set()
    previous_is_word_char = False
    for char in name.lower():
        if char.isalnum():
            if not previous_is_word_char:
                starts.add(len(normalized))
            normalized.append(char)
        previous_is_word_char = char.isalnum()
    return Prepared(name, "".join(normalized), frozenset(starts))


def score(query: str, name: str) -> int | None:
    """Higher is better; None means no match."""
    return _score(normalize(query), prepare(name))


def _score(wanted: str, candidate: Prepared) -> int | None:
    if not wanted:
        return 0
    text = candidate.normalized
    position = text.find(wanted)
    if position >= 0:
        # The whole query appears: the best kind of match.
        # Earlier and shorter names first. Starting at a word of the real name
        # ("hd600" in "HD 600") beats starting inside one ("hd600" in "AH-D600").
        bonus = WORD_START_BONUS if position in candidate.word_starts else 0
        return 10_000 + bonus - 10 * position - len(text)
    # The query's letters appear in order, with gaps: a weaker match.
    gaps, last = 0, -1
    for char in wanted:
        found = text.find(char, last + 1)
        if found < 0:
            return None
        gaps += found - last - 1
        last = found
    return 5_000 - 10 * gaps - len(text)


def search(names: Iterable[str], query: str, limit: int = 50) -> list[str]:
    return search_prepared((prepare(name) for name in set(names)), query, limit)


def search_prepared(candidates: Iterable[Prepared], query: str, limit: int = 50) -> list[str]:
    """Like search(), for names that were prepared earlier."""
    wanted = normalize(query)
    scored = []
    for candidate in candidates:
        candidate_score = _score(wanted, candidate)
        if candidate_score is not None:
            scored.append((candidate_score, candidate.name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [name for _, name in scored[:limit]]
