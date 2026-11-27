from linuxblaster_control.profiles.apply import apply_changes


class RecordingWorker:
    def __init__(self):
        self.calls = []

    def set_feature(self, key, value):
        self.calls.append(("feature", key, value))

    def set_sbx(self, on):
        self.calls.append(("sbx", on))

    def set_choice(self, key, code):
        self.calls.append(("choice", key, code))


class RecordingMixer:
    def __init__(self):
        self.calls = []

    def set(self, key, value):
        self.calls.append((key, value))


def test_device_changes_go_in_the_verified_order():
    worker, mixer = RecordingWorker(), RecordingMixer()
    notes = apply_changes(
        {"sbx": False, "bass": 1.0, "bass_level": 0.5, "dac_filter": 4, "record_mic_switch": False},
        worker,
        mixer,
    )
    assert worker.calls == [
        ("choice", "dac_filter", 4),
        ("feature", "bass_level", 0.5),
        ("feature", "bass", 1.0),
        ("sbx", False),
    ]
    assert mixer.calls == [("record_mic_switch", False)]
    assert notes == []


def test_scout_cannot_be_set_and_says_so():
    worker, mixer = RecordingWorker(), RecordingMixer()
    notes = apply_changes({"scout": True}, worker, mixer)
    assert worker.calls == []
    assert any("Scout button" in note for note in notes)


def test_no_changes_no_calls():
    worker, mixer = RecordingWorker(), RecordingMixer()
    assert apply_changes({}, worker, mixer) == []
    assert worker.calls == mixer.calls == []
