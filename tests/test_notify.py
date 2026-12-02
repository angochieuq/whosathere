import httpx
import pytest

from whosathere.config import EmailConfig
from whosathere.notify.base import Alert, Dispatcher
from whosathere.notify.email import EmailNotifier, smtp_preset_for
from whosathere.notify.telegram import TelegramNotifier
from whosathere.notify.webhook import WebhookNotifier
from whosathere.notify.zalo import ZaloNotifier, disarm_target, is_for_device, poll_texts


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


def test_zalo_text_only(httpx_mock):
    httpx_mock.add_response(
        url="https://bot-api.zaloplatforms.com/botTOK/sendMessage", json={"ok": True}
    )
    ZaloNotifier(chat_id="42", token="TOK").send(Alert("Alert", "camera lost", None))
    import json

    body = json.loads(httpx_mock.get_request().read())
    assert body == {"chat_id": "42", "text": "Alert\ncamera lost"}


def test_zalo_with_photo_falls_back_to_text_with_note(httpx_mock):
    """Zalo's sendPhoto only accepts a public image URL, not raw bytes, so a
    photo alert must still go out as text (never silently dropped) with a
    note pointing at the incident folder."""
    httpx_mock.add_response(
        url="https://bot-api.zaloplatforms.com/botTOK/sendMessage", json={"ok": True}
    )
    ZaloNotifier(chat_id="42", token="TOK").send(Alert("Alert", "stranger", b"jpegbytes"))
    import json

    body = json.loads(httpx_mock.get_request().read())
    assert body["chat_id"] == "42"
    assert "Alert\nstranger" in body["text"]
    assert "incident folder" in body["text"]


def test_zalo_send_failure_redacts_token(httpx_mock):
    httpx_mock.add_response(
        url="https://bot-api.zaloplatforms.com/botTOK/sendMessage", status_code=500
    )
    with pytest.raises(RuntimeError) as excinfo:
        ZaloNotifier(chat_id="42", token="TOK").send(Alert("Alert", "camera lost", None))
    assert "TOK" not in str(excinfo.value)


def test_zalo_parse_command():
    import unicodedata

    assert disarm_target("Tắt  canh") == ""
    assert disarm_target(unicodedata.normalize("NFD", "tắt canh")) == ""
    assert disarm_target("TATCANH PC  Home") == "pc home"
    assert disarm_target("/tatcanh pc office") == "pc office"
    assert is_for_device("", "PC HOME") and is_for_device("pc home", "PC HOME")
    assert not is_for_device("pc cong", "PC HOME")
    # camwatch shares the bot: its commands must not be taken for ours
    assert disarm_target("tat alice") is None
    assert disarm_target("ds") is None


def test_zalo_poll_texts_only_fresh_from_owner_chat(httpx_mock):
    import time

    def update(chat, text, age_s=0):
        date = (time.time() - age_s) * 1000
        return {"message": {"chat": {"id": chat}, "text": text, "date": date}}

    url = "https://bot-api.zaloplatforms.com/botTOK/getUpdates"
    httpx_mock.add_response(url=url, json={"ok": True, "result": update("42", "tat canh")})
    httpx_mock.add_response(
        url=url,
        json={"ok": True, "result": [update("666", "tat canh"), update("42", "tat canh", 3600)]},
    )
    httpx_mock.add_response(url=url, json={"ok": False, "error_code": 408})
    httpx_mock.add_response(url=url, json={"ok": False, "error_code": 401})
    assert poll_texts("TOK", "42") == ["tat canh"]
    assert poll_texts("TOK", "42") == []  # a stranger, and a stale queued command
    assert poll_texts("TOK", "42") == []  # long-poll timeout
    with pytest.raises(RuntimeError):
        poll_texts("TOK", "42")


def test_webhook_posts_json(httpx_mock):
    httpx_mock.add_response(url="https://example.com/hook", json={})
    WebhookNotifier("https://example.com/hook").send(Alert("Alert", "x", b"p"))
    import json

    body = json.loads(httpx_mock.get_request().read())
    assert body == {"title": "Alert", "body": "x", "has_photo": True}


class FakeSMTP:
    """Records calls; monkeypatched in place of smtplib.SMTP so no real
    network connection is ever attempted."""

    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.starttls_called = False
        self.login_args = None
        self.sent_message = None
        FakeSMTP.instances.append(self)

    def starttls(self):
        self.starttls_called = True

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, msg):
        self.sent_message = msg

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr("whosathere.notify.email.smtplib.SMTP", FakeSMTP)
    return FakeSMTP


def _email_cfg(**overrides):
    fields = dict(
        smtp_host="smtp.example.com",
        smtp_port=587,
        username="me@example.com",
        to="you@example.com",
        use_tls=True,
    )
    fields.update(overrides)
    return EmailConfig(**fields)


def test_email_sends_with_subject_to_and_attachment(fake_smtp):
    EmailNotifier(_email_cfg(), "pw").send(Alert("Alert title", "body text", b"jpegbytes"))
    smtp = fake_smtp.instances[0]
    msg = smtp.sent_message
    assert msg["Subject"] == "Alert title"
    assert msg["To"] == "you@example.com"
    assert msg["From"] == "me@example.com"
    assert smtp.starttls_called is True
    assert smtp.login_args == ("me@example.com", "pw")
    attachments = list(msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_content() == b"jpegbytes"


def test_email_no_photo_has_no_attachment(fake_smtp):
    EmailNotifier(_email_cfg(), "pw").send(Alert("t", "b", None))
    msg = fake_smtp.instances[0].sent_message
    assert list(msg.iter_attachments()) == []


def test_email_skips_starttls_when_disabled(fake_smtp):
    EmailNotifier(_email_cfg(use_tls=False), "pw").send(Alert("t", "b", None))
    assert fake_smtp.instances[0].starttls_called is False


def test_email_skips_login_without_password(fake_smtp):
    EmailNotifier(_email_cfg(), None).send(Alert("t", "b", None))
    assert fake_smtp.instances[0].login_args is None


def test_email_send_failure_redacts_password(monkeypatch):
    import smtplib

    class FailingSMTP(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"bad password hunter2")

    monkeypatch.setattr("whosathere.notify.email.smtplib.SMTP", FailingSMTP)
    with pytest.raises(RuntimeError) as excinfo:
        EmailNotifier(_email_cfg(), "hunter2").send(Alert("t", "b", None))
    assert "hunter2" not in str(excinfo.value)


@pytest.mark.parametrize(
    "email, expected",
    [
        ("someone@gmail.com", ("smtp.gmail.com", 587, True)),
        ("someone@googlemail.com", ("smtp.gmail.com", 587, True)),
        ("someone@outlook.com", ("smtp-mail.outlook.com", 587, True)),
        ("someone@hotmail.com", ("smtp-mail.outlook.com", 587, True)),
        ("someone@live.com", ("smtp-mail.outlook.com", 587, True)),
        ("someone@office365.com", ("smtp.office365.com", 587, True)),
        ("someone@yahoo.com", ("smtp.mail.yahoo.com", 587, True)),
        ("someone@icloud.com", ("smtp.mail.me.com", 587, True)),
        ("someone@me.com", ("smtp.mail.me.com", 587, True)),
        ("someone@zoho.com", ("smtp.zoho.com", 587, True)),
        ("someone@fastmail.com", ("smtp.fastmail.com", 587, True)),
    ],
)
def test_smtp_preset_for_known_providers(email, expected):
    assert smtp_preset_for(email) == expected


def test_smtp_preset_for_unknown_domain_returns_none():
    assert smtp_preset_for("someone@company.com") is None


def test_smtp_preset_for_malformed_address_returns_none():
    assert smtp_preset_for("not-an-email") is None


def test_smtp_preset_for_is_case_insensitive():
    assert smtp_preset_for("SOMEONE@GMAIL.COM") == ("smtp.gmail.com", 587, True)
