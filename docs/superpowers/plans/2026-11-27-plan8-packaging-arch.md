# Plan 8: Packaging (Arch first), README, Licence, Autostart — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the app installable like any other desktop app on Arch: a pacman package with the app, a menu entry, the icon, the udev rule and the bundled AutoEq database; an MIT licence and a README; and a "Start at log-in" checkbox in the app.

**Architecture:** `pyproject.toml` stays the single build description (wheel via `python -m build`). `packaging/` holds what a wheel can't install: the `.desktop` file, the udev rule and `packaging/arch/PKGBUILD` (builds from a `git archive` tarball of the checkout). Autostart is a small Qt-free module writing `~/.config/autostart/linuxblaster-control.desktop`, plus a checkbox widget in the sidebar.

**Tech Stack:** setuptools ≥ 77 (SPDX licence string), python-build, python-installer, makepkg, desktop-file-validate.

**Spec:** §9.1 (packages), §8.4 (rule location). **Decided with the user:** licence MIT; autostart as an in-app toggle that runs `--tray --apply-last`. **Later (Plan 8b):** .deb, .rpm, AppImage and Nix flake, built and smoke-tested in Docker containers.

**Facts:** `makepkg`, `desktop-file-validate` and `appstreamcli` are installed; `python-build`, `python-installer`, `python-pytest`, `python-pytest-qt` are in Arch `extra` but not installed (the user installs them with sudo). Arch's systemd package reloads udev rules by itself when a package adds one (pacman hook); the device must be re-plugged once for the new rule. There is no git remote, so the PKGBUILD builds from a local tarball.

---

## File structure

| File | Responsibility |
|---|---|
| `LICENSE` | MIT licence |
| `README.md` | What it does, install, access, use, safety notes, development |
| `pyproject.toml` | (modify) licence, readme, classifiers, setuptools ≥ 77 |
| `packaging/linuxblaster-control.desktop` | Menu entry |
| `linuxblaster_control/autostart.py` | Write / remove the XDG autostart entry |
| `linuxblaster_control/ui/autostart_box.py` | "Start at log-in" checkbox |
| `linuxblaster_control/ui/window.py` | (modify) put the checkbox in the sidebar |
| `packaging/arch/PKGBUILD`, `packaging/arch/make-source.sh` | Arch package |
| `.gitignore` | (modify) package build output |
| `tests/test_packaging.py`, `tests/test_autostart.py`, `tests/ui/test_autostart_box.py` | Tests |

---

### Task 1: Licence and project metadata

**Files:**
- Create: `LICENSE`, `tests/test_packaging.py`
- Modify: `pyproject.toml`

- [ ] **Step 1: Write the failing tests**

`tests/test_packaging.py`:

```python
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
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/test_packaging.py -v`
Expected: FAIL (`KeyError: 'license'`)

- [ ] **Step 3: Implement**

`LICENSE`:

```
MIT License

Copyright (c) 2026 Stefanco

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

In `pyproject.toml`:
- `[build-system] requires = ["setuptools>=77"]` (SPDX licence strings need 77).
- In `[project]` add after `description`:

```toml
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
classifiers = [
    "Environment :: X11 Applications :: Qt",
    "Intended Audience :: End Users/Desktop",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Topic :: Multimedia :: Sound/Audio :: Mixers",
]
```

(`README.md` is written in Task 5; create an empty placeholder file now so the build doesn't fail: `touch README.md`.)

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/test_packaging.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add LICENSE README.md pyproject.toml tests/test_packaging.py
git commit -m "chore: MIT licence and project metadata"
```

---

### Task 2: Menu entry

**Files:**
- Create: `packaging/linuxblaster-control.desktop`
- Modify: `tests/test_packaging.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_packaging.py`:

```python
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
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/test_packaging.py -v`
Expected: FAIL (file missing)

- [ ] **Step 3: Implement**

`packaging/linuxblaster-control.desktop`:

```ini
[Desktop Entry]
Type=Application
Name=Linuxblaster Control
GenericName=Sound Card Control
Comment=Control the Creative Sound BlasterX G6: effects, EQ, AutoEq and mixer
Exec=linuxblaster-control
Icon=linuxblaster-control
Terminal=false
Categories=AudioVideo;Audio;Mixer;Qt;
Keywords=G6;Sound Blaster;Creative;equalizer;EQ;AutoEq;DAC;SBX;
StartupWMClass=linuxblaster-control
SingleMainWindow=true
```

If `desktop-file-validate` reports anything, fix the file (not the test) and note what in the commit message.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/test_packaging.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add packaging/linuxblaster-control.desktop tests/test_packaging.py
git commit -m "feat(packaging): menu entry"
```

---

### Task 3: Autostart entry

**Files:**
- Create: `linuxblaster_control/autostart.py`
- Test: `tests/test_autostart.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_autostart.py`:

```python
import shutil
import subprocess

import pytest

from linuxblaster_control import autostart


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # never the real ~/.config
    return tmp_path


def entry_file(config_home):
    return config_home / "autostart" / "linuxblaster-control.desktop"


def test_enable_writes_the_entry_and_disable_removes_it(config_home):
    assert not autostart.is_enabled()
    autostart.enable(["/usr/bin/linuxblaster-control"])
    assert autostart.is_enabled()
    assert "Exec=/usr/bin/linuxblaster-control --tray --apply-last\n" in entry_file(config_home).read_text()
    autostart.disable()
    assert not autostart.is_enabled()
    autostart.disable()  # already off: fine


def test_paths_with_spaces_are_quoted(config_home):
    autostart.enable(["/home/me/My Apps/python", "-m", "linuxblaster_control"])
    assert 'Exec="/home/me/My Apps/python" -m linuxblaster_control --tray --apply-last\n' in entry_file(config_home).read_text()


@pytest.mark.parametrize("bad", ["/a$b/python", "/a%b/python", '/a"b/python', "/a\\b/python", "/a`b/python"])
def test_paths_that_need_escaping_are_refused(bad):
    # Rare, and escaping rules for Exec are easy to get wrong: refuse instead.
    with pytest.raises(ValueError):
        autostart.enable([bad])
    assert not autostart.is_enabled()


def test_command_prefers_the_installed_launcher(monkeypatch):
    monkeypatch.setattr(autostart.shutil, "which", lambda name: "/usr/bin/linuxblaster-control")
    assert autostart.app_command() == ["/usr/bin/linuxblaster-control"]
    monkeypatch.setattr(autostart.shutil, "which", lambda name: None)
    assert autostart.app_command()[1:] == ["-m", "linuxblaster_control"]


@pytest.mark.skipif(shutil.which("desktop-file-validate") is None, reason="desktop-file-validate missing")
def test_entry_is_valid(config_home):
    autostart.enable(["/usr/bin/linuxblaster-control"])
    result = subprocess.run(["desktop-file-validate", str(entry_file(config_home))], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == "", result.stdout
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/test_autostart.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autostart.py`:

```python
"""Start the app at log-in, hidden in the tray, via an XDG autostart entry.

Desktops (KDE, GNOME, …) start every entry in ~/.config/autostart/ at
log-in. Removing the file turns it off again.
"""

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

FILE_NAME = "linuxblaster-control.desktop"
ARGUMENTS = ("--tray", "--apply-last")
# Arguments made only of these characters need no quoting in an Exec line.
PLAIN = re.compile(r"[A-Za-z0-9_@+=:,./-]+")
# These would need escaping (and % is a field code); refuse them instead.
NEEDS_ESCAPING = set('"`$\\%\n')


def autostart_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    if not base or not Path(base).is_absolute():  # the XDG spec says to ignore relative paths
        base = str(Path.home() / ".config")
    return Path(base) / "autostart"


def is_enabled() -> bool:
    return (autostart_dir() / FILE_NAME).is_file()


def app_command() -> list[str]:
    """How to start this app: the installed launcher, else this Python with -m."""
    installed = shutil.which("linuxblaster-control")
    if installed:
        return [installed]
    return [sys.executable, "-m", "linuxblaster_control"]


def enable(command: list[str] | None = None) -> None:
    exec_line = " ".join(_exec_argument(part) for part in [*(command or app_command()), *ARGUMENTS])
    text = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Linuxblaster Control\n"
        "Comment=Sound BlasterX G6 control, started in the tray\n"
        f"Exec={exec_line}\n"
        "Icon=linuxblaster-control\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    directory = autostart_dir()
    directory.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".linuxblaster-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, directory / FILE_NAME)  # never a half-written entry
    except BaseException:
        os.unlink(temporary)
        raise


def disable() -> None:
    (autostart_dir() / FILE_NAME).unlink(missing_ok=True)


def _exec_argument(argument: str) -> str:
    if PLAIN.fullmatch(argument):
        return argument
    if NEEDS_ESCAPING & set(argument):
        raise ValueError(f"This path can't be used for autostart: {argument}")
    return f'"{argument}"'
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/test_autostart.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autostart.py tests/test_autostart.py
git commit -m "feat: autostart entry (start hidden in the tray at log-in)"
```

---

### Task 4: "Start at log-in" checkbox

**Files:**
- Create: `linuxblaster_control/ui/autostart_box.py`
- Modify: `linuxblaster_control/ui/window.py`
- Test: `tests/ui/test_autostart_box.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_autostart_box.py`:

```python
import pytest

from linuxblaster_control import autostart
from linuxblaster_control.ui.autostart_box import AutostartBox
from linuxblaster_control.ui.window import MainWindow

from tests.ui.test_panes import FakeController


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # never the real ~/.config
    return tmp_path


def test_shows_and_switches_autostart(qtbot):
    messages = []
    box = AutostartBox(messages.append)
    qtbot.addWidget(box)
    assert not box.isChecked()
    box.click()
    assert autostart.is_enabled() and box.isChecked()
    box.click()
    assert not autostart.is_enabled() and not box.isChecked()
    assert messages == []


def test_a_failure_is_reported_and_the_box_goes_back(qtbot, monkeypatch):
    def broken(command=None):
        raise OSError("read-only file system")

    monkeypatch.setattr(autostart, "enable", broken)
    messages = []
    box = AutostartBox(messages.append)
    qtbot.addWidget(box)
    box.click()
    assert not box.isChecked()
    assert "read-only file system" in messages[0]


def test_the_window_has_the_box(qtbot):
    window = MainWindow(FakeController())
    qtbot.addWidget(window)
    assert window.autostart_box.text() == "Start at log-in"
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_autostart_box.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/autostart_box.py`:

```python
"""The "Start at log-in" checkbox in the sidebar."""

from collections.abc import Callable

from PySide6.QtWidgets import QCheckBox

from linuxblaster_control import autostart


class AutostartBox(QCheckBox):
    def __init__(self, show_message: Callable[[str], None]):
        super().__init__("Start at log-in")
        self.setToolTip("Starts hidden in the tray and applies the profile you loaded or saved last.")
        self._show_message = show_message
        self.setChecked(autostart.is_enabled())
        self.toggled.connect(self._switch)

    def _switch(self, on: bool) -> None:
        try:
            if on:
                autostart.enable()
            else:
                autostart.disable()
        except (OSError, ValueError) as error:
            self.blockSignals(True)  # going back must not try again
            self.setChecked(not on)
            self.blockSignals(False)
            self._show_message(f"Could not change autostart: {error}")
```

Note: the test patches `autostart.enable` on the module; the box calls `autostart.enable()` through the module, so the patch takes effect.

In `linuxblaster_control/ui/window.py`, in `__init__` right after `side.addWidget(self.load_profile_button)`:

```python
        self.autostart_box = AutostartBox(self.show_message)
        side.addWidget(self.autostart_box)
```

and import `from linuxblaster_control.ui.autostart_box import AutostartBox`.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass. (Other window tests only read the real autostart state, they never click the box.)

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/autostart_box.py linuxblaster_control/ui/window.py tests/ui/test_autostart_box.py
git commit -m "feat(ui): Start at log-in checkbox"
```

---

### Task 5: README

**Files:**
- Modify: `README.md` (placeholder from Task 1)

- [ ] **Step 1: Write it**

`README.md`:

````markdown
# Linuxblaster Control

A Linux desktop app for the **Creative Sound BlasterX G6** USB DAC/amp:
SBX effects, the 10-band EQ with presets, AutoEq headphone corrections,
the DAC filter, outputs and the G6's mixer — without Windows.

Written in Python and Qt (PySide6). Every device command it sends was
checked on a real G6 first; see [docs/protocol.md](docs/protocol.md).

## Features

- **SBX effects:** Surround (with distance), Crystalizer, Bass, Smart Volume
  (experimental), Dialog+, and the SBX master switch.
- **EQ:** 10 bands with preamp; built-in presets (Flat, Rock, Alternative,
  Punk, Metal, Loudness) and your own saved presets.
- **AutoEq:** pick your headphones from about 8800 measured models (bundled,
  can be updated from the internet) and apply the correction.
- **Playback and recording:** output (speakers/headphones), DAC filter,
  Direct Mode, volumes and switches of the G6's mixer.
- **Profiles:** save and load all settings; the same files and folder as the
  original *linuxblaster_control* app (`~/.local/share/linuxblaster/profiles/`).
- **Tray:** show/hide, SBX on/off, EQ presets, quit. Closing the window keeps
  the app in the tray.
- **Start at log-in** (checkbox in the sidebar): starts hidden in the tray and
  applies the profile you loaded or saved last.
- Hardware buttons on the G6 (e.g. Scout Mode) show up in the app at once.

Not supported: lighting, and the G6's own "Direct Mode" HID command (the app
uses the mixer's clock source instead, which is what the hardware button does).

## Install

### Arch Linux

```sh
sudo pacman -S --needed base-devel python-build python-installer python-setuptools python-wheel python-pytest python-pytest-qt
packaging/arch/make-source.sh
cd packaging/arch && makepkg -si
```

Then unplug the G6 and plug it back in once, so the access rule applies.

### From source (any distribution)

Needs Python ≥ 3.11, PySide6 and python-pyalsa (from your distribution, e.g.
`python-pyalsa` on Arch, `python3-pyalsa` on Debian/Fedora). Then:

```sh
python -m linuxblaster_control
```

Without python-pyalsa the app still works, but the mixer controls and Direct
Mode are unavailable.

## Access to the device

The app talks to the G6's HID control interface (`/dev/hidraw*`). Packages
install a udev rule (`/usr/lib/udev/rules.d/70-linuxblaster-control.rules`)
that gives the **logged-in local user** access, nobody else.

Without a package, the app shows an **Allow access** button: it installs the
same rule to `/etc/udev/rules.d/` after asking for your password (polkit).
The rule is a single line, see [packaging/70-linuxblaster-control.rules](packaging/70-linuxblaster-control.rules).

## Command line

```
linuxblaster-control [--apply-last | --apply-profile FILE]
                     [--tray | --minimized] [--minimize-to-tray] [--no-tray] [--debug]
```

| Option | What it does |
|---|---|
| `--apply-last` | Apply the profile loaded or saved last, once the G6 is connected (only what differs) |
| `--apply-profile FILE` | The same with a given profile |
| `--tray`, `--minimized` | Start hidden in the tray |
| `--minimize-to-tray` | Minimising hides the window in the tray (X11 only) |
| `--no-tray` | No tray icon; closing the window quits |
| `--debug` | Detailed log including every device report (also `LINUXBLASTER_LOG=debug`) |

Starting the app a second time brings the running window to the front.

## Good to know

- **Leaving Direct Mode** silences Line/Optical Out on the G6 until the output
  is selected again. The app does that for you automatically.
- **Scout Mode** (button on the G6) replaces your SBX/EQ settings while it is on.
  The app shows it and locks the effect controls; switch SBX on or press the
  button again to get your settings back.
- **Smart Volume** evens out loudness and can hide the effect of EQ changes.
- AutoEq corrections are made for headphones, not speakers.

## Development

```sh
python -m venv --system-site-packages .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

Tests run offscreen with a fake G6; a few read-only checks run against a real
G6 if one is connected. Design and plans: [docs/superpowers](docs/superpowers).

## Licence

MIT, see [LICENSE](LICENSE). The bundled AutoEq database comes from the
[AutoEq project](https://github.com/jaakkopasanen/AutoEq) (MIT, © Jaakko Pasanen).
Not affiliated with Creative Technology.
````

- [ ] **Step 2: Check what the README claims**

Check each claim against the code, and fix the README (never the code) where they differ:
- the six preset names in `linuxblaster_control/eq/presets.py`;
- "about 8800" against `python -c "import gzip,json; print(len(json.load(gzip.open('linuxblaster_control/autoeq/data/autoeq_db.json.gz'))['entries']))"` (adjust the key if the file is shaped differently);
- the flags against `.venv/bin/linuxblaster-control --help`;
- the effect names against `linuxblaster_control/protocol/features.py`.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: README"
```

---

### Task 6: Arch package

**Files:**
- Create: `packaging/arch/PKGBUILD`, `packaging/arch/make-source.sh`
- Modify: `.gitignore`, `tests/test_packaging.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_packaging.py`:

```python
def test_arch_package_version_matches_the_project():
    pkgbuild = (REPO / "packaging" / "arch" / "PKGBUILD").read_text()
    assert f"pkgver={PYPROJECT['project']['version']}\n" in pkgbuild
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/test_packaging.py -v`
Expected: FAIL (`FileNotFoundError`)

- [ ] **Step 3: Implement**

`packaging/arch/PKGBUILD`:

```bash
# Build: run ./make-source.sh, then makepkg -si (see the README).
pkgname=linuxblaster-control
pkgver=0.1.0
pkgrel=1
pkgdesc="Control the Creative Sound BlasterX G6 USB DAC/amp: SBX effects, EQ, AutoEq, mixer"
arch=('any')
license=('MIT')
depends=('python' 'pyside6' 'python-pyalsa' 'hicolor-icon-theme')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
checkdepends=('python-pytest' 'python-pytest-qt')
# A tarball of this git checkout, made by make-source.sh. It is built here from
# our own committed files, so there is no download to verify; a release
# PKGBUILD that downloads the source must pin its sha256 instead of SKIP.
source=("$pkgname-$pkgver.tar.gz")
sha256sums=('SKIP')

build() {
    cd "$pkgname-$pkgver"
    python -m build --wheel --no-isolation
}

check() {
    cd "$pkgname-$pkgver"
    QT_QPA_PLATFORM=offscreen python -m pytest -q -p no:cacheprovider
}

package() {
    cd "$pkgname-$pkgver"
    python -m installer --destdir="$pkgdir" dist/*.whl
    install -Dm644 packaging/linuxblaster-control.desktop "$pkgdir/usr/share/applications/linuxblaster-control.desktop"
    install -Dm644 linuxblaster_control/ui/icon.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/linuxblaster-control.svg"
    install -Dm644 packaging/70-linuxblaster-control.rules "$pkgdir/usr/lib/udev/rules.d/70-linuxblaster-control.rules"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
```

`packaging/arch/make-source.sh` (make it executable: `chmod +x`):

```sh
#!/bin/sh
# Make the PKGBUILD's source tarball from the last commit of this checkout.
# Uncommitted changes are not included, on purpose: the package is built
# from what is in git.
set -eu
cd "$(dirname "$0")"
version=$(sed -n 's/^pkgver=//p' PKGBUILD)
git -C ../.. archive --format=tar.gz --prefix="linuxblaster-control-$version/" \
    -o "$PWD/linuxblaster-control-$version.tar.gz" HEAD
echo "made linuxblaster-control-$version.tar.gz"
```

Add to `.gitignore`:

```
packaging/arch/*.tar.gz
packaging/arch/*.pkg.tar.*
packaging/arch/src/
packaging/arch/pkg/
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add packaging/arch .gitignore tests/test_packaging.py
git commit -m "feat(packaging): Arch PKGBUILD"
```

- [ ] **Step 6: Build the package (needs the user)**

Ask the user to install the build tools (sudo password), suggesting they type it with the `!` prefix:
`! sudo pacman -S --needed python-build python-installer python-pytest python-pytest-qt`

Then (no sudo needed):

```bash
packaging/arch/make-source.sh
cd packaging/arch && makepkg -f
```

Expected: `check()` passes, a `linuxblaster-control-0.1.0-1-any.pkg.tar.zst` is made. Inspect it:

```bash
tar -tf packaging/arch/linuxblaster-control-0.1.0-1-any.pkg.tar.zst | grep -v "__pycache__" | grep -E "^usr/(bin|share/applications|share/icons|lib/udev|share/licenses)|autoeq_db|icon.svg"
```

Expected: `usr/bin/linuxblaster-control`, the `.desktop` file, the icon, the udev rule, the licence, `…/autoeq/data/autoeq_db.json.gz` and `…/ui/icon.svg` inside site-packages. Nothing from `reference/` or `tests/` in the package.

---

### Task 7: Install and live check

Ask the user first. Then the user installs it: `! sudo pacman -U packaging/arch/linuxblaster-control-0.1.0-1-any.pkg.tar.zst`

1. The app appears in the KDE menu as "Linuxblaster Control" with the teal icon; start it from there. The window shows, the tray icon appears, and the taskbar shows the teal icon (not a generic one).
2. Tick "Start at log-in". Check `~/.config/autostart/linuxblaster-control.desktop` has `Exec=/usr/bin/linuxblaster-control --tray --apply-last`. Note to the user: `--apply-last` applies the profile loaded or saved last, which currently is `test.json` (HD 600 AutoEq, headphone EQ). Suggest saving a speaker profile first, or untick the box after the check.
3. Optional: log out and in → the app starts in the tray.
4. The udev rule now exists twice with identical text (`/etc/…` from the Allow access test, `/usr/lib/…` from the package); the `/etc` one takes precedence. Removing the `/etc` copy is optional and up to the user (`sudo rm /etc/udev/rules.d/70-linuxblaster-control.rules`).

Record the results in `docs/evidence/ui-live-2026-11-27.txt` and commit.

---

## Done when

- `.venv/bin/pytest` passes; `makepkg -f` builds with `check()` passing.
- The installed package shows up in the menu with its icon, runs, and the autostart checkbox writes a valid entry.
