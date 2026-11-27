from linuxblaster_control.tools.screenshot import render


def test_render_writes_a_png(qtbot, tmp_path):
    path = tmp_path / "window.png"
    render(path, pane=0)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
