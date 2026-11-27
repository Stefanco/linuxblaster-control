"""The equalizer's response curve (an approximation, see eq/response.py)."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.eq.response import log_frequencies, response_db
from linuxblaster_control.ui import theme

LOW, HIGH = 20.0, 20_000.0
DB_RANGE = 18.0  # the view shows -18..+18 dB
POINT_COUNT = 120  # frequencies along the curve
FREQUENCIES = log_frequencies(POINT_COUNT, LOW, HIGH)
GRID_DB = (-12, -6, 0, 6, 12)
GRID_HZ = ((100, "100"), (1000, "1k"), (10_000, "10k"))


class EqCurve(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("plain")
        self.setMinimumHeight(150)
        self.setToolTip("Approximate response: the G6's own filter shapes are not published.")
        self._active = False
        self._db: list[float] = []
        self.set_curve(0.0, (0.0,) * len(BAND_KEYS), active=False)

    def set_curve(self, preamp: float, gains, active: bool) -> None:
        # The response is worked out here, once, not on every repaint.
        self._db = [response_db(frequency, preamp, gains) for frequency in FREQUENCIES]
        self._active = active
        self.update()

    # --- mapping (public for tests) ----------------------------------------------

    def x_for(self, frequency: float, width: float) -> float:
        return width * math.log(frequency / LOW) / math.log(HIGH / LOW)

    def y_for(self, db: float, height: float) -> float:
        clipped = max(-DB_RANGE, min(DB_RANGE, db))
        return height * (DB_RANGE - clipped) / (2 * DB_RANGE)

    def points(self, width: float, height: float) -> list[QPointF]:
        return [QPointF(self.x_for(frequency, width), self.y_for(db, height)) for frequency, db in zip(FREQUENCIES, self._db)]

    # --- painting --------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        painter.fillRect(QRectF(0, 0, width, height), QColor(theme.SURFACE))
        self._paint_grid(painter, width, height)
        path = QPainterPath()
        for index, point in enumerate(self.points(width, height)):
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        colour = theme.ACCENT if self._active else theme.DISABLED
        painter.setPen(QPen(QColor(colour), 2.5))
        painter.drawPath(path)

    def _paint_grid(self, painter: QPainter, width: float, height: float) -> None:
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        for db in GRID_DB:
            y = self.y_for(db, height)
            painter.drawLine(QPointF(0, y), QPointF(width, y))
        for frequency, _ in GRID_HZ:
            x = self.x_for(frequency, width)
            painter.drawLine(QPointF(x, 0), QPointF(x, height))
        painter.setPen(QColor(theme.MUTED))
        for frequency, label in GRID_HZ:
            painter.drawText(QPointF(self.x_for(frequency, width) + 4, height - 4), label)
        for db in (-12, 0, 12):
            painter.drawText(QPointF(4, self.y_for(db, height) - 3), f"{db:+d} dB" if db else "0 dB")
