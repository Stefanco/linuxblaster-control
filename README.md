# Linuxblaster Control

A Linux desktop app for the **Creative Sound BlasterX G6** USB DAC/amp:
SBX effects, the 10-band EQ with presets, AutoEq headphone corrections,
the DAC filter, outputs and the G6's mixer — without Windows.

How to use it: [user guide](docs/user-guide.md); all documentation: [docs/](docs/README.md).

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
  microphone noise reduction,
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

The other packages are built in Docker containers (Docker must be installed;
nothing is built on your system directly). Each script builds from the last git
commit, then installs the result into a fresh container and checks it. The
results land in `packaging/out/`.

### Debian 13 / Ubuntu 25.04 or newer

```sh
packaging/debian/build.sh
sudo apt install ./packaging/out/linuxblaster-control_*_all.deb
```

Checked on Debian 13 and Ubuntu 25.10. Ubuntu 24.04 has no PySide6 packages:
use the AppImage there. Unplug and replug the G6 once after installing.

### Fedora

```sh
packaging/rpm/build.sh
sudo dnf install ./packaging/out/linuxblaster-control-*.noarch.rpm
```

Checked on Fedora 45. Unplug and replug the G6 once after installing.

### NixOS

In your flake:

```nix
inputs.linuxblaster-control.url = "git+file:///path/to/linuxblaster_control";  # or a git URL

# in the NixOS configuration
imports = [ inputs.linuxblaster-control.nixosModules.default ];
programs.linuxblaster-control.enable = true;
# programs.linuxblaster-control.loadAudioDriverEarly = true;  # see "No sound after boot"
```

The module installs the app and the access rule. The package is built from your
own nixpkgs; `programs.linuxblaster-control.package` replaces it. `packaging/nix/build.sh` builds
and checks the package in a container; `nix run .` starts it from a checkout.

### AppImage (any distribution)

```sh
packaging/appimage/build.sh
chmod +x packaging/out/Linuxblaster_Control-*-x86_64.AppImage
./packaging/out/Linuxblaster_Control-*-x86_64.AppImage
```

Bundles Python, Qt and pyalsa (about 130 MB); needs glibc 2.34 or newer. The
desktop libraries Qt needs are normally installed already; on a minimal system
you may need (Debian names) `libgl1 libegl1 libglib2.0-0 libfontconfig1
libdbus-1-3 libxkbcommon0 libgssapi-krb5-2 libasound2`, and for X11 also
`libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1
libxcb-render-util0 libxcb-shape0 libxcb-xkb1`. The AppImage has no udev rule:
use the **Allow access** button in the app once.

### From source

Needs Python ≥ 3.11, PySide6 and pyalsa from your distribution
(`python-pyalsa` on Arch, `python3-pyalsa` on Debian/Ubuntu, `python3-alsa` on
Fedora). Then:

```sh
python -m linuxblaster_control
```

Without pyalsa the app still works, but the mixer controls and Direct Mode are
unavailable.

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

## No sound after boot until replugging

If the G6 only plays sound after you unplug it and plug it back in, it most
likely started in its **USB 1.1 fallback mode**: when no audio driver talks to
it within about 3.5 seconds after the PC starts, it drops off the bus and comes
back as a simpler USB 1.1 device with another serial number. PipeWire treats
that as a new device at a very low volume. This happens when the driver loads
late, e.g. while the boot waits for a disk-encryption password. The app shows a
message when it sees this mode.

The fix is to load the driver (`snd-usb-audio`) from the initramfs, so it is
there within the first seconds. It changes your boot files, so the packages
don't do it for you. Details: [docs/evidence/coldboot-2026-11-27.md](docs/evidence/coldboot-2026-11-27.md).

**mkinitcpio** (Arch, CachyOS, EndeavourOS, Manjaro) — tested:

```sh
echo 'MODULES+=(snd_usb_audio)' | sudo tee /etc/mkinitcpio.conf.d/20-sound-blaster-g6.conf
sudo mkinitcpio -P        # CachyOS with Limine: sudo limine-mkinitcpio
```

Undo: `sudo rm /etc/mkinitcpio.conf.d/20-sound-blaster-g6.conf`, then rebuild the same way.

**dracut** (Fedora, openSUSE) — not tested yet:

```sh
echo 'force_drivers+=" snd-usb-audio "' | sudo tee /etc/dracut.conf.d/20-sound-blaster-g6.conf
sudo dracut --force
```

Undo: remove the file, `sudo dracut --force`.

**initramfs-tools** (Debian, Ubuntu, Linux Mint) — not tested yet:

```sh
echo snd-usb-audio | sudo tee -a /etc/initramfs-tools/modules
sudo update-initramfs -u
```

Undo: delete the `snd-usb-audio` line from `/etc/initramfs-tools/modules`, `sudo update-initramfs -u`.

Then reboot without replugging. If there is sound and the app shows no USB 1.1
message, it worked.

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
