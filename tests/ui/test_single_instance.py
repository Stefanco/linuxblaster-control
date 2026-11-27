import os
import subprocess
import sys

from linuxblaster_control.ui.single_instance import SingleInstance

# tmp_path_factory.mktemp gives short paths: a local socket path must stay
# under 108 characters, which long test names in tmp_path can exceed.

LOCK_AND_DIE = """
import os, signal, sys
from PySide6.QtCore import QLockFile
lock = QLockFile(sys.argv[1])
assert lock.tryLock(100)
os.kill(os.getpid(), signal.SIGKILL)
"""


def test_only_one_copy_and_the_second_asks_the_first_to_show(qtbot, tmp_path_factory):
    runtime = tmp_path_factory.mktemp("si")
    first, second = SingleInstance(runtime), SingleInstance(runtime)
    assert first.acquire()
    assert not second.acquire()
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert second.ask_running_instance_to_show()
    first.release()
    assert second.acquire()
    second.release()


def test_asking_without_a_running_copy_fails(qtbot, tmp_path_factory):
    assert not SingleInstance(tmp_path_factory.mktemp("si")).ask_running_instance_to_show()


def test_a_lock_left_by_a_killed_copy_is_taken_over(qtbot, tmp_path_factory):
    runtime = tmp_path_factory.mktemp("si")
    subprocess.run([sys.executable, "-c", LOCK_AND_DIE, str(runtime / f"linuxblaster-control-{os.getuid()}.lock")])
    instance = SingleInstance(runtime)
    assert instance.acquire()
    instance.release()


def test_names_include_the_user_id(tmp_path):
    instance = SingleInstance(tmp_path)
    assert instance._name.endswith(f"linuxblaster-control-{os.getuid()}.sock")


def test_a_failed_listen_is_logged_but_still_the_only_copy(qtbot, tmp_path, caplog):
    too_long = tmp_path / ("x" * 200)  # a socket path this long can't be listened on
    too_long.mkdir()
    instance = SingleInstance(too_long)
    assert instance.acquire()
    assert "Could not listen" in caplog.text
    instance.release()
