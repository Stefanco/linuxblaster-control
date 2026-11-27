# Plan 2: Protocol Core and Write Tests — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Encode and decode G6 frames, talk to the device request-by-request, dump all known parameters read-only, and verify writes one setting at a time (read → write → read back → restore). Record the results and the §4.6 claims in `docs/protocol.md`.

**Architecture:** `protocol/` holds pure byte encoding (no I/O). `device/session.py` sends one request at a time over `HidrawDevice` and keeps every unrelated frame as a notification. Two new tools: `dump_params` (read-only) and `verify_feature` (writes, only to targets defined in code and reviewed by the user).

**Tech Stack:** Python 3.11+, stdlib only, pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-g6-control-design.md` §4.3, §4.6. **Evidence:** `docs/protocol.md` (all byte layouts below come from it).

---

## Roadmap change

The feature table (`protocol/features.py`) and `protocol/rules.py` move to **Plan 3**. They depend on the results of this plan.

| Plan | Content |
|---|---|
| 1 | done |
| **2 (this)** | frames, params, commands, session, dump tool, write-test tool, live verification |
| 3 | feature table + rules from verified results, device worker, state, reconnect, ALSA mixer |
| 4–9 | unchanged |

## Safety rules for this plan

- Never run anything from `reference/`.
- `dump_params` only sends `11` reads of the 51 addresses the official software reads at startup.
- `verify_feature` only writes to targets defined in `tools/write_targets.py`. The user reviews that list before the first write (Task 8).
- Every write test restores the original value, also when something fails.
- **Before live write tests: no audio playing, or volume low.** EQ tests go up to +12 dB.
- No `39` commands, no `3a` (lighting) or `3c` (mic boost) writes in this plan.

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/protocol/__init__.py` | Package marker |
| `linuxblaster_control/protocol/frames.py` | `5a CMD LEN PAYLOAD` frames and `02` acks |
| `linuxblaster_control/protocol/params.py` | Parameter addresses, `11` read / `12` write requests, value reports |
| `linuxblaster_control/protocol/commands.py` | Ping, status mask, SBX master, output, DAC filter frames |
| `linuxblaster_control/device/session.py` | One request at a time; answers vs. notifications; typed read/write helpers |
| `linuxblaster_control/tools/connect.py` | Open the G6 for a tool, with clear error messages (shared by tools) |
| `linuxblaster_control/tools/dump_params.py` | Read-only dump of the 51 startup parameters |
| `linuxblaster_control/tools/write_targets.py` | The reviewed list of things `verify_feature` may write |
| `linuxblaster_control/tools/verify_feature.py` | read → write → read back → restore |
| `tests/protocol/test_frames.py`, `test_params.py`, `test_commands.py` | Byte-level tests against captured frames |
| `tests/device/test_session.py` | Session with a scripted fake device |
| `tests/tools/test_dump_params.py`, `test_verify_feature.py` | Tool logic without hardware |

---

### Task 1: Frames and acks

**Files:**
- Create: `linuxblaster_control/protocol/__init__.py`, `linuxblaster_control/protocol/frames.py`
- Test: `tests/protocol/__init__.py` (empty), `tests/protocol/test_frames.py`

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_frames.py`:

```python
import pytest

from linuxblaster_control.protocol.frames import (
    MAX_PAYLOAD,
    Ack,
    Frame,
    FrameError,
    build_frame,
    parse_ack,
    parse_frame,
)


def test_build_frame():
    assert build_frame(0x11, b"\x01\x96\x07") == bytes.fromhex("5a 11 03 01 96 07")


def test_build_frame_without_payload():
    assert build_frame(0x05) == bytes.fromhex("5a 05 00")


def test_build_frame_rejects_long_payload():
    with pytest.raises(FrameError):
        build_frame(0x11, bytes(MAX_PAYLOAD + 1))


def test_parse_frame_from_padded_report():
    report = bytes.fromhex("5a 11 08 01 00 96 07 00 00 80 3f") + bytes(53)
    assert parse_frame(report) == Frame(0x11, bytes.fromhex("01 00 96 07 00 00 80 3f"))


def test_parse_frame_rejects_wrong_magic():
    with pytest.raises(FrameError, match="magic"):
        parse_frame(bytes.fromhex("5b 11 00"))


def test_parse_frame_rejects_length_beyond_report():
    with pytest.raises(FrameError, match="length"):
        parse_frame(bytes.fromhex("5a 11 05 01"))


def test_parse_frame_rejects_too_short():
    with pytest.raises(FrameError, match="short"):
        parse_frame(b"\x5a")


def test_parse_ack_ok():
    # set_filter_fast_linear #8: 5a 02 0a 6c 00 00 04
    ack = parse_ack(parse_frame(bytes.fromhex("5a 02 0a 6c 00 00 04 00 00 00 00 00 00")))
    assert ack == Ack(command=0x6C, status=0x00)
    assert ack.ok


def test_parse_ack_error():
    # sbc_startup-01 #30: 5a 02 0a 39 81
    ack = parse_ack(parse_frame(bytes.fromhex("5a 02 0a 39 81 00 00 00 00 00 00 00 00")))
    assert ack == Ack(command=0x39, status=0x81)
    assert not ack.ok


def test_parse_ack_returns_none_for_other_frames():
    assert parse_ack(Frame(0x11, b"\x01\x00")) is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_frames.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/__init__.py`:

```python
"""The G6's HID protocol: pure byte encoding, no I/O."""
```

`linuxblaster_control/protocol/frames.py`:

```python
"""G6 HID frames.

Verified on our device (docs/protocol.md, "Live probe 2026-11-27"):
    5a CMD LEN PAYLOAD[LEN], zero-padded to 64 bytes.
Writes are answered with an ack frame: 5a 02 LEN CMD STATUS ...
"""

from dataclasses import dataclass

MAGIC = 0x5A
HEADER_SIZE = 3  # magic, command, length
REPORT_SIZE = 64
MAX_PAYLOAD = REPORT_SIZE - HEADER_SIZE

ACK_COMMAND = 0x02
ACK_STATUS_OK = 0x00


class FrameError(ValueError):
    """Bytes that are not a valid G6 frame."""


@dataclass(frozen=True)
class Frame:
    command: int
    payload: bytes


@dataclass(frozen=True)
class Ack:
    command: int  # the command this ack answers
    status: int

    @property
    def ok(self) -> bool:
        return self.status == ACK_STATUS_OK


def build_frame(command: int, payload: bytes = b"") -> bytes:
    """Frame bytes without the zero padding (the hidraw layer pads)."""
    if len(payload) > MAX_PAYLOAD:
        raise FrameError(f"payload is {len(payload)} bytes, max {MAX_PAYLOAD}")
    return bytes([MAGIC, command, len(payload)]) + payload


def parse_frame(report: bytes) -> Frame:
    if len(report) < HEADER_SIZE:
        raise FrameError(f"report too short: {len(report)} bytes")
    if report[0] != MAGIC:
        raise FrameError(f"bad magic byte 0x{report[0]:02x}")
    length = report[2]
    if HEADER_SIZE + length > len(report):
        raise FrameError(f"length {length} goes beyond the {len(report)}-byte report")
    return Frame(report[1], report[HEADER_SIZE : HEADER_SIZE + length])


def parse_ack(frame: Frame) -> Ack | None:
    """The ack in `frame`, or None if it is not an ack."""
    if frame.command != ACK_COMMAND or len(frame.payload) < 2:
        return None
    return Ack(command=frame.payload[0], status=frame.payload[1])
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/protocol/test_frames.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol tests/protocol
git commit -m "feat(protocol): build and parse frames and acks"
```

---

### Task 2: Parameter read/write frames

**Files:**
- Create: `linuxblaster_control/protocol/params.py`
- Test: `tests/protocol/test_params.py`

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_params.py`:

```python
import pytest

from linuxblaster_control.protocol.frames import Frame, FrameError, parse_frame
from linuxblaster_control.protocol.params import Param, parse_values, read_request, write_request

CRYSTALIZER = Param(0x96, 0x07)


def test_param_text_round_trip():
    assert str(CRYSTALIZER) == "96:07"
    assert Param.parse("96:07") == CRYSTALIZER


def test_param_parse_rejects_bad_text():
    with pytest.raises(ValueError):
        Param.parse("9607")


def test_read_request_matches_capture():
    # sbc_startup-01 #406
    assert read_request(CRYSTALIZER) == bytes.fromhex("5a 11 03 01 96 07")


def test_write_request_matches_capture():
    # set_crystalizer_on #6: 5a 12 07 01 96 07 00 00 80 3f
    assert write_request(CRYSTALIZER, 1.0) == bytes.fromhex("5a 12 07 01 96 07 00 00 80 3f")


def test_parse_single_value():
    frame = parse_frame(bytes.fromhex("5a 11 08 01 00 96 07 00 00 80 3f"))
    assert parse_values(frame) == {CRYSTALIZER: 1.0}


def test_zero_value_is_padding():
    # live probe: 5a 11 08 01 00 96 09 (value bytes are zero padding)
    frame = parse_frame(bytes.fromhex("5a 11 08 01 00 96 09") + bytes(57))
    assert parse_values(frame) == {Param(0x96, 0x09): 0.0}


def test_parse_batch():
    payload = bytes.fromhex("02 00 96 07 00 00 80 3f 95 04 00 00 00 00")
    assert parse_values(Frame(0x11, payload)) == {CRYSTALIZER: 1.0, Param(0x95, 0x04): 0.0}


def test_parse_values_rejects_other_commands():
    with pytest.raises(FrameError):
        parse_values(Frame(0x12, bytes(8)))


def test_parse_values_rejects_missing_entries():
    with pytest.raises(FrameError):
        parse_values(Frame(0x11, bytes.fromhex("02 00 96 07 00 00 80 3f")))
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_params.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/params.py`:

```python
"""DSP parameters: read (command 11) and write (command 12).

A parameter is addressed by family + id, written like "96:07".
Values are float32 little-endian; switches use 0.0 / 1.0.
"""

import struct
from dataclasses import dataclass

from linuxblaster_control.protocol.frames import Frame, FrameError, build_frame

READ_PARAM = 0x11
WRITE_PARAM = 0x12
ENTRY_SIZE = 6  # family, id, float32
VALUE = struct.Struct("<f")


@dataclass(frozen=True, order=True)
class Param:
    family: int
    id: int

    def __str__(self) -> str:
        return f"{self.family:02x}:{self.id:02x}"

    @classmethod
    def parse(cls, text: str) -> "Param":
        family, separator, id_ = text.partition(":")
        if not separator:
            raise ValueError(f"expected FAMILY:ID like 96:07, got {text!r}")
        return cls(int(family, 16), int(id_, 16))


def read_request(param: Param) -> bytes:
    # The leading 01 is a count; the official software always reads one at a time.
    return build_frame(READ_PARAM, bytes([0x01, param.family, param.id]))


def write_request(param: Param, value: float) -> bytes:
    return build_frame(WRITE_PARAM, bytes([0x01, param.family, param.id]) + VALUE.pack(value))


def parse_values(frame: Frame) -> dict[Param, float]:
    """Values in a parameter report: the answer to a read, or a change notification.

    Payload: count, 00, then count x (family, id, float32).
    """
    if frame.command != READ_PARAM:
        raise FrameError(f"not a parameter report: command 0x{frame.command:02x}")
    if len(frame.payload) < 2:
        raise FrameError("parameter report too short")
    count = frame.payload[0]
    entries = frame.payload[2:]
    if len(entries) < count * ENTRY_SIZE:
        raise FrameError(f"parameter report says {count} entries but has {len(entries)} bytes")

    values = {}
    for index in range(count):
        entry = entries[index * ENTRY_SIZE : (index + 1) * ENTRY_SIZE]
        (value,) = VALUE.unpack(entry[2:])
        values[Param(entry[0], entry[1])] = value
    return values
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/protocol/test_params.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol/params.py tests/protocol/test_params.py
git commit -m "feat(protocol): parameter read and write frames"
```

---

### Task 3: Other commands (ping, status mask, SBX master, output, DAC filter)

Byte layouts from `docs/protocol.md` ("Commands seen in captures"). Meanings that are still experimental are marked in comments.

**Files:**
- Create: `linuxblaster_control/protocol/commands.py`
- Test: `tests/protocol/test_commands.py`

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_commands.py`:

```python
import pytest

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import FrameError, parse_frame


def frame(text):
    return parse_frame(bytes.fromhex(text))


def test_ping():
    assert commands.ping_request() == bytes.fromhex("5a 06 01 01")
    assert commands.is_ping_reply(frame("5a 06 01 01"))
    assert not commands.is_ping_reply(frame("5a 06 01 02"))


def test_status_mask():
    assert commands.status_mask_request() == bytes.fromhex("5a 26 03 08 ff ff")
    assert commands.parse_status_mask(frame("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")) == 0x06


def test_sbx_master():
    # set_sbx_on #6 / set_sbx_off #6
    assert commands.sbx_master_request(True) == bytes.fromhex("5a 26 05 07 01 00 01 00")
    assert commands.sbx_master_request(False) == bytes.fromhex("5a 26 05 07 01 00 00 00")


def test_output():
    assert commands.output_read_request() == bytes.fromhex("5a 2c 01 01")
    assert commands.parse_output(frame("5a 2c 05 01 02 00 00 00")) == commands.OUTPUT_SPEAKERS
    # set_output_speakers #6
    assert commands.output_write_request(0x02) == bytes.fromhex("5a 2c 05 00 02 00 00 00")


def test_dac_filter():
    assert commands.filter_read_request() == bytes.fromhex("5a 6c 01 01")
    assert commands.parse_filter(frame("5a 6c 03 01 01 00")) == 0x01
    # set_filter_fast_linear #6: 5a 6c 03 00 04 (+ zero padding)
    assert commands.filter_write_request(0x04) == bytes.fromhex("5a 6c 03 00 04 00")


@pytest.mark.parametrize(
    "parser, text",
    [
        (commands.parse_status_mask, "5a 26 03 07 01 00"),
        (commands.parse_output, "5a 2c 02 02 00"),
        (commands.parse_filter, "5a 6c 02 02 05"),
        (commands.parse_output, "5a 6c 03 01 01 00"),
    ],
)
def test_parsers_reject_other_frames(parser, text):
    with pytest.raises(FrameError):
        parser(frame(text))
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_commands.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/commands.py`:

```python
"""Frames for the commands that aren't parameter reads/writes.

Byte layouts come from docs/protocol.md. Meanings marked "experimental"
are being checked by the write tests in Plan 2.
"""

from linuxblaster_control.protocol.frames import Frame, FrameError, build_frame

PING = 0x06
GLOBAL = 0x26  # sub 07: SBX master switch, sub 08: status mask
OUTPUT = 0x2C
DAC_FILTER = 0x6C

GLOBAL_SBX_MASTER = 0x07
GLOBAL_STATUS_MASK = 0x08
SUB_WRITE = 0x00
SUB_READ = 0x01

OUTPUT_SPEAKERS = 0x02  # verified: user confirmed Speakers while the device reported 02
OUTPUT_HEADPHONES = 0x04  # experimental: seen at startup in the captures

# set_filter_* captures. 03 was never seen.
DAC_FILTERS = {
    0x01: "fast minimum phase",
    0x02: "slow minimum phase",
    0x04: "fast linear phase",
    0x05: "slow linear phase",
}


def ping_request() -> bytes:
    return build_frame(PING, b"\x01")


def is_ping_reply(frame: Frame) -> bool:
    # The device echoes the ping.
    return frame.command == PING and frame.payload == b"\x01"


def status_mask_request() -> bytes:
    return build_frame(GLOBAL, bytes([GLOBAL_STATUS_MASK, 0xFF, 0xFF]))


def parse_status_mask(frame: Frame) -> int:
    """Bit 0 seems to follow SBX, bit 2 noise reduction (experimental)."""
    _require(frame, GLOBAL, GLOBAL_STATUS_MASK, min_length=4)
    return frame.payload[3]


def sbx_master_request(on: bool) -> bytes:
    return build_frame(GLOBAL, bytes([GLOBAL_SBX_MASTER, 0x01, 0x00, 0x01 if on else 0x00, 0x00]))


def output_read_request() -> bytes:
    return build_frame(OUTPUT, bytes([SUB_READ]))


def parse_output(frame: Frame) -> int:
    _require(frame, OUTPUT, SUB_READ, min_length=2)
    return frame.payload[1]


def output_write_request(code: int) -> bytes:
    return build_frame(OUTPUT, bytes([SUB_WRITE, code, 0x00, 0x00, 0x00]))


def filter_read_request() -> bytes:
    return build_frame(DAC_FILTER, bytes([SUB_READ]))


def parse_filter(frame: Frame) -> int:
    _require(frame, DAC_FILTER, SUB_READ, min_length=2)
    return frame.payload[1]


def filter_write_request(code: int) -> bytes:
    return build_frame(DAC_FILTER, bytes([SUB_WRITE, code, 0x00]))


def _require(frame: Frame, command: int, sub: int, min_length: int) -> None:
    if frame.command != command or len(frame.payload) < min_length or frame.payload[0] != sub:
        raise FrameError(
            f"expected command 0x{command:02x} sub 0x{sub:02x}, got "
            f"0x{frame.command:02x} {frame.payload.hex(' ')}"
        )
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/protocol/test_commands.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol/commands.py tests/protocol/test_commands.py
git commit -m "feat(protocol): frames for ping, status, SBX master, output, DAC filter"
```

---

### Task 4: Session (one request at a time)

The device sends change notifications at any time, sometimes before the answer (`docs/protocol.md`, "Request/response pattern"). The session keeps every frame that isn't the answer, in order, and keeps a raw traffic log for evidence files.

**Files:**
- Create: `linuxblaster_control/device/session.py`
- Test: `tests/device/test_session.py`

- [ ] **Step 1: Write the failing tests**

`tests/device/test_session.py`:

```python
import pytest

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import Frame
from linuxblaster_control.protocol.params import Param, read_request, write_request

CRYSTALIZER = Param(0x96, 0x07)
h = bytes.fromhex


class ScriptedDevice:
    """Answers each written request with the scripted replies for it."""

    def __init__(self, script=None, pending=()):
        self.script = script or {}
        self.queue = list(pending)
        self.written = []

    def write_report(self, payload):
        self.written.append(payload)
        self.queue.extend(self.script.get(payload, []))

    def read_report(self, timeout):
        # The real device always sends full 64-byte reports.
        return self.queue.pop(0).ljust(64, b"\x00") if self.queue else None


def test_read_param():
    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    assert Session(device).read_param(CRYSTALIZER) == 1.0


def test_notifications_before_the_answer_are_kept():
    notification = h("5a 11 08 01 00 95 04 00 00 00 00")
    answer = h("5a 11 08 01 00 96 07 00 00 80 3f")
    device = ScriptedDevice({read_request(CRYSTALIZER): [notification, answer]})
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert session.notifications == [Frame(0x11, h("01 00 95 04 00 00 00 00"))]


def test_write_param_needs_an_ok_ack():
    request = write_request(CRYSTALIZER, 1.0)
    device = ScriptedDevice({request: [h("5a 02 0a 12 00")]})
    Session(device).write_param(CRYSTALIZER, 1.0)
    assert device.written == [request]


def test_rejected_write_raises():
    request = write_request(CRYSTALIZER, 1.0)
    device = ScriptedDevice({request: [h("5a 02 0a 12 81")]})
    with pytest.raises(DeviceError, match="status 81"):
        Session(device).write_param(CRYSTALIZER, 1.0)


def test_no_answer_raises():
    with pytest.raises(DeviceError, match="no answer"):
        Session(ScriptedDevice(), timeout=0.01).read_param(CRYSTALIZER)


def test_stale_frames_are_drained_before_a_request():
    stale = h("5a 11 08 01 00 96 07 00 00 00 00")  # old value, already waiting
    answer = h("5a 11 08 01 00 96 07 00 00 80 3f")
    device = ScriptedDevice({read_request(CRYSTALIZER): [answer]}, pending=[stale])
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert len(session.notifications) == 1


def test_typed_reads():
    device = ScriptedDevice(
        {
            commands.output_read_request(): [h("5a 2c 05 01 02 00 00 00")],
            commands.filter_read_request(): [h("5a 6c 03 01 01 00")],
            commands.status_mask_request(): [h("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")],
            commands.ping_request(): [h("5a 06 01 01")],
        }
    )
    session = Session(device)
    assert session.read_output() == 0x02
    assert session.read_filter() == 0x01
    assert session.read_status_mask() == 0x06
    session.ping()


def test_traffic_log_records_both_directions():
    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    session = Session(device)
    session.read_param(CRYSTALIZER)
    assert session.traffic == [
        (">", read_request(CRYSTALIZER)),
        ("<", h("5a 11 08 01 00 96 07 00 00 80 3f").ljust(64, b"\x00")),
    ]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/device/test_session.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/device/session.py`:

```python
"""Talk to the G6 one request at a time.

The device sends change notifications whenever a value changes, and they
can arrive before the answer to a request. Every frame that isn't the
answer is kept in `notifications`, in arrival order. `traffic` keeps
every report sent (">") and received ("<") for evidence logs.
"""

import time
from collections.abc import Callable

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import Frame, parse_ack, parse_frame
from linuxblaster_control.protocol.params import (
    READ_PARAM,
    Param,
    parse_values,
    read_request,
    write_request,
)

DRAIN_QUIET_TIME = 0.02


class DeviceError(Exception):
    """The device rejected a request or didn't answer in time."""


class Session:
    def __init__(self, device, timeout: float = 0.5):
        self.device = device
        self.timeout = timeout
        self.notifications: list[Frame] = []
        self.traffic: list[tuple[str, bytes]] = []

    # --- generic -------------------------------------------------------

    def drain(self) -> None:
        """Move frames that are already waiting into `notifications`.

        Without this, an old notification for the same parameter could be
        taken as the answer to the next read.
        """
        while (report := self.device.read_report(timeout=DRAIN_QUIET_TIME)) is not None:
            self._received(report)

    def request(self, request: bytes, is_answer: Callable[[Frame], bool]) -> Frame:
        """Send `request` and return the first frame for which `is_answer` is true."""
        self.drain()
        self.device.write_report(request)
        self.traffic.append((">", request))

        deadline = time.monotonic() + self.timeout
        while (remaining := deadline - time.monotonic()) > 0:
            report = self.device.read_report(timeout=remaining)
            if report is None:
                break
            frame = parse_frame(report)
            if is_answer(frame):
                self.traffic.append(("<", report))
                return frame
            self._received(report)
        raise DeviceError(f"no answer to {request.hex(' ')} within {self.timeout} s")

    def write(self, request: bytes) -> None:
        """Send a write and require an ok ack for it."""
        command = request[1]
        frame = self.request(request, lambda f: _is_ack_for(f, command))
        ack = parse_ack(frame)
        if not ack.ok:
            raise DeviceError(f"device rejected {request.hex(' ')}: status {ack.status:02x}")

    # --- typed helpers -------------------------------------------------

    def ping(self) -> None:
        self.request(commands.ping_request(), commands.is_ping_reply)

    def read_param(self, param: Param) -> float:
        frame = self.request(read_request(param), lambda f: _reports_param(f, param))
        return parse_values(frame)[param]

    def write_param(self, param: Param, value: float) -> None:
        self.write(write_request(param, value))

    def read_status_mask(self) -> int:
        frame = self.request(commands.status_mask_request(), _has_sub(commands.GLOBAL, commands.GLOBAL_STATUS_MASK))
        return commands.parse_status_mask(frame)

    def read_output(self) -> int:
        frame = self.request(commands.output_read_request(), _has_sub(commands.OUTPUT, commands.SUB_READ))
        return commands.parse_output(frame)

    def read_filter(self) -> int:
        frame = self.request(commands.filter_read_request(), _has_sub(commands.DAC_FILTER, commands.SUB_READ))
        return commands.parse_filter(frame)

    # --- internals -----------------------------------------------------

    def _received(self, report: bytes) -> None:
        self.traffic.append(("<", report))
        self.notifications.append(parse_frame(report))


def _is_ack_for(frame: Frame, command: int) -> bool:
    ack = parse_ack(frame)
    return ack is not None and ack.command == command


def _reports_param(frame: Frame, param: Param) -> bool:
    return frame.command == READ_PARAM and param in parse_values(frame)


def _has_sub(command: int, sub: int) -> Callable[[Frame], bool]:
    def matches(frame: Frame) -> bool:
        return frame.command == command and frame.payload[:1] == bytes([sub])

    return matches
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device/test_session.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device/session.py tests/device/test_session.py
git commit -m "feat(device): one-request-at-a-time session with notifications"
```

---

### Task 5: Shared device opening + read-only parameter dump

**Files:**
- Create: `linuxblaster_control/tools/connect.py`
- Modify: `linuxblaster_control/tools/probe.py` (use `connect.open_g6`)
- Create: `linuxblaster_control/tools/dump_params.py`
- Test: `tests/tools/test_dump_params.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_dump_params.py`:

```python
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.dump_params import STARTUP_PARAMS, dump


class FakeSession:
    def __init__(self, values):
        self.values = values

    def read_param(self, param):
        if param not in self.values:
            raise DeviceError("no answer")
        return self.values[param]


def test_startup_list_has_51_unique_params():
    assert len(STARTUP_PARAMS) == 51
    assert len(set(STARTUP_PARAMS)) == 51


def test_dump_formats_values_and_errors():
    session = FakeSession({Param(0x96, 0x07): 1.0, Param(0x96, 0x17): 80.0})
    lines = dump(session, [Param(0x96, 0x07), Param(0x96, 0x17), Param(0x97, 0x02)])
    assert lines == ["96:07  1", "96:17  80", "97:02  error: no answer"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_dump_params.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `connect.py`**

`linuxblaster_control/tools/connect.py`:

```python
"""Open the G6 for a command-line tool, with clear messages on failure."""

import sys

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node


def open_g6() -> HidrawDevice:
    """The opened G6 control node. Exits the program with a message if that fails."""
    node = find_control_node()
    if node is None:
        sys.exit("No Sound BlasterX G6 found.")
    try:
        return HidrawDevice.open(node)
    except PermissionError:
        sys.exit(f"No permission to open {node}. Install the udev rule first.")
    except OSError as error:
        sys.exit(f"Cannot open {node}: {error}")
```

- [ ] **Step 4: Use it in `probe.py`**

In `linuxblaster_control/tools/probe.py`:

Replace the import line

```python
from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
```

with

```python
from linuxblaster_control.tools.connect import open_g6
```

and replace this block in `main`:

```python
    node = find_control_node()
    if node is None:
        print("No Sound BlasterX G6 found.", file=sys.stderr)
        return 1

    try:
        device = HidrawDevice.open(node)
    except PermissionError:
        print(f"No permission to open {node}. Install the udev rule first.", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Cannot open {node}: {error}", file=sys.stderr)
        return 1

    with device:
```

with

```python
    with open_g6() as device:
```

- [ ] **Step 5: Implement `dump_params.py`**

`linuxblaster_control/tools/dump_params.py`:

```python
"""Read every parameter the official software reads at startup (read-only).

Usage (from anywhere):
    python -m linuxblaster_control.tools.dump_params

Only `11` reads are sent, and only for the addresses in STARTUP_PARAMS.
"""

import sys

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol.commands import DAC_FILTERS
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.connect import open_g6


def _params(family: int, ids) -> list[Param]:
    return [Param(family, id_) for id_ in ids]


# The exact addresses the official software reads with `11` in
# sbc_startup-01 (#314-#891). Nothing else is read.
STARTUP_PARAMS: tuple[Param, ...] = tuple(
    _params(0x95, [0x00, 0x04, 0x05])
    + _params(0x95, range(0x0A, 0x1C))
    + _params(0x95, [0x2C])
    + _params(0x96, range(0x00, 0x15))
    + _params(0x96, range(0x17, 0x1E))
    + _params(0x97, [0x02])
)


def dump(session, params) -> list[str]:
    lines = []
    for param in params:
        try:
            lines.append(f"{param}  {session.read_param(param):g}")
        except DeviceError as error:
            lines.append(f"{param}  error: {error}")
    return lines


def main() -> int:
    with open_g6() as device:
        session = Session(device)
        session.drain()
        print(f"output: 0x{session.read_output():02x}")
        filter_code = session.read_filter()
        print(f"dac filter: 0x{filter_code:02x} ({DAC_FILTERS.get(filter_code, 'unknown')})")
        print(f"status mask: 0x{session.read_status_mask():02x}")
        for line in dump(session, STARTUP_PARAMS):
            print(line)
        print(f"notifications received: {len(session.notifications)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 6: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass (50 + 10 + 9 + 9 + 8 + 2 = 88 passed)

- [ ] **Step 7: Commit**

```bash
git add linuxblaster_control/tools tests/tools/test_dump_params.py
git commit -m "feat(tools): read-only parameter dump and shared device opening"
```

---

### Task 6: Write targets and `verify_feature`

Revised after code review: see commit 7485aca; the code above is the pre-review version.

**Files:**
- Create: `linuxblaster_control/tools/write_targets.py`
- Create: `linuxblaster_control/tools/verify_feature.py`
- Test: `tests/tools/test_verify_feature.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_verify_feature.py`:

```python
import pytest

from linuxblaster_control.protocol.frames import Frame
from linuxblaster_control.tools.verify_feature import verify
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


class FakeSession:
    def __init__(self):
        self.notifications = []


def memory_target(start, clamp_to=None, fail_on=None):
    """A target that stores its value in memory."""
    state = {"value": start}

    def read(session):
        return state["value"]

    def write(session, value):
        if value == fail_on:
            raise RuntimeError("write failed")
        state["value"] = min(value, clamp_to) if clamp_to is not None else value
        session.notifications.append(Frame(0x11, b"\x01\x00"))

    return WriteTarget("memory", read, write, (2.0, 3.0), "test"), state


def test_verify_writes_reads_back_and_restores():
    target, state = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert state["value"] == 1.0
    assert "original: 1" in lines
    assert "write 2 -> read 2  ok" in lines
    assert "write 3 -> read 3  ok" in lines
    assert lines[-1] == "restored: 1"


def test_verify_reports_mismatch():
    target, _ = memory_target(1.0, clamp_to=2.5)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert "write 3 -> read 2.5  MISMATCH" in lines


def test_verify_restores_after_a_failure():
    target, state = memory_target(1.0, fail_on=3.0)
    lines = []
    with pytest.raises(RuntimeError):
        verify(FakeSession(), target, lines.append)
    assert state["value"] == 1.0
    assert lines[-1] == "restored: 1"


def test_verify_lists_notifications():
    target, _ = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert "   notification 11: 01 00" in lines


def test_targets_have_values_and_evidence():
    assert TARGETS
    for name, target in TARGETS.items():
        assert target.name == name
        assert target.test_values
        assert target.evidence
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_verify_feature.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `write_targets.py`**

`linuxblaster_control/tools/write_targets.py`:

```python
"""Everything verify_feature is allowed to write, with its test values.

This list is reviewed by the user before the first write test. Test values
stay inside the ranges seen in the captures (`15` range table, set_* captures).
"""

from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param


@dataclass(frozen=True)
class WriteTarget:
    name: str
    read: Callable[[object], float]
    write: Callable[[object, float], None]
    test_values: tuple[float, ...]
    evidence: str


def param_target(name: str, param: Param, test_values: tuple[float, ...], evidence: str) -> WriteTarget:
    return WriteTarget(
        name=name,
        read=lambda session: session.read_param(param),
        write=lambda session, value: session.write_param(param, value),
        test_values=test_values,
        evidence=f"{param}; {evidence}",
    )


def _read_sbx_master(session) -> float:
    # Experimental: bit 0 of the status mask seems to follow SBX.
    return float(session.read_status_mask() & 0x01)


def _write_sbx_master(session, value: float) -> None:
    session.write(commands.sbx_master_request(value >= 0.5))


def _read_filter(session) -> float:
    return float(session.read_filter())


def _write_filter(session, value: float) -> None:
    session.write(commands.filter_write_request(int(value)))


def _read_output(session) -> float:
    return float(session.read_output())


def _write_output(session, value: float) -> None:
    session.write(commands.output_write_request(int(value)))


_ALL = [
    param_target("crystalizer", Param(0x96, 0x07), (0.0, 1.0), "set_crystalizer_on/off #6"),
    param_target("crystalizer_level", Param(0x96, 0x08), (0.25, 0.75), "next to 96:07, 0.5 at startup #411"),
    param_target("eq_switch", Param(0x96, 0x09), (1.0, 0.0), "set_eq_on/off #6"),
    param_target("eq_preamp", Param(0x96, 0x0A), (-3.0, 6.0, -6.0), "range ±6 step 0.5 from 15 table"),
    param_target("eq_62hz", Param(0x96, 0x0C), (3.0, -3.0, 12.0, -12.0), "set_eq_62hz_0db #6; range ±12"),
    param_target("param_96_17", Param(0x96, 0x17), (40.0, 10.0, 300.0), "range 10..300 step 0.5 from 15 table"),
    param_target("noise_reduction", Param(0x95, 0x04), (0.0, 1.0), "set_noise_reduction_on/off-01 #6"),
    param_target("noise_reduction_level", Param(0x95, 0x05), (0.19, 0.5, 1.0), "set_mic_noise_reduction_level-01..03 #6"),
    WriteTarget("sbx_master", _read_sbx_master, _write_sbx_master, (1.0, 0.0), "26 07; set_sbx_on/off #6"),
    WriteTarget("dac_filter", _read_filter, _write_filter, (2.0, 4.0, 5.0, 1.0), "6c 00; set_filter_* #6"),
    WriteTarget(
        "output",
        _read_output,
        _write_output,
        (float(commands.OUTPUT_HEADPHONES), float(commands.OUTPUT_SPEAKERS)),
        "2c 00; set_output_speakers #6. Moves audio to the other output while it runs",
    ),
]

TARGETS: dict[str, WriteTarget] = {target.name: target for target in _ALL}
```

- [ ] **Step 4: Implement `verify_feature.py`**

`linuxblaster_control/tools/verify_feature.py`:

```python
"""Check that writing a setting works: read -> write -> read back -> restore.

Usage (from anywhere):
    python -m linuxblaster_control.tools.verify_feature --list
    python -m linuxblaster_control.tools.verify_feature NAME [NAME ...]

Only targets in write_targets.TARGETS can be written. The original value is
always written back, also when a step fails.
"""

import argparse
import math
import sys
from collections.abc import Callable

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.tools.connect import open_g6
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


def verify(session, target: WriteTarget, out: Callable[[str], None]) -> None:
    out(f"== {target.name} ({target.evidence})")
    original = target.read(session)
    out(f"original: {original:g}")
    try:
        for value in target.test_values:
            target.write(session, value)
            read_back = target.read(session)
            verdict = "ok" if _same(read_back, value) else "MISMATCH"
            out(f"write {value:g} -> read {read_back:g}  {verdict}")
            _report_notifications(session, out)
    finally:
        target.write(session, original)
        restored = target.read(session)
        out(f"restored: {restored:g}" + ("" if _same(restored, original) else "  NOT RESTORED"))


def _same(a: float, b: float) -> bool:
    # float32 on the device, float64 here
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)


def _report_notifications(session, out: Callable[[str], None]) -> None:
    for frame in session.notifications:
        out(f"   notification {frame.command:02x}: {frame.payload.hex(' ')}")
    session.notifications.clear()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify writes to the G6, one target at a time.")
    parser.add_argument("--list", action="store_true", help="show the targets and exit")
    parser.add_argument("names", nargs="*", help="targets to test")
    args = parser.parse_args(argv)
    unknown = [name for name in args.names if name not in TARGETS]
    if unknown:
        parser.error(f"unknown target(s): {', '.join(unknown)}. See --list")

    if args.list:
        for target in TARGETS.values():
            values = ", ".join(f"{v:g}" for v in target.test_values)
            print(f"{target.name:22} test values {values:24} {target.evidence}")
        return 0
    if not args.names:
        parser.error("give target names, or --list")

    failed = []
    with open_g6() as device:
        session = Session(device)
        session.drain()
        session.notifications.clear()
        for name in args.names:
            # A rejected write is a result too: note it and go on with the next target.
            try:
                verify(session, TARGETS[name], print)
            except DeviceError as error:
                print(f"{name}: device error: {error}")
                failed.append(name)
            print()
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: 123 passed

- [ ] **Step 6: Check the CLI without hardware**

Run: `.venv/bin/python -m linuxblaster_control.tools.verify_feature --list`
Expected: 11 lines, one per target.

Run: `.venv/bin/python -m linuxblaster_control.tools.verify_feature nonsense`
Expected: `error: unknown target(s): nonsense. See --list`, exit code 2, nothing sent.

- [ ] **Step 7: Commit**

```bash
git add linuxblaster_control/tools/write_targets.py linuxblaster_control/tools/verify_feature.py tests/tools/test_verify_feature.py
git commit -m "feat(tools): reviewed write targets and verify_feature"
```

---

### Task 7: Read-only parameter dump on the live device

- [ ] **Step 1: Run the dump**

```bash
.venv/bin/python -m linuxblaster_control.tools.dump_params | tee docs/evidence/params-speakers-2026-11-27.txt
```

Expected: output, filter and status mask lines, then 51 parameter lines, no traceback.

- [ ] **Step 2: Record it in `docs/protocol.md`**

Add a section `## Parameter dump 2026-11-27 (speakers, unconfigured device)` after "Live probe 2026-11-27" with:

- a link to `docs/evidence/params-speakers-2026-11-27.txt`
- which of the 51 addresses answered and which gave errors
- a comparison table with `sbc_startup-01` values for the same addresses (`docs/evidence/captures/sbc_startup-01.txt`, `11` replies in `#314–#891`): same / different

All of these are `verified` as readable. Their meaning keeps its old status.

- [ ] **Step 3: Commit**

```bash
git add docs/evidence/params-speakers-2026-11-27.txt docs/protocol.md
git commit -m "docs: live read-only parameter dump"
```

---

### Task 8: Review gate before the first write

- [ ] **Step 1: STOP — show the user the write targets**

Show the output of `.venv/bin/python -m linuxblaster_control.tools.verify_feature --list` and explain:

- each test writes a few values, reads them back and restores the original
- `output` moves audio to the headphone output for a moment
- EQ tests go to +12 dB: no audio playing, or volume low

Continue only after explicit approval. If the user removes targets, delete them from `_ALL` in `write_targets.py`, run `.venv/bin/pytest -q`, and commit "chore(tools): trim write targets after review".

---

### Task 9: Live write tests and claims

Run each command from the repository root, after the user approved Task 8. Save every output as evidence.

- [ ] **Step 1: Simple switches and values**

```bash
.venv/bin/python -m linuxblaster_control.tools.verify_feature \
  crystalizer crystalizer_level eq_switch eq_preamp eq_62hz param_96_17 \
  noise_reduction noise_reduction_level dac_filter \
  | tee docs/evidence/write-tests-2026-11-27.txt
```

Expected: every write line ends in `ok`, every target ends with `restored: <original>`. A `MISMATCH` or a `device error` line (rejected write) is a result, not a failure: record it. The tool goes on with the next target after a rejected write.

- [ ] **Step 2: SBX master (claims 2, 3, 4, 6)**

```bash
.venv/bin/python -m linuxblaster_control.tools.verify_feature sbx_master \
  | tee docs/evidence/write-tests-sbx-2026-11-27.txt
```

Then check the notifications in the file: which parameters (96:00–06, 96:09) change when SBX goes on and off.

- [ ] **Step 3: Ask the user before the output test (claims 1 and 14)**

The output test moves audio to the headphones for about a second. Ask; run only on a yes:

```bash
.venv/bin/python -m linuxblaster_control.tools.verify_feature output \
  | tee docs/evidence/write-tests-output-2026-11-27.txt
```

Expected: the notifications show batched `11` reports (claim 14). Compare the parameter values in the headphone batch with `docs/evidence/params-speakers-2026-11-27.txt` (claim 1: settings per output).

- [ ] **Step 4: Record the results in `docs/protocol.md`**

Add a section `## Write tests 2026-11-27` with one row per target:

| Target | Address | Values written | Read back | Status | Evidence |

- `ok` for every value → status `verified` (write)
- otherwise → keep the old status and describe what happened

Then add a section `## Claims from the spec (§4.6)` with one row per claim 1–16: `confirmed` / `refuted` / `not tested yet (why)`, and the evidence file and line. Claims that need features without captures (5 Scout, 8 mic boost, 9 lighting, 10 recording source) are `not tested yet`.

- [ ] **Step 5: Run the full test suite**

Run: `.venv/bin/pytest -q`
Expected: 123 passed

- [ ] **Step 6: Commit**

```bash
git add docs/evidence docs/protocol.md
git commit -m "docs: live write tests and claim results"
```

---

## Done when

- `.venv/bin/pytest` passes (123 tests).
- `docs/protocol.md` has the parameter dump, write-test results and a claims table.
- Every write test restored its original value (or the mismatch is documented).
- Plan 3 can build the feature table from `docs/protocol.md` alone.
