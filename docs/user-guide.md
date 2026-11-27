# User guide

How to use Linuxblaster Control. Installing is described in the
[README](../README.md#install).

The app finds the G6 by itself: plug it in (with a USB data cable) and start
the app from the menu, or let it start at log-in. Every change is sent to the
G6 at once — there is no "Apply" button, and the G6 keeps its settings when
you close the app.

## The window

The sidebar on the left switches between four pages. Below them:

- **Save profile… / Load profile…** — all settings in one file (see
  [Profiles](#profiles)).
- **Start at log-in** — starts the app hidden in the tray when you log in and
  applies the profile you loaded or saved last.
- The **status lines**: connection (`G6: connected`), the output, SBX and
  Scout Mode.

Until the G6 is connected, the window shows what's wrong instead, e.g. "No
Sound BlasterX G6 found" or "No permission" with an **Allow access** button
(see [Access](#access-to-the-g6)).

## SBX & EQ

![SBX & EQ page](images/window-sbx-eq.png)

- **SBX** (top left) is the master switch for all effects below and the
  equalizer. Off means the sound passes through unchanged.
- **Reset All** (top right) sets all SBX effects, the equalizer and noise
  reduction back to the G6's own defaults, after asking. Output, DAC filter,
  mixer and Direct Mode stay as they are.

### Equalizer

- The switch next to **Equalizer** turns the EQ on or off.
- The curve shows what the EQ does to the sound; it follows the sliders.
- **Pre** is the preamp: lower it when you boost bands, so loud music doesn't
  clip (±6 dB). The built-in presets do this already.
- The ten sliders are the bands from 31 Hz (deep bass) to 16 kHz (air),
  ±12 dB each.
- The **preset list** applies a preset at once. Built in: Flat, Rock,
  Alternative, Punk, Metal and Loudness (a stronger bass and treble for quiet
  listening). After you move a slider, the list shows **Custom**.
- **Save as…** stores the current EQ as your own preset (it asks for a name; an
  existing name asks before replacing). **Delete** removes the selected own
  preset; built-in presets can't be deleted.
- **AutoEq…** opens the headphone corrections, see [AutoEq](#autoeq).

### Effects

Each effect has a switch and a level slider:

| Effect | What you hear |
|---|---|
| **Surround** | A wider, more spacious sound. *Surround distance* (experimental) changes how far away it sounds. |
| **Dialog+** | Voices louder and clearer — for films and videos. |
| **Smart Volume** (experimental) | Evens out loud and quiet parts. It can hide what the EQ does, so switch it off while you set up the EQ. |
| **Crystalizer** | Brings back detail and sparkle in compressed music. |
| **Bass** | More low end, on top of the EQ. |

Switching an effect on also switches SBX on.

**Scout Mode** (the button on the G6) replaces your settings with Creative's
Scout preset while it is on. The page then says so and locks the effect
controls; switch SBX on or press the Scout button again to get your settings
back.

## Playback

![Playback page](images/window-playback.png)

- **Output** — Speakers (Line Out / Optical Out) or Headphones.
- **DAC filter** — the digital filter of the G6's converter: fast or slow,
  minimum or linear phase. The differences are subtle; "fast minimum phase" is
  a good default.
- **Direct Mode** — bypasses all effects and the EQ (the purest signal path).
  The same as holding the Scout button on the G6 for two seconds. Leaving
  Direct Mode silences Line/Optical Out on the G6 until the output is selected
  again; the app does that for you.

## Recording

![Recording page](images/window-recording.png)

- **Noise reduction** for the microphone, with a level.
- **Recording source** — what the G6 records: Line In, External Mic, S/PDIF In
  or What U Hear (everything you hear). The G6 starts with Line In; choose
  External Mic for a headset microphone.
- A switch and a volume for each input.

## Mixer

![Mixer page](images/window-mixer.png)

- **Output** — the G6's own output switch and volume (the same volume your
  desktop's volume control changes).
- **Monitoring** — hear an input (Line In, Mic, S/PDIF In) directly on the
  output, e.g. to hear yourself on the microphone.

If the mixer pages are greyed out, python-pyalsa is missing or the G6's sound
card isn't there (see the README).

## AutoEq

**AutoEq…** on the SBX & EQ page opens a list of about 8800 measured
headphones from the [AutoEq project](https://github.com/jaakkopasanen/AutoEq).

1. Type a name in the search field, e.g. `hd600`.
2. Pick the headphones, then a measurement (different testers and rigs measure
   slightly differently; the first one is selected for you).
3. The curve shows the correction, fitted to the G6's ten bands. **Apply**
   puts it on the G6's equalizer.

**Update database** downloads the newest list of headphones. AutoEq corrects
headphones: with the output set to Speakers the dialog reminds you of that.

## Profiles

A profile holds all settings: effects, EQ, DAC filter, recording and mixer
values — not the output and not the Mixer page's Output switch and volume. Profiles live in
`~/.local/share/linuxblaster/profiles/` — the same files and folder as the
original *linuxblaster_control* app.

- **Save profile…** writes the current settings. Turn Scout Mode off first: while
  it is on, the G6 reports the Scout preset instead of your settings.
- **Load profile…** applies a profile.
- The profile loaded or saved last is the one **Start at log-in** and
  `--apply-last` apply. At start-up only the settings that differ are written.

## Tray

With a tray (KDE, most desktops), closing the window only hides it.

- **Left click** shows or hides the window.
- **Right click**: Show window, **SBX** on/off, **EQ preset** (built-in and
  your own), **Quit**. SBX and presets are greyed out while they can't be used
  (no G6, Scout Mode, Direct Mode).

Starting the app a second time brings the running window to the front.

## Access to the G6

The app needs permission to talk to the G6. Packages install a rule that gives
the logged-in user access. Without it, the window shows **Allow access**: it
installs the same rule after asking for your password. Then unplug the G6 and
plug it back in once.

## When something is wrong

| What you see | What to do |
|---|---|
| No sound after boot until you replug the G6 | See [No sound after boot](../README.md#no-sound-after-boot-until-replugging) in the README; the app also warns about it. |
| "No Sound BlasterX G6 found" | Check the cable (a data cable, not a charging-only one) and that the G6 is on. |
| "No permission" | Use **Allow access**, or replug the G6 after installing the package. |
| "The G6 is not answering" | Unplug it and plug it back in. |
| Effects greyed out | Scout Mode or Direct Mode is on (the page says which). |
| EQ changes are hard to hear | Switch Smart Volume off; make sure SBX and the Equalizer switch are on. |
| Something else | Start `linuxblaster-control --debug` in a terminal: it logs every message to and from the G6. |
