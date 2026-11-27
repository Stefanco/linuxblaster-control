import shutil
import subprocess

import pytest

from linuxblaster_control import autostart


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # never the real ~/.config
    return tmp_path


def entry_file(config_home):
    return config_home / "autostart" / "linuxblaster-control.desktop"


def test_enable_writes_the_entry_and_disable_removes_it(config_home):
    assert not autostart.is_enabled()
    autostart.enable(["/usr/bin/linuxblaster-control"])
    assert autostart.is_enabled()
    assert "Exec=/usr/bin/linuxblaster-control --tray --apply-last\n" in entry_file(config_home).read_text()
    autostart.disable()
    assert not autostart.is_enabled()
    autostart.disable()  # already off: fine


def test_paths_with_spaces_are_quoted(config_home):
    autostart.enable(["/home/me/My Apps/python", "-m", "linuxblaster_control"])
    assert 'Exec="/home/me/My Apps/python" -m linuxblaster_control --tray --apply-last\n' in entry_file(config_home).read_text()


@pytest.mark.parametrize("bad", ["/a$b/python", "/a%b/python", '/a"b/python', "/a\\b/python", "/a`b/python"])
def test_paths_that_need_escaping_are_refused(bad):
    # Rare, and escaping rules for Exec are easy to get wrong: refuse instead.
    with pytest.raises(ValueError):
        autostart.enable([bad])
    assert not autostart.is_enabled()


def test_command_prefers_the_installed_launcher(monkeypatch):
    monkeypatch.delenv("APPIMAGE", raising=False)  # not inside an AppImage
    monkeypatch.setattr(autostart.shutil, "which", lambda name: "/usr/bin/linuxblaster-control")
    assert autostart.app_command() == ["/usr/bin/linuxblaster-control"]
    monkeypatch.setattr(autostart.shutil, "which", lambda name: None)
    assert autostart.app_command()[1:] == ["-m", "linuxblaster_control"]


@pytest.mark.skipif(shutil.which("desktop-file-validate") is None, reason="desktop-file-validate missing")
def test_entry_is_valid(config_home):
    autostart.enable(["/usr/bin/linuxblaster-control"])
    result = subprocess.run(["desktop-file-validate", str(entry_file(config_home))], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == "", result.stdout


def test_inside_an_appimage_the_appimage_file_is_started(monkeypatch):
    # Inside an AppImage, sys.executable lives under a temporary /tmp/.mount_*
    # folder that is gone after log-out; $APPIMAGE is the .AppImage file itself.
    monkeypatch.setenv("APPIMAGE", "/home/me/Apps/Linuxblaster_Control.AppImage")
    monkeypatch.setenv("APPDIR", "/tmp/.mount_Linuxbabc123")
    monkeypatch.setattr(autostart.sys, "executable", "/tmp/.mount_Linuxbabc123/usr/python/bin/python3")
    monkeypatch.setattr(autostart.shutil, "which", lambda name: "/usr/bin/linuxblaster-control")
    assert autostart.app_command() == ["/home/me/Apps/Linuxblaster_Control.AppImage"]


def test_an_inherited_appimage_variable_is_ignored(monkeypatch):
    # A deb or rpm copy started from a terminal inside *another* AppImage
    # inherits $APPIMAGE and $APPDIR, but runs its own Python.
    monkeypatch.setenv("APPIMAGE", "/home/me/Apps/Other.AppImage")
    monkeypatch.setenv("APPDIR", "/tmp/.mount_Otherabc123")
    monkeypatch.setattr(autostart.sys, "executable", "/usr/bin/python3")
    monkeypatch.setattr(autostart.shutil, "which", lambda name: "/usr/bin/linuxblaster-control")
    assert autostart.app_command() == ["/usr/bin/linuxblaster-control"]
