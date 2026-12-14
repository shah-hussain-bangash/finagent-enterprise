"""Browser readiness must not accept the wrong service's 404 page."""

from unittest.mock import Mock, patch

import pytest

from tests.browser.test_ui_journey import wait_http


def test_readiness_waits_for_success_instead_of_accepting_404() -> None:
    responses = [Mock(status_code=404), Mock(status_code=200)]
    with (
        patch("tests.browser.test_ui_journey.httpx.get", side_effect=responses) as get,
        patch("tests.browser.test_ui_journey.time.sleep"),
    ):
        wait_http("http://127.0.0.1:12345/signin")
    assert get.call_count == 2


def test_readiness_rejects_dead_web_server_even_when_port_responds() -> None:
    process = Mock()
    process.poll.side_effect = [None, 1]
    with (
        patch("tests.browser.test_ui_journey.httpx.get", return_value=Mock(status_code=200)),
        pytest.raises(RuntimeError, match="web server exited during startup"),
    ):
        wait_http("http://127.0.0.1:12345/signin", process=process)
