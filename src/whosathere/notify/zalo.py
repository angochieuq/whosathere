import time
import unicodedata

import httpx
import keyring

from whosathere.notify.base import Alert

SERVICE = "whosathere"
TOKEN_USER = "zalo_token"

PHOTO_SAVED_NOTE = (
    "(ảnh đã lưu trong incident folder / photo saved in the incident folder)"
)


def get_zalo_token() -> str | None:
    return keyring.get_password(SERVICE, TOKEN_USER)


def set_zalo_token(token: str) -> None:
    keyring.set_password(SERVICE, TOKEN_USER, token)


DISARM_COMMANDS = {"tat canh", "tắt canh", "tatcanh"}

# Zalo keeps unread messages queued. A "tat canh" sent while no machine was
# polling must not disarm whichever machine arms next, hours later.
MAX_COMMAND_AGE_S = 120


def _norm(text: str) -> str:
    # NFC: phone keyboards may send "tắt" as base letter + combining marks.
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def disarm_target(text: str) -> str | None:
    """None if `text` is not a disarm command; otherwise the machine it names,
    normalized ("tat canh PC Home" -> "pc home"), or "" for any machine."""
    t = _norm(text).removeprefix("/").lstrip()  # "/tatcanh pc home" works too
    for cmd in DISARM_COMMANDS:
        if t == cmd or t.startswith(cmd + " "):
            return t[len(cmd) :].strip()
    return None


def is_for_device(target: str, device: str) -> bool:
    return target in ("", _norm(device))


def poll_texts(token: str, chat_id: str, timeout_s: int = 30) -> list[str]:
    """One getUpdates long-poll; fresh texts sent to the bot from `chat_id`
    only (anyone can message a bot -- strangers must not be able to disarm)."""
    try:
        data = httpx.post(
            f"https://bot-api.zaloplatforms.com/bot{token}/getUpdates",
            json={"timeout": timeout_s},
            timeout=timeout_s + 15,
        ).json()
    except Exception as e:
        raise RuntimeError(str(e).replace(token, "***")) from None
    if not data.get("ok"):
        if data.get("error_code") == 408:  # long-poll expired with no message
            return []
        raise RuntimeError(f"getUpdates: {data}")
    res = data.get("result") or []
    msgs = [(u or {}).get("message") or {} for u in (res if isinstance(res, list) else [res])]
    return [
        m["text"]
        for m in msgs
        if m.get("text")
        and str((m.get("chat") or {}).get("id")) == str(chat_id)
        # `date` is Unix milliseconds
        and time.time() - m.get("date", time.time() * 1000) / 1000 <= MAX_COMMAND_AGE_S
    ]


class ZaloNotifier:
    """Sends alerts via the official Zalo Bot API (bot.zaloplatforms.com).

    The Zalo Bot API mirrors Telegram's bot API shape (token embedded in the
    URL, POST /bot<token>/sendMessage), but its sendPhoto endpoint only
    accepts a publicly reachable image URL -- it cannot take raw JPEG bytes
    like Telegram's multipart sendPhoto can. Since incident photos are local
    bytes with no public URL, we never call sendPhoto: every alert is sent
    as text via sendMessage, with a note appended when a photo exists so the
    recipient knows to check the incident folder instead of expecting an
    inline image.
    """

    name = "zalo"

    def __init__(self, chat_id: str, token: str):
        self._chat_id = chat_id
        self._token = token
        self._base = f"https://bot-api.zaloplatforms.com/bot{token}"

    def send(self, alert: Alert) -> None:
        text = f"{alert.title}\n{alert.body}"
        if alert.photo_jpeg:
            text = f"{text}\n{PHOTO_SAVED_NOTE}"
        try:
            r = httpx.post(
                f"{self._base}/sendMessage",
                json={"chat_id": self._chat_id, "text": text},
                timeout=20,
            )
            r.raise_for_status()
        except Exception as e:
            raise RuntimeError(str(e).replace(self._token, "***")) from None
