from linuxblaster_control.ui.controller import DIRECT_MODE_ON, Controller


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args))


class FakeDeviceBridge:
    def __init__(self):
        self.worker = Recorder()


def make():
    device, mixer = FakeDeviceBridge(), Recorder()
    return Controller(device, mixer), device.worker, mixer


def test_device_and_mixer_requests():
    controller, worker, mixer = make()
    controller.set_feature("bass", 1.0)
    controller.set_sbx(False)
    controller.set_choice("dac_filter", 4)
    controller.set_mixer("record_mic_volume", -6.0)
    assert worker.calls == [("set_feature", "bass", 1.0), ("set_sbx", False), ("set_choice", "dac_filter", 4)]
    assert mixer.calls == [("set", "record_mic_volume", -6.0)]


def test_direct_mode_on():
    controller, worker, mixer = make()
    controller.set_direct_mode(True)
    assert mixer.calls == [("set", "clock_source", DIRECT_MODE_ON)]
    assert worker.calls == []


def test_leaving_direct_mode_selects_the_output_again():
    controller, worker, mixer = make()
    controller.set_direct_mode(False)
    assert mixer.calls == [("set", "clock_source", 0)]
    assert worker.calls == [("reselect_output",)]


def test_leaving_direct_mode_says_what_it_did(qtbot):
    controller, worker, mixer = make()
    with qtbot.waitSignal(controller.message) as blocker:
        controller.set_direct_mode(False)
    assert blocker.args == ["Direct Mode off: output selected again so the speakers keep playing."]


def test_entering_direct_mode_says_nothing(qtbot):
    controller, worker, mixer = make()
    with qtbot.assertNotEmitted(controller.message):
        controller.set_direct_mode(True)


def test_leaving_direct_mode_without_a_mixer_still_selects_the_output():
    # The Direct Mode switch is disabled then, so this cannot come from the UI;
    # selecting the output again is harmless, so it is not special-cased.
    class NoMixer(Recorder):
        available = False

    device = FakeDeviceBridge()
    Controller(device, NoMixer()).set_direct_mode(False)
    assert device.worker.calls == [("reselect_output",)]


def test_apply_changes_uses_the_verified_order(qtbot):
    controller, worker, mixer = make()
    messages = []
    controller.message.connect(messages.append)
    controller.apply_changes({"eq": 1.0, "eq_preamp": -4.0, "eq_31hz": 4.0, "scout": True})
    assert worker.calls == [("set_feature", "eq_preamp", -4.0), ("set_feature", "eq_31hz", 4.0), ("set_feature", "eq", 1.0)]
    assert any("Scout button" in message for message in messages)
