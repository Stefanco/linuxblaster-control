"""python-pyalsa backend for the G6 mixer.

alsamixer handles volumes (in dB) and switches; alsahcontrol handles the
choice controls, because alsamixer cannot read their item names. pyalsa
reports dB in hundredths (-3100 = -31 dB). Checked on our G6, 2026-11-27.
"""

CENTI_DB = 100
LEFT_CHANNEL = 0  # stereo controls: read the left channel, write all channels


class PyAlsaBackend:
    def __init__(self, card: str):
        # Imported here so the rest of the app works without python-pyalsa.
        from pyalsa import alsahcontrol, alsamixer

        self._alsamixer = alsamixer
        self._alsahcontrol = alsahcontrol
        self._mixer = alsamixer.Mixer()
        self._mixer.attach(card)
        self._mixer.load()
        # NONBLOCK: handle_events() must return when there is nothing to read.
        # Opened blocking, it waited forever in snd_ctl_read and froze the UI.
        self._controls = alsahcontrol.HControl(card, mode=alsahcontrol.open_mode["NONBLOCK"])

    # --- volumes and switches (alsamixer) -------------------------------------

    def volume_range_db(self, element: str, capture: bool) -> tuple[float, float]:
        low, high = self._element(element).get_volume_range_dB(capture)
        return low / CENTI_DB, high / CENTI_DB

    def read_volume_db(self, element: str, capture: bool) -> float:
        return self._element(element).get_volume_dB(LEFT_CHANNEL, capture) / CENTI_DB

    def write_volume_db(self, element: str, capture: bool, db: float) -> None:
        self._element(element).set_volume_all_dB(round(db * CENTI_DB), capture)

    def read_switch(self, element: str, capture: bool) -> bool:
        return bool(self._element(element).get_switch(LEFT_CHANNEL, capture))

    def write_switch(self, element: str, capture: bool, on: bool) -> None:
        self._element(element).set_switch_all(on, capture)

    # --- choices (alsahcontrol) --------------------------------------------

    def choice_items(self, element: str) -> tuple[str, ...]:
        return tuple(self._info(element).item_names)

    def read_choice(self, element: str) -> int:
        info = self._info(element)
        value = self._alsahcontrol.Value(info.element)
        value.read()
        return value.get_tuple(info.type, info.count)[0]

    def write_choice(self, element: str, index: int) -> None:
        info = self._info(element)  # the G6's choice controls have count 1
        value = self._alsahcontrol.Value(info.element)
        value.set_tuple(info.type, (index,))
        value.write()

    # --- events ---------------------------------------------------------------

    def poll_fds(self) -> list[int]:
        return [fd for fd, _ in self._mixer.poll_fds] + [fd for fd, _ in self._controls.poll_fds]

    def handle_events(self) -> None:
        self._mixer.handle_events()
        self._controls.handle_events()

    def close(self) -> None:
        """Free the mixer and release the HControl. Safe to call twice."""
        if self._mixer is not None:
            self._mixer.free()
            self._mixer = None
        # HControl has no close method; dropping the reference lets pyalsa free it.
        self._controls = None

    # --- helpers ----------------------------------------------------------------

    def _element(self, name: str):
        return self._alsamixer.Element(self._mixer, name, 0)

    def _info(self, name: str):
        for numid, _interface, _device, _subdevice, control_name, index in self._controls.list():
            if control_name == name and index == 0:
                return self._alsahcontrol.Info(self._alsahcontrol.Element(self._controls, numid))
        raise KeyError(f"no ALSA control named {name!r}")
