import argparse
import logging
import sys
import threading
import time

from whosathere.config import app_data_dir, config_path, device_label, ensure_config, load_config


def cmd_enroll(name: str) -> int:
    from whosathere.capture.camera import Camera
    from whosathere.enroll.store import OwnerStore
    from whosathere.enroll.wizard import run_enrollment
    from whosathere.vision.face import FacePipeline

    cfg_path = config_path()
    created = not cfg_path.exists()
    ensure_config()
    if created:
        print(f"created default config at {cfg_path}")

    camera = Camera()
    n = run_enrollment(name, camera, FacePipeline(), OwnerStore(app_data_dir() / "owners.npz"))
    camera.close()
    print(f"enrolled {n} face samples for '{name}'")
    if n == 0:
        print(
            "hint: captured 0 samples - check (1) no other app is using the camera, "
            "(2) Windows Settings > Privacy & security > Camera > allow desktop apps "
            "(shortcut: ms-settings:privacy-webcam) / "
            "goi y: khong chup duoc mau nao - kiem tra (1) khong app nao khac dang dung camera, "
            "(2) Windows Settings > Privacy & security > Camera > cho phep desktop apps truy cap "
            "(loi tat: ms-settings:privacy-webcam)",
            file=sys.stderr,
        )
    return 0 if n > 0 else 1


def cmd_set_token(token: str) -> int:
    from whosathere.notify.telegram import set_telegram_token

    set_telegram_token(token)
    print("telegram token stored in Windows Credential Manager")
    return 0


def cmd_set_zalo_token(token: str) -> int:
    from whosathere.notify.zalo import set_zalo_token

    set_zalo_token(token)
    print("zalo token stored in Windows Credential Manager")
    return 0


def cmd_set_email_password(password: str) -> int:
    from whosathere.notify.email import set_email_password

    set_email_password(password)
    print("email password stored in Windows Credential Manager")
    return 0


def cmd_faces(action: str, name: str | None = None) -> int:
    from whosathere.enroll.store import OwnerStore

    store = OwnerStore(app_data_dir() / "owners.npz")
    if action == "list":
        names = store.names()
        if not names:
            print("no enrolled owners")
        else:
            for n in names:
                print(n)
        return 0
    if action == "manage":
        from whosathere.app.faces_gui import run_faces_manager

        run_faces_manager()
        return 0
    if action == "remove":
        assert name is not None
        if store.remove(name):
            print(f"removed '{name}'")
            return 0
        print(f"not found: '{name}'")
        return 1
    return 2


def cmd_calibrate() -> int:
    from whosathere.capture.camera import Camera
    from whosathere.enroll.store import NoOwnersError, OwnerStore
    from whosathere.vision.face import FaceMatcher, FacePipeline

    cfg = load_config()
    try:
        owners = OwnerStore(app_data_dir() / "owners.npz").load_all()
    except NoOwnersError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    matcher = FaceMatcher(owners, cfg.match_threshold)
    camera, pipeline = Camera(), FacePipeline()
    print("Look at the camera. Ctrl+C to stop. / Nhin vao camera. Ctrl+C de dung.")
    try:
        while True:
            frame = camera.read()
            if frame is not None:
                for e in pipeline.embeddings(frame):
                    ok, score = matcher.match(e)
                    print(f"score={score:.3f} owner={ok}")
            time.sleep(1)
    except KeyboardInterrupt:
        camera.close()
    return 0


def cmd_run() -> int:
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger(__name__)
    try:
        from whosathere.app.logs import setup_file_logging

        log_path = setup_file_logging()
        log.info("=== whosathere run starting (log: %s) ===", log_path)
    except Exception:
        log.exception("file logging unavailable; continuing with stderr only")

    from whosathere.app.single_instance import SingleInstance

    instance = SingleInstance()
    try:
        if not instance.acquire():
            message = (
                "WhoSatHere đang chạy rồi.\n"
                "Xem biểu tượng ở khay hệ thống (cạnh đồng hồ).\n\n"
                "WhoSatHere is already running — check the system tray."
            )
            if sys.platform == "win32":
                import ctypes

                ctypes.windll.user32.MessageBoxW(None, message, "WhoSatHere", 0x40)
            print(message, file=sys.stderr)
            return 0
        return _cmd_run_locked(log)
    finally:
        instance.release()


def _load_config_and_owners(log: logging.Logger):
    """First-run flow: load config, and if no owners are enrolled yet, hand
    off to the setup wizard. Returns (cfg, owners), or (None, None) if setup
    was declined/failed.

    The config MUST be reloaded after the wizard finishes: the wizard writes
    notifier settings (zalo/telegram enabled, chat_id) into config.yaml while
    it runs, and the copy loaded before it predates those writes — building
    notifiers from the stale copy dispatched every first-run alert to zero
    channels.
    """
    from whosathere.enroll.store import NoOwnersError, OwnerStore

    cfg_path = config_path()
    created = not cfg_path.exists()
    ensure_config()
    if created:
        print(f"created default config at {cfg_path}")

    cfg = load_config()
    try:
        owners = OwnerStore(app_data_dir() / "owners.npz").load_all()
    except NoOwnersError as e:
        wizard_ok = False
        try:
            from whosathere.app.setup_wizard import run_setup_wizard

            wizard_ok = run_setup_wizard()
        except Exception:
            log.exception("setup wizard failed to launch")
            wizard_ok = False
        if not wizard_ok:
            print(f"error: {e}", file=sys.stderr)
            return None, None
        owners = OwnerStore(app_data_dir() / "owners.npz").load_all()
        cfg = load_config()
    return cfg, owners


def zalo_command_step(agent, notifier, token: str, chat_id: str, host: str, sleep=time.sleep) -> None:
    """One round of the "tat canh" chat command (disarm from the phone).

    Zalo hands each message to exactly one getUpdates caller, and the bot may
    be shared with other machines and other tools. So: only poll while this
    machine is on guard, and after catching a message that is not ours, say so
    and stay off the bot for a minute so the re-send reaches someone else.
    """
    from whosathere.notify.base import Alert
    from whosathere.notify.zalo import disarm_target, is_for_device, poll_texts
    from whosathere.policy.engine import State

    if agent.policy.state is State.DISARMED:
        sleep(5)
        return
    texts = poll_texts(token, chat_id)
    if not texts:
        # getUpdates often answers at once instead of long-polling; don't spin on it.
        sleep(2)
    for text in texts:
        target = disarm_target(text)
        if target is not None and is_for_device(target, host):
            agent.disarm()
            notifier.send(
                Alert(
                    f"🔕 WhoSatHere [{host}]: đã tắt canh",
                    "Máy khác còn canh thì nhắn lại lần nữa.",
                    None,
                )
            )
        else:
            notifier.send(
                Alert(f"↪ WhoSatHere [{host}]", "Lệnh này không phải của máy này, anh gửi lại lần nữa.", None)
            )
            sleep(60)


def _cmd_run_locked(log: logging.Logger) -> int:
    from whosathere.app.agent import Agent
    from whosathere.app.tray import Tray
    from whosathere.capture.camera import Camera
    from whosathere.enroll.store import NoOwnersError, OwnerStore
    from whosathere.incident.recorder import IncidentRecorder
    from whosathere.notify.base import Dispatcher
    from whosathere.notify.email import EmailNotifier, get_email_password
    from whosathere.notify.telegram import TelegramNotifier, get_telegram_token
    from whosathere.notify.webhook import WebhookNotifier
    from whosathere.notify.zalo import ZaloNotifier, get_zalo_token
    from whosathere.policy.engine import PolicyEngine, State
    from whosathere.triggers import make_session_trigger
    from whosathere.vision.face import FaceMatcher, FacePipeline
    from whosathere.vision.gate import MotionGate

    cfg, owners = _load_config_and_owners(log)
    if cfg is None:
        return 1

    notifiers = []
    if cfg.telegram.enabled:
        try:
            token = get_telegram_token()
        except Exception:
            log.exception("failed to read telegram token from keyring")
            token = None
        if token:
            notifiers.append(TelegramNotifier(cfg.telegram.chat_id, token))
        else:
            print(
                "warning: telegram enabled but no token (keyring may be unavailable); "
                "run: whosathere set-telegram-token <TOKEN>",
                file=sys.stderr,
            )
    if cfg.zalo.enabled:
        try:
            zalo_token = get_zalo_token()
        except Exception:
            log.exception("failed to read zalo token from keyring")
            zalo_token = None
        if zalo_token:
            notifiers.append(ZaloNotifier(cfg.zalo.chat_id, zalo_token))
        else:
            print(
                "warning: zalo enabled but no token (keyring may be unavailable); "
                "run: whosathere set-zalo-token <TOKEN> / "
                "canh bao: da bat zalo nhung chua co token; "
                "chay: whosathere set-zalo-token <TOKEN>",
                file=sys.stderr,
            )
    if cfg.email.enabled and cfg.email.smtp_host and cfg.email.to:
        try:
            password = get_email_password()
        except Exception:
            log.exception("failed to read email password from keyring")
            password = None
        if password:
            notifiers.append(EmailNotifier(cfg.email, password))
        else:
            print(
                "warning: email enabled but no password (keyring may be unavailable); "
                "run: whosathere set-email-password <PASSWORD> / "
                "canh bao: da bat email nhung chua co mat khau; "
                "chay: whosathere set-email-password <PASSWORD>",
                file=sys.stderr,
            )
    if cfg.webhook_url:
        notifiers.append(WebhookNotifier(cfg.webhook_url))

    incidents_dir = app_data_dir() / "incidents"
    camera = Camera()
    agent = Agent(
        config=cfg,
        camera=camera,
        pipeline=FacePipeline(),
        matcher=FaceMatcher(owners, cfg.match_threshold),
        gate=MotionGate(),
        policy=PolicyEngine(cfg),
        recorder=IncidentRecorder(incidents_dir, cfg.incident_quota_mb),
        dispatcher=Dispatcher(notifiers),
    )

    if cfg.zalo.enabled and zalo_token:
        zalo = ZaloNotifier(cfg.zalo.chat_id, zalo_token)

        def zalo_commands():
            while True:
                try:
                    zalo_command_step(agent, zalo, zalo_token, cfg.zalo.chat_id, device_label(cfg))
                except Exception as e:
                    log.warning("zalo commands: %s", e)
                    time.sleep(30)

        threading.Thread(target=zalo_commands, daemon=True, name="zalo-commands").start()

    trigger = make_session_trigger()
    trigger.start(on_lock=agent.on_lock, on_unlock=agent.on_unlock)
    if getattr(trigger, "error", None):
        print(
            "warning: session lock detection unavailable — use tray Arm / "
            "khong bat duoc su kien khoa may - dung menu Arm tren tray",
            file=sys.stderr,
        )

    running = True

    def quit_():
        nonlocal running
        running = False

    def reload_faces():
        """Rebuild the agent's FaceMatcher from the owner store on disk.
        Passed into Tray as the faces-manager's on_change callback, so
        adding/re-enrolling/removing a face from the tray dialog takes
        effect on the next agent.step() without restarting the app.
        """
        try:
            new_owners = OwnerStore(app_data_dir() / "owners.npz").load_all()
        except NoOwnersError:
            log.warning(
                "faces manager left no enrolled owners - keeping the previous matcher"
            )
            return
        agent.set_matcher(FaceMatcher(new_owners, cfg.match_threshold))
        log.info("faces reloaded: matcher now has %d embeddings", len(new_owners))

    def reload_settings():
        # Agent, policy and the Zalo thread all read this same cfg object.
        new = load_config()
        cfg.device_name = new.device_name
        cfg.min_presence_s = new.min_presence_s
        log.info("settings reloaded: device=%s min_presence_s=%s", device_label(cfg), cfg.min_presence_s)

    tray = Tray(
        agent, incidents_dir, on_quit=quit_, reload_faces=reload_faces, reload_settings=reload_settings
    )

    def loop():
        while running:
            try:
                agent.step()
            except Exception:
                log.exception("agent step failed")
            tray.refresh(agent.policy.state is not State.DISARMED, agent.camera_ok)
            time.sleep(cfg.frame_interval_s)

    if sys.platform == "darwin":
        # AppKit only runs on the main thread: the tray takes it, the agent
        # loop moves to a worker. tray.run() returns when Quit stops the icon.
        worker = threading.Thread(target=loop, name="agent-loop")
        worker.start()
        tray.run()
        running = False
        worker.join()
    else:
        tray.run_detached()
        loop()
    trigger.stop()
    camera.close()
    return 0


def cmd_setup() -> int:
    from whosathere.app.setup_wizard import run_setup_wizard

    ok = run_setup_wizard()
    return 0 if ok else 1


def cmd_uninstall(*, yes: bool, delete_data: bool) -> int:
    from whosathere.app.uninstall import uninstall_cleanup

    if not yes:
        ans = input(
            "Go cai dat WhoSatHere? (xoa autostart + token da luu) [y/N] "
            "/ Uninstall WhoSatHere? [y/N] "
        )
        if ans.strip().lower() not in ("y", "yes"):
            print("cancelled / da huy")
            return 0
        ans = input(
            "Xoa luon du lieu (khuon mat, config, incidents)? [y/N] "
            "/ Also delete data? [y/N] "
        )
        delete_data = ans.strip().lower() in ("y", "yes")

    for line in uninstall_cleanup(delete_data=delete_data):
        print(line)
    if getattr(sys, "frozen", False):
        print(
            "done - now delete the program folder (Uninstall.bat does this for you) / "
            "xong - gio xoa thu muc chuong trinh (Uninstall.bat tu lam buoc nay)"
        )
    else:
        print("done - now run: pip uninstall whosathere")
    return 0


def cmd_autostart(action: str) -> int:
    from whosathere.app.autostart import disable_autostart, enable_autostart

    if action == "on":
        enable_autostart()
        print("autostart enabled - WhoSatHere will start at login")
    else:
        disable_autostart()
        print("autostart disabled")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="whosathere", description="A security camera for your computer")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    e = sub.add_parser("enroll")
    e.add_argument("--name", required=True)
    t = sub.add_parser("set-telegram-token")
    t.add_argument("token")
    z = sub.add_parser("set-zalo-token")
    z.add_argument("token")
    ep = sub.add_parser("set-email-password")
    ep.add_argument("password")
    sub.add_parser("calibrate")
    sub.add_parser("setup")
    sub.add_parser("settings")
    a = sub.add_parser("autostart")
    a.add_argument("action", choices=["on", "off"])
    u = sub.add_parser("uninstall")
    u.add_argument("--yes", action="store_true", help="no prompts / khong hoi lai")
    u.add_argument(
        "--delete-data",
        action="store_true",
        help="also delete faces/config/incidents / xoa luon du lieu",
    )
    f = sub.add_parser("faces")
    faces_sub = f.add_subparsers(dest="faces_action", required=True)
    faces_sub.add_parser("list")
    faces_sub.add_parser("manage")
    faces_remove = faces_sub.add_parser("remove")
    faces_remove.add_argument("name")
    if len(sys.argv) == 1:
        sys.argv.append("run")
    args = p.parse_args()
    if args.cmd == "run":
        return cmd_run()
    if args.cmd == "enroll":
        return cmd_enroll(args.name)
    if args.cmd == "set-telegram-token":
        return cmd_set_token(args.token)
    if args.cmd == "set-zalo-token":
        return cmd_set_zalo_token(args.token)
    if args.cmd == "set-email-password":
        return cmd_set_email_password(args.password)
    if args.cmd == "calibrate":
        return cmd_calibrate()
    if args.cmd == "setup":
        return cmd_setup()
    if args.cmd == "settings":
        from whosathere.app.settings_gui import run_settings

        run_settings()
        return 0
    if args.cmd == "autostart":
        return cmd_autostart(args.action)
    if args.cmd == "uninstall":
        return cmd_uninstall(yes=args.yes, delete_data=args.delete_data)
    if args.cmd == "faces":
        if args.faces_action == "remove":
            return cmd_faces("remove", args.name)
        return cmd_faces(args.faces_action)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
