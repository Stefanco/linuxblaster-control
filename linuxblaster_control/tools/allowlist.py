"""The list of reviewed, read-only queries the probe is allowed to send."""

from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.device.hidraw import REPORT_SIZE


class AllowlistError(Exception):
    """The allowlist file is malformed, or a query isn't in it."""


@dataclass(frozen=True)
class Query:
    name: str
    payload: bytes
    evidence: str


def load_allowlist(path: Path) -> list[Query]:
    return parse_allowlist(Path(path).read_text())


def parse_allowlist(text: str) -> list[Query]:
    queries: list[Query] = []
    seen: set[str] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        query = _parse_line(number, line)
        if query.name in seen:
            raise AllowlistError(f"line {number}: duplicate name {query.name!r}")
        seen.add(query.name)
        queries.append(query)
    return queries


def _parse_line(number: int, line: str) -> Query:
    parts = [part.strip() for part in line.split("|")]
    if len(parts) != 3 or not all(parts):
        raise AllowlistError(f"line {number}: expected 'name | hex bytes | evidence'")
    name, hex_text, evidence = parts
    try:
        payload = bytes.fromhex(hex_text)
    except ValueError:
        raise AllowlistError(f"line {number}: invalid hex {hex_text!r}") from None
    if len(payload) > REPORT_SIZE:
        raise AllowlistError(f"line {number}: payload longer than {REPORT_SIZE} bytes")
    return Query(name, payload, evidence)


def select_queries(queries: list[Query], names: list[str]) -> list[Query]:
    """The queries with the given names, or all of them if no names are given."""
    if not names:
        return queries
    by_name = {query.name: query for query in queries}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        raise AllowlistError(f"not in the allowlist: {', '.join(unknown)}")
    return [by_name[name] for name in names]
