import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from linuxblaster_control.autoeq.fetch import FetchError, fetch_text


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/redirect"):
            self.send_response(int(self.path.removeprefix("/redirect") or 302))
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        if self.path == "/drip":
            self.send_response(200)
            self.end_headers()
            self._drip()
            return
        if self.path == "/truncated":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"abc")  # then the connection closes
            return
        if self.path == "/badstatus":
            self.wfile.write(b"this is not http\r\n\r\n")
            return
        if self.path == "/missing":
            self.send_error(404)
            return
        body = {"/ok": b"hello", "/big": b"x" * 100, "/binary": b"\xff\xfe"}[self.path]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def _drip(self):
        """One byte every 0.1 s: each read is fast, the whole download is slow."""
        try:
            for _ in range(100):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.1)
        except OSError:
            pass  # the client gave up

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def test_download(server):
    assert fetch_text(server + "ok", 100, allowed_prefix=server) == "hello"


def test_size_limit(server):
    with pytest.raises(FetchError, match="larger"):
        fetch_text(server + "big", 10, allowed_prefix=server)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirects_are_refused(server, status):
    with pytest.raises(FetchError):
        fetch_text(server + f"redirect{status}", 100, allowed_prefix=server)


def test_a_slow_drip_hits_the_whole_transfer_deadline(server):
    start = time.monotonic()
    with pytest.raises(FetchError, match="too long"):
        fetch_text(server + "drip", 1000, allowed_prefix=server, timeout=0.5)
    assert time.monotonic() - start < 3


def test_broken_http_is_a_fetch_error(server):
    with pytest.raises(FetchError):
        fetch_text(server + "badstatus", 100, allowed_prefix=server)


def test_truncated_download_is_refused(server):
    with pytest.raises(FetchError, match="incomplete"):
        fetch_text(server + "truncated", 1000, allowed_prefix=server)


@pytest.mark.parametrize("tail", ["a/./b", "a/../b"])
def test_dot_segments_are_refused(server, tail):
    with pytest.raises(FetchError, match="refusing"):
        fetch_text(server + tail, 100, allowed_prefix=server)


def test_http_errors(server):
    with pytest.raises(FetchError):
        fetch_text(server + "missing", 100, allowed_prefix=server)


def test_text_must_be_utf8(server):
    with pytest.raises(FetchError, match="UTF-8"):
        fetch_text(server + "binary", 100, allowed_prefix=server)


def test_only_the_allowed_prefix(server):
    with pytest.raises(FetchError, match="refusing"):
        fetch_text("https://example.com/x", 100)
    with pytest.raises(FetchError, match="refusing"):
        fetch_text(server + "ok", 100)  # default prefix is the AutoEq base URL
