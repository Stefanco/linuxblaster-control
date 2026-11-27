import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from linuxblaster_control.autoeq.fetch import FetchError, fetch_text


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        if self.path == "/missing":
            self.send_error(404)
            return
        body = {"/ok": b"hello", "/big": b"x" * 100, "/binary": b"\xff\xfe"}[self.path]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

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


def test_redirects_are_refused(server):
    with pytest.raises(FetchError):
        fetch_text(server + "redirect", 100, allowed_prefix=server)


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
