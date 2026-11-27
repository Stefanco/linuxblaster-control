"""Parse AutoEq's results/INDEX.md.

Each profile is one line, for example:
    - [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990
    - [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)) by HypetheSonics on GRAS RA0045
Links can contain parentheses, so a link ends at the LAST ") by ".
Links are untrusted; see paths.py before using one.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class IndexEntry:
    name: str  # the name shown in the index
    tester: str
    rig: str | None
    link: str  # exactly as written, e.g. "./oratory1990/over-ear/Sennheiser%20HD%20600"


def parse_index(text: str) -> list[IndexEntry]:
    entries = []
    for line in text.splitlines():
        entry = parse_index_line(line)
        if entry is not None:
            entries.append(entry)
    return entries


def parse_index_line(line: str) -> IndexEntry | None:
    """The entry on this line, or None if the line is not an entry."""
    if not line.startswith("- ["):
        return None
    name, separator, rest = line[3:].partition("](")
    if not separator or not name:
        return None
    link, separator, attribution = rest.rpartition(") by ")
    if not separator or not link:
        return None
    tester, _, rig = attribution.partition(" on ")
    if not tester.strip():
        return None
    return IndexEntry(name=name, tester=tester.strip(), rig=rig.strip() or None, link=link)
