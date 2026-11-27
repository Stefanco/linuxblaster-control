# Documentation

## For users

- [README](../README.md) — what the app does, installing (Arch, Debian/Ubuntu,
  Fedora, NixOS, AppImage), access, command line, the cold-boot fix.
- [User guide](user-guide.md) — every page of the window, AutoEq, profiles,
  the tray, and what to do when something is wrong.

## For developers

- [Design](superpowers/specs/2026-11-27-g6-control-design.md) — the spec:
  architecture, components, safety rules, packaging, cold boot.
- [Protocol](protocol.md) — everything verified about the G6: HID frames and
  commands, parameters, the ALSA mixer controls, open questions.
- [Profile format](profile-format.md) — the profile JSON, compatible with the
  original *linuxblaster_control* app.
- [Plans](superpowers/plans/) — the step-by-step implementation plans 1–9
  (incl. 3b, 6a–c, 8b), in the order they were built.

## Evidence

[evidence/](evidence/) holds the raw results everything above is based on:
read-only probes and parameter dumps, the write tests, the listening tests
that identified each effect by ear, live checks of the app, and the cold-boot
analysis ([coldboot-2026-11-27.md](evidence/coldboot-2026-11-27.md)).
`evidence/captures/` are USB captures of the official software, used as data
only.

## Screenshots

[images/](images/) is made with
`QT_QPA_PLATFORM=offscreen python -m linuxblaster_control.tools.screenshot docs/images/window-sbx-eq.png --pane 0`
(panes 0–3; sample values, no device needed). Set `XDG_DATA_HOME` and
`XDG_CONFIG_HOME` to an empty folder so your own presets don't show up.
