import subprocess
from pathlib import Path

from linuxblaster_control.access import INSTALL_SCRIPT, RULE_NAME, RULE_TEXT, install_command, install_rule, rule_installed

REPO = Path(__file__).resolve().parents[1]


class Completed:
    def __init__(self, returncode, stderr=""):
        self.returncode, self.stderr = returncode, stderr


def test_rule_text_is_the_shipped_rule():
    assert RULE_TEXT == (REPO / "packaging" / RULE_NAME).read_text()


def test_script_is_a_constant_shell_script_without_user_input():
    assert "/etc/udev/rules.d" in INSTALL_SCRIPT
    assert "/tmp" not in INSTALL_SCRIPT  # temp file is created next to the rule, not in /tmp
    assert "udevadm control --reload" in INSTALL_SCRIPT
    assert "trap 'rm -f" in INSTALL_SCRIPT  # no temp file left in /etc after a failure
    assert "0003:0000041E:00003256" in INSTALL_SCRIPT  # only the G6's hidraw nodes are triggered
    subprocess.run(["sh", "-n", "-c", INSTALL_SCRIPT], check=True)  # valid shell syntax


def test_command_runs_the_script_through_pkexec_without_a_shell():
    assert install_command() == ["pkexec", "/bin/sh", "-c", INSTALL_SCRIPT]


def test_results():
    assert install_rule(run=lambda *a, **k: Completed(0)).ok
    assert "Cancelled" in install_rule(run=lambda *a, **k: Completed(126)).message
    assert "authoris" in install_rule(run=lambda *a, **k: Completed(127)).message
    failed = install_rule(run=lambda *a, **k: Completed(1, "boom\n"))
    assert not failed.ok and "boom" in failed.message


def test_missing_pkexec():
    def missing(*args, **kwargs):
        raise FileNotFoundError("pkexec")

    assert "pkexec" in install_rule(run=missing).message


def test_rule_installed(tmp_path):
    assert not rule_installed((tmp_path,))
    (tmp_path / RULE_NAME).write_text(RULE_TEXT)
    assert rule_installed((tmp_path,))
