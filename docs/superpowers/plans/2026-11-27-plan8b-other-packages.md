# Plan 8b: Debian, Fedora, Nix and AppImage Packages — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and smoke-test packages for the other big distribution families, each in a clean Docker container: `.deb` (Debian 13), `.rpm` (Fedora 45), a Nix flake (package + NixOS module) and an AppImage.

**Architecture:** Every package installs the same things as the Arch package (spec §9.1): the app, `packaging/linuxblaster-control.desktop`, the icon as `hicolor/scalable/apps/linuxblaster-control.svg`, the udev rule (not in the AppImage: there the "Allow access" button does it), the licence, the bundled AutoEq DB (inside the Python package). Each family has a `build.sh` that runs the build in Docker and puts the result in `packaging/out/` (git-ignored), and every result is installed into a **fresh** container and checked by one shared `packaging/smoke-test.sh`.

**Tech Stack:** Docker; Debian 13 (debhelper 13, dh-python, pybuild-plugin-pyproject); Fedora 45 (pyproject-rpm-macros); Nix 2.36 with flakes (nixpkgs unstable, PySide6 6.12); AppImage with python-build-standalone + PySide6-Essentials wheels + appimagetool.

**Verified facts (2026-11-27, in containers):**

| | Debian 13 (trixie) | Fedora 45 | nixpkgs unstable | PyPI |
|---|---|---|---|---|
| Python | 3.13.5 | 3.14 | 3.13 | — |
| PySide6 | 6.8.2, split: `python3-pyside6.qtcore/qtgui/qtwidgets/qtnetwork` | `python3-pyside6` 6.11.2 | `python3Packages.pyside6` 6.12.0 | `PySide6-Essentials` 6.12.0 |
| pyalsa | `python3-pyalsa` 1.2.12 | **`python3-alsa`** 1.2.14 | **none** | **none** (`pyalsa 1.1` there is unrelated) |
| SVG icon plugin | `qt6-svg-plugins` | `qt6-qtsvg` | `qt6.qtsvg` | in the wheel |
| setuptools (needs ≥ 77) | 78.1.1 | 83.0 | ok | ok |
| pytest-qt | `python3-pytestqt` 4.4 | `python3-pytest-qt` 4.5 | `pytest-qt` | — |

Where pyalsa is missing (Nix, AppImage) it is built from the official ALSA release tarball `https://www.alsa-project.org/files/pub/pyalsa/pyalsa-1.2.14.tar.bz2` with a pinned sha256. The app works without pyalsa (mixer and Direct Mode greyed out), but parity is the goal.

**Rules for every task:**
- Never run anything from `reference/`; never use sudo on the host; Docker only.
- Every downloaded file other than distribution packages and Docker images is pinned by sha256 in the script (first download → print the hash → write it into the script → the script verifies with `sha256sum -c`). Say in the commit message where each hash came from.
- No personal data in packages: the maintainer is `Linuxblaster Control <noreply@invalid>`.
- `packaging/out/` is git-ignored; never commit build output.

---

## File structure

| File | Responsibility |
|---|---|
| `packaging/smoke-test.sh` | Checks an installed package (run inside a container) |
| `packaging/debian/{control,rules,changelog,copyright,source/format}`, `packaging/debian/build.sh` | Debian package |
| `packaging/rpm/linuxblaster-control.spec`, `packaging/rpm/build.sh` | Fedora package |
| `flake.nix`, `flake.lock`, `packaging/nix/{package.nix,pyalsa.nix,module.nix}`, `packaging/nix/build.sh` | Nix package + NixOS module |
| `packaging/appimage/{build.sh,inside.sh,AppRun}` | AppImage |
| `tests/test_packaging.py` | (modify) versions and file names agree everywhere |
| `README.md`, `.gitignore` | (modify) install instructions; `packaging/out/` |

---

### Task 1: Shared smoke test and version checks

**Files:** Create `packaging/smoke-test.sh`; Modify `.gitignore`, `tests/test_packaging.py`

- [ ] **Step 1:** `packaging/smoke-test.sh` (executable):

```sh
#!/bin/sh
# Check an installed linuxblaster-control package. Runs inside a fresh
# container, without a G6: it only checks that everything is in place and
# that the window can be built.
#   smoke-test.sh [python]    # python: the interpreter the app uses (default python3)
set -eu
python=${1:-python3}

linuxblaster-control --help >/dev/null
echo "ok: command"

QT_QPA_PLATFORM=offscreen "$python" - <<'EOF'
from PySide6.QtWidgets import QApplication
app = QApplication([])
from linuxblaster_control.ui.icon import app_icon
assert not app_icon().pixmap(32, 32).isNull(), "the SVG icon can't be drawn (Qt SVG plugin missing?)"
from linuxblaster_control.autoeq.database import load_bundled
assert len(load_bundled().entries) > 8000, "bundled AutoEq database missing"
from linuxblaster_control.ui.app import build
window, device, mixer = build()  # builds everything, starts nothing
print("ok: window, icon, AutoEq database")
try:
    import alsa.alsamixer  # noqa: F401
    print("ok: pyalsa")
except ImportError:
    print("MISSING: pyalsa (mixer controls will be unavailable)")
    raise SystemExit(1)
EOF

if [ "${SKIP_SYSTEM_FILES:-}" != 1 ]; then
    test -f /usr/share/applications/linuxblaster-control.desktop
    test -f /usr/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    test -f /usr/lib/udev/rules.d/70-linuxblaster-control.rules
    echo "ok: menu entry, icon, udev rule"
fi
```

Check `load_bundled()`'s real return shape first (`linuxblaster_control/autoeq/database.py`) and adapt the `entries` line to it.

- [ ] **Step 2:** `.gitignore` add `packaging/out/`.

- [ ] **Step 3:** In `tests/test_packaging.py` add a helper used by later tasks:

```python
VERSION = PYPROJECT["project"]["version"]


def packaging_text(*parts: str) -> str:
    return (REPO / "packaging").joinpath(*parts).read_text()
```

and change `test_arch_package_version_matches_the_project` to use `VERSION` and `packaging_text("arch", "PKGBUILD")`.

- [ ] **Step 4:** `.venv/bin/pytest -q` passes; `sh -n packaging/smoke-test.sh`. Commit `build: shared smoke test for packages`.

---

### Task 2: Debian package

**Files:** Create `packaging/debian/*`; Modify `tests/test_packaging.py`

- [ ] **Step 1: Failing test** (add to `tests/test_packaging.py`):

```python
def test_debian_version_matches_the_project():
    first_line = packaging_text("debian", "changelog").splitlines()[0]
    assert first_line.startswith(f"linuxblaster-control ({VERSION}) ")
```

- [ ] **Step 2: The packaging files**

`packaging/debian/source/format`:
```
3.0 (native)
```

`packaging/debian/changelog` (date in RFC 2822; keep this exact layout, two spaces before the date):
```
linuxblaster-control (0.1.1) unstable; urgency=medium

  * First Debian package.

 -- Linuxblaster Control <noreply@invalid>  Fri, 27 Nov 2026 14:00:00 +0100
```

`packaging/debian/control`:
```
Source: linuxblaster-control
Section: sound
Priority: optional
Maintainer: Linuxblaster Control <noreply@invalid>
Build-Depends: debhelper-compat (= 13),
               dh-python,
               pybuild-plugin-pyproject,
               python3-all,
               python3-setuptools,
               python3-pytest <!nocheck>,
               python3-pytestqt <!nocheck>,
               python3-pyside6.qtcore <!nocheck>,
               python3-pyside6.qtgui <!nocheck>,
               python3-pyside6.qtwidgets <!nocheck>,
               python3-pyside6.qtnetwork <!nocheck>,
               desktop-file-utils <!nocheck>
Standards-Version: 4.7.0
Rules-Requires-Root: no

Package: linuxblaster-control
Architecture: all
Depends: ${python3:Depends},
         ${misc:Depends},
         python3-pyside6.qtcore,
         python3-pyside6.qtgui,
         python3-pyside6.qtwidgets,
         python3-pyside6.qtnetwork,
         qt6-svg-plugins,
         python3-pyalsa
Description: control the Creative Sound BlasterX G6 USB DAC/amp
 Desktop app for the Sound BlasterX G6: SBX effects, 10-band EQ with presets,
 AutoEq headphone corrections, DAC filter, outputs and the G6's mixer.
 Includes a udev rule that gives the logged-in user access to the device.
```

`packaging/debian/rules` (executable; recipe lines start with a TAB):
```make
#!/usr/bin/make -f
export PYBUILD_NAME = linuxblaster-control
export QT_QPA_PLATFORM = offscreen
PKG = debian/linuxblaster-control

%:
	dh $@ --buildsystem=pybuild

# The tests need the whole source tree (they read packaging/), so they run
# here against the source instead of pybuild's copy.
override_dh_auto_test:
ifeq (,$(filter nocheck,$(DEB_BUILD_OPTIONS)))
	python3 -m pytest -q -p no:cacheprovider
	desktop-file-validate packaging/linuxblaster-control.desktop
endif

override_dh_auto_install:
	dh_auto_install
	install -Dm644 packaging/linuxblaster-control.desktop $(PKG)/usr/share/applications/linuxblaster-control.desktop
	install -Dm644 linuxblaster_control/ui/icon.svg $(PKG)/usr/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
	install -Dm644 packaging/70-linuxblaster-control.rules $(PKG)/usr/lib/udev/rules.d/70-linuxblaster-control.rules
```

`packaging/debian/copyright` (DEP-5):
```
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: linuxblaster-control

Files: *
Copyright: 2026 Stefanco
License: MIT

Files: linuxblaster_control/autoeq/data/*
Copyright: Jaakko Pasanen
License: MIT
Comment: Generated from the AutoEq project's results.

License: MIT
 Permission is hereby granted, free of charge, to any person obtaining a copy
 of this software and associated documentation files (the "Software"), to deal
 in the Software without restriction, including without limitation the rights
 to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 copies of the Software, and to permit persons to whom the Software is
 furnished to do so, subject to the following conditions:
 .
 The above copyright notice and this permission notice shall be included in all
 copies or substantial portions of the Software.
 .
 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 SOFTWARE.
```

`packaging/debian/build.sh` (executable):
```sh
#!/bin/sh
# Build the .deb in a clean Debian 13 container and smoke-test it in another.
# Uses the last commit (git archive), like the Arch package.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
git archive --format=tar HEAD | docker run --rm -i -v "$PWD/packaging/out:/out" debian:trixie-slim sh -euc '
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends devscripts equivs >/dev/null
    mkdir /build && cd /build && tar -x
    cp -r packaging/debian debian
    mk-build-deps -i -r -t "apt-get -y -qq --no-install-recommends" debian/control >/dev/null
    dpkg-buildpackage -us -uc -b
    cp ../linuxblaster-control_*_all.deb /out/
'
deb=$(ls -t packaging/out/linuxblaster-control_*_all.deb | head -1)
docker run --rm -v "$PWD/packaging:/p:ro" debian:trixie-slim sh -euc "
    apt-get update -qq
    apt-get install -y -qq /p/out/$(basename "$deb") >/dev/null
    /p/smoke-test.sh
"
echo "built and checked: $deb"
```

- [ ] **Step 3:** Run the test (`.venv/bin/pytest tests/test_packaging.py -q`, passes now), then `packaging/debian/build.sh`. Expected: `dpkg-buildpackage` runs all tests (`… passed`), the smoke test prints its four `ok:` lines, no `MISSING`. If the build or lintian-style problems occur, fix the packaging files (not the app) and re-run. Report the build's own test output and the `.deb` size.
- [ ] **Step 4:** `dpkg-deb -c` the result (in a container or with `ar`/`tar` on the host) and check: no `reference/`, no `tests/`; the three system files are there. Commit `feat(packaging): Debian package`.

---

### Task 3: Fedora package

**Files:** Create `packaging/rpm/linuxblaster-control.spec`, `packaging/rpm/build.sh`; Modify `tests/test_packaging.py`

- [ ] **Step 1: Failing test**

```python
def test_rpm_version_matches_the_project():
    assert f"\nVersion:        {VERSION}\n" in packaging_text("rpm", "linuxblaster-control.spec")
```

- [ ] **Step 2:** `packaging/rpm/linuxblaster-control.spec`:

```spec
Name:           linuxblaster-control
Version:        0.1.1
Release:        1%{?dist}
Summary:        Control the Creative Sound BlasterX G6 USB DAC/amp
License:        MIT
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-pytest
BuildRequires:  python3-pytest-qt
BuildRequires:  python3-pyside6
BuildRequires:  desktop-file-utils
BuildRequires:  systemd-rpm-macros
Requires:       python3-pyside6
Requires:       qt6-qtsvg
Requires:       python3-alsa
Requires:       hicolor-icon-theme

%description
Desktop app for the Sound BlasterX G6: SBX effects, 10-band EQ with presets,
AutoEq headphone corrections, DAC filter, outputs and the G6's mixer.
Includes a udev rule that gives the logged-in user access to the device.

%prep
%autosetup

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -l linuxblaster_control
install -Dm644 packaging/linuxblaster-control.desktop %{buildroot}%{_datadir}/applications/linuxblaster-control.desktop
install -Dm644 linuxblaster_control/ui/icon.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/linuxblaster-control.svg
install -Dm644 packaging/70-linuxblaster-control.rules %{buildroot}%{_udevrulesdir}/70-linuxblaster-control.rules

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/linuxblaster-control.desktop
export QT_QPA_PLATFORM=offscreen
%pytest -q -p no:cacheprovider

%files -f %{pyproject_files}
%doc README.md
%{_bindir}/linuxblaster-control
%{_datadir}/applications/linuxblaster-control.desktop
%{_datadir}/icons/hicolor/scalable/apps/linuxblaster-control.svg
%{_udevrulesdir}/70-linuxblaster-control.rules

%changelog
* Fri Nov 27 2026 Linuxblaster Control <noreply@invalid> - 0.1.1-1
- First Fedora package
```

`packaging/rpm/build.sh` (executable):

```sh
#!/bin/sh
# Build the .rpm in a clean Fedora container and smoke-test it in another.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
version=$(sed -n 's/^Version: *//p' packaging/rpm/linuxblaster-control.spec)
git archive --format=tar.gz --prefix="linuxblaster-control-$version/" HEAD > "packaging/out/linuxblaster-control-$version.tar.gz"
docker run --rm -v "$PWD/packaging:/p" fedora:45 sh -euc "
    dnf -y -q install rpm-build rpmdevtools 'dnf-command(builddep)' >/dev/null
    rpmdev-setuptree
    cp /p/out/linuxblaster-control-$version.tar.gz ~/rpmbuild/SOURCES/
    cp /p/rpm/linuxblaster-control.spec ~/rpmbuild/SPECS/
    dnf -y -q builddep ~/rpmbuild/SPECS/linuxblaster-control.spec >/dev/null
    rpmbuild -ba ~/rpmbuild/SPECS/linuxblaster-control.spec
    cp ~/rpmbuild/RPMS/noarch/linuxblaster-control-*.rpm /p/out/
"
rpm=$(ls -t packaging/out/linuxblaster-control-*.noarch.rpm | head -1)
docker run --rm -v "$PWD/packaging:/p:ro" fedora:45 sh -euc "
    dnf -y -q install /p/out/$(basename "$rpm") >/dev/null
    /p/smoke-test.sh
"
echo "built and checked: $rpm"
```

(`%generate_buildrequires` needs a two-pass build; if plain `rpmbuild -ba` stops with "Wrote: … buildreqs.nosrc.rpm", install those with `dnf builddep` on the `.nosrc.rpm` and run `rpmbuild -ba` again — put that loop in the script.) If `fedora:45` isn't a tag yet, use `fedora:latest` and write the real number in the commit message.

- [ ] **Step 3:** Run the test and `packaging/rpm/build.sh`. Expected: `%check` runs the tests, smoke test `ok:` ×4. Commit `feat(packaging): Fedora package`.

---

### Task 4: Nix flake and NixOS module

**Files:** Create `flake.nix`, `packaging/nix/package.nix`, `packaging/nix/pyalsa.nix`, `packaging/nix/module.nix`, `packaging/nix/build.sh`, then the generated `flake.lock`; Modify `tests/test_packaging.py`

- [ ] **Step 1: Failing test**

```python
def test_nix_version_matches_the_project():
    assert f'version = "{VERSION}";' in packaging_text("nix", "package.nix")
```

- [ ] **Step 2: Files**

`flake.nix`:

```nix
{
  description = "Control the Creative Sound BlasterX G6 USB DAC/amp";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forEachSystem = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forEachSystem (pkgs: {
        default = pkgs.callPackage ./packaging/nix/package.nix { };
      });
      nixosModules.default = import ./packaging/nix/module.nix self;
    };
}
```

`packaging/nix/pyalsa.nix`:

```nix
# pyalsa (ALSA's Python binding) is not in nixpkgs; built from the ALSA release.
{ lib, python3Packages, fetchurl, alsa-lib }:

python3Packages.buildPythonPackage rec {
  pname = "pyalsa";
  version = "1.2.14";
  pyproject = true;
  src = fetchurl {
    url = "https://www.alsa-project.org/files/pub/pyalsa/pyalsa-${version}.tar.bz2";
    hash = "sha256-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";  # replace: first build prints the real hash
  };
  build-system = [ python3Packages.setuptools ];
  buildInputs = [ alsa-lib ];
  doCheck = false;  # its tests need a sound card
  pythonImportsCheck = [ "alsa.alsamixer" ];
  meta.license = lib.licenses.lgpl21Plus;
}
```

`packaging/nix/package.nix`:

```nix
{ lib, python3Packages, callPackage, qt6 }:

python3Packages.buildPythonApplication {
  pname = "linuxblaster-control";
  version = "0.1.1";
  pyproject = true;
  src = lib.cleanSource ../..;

  build-system = [ python3Packages.setuptools ];
  dependencies = [ python3Packages.pyside6 (callPackage ./pyalsa.nix { }) ];

  nativeBuildInputs = [ qt6.wrapQtAppsHook ];
  buildInputs = [ qt6.qtbase qt6.qtsvg qt6.qtwayland ];
  # One wrapper with both the Python and the Qt environment.
  dontWrapQtApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${qtWrapperArgs[@]}")
  '';

  nativeCheckInputs = [ python3Packages.pytestCheckHook python3Packages.pytest-qt ];
  preCheck = "export QT_QPA_PLATFORM=offscreen";

  postInstall = ''
    install -Dm644 packaging/linuxblaster-control.desktop $out/share/applications/linuxblaster-control.desktop
    install -Dm644 linuxblaster_control/ui/icon.svg $out/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    install -Dm644 packaging/70-linuxblaster-control.rules $out/lib/udev/rules.d/70-linuxblaster-control.rules
  '';

  meta = {
    description = "Control the Creative Sound BlasterX G6 USB DAC/amp";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "linuxblaster-control";
  };
}
```

`packaging/nix/module.nix`:

```nix
# NixOS module:  imports = [ linuxblaster-control.nixosModules.default ];
#                programs.linuxblaster-control.enable = true;
self:
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.linuxblaster-control;
  package = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
in
{
  options.programs.linuxblaster-control = {
    enable = lib.mkEnableOption "Linuxblaster Control for the Sound BlasterX G6";
    loadAudioDriverEarly = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = ''
        Load snd-usb-audio from the initrd. Fixes "no sound after boot until
        replugging": the G6 falls back to USB 1.1 when no audio driver talks
        to it within about 3.5 s (see the README).
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ package ];
    services.udev.packages = [ package ];
    boot.initrd.kernelModules = lib.mkIf cfg.loadAudioDriverEarly [ "snd_usb_audio" ];
  };
}
```

`packaging/nix/build.sh` (executable):

```sh
#!/bin/sh
# Build the Nix package in a container (nix flakes need the files in git:
# commit first) and smoke-test the result. Also evaluates the NixOS module.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
git archive --format=tar HEAD | docker run --rm -i -v "$PWD:/repo" nixos/nix:latest sh -euc '
    export NIX_CONFIG="experimental-features = nix-command flakes"
    mkdir /src && cd /src && tar -x
    git init -q && git add -A && git -c user.name=build -c user.email=build@invalid commit -qm build
    nix build -L .#default
    [ -f /repo/flake.lock ] || cp flake.lock /repo/flake.lock   # first build: keep the pinned nixpkgs
    nix flake check --no-build
    nix shell nixpkgs#coreutils --command sh -c "PATH=\$PWD/result/bin:\$PATH SKIP_SYSTEM_FILES=1 /src/packaging/smoke-test.sh \$(ls -d \$PWD/result/bin/.linuxblaster-control-wrapped >/dev/null 2>&1; echo python3)"
    test -f result/share/applications/linuxblaster-control.desktop
    test -f result/lib/udev/rules.d/70-linuxblaster-control.rules
    echo ok: nix outputs
'
```

The smoke test's Python part must run with the package's own Python environment: use `nix shell .#default nixpkgs#python3 …` or better run it through the package's interpreter (look at `result/bin/linuxblaster-control` to find the wrapped Python and its `PYTHONPATH`/`NIX_PYTHONPATH`). Adjust the last steps so that the four checks really run against the built package; report how.

- [ ] **Step 3:** First run fails at the pyalsa hash; put the printed `sha256-…` into `pyalsa.nix` and re-run. Expected: tests run in `checkPhase` (pytestCheckHook), smoke test ok, module evaluates. Commit with `flake.lock`: `feat(packaging): Nix flake with NixOS module`.

---

### Task 5: AppImage

**Files:** Create `packaging/appimage/build.sh`, `packaging/appimage/inside.sh`, `packaging/appimage/AppRun`

- [ ] **Step 1: Design** (no unit test; the smoke test checks it):
  - Built in `debian:bookworm-slim` (glibc 2.36, so it runs on most current distributions).
  - Python: `python-build-standalone` (relocatable CPython 3.13, `x86_64-unknown-linux-gnu-install_only` tarball from `github.com/astral-sh/python-build-standalone/releases`), pinned URL and sha256.
  - `pip install --no-deps` of: `PySide6-Essentials==6.12.0`, `shiboken6==6.12.0` (pinned with `--require-hashes` hashes from PyPI), our wheel (built from the git archive), and pyalsa built from the ALSA tarball (pinned sha256; needs `libasound2-dev` and `gcc` in the build container; links against the system `libasound.so.2` at run time).
  - `AppRun`:

```sh
#!/bin/sh
# Start the app with the bundled Python.
here=$(dirname "$(readlink -f "$0")")
exec "$here/usr/python/bin/python3" -m linuxblaster_control "$@"
```

  - AppDir root: `linuxblaster-control.desktop` (copied from packaging/), `linuxblaster-control.svg` (the icon), `AppRun`.
  - `appimagetool` (pinned release + sha256 from `github.com/AppImage/appimagetool/releases`), run with `--appimage-extract-and-run` (no FUSE in Docker). Output: `packaging/out/Linuxblaster_Control-<version>-x86_64.AppImage`.
  - No udev rule inside: the app's "Allow access" button covers it.
- [ ] **Step 2:** Write `inside.sh` (runs in the build container) and `build.sh` (host: git archive → container → output), with every download verified by `sha256sum -c`.
- [ ] **Step 3: Smoke test** in a fresh `debian:trixie-slim` with the usual desktop libraries a Qt app needs (`libgl1 libegl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libasound2`):
  `./Linuxblaster_Control-*.AppImage --appimage-extract-and-run --help`, then `--appimage-extract` and run `SKIP_SYSTEM_FILES=1 PATH=…/squashfs-root:$PATH smoke-test.sh squashfs-root/usr/python/bin/python3` with a tiny `linuxblaster-control` shim on PATH that calls AppRun. Report the AppImage size and any library that had to be added.
- [ ] **Step 4:** Commit `feat(packaging): AppImage`.

---

### Task 6: README

- [ ] Replace "From source (any distribution)" by sections "Debian / Ubuntu", "Fedora", "NixOS", "AppImage", "From source": each says how to build (`packaging/<family>/build.sh`, needs Docker) and install (`sudo apt install ./packaging/out/…deb`, `sudo dnf install ./packaging/out/…rpm`, the flake input + `programs.linuxblaster-control.enable = true;` with optional `loadAudioDriverEarly = true;`, `chmod +x` the AppImage and run it; the AppImage has no udev rule → "Allow access"). Ubuntu: note that it needs a release with PySide6 packages (Ubuntu 25.04 or newer) — check with `docker run --rm ubuntu:25.04 apt-cache policy python3-pyside6.qtwidgets` and write what you find.
- [ ] `.venv/bin/pytest -q` passes. Commit `docs: install instructions for all packages`.

---

## Done when

All four `build.sh` scripts build their package from a clean checkout, the package's own build runs the test suite (where the family supports it), and the shared smoke test passes on a fresh container for each.

## Changes after the final review

1. AppImage: the type2 runtime is pinned (release `20251108`, sha256-checked) and passed with `--runtime-file`; before, appimagetool downloaded the moving `continuous` runtime unchecked.
2. Hidden `linuxblaster-control --self-test` (`linuxblaster_control/self_test.py`): checks icon, AutoEq DB, window and pyalsa without touching the G6; `smoke-test.sh` now calls it, so every package is tested through its real launcher (the Nix wrapper parsing and the AppImage shim are gone).
3. Autostart uses `$APPIMAGE` only when this Python runs inside that AppImage's `$APPDIR`.
4. NixOS module: `package` option built from the user's nixpkgs; README uses `git+file://` instead of `path:`.
5. Build output in `packaging/out/` belongs to the user, not root.
6. Containers get write access only to `packaging/out/`.
7. Build-time scripts come from the `git archive HEAD` tarball, not the working tree.
8. Pinned images: `fedora:45`, a fixed `nixos/nix` tag.
9. AppImage glibc minimum stated once: 2.34.
10. `inside.sh`: `pip_install()` function instead of an unquoted multi-word variable.
