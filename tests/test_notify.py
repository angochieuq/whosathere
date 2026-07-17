import httpx
import pytest

from whosathere.notify.base import Alert, Dispatcher
from whosathere.notify.telegram import TelegramNotifier
from whosathere.notify.webhook import WebhookNotifier


class FlakyNotifier:
    name = "flaky"

    def __init__(self, fail_times: int):
        self._fails = fail_times
        self.calls = 0

    def send(self, alert: Alert) -> None:
        self.calls += 1
        if self.calls <= self._fails:
            raise RuntimeError("boom")


def test_dispatcher_retries_then_succeeds():
    n = FlakyNotifier(fail_times=2)
    out = Dispatcher([n], retries=3, delay_s=0).dispatch(Alert("t", "b", None))
    assert out == {"flaky": True} and n.calls == 3


def test_dispatcher_gives_up_and_reports_false():
    n = FlakyNotifier(fail_times=99)
    out = Dispatcher([n], retries=2, delay_s=0).dispatch(Alert("t", "b", None))
    assert out == {"flaky": False}


def test_telegram_sends_photo(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botTOK/sendPhoto", json={"ok": True}
    )
    TelegramNotifier(chat_id="42", token="TOK").send(Alert("Alert", "stranger", b"jpegbytes"))
    req = httpx_mock.get_request()
    assert b"jpegbytes" in req.read()


def test_telegram_text_only(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botTOK/sendMessage", json={"ok": True}
    )
    TelegramNotifier(chat_id="42", token="TOK").send(Alert("Alert", "camera lost", None))


def test_telegram_send_failure_redacts_token(httpx_mock):
    httpx_mock.add_response(
        url="https://api.telegram.org/botTOK/sendMessage", status_code=500
    )
    with pytest.raises(RuntimeError) as excinfo:
        TelegramNotifier(chat_id="42", token="TOK").send(Alert("Alert", "camera lost", None))
    assert "TOK" not in str(excinfo.value)


def test_webhook_posts_json(httpx_mock):
    httpx_mock.add_response(url="https://example.com/hook", json={})
    WebhookNotifier("https://example.com/hook").send(Alert("Alert", "x", b"p"))
    import json

    body = json.loads(httpx_mock.get_request().read())
    assert body == {"title": "Alert", "body": "x", "has_photo": True}
