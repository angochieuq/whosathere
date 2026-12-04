**English** | [Tiếng Việt](README.vi.md)

<p align="center">
  <img src="assets/logo.svg" alt="WhoSatHere logo" width="128">
</p>
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-wordmark-dark.svg">
    <img src="assets/logo-wordmark-light.svg" alt="WhoSatHere — A security camera for your computer" width="480">
  </picture>
</p>

# WhoSatHere

*Your lock screen keeps them out. WhoSatHere shows you who tried.*

<p align="center">
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Setup.exe"><b>⬇️&nbsp;Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-macOS.zip"><b>⬇️&nbsp;macOS</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Linux-x86_64.tar.gz"><b>⬇️&nbsp;Linux</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases">all releases</a>
</p>

## The lock screen stops them — it just never tells you

Everything protecting your PC today — the lock screen, your password, Windows Hello — is built to *prevent*. None of it can answer the question you actually ask when you come back to your desk and something feels off:

> **"Did someone sit here while I was gone — and who was it?"**

A lock screen fails silently in both directions. If it held, you never learn that someone tried. If it didn't, you never learn what they did. Either way, the person walks away anonymous — and does it again tomorrow.

WhoSatHere closes that gap using the webcam your machine already has. Enroll your face once; whenever the screen locks, it quietly watches the chair. If it's you, nothing happens — ever. If it's not you, you get:

- **A face, not a suspicion.** Webcam photos of whoever sat down, from the first seconds — the shots that turn "I think someone used my laptop" into "it was this person."
- **An alert on your phone within seconds**, over Telegram, Zalo, email, or your own webhook — while they are still in the chair, not hours later.
- **What they did, not just that they were there.** If they get past the lock, WhoSatHere adds periodic screenshots and the title of every window they open.
- **Evidence that holds up.** Each incident lands in its own timestamped folder with photos and a `timeline.jsonl` of every event — something you can actually show HR, your family, or the police.

Everything runs locally on your machine — no cloud backend, no account, no one else's server seeing your camera. Open source, MIT-licensed.

WhoSatHere is not access control, encryption, or anti-theft software, and it never blocks anyone. It is the detection and identification layer your lock screen is missing: the lock is the door — this is the camera pointed at it.

## How it works

WhoSatHere runs as a small tray application driven by a state machine:

```
DISARMED --(session lock / manual arm)--> ARMED
ARMED --(motion + face does NOT match owner, >= N frames in window T)--> INCIDENT
ARMED --(face matches owner)--> stays ARMED, does nothing (silent)
ARMED --(session unlock)--> GRACE   # don't yet know who unlocked it
GRACE --(owner's face matches within grace_period_s)--> DISARMED
GRACE --(stranger, or no owner face seen before timeout)--> INCIDENT (screenshot mode)
INCIDENT --(owner's face seen 2x in a row, or Disarm from the tray)--> DISARMED
```

By default it takes `suspect_frames = 3` frames of an unmatched face within `suspect_window_s = 10` seconds to trigger an incident — enough to ignore someone briefly walking past behind you, but fast enough to catch someone who sits down and looks at the screen. Still getting alerts from people walking past? Set *Settings → Alert only after a stranger stays* (`min_presence_s`) to 10–20 seconds.

**Evidence capture happens in two phases**, because Windows itself limits what's possible:

1. **While the screen is locked (ARMED):** only webcam photos are captured. Windows blocks all applications, including WhoSatHere, from capturing the secure desktop (the lock screen itself), so screenshots aren't possible here — and they wouldn't tell you anything useful anyway, since the screen is just the lock prompt.
2. **Once the session has been unlocked by someone who isn't recognized (GRACE → INCIDENT):** WhoSatHere adds periodic full-screen screenshots and logs of the active window title on top of the webcam captures. This is the phase that answers "what is this person actually doing on my machine?"

Every incident is written to its own timestamped folder with a `timeline.jsonl` log of every event, alongside the captured images.

## Install

**Recommended: the Windows installer.**
[Download **`WhoSatHere-Setup.exe`**](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Setup.exe)
from the [Releases page](https://github.com/angochieuq/whosathere/releases)
and run it — a standard Windows setup (English/Vietnamese) that needs no
admin rights and no Python. It installs per-user, creates Start Menu and
Desktop shortcuts, and registers WhoSatHere in *Settings → Apps → Installed
apps*. Or build it from source in two steps:

```bash
pyinstaller packaging/whosathere.spec   # -> dist/whosathere/  (portable app)
iscc packaging/installer.iss            # -> dist/WhoSatHere-Setup.exe
```

To refresh an install you already have, `packaging/update-local.bat` copies a fresh
onedir build over it without touching the uninstaller.

**macOS and Linux (new in 1.1, experimental).** These builds come out of CI
and pass the automated tests there, but have not yet been exercised on real
desktops the way the Windows build has — please report what breaks.

- **macOS (Apple Silicon):** download
  [`WhoSatHere-macOS.zip`](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-macOS.zip), unzip, and move
  `WhoSatHere.app` to *Applications*. The app is not signed, so the first
  launch needs *right-click → Open* (or
  `xattr -dr com.apple.quarantine /Applications/WhoSatHere.app`). Allow
  **Camera** when asked, and **Screen Recording** in *System Settings →
  Privacy & Security* if you want screenshots in incidents. It lives in the
  menu bar; there is no Dock icon. CLI commands:
  `/Applications/WhoSatHere.app/Contents/MacOS/whosathere-cli <command>`.
- **Linux (x86_64):** download
  [`WhoSatHere-Linux-x86_64.tar.gz`](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Linux-x86_64.tar.gz),
  extract it anywhere, and run `./whosathere/whosathere` (CLI:
  `./whosathere/whosathere-cli`). Arm-on-lock reads systemd-logind's
  `LockedHint` through `loginctl` (GNOME and KDE set it); without it, arm from
  the tray. The tray menu needs an AppIndicator/StatusNotifier host (on GNOME:
  the *AppIndicator* extension), and tokens are stored through the Secret
  Service (GNOME Keyring / KWallet).

Platform differences: the active-window title in incident logs is
Windows-only, and data lives in `~/Library/Application Support/WhoSatHere`
(macOS) or `~/.local/share/WhoSatHere` (Linux) instead of
`%LOCALAPPDATA%\WhoSatHere`.

Alternatives:

- **Portable:** just copy the `dist/whosathere/` folder anywhere and
  double-click `whosathere.exe` — no install step at all.
- **pip** (Python 3.11+ on Windows, macOS, or Linux):

  ```bash
  pip install whosathere
  ```

### Uninstall

- **Installed with `WhoSatHere-Setup.exe`:** uninstall from *Settings → Apps →
  Installed apps → WhoSatHere* (or run `unins000.exe` next to
  `whosathere.exe`). The uninstaller stops the app, removes the
  start-with-Windows entry, deletes the stored Telegram/Zalo tokens and email
  password from Windows Credential Manager, and asks whether to also delete
  your data (enrolled faces, config, captured incidents).
- **Portable build:** double-click **`Uninstall.bat`** in the program folder —
  same cleanup, then it deletes the program folder itself.
- **pip install:** run `whosathere uninstall` (same cleanup, interactive
  prompts; add `--yes` and optionally `--delete-data` for non-interactive
  use), then `pip uninstall whosathere`.

## Quick start

**Option 1 (recommended): double-click `whosathere.exe`.** If no face has been
enrolled yet, a first-run setup wizard walks you through enrolling your face
via a live camera preview, optionally wiring up Telegram, Zalo, and/or email
alerts (each with its own "send test" button), and turning on
start-with-Windows — no terminal required. You can re-open it any time with
`whosathere setup` (or `whosathere-cli.exe setup` from the packaged build).

**Option 2 (command line):**

```bash
# 1. Enroll your face (opens the webcam, captures 8 samples by default)
whosathere enroll --name "anh"

# 2. Store your Telegram bot token securely (Windows Credential Manager)
whosathere set-telegram-token <YOUR_BOT_TOKEN>

# 3. Edit the config to enable Telegram and set your chat id
#    (config lives at %LOCALAPPDATA%\WhoSatHere\config.yaml)
#    telegram:
#      enabled: true
#      chat_id: "123456789"

# 4. Run WhoSatHere (starts the tray app and arms on the next lock)
whosathere run
```

Optional: `whosathere calibrate` streams live match scores against your enrolled face so you can sanity-check `match_threshold` before relying on it, and `whosathere autostart {on,off}` toggles launching WhoSatHere automatically when you log into Windows. `whosathere faces list` / `whosathere faces remove <name>` manage enrolled faces from the command line.

The tray icon shows armed (red) vs. disarmed (green) at a glance, with a right-click menu for **Arm now**, **Disarm**, **Open incidents**, **Manage faces** (add, re-enroll, or remove enrolled faces without restarting), **Settings** (device name and how long a stranger must stay before an alert; applies immediately), **Start with Windows**, and **Quit**.

## Configuration

Config file: `%LOCALAPPDATA%\WhoSatHere\config.yaml` (created with defaults on first run).

| Field | Default | Meaning |
|---|---|---|
| `frame_interval_s` | `1.5` | Seconds between webcam frames while armed. Lower = more responsive, more CPU. |
| `suspect_frames` | `3` | Number of unmatched-face frames required within `suspect_window_s` before an incident is raised. |
| `suspect_window_s` | `10.0` | Sliding window (seconds) in which `suspect_frames` must occur. |
| `min_presence_s` | `0.0` | Seconds an unknown face must stay in view before an incident, so someone walking past is ignored (e.g. `15`). Frames more than `suspect_window_s` apart count as a new visit. `0` = alert as soon as `suspect_frames` is reached. Also editable from the tray: *Settings*. |
| `grace_period_s` | `60.0` | Seconds after an unlock to confirm it was the owner before escalating to `INCIDENT`. |
| `match_threshold` | `0.42` | Cosine-similarity threshold for a face to count as a match against the enrolled owner. Tune with `whosathere calibrate`. |
| `screenshot_interval_s` | `5.0` | Minimum seconds between screenshots in screenshot mode. Capture spacing also decays with incident age (5s for the first 30s, 10s until 5 minutes, then 60s) — the same schedule webcam photos follow — so a long incident doesn't produce thousands of near-identical files. |
| `incident_quota_mb` | `500` | Maximum total disk space for the incidents folder, re-checked every minute while an incident is running: oldest closed incidents are purged first, and if the active incident alone exceeds the quota, evidence capture stops (alerts and the timeline keep going). |
| `arm_on_lock` | `true` | Automatically arm when Windows locks the session (in addition to manual arm from the tray). |
| `device_name` | `""` | Name this machine in every alert, e.g. `WhoSatHere [PC HOME]: stranger detected`. Blank falls back to the Windows hostname. Set it when two installs share one bot token and chat id, or you cannot tell which computer an intruder photo came from. |
| `telegram.enabled` | `false` | Whether to send alerts via the Telegram notifier. |
| `telegram.chat_id` | `""` | Telegram chat ID to send alerts to (the bot token itself is stored separately via `whosathere set-telegram-token`, never in this file). |
| `zalo.enabled` | `false` | Whether to send alerts via the Zalo Bot notifier. |
| `zalo.chat_id` | `""` | Zalo chat ID to send alerts to (the bot token itself is stored separately via `whosathere set-zalo-token`, never in this file). |
| `email.enabled` | `false` | Whether to send alerts via the email (SMTP) notifier. |
| `email.smtp_host` | `""` | SMTP server hostname (e.g. `smtp.gmail.com`). |
| `email.smtp_port` | `587` | SMTP server port (587 for STARTTLS). |
| `email.username` | `""` | SMTP login, also used as the `From` address. |
| `email.to` | `""` | Address alerts are sent to. |
| `email.use_tls` | `true` | Whether to issue STARTTLS after connecting (the SMTP password itself is stored separately via `whosathere set-email-password`, never in this file). |
| `webhook_url` | `""` | If set, incident events are also POSTed as JSON to this URL (works with ntfy, Discord, Slack, or your own receiver). |

### Zalo alerts

WhoSatHere can also send alerts via the official [Zalo Bot
API](https://bot.zaloplatforms.com) — handy if Telegram isn't reachable in
your network but Zalo is. Create a bot at
[bot.zaloplatforms.com](https://bot.zaloplatforms.com) (sign in by scanning
the QR code with Zalo on your phone), which messages you back a token in
`id:secret` form. Store it with `whosathere set-zalo-token <TOKEN>` (Windows
Credential Manager — never written to `config.yaml`), then message the bot
once from your own Zalo account so it learns your chat id (visible via the
bot's `getUpdates` API — see the docs on bot.zaloplatforms.com), and set
`zalo.*` in the config as above. Note: unlike Telegram, the Zalo Bot API's
`sendPhoto` only accepts a public image URL, not raw bytes, so Zalo alerts
are always text — the incident photo stays in the local incidents folder
and the alert text says so. The setup wizard's Zalo tab does all of this for
you, including a "send test" button.

**Disarm from your phone:** while a machine is on guard, message the bot
`tat canh` (or `tắt canh`) and it disarms, same as the tray's Disarm, and
replies with its computer name. It re-arms at the next lock as usual. Zalo
delivers each message to only one reader, so if several machines (or other
tools) share one bot, each `tat canh` disarms one machine on guard — send it
again for the next one. To pick a machine, add its `device_name`:
`tat canh PC HOME`. A reader that catches a message meant for another
tool asks you to re-send and stays off the bot for a minute.

### Email alerts

WhoSatHere can send alerts over plain SMTP (stdlib `smtplib`/`email`, no
extra dependencies) as an alternative or addition to Telegram. Store the
SMTP password with `whosathere set-email-password <PASSWORD>` (Windows
Credential Manager — never written to `config.yaml`), then set `email.*` in
the config as above. If you use Gmail, Outlook, Yahoo, or iCloud, you'll
need an **App Password** rather than your normal account password (turn on
2-Step Verification first). The setup wizard's Email tab auto-detects the
SMTP settings for common providers (Gmail, Outlook/Hotmail/Live,
Office365, Yahoo, iCloud, Zoho, Fastmail) from the domain of the address you
type, so you only enter your email + app password — an **Advanced /
Nâng cao** section (shown automatically for unrecognized domains) lets you
type the SMTP host/port/TLS manually for anything else. The wizard also has
one-click buttons to open the Gmail App Password page, BotFather, the
@userinfobot chat-id lookup, and the Zalo bot console, plus a "send test"
button on each tab.

## Privacy & Ethics

- **Local-first.** There is no WhoSatHere server. Face recognition, matching, and evidence storage all happen on your machine. Data only leaves your computer through a channel you configure yourself (your own Telegram bot, your own Zalo bot, your own webhook).
- **Embeddings, not photos, at rest for matching.** Enrollment produces a 512-dimension face embedding used for comparison; it is not practically reversible back into a photo.
- **The webcam LED stays on by design.** WhoSatHere makes no attempt to suppress the hardware capture indicator. This is intentionally a transparent, overt defensive tool — not spyware.
- **Use responsibly.** Only run WhoSatHere on machines you own or are authorized to administer, and comply with local laws on recording and workplace surveillance in your jurisdiction. Evidence capture that includes other people's faces and screen activity is a real privacy responsibility — treat it that way.

## Limitations

- **No liveness detection.** Recognition is 2D-image-based (SCRFD detection + ArcFace-style embedding via InsightFace `buffalo_sc`). A sufficiently good printed photo or screen replay of the owner's face can, in principle, be matched as the owner. Liveness detection is on the roadmap, not in the MVP.
- **Not a defense against a privileged attacker.** Anyone with administrator rights on the machine can kill the WhoSatHere process, disable it, or tamper with its files. It cannot protect against an attacker who already controls the OS.
- **This is detection and deterrence, not access control.** WhoSatHere never blocks logins, never locks anyone out, and does not replace disk encryption, Windows Hello, or a strong account password. Think of it as a camera pointed at your chair, not a lock on your door.

## Troubleshooting

**Camera won't open, or the live preview never shows a picture.** This is
almost always one of two things:

1. **Another app is already using the camera** (a video call, another
   instance of WhoSatHere, Windows Camera app, etc.) — close it and try
   again.
2. **Windows is blocking desktop apps from the camera.** Open
   *Settings → Privacy & security → Camera* and make sure **"Let desktop
   apps access your camera"** is turned on. The setup wizard's camera-error
   screen has a direct **"Mở cài đặt quyền Camera / Open camera privacy
   settings"** button that jumps straight there — no need to hunt through
   Settings yourself.

`whosathere enroll` prints the same hint if it captures 0 face samples.

**What the tray icon means.** The tray always shows the WhoSatHere logo
with a status dot: **red (REC)** = armed and watching, **green** = disarmed
(not watching), **yellow** = camera currently unavailable — WhoSatHere keeps
retrying with backoff and the dot returns to red/green automatically once
the camera is reachable again. Hovering the icon shows the state as text.

**The webcam LED is off — is it working?** By design the camera is only
open (LED on) while **armed**: after the screen locks, or after *Arm now*
from the tray. While disarmed the camera is fully released and the LED is
off — that's the privacy guarantee, not a bug. Check the tray dot instead.

**Diagnosing problems.** The app writes a log to
`%LOCALAPPDATA%\WhoSatHere\logs\whosathere.log` (state changes, face
observations, camera and notifier errors) — attach it when reporting an
issue.

## Roadmap

- Signed and notarized macOS build; macOS and Linux tested on real hardware.
- Optional failed-password trigger (Windows Security Event 4625), for environments where that's available.
- Liveness detection to reduce photo-spoofing risk.
- More notifiers: native Discord, ntfy.
- DPAPI-based encryption of the incident timeline at rest.
- Signed installer binaries published as GitHub Releases.

## Contributing

Issues and pull requests are welcome. This is an early-stage MVP, most mature on Windows; testing the macOS/Linux builds on real machines or adding a notifier is a great place to start. Please include tests for behavioral changes — see `docs/testing.md` for the manual end-to-end checklist that complements the automated test suite.

## License

MIT. See [LICENSE](LICENSE).
