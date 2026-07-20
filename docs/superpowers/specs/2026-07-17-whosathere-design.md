# WhoSatHere — Design Spec

**Ngày:** 2026-07-17
**Trạng thái:** Draft chờ duyệt
**Tagline:** *A security camera for your computer — Camera an ninh cho máy tính của bạn.*

---

## 1. Tổng quan / Overview

**VI:** WhoSatHere là công cụ mã nguồn mở biến webcam có sẵn của PC/laptop thành "camera an ninh" cho chính chiếc máy đó. Khi máy bị khóa màn hình (hoặc được kích hoạt thủ công), công cụ theo dõi ai ngồi vào vị trí: nếu nhận diện đúng chủ máy thì im lặng; nếu là người lạ thì lập tức ghi lại bằng chứng (ảnh webcam, screenshot khi phiên bị mở, log dòng thời gian) và gửi cảnh báo qua Telegram hoặc kênh khác do người dùng cấu hình.

**EN:** WhoSatHere is an open-source tool that turns your PC/laptop's built-in webcam into a security camera for the machine itself. While the screen is locked (or when manually armed), it watches who sits down: the enrolled owner passes silently; a stranger triggers immediate evidence capture (webcam photos, screenshots once the session is used, a timeline log) and an alert via Telegram or other user-configured channels.

### Khảo sát hiện trạng (2026-07)

Chưa có repo nào gộp đủ: session-aware trigger + nhận diện khuôn mặt chủ máy + thu bằng chứng + cảnh báo đa kênh + đa nền tảng. Gần nhất:

- **DoNotDisturb** (Objective-See): chỉ macOS, trigger mở nắp, không face recognition.
- **Prey / Pombo**: chống trộm thiết bị, không canh chỗ ngồi realtime, không nhận diện chủ.
- Các script hobby (lock screen bằng face recognition): không cảnh báo, không log, không đóng gói.
- **sentinel-lens**: face recognition + Telegram nhưng là camera giám sát chung, không gắn phiên đăng nhập PC.

## 2. Mục tiêu / Non-goals

### Mục tiêu MVP (Windows)

1. **Enrollment**: đăng ký khuôn mặt chủ máy (5–10 ảnh) qua wizard, lưu embedding local.
2. **Arm theo sự kiện khóa màn hình**: tự arm khi Windows lock, tự disarm khi chủ mở khóa + khuôn mặt khớp.
3. **Phát hiện người lạ**: motion gate → face detect → face match; mặt lạ xuất hiện ổn định N frame → tạo incident.
4. **Thu bằng chứng**: ảnh webcam liên tục trong incident; nếu phiên được mở khóa bởi người lạ → screenshot định kỳ + log tiêu đề cửa sổ active.
5. **Cảnh báo**: Telegram bot (ảnh + caption + thời gian), kiến trúc notifier dạng plugin.
6. **Log local**: incident lưu thư mục riêng, timeline JSONL, xoay vòng dung lượng.
7. **Tray app**: bật/tắt, trạng thái armed, mở thư mục incident, cấu hình cơ bản.

### Non-goals (MVP)

- macOS / Linux (phase 2 — kiến trúc phải chừa sẵn abstraction OS).
- Điện thoại (tương lai xa, ghi trong roadmap).
- Chống kẻ tấn công có quyền admin / tắt máy / che camera — tool là lớp *phát hiện & răn đe*, không phải chống can thiệp tuyệt đối.
- Video streaming realtime; chỉ chụp ảnh rời.
- Dùng lại hạ tầng Windows Hello: OS không mở API cho app thứ ba truy vấn danh tính → bắt buộc tự enrollment.

## 3. Kiến trúc / Architecture

Một process Python chạy trong user session (khởi động cùng Windows), tray icon, các module giao tiếp qua event bus nội bộ đơn giản (queue).

```
+---------------------------------------------------------------+
|                        WhoSatHere Agent                        |
|                                                               |
|  +-----------+   events   +----------------+                 |
|  | Triggers  |----------->|  Policy Engine  |                 |
|  | (OS hooks)|            |  (state machine)|                 |
|  +-----------+            +--------+-------+                 |
|                                    | arm/disarm, incident     |
|  +-----------+   frames   +--------v-------+   evidence      |
|  |  Camera   |----------->|    Watcher     |---------------+ |
|  | Capture   |            | motion→detect  |               | |
|  +-----------+            |  →recognize    |               | |
|                           +----------------+               | |
|  +-----------+                                +------------v-+|
|  | Screenshot|------------------------------->|   Incident   ||
|  | + WinLog  |         (khi phiên unlock)     |   Recorder   ||
|  +-----------+                                +------+-------+|
|                                                      |        |
|                                       +--------------v------+ |
|                                       | Notifiers (plugin)  | |
|                                       | Telegram | Webhook  | |
|                                       +---------------------+ |
+---------------------------------------------------------------+
```

### 3.1 Module

| Module | Nhiệm vụ | Công nghệ |
|---|---|---|
| `triggers/windows.py` | Bắt sự kiện lock/unlock phiên (WTS `WM_WTSSESSION_CHANGE`), resume from sleep | `pywin32` |
| `capture/camera.py` | Mở webcam, bắt frame theo nhịp cấu hình (mặc định 1 frame/1.5s khi armed) | OpenCV (backend MSMF) |
| `capture/screen.py` | Screenshot toàn màn hình + tên cửa sổ active (chỉ khi phiên đã unlock) | `mss`, `pywin32` |
| `vision/gate.py` | Motion gate: frame-diff, dưới ngưỡng thì bỏ qua, tiết kiệm CPU | OpenCV |
| `vision/face.py` | Detect (SCRFD) → align → embed (ArcFace) → cosine match với embedding chủ | `onnxruntime`, model InsightFace buffalo_sc |
| `enroll/wizard.py` | CLI/tray wizard chụp 5–10 ảnh, kiểm tra chất lượng (1 mặt, đủ sáng), lưu embedding | như trên |
| `policy/engine.py` | State machine DISARMED → ARMED → SUSPECT → INCIDENT; ngưỡng, debounce | thuần Python |
| `incident/recorder.py` | Ghi ảnh/screenshot/timeline JSONL vào `%LOCALAPPDATA%/WhoSatHere/incidents/<id>/`, xoay vòng theo quota | thuần Python |
| `notify/base.py` + `notify/telegram.py` | Interface `Notifier.send(incident_event)`; Telegram gửi ảnh + caption | `httpx` gọi Bot API trực tiếp |
| `app/tray.py` | Tray icon, menu Arm/Disarm/Open incidents/Settings, autostart | `pystray` + `Pillow` |
| `config.py` | `config.yaml` trong thư mục app data, validate | `pydantic` |

### 3.2 State machine (Policy Engine)

```
DISARMED --(session lock / manual arm)--> ARMED
ARMED --(motion + face KHÔNG khớp chủ, >= N frame trong cửa sổ T)--> INCIDENT
ARMED --(mặt khớp chủ)--> giữ ARMED, không làm gì (im lặng)
ARMED --(session unlock)--> GRACE  # chưa biết ai unlock
GRACE --(mặt khớp chủ trong 60s)--> DISARMED
GRACE --(mặt lạ hoặc không thấy chủ sau 60s)--> INCIDENT (kèm screenshot mode)
INCIDENT --(session unlock)--> INCIDENT (nâng cấp full mode)
INCIDENT --(thấy mặt chủ 2 lần liên tiếp, hoặc Disarm trên tray)--> DISARMED
```

Mặc định: `N = 3` frame mặt lạ trong `T = 10s` mới nổ incident (chống false positive người đi ngang). Người đi ngang phía sau không nhìn vào máy thường không đủ 3 frame có mặt hướng camera.

### 3.3 Luồng bằng chứng 2 pha

- **Pha khóa màn hình (ARMED):** chỉ chụp webcam. Windows không cho app chụp secure desktop, và cũng không cần — màn hình lúc đó là lock screen.
- **Pha bị mở khóa (GRACE→INCIDENT):** webcam + screenshot mỗi 5s + log tiêu đề cửa sổ active. Đây là lúc trả lời câu hỏi "kẻ lạ đang cố làm trò gì".

### 3.4 Nhận diện khuôn mặt

- Model: InsightFace **buffalo_sc** (SCRFD-500MF detect + MobileFaceNet/ArcFace embed) chạy `onnxruntime` CPU — nhẹ (~20MB), realtime trên CPU phổ thông, 100% local.
- Match: cosine similarity với tập embedding chủ máy; ngưỡng mặc định 0.42 (điều chỉnh được, kèm lệnh `whosathere calibrate` để user tự đo trên chính mặt mình).
- Nhiều chủ: hỗ trợ đăng ký nhiều "trusted faces" (vợ/chồng, đồng nghiệp tin cậy).
- Giới hạn ghi rõ trong README: nhận diện 2D có thể bị lừa bằng ảnh in chất lượng cao (không có liveness detection trong MVP); mục tiêu là phát hiện & răn đe, không phải kiểm soát truy cập.

## 4. Cảnh báo / Notifiers

Interface plugin:

```python
class Notifier(Protocol):
    name: str
    def send(self, event: IncidentEvent) -> None: ...
```

- **MVP:** `telegram` (Bot API, gửi `sendPhoto` + caption gồm thời gian, loại trigger, tên máy) và `webhook` (POST JSON — cửa mở cho ntfy/Discord/Slack/tự chế).
- Phase 2: email SMTP, Discord native, ntfy.sh.
- Gửi lỗi (mất mạng) → retry queue, ghi vào incident log để không mất bằng chứng.

## 5. Bảo mật & Riêng tư

1. **Local-first:** không server trung gian; dữ liệu chỉ rời máy qua kênh user tự cấu hình (Telegram token của chính user).
2. Lưu **embedding** khuôn mặt (vector 512 chiều), ảnh enrollment xoá được sau khi enroll; embedding không đảo ngược ra ảnh gốc một cách thực tế.
3. Thư mục incident lưu plaintext trong MVP (ưu tiên truy cập bằng chứng nhanh); mã hóa DPAPI cho timeline chuyển sang roadmap.
4. Token Telegram lưu bằng Windows Credential Manager (`keyring`), không plaintext trong config.
5. **Minh bạch:** đèn LED webcam sáng khi chụp — chấp nhận, đây là tool phòng thủ công khai, không phải spyware. README ghi rõ: chỉ dùng trên máy mình sở hữu/có thẩm quyền; tuân thủ luật ghi hình nơi làm việc của địa phương.
6. Không thu âm thanh (MVP) — giảm rủi ro pháp lý nghe lén.

## 6. Xử lý lỗi

- Webcam bị app khác chiếm / không có webcam → tray icon cảnh báo vàng + ghi log, thử lại theo backoff; không crash.
- Camera bị rút/che khi đang có incident → ghi sự kiện `camera_lost` vào timeline (cảnh báo Telegram riêng cho sự kiện này: roadmap).
- Model ONNX: insightface tự tải bộ `buffalo_sc` lần chạy đầu (host + verify SHA256 riêng của dự án: roadmap).
- Trigger WTS đăng ký fail → fallback polling `LogonUI.exe` process; ghi degraded mode vào log.

## 7. Testing

- **Unit:** policy state machine (bảng transition đầy đủ), motion gate với fixture frame, notifier retry, config validate.
- **Vision:** bộ ảnh fixture (mặt chủ giả lập / mặt lạ / không mặt) chạy qua pipeline detect+match, khóa ngưỡng bằng test.
- **E2E thủ công trên Windows:** kịch bản (1) chủ mở khóa bình thường → im lặng; (2) người lạ ngồi vào lúc khóa → incident + Telegram; (3) người lạ unlock được → screenshot mode. Checklist trong `docs/testing.md`.
- CI: GitHub Actions windows-latest chạy unit + vision test (CPU).

## 8. Đóng gói & Phân phối

- `pip install whosathere` (PyPI) cho dev; PyInstaller onedir (zip) cho end-user Windows trong MVP; Inno Setup installer: roadmap.
- Autostart: registry `HKCU\...\Run` (bật/tắt trong tray).
- README song ngữ: `README.md` (EN) + `README.vi.md` (VI), link chéo đầu file. License MIT.

## 9. Roadmap sau MVP

1. macOS (trigger `screenIsLocked` notification, TCC camera), Linux (logind DBus).
2. Trigger sai mật khẩu (Windows Event 4625 — cần quyền admin, làm optional).
3. Liveness detection chống ảnh in (blink/depth heuristic).
4. Notifier: email, Discord, ntfy. 
5. App di động nhận cảnh báo riêng (thay vì qua Telegram) — tầm xa.

## 10. Cấu trúc thư mục dự kiến

```
whosathere/
├── src/whosathere/
│   ├── app/         # tray, entrypoint, autostart
│   ├── triggers/    # windows.py (base.py chừa sẵn cho macos/linux)
│   ├── capture/     # camera.py, screen.py
│   ├── vision/      # gate.py, face.py, models/
│   ├── enroll/      # wizard.py
│   ├── policy/      # engine.py
│   ├── incident/    # recorder.py
│   ├── notify/      # base.py, telegram.py, webhook.py
│   └── config.py
├── tests/
├── docs/            # testing.md, specs/
├── README.md        # EN
├── README.vi.md     # VI
└── pyproject.toml
```
