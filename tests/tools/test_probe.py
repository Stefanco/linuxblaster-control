import hashlib

import pytest

from linuxblaster_control.tools.allowlist import AllowlistError, Query
from linuxblaster_control.tools.probe import check_reviewed, collect_replies, main, run_queries


class FakeDevice:
    """Hands out queued reports, then times out."""

    def __init__(self, reports):
        self.reports = list(reports)

    def read_report(self, timeout):
        return self.reports.pop(0) if self.reports else None


def test_collect_replies_stops_when_quiet():
    device = FakeDevice([b"\x01", b"\x02"])
    assert collect_replies(device, quiet_time=0.0) == [b"\x01", b"\x02"]


def test_collect_replies_has_an_upper_limit():
    device = FakeDevice([b"\x01"] * 100)
    assert len(collect_replies(device, quiet_time=0.0, max_reports=5)) == 5


class RecordingDevice(FakeDevice):
    """Remembers what was written. Each write makes `reply` available to read."""

    def __init__(self, stale=(), reply=b"\xaa"):
        super().__init__(stale)
        self.reply = reply
        self.written = []

    def write_report(self, payload):
        self.written.append(payload)
        self.reports.append(self.reply)


def test_check_reviewed_rejects_empty_hash():
    with pytest.raises(AllowlistError, match="has not been reviewed yet"):
        check_reviewed("list", "")


def test_check_reviewed_rejects_changed_list():
    with pytest.raises(AllowlistError, match="changed since review"):
        check_reviewed("list", "0" * 64)


def test_check_reviewed_accepts_matching_hash():
    expected = hashlib.sha256(b"list").hexdigest()
    check_reviewed("list", expected)


def test_run_queries_sends_exactly_the_payloads_in_order():
    queries = [Query("one", b"\x01", "e"), Query("two", b"\x02\x03", "e")]
    device = RecordingDevice()
    run_queries(device, queries)
    assert device.written == [b"\x01", b"\x02\x03"]


def test_run_queries_reports_queries_and_replies():
    # The stale report must be drained and never shown.
    device = RecordingDevice(stale=[b"\xee"], reply=b"\xaa")
    lines = run_queries(device, [Query("one", b"\x01", "e")])
    assert lines == ["> one: 01", "< aa", ""]


def test_main_needs_names_or_all():
    with pytest.raises(SystemExit):
        main([])


def test_main_rejects_names_together_with_all():
    with pytest.raises(SystemExit):
        main(["--all", "x"])
