"""Checks that the files packages are built from agree with each other."""

import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((REPO / "pyproject.toml").read_text())
VERSION = PYPROJECT["project"]["version"]


def packaging_text(*parts: str) -> str:
    return (REPO / "packaging").joinpath(*parts).read_text()


def test_licence_is_mit_and_shipped():
    assert PYPROJECT["project"]["license"] == "MIT"
    assert PYPROJECT["project"]["license-files"] == ["LICENSE"]
    assert (REPO / "LICENSE").read_text().startswith("MIT License")


def test_readme_is_the_long_description():
    assert PYPROJECT["project"]["readme"] == "README.md"


def test_the_command_is_linuxblaster_control():
    assert PYPROJECT["project"]["scripts"] == {"linuxblaster-control": "linuxblaster_control.ui.app:main"}

import configparser
import shutil
import subprocess

import pytest

DESKTOP = REPO / "packaging" / "linuxblaster-control.desktop"


def desktop_entry(path: Path) -> dict:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # keys are case-sensitive
    parser.read_string(path.read_text())
    return dict(parser["Desktop Entry"])


def test_menu_entry_starts_the_command_with_the_app_icon():
    entry = desktop_entry(DESKTOP)
    assert entry["Exec"] == "linuxblaster-control"
    assert entry["Icon"] == "linuxblaster-control"  # installed as hicolor/scalable/apps/linuxblaster-control.svg
    # Wayland matches windows to the entry by the desktop file name the app sets.
    assert DESKTOP.stem == "linuxblaster-control"


@pytest.mark.skipif(shutil.which("desktop-file-validate") is None, reason="desktop-file-validate missing")
def test_menu_entry_is_valid():
    result = subprocess.run(["desktop-file-validate", str(DESKTOP)], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == "", result.stdout


def test_arch_package_version_matches_the_project():
    assert f"pkgver={VERSION}\n" in packaging_text("arch", "PKGBUILD")


def test_debian_version_matches_the_project():
    first_line = packaging_text("debian", "changelog").splitlines()[0]
    assert first_line.startswith(f"linuxblaster-control ({VERSION}) ")


def test_rpm_version_matches_the_project():
    assert f"\nVersion:        {VERSION}\n" in packaging_text("rpm", "linuxblaster-control.spec")


def test_nix_version_matches_the_project():
    assert f'version = "{VERSION}";' in packaging_text("nix", "package.nix")
