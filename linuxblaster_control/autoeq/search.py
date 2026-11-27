"""Fuzzy search over headphone names: "hd600" finds "Sennheiser HD 600"."""

from collections.abc import Iterable


def normalize(text: str) -> str:
    """Lowercase letters and digits only, so spaces and dashes don't matter."""
    return "".join(char for char in text.lower() if char.isalnum())


def score(query: str, name: str) -> int | None:
    """Higher is better; None means no match."""
    wanted, candidate = normalize(query), normalize(name)
    if not wanted:
        return 0
    position = candidate.find(wanted)
    if position >= 0:
        # The whole query appears: the best kind of match.
        # Earlier and shorter names first.
        return 10_000 - 10 * position - len(candidate)
    # The query's letters appear in order, with gaps: a weaker match.
    gaps, last = 0, -1
    for char in wanted:
        found = candidate.find(char, last + 1)
        if found < 0:
            return None
        gaps += found - last - 1
        last = found
    return 5_000 - 10 * gaps - len(candidate)


def search(names: Iterable[str], query: str, limit: int = 50) -> list[str]:
    scored = []
    for name in set(names):
        name_score = score(query, name)
        if name_score is not None:
            scored.append((name_score, name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [name for _, name in scored[:limit]]
