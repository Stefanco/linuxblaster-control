import threading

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
