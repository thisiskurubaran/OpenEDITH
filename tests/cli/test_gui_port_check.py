"""`edith gui` port check: a port whose old connections are still closing is free."""

from __future__ import annotations

import socket
import sys
import time

import pytest

from ultron.cli import gui_cmd


def _listener() -> socket.socket:
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    return srv


def test_port_with_a_listener_is_taken() -> None:
    srv = _listener()
    try:
        assert gui_cmd._port_free(srv.getsockname()[1]) is False
    finally:
        srv.close()


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows keeps the strict bind check"
)
def test_port_still_closing_after_a_restart_is_free() -> None:
    srv = _listener()
    port = srv.getsockname()[1]
    client = socket.create_connection(("127.0.0.1", port))
    conn, _ = srv.accept()
    conn.close()  # the server side closes first, so the port enters TIME_WAIT
    time.sleep(0.1)
    client.close()
    srv.close()
    assert gui_cmd._port_free(port) is True


def test_unused_port_is_free() -> None:
    srv = _listener()
    port = srv.getsockname()[1]
    srv.close()
    assert gui_cmd._port_free(port) is True
