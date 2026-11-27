import logging
import math
import time

import pytest

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.requests import REFRESH
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged, WriteFailed
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import READ_PARAM, WRITE_PARAM, Param

from tests.device.fake_g6 import FakeG6

BASS = Param(0x96, 0x18)
BASS_LEVEL = Param(0x96, 0x19)
SURROUND = FEATURES["surround"].param  # the first feature a full read reads
SBX_BIT, SCOUT_BIT = 0x01, 0x02
TIMEOUT = 0.05  # the fake answers at once, so a short timeout only shortens silent-device tests


def connect_to(open_device, **options):
    """A connect function for DeviceWorker that opens `open_device`, e.g. `lambda: fake`."""
    return lambda should_stop: connect(open_device, should_stop=should_stop, **options)


@pytest.fixture
def fake():
    device = FakeG6()
    yield device
    device.close()


@pytest.fixture
def events():
    return []


@pytest.fixture
def worker(fake, events):
    worker = DeviceWorker(events.append, connect=connect_to(lambda: fake, timeout=TIMEOUT, retry_delay=0))
    worker.step(timeout=0)  # connect
    events.clear()
    yield worker
    worker.close()


def changed_keys(events):
    keys = set()
    for event in events:
        if isinstance(event, StateChanged):
            keys |= event.keys
    return keys


def failures(events):
    return [event for event in events if isinstance(event, WriteFailed)]


def last_state(events):
    return [event for event in events if isinstance(event, StateChanged)][-1].state


def param_reads(fake, since=0):
    return [r for r in fake.written[since:] if r[1] == READ_PARAM]


def go_silent_after(fake, requests):
    """The fake answers `requests` more requests, then stops answering."""
    answer_limit = len(fake.written) + requests
    original_write = fake.write_report

    def write_report(payload):
        fake.silent = len(fake.written) >= answer_limit
        original_write(payload)

    fake.write_report = write_report


def unplug_after(fake, requests):
    """The fake takes `requests` more requests, then is unplugged."""
    unplug_at = len(fake.written) + requests
    original_write = fake.write_report

    def write_report(payload):
        if len(fake.written) >= unplug_at:
            fake.unplug()
        original_write(payload)

    fake.write_report = write_report


def param_writes(fake, param):
    return [r for r in fake.written if r[1] == WRITE_PARAM and r[4:6] == bytes([param.family, param.id])]


def test_connecting_reads_everything(fake):
    events = []
    worker = DeviceWorker(events.append, connect=connect_to(lambda: fake))
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.CONNECTED) in events
    assert {"output", "status", "bass", "eq_62hz"} <= changed_keys(events)
    worker.close()


def test_set_feature_writes_and_reports(worker, fake, events):
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert fake.params[BASS] == 1.0
    assert "bass" in changed_keys(events)


def test_requests_for_the_same_feature_are_coalesced(worker, fake):
    for level in (0.2, 0.5, 0.9):
        worker.set_feature("bass_level", level)
    worker.step(timeout=0)
    assert len(param_writes(fake, BASS_LEVEL)) == 1
    assert fake.params[BASS_LEVEL] == pytest.approx(0.9)


def test_values_are_clamped(worker, fake):
    worker.set_feature("eq_62hz", 20.0)
    worker.step(timeout=0)
    assert fake.params[Param(0x96, 0x0C)] == 12.0


def test_bad_requests_are_refused_immediately(worker):
    with pytest.raises(KeyError):
        worker.set_feature("volume_to_eleven", 1.0)
    with pytest.raises(ValueError):
        worker.set_choice("dac_filter", 0x03)


def test_sbx_and_choices(worker, fake):
    worker.set_sbx(True)
    worker.set_choice("dac_filter", 0x04)
    worker.step(timeout=0)
    assert fake.mask & 0x01
    assert fake.filter == 0x04


def test_rejected_write_is_reported(worker, fake, events):
    fake.reject_writes = True
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert any(isinstance(e, WriteFailed) and e.key == "bass" for e in events)


def test_button_press_updates_the_state(worker, fake, events):
    fake.press_scout()
    worker.step(timeout=0)
    state_events = [e for e in events if isinstance(e, StateChanged)]
    assert state_events[-1].state.status.scout is True


def test_output_change_on_the_device_reads_everything_again(worker, fake):
    reads_before = len(fake.written)
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    worker.step(timeout=0)
    new_requests = fake.written[reads_before:]
    assert sum(1 for r in new_requests if r[1] == 0x11) >= len(FEATURES)  # every feature read again


def test_unplug_disconnects(worker, fake, events):
    fake.unplug()
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events


def test_requests_fail_while_not_connected(events):
    worker = DeviceWorker(events.append, connect=lambda should_stop: Connection.NOT_FOUND)
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events
    assert WriteFailed("bass", "not connected") in events
    worker.close()


# --- review fixes ---------------------------------------------------------------


def test_timeout_during_a_reread_does_not_escape_step(worker, fake, events):
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    fake.silent = True
    worker.step(timeout=0)  # must not raise
    assert ConnectionChanged(Connection.NOT_ANSWERING) in events


def test_timeout_during_a_reread_keeps_a_device_that_answers_pings(worker, fake, events):
    bass_read = bytes([0x01, BASS.family, BASS.id])
    original_respond = fake._respond
    fake._respond = lambda frame: [] if frame.payload[:3] == bass_read else original_respond(frame)
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    worker.step(timeout=0)
    assert not any(isinstance(e, ConnectionChanged) for e in events)


def test_refresh_that_fails_midway_still_reports_what_changed(worker, fake, events):
    fake.params[SURROUND] = 1.0
    go_silent_after(fake, 4)  # output, DAC filter, status, surround
    worker.refresh()
    worker.step(timeout=0)
    assert "surround" in changed_keys(events)
    assert last_state(events).values["surround"] == 1.0


def test_connect_that_fails_midway_still_reports_what_changed(fake, events):
    go_silent_after(fake, 3)  # ping, output, DAC filter
    worker = DeviceWorker(events.append, connect=connect_to(lambda: fake, timeout=TIMEOUT))
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_ANSWERING) in events
    assert {"output", "dac_filter"} <= changed_keys(events)
    worker.close()


def test_stale_notification_does_not_overwrite_a_fresh_read(worker, fake, events):
    fake.params[BASS_LEVEL] = 0.2
    fake.report_values(BASS_LEVEL)  # an old report, still waiting
    fake.params[BASS_LEVEL] = 0.5  # changed since, without a report
    worker.refresh()
    worker.step(timeout=0)
    assert last_state(events).values["bass_level"] == 0.5


def test_stale_notification_before_a_write_does_not_win(worker, fake, events):
    fake.notify_before_ack = True
    fake.params[BASS_LEVEL] = 0.2
    fake.report_values(BASS_LEVEL)
    worker.set_feature("bass_level", 0.5)
    worker.step(timeout=0)
    assert last_state(events).values["bass_level"] == 0.5


def test_writing_the_current_value_still_reports_the_key(worker, events):
    worker.set_feature("bass", 0.0)  # already 0
    worker.set_sbx(False)  # already off
    worker.step(timeout=0)
    assert {"bass", "status"} <= changed_keys(events)


def test_failed_write_reports_the_key(worker, fake, events):
    fake.reject_writes = True
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert "bass" in changed_keys(events)


def test_silent_device_after_a_write_fails_the_rest(worker, fake, events):
    fake.silent = True
    worker.set_feature("bass", 1.0)
    worker.set_feature("eq_62hz", 3.0)
    worker.step(timeout=0)
    assert [e.key for e in failures(events)] == ["bass", "eq_62hz"]
    assert failures(events)[1].message == "not answering"
    assert ConnectionChanged(Connection.NOT_ANSWERING) in events


def test_stopping_skips_the_rest_of_the_batch(fake, events):
    armed = False

    def on_event(event):
        events.append(event)
        if armed and isinstance(event, StateChanged) and "bass" in event.keys:
            worker._stopping = True  # what stop() does first, from another thread

    worker = DeviceWorker(on_event, connect=connect_to(lambda: fake))
    worker.step(timeout=0)
    armed = True
    worker.set_feature("bass", 1.0)
    worker.set_feature("eq_62hz", 3.0)
    worker.step(timeout=0)
    assert param_writes(fake, Param(0x96, 0x0C)) == []
    worker.close()


def test_unplug_mid_batch_fails_what_was_not_sent(fake, events):
    armed = False

    def on_event(event):
        nonlocal armed
        events.append(event)
        if armed and isinstance(event, StateChanged) and "bass" in event.keys:
            armed = False
            unplug_after(fake, 0)
            worker.set_feature("surround", 1.0)  # queued while the batch runs

    worker = DeviceWorker(on_event, connect=connect_to(lambda: fake))
    worker.step(timeout=0)
    armed = True
    for key in ("bass", "eq_62hz", "eq_preamp"):
        worker.set_feature(key, 1.0)
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events
    assert WriteFailed("eq_preamp", "disconnected") in events
    assert WriteFailed("surround", "disconnected") in events
    assert "eq_62hz" in changed_keys(events)  # being sent when it failed: the UI resyncs it
    worker.close()


def test_scout_press_reads_everything_again(worker, fake):
    sent_before = len(fake.written)
    fake.press_scout()
    worker.step(timeout=0)
    assert len(param_reads(fake, since=sent_before)) >= len(FEATURES)


def test_sbx_write_reads_everything_again(worker, fake):
    sent_before = len(fake.written)
    worker.set_sbx(True)
    worker.step(timeout=0)
    assert len(param_reads(fake, since=sent_before)) >= len(FEATURES)


def test_effect_switch_that_turns_sbx_on_reads_everything_again(worker, fake, events):
    sent_before = len(fake.written)
    worker.set_feature("crystalizer", 1.0)
    worker.step(timeout=0)
    assert fake.mask & SBX_BIT
    assert last_state(events).status.sbx is True
    assert len(param_reads(fake, since=sent_before)) >= len(FEATURES)


def test_plain_write_does_not_read_everything_again(worker, fake):
    sent_before = len(fake.written)
    worker.set_feature("eq_62hz", 3.0)
    worker.step(timeout=0)
    assert len(param_reads(fake, since=sent_before)) == 1


def test_requests_after_close_are_ignored_with_a_warning(worker, fake, caplog):
    worker.close()
    with caplog.at_level(logging.WARNING):
        worker.set_feature("bass", 1.0)  # must not raise: a UI slot may fire during shutdown
    assert "ignored" in caplog.text
    assert param_writes(fake, BASS) == []


def test_a_full_wake_pipe_does_not_block(worker):
    for _ in range(70_000):  # more bytes than a pipe holds (64 KiB)
        worker.set_feature("bass", 1.0)


def test_connection_attempts_are_paced(events):
    attempts = []

    def not_found(should_stop):
        attempts.append(1)
        return Connection.NOT_FOUND

    worker = DeviceWorker(events.append, connect=not_found, retry_interval=60)
    worker.step(timeout=0)
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    worker.step(timeout=0)
    assert len(attempts) == 1
    assert WriteFailed("bass", "not connected") in events
    worker.close()


def test_retry_interval_zero_tries_every_step(events):
    attempts = []

    def not_found(should_stop):
        attempts.append(1)
        return Connection.NOT_FOUND

    worker = DeviceWorker(events.append, connect=not_found, retry_interval=0)
    worker.step(timeout=0)
    worker.step(timeout=0)
    assert len(attempts) == 2
    worker.close()


def test_failed_refresh_is_not_reported_as_a_failed_write(worker, fake, events):
    fake.silent = True
    worker.refresh()
    worker.step(timeout=0)
    assert not any(e.key == REFRESH for e in failures(events))


def test_unplug_while_connecting_is_not_found(fake, events):
    unplug_after(fake, 2)  # ping, output
    worker = DeviceWorker(events.append, connect=connect_to(lambda: fake))
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events
    assert ConnectionChanged(Connection.NOT_ANSWERING) not in events
    worker.close()


def test_non_finite_values_are_refused(worker):
    for value in (math.nan, math.inf):
        with pytest.raises(ValueError):
            worker.set_feature("bass_level", value)


def test_requests_left_after_a_failed_reread_run_in_the_next_round(worker, fake, events):
    surround_level_read = bytes([0x01, 0x96, 0x01])
    original_respond = fake._respond
    fake._respond = lambda frame: [] if frame.payload[:3] == surround_level_read else original_respond(frame)
    worker.set_feature("crystalizer", 1.0)  # turns SBX on: full read, which times out
    worker.set_feature("eq_62hz", 3.0)
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_ANSWERING) not in events  # the ping still answers
    fake._respond = original_respond
    started = time.monotonic()
    worker.step(timeout=5)  # must not wait: there is work queued
    assert time.monotonic() - started < 1
    assert fake.params[Param(0x96, 0x0C)] == 3.0


# --- retry pacing and stopping during connect -----------------------------------


def test_retry_pacing_counts_from_the_end_of_a_slow_attempt(events):
    now = 0.0
    attempts = []

    def slow_silent_connect(should_stop):
        nonlocal now
        attempts.append(now)
        now += 10.0  # a silent device: every ping times out
        return Connection.NOT_ANSWERING

    worker = DeviceWorker(events.append, connect=slow_silent_connect, retry_interval=2.0, clock=lambda: now)
    worker.step(timeout=0)
    worker.step(timeout=0)  # right after the slow attempt: too early to try again
    assert attempts == [0.0]
    now += 2.0
    worker.step(timeout=0)
    assert attempts == [0.0, 12.0]
    worker.close()


def test_connect_is_asked_to_stop_once_the_worker_stops(events):
    answers = []

    def connect_spy(should_stop):
        answers.append(should_stop())
        worker._stopping = True  # what stop() does first, from another thread
        answers.append(should_stop())
        return Connection.NOT_FOUND

    worker = DeviceWorker(events.append, connect=connect_spy)
    worker.step(timeout=0)
    assert answers == [False, True]
    worker.close()


# --- SBX or Scout switched during a full read ----------------------------------

MIDDLE_FEATURE = FEATURES[list(FEATURES)[len(FEATURES) // 2]].param


def test_refresh_reads_again_when_scout_changes_midway(worker, fake, events):
    sent_before = len(fake.written)
    fake.press_scout_on_read = MIDDLE_FEATURE
    worker.refresh()
    worker.step(timeout=0)
    assert last_state(events).status.scout is True
    assert len(param_reads(fake, since=sent_before)) == 2 * len(FEATURES)


def test_output_write_reads_again_when_scout_changes_midway(worker, fake, events):
    sent_before = len(fake.written)
    fake.press_scout_on_read = MIDDLE_FEATURE
    worker.set_choice("output", commands.OUTPUT_HEADPHONES)
    worker.step(timeout=0)
    assert last_state(events).status.scout is True
    assert len(param_reads(fake, since=sent_before)) == 2 * len(FEATURES)


def test_a_connect_that_raises_is_still_paced(events):
    attempts = []

    def broken_connect(should_stop):
        attempts.append(1)
        raise ValueError("bug")

    worker = DeviceWorker(events.append, connect=broken_connect, retry_interval=60)
    with pytest.raises(ValueError):
        worker.step(timeout=0)  # the thread logs this and steps again
    worker.step(timeout=0)  # too early for another attempt
    assert len(attempts) == 1
    worker.close()


def test_reselect_output_switches_away_and_back(worker, fake):
    from linuxblaster_control.protocol.commands import output_write_request

    before = len(fake.written)
    worker.reselect_output()
    worker.step(timeout=0)
    writes = [r for r in fake.written[before:] if r[1] == commands.OUTPUT and r[3] == commands.SUB_WRITE]
    assert writes == [output_write_request(commands.OUTPUT_HEADPHONES), output_write_request(commands.OUTPUT_SPEAKERS)]
    assert fake.output == commands.OUTPUT_SPEAKERS
