# G6 HID protocol (our own reference)

Status values: verified / capture-derived / experimental / unknown.
Evidence: live read, capture name + packet index, write test.
All facts below were derived from raw captures with our own tools, without using the reference's documentation.

- **verified**: checked on our own device (sysfs). Only the transport facts are at this level.
- **capture-derived**: seen directly and consistently in the captures. We are confident in the bytes; the meaning comes from capture names and on/off comparisons.
- **experimental**: a plausible reading of the bytes that has weak or indirect support (one capture, guesses from neighbouring IDs, value ranges).
- **unknown**: bytes seen, meaning not understood.

Evidence is written as `capture-name #index`. The index is the packet index printed by
`python -m linuxblaster_control.tools.read_captures`. Decoded text for every capture is in
`docs/evidence/captures/<capture-name>.txt`. Hex in this document is the 64-byte HID report
content, with the trailing zero padding left out.

## Captures and device addresses

The G6 (device descriptor `12 01 00 02 ef 02 01 40 1e 04 56 32 ...`, i.e. VID 041e PID 3256) is at:

| Bus:device | Captures |
|---|---|
| 3:9 | `sbc_startup-01`, `set_output_speakers`, `set_sbx_*`, `set_eq_*`, `set_filter_*`, `set_audioquality_*`, `set_crystalizer_on`, `set_crystalizer_off`, `set_crystalizer_off-customPacket-01`, `set_crystalizer_off-sbxComparison-01`, all `set_mic_*`, `set_noise_reduction_*`, `set_voice_clarity_*`, `set_recording_audio_quality_*` |
| 3:14 | `set_crystalizer_on-01..03`, `set_crystalizer_off-01..03` |
| 3:19 | `get_crystalizer_custom-01/02`, `usb_reset_custom-01` |

Each capture holds traffic for one device only. 32 captures include the device descriptor.
The other 10 contain **only URB submissions (S), no completions**:
`set_mic_boost_multiple-01`, `set_mic_monitoring_on/off-01`, `set_mic_monitoring_volume-multiple-01`,
`set_mic_recording_volume-multiple-01`, `set_recording_audio_quality_*` (2), `set_voice_clarity_*` (3).
Those 10 show host requests but no device replies and no descriptor. We count them as G6
traffic because they use the same bus:device (3:9) and the same `5a` frames on interface 4.

## Transport

| Fact | Status | Evidence |
|---|---|---|
| USB VID:PID 041e:3256 | verified | sysfs, 2026-11-27; also device descriptor in `sbc_startup-01 #1` |
| Control channel is HID interface 4 | verified | sysfs, 2026-11-27; config descriptor `sbc_startup-01 #5` (interface 4, class 03, HID report descriptor length 0x1d = 29) |
| hidraw node: the one whose `HID_PHYS` ends in `/input4` | verified | sysfs, 2026-11-27 |
| Report descriptor `06 00 ff 09 01 a1 01 19 01 29 40 15 00 26 ff 00 75 08 95 40 81 00 19 01 29 40 91 00 c0`: vendor page 0xFF00, one 64-byte input and one 64-byte output report, no report ID. On hidraw: write `0x00` + 64 bytes, read 64 bytes | verified | sysfs report_descriptor, 2026-11-27 |
| Interface 4 has only one endpoint, interrupt IN 0x85, wMaxPacketSize 64 (`07 05 85 03 40 00 02`). It has no interrupt OUT endpoint | capture-derived | `sbc_startup-01 #5` (end of config descriptor) |
| Host to device: HID SET_REPORT control transfer, setup `21 09 00 02 04 00 40 00` (class/interface, SET_REPORT, Output report ID 0, interface 4, 64 bytes). All 371 host frames in all captures use exactly this setup | capture-derived | e.g. `sbc_startup-01 #8`; checked across all files |
| Device to host: 64-byte reports on interrupt IN 0x85. All 380 such reports start with `5a` | capture-derived | e.g. `sbc_startup-01 #10`; checked across all files |
| Interface 3 is a second HID interface (consumer control, 0x83). Its 68-byte report descriptor has consumer usages e9/ea/e2 (volume up/down/mute) and vendor reports (15-byte in, 64-byte out, 64-byte feature). The official software does not use it in any capture | capture-derived | `usb_reset_custom-01 #16/#17` |
| The device is UAC2 (AudioControl interface protocol 0x20). Mic monitoring and recording volume go through standard UAC requests on interface 0, not through the HID protocol | capture-derived | `sbc_startup-01 #5`; `set_mic_monitoring_on-01 #3`; `set_mic_recording_volume-multiple-01 #3` |

## Live probe 2026-11-27 (verified)

Read-only probe of our own G6 with `tools/probe.py --all` (15 reviewed queries, allowlist sha256
`7734981758c1c6cf…`). Full output: `docs/evidence/probe-2026-11-27.txt`. Every query got exactly one
reply; nothing else arrived. No reply contains the device serial (`HID_UNIQ`).

Everything in this table is **verified** on our device, and overrides the lower status given for
the same item further down.

| Item | Result on our device |
|---|---|
| Frame layout `5a CMD LEN PAYLOAD`, zero-padded to 64 | Holds for every reply. `LEN` matches the payload length (e.g. `11` reply `LEN=08` = `01 00 96 07` + f32) |
| Reply uses the request's command byte | Holds for all 15 queries |
| hidraw write `0x00`+64 / read 64 | Works |
| `06 01 01` ping | Reply echoes the request: `5a 06 01 01` |
| `05`, `10`, `20`, `30` info | Replies identical to the captures (`05 04 1f`, `10 08 ef 67 74`, `20 04 97`, `30 04 30 01 10`) — so these are model/hardware info, not per-device data |
| `07 01 02` firmware string | `2.1.201208.1030` (NUL-terminated, `LEN=10`). **Older than the captures' `2.1.250903.1324`** |
| `15 01` range table | Byte-identical to `sbc_startup-01 #42` (96:0a ±6 step 0.5; 96:0b ±12 step 0.5; 96:17 300/10 step 0.5 — field order still a guess) |
| `11` read, reply `01 00 FAM ID f32` | 96:07 = 1.0, 96:09 = 0.0 (no value bytes = 0.0), 95:04 = 1.0 |
| `26 08 ff ff` status mask | `06` (captures: `05`) |
| `2c 01 01` output | `02` (captures: `04`; `set_output_speakers` writes `02`). **`02` = Speakers: verified** — user confirmed the G6 was on Speakers during the probe |
| `6c 01 01` DAC filter | `01` (same as captures) |
| `6c 01 02` filter list | Identical to the captures |
| `3c 02 01` | `04 01 00 02`, identical to the captures |

Device context: this G6 was never configured with the official software, so the values above are its own defaults; it has no LEDs that show effect state, so effect meanings can't be confirmed by looking.

Meanings (what the mask bits are, whether 96:07 is Crystalizer) are still
capture-derived; they become verified once compared with the device's visible state or a write test.

## Parameter dump 2026-11-27 (speakers, unconfigured device)

`tools/dump_params.py` read all 51 parameters the official software reads at startup
(`11` reads only). Full output: `docs/evidence/params-speakers-2026-11-27.txt`.

- **All 51 addresses answered**, no errors, no unsolicited notifications. Readability is
  **verified** for every one of them. Their meanings keep the status given further down.
- Device state at the time: output `02` (Speakers), DAC filter `01`, status mask `06`.

Comparison with the values in `sbc_startup-01` (#314–#891, first value seen per address):

| Result | Addresses | Explanation |
|---|---|---|
| same (39) | all others, incl. 95:0b/0c/0d = 400/1400/2000, 96:01 = 0.12, 96:08 = 0.5, 96:17 = 80, 96:19 = 0.5, 97:02 = 2 | device defaults that both devices share |
| different (7) | 95:14, 95:15, 95:17, 95:18, 95:19, 95:1a, 95:1b: ours 0, capture -3, -4, 2, 3, -3, 4, 5 | the capture values come right after the official software **wrote** these at startup (#490–#554, a mic-EQ-like preset `-3 -4 0 2 3 -3 4 5`; 95:16 = 0 in both). Our device was never written |
| different (5) | 96:03 (0 vs 0.5), 96:04 (0 vs 1), 96:05 (0 vs 0.5), 96:07 (1 vs 0), 96:09 (0 vs 1) | user settings on the capture author's device (SBX effects / EQ on there; on ours 96:07 = 1 and EQ off) |

## Write tests 2026-11-27

`tools/verify_feature.py` on our device (read → write → read back → restore). Evidence:
`docs/evidence/write-tests-2026-11-27.txt`, `write-tests-sbx-2026-11-27.txt`,
`write-tests-output-2026-11-27.txt`. Every write was acked with status `00`, every read-back
matched, every original value was restored.

| Target | Address | Values written | Read back | Status |
|---|---|---|---|---|
| Crystalizer switch | 96:07 | 0, 1 | ok | **verified** (write) |
| Crystalizer level (guess) | 96:08 | 0.25, 0.75 | ok | verified as writable; meaning experimental |
| EQ switch | 96:09 | 1, 0 | ok | **verified** (write) |
| EQ preamp (guess) | 96:0a | -3, 6, -6 | ok | verified writable over ±6; meaning experimental |
| EQ 62 Hz | 96:0c | 3, -3, 12, -12 | ok | verified writable over ±12 |
| 96:17 (bass crossover or surround distance) | 96:17 | 40, 10, 300 | ok | verified writable over 10–300; meaning unknown |
| Noise reduction switch | 95:04 | 0, 1 | ok | **verified** (write) |
| Noise reduction level | 95:05 | 0.19, 0.5, 1 | ok | verified writable over 0–1 |
| SBX master | `26 07` | on, off | ok (via mask bit 0) | **verified** (write); read via mask bit 0 verified (see below) |
| DAC filter | `6c 00` | 02, 04, 05, 01 | ok | **verified** (write) |
| Output | `2c 00` | 04, 02 | ok | **verified** (write); `04` = the headphone output (the only other listed output) |

## Status mask, Scout Mode and presets (verified 2026-11-27)

Evidence: the write-test files above, `button-watch-scout-2026-11-27.txt`,
`output-profile-investigation-2026-11-27.txt`, plus the user watching the device.

- **Status mask bits** (`26 08`, payload byte 3): **bit 0 = SBX master**, **bit 1 = Scout Mode**
  (a short press of the Scout button toggles it and the button's white LED ring follows),
  **bit 2 = noise reduction (95:04)**. Bit 0 does *not* follow the EQ switch.
- **Hardware buttons are reported unsolicited**: pressing Scout sends `26 08` with the new mask
  and `11` reports, with no request from the host.
- **SBX off** makes reads of the effect switches return 0 (96:07 read 0). **SBX on** brings the
  stored values back (96:07 read 1 again). The device remembers effect settings while SBX is off.
- **Writing an effect switch while SBX is off turns SBX on** (crystalizer write → mask `06`→`05`).
- **Scout and SBX exclude each other**: SBX on cleared the Scout bit; Scout on keeps SBX off.
- **Scout Mode is a preset.** While Scout is active, *reads* return the preset: EQ on (96:09 = 1),
  bands 96:0b–14 = +2, +3, +3, −2, −2, 0, +3, +4, +3, +2, 96:04 = 1, 96:05 = 0.9. Scout off →
  reads return the user values again. The `11` *notifications* after an output switch report the
  user values, not the preset.
- **Power-up quirk**: on first contact the mask had the Scout bit set, but the Scout LED was off and
  the preset was not active (reads showed user values). Toggling Scout with the button fixed it.
  The app should not assume the Scout bit alone means "preset active".
- **Direct Mode** (manual: hold Scout 2 s) blinked briefly and fell back to Scout on this device.
  Its mask bit is unknown. `39` stays excluded (open question 15).
- **Output switch**: the device sends `2c 01 VV`, then 8 batched `11` reports (8 values each,
  covering 95:00–2d, 96:01–1d, 96:70–72, 97:02), three `26 08` masks and `6e 01 00`.
  Both outputs reported identical values (unconfigured device), so "separate settings per output"
  is still unproven.
- Final state after testing (user's choice): Speakers, SBX off, Scout off, DAC filter `01`, no effects.

## SBX effects identified by ear (2026-11-27)

`tools/listen_test.py` switched each effect on and off (4 s or 8 s phases, 3 rounds) with the level
set high, while the user listened on speakers at their normal volume (~25 %). Addresses came from
the reference app (hints); the user's report decides. Every run restored all values and SBX master.
Evidence: `docs/evidence/listen-*-2026-11-27.txt`.

| Effect | Switch | Level | Test level | Heard | Status |
|---|---|---|---|---|---|
| Crystalizer (calibration) | 96:07 | 96:08 | 1.0 | clear 4 s pattern (brighter) | **verified** (switch was already verified; level 96:08 used, not judged separately) |
| Surround | 96:00 | 96:01 | 1.0 | wider / more spacious | **verified by ear** |
| Dialog+ | 96:02 | 96:03 | 1.0 | voices louder / clearer | **verified by ear** |
| Smart Volume | 96:04 | 96:05 | 1.0, also 8 s phases | no audible difference | **experimental**: writable; supported by the Scout preset using 96:04/05 |
| Bass | 96:18 | 96:19 | 0.6 unclear, 1.0 with 8 s phases audible | more bass at 1.0 | **verified by ear** |

Not tested yet: 96:06 (Smart Volume mode, hint), 96:17 (Surround Distance per the hint; writable
10–300), 97:02 (Decoder, hint; only affects Dolby input on Optical In), recording-side 95:xx
(needs a microphone).

Timing note: one write ack took longer than 0.5 s while audio was playing
(`listen-crystalizer-2026-11-27.txt`). The session timeout is now 2 s.

## Equalizer by ear (2026-11-27)

With Surround, Dialog+, Smart Volume and Crystalizer off, a "telephone" curve (preamp -6;
31/62 Hz -10, 125 -8, 250 -4, 500 +4, 1k/2k +10, 4k +4, 8k -8, 16k -10) was switched on and
off every 4 s. The user clearly heard the thin, nasal sound with EQ on. Evidence:
`docs/evidence/listen-eq-2026-11-27.txt`.

- **The EQ (96:09 switch, 96:0a preamp, 96:0b–14 bands) works on Line/Optical Out: verified by ear.**
- The band order is plausible (boosting 96:10/96:11 gave the mid-range "telephone" sound);
  individual band frequencies are still not checked one by one.
- With the ±4 dB "Metal" preset and Smart Volume, Surround, Dialog+ and Crystalizer at high levels,
  the user could not tell a clear difference: Smart Volume evens out loudness and masks EQ changes.

## ALSA mixer (2026-11-27)

The G6's USB-audio mixer (not HID), read and written with `python-pyalsa` through
`linuxblaster_control/mixer/`. Evidence: `docs/evidence/mixer-2026-11-27.txt`.

| Element | Playback (monitoring) | Capture (recording) |
|---|---|---|
| Speaker | volume -64..0 dB, switch | — |
| Line In / External Mic / S/PDIF In | volume -64..+9 dB, switch | volume -48..+9 dB, switch |
| What U Hear | — | volume -48..+9 dB, switch |

Choice controls (read through `alsahcontrol`; `alsamixer` has no item names):

| Control | Items | Start value | Write check |
|---|---|---|---|
| `PCM Capture Source` | Line In, External Mic, S/PDIF In, What U Hear | Line In (spec claim 10 **confirmed**) | Line In → External Mic → back: ok |
| `Speaker Clock Source` | DSP Clock, Stereo Direct | DSP Clock | → Stereo Direct for 5 s → back: ok |

- **`Stereo Direct` is Direct Mode** (**verified**): while it was set, the Scout LED blinked, which the
  manual describes as Direct Mode. So Direct Mode needs no HID `39` command (open question 15).
- Mic monitoring switch (External Mic playback): on → off → restored: ok.
- Not used: `PCM` and `Input Gain Control` (no dB, meaning unclear).
- **Leaving Direct Mode silences the output** (verified 2026-11-27): after `Stereo Direct` → `DSP Clock`,
  the Scout LED stopped blinking and every setting read normal (mixer, HID, PipeWire stream running),
  but the speakers on Line/Optical Out stayed silent. Selecting the output again over HID
  (`2c 00` Headphones → Speakers) brought the sound back
  (`docs/evidence/sound-recovery-2026-11-27.txt`). **The app must re-select the current output after
  switching Direct Mode off.** Whether switching it *on* needs the same is unknown.

## Claims from the spec (§4.6)

| # | Claim | Result | Evidence |
|---|---|---|---|
| 1 | Settings are kept per output | **not shown yet**: both outputs report identical values on this unconfigured device | output-profile-investigation |
| 2 | SBX off remembers which effects were on | **confirmed** | write-tests-sbx (96:07 → 0 → 1) |
| 3 | SBX on with nothing remembered turns Surround on | not tested (Surround address unknown) | — |
| 4 | Writing an effect toggle while SBX is off turns SBX on | **confirmed** | write-tests (crystalizer, mask 06→05) |
| 5 | Scout and SBX exclude each other | **confirmed** | write-tests, button-watch |
| 6 | Mask bit 0 follows EQ | **refuted**: bit 0 = SBX master | eq_switch test sent no `26` report; sbx test |
| 7 | Voice Clarity and Noise Reduction are one register | capture-derived only (both capture names write 95:04) | captures |
| 8 | Mic boost only 0/10/20/30 dB | not tested (no `3c` writes yet) | — |
| 9 | Lighting colour bytes A,B,G,R | not tested (`3a` not decoded) | — |
| 10 | Recording source starts on Line In | not tested (ALSA, Plan 3) | — |
| 11 | EQ preamp ±6, bands ±12, step 0.5 | **range confirmed** (endpoints accepted); step not tested | write-tests |
| 12 | 96:17 range 10–300 | **confirmed** (10 and 300 accepted); meaning unknown | write-tests |
| 13 | Noise reduction level scale 0–0.5 | **refuted**: 1.0 is accepted and read back | write-tests |
| 14 | Multi-value `11` frames (2 + 6n) during output switch | **confirmed** (8 values per frame) | write-tests-output |
| 15 | `26` frames can arrive before a write's ack | not determined (order vs. ack not logged) | — |
| 16 | Ack status `80/81/83` = rejected | not tested (no write was rejected) | — |

## Frame layout

The same layout is used in both directions:

```
byte 0     1      2      3 .. 3+LEN-1     rest
     5a    CMD    LEN    PAYLOAD          zero padding up to 64 bytes
```

| Byte | Meaning | Status | Evidence |
|---|---|---|---|
| 0 | Start/magic byte, always `5a` | capture-derived | every frame; for example `sbc_startup-01 #8`, `#10` |
| 1 | Command byte. A reply uses the same command byte as its request, except for the generic ack `02` | capture-derived | `sbc_startup-01 #44/#45` (`07`→`07`), `#490/#491` (`12`→`02`) |
| 2 | Payload length in bytes (padding not counted). Length 0 is allowed | capture-derived | `5a 11 03 01 95 04` = 3 payload bytes (`sbc_startup-01 #318`); reply `5a 11 08 01 00 95 04 00 00 80 3f` = 8 (`#320`); `5a 11 32 08 ...` = 50 = 2+8×6 (`set_output_speakers #10`); `5a 05` = length 0 (`sbc_startup-01 #8`) |
| 3.. | Payload. Its meaning depends on the command. Payload bytes can be zero inside the length; the zero-trimmed hex hides this | capture-derived | `5a 05 04 1f` = payload `1f 00 00 00` (`sbc_startup-01 #10`) |
| rest | Zero padding to 64 bytes | capture-derived | every frame |

No checksum or sequence number was seen. Identical requests give byte-identical frames
(the six repeated startup blocks in `sbc_startup-01`, e.g. `#8`, `#80`, `#156`, `#236`, `#696`, `#808`).

### Ack / status frame (command `02`)

```
5a 02 0a  CMD  STATUS  up to 8 bytes (often an echo of the start of the request payload)
```

| Field | Meaning | Status | Evidence |
|---|---|---|---|
| LEN | always `0a` (10) | capture-derived | all `02` frames |
| CMD | the command being acked | capture-derived | `sbc_startup-01 #491` (`12`), `set_filter_fast_linear #8` (`6c`), `set_sbx_on #8` (`26`) |
| STATUS `00` | success | capture-derived | write acks, e.g. `set_filter_fast_linear #8` |
| STATUS `81` | error / not supported. The query `5a 39 01 04` / `5a 39 01 05` always gets `5a 02 0a 39 81` | capture-derived for the bytes; "error" is experimental | `sbc_startup-01 #28/#30`, `#32/#34` |
| tail | echo of part of the request payload: `07 01 00 01` (`set_sbx_on #8`), `00 04` (`set_filter_fast_linear #8`), `00 02` (`set_output_speakers #24`), nothing for `12` | capture-derived | as listed |

### Request/response pattern

- **Reads** (queries) get a data reply with the **same command byte** (`5a CMD LEN data`). The data
  often starts with an echo of the request's selector byte(s). Confidence: high, seen for every
  query command at startup.
- **Writes** get a `02` ack. Confidence: high for `12`, `26 07`, `2c 00`, `6c 00`, `3a 04/06/0a`.
- **Notifications**: after a value changes, the device also sends **unsolicited** reports. These are
  `11` value reports (`set_crystalizer_on #14`), `26 08` status masks (`set_noise_reduction_on-01 #8`),
  `2c 01` output reports (`set_output_speakers #8`) and `6e` reports (`set_output_speakers #44`).
  Notifications can arrive before the ack, and can batch several values (`sbc_startup-01 #513`,
  `#541`, `#608`). A reader must match replies by command byte (and parameter address), not by order.
- The official software always sends a `11` read after each `12` write (`set_crystalizer_on #6`→`#10`).
  It also re-reads after other writes (`26 07`→`26 08`, `6c 00`→`6c 01 01`, `2c 00`→`2c 01 01`).
- The host waits for a reply before it sends the next request (strictly alternating S OUT / C IN in
  `sbc_startup-01`). Capture-derived, but we did not measure timing.

## Commands seen in captures

| Command byte | Direction | What it seems to do | Read-only? | Status | Evidence |
|---|---|---|---|---|---|
| `02` | dev→host | Generic ack/status for writes and failed queries (see above) | n/a | capture-derived | `sbc_startup-01 #491`, `#30` |
| `05` | host→dev, no payload | Identify/info query. Reply `5a 05 04 1f 00 00 00` (u32 0x1f?) | yes (likely) | capture-derived bytes, meaning unknown | `sbc_startup-01 #8/#10` (6× identical) |
| `06` | host→dev `5a 06 01 01` | Unknown. The reply echoes the request exactly (`5a 06 01 01`). Could be a mode/session set acknowledged by echo, so we do not treat it as read-only | unknown | unknown | `sbc_startup-01 #36/#38` |
| `07` | host→dev `5a 07 01 02` | Firmware version string. Reply `5a 07 10` + ASCII `2.1.250903.1324` + NUL (16 bytes) | yes | capture-derived | `sbc_startup-01 #44/#45` |
| `10` | host→dev, no payload | Info query. Reply `5a 10 08 ef 67 74 00 00 00 00 00` (8 bytes, maybe an ID) | yes (likely) | capture-derived bytes, meaning unknown | `sbc_startup-01 #12/#14` |
| `11` | host→dev `5a 11 03 01 FAM ID` | **Read parameter**: count `01`, then family, id. Reply `5a 11 LEN N 00` + N × (`FAM ID` + float32 LE). Also sent unsolicited as a change notification | yes | capture-derived | `sbc_startup-01 #318/#320`; batch `set_output_speakers #10` |
| `12` | host→dev `5a 12 07 01 FAM ID f32` | **Write parameter**: count `01`, family, id, float32 LE value. Ack `5a 02 0a 12 00`, then `11` notification(s) | **no (write)** | capture-derived | `set_crystalizer_on #6/#8/#14`; `set_eq_on #6` |
| `15` | host→dev `5a 15 01 00` | Parameter range table. Reply `00 03` + 3 × (`FAM ID` max f32, min f32, step f32): 96:0a ±6 step 0.5, 96:0b ±12 step 0.5, 96:17 10..300 step 0.5 | yes | capture-derived (field order max/min/step is experimental) | `sbc_startup-01 #40/#42` |
| `20` | host→dev, no payload | Info query. Reply `5a 20 04 97 00 00 00` | yes (likely) | capture-derived bytes, meaning unknown | `sbc_startup-01 #16/#18` |
| `26` | both | Sub `08`: read status bitmask (`5a 26 03 08 ff ff` → `5a 26 0b 08 ff ff MASK...`). Sub `07`: SBX master switch (`5a 26 05 07 01 00 VV 00`, VV=01 on / 00 off), acked with `02` | sub 08 yes; **sub 07 no** | capture-derived | read `sbc_startup-01 #378/#379`; write `set_sbx_on #6/#8`, `set_sbx_off #6/#8` |
| `2c` | both | Output device. Sub `01` `5a 2c 01 01`: read current output (reply `01 VV 00 00 00`). Sub `02` `5a 2c 01 02`: capability list. Sub `00` `5a 2c 05 00 VV 00 00 00`: select output (**write**). VV `02` = speakers, `04` = (probably) headphones | sub 01/02 yes; **sub 00 no** | capture-derived (VV 04 = headphones is experimental) | read `sbc_startup-01 #394/#395`, `#382/#384`; write `set_output_speakers #6/#24` |
| `30` | host→dev, no payload | Info query. Reply `5a 30 04 30 01 10 00` | yes (likely) | capture-derived bytes, meaning unknown | `sbc_startup-01 #20/#22` |
| `39` | host→dev `5a 39 01 SS` | Info query with selector SS. `02` → `02 20 64 02 04 00 00 00 00`; `01` → `01 00 00 00 00`; `04`/`05` → error ack `81` | yes (likely) | capture-derived bytes, meaning unknown | `sbc_startup-01 #24/#26`, `#386/#388`, `#28/#30` |
| `3a` | both | Sub-command family, probably LED/lighting (replies contain `ff 00 00 ff`, which looks like a colour). Reads (data reply with `3a`): subs `07`, `10`, `0e`, `09`, `05`, `00`, `0b`. Writes (`02` ack): subs `06`, `04`, `0a` | mixed | experimental | reads `sbc_startup-01 #48–#73`; writes `sbc_startup-01 #766–#776` |
| `3c` | both | Sub `01` `5a 3c 02 01` → `5a 3c 04 01 00 02 00`: read, sent repeatedly. Sub `00` `5a 3c 04 00 00 02 VV`: write, seen with VV `0a`/`14` while mic boost changed (probably 10/20 dB) | sub 01 yes; **sub 00 no** | read capture-derived; mic-boost meaning experimental (no replies in that capture) | `sbc_startup-01 #446/#448`; `set_mic_boost_multiple-01 #3`, `#13` |
| `6c` | both | DAC filter. Sub `01` `5a 6c 01 01` → `01 VV`: current filter. Sub `02` `5a 6c 01 02`: capability list. Sub `00` `5a 6c 03 00 VV`: set filter (**write**) | sub 01/02 yes; **sub 00 no** | capture-derived | `set_filter_*` #6/#8/#10/#11; `sbc_startup-01 #580/#581`, `#150/#151` |
| `6e` | both | Unknown. `5a 6e 01 01` → `5a 6e 02 01 00`. The same report also arrives unsolicited after an output switch | probably | unknown | `sbc_startup-01 #802/#803`; `set_output_speakers #44` |

## Features seen in captures

Parameter addressing for `11`/`12` uses two bytes: **family** (`95`, `96`, `97`) + **id**. All
values are IEEE-754 float32 little-endian (`00 00 80 3f` = 1.0, `00 00 a0 42` = 80.0, `00 00 40 c0` = -3.0).
Switches use 0.0 = off and 1.0 = on.

| Feature (from capture name) | Address bytes | Value encoding | Example values | Status | Evidence |
|---|---|---|---|---|---|
| Crystalizer on/off | `12`/`11` param 96:07 | f32, 0.0 / 1.0 | on `00 00 80 3f`, off `00 00 00 00` | capture-derived (7 on/off captures, same bytes) | `set_crystalizer_on #6`, `set_crystalizer_off #6`, `set_crystalizer_on-01..03 #6` |
| Crystalizer level (guess) | param 96:08 | f32 0..1? | 0.5 at startup | experimental (next to 96:07) | `sbc_startup-01 #411` |
| EQ on/off | param 96:09 | f32, 0.0 / 1.0 | `00 00 80 3f` / `00 00 00 00` | capture-derived, but see open questions (SBX toggle also reports 96:09) | `set_eq_on #6`, `set_eq_off #6`; `set_sbx_on #14`, `set_sbx_off #11` |
| EQ 62 Hz band | param 96:0c | f32 dB | "0 dB" sent as `00 00 40 34` (1.8e-7, slider rounding) | capture-derived for 96:0c; dB unit experimental | `set_eq_62hz_0db #6` |
| EQ bands (other) | params 96:0b..96:14 (10 IDs; 96:0b = 31 Hz … 96:14 = 16 kHz if bands go up in order) | f32 dB, range ±12 step 0.5 (from `15`) | -3.3, 3.5, -0.8 … (`usb_reset_custom-01 #575–#611`) | experimental (band order inferred from 96:0c = 62 Hz) | `sbc_startup-01 #42`, `#584–#680` (startup writes all to 0) |
| EQ pre-amp (guess) | param 96:0a | f32 dB, range ±6 step 0.5 | 0, -3.3 | experimental (only the range differs from the bands) | `sbc_startup-01 #42`; `usb_reset_custom-01 #575` |
| Bass crossover frequency (guess) | param 96:17 | f32 Hz, range 10..300 step 0.5 | 80.0 (`00 00 a0 42`) | experimental | `sbc_startup-01 #42`, `#424` |
| Other SBX-family values | 96:00–06, 96:18–1d, 96:70–72 | f32 | 96:00=1, 96:01=0.12/0.5, 96:04=1, 96:05=0.5/0.74, 96:19=0.5 | unknown (likely SBX effects: enable + level pairs) | `sbc_startup-01 #398–#443`; `set_output_speakers #10–#14`, `#32` |
| SBX master on/off | `26` sub `07`: `5a 26 05 07 01 00 VV 00` | byte, 01 on / 00 off | on `07 01 00 01`, off `07 01 00 00` | capture-derived | `set_sbx_on #6`, `set_sbx_off #6` |
| Feature status mask | `26` sub `08`: `5a 26 03 08 ff ff` | byte at payload offset 3 (maybe a wider LE integer) | `05` at startup; `01` after SBX on; `00` after SBX off; `05`/`01` after noise reduction on/off. Bit 0 seems to follow SBX, bit 2 follows 95:04 | experimental | `sbc_startup-01 #379`; `set_sbx_on #11`; `set_sbx_off #14`; `set_noise_reduction_on-01 #8`, `set_noise_reduction_off-01 #7` |
| Noise reduction / voice clarity on/off | param 95:04 | f32, 0.0 / 1.0 | `00 00 80 3f` / `00 00 00 00` | capture-derived (both capture names use the same bytes) | `set_noise_reduction_on-01 #6`, `set_noise_reduction_off-01 #6`, `set_voice_clarity_on-01 #3`, `set_voice_clarity_off-01 #3` |
| Mic noise reduction level | param 95:05 | f32 0..1 | 0.11, 0.19, 0.37 | capture-derived | `set_mic_noise_reduction_level-01..03 #6` |
| Other family-95 values (probably mic/voice processing) | 95:00, 95:0a–13, 95:14–1b, 95:1c–2d | f32 | 95:0b=400, 95:0c=1400, 95:0d=2000 (Hz?); 95:14..1b = -3,-4,0,2,3,-3,4,5 (written by the software at startup) | unknown | `sbc_startup-01 #460–#468`, `#490–#562`; `set_output_speakers #16–#30` |
| Family 97 | 97:02 | f32 | 2.0 | unknown | `sbc_startup-01 #690/#692` |
| Output: speakers | `2c` sub `00`: `5a 2c 05 00 02 00 00 00` | u32 LE? 02 = speakers | read-back `5a 2c 05 01 02` | capture-derived | `set_output_speakers #6/#8/#24/#27` |
| Output: other (headphones?) | `2c 01 01` read gave `01 04` | 04 | at startup | experimental | `sbc_startup-01 #394/#395` |
| Output switch side effect | — | Device dumps all 95/96 parameters as batched `11` notifications (8 per frame) | — | capture-derived | `set_output_speakers #10–#42` |
| DAC filter | `6c` sub `00`: `5a 6c 03 00 VV` | byte: `01` fast minimum-phase, `02` slow minimum-phase, `04` fast linear, `05` slow linear (`03` not seen) | read-back `6c 03 01 VV` | capture-derived | `set_filter_fast_minimal #6/#11`, `set_filter_slow_minimal #6/#11`, `set_filter_fast_linear #6/#11`, `set_filter_slow_linear #6/#12` |
| DAC filter capability list | `5a 6c 01 02` | reply `02 05 85 00 01 00 02 00 03 00 04 00 05 00` (looks like the list 1..5) | — | unknown layout | `sbc_startup-01 #150/#151` |
| Output capability list | `5a 2c 01 02` | reply `02 82 02 00 00 00 04 00 00 00` (maybe 0x80\|2 entries: u32 2, u32 4) | — | experimental | `sbc_startup-01 #382/#384` |
| Mic boost | `3c` sub `00`: `5a 3c 04 00 00 02 VV` | byte, `0a`/`14` (10/20 dB?) | — | experimental (no replies captured) | `set_mic_boost_multiple-01 #3`, `#8`, `#13`, `#18` |
| Playback audio quality (24/192, 24/48) | none on HID | Only the `3c 02 01` read appears, with identical bytes in both captures. The format change is probably a UAC sample-rate change that the capture did not record | — | unknown | `set_audioquality_24bit_192khz #6–#12`, `set_audioquality_24bit_48khz #6–#12` |
| Recording audio quality | HID: `3c 02 01` reads + `3c 04 00 00 02 14` | same bytes in 24/48 and 32/192 captures, so no format value is visible | — | unknown | `set_recording_audio_quality_24bit_48kHz #3–#6`, `..._32bit_192kHz #3–#6` |
| Mic monitoring on/off | UAC2 SET_CUR `21 01 00 01 00 0a 01 00` (Mute control, channel 0, entity 0x0a, interface 0) | 1 byte: `00` = monitoring on (unmuted), `01` = off (muted) | — | capture-derived (requests only, no completions) | `set_mic_monitoring_on-01 #3`, `set_mic_monitoring_off-01 #3` |
| Mic monitoring volume | UAC2 SET_CUR `21 01 0N 02 00 0a 02 00` (Volume control, channel N=1,2, entity 0x0a) | int16 LE, probably 1/256 dB units | `20 00` … `71 02` | capture-derived bytes; units experimental | `set_mic_monitoring_volume-multiple-01 #3–#76` |
| Mic recording volume | UAC2 SET_CUR `21 01 0N 02 00 04 02 00` (Volume control, channel N=1,2, entity 0x04) | int16 LE, probably 1/256 dB | `f6 ff` … `da fe` | capture-derived bytes; units experimental | `set_mic_recording_volume-multiple-01 #3–#14` |

## Startup sequence (official software)

`sbc_startup-01` shows this order. It is useful as a template for safe discovery:

1. Info block, repeated 6 times: `05`, `10`, `20`, `30`, `39 02`, `39 04`(err), `39 05`(err), `06 01`,
   `15 00`, `07 02`, then `3a` reads (`#8–#73`, again at `#80`, `#156`, `#236`, `#696`, `#808`).
2. `6c 01 02` filter capabilities (`#150`).
3. `11` reads of most 95/96 parameters (`#314–#486`), plus `26 08` (`#378`), `2c 01 02`/`2c 01 01` (`#382`, `#394`), `39 01` (`#386`), `3c 02 01` (`#446`).
4. **Writes at startup**: the software pushes its saved settings back to the device. These are
   `12` writes to 95:14–1b (`#490–#554`), 96:0a–14 (`#584–#676`) and 96:09 (`#886`), plus `3a`
   writes (`#766–#798`). So "sent at startup" does **not** mean "read-only".
5. `6c 01 01` (`#580`), `97:02` read (`#690`), `6e 01` (`#802`).

## Open questions

1. **96:09 meaning.** `set_eq_on/off` write 96:09, but toggling SBX master (`26 07`) makes the device
   *report* 96:09 changing (`set_sbx_on #14`, `set_sbx_off #11`). Either the EQ switch is tied to SBX,
   or one of the capture names is misleading. Needs a live read test.
2. **95:04 is named both "noise reduction" and "voice clarity"** (same bytes in both capture sets). It
   may be one switch with two UI names. The voice-clarity captures have no replies.
3. **`06 01` (ping)**: its reply echoes the request. Allowlisted after user review (2026-11-27) as the
   connection check: an echo is what a ping should do, and it is the only command a cold-boot check needs.
4. **`3a` family**: reads and writes share the command byte and differ only by sub-command. The
   lighting interpretation is a guess. Not allowlisted until sub-commands are better understood.
5. **`6e`**: unknown, seen once as a query and once as a notification. Not allowlisted.
6. Meaning of the info replies for `05`, `10`, `20`, `30`, `39 01`/`39 02`, and the layout of the
   `2c 01 02` / `6c 01 02` capability lists.
7. `26 08 ff ff` mask: which bits map to which features, and how wide the field is.
8. `15` field order (max, min, step) is a guess from the values (6, -6, 0.5). Does `15` take other
   selectors than `00`?
9. Order of the EQ bands 96:0a–14 (only 96:0c = 62 Hz is backed by a capture name), and whether
   96:0a is a pre-amp.
10. The `11`/`12` leading count byte is always `01` in host requests. Can a request read or write
    several parameters at once? Replies do batch up to 8.
11. Ten captures have no completions (see above), so mic boost, voice clarity, mic monitoring and
    recording quality have no device replies to confirm the effect.
12. Playback/recording audio-quality changes are not visible on HID. They probably happen through
    UAC2 clock/sample-rate requests that these captures did not record.
13. Behaviour on bad input (unknown command, wrong length): only status `81` for `39 04/05` is known.
14. Timing: does the device ever drop a request if the host does not wait for the reply?
15. **`39` family deliberately excluded (decision 2026-11-27).** The official software sends `39 01 02`
    and `39 01 01` at startup (`sbc_startup-01`). The reference's docs (hint only, unverified) call
    `39` "Direct Mode" (bypass of all processing) with `39 01 01` as a "commit", one byte away from
    `39 01 02`. It is not needed for control or for cold-boot handling (the reference's cold-boot
    helper uses only the `06` ping + USB reset). **Update 2026-11-27:** Direct Mode is reachable through ALSA
    (`Speaker Clock Source` = `Stereo Direct`, Scout LED blinks), so `39` is not needed for it. **Revisit if** audio processing seems stuck/bypassed,
    effects have no audible result, the device misbehaves after a cold boot that ping + reset don't
    fix, or the app works only after the official software initialised the device.
