import os
import socket
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class TelegramConfig(BaseModel):
    enabled: bool = False
    chat_id: str = ""


class ZaloConfig(BaseModel):
    enabled: bool = False
    chat_id: str = ""


class EmailConfig(BaseModel):
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    username: str = ""  # SMTP login; also used as the From address
    to: str = ""
    use_tls: bool = True  # STARTTLS


class Config(BaseModel):
    # Name for this machine, shown in every alert. Several installs often
    # share one Telegram bot and chat, so the alert has to say which computer
    # it came from. Blank means "use the Windows hostname".
    device_name: str = ""
    frame_interval_s: float = 1.5
    suspect_frames: int = 3
    suspect_window_s: float = 10.0
    # A stranger must stay in view this long before an alert, so someone
    # walking past is ignored. 0 = alert as soon as suspect_frames is reached.
    min_presence_s: float = Field(default=0.0, ge=0)
    grace_period_s: float = 60.0
    match_threshold: float = 0.42
    screenshot_interval_s: float = 5.0
    incident_quota_mb: int = 500
    arm_on_lock: bool = True
    telegram: TelegramConfig = TelegramConfig()
    zalo: ZaloConfig = ZaloConfig()
    email: EmailConfig = EmailConfig()
    webhook_url: str = ""


def device_label(cfg: Config) -> str:
    """Human-readable name of this machine for alerts: `device_name` from the
    config if set, otherwise the hostname."""
    return cfg.device_name.strip() or socket.gethostname()


def app_data_dir() -> Path:
    if os.environ.get("LOCALAPPDATA"):  # Windows
        base = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    d = base / "WhoSatHere"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return app_data_dir() / "config.yaml"


def load_config(path: Path | None = None) -> Config:
    p = path or config_path()
    if not p.exists():
        return Config()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)


def save_config(cfg: Config, path: Path | None = None) -> None:
    p = path or config_path()
    p.write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False), encoding="utf-8")


def ensure_config(path: Path | None = None) -> Path:
    """Create config.yaml with defaults if it doesn't exist yet; return its path.

    load_config() stays pure (never writes); this is the one place that
    materializes the file so `%LOCALAPPDATA%\\WhoSatHere\\config.yaml`
    actually exists for users to edit, as the README instructs.
    """
    p = path or config_path()
    if not p.exists():
        save_config(Config(), p)
    return p
