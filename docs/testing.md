# Manual E2E testing checklist

Automated unit tests (`pytest`) cover the policy state machine, motion gate,
notifier retry logic, and config validation with fixtures and mocks. They do
not exercise a real webcam, a real Windows lock/unlock session, or a real
Telegram bot. Before a release, walk through this checklist on a real Windows
machine with a working webcam.

## Prerequisites

- Windows 10/11 machine with a working webcam (built-in or USB).
- A Telegram bot token and a chat id to receive alerts (see
  [README.md](../README.md#quick-start) for how to obtain and configure one).
- WhoSatHere installed in a virtualenv: `pip install -e .[dev]` from the repo
  root, or `pip install whosathere` from PyPI.
- A second person, or a photo of a different face, to act as the "stranger."

## 1. Enroll with a real camera

```bash
whosathere enroll --name "Your Name"
```

- [ ] Webcam LED turns on during capture.
- [ ] Command reports `enrolled N face samples for 'Your Name'` with `N > 0`.
- [ ] `%LOCALAPPDATA%\WhoSatHere\owners.npz` exists after the command exits.

## 2. Store the Telegram token

```bash
whosathere set-telegram-token <YOUR_BOT_TOKEN>
```

- [ ] Command reports the token was stored in Windows Credential Manager.
- [ ] Token does **not** appear in `%LOCALAPPDATA%\WhoSatHere\config.yaml`.

Edit `config.yaml` and set:

```yaml
telegram:
  enabled: true
  chat_id: "<your chat id>"
```

## 3. Calibrate (optional but recommended)

```bash
whosathere calibrate
```

- [ ] Looking at the camera prints `score=... owner=True` with a score
      comfortably above `match_threshold` (default `0.42`).
- [ ] Ctrl+C stops cleanly.

## 4. Run and verify the stranger-at-lock-screen path

```bash
whosathere run
```

- [ ] Tray icon appears, green (disarmed).
- [ ] Press Win+L to lock the session.
- [ ] Tray icon turns red (armed) shortly after the lock.
- [ ] Have a different face appear in front of the camera (a second person,
      or hold up a photo of someone else) and look at the camera for several
      seconds.
- [ ] **Expect:** a Telegram alert arrives with a photo and caption.
- [ ] **Expect:** a new folder under
      `%LOCALAPPDATA%\WhoSatHere\incidents\<id>\` containing webcam `.jpg`
      files and a `timeline.jsonl` log with the sequence of events.
- [ ] Unlock the session as the owner (log back in) to return to baseline
      before the next step.

## 5. Verify the silent-disarm path (owner unlocks)

```bash
whosathere run
```

- [ ] Lock the session (Win+L); tray goes red (armed).
- [ ] Unlock the session as the owner, looking at the camera as you do.
- [ ] **Expect:** no Telegram alert, no new incident folder.
- [ ] **Expect:** tray icon returns to green (disarmed) within
      `grace_period_s` (default 60s) of the unlock, once the owner's face is
      matched.

## 6. Verify the unlocked-by-stranger path (screenshot mode)

- [ ] Lock the session (Win+L); tray goes red (armed).
- [ ] Have someone who is not the enrolled owner unlock the session (e.g. a
      guest account, or simulate by having a colleague enter their own
      Windows credentials on a shared test machine).
- [ ] Within `grace_period_s` of the unlock, without the owner's face being
      matched, WhoSatHere should escalate to `INCIDENT`.
- [ ] **Expect:** the incident folder for this run contains, in addition to
      webcam `.jpg` files, periodic full-screen screenshots
      (`screenshot_interval_s`, default every 5s) and `timeline.jsonl`
      entries logging the active window title.
- [ ] **Expect:** a Telegram alert is sent for this incident as well.

## 7. Camera-covered scenario

- [ ] Cover the webcam (physical cover, tape, or unplug a USB camera) and
      lock the session.
- [ ] **Expect:** WhoSatHere does not crash. The console log prints a
      `camera unavailable` warning the first time a frame read fails, and the
      tray icon turns **yellow** while the camera is unavailable (this
      overrides the red/green armed/disarmed color).
- [ ] **Expect:** if an incident was already open when the camera was lost, a
      `camera_lost` event is appended to that incident's `timeline.jsonl`.
- [ ] **Expect:** the camera is retried with exponential backoff (starting at
      1s, doubling up to a 30s cap) rather than being polled continuously or
      given up on permanently.
- [ ] Uncover the camera and confirm normal operation resumes: the console
      log prints a `camera recovered` info message, the tray icon returns to
      red/green reflecting the armed state, and owner unlock still disarms
      silently (per step 5).

## 8. Tray menu sanity

- [ ] **Arm now** manually arms outside of a lock event.
- [ ] **Disarm** manually disarms.
- [ ] **Open incidents** opens the incidents folder in Explorer.
- [ ] **Start with Windows** toggles the autostart registry entry (verify
      with `whosathere autostart on` / `off` and checking
      `HKCU\...\Run` in `regedit`, or via the checkbox state in the menu).
- [ ] **Quit** stops the tray, unregisters the session trigger, and exits the
      process cleanly (no orphaned process in Task Manager).

## Release step: PyInstaller build

This is **not** run as part of routine testing (it's slow); run it once per
release candidate, on Windows, before publishing a build:

```bash
pip install pyinstaller
pyinstaller packaging/whosathere.spec
```

- [ ] `dist/whosathere/whosathere.exe` launches the tray app with no console
      window.
- [ ] Repeat the enroll → set-telegram-token → run smoke test (steps 1-2 and
      a quick pass of step 4) against the packaged `.exe` before tagging a
      release, since PyInstaller can miss hidden imports (e.g. `pystray`
      backends, `keyring` backends) that work fine from source.
