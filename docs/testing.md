# Manual E2E testing checklist

Automated unit tests (`pytest`) cover the policy state machine, motion gate,
notifier retry logic, and config validation with fixtures and mocks. They do
not exercise a real webcam, a real Windows lock/unlock session, a real
Telegram bot, or a real web browser being launched. Before a release, walk
through this checklist on a real Windows machine with a working webcam.

## Prerequisites

- Windows 10/11 machine with a working webcam (built-in or USB).
- A Telegram bot token and a chat id to receive alerts (see
  [README.md](../README.md#quick-start) for how to obtain and configure one).
- Optionally, a Zalo bot token and chat id (see
  [README.md](../README.md#zalo-alerts) for how to obtain one).
- WhoSatHere installed in a virtualenv: `pip install -e .[dev]` from the repo
  root, or `pip install whosathere` from PyPI.
- A second person, or a photo of a different face, to act as the "stranger."

## 0. First-run setup wizard (fresh machine)

The wizard (`src/whosathere/app/setup_wizard.py`) is the primary onboarding
path for non-technical users double-clicking the packaged `.exe`. It has no
automated GUI test coverage (only its extracted logic --
`EnrollCollector`/`save_telegram_settings`/`send_test_telegram`/
`save_zalo_settings`/`send_test_zalo`/`save_email_settings`/`send_test_email`/
`resolve_email_settings` (and `smtp_preset_for` in
`src/whosathere/notify/email.py`, which it wraps) -- is unit tested), so
walk through it manually before a release:

- [ ] Delete `%LOCALAPPDATA%\WhoSatHere\owners.npz` (and back up first if you
      care about your existing enrollment).
- [ ] Double-click `dist/whosathere/whosathere.exe` (or run `whosathere run`
      / `whosathere setup` from source).
- [ ] **Expect:** the wizard window appears (no console window from the
      windowed exe) titled "WhoSatHere — Thiết lập lần đầu / First-time
      setup".
- [ ] Page 1 (Welcome): read the 3 bullets, click **Next**.
- [ ] Page 2 (Enroll): live camera preview appears; webcam LED turns on.
      **Start scan** is disabled and reads "Đang tải model… / Loading
      model…" briefly, then becomes clickable once the face model finishes
      loading in the background.
- [ ] Click **Start scan**, look at the camera, gently turn your head
      left/right. Progress label counts up to `8/8` and **Next** becomes
      enabled once done.
- [ ] Unplug/cover the camera and re-enter page 2 (or start the wizard with
      no camera attached): **Expect** a clear error message and a **Retry**
      button after a few seconds; plugging the camera back in and clicking
      Retry resumes the preview.
- [ ] Turn **off** *Settings → Privacy & security → Camera → "Let desktop
      apps access your camera"*, then launch the wizard (or re-enter page
      2). **Expect** the same clear camera-error message plus a **"Mở cài
      đặt quyền Camera / Open camera privacy settings"** button next to
      Retry; clicking it opens the Windows camera privacy settings page
      directly (`ms-settings:privacy-webcam`). Turn the toggle back **on**
      and click **Retry**: the live preview resumes.
- [ ] Click **Next** to page 3 (Alerts, optional): the page has three tabs,
      **Telegram**, **Zalo**, and **Email**.
- [ ] Telegram tab: click **Mở BotFather / Open BotFather** — expect the
      default browser to open `https://t.me/BotFather`. Click **Lấy chat id
      (@userinfobot) / Get chat id** — expect it to open
      `https://t.me/userinfobot`. Then paste a bot token and chat id, click
      **Gửi thử / Send test** — expect a ✔ result and the test message to
      arrive in Telegram. Try an invalid token: expect a generic "Không gửi
      được — kiểm tra token/chat id" message with **no** raw exception text
      or token shown anywhere.
- [ ] Click **Lưu / Save** on the Telegram tab — expect it to advance to
      page 4. Confirm `config.yaml` now has `telegram.enabled: true` and the
      chat id, and that the token itself is **not** in `config.yaml` (it
      went to the OS credential manager).
- [ ] Zalo tab: click **Mở trang tạo bot Zalo / Open Zalo bot console** —
      expect the default browser to open `https://bot.zaloplatforms.com`.
      Create a bot there, message it once from your phone, paste the token
      and chat id, click **Gửi thử / Send test** — expect a ✔ result and the
      test message to arrive in Zalo (as text; Zalo's Bot API can't take raw
      photo bytes so it's text-only by design). Try an invalid token: expect
      the same generic "Không gửi được — kiểm tra token/chat id" message
      with **no** raw exception text or token shown anywhere.
- [ ] Click **Lưu / Save** on the Zalo tab — expect it to advance to page 4.
      Confirm `config.yaml` now has `zalo.enabled: true` and the chat id,
      and that the token itself is **not** in `config.yaml` (it went to the
      OS credential manager).
- [ ] Email tab, auto-detect: type a Gmail address (e.g.
      `you@gmail.com`) into **Email của bạn / Your email** — expect the
      **Nâng cao / Advanced** section to stay collapsed and a green
      "✓ Tự nhận cấu hình smtp.gmail.com / auto-detected" label to appear
      immediately (no need to type anything into host/port). Try an
      Outlook/Yahoo/iCloud address too and confirm each auto-detects its own
      host.
- [ ] Email tab, unknown provider: clear the email field and type an address
      at a domain not in the preset list (e.g. `you@company.com`) — expect
      the green auto-detect label to disappear and the **Nâng cao /
      Advanced** section (SMTP host/port/TLS fields) to expand
      automatically so you can fill them in by hand. Click **Gửi thử / Send
      test** with Advanced still empty — expect the inline error "Không rõ
      nhà cung cấp email — mở Nâng cao để nhập máy chủ / Unknown provider —
      open Advanced".
- [ ] Email tab, App Password link: click **Tạo App Password cho Gmail /
      Create Gmail App Password** — expect the default browser to open
      `https://myaccount.google.com/apppasswords`.
- [ ] Email tab, send/save: with a real account configured (Gmail App
      Password recommended), enter email + app password (or fill Advanced
      for an unknown provider), click **Gửi thử / Send test** — expect a ✔
      result and a real email to arrive with subject **"WhoSatHere"**
      shortly after. Try a wrong password: expect a generic "Không gửi được
      — kiểm tra thông tin SMTP" message with **no** raw exception text or
      password shown anywhere.
- [ ] Click **Lưu / Save** on the Email tab — expect it to advance to page
      4. Confirm `config.yaml` now has `email.enabled: true` plus the
      host/port/username/to/use_tls fields (username and to both equal to
      the email you typed), and that the password itself is **not** in
      `config.yaml` (it went to the OS credential manager).
- [ ] Alternatively, click **Bỏ qua / Skip** to verify you can skip Telegram,
      Zalo, and Email entirely and still reach page 4.
- [ ] Page 4 (Done): read the tray color legend, optionally check **Start
      with Windows**, click **Hoàn tất & chạy / Finish & run**.
- [ ] **Expect:** the wizard window closes and the tray app starts normally
      (tray icon appears, green/disarmed) using the face you just enrolled.
- [ ] If **Start with Windows** was checked, confirm the autostart registry
      entry was created (see step 8 below).
- [ ] Closing the wizard window early (the X button) at any page: **Expect**
      `whosathere run` prints the original "no enrolled owners" error to
      stderr and exits with code 1, instead of crashing.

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

Optionally, do the same for Zalo:

```bash
whosathere set-zalo-token <YOUR_BOT_TOKEN>
```

- [ ] Command reports the token was stored in Windows Credential Manager.
- [ ] Token does **not** appear in `%LOCALAPPDATA%\WhoSatHere\config.yaml`.

Edit `config.yaml` and set:

```yaml
telegram:
  enabled: true
  chat_id: "<your chat id>"
```

## 2b. Store the SMTP password (email alerts)

```bash
whosathere set-email-password <YOUR_SMTP_PASSWORD_OR_APP_PASSWORD>
```

- [ ] Command reports the password was stored in Windows Credential Manager.
- [ ] Password does **not** appear in `%LOCALAPPDATA%\WhoSatHere\config.yaml`.

Edit `config.yaml` and set:

```yaml
email:
  enabled: true
  smtp_host: "smtp.gmail.com"
  smtp_port: 587
  username: "you@gmail.com"
  to: "you@gmail.com"
  use_tls: true
```

- [ ] Run `whosathere run` and trigger an incident (see step 4 below):
      confirm an email arrives with subject **"WhoSatHere"** and the
      webcam photo attached.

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
- [ ] **Manage faces** opens the faces manager dialog (a second click while
      it's already open is a no-op instead of a second window). **Add
      face** prompts for a name then runs the same live-preview scan flow
      as the wizard; **Re-enroll** removes and re-adds the selected name;
      **Remove** deletes the selected name after a confirm dialog. After
      any change, confirm recognition updates without restarting
      WhoSatHere: add/re-enroll a face, close the dialog, and verify the
      newly-enrolled face is now silently recognized (or, after removing
      the only enrolled face, that a previously-recognized face now raises
      an incident).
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
- [ ] Repeat the wizard walkthrough (step 0 above) against the packaged
      `whosathere.exe` at least once per release — it's the path most users
      will actually take, and tcl/tk (`_tkinter`, `tcl86t.dll`, `tk86t.dll`)
      only gets bundled correctly if PyInstaller's `hook-_tkinter` runs,
      which a headless CI smoke test (argparse `-h` / `calibrate`) cannot
      verify by itself.
