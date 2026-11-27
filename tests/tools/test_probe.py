from linuxblaster_control.tools.probe import collect_replies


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
