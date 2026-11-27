# Linuxblaster Control (PySide6) — Design

Date: 2026-11-27
Status: approved in brainstorming, awaiting spec review

## 1. Goal

A native Linux GUI app, written in Python with PySide6 (Qt 6), to control the
Creative Sound BlasterX G6 USB DAC/amp, with full AutoEq integration.

It has the same features as the Rust/egui app in `reference/`, but it is a
**fresh implementation**, not a port of that code.

### 1.1 The reference is untrusted

The code in `reference/linuxblaster_control-master/` has not been audited.

- We do not copy or transliterate its code.
- We use it only as a hint: which features exist, roughly where to look.
- We never run its code, scripts, build files or helpers.
- Every protocol fact we rely on must be verified independently (section 4).
- Its `.pcapng` captures count as untrusted evidence. They are read with our
  own parser and cross-checked against the live device.

### 1.2 Readability

The code must be easy to read:

- small files with one job each
- plain, descriptive names
- short functions
- comments that explain *why*, not *what*
- no clever tricks, metaprogramming or magic

## 2. Scope

Full feature parity with the reference, in version 1:

| Area | Features |
|---|---|
| State | Read the full device state on connect and on output change |
| SBX | Master toggle; Surround, Dialog+, Smart Volume (incl. Night/Loud mode), Crystalizer, Bass (toggle + level each) |
| Equalizer | Toggle, preamp, 10 bands, curve plot, AutoEq profiles |
| Playback | Output select (Headphones/Speakers), DAC filter |
| Recording | Mic boost, Voice Clarity (noise reduction, echo cancellation, smart volume), Mic EQ (presets + 8 bands) |
| Decoder | Normal, Full, Night |
| Mixer (ALSA) | Playback, monitoring and recording levels/mutes, recording source |
| Lighting | On/off, static color |
| Scout Mode | Toggle |
| Profiles | Save/load, `--apply-last`, `--apply-profile` |
| Tray | Show/hide, lighting toggle, quit |
| Access | In-app "Allow access" that installs the udev rule |
| Packaging | Arch PKGBUILD, .deb, .rpm, AppImage, Nix flake |
| Cold boot | Rewritten optional helper (section 9.2) |

A feature only ships as a normal control once it is **verified** (section 4).
Unverified features are marked experimental or left out.

Out of scope: Direct Mode, speaker channel configuration (stereo/5.1/7.1),
lighting effects other than a static color, audio format settings (those
belong to PipeWire).

## 3. Architecture

```
linuxblaster_control/            run with: python -m linuxblaster_control
├── protocol/        pure Python: no Qt, no I/O
│   ├── frames.py      build and parse 65-byte HID reports
│   ├── features.py    feature table: id, address, value kind, range, encode/decode
│   └── rules.py       dependencies, write order, profile diff (pure functions)
├── device/
│   ├── hidraw.py      find the G6 via /sys/class/hidraw, open, read, write
│   ├── worker.py      QThread that owns the device: queue, coalescing, select()
│   └── state.py       cached device state, emits change signals
├── mixer/
│   └── alsa.py        USB Audio Class mixer controls on ALSA card "G6"
├── autoeq/
│   ├── db.py          load bundled + cached DB, fuzzy search
│   └── build.py       AutoEq results -> autoeq_db.json.gz
├── profiles.py        load/save reference-compatible JSON, strict validation
├── ui/                PySide6 windows, panes, EQ plot, AutoEq dialog, tray, access setup
├── cli.py             command-line flags
└── tools/
    ├── probe.py           read-only device probe (also a state dump)
    └── verify_feature.py  manual read -> write -> read back -> restore test
packaging/             udev rule, .desktop, icon, cold-boot helper, package builds
tests/                 pytest unit tests, fake device, capture fixtures
docs/protocol.md       our own protocol reference, every fact with its evidence
```

Rules:

- `protocol/` does no I/O, so all encoding logic is testable without hardware.
- Only `device/worker.py` touches the device file descriptor.
- The UI never blocks on the device. It sends commands such as
  `set(feature, value)` and receives `state_changed(feature, value)`. It never
  sees raw bytes.
- A feature enters `protocol/features.py` only after it is documented as
  verified in `docs/protocol.md`.

### 3.1 Dependencies

| Need | Choice |
|---|---|
| GUI and tray | PySide6 (`QSystemTrayIcon` uses StatusNotifier on KDE) |
| HID | none: stdlib `os`, `select`, sysfs |
| ALSA mixer | `pyalsaaudio`. If it cannot set enum controls (recording source), a small `ctypes` wrapper over `libasound` replaces it. Decided during planning by testing. |
| EQ plot | `QPainter` (no plotting library) |
| Fuzzy search | own implementation, about 30 lines |
| Tests | `pytest`, `pytest-qt` |

## 4. Protocol verification

This replaces trusting the reference.

### 4.1 Capture parser

A small script of our own reads `.pcapng` files (a simple block format) and
prints the HID reports as hex with their direction. It only reads files. It
lives outside `reference/` and takes capture paths as arguments.

### 4.2 Read-only probing

`tools/probe.py` sends only query commands (ping, identify, firmware, status
reads). Used to confirm:

- frame layout (start byte, command, length, payload)
- response format
- how each feature value is encoded

### 4.3 Write tests

`tools/verify_feature.py <feature>` checks one feature at a time:

1. read the current value
2. write a new value
3. read back and check it changed as expected
4. restore the original value

It changes device state, so it runs only when the user starts it.

### 4.4 `docs/protocol.md` entries

Each feature has:

| Field | Example |
|---|---|
| What | Bass level, DSP family and feature id |
| Encoding | float32 LE, 0.0–1.0 |
| Evidence | live read ✓, capture `set_sbx_on` ✓, write test ✓ |
| Status | verified / experimental / unknown |

### 4.5 Rules

- Only verified features become normal controls.
- Behaviour rules (write order, "X needs Y on") are added only when a test
  shows they are needed.
- Never send a USB reset from the app.
- Never send commands we have not identified. Commands that are only partly
  decoded (such as a bulk dump) are used only if a read-only test proves them
  harmless.

## 5. Device communication

### 5.1 Connecting

1. Search `/sys/class/hidraw/*/device/uevent` for vendor `041e`, product
   `3256`, interface 4.
2. Open the matching `/dev/hidrawN` read/write.
3. Report one of these states to the UI:
   - **Not found**: no G6 plugged in.
   - **No permission**: the udev rule is missing. Offer access setup.
   - **Not answering**: present but silent. Retry a few times by closing and
     reopening the node.
   - **Connected**
4. While not connected, check again every 2 seconds.

### 5.2 Worker thread

- One background thread owns the device. Everything else sends it requests.
- Requests go on a queue ("set Bass to 40", "read everything", "apply profile").
- Coalescing: if several requests for the same feature are waiting, only the
  newest is sent. This keeps slider drags from flooding the device.
- After each write, the worker reads the value back and reports the value the
  device actually has.
- When idle, the worker waits with `select()` on the device for messages the
  G6 sends by itself (hardware buttons, output switch). No polling.

### 5.3 Flow of one change

```
slider moved -> UI sends set(Bass, 40) -> worker writes -> worker reads back
             -> state updated -> signal -> slider shows confirmed value
```

If the read-back differs from what was asked, the UI shows the device value.
The device is always the truth.

### 5.4 Output change

The G6 keeps separate settings per output. When the output changes (from the
app or the device), the worker re-reads all features.

### 5.5 ALSA mixer

Handled by the same worker through a separate code path. Re-read every second
while the window is visible, because the volume knob or other apps can change
it.

## 6. AutoEq

### 6.1 Source data

- AutoEq `results/INDEX.md` lists every headphone with link, tester and rig.
- Each headphone has `<name> FixedBandEQ.txt` with a preamp and 10 bands
  (31 Hz – 16 kHz).
- During planning we check the actual file contents (frequencies and Q) to
  confirm they match the G6 bands.

### 6.2 Bundled database

`autoeq/build.py` runs at package time against a local AutoEq checkout and
writes `autoeq_db.json.gz` with, per entry: name, variant, tester, rig,
preamp, 10 gains. Shipped with the app, so AutoEq works offline.

### 6.3 Update

The "Update database" button:

1. downloads only `INDEX.md` over HTTPS
2. shows new headphones in search right away
3. when a headphone that is not bundled is picked, downloads its
   `FixedBandEQ.txt` once and caches it in `~/.cache/linuxblaster/autoeq/`

No git, no full repository download.

### 6.4 Safe handling of downloads

- Parsed as plain text only.
- Every number is validated and range-checked; otherwise the file is rejected.
- Cache file names are a hash of the URL, never a path built from downloaded
  data.
- Only URLs under `https://raw.githubusercontent.com/jaakkopasanen/AutoEq/`
  are fetched.

### 6.5 Dialog

- Search box with fuzzy matching ("hd600" finds "Sennheiser HD 600").
- Results grouped by headphone, tester/rig variants underneath.
- Curve preview before applying.
- **Import file…** for a user's own `FixedBandEQ.txt`.

### 6.6 Applying

1. Turn EQ on.
2. Write the preamp, then the 10 bands.
3. Read everything back.
4. Clamp values outside the verified device range and show which ones were
   clamped.

## 7. User interface

Same layout as the reference:

```
+--------------+-------------------------------+
| SBX  [on][>] | SBX Features  | AutoEq...     |
| Scout[  ][>] | Surround ==o  | Pre  -3.3 =o= |
| Playback  [>]| Dialog+  =o   | 31Hz  3.5 ==o |
| Recording [>]| ...           | ...           |
| Decoder   [>]| [EQ curve plot]               |
| Mixer     [>]|                               |
| Lighting  [>]|                               |
+--------------+-------------------------------+
[Reset All]  status   [Save Profile][Load Profile]
```

- Left nav: SBX and Scout Mode with quick toggles, then Playback, Recording,
  Decoder, Mixer, Lighting.
- Right side: one pane at a time (`QStackedWidget`).
- Bottom bar: Reset All, Save/Load Profile, status line (connection state and
  active output).
- System Qt theme.
- A control is disabled until the device has confirmed its value. A value that
  could not be read shows "—", never a guess.

### 7.1 EQ plot

`QPainter`: log frequency axis, ±dB grid, curve from 10 peaking filters. The Q
comes from the AutoEq data. The plot is labelled as an approximation.

## 8. Profiles, tray, CLI, access

### 8.1 Profiles

- Same JSON format and folder as the reference:
  `~/.local/share/linuxblaster/profiles/`, plus `~/.local/share/linuxblaster/last_profile`.
- The schema is written down from a real profile file, not from the
  reference's code.
- Strict loading: unknown feature names are skipped with a warning; wrong
  types reject the file.
- A profile applies to the active output.
- On startup with a profile flag, only values that differ from the device are
  written.
- The two apps should not run at the same time.

### 8.2 Tray

- `QSystemTrayIcon` with menu: Show/Hide, Lighting on/off, Quit.
- Left click toggles the window.
- Closing the window hides it to the tray if a tray exists; otherwise it
  quits.

### 8.3 Command line

| Flag | Effect |
|---|---|
| `--apply-last` | Apply the last loaded/saved profile once the G6 connects |
| `--apply-profile <file>` | Apply the given profile once the G6 connects |
| `--tray`, `--minimized` | Start hidden in the tray |
| `--minimize-to-tray` | Minimizing also hides to the tray (X11 only) |
| `--no-tray` | No tray icon; closing quits |
| `--debug` | Debug logging, including hex frames |

`LINUXBLASTER_LOG=debug` does the same as `--debug`.

### 8.4 Access setup

When the hidraw node cannot be opened:

- The UI explains the problem and offers **Allow access**.
- That runs `pkexec` with a fixed argument list (no shell) to install our own
  rule file to `/etc/udev/rules.d/70-linuxblaster-control.rules` (same path as
  the reference, so the two never both exist), then reloads udev and triggers
  hidraw only.
- The rule is one line:

```
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="041e", ATTRS{idProduct}=="3256", TAG+="uaccess"
```

## 9. Packaging and cold boot

### 9.1 Packages

- `pyproject.toml` as the base (`pipx install .` or `python -m linuxblaster_control`).
- Arch PKGBUILD first, then .deb and .rpm (depending on distro PySide6 and
  pyalsaaudio), AppImage (bundles Python and PySide6, about 150 MB), Nix flake
  with a module for the udev rule.
- Every package installs the app, `.desktop` file, icon, udev rule and bundled
  AutoEq DB.

### 9.2 Cold-boot helper

Rewritten from scratch and reviewed on its own.

1. First confirm the problem exists here: cold-boot a few times and log
   whether the G6 answers a ping and whether audio enumerates cleanly.
2. Only if it does, build the smallest fix: a root script started by udev,
   matching `041e:3256` only, doing one reset before PipeWire opens the device.
3. Its own install and uninstall scripts, plus a README on verifying and
   removing it.
4. Separate opt-in install, never part of the normal packages.

## 10. Error handling

- Device errors never crash the app. They change the connection state shown
  in the status line.
- A failed write shows a short message (for example "Bass: device didn't
  confirm the change"), and the control returns to the device value.
- Unplugging greys out the controls. Replugging brings them back.
- Logging via Python `logging`.

## 11. Testing

- **Unit tests (pytest), no hardware needed:**
  - frame build/parse and per-feature encode/decode, against byte sequences
    verified on the live device or in captures
  - profile load/save, including malformed files
  - AutoEq parser and fuzzy search
  - profile diff and write-order rules
- **Fake device:** a simulated G6 that answers with recorded real responses.
  Used to test the worker (coalescing, reconnect, unsolicited messages) and the
  UI with `pytest-qt`.
- **Hardware checklist:** `tools/verify_feature.py` run over every verified
  feature on the real G6 (read -> write -> read back -> restore).
