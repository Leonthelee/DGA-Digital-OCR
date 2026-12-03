import socket

import pytest


def test_unit_tests_cannot_reach_the_network():
    with pytest.raises(RuntimeError, match="network access"):
        socket.create_connection(("8.8.8.8", 53), timeout=0.1)
