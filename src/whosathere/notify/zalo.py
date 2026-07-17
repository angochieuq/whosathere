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
