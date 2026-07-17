import httpx


class WebhookNotifier:
    name = "webhook"

    def __init__(self, url: str):
        self._url = url

    def send(self, alert) -> None:
        httpx.post(
            self._url,
            json={"title": alert.title, "body": alert.body, "has_photo": alert.photo_jpeg is not None},
            timeout=20,
        ).raise_for_status()
