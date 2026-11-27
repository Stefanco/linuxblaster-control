"""Checks that the files packages are built from agree with each other."""

import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((REPO / "pyproject.toml").read_text())


def test_licence_is_mit_and_shipped():
    assert PYPROJECT["project"]["license"] == "MIT"
    assert PYPROJECT["project"]["license-files"] == ["LICENSE"]
    assert (REPO / "LICENSE").read_text().startswith("MIT License")


def test_readme_is_the_long_description():
    assert PYPROJECT["project"]["readme"] == "README.md"


def test_the_command_is_linuxblaster_control():
    assert PYPROJECT["project"]["scripts"] == {"linuxblaster-control": "linuxblaster_control.ui.app:main"}
