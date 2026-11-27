import pytest

from linuxblaster_control.ui.eq_curve import DB_RANGE, EqCurve


def test_mapping(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    assert curve.x_for(20, 200) == pytest.approx(0)
    assert curve.x_for(20_000, 200) == pytest.approx(200)
    assert curve.y_for(0, 100) == pytest.approx(50)
    assert curve.y_for(DB_RANGE, 100) == pytest.approx(0)


def test_points_follow_the_values(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    curve.set_curve(-4.0, (4.0,) * 10, active=True)
    points = curve.points(300, 120)
    assert len(points) > 50
    assert all(0 <= point.y() <= 120 for point in points)
    curve.resize(300, 160)
    curve.grab()  # painting must not fail


def test_inactive_curve_paints(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    curve.set_curve(0.0, (0.0,) * 10, active=False)
    curve.resize(300, 160)
    curve.grab()
