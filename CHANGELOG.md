# Changelog

## 0.1.2 — 2026-11-27

- Packages for Debian 13 / Ubuntu 25.04+, Fedora, NixOS (flake with a module)
  and an AppImage, each built and checked in a clean container.
- Hidden `--self-test` for package checks (never touches the G6).
- Fixed: the mixer code didn't import on Python 3.11–3.13.
- Fixed: "Start at log-in" from an AppImage pointed to its temporary mount.
- Fixed: the "Start at log-in" checkbox was hard to see on the dark sidebar.
- User guide with screenshots (`docs/user-guide.md`).

## 0.1.1 — 2026-11-27

- The app warns when the G6 started in its USB 1.1 fallback mode (the cause of
  "no sound after boot until replugging"); the README explains the fix
  (load `snd-usb-audio` from the initramfs).

## 0.1.0 — 2026-11-27

- First version: SBX effects, 10-band EQ with presets and own presets,
  AutoEq, DAC filter, output, Direct Mode, recording and mixer controls,
  profiles compatible with the original app, tray, command-line options,
  start at log-in, "Allow access", Arch package.
