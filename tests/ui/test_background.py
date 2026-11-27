import threading

from linuxblaster_control.ui.background import run_in_background


def test_result_arrives_on_the_ui_thread(qtbot):
    results, threads = [], []

    def work():
        threads.append(threading.get_ident())
        return 42

    run_in_background(work, on_done=results.append, on_failed=lambda error: None)
    qtbot.waitUntil(lambda: results == [42], timeout=3000)
    assert threads[0] != threading.get_ident()  # the work ran elsewhere


def test_errors_are_delivered(qtbot):
    errors = []

    def work():
        raise ValueError("broken")

    run_in_background(work, on_done=lambda result: None, on_failed=errors.append)
    qtbot.waitUntil(lambda: len(errors) == 1, timeout=3000)
    assert str(errors[0]) == "broken"
