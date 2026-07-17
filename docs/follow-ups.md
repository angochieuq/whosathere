# Follow-ups

Non-blocking items identified during the final whole-branch review, deferred past the MVP merge.

- Unbounded active-incident growth: cap incident duration/size, and run quota enforcement periodically during a long-running incident, not just at close.
- Enrollment pacing/quality: retry on `None` frames instead of silently breaking, space out captures over time, and add a brightness/quality check before accepting a sample.
- Config strict-key validation plus a friendly error message when `config.yaml` top-level content isn't a mapping (e.g. a stray scalar or list).
- Document the policy engine's boundary operators (`>=`, `>`) for window/threshold comparisons so future edits don't accidentally flip inclusivity.
- Validate gate/face pipeline inputs (zero-norm embeddings, unexpected frame shape) instead of assuming well-formed arrays.
- `OwnerStore` rewrites the entire file on every save; no concurrency guard against simultaneous enroll/load.
- Add a unit test for `Camera`'s exponential backoff (retry timing, cap at 30s).
- `IncidentRecorder`/`Incident` shadow the builtin `dir` as a parameter/attribute name; also open a persistent log file handle instead of reopening `timeline.jsonl` on every `log()` call.
- Photo-less alert path: if JPEG encode fails, the alert is still sent with `photo_jpeg=None`, silently degrading to text-only — worth an explicit log line.
- `triggers/windows.py` has three near-identical unregister/destroy/cleanup blocks (setup failure, WM_DESTROY, and the final `finally`); DRY this up.
- Autostart command should launch via `pythonw.exe` (no console flash) and account for a frozen `.exe` distribution, not just `python -m whosathere`.
- Telegram/webhook alert captions could include a timestamp and hostname for easier triage across multiple machines.
- No trigger for resume-from-sleep; only WTS lock/unlock is handled today.
- Tray icon images are regenerated on every `refresh()` call instead of being cached per state.
- `set-telegram-token` takes the token as a plain CLI argument (visible in shell history/process list); consider `getpass` for interactive entry.
- No startup warning when zero notifiers are configured (Telegram disabled, no webhook) — incidents would be recorded locally but nobody gets alerted.
- CI risk: `insightface`'s sdist build step is slow/fragile on `windows-latest` runners; consider pinning a wheel or vendoring the model download.
- Timeline timestamps use UTC (`_now()` in `incident/recorder.py`) but nothing in the UI/docs clarifies this isn't local time; rename or document.
- Full-mode incident + re-lock: screenshot attempts against secure desktop every 5s log screenshot_failed spam; suppress while locked (pair with incident duration cap).
- Rasterize assets/logo.svg to .ico/.png for the tray app and future installer (tray currently draws simple state-colored circles at runtime).
