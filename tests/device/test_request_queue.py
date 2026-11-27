import logging
import select

import pytest

from linuxblaster_control.device.request_queue import RequestQueue


@pytest.fixture
def queue():
    queue = RequestQueue()
    yield queue
    queue.close()


def is_awake(queue):
    """Whether the wake pipe is readable, i.e. a worker polling it would wake up."""
    poller = select.poll()
    poller.register(queue.wake_fd, select.POLLIN)
    return bool(poller.poll(0))


def test_put_then_take_all_in_order(queue):
    queue.put("bass", 1.0)
    queue.put("refresh", None)
    assert queue.take_all() == [("bass", 1.0), ("refresh", None)]
    assert queue.take_all() == []


def test_the_newest_value_wins_and_moves_to_the_end(queue):
    queue.put("bass", 0.2)
    queue.put("eq_62hz", 3.0)
    queue.put("bass", 0.9)
    assert queue.take_all() == [("eq_62hz", 3.0), ("bass", 0.9)]


def test_put_wakes_and_drain_wake_empties_the_pipe(queue):
    assert not is_awake(queue)
    queue.put("bass", 1.0)
    assert is_awake(queue)
    queue.drain_wake()
    assert not is_awake(queue)


def test_wake_without_a_request(queue):
    queue.wake()
    assert is_awake(queue)
    assert queue.take_all() == []


def test_put_back_goes_to_the_front_and_newer_requests_win(queue):
    queue.put("eq_62hz", 3.0)
    queue.put("bass", 0.9)  # newer than the bass being put back
    queue.put_back([("surround", 1.0), ("bass", 0.2)])
    assert queue.take_all() == [("surround", 1.0), ("eq_62hz", 3.0), ("bass", 0.9)]


def test_put_back_refills_the_wake_pipe(queue):
    queue.put("bass", 1.0)
    queue.drain_wake()
    queue.put_back(queue.take_all())
    assert is_awake(queue)


def test_put_back_of_nothing_does_not_wake(queue):
    queue.put_back([])
    assert not is_awake(queue)


def test_clear_returns_the_keys(queue):
    queue.put("bass", 1.0)
    queue.put("refresh", None)
    assert queue.clear() == ["bass", "refresh"]
    assert queue.take_all() == []


def test_a_full_wake_pipe_does_not_block(queue):
    for _ in range(70_000):  # more bytes than a pipe holds (64 KiB)
        queue.put("bass", 1.0)


def test_put_after_close_is_ignored_with_a_warning(caplog):
    queue = RequestQueue()
    queue.close()
    with caplog.at_level(logging.WARNING):
        queue.put("bass", 1.0)  # must not raise
    assert "ignored" in caplog.text
    assert queue.take_all() == []


def test_wake_and_close_after_close_do_nothing():
    queue = RequestQueue()
    queue.close()
    assert queue.wake_fd == -1
    queue.wake()
    queue.close()
