import threading

from PySide6.QtCore import QObject

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, StateChanged, WriteFailed
from linuxblaster_control.mixer.mixer import Mixer
from linuxblaster_control.ui.device_bridge import DeviceBridge
from linuxblaster_control.ui.mixer_bridge import MixerBridge

from tests.mixer.fake_backend import FakeBackend


class FakeWorker:
    def __init__(self, on_event):
        self.on_event = on_event
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def send_from_another_thread(self, event):
        thread = threading.Thread(target=self.on_event, args=(event,))
        thread.start()
        thread.join()


def test_device_bridge_delivers_worker_events_as_signals(qtbot):
    bridge = DeviceBridge(make_worker=FakeWorker)
    with qtbot.waitSignal(bridge.connection_changed) as blocker:
        bridge.worker.send_from_another_thread(ConnectionChanged(Connection.CONNECTED))
    assert blocker.args == [Connection.CONNECTED]

    state = DeviceState(values={"bass": 1.0})
    with qtbot.waitSignal(bridge.state_changed) as blocker:
        bridge.worker.send_from_another_thread(StateChanged(frozenset({"bass"}), state))
    assert blocker.args == [frozenset({"bass"}), state]

    with qtbot.waitSignal(bridge.write_failed) as blocker:
        bridge.worker.send_from_another_thread(WriteFailed("bass", "not connected"))
    assert blocker.args == ["bass", "not connected"]


def test_device_bridge_start_stop():
    bridge = DeviceBridge(make_worker=FakeWorker)
    bridge.start()
    bridge.stop()
    assert bridge.worker.started and bridge.worker.stopped


def test_mixer_bridge_reads_and_follows_outside_changes(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend))
    with qtbot.waitSignal(bridge.values_changed) as blocker:
        bridge.start()
    keys, values = blocker.args
    assert "speaker_volume" in keys and values["capture_source"] == 0

    with qtbot.waitSignal(bridge.values_changed) as blocker:
        backend.change_from_outside("Speaker", False, -30.0)
    assert blocker.args[0] == frozenset({"speaker_volume"})
    bridge.stop()


def test_mixer_bridge_set_converts_types(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend))
    bridge.start()
    bridge.set("record_mic_switch", 0.0)  # what a SwitchButton sends
    bridge.set("capture_source", 1)
    assert backend.switches[("External Mic", True)] is False
    assert backend.choices["PCM Capture Source"] == 1
    bridge.stop()


def test_mixer_bridge_without_a_card_retries(qtbot):
    bridge = MixerBridge(open_mixer=lambda: None, retry_ms=10)
    bridge.start()
    assert not bridge.available
    bridge.set("speaker_volume", -10.0)  # ignored, no crash
    bridge.stop()


def test_mixer_bridge_lost_device(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend), retry_ms=10_000)
    bridge.start()
    backend.fail = True
    with qtbot.waitSignal(bridge.available_changed) as blocker:
        bridge.set("speaker_volume", -10.0)
    assert blocker.args == [False]
    assert not bridge.available
    bridge.stop()


class ThreadRecorder(QObject):
    """Records which thread a slot runs on (a bound method of a QObject, like the window's)."""

    def __init__(self):
        super().__init__()
        self.threads = []

    def on_connection(self, connection):
        self.threads.append(threading.get_ident())


def test_device_bridge_slots_run_on_the_main_thread(qtbot):
    bridge = DeviceBridge(make_worker=FakeWorker)
    receiver = ThreadRecorder()
    bridge.connection_changed.connect(receiver.on_connection)
    bridge.worker.send_from_another_thread(ConnectionChanged(Connection.CONNECTED))
    qtbot.waitUntil(lambda: len(receiver.threads) == 1)
    assert receiver.threads == [threading.get_ident()]


def test_mixer_bridge_closes_the_mixer_when_the_first_read_fails(qtbot):
    backend = FakeBackend()
    backend.fail = True
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend), retry_ms=10_000)
    bridge.start()
    assert backend.closed
    assert not bridge.available
    bridge.stop()


def test_mixer_bridge_survives_any_error_while_opening(qtbot):
    def broken():
        raise RuntimeError("pyalsa exploded")

    bridge = MixerBridge(open_mixer=broken, retry_ms=10_000)
    bridge.start()  # logs, does not raise
    assert not bridge.available
    bridge.stop()


def test_mixer_bridge_reopens_after_the_device_comes_back(qtbot):
    first, second = FakeBackend(), FakeBackend()
    to_open = [first, second]
    bridge = MixerBridge(open_mixer=lambda: Mixer(to_open.pop(0)), retry_ms=10)
    bridge.start()
    first.fail = True
    with qtbot.waitSignal(bridge.available_changed):
        bridge.set("speaker_volume", -10.0)
    assert not bridge.available
    with qtbot.waitSignal(bridge.available_changed) as available, qtbot.waitSignal(bridge.values_changed) as values:
        pass  # the retry timer opens the second backend
    assert available.args == [True]
    assert "speaker_volume" in values.args[0]
    bridge.stop()


def test_mixer_bridge_ignores_events_that_arrive_after_the_loss(qtbot):
    bridge = MixerBridge(open_mixer=lambda: None, retry_ms=10_000)
    bridge._on_events()  # an activation queued before the mixer was lost
    assert not bridge.available


def test_mixer_bridge_ignores_a_bad_value(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend))
    bridge.start()
    bridge.set("capture_source", 99)  # not one of the 4 items: logged, ignored
    assert bridge.available
    assert backend.choices["PCM Capture Source"] == 0
    bridge.stop()


def test_mixer_bridge_reopens_at_once_when_event_handling_fails(qtbot):
    backends = [FakeBackend(), FakeBackend()]
    opened = []

    def open_mixer():
        opened.append(backends[len(opened)])
        return Mixer(opened[-1])

    bridge = MixerBridge(open_mixer=open_mixer, retry_ms=10_000)
    bridge.start()
    lost = []
    bridge.available_changed.connect(lambda available: lost.append(available) if not available else None)
    backends[0].fail_next_events = True
    with qtbot.waitSignal(bridge.values_changed):
        backends[0].change_from_outside("Speaker", False, -30.0)
    assert len(opened) == 2  # opened again right away, no 2 s gap
    assert bridge.available
    assert lost == []  # never reported as unavailable
    bridge.stop()
