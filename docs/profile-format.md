# Profile file format

Compatible with the Linuxblaster Control reference app's profiles (same folder, ids and value scales).

```json
{
  "features": [
    {"id": "SbxMaster", "value": 1.0},
    {"id": "Eq62Hz", "value": 3.0},
    {"id": "VoiceClarityNoiseReduction", "value": null}
  ]
}
```

- Folder: `$XDG_DATA_HOME/linuxblaster/profiles/` (default `~/.local/share/linuxblaster/profiles/`); the path of the last loaded or saved profile is in `$XDG_DATA_HOME/linuxblaster/last_profile`.
- `value` is a number, or `null` when it couldn't be read.
- Saving writes a temporary file, syncs it, then renames it over the target, so a profile is never half written. Saved files get mode `0o644` (like the reference app's files; profiles are not secret).
- Mixer volumes are compared with a tolerance of half a step (0.5 dB), because ALSA snaps them to its steps.
- Value scales in the file:

| Kind | File value | Our value |
|---|---|---|
| switches | 0.0 / 1.0 | same (device float), mixer switches as bool |
| effect levels | 0.0–1.0 | same |
| EQ preamp / bands | dB | same |
| Surround distance | 10–300 | same |
| `VoiceClarityNoiseReduction` | device value × 2 | device value |
| `DacFilter` | filter code − 1 (0 = fast minimum phase) | filter code |
| mixer volumes | fraction 0–1 of the volume range | dB (range from the mixer) |
| `CaptureSource` | item index | same |

- `Output`, `SpeakerSwitch`, `SpeakerVolume` are never stored (the reference leaves them out too).
- The reference rejects a whole file if it contains an id it doesn't know. So we **write only ids from the table below**, and when **reading** we skip unknown or unsupported ids with a warning.

Mapping (our key ↔ file id). Supported now:

| Our key | File id |
|---|---|
| `sbx` (status) | `SbxMaster` |
| `scout` (status, read-only) | `ScoutMode` |
| `dac_filter` | `DacFilter` |
| `surround`, `surround_level`, `surround_distance` | `SurroundToggle`, `SurroundLevel`, `SurroundDistance` |
| `dialog_plus`, `dialog_plus_level` | `DialogPlusToggle`, `DialogPlusLevel` |
| `smart_volume`, `smart_volume_level` | `SmartVolToggle`, `SmartVolLevel` |
| `crystalizer`, `crystalizer_level` | `CrystalizerToggle`, `CrystalizerLevel` |
| `bass`, `bass_level` | `BassToggle`, `BassLevel` |
| `eq`, `eq_preamp` | `EqToggle`, `EqPreAmp` |
| `eq_31hz` … `eq_16khz` | `Eq31Hz` … `Eq16kHz` |
| `noise_reduction`, `noise_reduction_level` | `VoiceClarityToggle`, `VoiceClarityNoiseReduction` |
| `monitor_line_in_switch/_volume` … | `MonitorLineInSwitch/Volume`, `MonitorMicSwitch/Volume`, `MonitorSpdifSwitch/Volume` |
| `record_line_in_switch/_volume` … | `RecordLineInSwitch/Volume`, `RecordMicSwitch/Volume`, `RecordSpdifSwitch/Volume`, `RecordWhatUHearSwitch/Volume` |
| `capture_source` | `CaptureSource` |

Known to the reference but not supported yet (skipped with a warning when loading, never written): `SmartVolMode`, `AcousticEchoCancellation`, `RecordingSmartVolToggle`, `MicEqToggle`, `MicEqBand1`–`8`, `MicBoost`, `Decoder`, `LightingToggle`, `LightingColor`. Never stored: `Output`, `SpeakerSwitch`, `SpeakerVolume`. Not in the reference, so never stored: Direct Mode (`clock_source`).

