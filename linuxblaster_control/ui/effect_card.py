"""One SBX effect as a card: its switch as the header, its settings below."""

from functools import partial

from PySide6.QtWidgets import QFrame, QVBoxLayout

from linuxblaster_control.ui.feature_controls import feature_control


class EffectCard(QFrame):
    def __init__(self, switch_key: str, setting_keys: list[str], controller):
        super().__init__()
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        self.controls = {}
        for key in [switch_key, *setting_keys]:
            control = feature_control(key, layout="stacked")
            control.value_chosen.connect(partial(controller.set_feature, key))
            self.controls[key] = control
            layout.addWidget(control)
        layout.addStretch(1)  # keep the controls at the top when the row is taller
