import httpx
import keyring

from whosathere.notify.base import Alert

SERVICE = "whosathere"
TOKEN_USER = "telegram_token"


def get_telegram_token() -> str | None:
    return keyring.get_password(SERVICE, TOKEN_USER)


def set_telegram_token(token: str) -> None:
    keyring.set_password(SERVICE, TOKEN_USER, token)


class TelegramNotifier:
    name = "telegram"

    def __init__(self, chat_id: str, token: str):
        self._chat_id = chat_id
        self._token = token
        self._base = f"https://api.telegram.org/bot{token}"

    def send(self, alert: Alert) -> None:
        text = f"{alert.title}\n{alert.body}"
        if alert.photo_jpeg:
            try:
                r = httpx.post(
                    f"{self._base}/sendPhoto",
                    data={"chat_id": self._chat_id, "caption": text},
                    files={"photo": ("photo.jpg", alert.photo_jpeg, "image/jpeg")},
                    timeout=20,
                )
                r.raise_for_status()
            except Exception as e:
                raise RuntimeError(str(e).replace(self._token, "***")) from None
        else:
            try:
                r = httpx.post(
                    f"{self._base}/sendMessage",
                    data={"chat_id": self._chat_id, "text": text},
                    timeout=20,
                )
                r.raise_for_status()
            except Exception as e:
                raise RuntimeError(str(e).replace(self._token, "***")) from None
