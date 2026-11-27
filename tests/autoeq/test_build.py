from linuxblaster_control.autoeq.build import build, main
from linuxblaster_control.autoeq.database import load

from tests.autoeq.test_profile import HD600 as HD600_TEXT


def make_checkout(root):
    results = root / "results"
    good = results / "oratory1990" / "over-ear" / "Sennheiser HD 600"
    good.mkdir(parents=True)
    (good / "Sennheiser HD 600 FixedBandEQ.txt").write_text(HD600_TEXT)
    bad = results / "t" / "r" / "Broken"
    bad.mkdir(parents=True)
    (bad / "Broken FixedBandEQ.txt").write_text("nonsense")
    (results / "INDEX.md").write_text(
        "# Index\n"
        "- [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990\n"
        "- [Broken](./t/r/Broken) by t\n"
        "- [Missing](./t/r/Missing) by t on R\n"
        "- [Evil](./../outside) by t\n"
    )
    return results


def test_build_counts_everything(tmp_path):
    entries, stats = build(make_checkout(tmp_path))
    assert [entry.name for entry in entries] == ["Sennheiser HD 600"]
    assert stats == {"listed": 4, "built": 1, "invalid": 1, "missing": 1, "unsafe": 1}


def test_main_writes_the_database(tmp_path, capsys):
    make_checkout(tmp_path)
    output = tmp_path / "db.json.gz"
    assert main([str(tmp_path), str(output), "--source", "test@abc"]) == 0
    database = load(output)
    assert database.source == "test@abc"
    assert len(database.entries) == 1
    assert "built 1" in capsys.readouterr().out
