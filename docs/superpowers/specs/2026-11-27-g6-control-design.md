# Linuxblaster Control (PySide6) — Design

Date: 2026-11-27
Status: approved in brainstorming, revised after agent review, awaiting user review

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
- Anything learned by reading the reference (register addresses, value
  ranges, device behaviour) is a **claim to test**, not a fact.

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
| SBX | Master toggle; Surround (+ Surround Distance), Dialog+, Smart Volume (incl. Night/Loud mode), Crystalizer, Bass (toggle + level each) |
| Equalizer | Toggle, preamp, 10 bands, curve plot, AutoEq profiles |
| Playback | Output select (Headphones/Speakers), DAC filter |
| Recording | Mic recording volume and monitoring (ALSA), mic boost, Voice Clarity (noise reduction + level, echo cancellation, smart volume), Mic EQ (enable, presets, 8 bands) |
| Decoder | Normal, Full, Night |
| Mixer (ALSA) | Playback, monitoring and recording levels/mutes, recording source |
| Lighting | On/off, static color |
| Scout Mode | Toggle |
| Reset All | Reset effect settings to defaults (section 4.7) |
| Profiles | Save/load, `--apply-last`, `--apply-profile` |
| Tray | Show/hide, lighting toggle, quit |
| Access | In-app "Allow access" for installs without a packaged udev rule |
| Packaging | pyproject + Arch PKGBUILD first; then .deb, .rpm, AppImage, Nix flake |
| Cold boot | Reproduced and solved: driver in the initramfs (README, opt-in) + in-app warning (section 9.2) |

A feature only ships as a normal control once it is **verified** (section 4).
Unverified features are marked experimental or left out.

Out of scope: Direct Mode, speaker channel configuration (stereo/5.1/7.1),
lighting effects other than a static color, audio format settings (those
belong to PipeWire).

## 3. Architecture

```
linuxblaster_control/            run with: python -m linuxblaster_control
├── protocol/        pure Python: no Qt, no I/O
│   ├── frames.py      build and parse HID reports
│   ├── features.py    feature table: id, address, value kind, range, encode/decode
│   └── rules.py       dependencies, write order, profile diff (pure functions)
├── device/
│   ├── hidraw.py      find the G6 via /sys/class/hidraw, open, read, write
│   ├── worker.py      QThread that owns the device and the ALSA mixer
│   └── state.py       cached device state, emits change signals
├── mixer/
│   └── alsa.py        USB Audio Class mixer controls (python-pyalsa)
├── autoeq/
│   ├── db.py          load bundled + cached DB, fuzzy search
│   ├── fetch.py       safe downloads of INDEX.md and FixedBandEQ files
│   └── build.py       AutoEq results -> autoeq_db.json.gz
├── profiles.py        load/save reference-compatible JSON, strict validation
├── ui/                PySide6 windows, panes, EQ plot, AutoEq dialog, tray, access setup
├── app.py             single instance, startup, CLI flags
└── tools/
    ├── probe.py           read-only device probe (also a state dump)
    ├── read_captures.py   our own .pcapng reader
    └── verify_feature.py  manual read -> write -> read back -> restore test
packaging/             udev rule, .desktop, icon, PKGBUILD, other package builds
tests/                 pytest unit tests, fake device, fixtures
docs/protocol.md       our own protocol reference, every fact with its evidence
docs/profile-format.md the profile JSON format
```

Rules:

- `protocol/` does no I/O, so all encoding logic is testable without hardware.
- Only `device/worker.py` touches the hidraw file descriptor and the ALSA
  mixer handle.
- The UI never blocks on the device. It sends commands such as
  `set(feature, value)` and receives `state_changed(feature, value)`. It never
  sees raw bytes.
- A feature enters `protocol/features.py` only after it is documented as
  verified in `docs/protocol.md`.

### 3.1 Dependencies

| Need | Choice |
|---|---|
| GUI, tray, networking, single instance | PySide6 (`QSystemTrayIcon`, `QNetworkAccessManager`, `QLockFile`, `QLocalServer`) |
| HID | none: stdlib `os`, `select`, sysfs |
| ALSA mixer | `python-pyalsa` (official alsa-project binding, in Arch `extra`; supports enum controls and poll descriptors) |
| EQ plot | `QPainter` (no plotting library) |
| Fuzzy search | own implementation, about 30 lines |
| Tests | `pytest`, `pytest-qt` |

Minimum versions: Python 3.11, PySide6 6.5.

## 4. Protocol verification

This replaces trusting the reference.

### 4.1 Capture reader

`tools/read_captures.py` reads `.pcapng` files (a simple block format) and
prints the HID reports as hex with their direction. It only reads files and
takes capture paths as arguments.

### 4.2 Read-only probing

`tools/probe.py` sends only query commands (ping, identify, firmware, status
reads). Used to confirm:

- frame layout (start byte, command, length, payload)
- report sizes (expected: writes are 65 bytes = report ID 0 + 64; reads are
  64 bytes)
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
| Range and step | 0–100 %, step 1 |
| Evidence | live read ✓, capture `set_sbx_on` ✓, write test ✓ |
| Status | verified / capture-derived / experimental / unknown |

`capture-derived` means seen in captures but not checkable by reading the
device (for example Mic EQ preset values).

### 4.5 Rules

- Only verified features become normal controls.
- Behaviour rules (write order, "X needs Y on") are added only when a test
  shows they are needed.
- Never send a USB reset from the app.
- Never send commands we have not identified. Commands that are only partly
  decoded (such as a bulk dump) are used only if a read-only test proves them
  harmless.

### 4.6 Claims to test

Hints from reading the reference. Each one is tested and its result recorded
in `docs/protocol.md` before code depends on it.

| # | Claim |
|---|---|
| 1 | Settings are kept separately per output (Headphones / Speakers). |
| 2 | Turning SBX off remembers which effects were on. |
| 3 | Turning SBX on with no effect remembered turns Surround on. |
| 4 | Writing an effect toggle while SBX is off turns SBX on. |
| 5 | Scout Mode and SBX exclude each other. |
| 6 | Bit 0 of the global-profile bitmask follows the EQ state. |
| 7 | Voice Clarity and Noise Reduction are the same register. |
| 8 | Mic boost accepts only 0 / 10 / 20 / 30 dB. |
| 9 | Lighting color bytes are ordered A, B, G, R. |
| 10 | The recording source starts on Line In after power-up. |
| 11 | EQ preamp range is ±6 dB in 0.5 dB steps; band range and step to be measured. |
| 12 | Surround Distance range is 10–300, step 0.5. |
| 13 | Noise Reduction level device scale is 0–0.5. |
| 14 | Multi-feature status frames (length 2 + 6n) arrive during output switches. |
| 15 | Global-profile frames can arrive before the ACK of a write. |
| 16 | ACK status bytes 0x80 / 0x81 / 0x83 mean "rejected". |

### 4.7 Reset All

Reset All writes default values to the effect settings (SBX effects, EQ,
recording effects, decoder, Scout Mode). It does **not** touch the output,
lighting, Surround Distance or the ALSA mixer.

The exact defaults and the write order come from tests (claims 2–5), not from
the reference.

## 5. Device communication

### 5.1 Finding and opening the device

1. Look through `/sys/class/hidraw/*/device/uevent` for
   `HID_ID=0003:0000041E:00003256`.
2. The G6 has two hidraw nodes (interfaces 3 and 4). Pick the one whose
   `HID_PHYS` ends in `/input4`. (The interface number is not a uevent field.)
3. Open the matching `/dev/hidrawN` read/write.
4. Report one of these states to the UI:
   - **Not found**: no G6 plugged in.
   - **No permission, rule missing**: offer access setup (section 8.4).
   - **No permission, rule present**: explain instead of asking for a
     password again. Likely causes: the session isn't the active local one
     (SSH, switched user), or the G6 needs a replug.
   - **Not answering**: present but silent. Retry a few times by closing and
     reopening the node.
   - **Connected**
5. While not connected, check again every 2 seconds.

### 5.2 Worker thread

- One background thread owns the device. Everything else sends it requests.
- Requests go on a queue ("set Bass to 40", "read everything", "apply
  profile").
- **Waking up:** the worker waits with `select()` on three things: the hidraw
  fd, the ALSA mixer poll descriptors, and a wake-up pipe. Putting a request
  on the queue also writes one byte to the pipe, so the worker wakes at once.
- **Coalescing:** if several requests for the same feature are waiting, only
  the newest is sent. This keeps slider drags from flooding the device.
- **Matching replies:** a reply belongs to a request when its command, family
  and feature id match. Any frame that doesn't match a pending request is
  handled as an unsolicited update (hardware buttons, output switch, side
  effects of a write).
- **Timeouts:** a request with no matching reply within 500 ms counts as
  failed (exact value tuned during verification).
- **Rejected writes:** a "rejected" ACK (claim 16) counts as failed.
- **Errors:** `ENODEV` or `EIO` from the fd closes it and goes back to "not
  found", which starts the reconnect loop.
- After each write, the worker reads the value back and reports the value the
  device actually has.

### 5.3 Flow of one change

```
slider moved -> UI sends set(Bass, 40) -> worker writes -> worker reads back
             -> state updated -> signal -> slider shows confirmed value
```

If the read-back differs from what was asked, the UI shows the device value.
The device is always the truth.

### 5.4 Output change

When the output changes (from the app or the device), the worker re-reads all
features (claim 1).

### 5.5 ALSA mixer

- Find the card by matching `/proc/asound/cardN/usbid` to `041e:3256`, not by
  a hard-coded name.
- Controls are modelled as (element, direction). Line In, External Mic and
  S/PDIF In each exist on both the playback (monitoring) and capture sides.
- No polling: the worker waits on the mixer's poll descriptors and re-reads a
  control when ALSA reports a change (volume knob, pavucontrol, ...).

### 5.6 Single instance

hidraw delivers every input report to every open fd, so two running copies
would consume each other's replies.

- `QLockFile` in `$XDG_RUNTIME_DIR/linuxblaster.lock` ensures only one copy
  runs.
- A second launch connects through `QLocalServer` and asks the first copy to
  show its window, then exits.

## 6. AutoEq

### 6.1 Source data

- AutoEq `results/INDEX.md` lists every headphone with a link, tester and rig.
  Links are relative, for example
  `./crinacle/711%20in-ear/<name>`.
- Each headphone has `<name> FixedBandEQ.txt`:

  ```
  Preamp: -7.5 dB
  Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
  ...
  Filter 10: ON PK Fc 16000 Hz Gain ... dB Q 1.41
  ```

  10 peaking filters, 0.1 dB resolution, Q 1.41 for every band. The parser
  checks each of these and rejects files that differ.
- During planning we check that the 10 frequencies match the G6 bands.

### 6.2 Bundled database

`autoeq/build.py` runs at package time against a local AutoEq checkout and
writes `autoeq_db.json.gz` with, per entry: name, variant, tester, rig,
preamp, 10 gains. Shipped with the app, so AutoEq works offline.

### 6.3 Update

The "Update database" button:

1. downloads only `INDEX.md`
2. shows new headphones in search right away
3. when a headphone that isn't bundled is picked, downloads its
   `FixedBandEQ.txt` once and caches it in `~/.cache/linuxblaster/autoeq/`

No git, no full repository download.

### 6.4 Safe downloads

`INDEX.md` is downloaded data, so every URL built from it is untrusted.

- Downloads use `QNetworkAccessManager` (asynchronous, so the UI doesn't
  freeze) with **redirects disabled** and a 15 s transfer timeout.
- Base URL is pinned:
  `https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results/`
- Building a FixedBandEQ URL from an INDEX.md link:
  1. URL-decode the link path.
  2. Reject it if it contains `..`, a backslash, an encoded slash (`%2f`), or
     starts with `/`.
  3. URL-encode each path segment again and join to the base URL.
  4. Check that the final URL still starts with the base URL.
- Size limits: `INDEX.md` at most 5 MB, a FixedBandEQ file at most 16 KB.
  Downloads that grow past the limit are aborted.
- Parsed as plain text only. Every number is validated and range-checked;
  otherwise the file is rejected.
- Cache file names are a hash of the URL, never a path built from downloaded
  data.

### 6.5 Dialog

- Search box with fuzzy matching ("hd600" finds "Sennheiser HD 600").
- Results grouped by headphone, tester/rig variants underneath.
- Curve preview before applying.
- **Import file…** for a user's own `FixedBandEQ.txt` (same parser and
  checks).

### 6.6 Applying

AutoEq preamps are often below what the device accepts (for example HD 600:
-7.5 dB).

1. If the preamp is below the device minimum, set the preamp to the minimum
   and subtract the remainder from **all** bands. This keeps the same overall
   headroom, so nothing clips.
2. Round every value to the device step (claim 11).
3. Clamp bands to the device range. Show which values were rounded or
   clamped.
4. Write order: preamp, then the 10 bands, then turn EQ on **last**, so the
   old curve isn't heard while the new one is being written.
5. Read everything back.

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
- While the user drags a slider, confirmed values from the device don't move
  it. The latest confirmed value is applied when the slider is released.

### 7.1 EQ plot

`QPainter`: log frequency axis, ±dB grid, curve from 10 peaking filters with
Q 1.41. Labelled as an approximation of the device.

## 8. Profiles, tray, CLI, access

### 8.1 Profiles

Location, same as the reference:
`~/.local/share/linuxblaster/profiles/` and
`~/.local/share/linuxblaster/last_profile`.

No real profile file exists here, so the format is written down in
`docs/profile-format.md`, using the reference's code as a hint. Expected shape:

```json
{"features": [{"id": "BassLevel", "value": 40.0}, {"id": "Decoder", "value": null}]}
```

- `id` is a feature name; `value` is a number in **UI scale** (for example
  percent, not the device's 0–1), or `null` when it couldn't be read.
- Some features use special UI-scale encodings (decoder index, noise-reduction
  level, packed color). Each one is listed in `docs/profile-format.md`.
- Mixer levels and recording source are included. Output and the speaker
  switch are not.

Rules:

- Loading: unknown ids are skipped with a warning; wrong types reject the
  file; every value is range-checked before it is written to the device.
- Saving: only ids the reference also knows, so the reference can still load
  our files (it rejects a whole file on one unknown id).
- Tests use hand-made fixtures in both directions (load and save).
- A profile applies to the active output.
- On startup with a profile flag, only values that differ from the device are
  written.

### 8.2 Tray

- `QSystemTrayIcon` with menu: Show/Hide, Lighting on/off, Quit.
- Left click toggles the window.
- Closing the window hides it to the tray if a tray exists; otherwise it
  quits.
- At autostart the tray may not be ready yet. With `--tray`, retry
  `isSystemTrayAvailable()` for up to 10 s, then show the window instead.

### 8.3 Command line and logging

| Flag | Effect |
|---|---|
| `--apply-last` | Apply the last loaded/saved profile once the G6 connects |
| `--apply-profile <file>` | Apply the given profile once the G6 connects |
| `--tray`, `--minimized` | Start hidden in the tray |
| `--minimize-to-tray` | Minimizing also hides to the tray (X11 only) |
| `--no-tray` | No tray icon; closing quits |
| `--debug` | Debug logging, including hex frames |

`LINUXBLASTER_LOG=debug` does the same as `--debug`. The device serial number
is masked in all logs.

### 8.4 Access setup

Packages install the udev rule to `/usr/lib/udev/rules.d/`. The in-app
**Allow access** button is only offered when no rule is installed (AppImage,
pipx).

The rule is one line and grants access to the logged-in local user only:

```
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="041e", ATTRS{idProduct}=="3256", TAG+="uaccess"
```

It matches both G6 hidraw nodes. That is accepted: both belong to the same
device.

What the button does:

- One `pkexec /bin/sh -c <script>` call. The script is a constant in the app:
  nothing in it comes from the user, the environment or a file.
- The script:
  1. writes the rule text (embedded in the script) to a temp file inside
     `/etc/udev/rules.d/`, then `mv`s it to
     `/etc/udev/rules.d/70-linuxblaster-control.rules`
  2. runs `/usr/bin/udevadm control --reload`
  3. runs `udevadm trigger --action=change` on the G6's hidraw devices only
     (found by `HID_ID` in sysfs), not the whole hidraw subsystem
  4. runs `udevadm settle`
- No temp file in `/tmp`, so no other user can swap the file.
- pkexec exit codes 126 (cancelled) and 127 (not authorized) get their own
  message.
- Same path as the reference's rule, so the two never both exist. Note: this
  replaces the reference's broader `MODE="0666"` rule with `uaccess` only.

## 9. Packaging and cold boot

### 9.1 Packages

Built in this order:

1. `pyproject.toml` (`pipx install .` or `python -m linuxblaster_control`)
2. Arch PKGBUILD (depends on `pyside6`, `python-pyalsa`)
3. .deb and .rpm (distro PySide6 and pyalsa packages)
4. AppImage (bundles Python and PySide6, about 150 MB)
5. Nix flake with a module for the udev rule

Every package installs the app, `.desktop` file, icon, udev rule and bundled
AutoEq DB.

### 9.2 Cold boot (result, 2026-11-27)

Reproduced on the user's PC: after every boot there was no sound until the G6
was replugged. Cause (docs/evidence/coldboot-2026-11-27.md): the G6 falls back
to a USB 1.1 mode (full speed, other serial) when no audio driver talks to it
within ~3.5 s; `snd-usb-audio` loaded only after the disk-encryption prompt.
PipeWire then sees a "new" device at −64 dB.

- **Fix:** load `snd-usb-audio` from the initramfs. Documented in the README
  for mkinitcpio (tested), dracut and initramfs-tools; opt-in, never installed
  by the packages.
- **In the app:** a message when the G6 is in the fallback mode
  (`device/usb_mode.py`, `ui/usb_warning.py`).
- **Rejected:** re-enumerating via sysfs `authorized` (made it worse: stalls,
  PipeWire hung). No udev helper, no USB reset, no blacklist.

## 10. Error handling

- Device errors never crash the app. They change the connection state shown
  in the status line.
- A failed write (timeout or rejected) shows a short message (for example
  "Bass: device didn't confirm the change"), and the control returns to the
  device value.
- Unplugging greys out the controls. Replugging brings them back.
- Logging via Python `logging`.

## 11. Testing

- **Unit tests (pytest), no hardware needed:**
  - frame build/parse and per-feature encode/decode, against byte sequences
    verified on the live device or in captures
  - reply matching, including multi-feature frames and out-of-order frames
  - profile load/save with fixtures, including malformed files
  - AutoEq parser, URL building (path-traversal cases), fuzzy search, and
    preamp redistribution
  - profile diff and write-order rules
- **Fake device:** a simulated G6 that answers with recorded real responses.
  Used to test the worker (coalescing, timeouts, reconnect, unsolicited
  messages) and the UI with `pytest-qt`.
- **Hardware checklist:** `tools/verify_feature.py` run over every verified
  feature on the real G6 (read -> write -> read back -> restore).
