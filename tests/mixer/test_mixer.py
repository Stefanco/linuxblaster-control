import pytest

from linuxblaster_control.mixer.mixer import Mixer, MixerError

from tests.mixer.fake_backend import FakeBackend


@pytest.fixture
def backend():
    fake = FakeBackend()
    yield fake
    fake.close()


@pytest.fixture
def mixer(backend):
    mixer = Mixer(backend)
    mixer.read_all()
    return mixer


def test_read_all(mixer):
    assert mixer.values["speaker_volume"] == 0.0
    assert mixer.values["speaker_switch"] is True
    assert mixer.values["capture_source"] == 0
    assert len(mixer.values) == 18


def test_set_volume_reads_back(mixer, backend):
    assert "speaker_volume" in mixer.set("speaker_volume", -20.0)
    assert backend.volumes[("Speaker", False)] == -20.0
    assert mixer.values["speaker_volume"] == -20.0


def test_volume_is_clamped_to_the_range(mixer, backend):
    mixer.set("speaker_volume", 10.0)
    assert backend.volumes[("Speaker", False)] == 0.0
    mixer.set("record_mic_volume", -99.0)
    assert backend.volumes[("External Mic", True)] == -48.0


def test_switch_and_choice(mixer, backend):
    mixer.set("monitor_mic_switch", False)
    assert backend.switches[("External Mic", False)] is False
    mixer.set("capture_source", 1)
    assert backend.choices["PCM Capture Source"] == 1
    assert mixer.choice_items("capture_source")[1] == "External Mic"


def test_bad_values_are_refused(mixer):
    with pytest.raises(ValueError):
        mixer.set("capture_source", 9)
    with pytest.raises(ValueError):
        mixer.set("speaker_volume", float("nan"))
    with pytest.raises(KeyError):
        mixer.set("volume_to_eleven", 1.0)


def test_changes_from_outside(mixer, backend):
    backend.change_from_outside("Speaker", False, -30.0)
    assert mixer.handle_events() == {"speaker_volume"}
    assert mixer.values["speaker_volume"] == -30.0


def test_nothing_changed(mixer):
    assert mixer.handle_events() == set()


def test_backend_errors_become_mixer_errors(mixer, backend):
    backend.fail = True
    with pytest.raises(MixerError):
        mixer.read_all()
    with pytest.raises(MixerError):
        mixer.set("speaker_volume", -10.0)


def test_fds(mixer, backend):
    assert mixer.fds() == backend.poll_fds()


def test_backend_key_error_becomes_mixer_error(mixer, backend):
    backend.remove("Speaker")
    with pytest.raises(MixerError):
        mixer.set("speaker_volume", -10.0)
    with pytest.raises(MixerError):
        mixer.read_all()


def test_backend_value_error_becomes_mixer_error(mixer, backend):
    def refuse(*args):
        raise ValueError("bad argument")

    backend.write_switch = refuse
    with pytest.raises(MixerError):
        mixer.set("monitor_mic_switch", False)


def test_failing_choice_items_and_range_become_mixer_errors(mixer, backend):
    backend.fail = True
    with pytest.raises(MixerError):
        mixer.choice_items("capture_source")
    with pytest.raises(MixerError):
        mixer.volume_range("speaker_volume")


def test_set_stores_the_value_the_device_rounded_to():
    backend = FakeBackend(step_db=0.5)
    mixer = Mixer(backend)
    mixer.read_all()
    assert "speaker_volume" in mixer.set("speaker_volume", -20.3)
    assert backend.volumes[("Speaker", False)] == -20.5
    assert mixer.values["speaker_volume"] == -20.5


def test_quantized_volume_is_clamped_to_the_range():
    backend = FakeBackend(step_db=0.5)
    Mixer(backend).set("record_mic_volume", 8.9)
    assert backend.volumes[("External Mic", True)] == 9.0


@pytest.mark.parametrize(
    "key, value",
    [
        ("capture_source", True),
        ("capture_source", 1.0),
        ("capture_source", -1),
        ("monitor_mic_switch", "off"),
        ("monitor_mic_switch", 1),
        ("speaker_volume", True),
        ("speaker_volume", "loud"),
        ("speaker_volume", float("inf")),
    ],
)
def test_wrongly_typed_values_are_refused(mixer, backend, key, value):
    with pytest.raises(ValueError):
        mixer.set(key, value)


def test_close_closes_the_backend(mixer, backend):
    mixer.close()
    assert backend.closed
    mixer.close()  # twice is fine
