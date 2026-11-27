# Plan 1: Foundation and Protocol Evidence — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Set up the Python project and build the tools that let us learn the G6 protocol from independent evidence: our own capture reader, hidraw discovery and I/O, and a read-only probe that only sends allow-listed queries. Finish with the first verified facts in `docs/protocol.md`.

**Architecture:** A plain Python package `linuxblaster_control`. Device access is stdlib only (`os`, `select`, sysfs). Evidence tools live in `linuxblaster_control/tools/` and are run with `python -m`. No Qt is used in this plan.

**Tech Stack:** Python 3.11+ (system has 3.14), pytest, stdlib only for runtime code.

**Spec:** `docs/superpowers/specs/2026-11-27-g6-control-design.md` (sections 1.1, 4, 5.1)

---

## Plan roadmap

The spec is split into plans that each produce working, testable software.

| Plan | Content | Depends on |
|---|---|---|
| **1 (this)** | Project skeleton, capture reader, hidraw discovery/I/O, read-only probe, first protocol facts | — |
| 2 | Protocol core: frames, verified feature table, write-verification tool, claims-to-test (§4.6) | 1 |
| 3 | Device worker, state, reconnect, ALSA mixer | 2 |
| 4 | AutoEq: DB builder, bundled DB, safe fetch, fuzzy search, preamp redistribution | 1 (independent of 2/3) |
| 5 | Profiles and profile format doc | 2 |
| 6 | UI: window, panes, EQ plot, AutoEq dialog | 3, 4, 5 |
| 7 | Tray, CLI, single instance, access setup | 6 |
| 8 | Packaging | 7 |
| 9 | Cold-boot investigation (and helper only if needed) | 3 |

## Safety rules for this plan

- Never run anything from `reference/`. Only read its `.pcapng` files as data, passing paths as arguments.
- The probe sends **only** entries from `docs/evidence/query_allowlist.txt`. The user reviews that file before the first live probe (Task 9).
- No writes that change device settings in this plan.

## Facts already verified (record them in Task 8)

| Fact | Evidence |
|---|---|
| G6 has two hidraw nodes; control interface has `HID_PHYS` ending in `/input4` | `/sys/class/hidraw/hidraw{1,2}/device/uevent`, 2026-11-27 |
| `HID_ID=0003:0000041E:00003256` | same |
| Report descriptor: vendor page 0xFF00, one 64-byte input report, one 64-byte output report, no report ID | `/sys/class/hidraw/hidraw2/device/report_descriptor` = `06 00 ff 09 01 a1 01 19 01 29 40 15 00 26 ff 00 75 08 95 40 81 00 19 01 29 40 91 00 c0` |
| Therefore: hidraw write = `0x00` + 64 bytes; hidraw read = 64 bytes | follows from the descriptor (no report ID) |
| Reference captures are usbmon captures, pcapng link type 220 | Interface Description Block in `sniffer/captures/set_sbx_on.pcapng` |
| ALSA card for the G6 is `card0`, `/proc/asound/card0/usbid` = `041e:3256`, id `G6` | `/proc/asound`, 2026-11-27 |

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml` | Package metadata, dev dependencies, pytest config |
| `linuxblaster_control/__init__.py` | Package marker |
| `linuxblaster_control/device/__init__.py` | Package marker |
| `linuxblaster_control/device/hidraw.py` | Find the G6 control node in sysfs; open it; write/read 64-byte reports |
| `linuxblaster_control/tools/__init__.py` | Package marker |
| `linuxblaster_control/tools/hexfmt.py` | Format a report as readable hex (shared by tools) |
| `linuxblaster_control/tools/pcapng.py` | Minimal pcapng reader (blocks → packets) |
| `linuxblaster_control/tools/usbmon.py` | Decode usbmon packet headers (link type 220) |
| `linuxblaster_control/tools/read_captures.py` | CLI: print USB packets from capture files |
| `linuxblaster_control/tools/allowlist.py` | Parse the query allowlist file |
| `linuxblaster_control/tools/probe.py` | CLI: send allow-listed queries, print replies |
| `packaging/70-linuxblaster-control.rules` | Our udev rule |
| `docs/evidence/captures/*.txt` | Decoded capture dumps (generated) |
| `docs/evidence/query_allowlist.txt` | Reviewed read-only queries |
| `docs/evidence/probe-2026-11-27.txt` | Live probe output |
| `docs/protocol.md` | Our protocol reference with evidence |
| `tests/...` | One test file per module |

---

### Task 1: Project skeleton

**Files:**
- Create: `pyproject.toml`
- Create: `linuxblaster_control/__init__.py`
- Create: `linuxblaster_control/device/__init__.py`
- Create: `linuxblaster_control/tools/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/test_package.py`
- Modify: `.gitignore`

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "linuxblaster-control"
version = "0.1.0"
description = "Control the Creative Sound BlasterX G6 on Linux"
requires-python = ">=3.11"
dependencies = ["PySide6>=6.5"]

[project.optional-dependencies]
dev = ["pytest>=8"]

[tool.setuptools.packages.find]
include = ["linuxblaster_control*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Create the package markers**

`linuxblaster_control/__init__.py`:

```python
"""Control the Creative Sound BlasterX G6 on Linux."""

__version__ = "0.1.0"
```

`linuxblaster_control/device/__init__.py`:

```python
"""Talking to the G6 hardware."""
```

`linuxblaster_control/tools/__init__.py`:

```python
"""Developer tools for learning and checking the G6 protocol."""
```

`tests/__init__.py`: empty file.

- [ ] **Step 3: Write the smoke test**

`tests/test_package.py`:

```python
import linuxblaster_control


def test_package_has_version():
    assert linuxblaster_control.__version__ == "0.1.0"
```

- [ ] **Step 4: Extend `.gitignore`**

Append these lines (keep the existing ones):

```
*.egg-info/
.pytest_cache/
```

- [ ] **Step 5: Create the virtualenv and install**

The venv sees system packages so it uses the system PySide6.

Run:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e ".[dev]"
```

Expected: ends with `Successfully installed linuxblaster-control-0.1.0 ...` and does not download PySide6.

- [ ] **Step 6: Run the test**

Run: `.venv/bin/pytest -v`
Expected: `tests/test_package.py::test_package_has_version PASSED`

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml linuxblaster_control tests .gitignore
git commit -m "chore: add Python project skeleton"
```

---

### Task 2: Hex formatting helper

Reports are 64 bytes and mostly zeros. Trailing zeros are hidden so dumps stay readable.

**Files:**
- Create: `linuxblaster_control/tools/hexfmt.py`
- Test: `tests/tools/__init__.py` (empty), `tests/tools/test_hexfmt.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_hexfmt.py`:

```python
from linuxblaster_control.tools.hexfmt import format_report


def test_trailing_zeros_are_summarised():
    assert format_report(b"\x5a\x06" + bytes(62)) == "5a 06 (+62 zeros)"


def test_no_trailing_zeros():
    assert format_report(b"\x01\x02") == "01 02"


def test_inner_zeros_are_kept():
    assert format_report(b"\x01\x00\x02\x00") == "01 00 02 (+1 zeros)"


def test_all_zeros():
    assert format_report(bytes(4)) == "(4 zeros)"


def test_empty():
    assert format_report(b"") == "(empty)"
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_hexfmt.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'linuxblaster_control.tools.hexfmt'`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/hexfmt.py`:

```python
"""Readable hex for HID reports."""


def format_report(data: bytes) -> str:
    """Hex bytes separated by spaces, with trailing zeros summarised.

    Reports are fixed-size and padded with zeros, so printing the padding
    only adds noise.
    """
    if not data:
        return "(empty)"
    trimmed = data.rstrip(b"\x00")
    zeros = len(data) - len(trimmed)
    if not trimmed:
        return f"({zeros} zeros)"
    text = trimmed.hex(" ")
    if zeros:
        text += f" (+{zeros} zeros)"
    return text
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/tools/test_hexfmt.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/hexfmt.py tests/tools
git commit -m "feat(tools): add hex formatting for reports"
```

---

### Task 3: pcapng reader

Reads only what we need: Section Header, Interface Description and Enhanced Packet blocks. All other block types are skipped. Format reference: the pcapng specification (IETF draft-ietf-opsawg-pcapng).

**Files:**
- Create: `linuxblaster_control/tools/pcapng.py`
- Test: `tests/tools/test_pcapng.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_pcapng.py`:

```python
import struct

import pytest

from linuxblaster_control.tools.pcapng import Packet, PcapngError, parse_packets


def block(block_type: int, body: bytes) -> bytes:
    body += b"\x00" * ((-len(body)) % 4)
    length = 12 + len(body)
    return struct.pack("<II", block_type, length) + body + struct.pack("<I", length)


def section_header() -> bytes:
    # byte-order magic, version 1.0, section length unknown (-1)
    return block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))


def interface(link_type: int) -> bytes:
    return block(0x00000001, struct.pack("<HHI", link_type, 0, 0))


def enhanced_packet(interface_id: int, data: bytes, timestamp: int = 0) -> bytes:
    header = struct.pack(
        "<IIIII",
        interface_id,
        timestamp >> 32,
        timestamp & 0xFFFFFFFF,
        len(data),
        len(data),
    )
    return block(0x00000006, header + data)


def test_reads_one_packet():
    raw = section_header() + interface(220) + enhanced_packet(0, b"\x01\x02\x03", 7)
    assert parse_packets(raw) == [Packet(link_type=220, timestamp=7, data=b"\x01\x02\x03")]


def test_skips_unknown_blocks():
    statistics_block = block(0x00000005, b"\x00" * 12)
    raw = section_header() + interface(220) + statistics_block + enhanced_packet(0, b"\xaa")
    assert [p.data for p in parse_packets(raw)] == [b"\xaa"]


def test_unknown_interface_is_an_error():
    raw = section_header() + enhanced_packet(0, b"\xaa")
    with pytest.raises(PcapngError, match="unknown interface"):
        parse_packets(raw)


def test_bad_byte_order_magic_is_an_error():
    raw = block(0x0A0D0D0A, struct.pack("<IHHq", 0x12345678, 1, 0, -1))
    with pytest.raises(PcapngError, match="byte-order"):
        parse_packets(raw)


def test_truncated_file_is_an_error():
    raw = section_header() + interface(220) + enhanced_packet(0, b"\xaa")
    with pytest.raises(PcapngError):
        parse_packets(raw[:-3])


def test_big_endian_section():
    def be_block(block_type: int, body: bytes) -> bytes:
        body += b"\x00" * ((-len(body)) % 4)
        length = 12 + len(body)
        return struct.pack(">II", block_type, length) + body + struct.pack(">I", length)

    raw = (
        be_block(0x0A0D0D0A, struct.pack(">IHHq", 0x1A2B3C4D, 1, 0, -1))
        + be_block(1, struct.pack(">HHI", 220, 0, 0))
        + be_block(6, struct.pack(">IIIII", 0, 0, 0, 1, 1) + b"\x55")
    )
    assert parse_packets(raw) == [Packet(link_type=220, timestamp=0, data=b"\x55")]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_pcapng.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/pcapng.py`:

```python
"""Minimal pcapng reader.

Only reads what we need for USB captures: Section Header, Interface
Description and Enhanced Packet blocks. Every other block is skipped.
"""

import struct
from dataclasses import dataclass
from pathlib import Path

SECTION_HEADER_BYTES = b"\x0a\x0d\x0d\x0a"
INTERFACE_DESCRIPTION = 0x00000001
ENHANCED_PACKET = 0x00000006
BYTE_ORDER_MAGIC = 0x1A2B3C4D


class PcapngError(Exception):
    """The data is not a pcapng file this reader understands."""


@dataclass(frozen=True)
class Packet:
    link_type: int
    timestamp: int  # raw units from the file; only used for ordering
    data: bytes


def read_packets(path: Path) -> list[Packet]:
    return parse_packets(Path(path).read_bytes())


def parse_packets(raw: bytes) -> list[Packet]:
    packets: list[Packet] = []
    link_types: list[int] = []
    endian = "<"
    offset = 0

    while offset < len(raw):
        if offset + 12 > len(raw):
            raise PcapngError(f"truncated block header at offset {offset}")

        # The section header's type reads the same in both byte orders,
        # and its body tells us the byte order for the whole section.
        if raw[offset : offset + 4] == SECTION_HEADER_BYTES:
            endian = _section_byte_order(raw, offset)
            link_types = []  # interface ids start again in each section

        block_type, block_length = struct.unpack_from(endian + "II", raw, offset)
        if block_length < 12 or block_length % 4 or offset + block_length > len(raw):
            raise PcapngError(f"bad block length {block_length} at offset {offset}")

        body = raw[offset + 8 : offset + block_length - 4]
        if block_type == INTERFACE_DESCRIPTION:
            (link_type,) = struct.unpack_from(endian + "H", body, 0)
            link_types.append(link_type)
        elif block_type == ENHANCED_PACKET:
            packets.append(_enhanced_packet(body, endian, link_types))

        offset += block_length

    return packets


def _section_byte_order(raw: bytes, offset: int) -> str:
    magic = raw[offset + 8 : offset + 12]
    if magic == struct.pack("<I", BYTE_ORDER_MAGIC):
        return "<"
    if magic == struct.pack(">I", BYTE_ORDER_MAGIC):
        return ">"
    raise PcapngError(f"unknown byte-order magic at offset {offset}")


def _enhanced_packet(body: bytes, endian: str, link_types: list[int]) -> Packet:
    if len(body) < 20:
        raise PcapngError("truncated enhanced packet block")
    interface_id, ts_high, ts_low, captured_length, _original_length = struct.unpack_from(
        endian + "IIIII", body, 0
    )
    if interface_id >= len(link_types):
        raise PcapngError(f"packet refers to unknown interface {interface_id}")
    data = body[20 : 20 + captured_length]
    if len(data) != captured_length:
        raise PcapngError("truncated packet data")
    return Packet(link_types[interface_id], (ts_high << 32) | ts_low, data)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/tools/test_pcapng.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/pcapng.py tests/tools/test_pcapng.py
git commit -m "feat(tools): add minimal pcapng reader"
```

---

### Task 4: usbmon packet decoder

Link type 220 (`LINKTYPE_USB_LINUX_MMAPPED`): every packet starts with the kernel's 64-byte `struct usbmon_packet` header (see the kernel's `Documentation/usb/usbmon.rst`), followed by the captured data. Little-endian, because the capture host is x86.

Header fields in order: `id u64, type u8, xfer_type u8, epnum u8, devnum u8, busnum u16, flag_setup s8, flag_data s8, ts_sec s64, ts_usec s32, status s32, length u32, len_cap u32, setup 8 bytes, interval s32, start_frame s32, xfer_flags u32, ndesc u32`.

**Files:**
- Create: `linuxblaster_control/tools/usbmon.py`
- Test: `tests/tools/test_usbmon.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_usbmon.py`:

```python
import pytest

from linuxblaster_control.tools.usbmon import HEADER, UsbPacket, decode


def raw_packet(
    *,
    event=b"S",
    xfer_type=1,
    endpoint=0x04,
    device=3,
    bus=5,
    flag_setup=b"-",
    status=0,
    setup=bytes(8),
    data=b"",
) -> bytes:
    header = HEADER.pack(
        1,                      # id
        event[0],               # type
        xfer_type,              # xfer_type
        endpoint,               # epnum
        device,                 # devnum
        bus,                    # busnum
        flag_setup[0] if flag_setup else 0,  # flag_setup: 0 means setup present
        0,                      # flag_data
        0,                      # ts_sec
        0,                      # ts_usec
        status,                 # status
        len(data),              # length
        len(data),              # len_cap
        setup,                  # setup
        0, 0, 0, 0,             # interval, start_frame, xfer_flags, ndesc
    )
    return header + data


def test_header_is_64_bytes():
    assert HEADER.size == 64


def test_interrupt_out_submit():
    packet = decode(raw_packet(data=b"\x5a\x06"))
    assert packet == UsbPacket(
        event="S",
        transfer="interrupt",
        endpoint=0x04,
        bus=5,
        device=3,
        status=0,
        setup=None,
        data=b"\x5a\x06",
    )
    assert packet.direction == "OUT"


def test_interrupt_in_complete():
    packet = decode(raw_packet(event=b"C", endpoint=0x84, data=b"\x5a"))
    assert packet.event == "C"
    assert packet.direction == "IN"


def test_control_submit_keeps_setup_bytes():
    setup = bytes([0x21, 0x09, 0x00, 0x02, 0x04, 0x00, 0x40, 0x00])
    packet = decode(raw_packet(xfer_type=2, endpoint=0x00, flag_setup=b"\x00", setup=setup))
    assert packet.transfer == "control"
    assert packet.setup == setup


def test_too_short_is_an_error():
    with pytest.raises(ValueError, match="too short"):
        decode(b"\x00" * 10)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_usbmon.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/usbmon.py`:

```python
"""Decode Linux usbmon packets (pcap link type 220).

Each packet starts with the kernel's 64-byte `struct usbmon_packet`
header, followed by the captured data.
"""

import struct
from dataclasses import dataclass

LINKTYPE_USB_LINUX_MMAPPED = 220

# id, type, xfer_type, epnum, devnum, busnum, flag_setup, flag_data,
# ts_sec, ts_usec, status, length, len_cap, setup,
# interval, start_frame, xfer_flags, ndesc
HEADER = struct.Struct("<QBBBBHbbqiiII8siiII")

TRANSFER_TYPES = {0: "iso", 1: "interrupt", 2: "control", 3: "bulk"}


@dataclass(frozen=True)
class UsbPacket:
    event: str  # "S" submit, "C" complete, "E" error
    transfer: str  # "iso", "interrupt", "control", "bulk"
    endpoint: int  # including the direction bit, e.g. 0x84
    bus: int
    device: int
    status: int
    setup: bytes | None  # 8 setup bytes for control submits, else None
    data: bytes

    @property
    def direction(self) -> str:
        return "IN" if self.endpoint & 0x80 else "OUT"


def decode(raw: bytes) -> UsbPacket:
    if len(raw) < HEADER.size:
        raise ValueError(f"usbmon packet too short: {len(raw)} bytes")

    (
        _id, event, xfer_type, endpoint, device, bus,
        flag_setup, _flag_data, _ts_sec, _ts_usec, status,
        _length, captured_length, setup,
        _interval, _start_frame, _xfer_flags, _ndesc,
    ) = HEADER.unpack_from(raw, 0)

    return UsbPacket(
        event=chr(event),
        transfer=TRANSFER_TYPES.get(xfer_type, f"type{xfer_type}"),
        endpoint=endpoint,
        bus=bus,
        device=device,
        status=status,
        # usbmon sets flag_setup to 0 when the setup bytes are valid
        setup=setup if flag_setup == 0 else None,
        data=raw[HEADER.size : HEADER.size + captured_length],
    )
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/tools/test_usbmon.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/usbmon.py tests/tools/test_usbmon.py
git commit -m "feat(tools): decode usbmon packet headers"
```

---

### Task 5: `read_captures` CLI

Prints a device summary (so we can see which bus/device number is the G6) and then every packet that carries data.

**Files:**
- Create: `linuxblaster_control/tools/read_captures.py`
- Test: `tests/tools/test_read_captures.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_read_captures.py`:

```python
from linuxblaster_control.tools.read_captures import format_packet, summarise_devices
from linuxblaster_control.tools.usbmon import UsbPacket


def packet(**changes) -> UsbPacket:
    fields = dict(
        event="S",
        transfer="interrupt",
        endpoint=0x04,
        bus=5,
        device=3,
        status=0,
        setup=None,
        data=b"\x5a\x06" + bytes(62),
    )
    fields.update(changes)
    return UsbPacket(**fields)


def test_format_interrupt_packet():
    line = format_packet(12, packet())
    assert line == "   12 S OUT interrupt 5:3 ep=0x04 len=64: 5a 06 (+62 zeros)"


def test_format_control_packet_shows_setup():
    setup = bytes([0x21, 0x09, 0x00, 0x02, 0x04, 0x00, 0x40, 0x00])
    line = format_packet(1, packet(transfer="control", endpoint=0x00, setup=setup, data=b""))
    assert line == "    1 S OUT control   5:3 ep=0x00 setup=21 09 00 02 04 00 40 00 len=0: (empty)"


def test_summarise_devices_counts_packets_per_device():
    packets = [packet(), packet(), packet(device=7, endpoint=0x81)]
    assert summarise_devices(packets) == ["5:3  2 packets  endpoints 0x04", "5:7  1 packets  endpoints 0x81"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_read_captures.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/read_captures.py`:

```python
"""Print USB packets from usbmon pcapng captures.

Usage:
    python -m linuxblaster_control.tools.read_captures [--device BUS:DEV] FILE...

Captures are read as data only. Nothing in them is executed.
"""

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from linuxblaster_control.tools.hexfmt import format_report
from linuxblaster_control.tools.pcapng import PcapngError, read_packets
from linuxblaster_control.tools.usbmon import LINKTYPE_USB_LINUX_MMAPPED, UsbPacket, decode


def format_packet(index: int, packet: UsbPacket) -> str:
    setup = f"setup={packet.setup.hex(' ')} " if packet.setup is not None else ""
    return (
        f"{index:5d} {packet.event} {packet.direction:3} {packet.transfer:9} "
        f"{packet.bus}:{packet.device} ep=0x{packet.endpoint:02x} "
        f"{setup}len={len(packet.data)}: {format_report(packet.data)}"
    )


def summarise_devices(packets: list[UsbPacket]) -> list[str]:
    counts: dict[tuple[int, int], int] = defaultdict(int)
    endpoints: dict[tuple[int, int], set[int]] = defaultdict(set)
    for packet in packets:
        key = (packet.bus, packet.device)
        counts[key] += 1
        endpoints[key].add(packet.endpoint)
    lines = []
    for key in sorted(counts):
        endpoint_list = " ".join(f"0x{e:02x}" for e in sorted(endpoints[key]))
        lines.append(f"{key[0]}:{key[1]}  {counts[key]} packets  endpoints {endpoint_list}")
    return lines


def load_usb_packets(path: Path) -> list[UsbPacket]:
    return [
        decode(packet.data)
        for packet in read_packets(path)
        if packet.link_type == LINKTYPE_USB_LINUX_MMAPPED
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print USB packets from usbmon captures.")
    parser.add_argument("--device", help="only show this device, as BUS:DEV (e.g. 3:5)")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)

    for path in args.files:
        try:
            packets = load_usb_packets(path)
        except (OSError, PcapngError, ValueError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            return 1

        print(f"== {path.name}")
        print("devices:")
        for line in summarise_devices(packets):
            print(f"  {line}")
        print("packets with data or setup:")
        for index, packet in enumerate(packets):
            if args.device and f"{packet.bus}:{packet.device}" != args.device:
                continue
            if packet.data or packet.setup is not None:
                print(format_packet(index, packet))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/tools/test_read_captures.py -v`
Expected: 3 passed

- [ ] **Step 5: Smoke-run against one real capture**

Run (passes the capture path as data; nothing from `reference/` is executed):

```bash
.venv/bin/python -m linuxblaster_control.tools.read_captures \
  reference/linuxblaster_control-master/sniffer/captures/set_sbx_on.pcapng | head -40
```

Expected: a `devices:` summary and packet lines, no traceback.

- [ ] **Step 6: Commit**

```bash
git add linuxblaster_control/tools/read_captures.py tests/tools/test_read_captures.py
git commit -m "feat(tools): add read_captures CLI"
```

---

### Task 6: hidraw discovery and report I/O

**Files:**
- Create: `linuxblaster_control/device/hidraw.py`
- Test: `tests/device/__init__.py` (empty), `tests/device/test_hidraw.py`

- [ ] **Step 1: Write the failing tests**

`tests/device/test_hidraw.py`:

```python
import os
from pathlib import Path

import pytest

from linuxblaster_control.device.hidraw import (
    REPORT_SIZE,
    HidrawDevice,
    find_control_node,
)

G6 = "HID_ID=0003:0000041E:00003256\n"


def fake_hidraw(root: Path, name: str, uevent: str) -> None:
    device = root / name / "device"
    device.mkdir(parents=True)
    (device / "uevent").write_text(uevent)


def test_finds_the_control_interface(tmp_path):
    fake_hidraw(tmp_path, "hidraw0", "HID_ID=0003:0000046D:0000C52B\nHID_PHYS=usb-x/input2\n")
    fake_hidraw(tmp_path, "hidraw1", G6 + "HID_PHYS=usb-0000:10:00.0-1.1/input3\n")
    fake_hidraw(tmp_path, "hidraw2", G6 + "HID_PHYS=usb-0000:10:00.0-1.1/input4\n")
    assert find_control_node(tmp_path, Path("/dev")) == Path("/dev/hidraw2")


def test_hid_id_case_does_not_matter(tmp_path):
    fake_hidraw(tmp_path, "hidraw5", "HID_ID=0003:0000041e:00003256\nHID_PHYS=usb-1/input4\n")
    assert find_control_node(tmp_path, Path("/dev")) == Path("/dev/hidraw5")


def test_returns_none_without_g6(tmp_path):
    fake_hidraw(tmp_path, "hidraw1", G6 + "HID_PHYS=usb-1/input3\n")
    assert find_control_node(tmp_path, Path("/dev")) is None


def test_missing_sysfs_dir_means_not_found(tmp_path):
    assert find_control_node(tmp_path / "missing", Path("/dev")) is None


def test_write_prefixes_report_id_and_pads():
    read_end, write_end = os.pipe()
    with HidrawDevice(write_end) as device:
        device.write_report(b"\x5a\x06")
    assert os.read(read_end, 100) == b"\x00\x5a\x06" + bytes(62)
    os.close(read_end)


def test_write_rejects_oversized_payload():
    read_end, write_end = os.pipe()
    with HidrawDevice(write_end) as device:
        with pytest.raises(ValueError):
            device.write_report(bytes(REPORT_SIZE + 1))
    os.close(read_end)


def test_read_returns_report_or_none_on_timeout():
    read_end, write_end = os.pipe()
    with HidrawDevice(read_end) as device:
        assert device.read_report(timeout=0.01) is None
        os.write(write_end, bytes(range(64)))
        assert device.read_report(timeout=0.1) == bytes(range(64))
    os.close(write_end)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/device/test_hidraw.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/device/hidraw.py`:

```python
"""Find and talk to the G6's HID control interface through hidraw.

Verified from the device's report descriptor: one 64-byte input report and
one 64-byte output report, without a report ID. hidraw therefore expects a
leading 0x00 on writes and returns plain 64-byte reports on reads.
"""

import os
import select
from pathlib import Path

G6_HID_ID = "0003:0000041E:00003256"
# The G6 has two HID interfaces. Only interface 4 is the control interface.
# The interface number isn't in the uevent, but HID_PHYS ends in /inputN.
CONTROL_PHYS_SUFFIX = "/input4"
REPORT_SIZE = 64
NO_REPORT_ID = b"\x00"

SYSFS_HIDRAW = Path("/sys/class/hidraw")
DEV = Path("/dev")


def find_control_node(sysfs_root: Path = SYSFS_HIDRAW, dev_root: Path = DEV) -> Path | None:
    """Path of the G6 control node (e.g. /dev/hidraw2), or None if absent."""
    if not sysfs_root.is_dir():
        return None
    for entry in sorted(sysfs_root.iterdir()):
        uevent = _read_uevent(entry / "device" / "uevent")
        is_g6 = uevent.get("HID_ID", "").upper() == G6_HID_ID
        is_control = uevent.get("HID_PHYS", "").endswith(CONTROL_PHYS_SUFFIX)
        if is_g6 and is_control:
            return dev_root / entry.name
    return None


def _read_uevent(path: Path) -> dict[str, str]:
    try:
        text = path.read_text()
    except OSError:
        return {}
    fields = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        fields[key] = value
    return fields


class HidrawDevice:
    """A hidraw file descriptor that sends and receives 64-byte reports."""

    def __init__(self, fd: int):
        self.fd = fd

    @classmethod
    def open(cls, path: Path) -> "HidrawDevice":
        """Open read/write. Raises PermissionError without the udev rule."""
        return cls(os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC))

    def write_report(self, payload: bytes) -> None:
        if len(payload) > REPORT_SIZE:
            raise ValueError(f"report payload is {len(payload)} bytes, max {REPORT_SIZE}")
        padded = payload + bytes(REPORT_SIZE - len(payload))
        os.write(self.fd, NO_REPORT_ID + padded)

    def read_report(self, timeout: float) -> bytes | None:
        """Next report, or None if nothing arrives within `timeout` seconds."""
        readable, _, _ = select.select([self.fd], [], [], timeout)
        if not readable:
            return None
        return os.read(self.fd, REPORT_SIZE)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __enter__(self) -> "HidrawDevice":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device/test_hidraw.py -v`
Expected: 7 passed

- [ ] **Step 5: Check discovery against the real system (read-only)**

Run: `.venv/bin/python -c "from linuxblaster_control.device.hidraw import find_control_node; print(find_control_node())"`
Expected: `/dev/hidraw2` (or whichever node has `HID_PHYS` ending in `/input4`)

- [ ] **Step 6: Commit**

```bash
git add linuxblaster_control/device/hidraw.py tests/device
git commit -m "feat(device): find G6 control node and do report I/O"
```

---

### Task 7: Query allowlist parser

The probe may only send queries that a human reviewed. Each entry names its evidence.

File format, one entry per line, `#` starts a comment:

```
name | hex bytes of the payload (max 64, zero-padded) | evidence
```

**Files:**
- Create: `linuxblaster_control/tools/allowlist.py`
- Test: `tests/tools/test_allowlist.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_allowlist.py`:

```python
import pytest

from linuxblaster_control.tools.allowlist import AllowlistError, Query, parse_allowlist, select_queries


def test_parses_entries_and_skips_comments():
    text = """
    # comment
    ping | 5a 06 | sbc_startup-01 #12

    serial | 5a 10 00 | sbc_startup-01 #20
    """
    assert parse_allowlist(text) == [
        Query("ping", b"\x5a\x06", "sbc_startup-01 #12"),
        Query("serial", b"\x5a\x10\x00", "sbc_startup-01 #20"),
    ]


@pytest.mark.parametrize(
    "line, message",
    [
        ("ping | 5a 06", "expected"),
        ("ping | 5a 06 |", "expected"),
        ("ping | zz | ev", "invalid hex"),
        ("ping | " + "00 " * 65 + "| ev", "longer than 64"),
    ],
)
def test_rejects_bad_lines(line, message):
    with pytest.raises(AllowlistError, match=message):
        parse_allowlist(line)


def test_rejects_duplicate_names():
    with pytest.raises(AllowlistError, match="duplicate"):
        parse_allowlist("a | 01 | ev\na | 02 | ev")


def test_select_all_when_no_names_given():
    queries = parse_allowlist("a | 01 | ev\nb | 02 | ev")
    assert select_queries(queries, []) == queries


def test_select_by_name_and_refuse_unknown():
    queries = parse_allowlist("a | 01 | ev\nb | 02 | ev")
    assert [q.name for q in select_queries(queries, ["b"])] == ["b"]
    with pytest.raises(AllowlistError, match="not in the allowlist: c"):
        select_queries(queries, ["c"])
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_allowlist.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/allowlist.py`:

```python
"""The list of reviewed, read-only queries the probe is allowed to send."""

from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.device.hidraw import REPORT_SIZE


class AllowlistError(Exception):
    """The allowlist file is malformed, or a query isn't in it."""


@dataclass(frozen=True)
class Query:
    name: str
    payload: bytes
    evidence: str


def load_allowlist(path: Path) -> list[Query]:
    return parse_allowlist(Path(path).read_text())


def parse_allowlist(text: str) -> list[Query]:
    queries: list[Query] = []
    seen: set[str] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        query = _parse_line(number, line)
        if query.name in seen:
            raise AllowlistError(f"line {number}: duplicate name {query.name!r}")
        seen.add(query.name)
        queries.append(query)
    return queries


def _parse_line(number: int, line: str) -> Query:
    parts = [part.strip() for part in line.split("|")]
    if len(parts) != 3 or not all(parts):
        raise AllowlistError(f"line {number}: expected 'name | hex bytes | evidence'")
    name, hex_text, evidence = parts
    try:
        payload = bytes.fromhex(hex_text)
    except ValueError:
        raise AllowlistError(f"line {number}: invalid hex {hex_text!r}") from None
    if len(payload) > REPORT_SIZE:
        raise AllowlistError(f"line {number}: payload longer than {REPORT_SIZE} bytes")
    return Query(name, payload, evidence)


def select_queries(queries: list[Query], names: list[str]) -> list[Query]:
    """The queries with the given names, or all of them if no names are given."""
    if not names:
        return queries
    by_name = {query.name: query for query in queries}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        raise AllowlistError(f"not in the allowlist: {', '.join(unknown)}")
    return [by_name[name] for name in names]
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/tools/test_allowlist.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/allowlist.py tests/tools/test_allowlist.py
git commit -m "feat(tools): parse the reviewed query allowlist"
```

---

### Task 8: Probe CLI

> Revised after code review: see commit 8c42513; the code in this task is the pre-review version.

**Files:**
- Create: `linuxblaster_control/tools/probe.py`
- Test: `tests/tools/test_probe.py`

- [ ] **Step 1: Write the failing tests**

The device is faked with a small object that hands out queued reports and then times out.

`tests/tools/test_probe.py`:

```python
from linuxblaster_control.tools.probe import collect_replies


class FakeDevice:
    """Hands out queued reports, then times out."""

    def __init__(self, reports):
        self.reports = list(reports)

    def read_report(self, timeout):
        return self.reports.pop(0) if self.reports else None


def test_collect_replies_stops_when_quiet():
    device = FakeDevice([b"\x01", b"\x02"])
    assert collect_replies(device, quiet_time=0.0) == [b"\x01", b"\x02"]


def test_collect_replies_has_an_upper_limit():
    device = FakeDevice([b"\x01"] * 100)
    assert len(collect_replies(device, quiet_time=0.0, max_reports=5)) == 5
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_probe.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/probe.py`:

```python
"""Send reviewed read-only queries to the G6 and print the replies.

Usage (from the repository root):
    python -m linuxblaster_control.tools.probe [--allowlist FILE] [NAME ...]

Only entries in the allowlist can be sent. The allowlist must contain
read-only queries only; it is reviewed by a human before use.
"""

import argparse
import sys
from pathlib import Path

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.tools.allowlist import AllowlistError, load_allowlist, select_queries
from linuxblaster_control.tools.hexfmt import format_report

DEFAULT_ALLOWLIST = Path("docs/evidence/query_allowlist.txt")


def collect_replies(device, quiet_time: float = 0.3, max_reports: int = 50) -> list[bytes]:
    """Read reports until none arrives for `quiet_time` seconds."""
    replies = []
    while len(replies) < max_reports:
        report = device.read_report(timeout=quiet_time)
        if report is None:
            break
        replies.append(report)
    return replies


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send allow-listed queries to the G6.")
    parser.add_argument("--allowlist", type=Path, default=DEFAULT_ALLOWLIST)
    parser.add_argument("names", nargs="*", help="queries to send (default: all)")
    args = parser.parse_args(argv)

    try:
        queries = select_queries(load_allowlist(args.allowlist), args.names)
    except (OSError, AllowlistError) as error:
        print(f"allowlist: {error}", file=sys.stderr)
        return 1

    node = find_control_node()
    if node is None:
        print("No Sound BlasterX G6 found.", file=sys.stderr)
        return 1

    try:
        device = HidrawDevice.open(node)
    except PermissionError:
        print(f"No permission to open {node}. Install the udev rule first.", file=sys.stderr)
        return 1

    with device:
        # Throw away anything the device sent before we started.
        collect_replies(device, quiet_time=0.05)
        for query in queries:
            device.write_report(query.payload)
            print(f"> {query.name}: {format_report(query.payload)}")
            for reply in collect_replies(device):
                print(f"< {format_report(reply)}")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -v`
Expected: all tests pass (1 + 5 + 6 + 5 + 3 + 7 + 8 + 2 = 37 passed)

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/probe.py tests/tools/test_probe.py
git commit -m "feat(tools): add read-only probe CLI"
```

---

### Task 9: Decode the reference captures and start `docs/protocol.md`

This is analysis work. Its output is documentation, not code.

**Files:**
- Create: `docs/evidence/captures/<capture name>.txt` (one per capture)
- Create: `docs/protocol.md`
- Create: `docs/evidence/query_allowlist.txt`

- [ ] **Step 1: Decode every capture to text**

```bash
mkdir -p docs/evidence/captures
for f in reference/linuxblaster_control-master/sniffer/captures/*.pcapng; do
  .venv/bin/python -m linuxblaster_control.tools.read_captures "$f" \
    > "docs/evidence/captures/$(basename "$f" .pcapng).txt"
done
ls docs/evidence/captures | wc -l
```

Expected: `42` files, no errors on stderr.

- [ ] **Step 2: Identify the G6 in the captures**

In `docs/evidence/captures/sbc_startup-01.txt`, read the `devices:` summary. The G6 is the device whose 64-byte interrupt packets go to an OUT endpoint and come back from an IN endpoint (interface 4 of the G6). Write down its `bus:device` and both endpoint numbers.

- [ ] **Step 3: Write `docs/protocol.md`**

Start the file with the facts from "Facts already verified" at the top of this plan, then add what the captures show. Use this structure:

```markdown
# G6 HID protocol (our own reference)

Status values: verified / capture-derived / experimental / unknown.
Evidence: live read, capture name + packet index, write test.

## Transport
(the verified facts table from Plan 1)

## Frame layout
| Byte | Meaning | Status | Evidence |
(fill from the captures: which byte is constant, which is the command, which is a length)

## Commands seen in captures
| Command byte | Direction | What it seems to do | Read-only? | Status | Evidence |
(one row per distinct command byte seen in sbc_startup-01 and the set_* captures)

## Open questions
(anything unclear)
```

Rules for this step:

- A row is `capture-derived` at most. Nothing is `verified` until the live probe or a write test confirms it.
- Mark a command **read-only** only if the official software sends it at startup (`sbc_startup-01`) before any user action, and the captures show no setting changing as a result. Commands that appear in `set_*` captures right before a setting changes are **not** read-only.

- [ ] **Step 4: Write the allowlist**

`docs/evidence/query_allowlist.txt`: header comment, then one line per read-only command from Step 3, copying the exact payload bytes from the capture:

```
# Reviewed read-only queries for tools/probe.py.
# Format: name | payload hex (max 64 bytes) | evidence (capture + packet index)
# Only commands the official software sends at startup without changing settings.
```

- [ ] **Step 5: Commit**

```bash
git add docs/evidence docs/protocol.md
git commit -m "docs: decode captures and draft protocol reference"
```

---

### Task 10: Review gate and udev rule

The user reviews the allowlist and installs our udev rule. Both need a human.

**Files:**
- Create: `packaging/70-linuxblaster-control.rules`

- [ ] **Step 1: Write the rule**

`packaging/70-linuxblaster-control.rules`:

```
# Give the logged-in local user access to the Sound BlasterX G6 HID control interface.
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="041e", ATTRS{idProduct}=="3256", TAG+="uaccess"
```

- [ ] **Step 2: Commit**

```bash
git add packaging/70-linuxblaster-control.rules
git commit -m "feat(packaging): add uaccess udev rule for the G6"
```

- [ ] **Step 3: STOP — ask the user to review**

Show the user `docs/evidence/query_allowlist.txt` and the matching rows in `docs/protocol.md`. Continue only after explicit approval of the allowlist.

- [ ] **Step 4: Pin the reviewed allowlist hash**

After approval, run `sha256sum docs/evidence/query_allowlist.txt` and set `REVIEWED_ALLOWLIST_SHA256` in `linuxblaster_control/tools/probe.py` to that hash. The probe refuses to send anything until this is set and while the file differs from it.

```bash
git add linuxblaster_control/tools/probe.py
git commit -m "chore(probe): pin reviewed allowlist hash"
```

- [ ] **Step 5: Ask the user to install the rule**

The user runs (with `!` in Claude Code so the output is visible). Replace `hidraw1`/`hidraw2` with the two G6 nodes if they differ (check `HID_ID` in each `/sys/class/hidraw/*/device/uevent`):

```bash
sudo install -m 644 packaging/70-linuxblaster-control.rules /etc/udev/rules.d/70-linuxblaster-control.rules
sudo udevadm control --reload
sudo udevadm trigger --action=change /sys/class/hidraw/hidraw1 /sys/class/hidraw/hidraw2
```

- [ ] **Step 6: Check access**

Run: `ls -l /dev/hidraw2 && getfacl -p /dev/hidraw2 | grep user:`
Expected: an ACL entry `user:<login>:rw-`.

---

### Task 11: Live probe and first verified facts

- [ ] **Step 1: Run the probe**

```bash
.venv/bin/python -m linuxblaster_control.tools.probe --all | tee docs/evidence/probe-2026-11-27.txt
```

Expected: one `>` line per allowlist entry, each followed by `<` reply lines. No traceback.

- [ ] **Step 2: Mask the serial number**

If any reply contains the serial number (compare with `HID_UNIQ` in `/sys/class/hidraw/hidraw2/device/uevent`), replace those bytes in `docs/evidence/probe-2026-11-27.txt` with `xx`.

- [ ] **Step 3: Update `docs/protocol.md`**

For each command where the live reply matches the capture's reply format, change its status to `verified` and add `live read 2026-11-27` to its evidence. Record any difference from the captures under "Open questions".

- [ ] **Step 4: Run the full test suite**

Run: `.venv/bin/pytest -v`
Expected: 50 passed

- [ ] **Step 5: Commit**

```bash
git add docs/protocol.md docs/evidence/probe-2026-11-27.txt
git commit -m "docs: record first live-verified protocol facts"
```

---

## Done when

- `.venv/bin/pytest` passes (50 tests).
- `docs/evidence/captures/` has a decoded dump of every reference capture.
- `docs/protocol.md` documents the transport, the frame layout and the commands, each with status and evidence.
- At least the ping/identify-type queries are `verified` from a live probe.
- Plan 2 can be written from `docs/protocol.md` alone, without reading reference code.
