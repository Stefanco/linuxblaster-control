from linuxblaster_control.autoeq.search import normalize, prepare, score, search, search_prepared

NAMES = [
    "Sennheiser HD 600",
    "Sennheiser HD 650",
    "Sennheiser HD 6XX",
    "Sony WH-1000XM4",
    "HiFiMAN HE400se",
]


def test_normalize():
    assert normalize("Sennheiser HD-600 (2020)") == "sennheiserhd6002020"


def test_compact_query_finds_spaced_name():
    assert search(NAMES, "hd600")[0] == "Sennheiser HD 600"


def test_whole_match_beats_scattered_letters():
    # "Hyperdyne 6 bass 0 0" has h, d, 6, 0, 0 in order, but not "hd600" together
    assert score("hd600", "Hyperdyne 6 bass 0 0") is not None
    assert score("hd600", "Sennheiser HD 600") > score("hd600", "Hyperdyne 6 bass 0 0")


def test_letters_in_order_still_match():
    assert "Sony WH-1000XM4" in search(NAMES, "wh1000")
    assert "Sony WH-1000XM4" in search(NAMES, "sywh")


def test_no_match():
    assert score("zzz", "Sennheiser HD 600") is None
    assert search(NAMES, "zzz") == []


def test_empty_query_lists_everything_sorted():
    assert search(NAMES, "") == sorted(NAMES)


def test_limit_and_duplicates():
    assert search(NAMES + NAMES, "sennheiser", limit=2) == ["Sennheiser HD 600", "Sennheiser HD 650"]


def test_match_at_a_word_start_beats_a_match_inside_a_word():
    # "denonahd600" contains "hd600" earlier, but only inside "AH-D600"
    names = ["Denon AH-D600", "Sennheiser HD 600"]
    assert search(names, "hd600") == ["Sennheiser HD 600", "Denon AH-D600"]


def test_prepared_search_gives_the_same_answer():
    prepared = [prepare(name) for name in NAMES]
    assert search_prepared(prepared, "hd6") == search(NAMES, "hd6")
