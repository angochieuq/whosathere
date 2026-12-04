[English](README.md) | **Tiếng Việt**

<p align="center">
  <img src="assets/logo.svg" alt="Logo WhoSatHere" width="128">
</p>
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-wordmark-dark.svg">
    <img src="assets/logo-wordmark-light.svg" alt="WhoSatHere — Camera an ninh cho máy tính của bạn" width="480">
  </picture>
</p>

# WhoSatHere

*Khóa màn hình ngăn được người lạ. WhoSatHere cho bạn biết đích danh đó là ai.*

<p align="center">
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Setup.exe"><b>⬇️&nbsp;Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-macOS.zip"><b>⬇️&nbsp;macOS</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Linux-x86_64.tar.gz"><b>⬇️&nbsp;Linux</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/angochieuq/whosathere/releases">tất cả bản phát hành</a>
</p>

## Khóa màn hình chặn được họ — nhưng không bao giờ cho bạn biết gì

Mọi thứ đang bảo vệ máy tính của bạn hôm nay — khóa màn hình, mật khẩu, Windows Hello — đều sinh ra để *ngăn chặn*. Nhưng không thứ nào trả lời được câu hỏi bạn thực sự bật ra khi quay lại bàn làm việc và cảm thấy có gì đó không ổn:

> **"Có ai đã ngồi vào máy mình lúc mình đi vắng không — và đó là ai?"**

Khóa màn hình thất bại trong im lặng ở cả hai chiều. Nếu khóa giữ được, bạn không bao giờ biết đã có người thử. Nếu không giữ được, bạn không bao giờ biết họ đã làm gì. Đằng nào kẻ đó cũng rời đi mà không để lại danh tính — và ngày mai lại làm tiếp.

WhoSatHere lấp đúng khoảng trống đó, bằng chính chiếc webcam có sẵn trên máy. Đăng ký khuôn mặt của bạn một lần; mỗi khi màn hình khóa, nó lặng lẽ canh chiếc ghế. Nếu là bạn — không có gì xảy ra, tuyệt đối. Nếu không phải bạn, bạn nhận được:

- **Một khuôn mặt, không phải một mối nghi ngờ.** Ảnh webcam của người vừa ngồi xuống, ngay từ những giây đầu — thứ biến "hình như có ai dùng máy mình" thành "chính là người này."
- **Cảnh báo về điện thoại trong vài giây**, qua Telegram, Zalo, email, hoặc webhook của riêng bạn — khi kẻ đó còn đang ngồi trên ghế, không phải nhiều giờ sau.
- **Họ đã làm gì, chứ không chỉ là họ đã ở đó.** Nếu họ vượt qua được màn hình khóa, WhoSatHere chụp thêm screenshot định kỳ và ghi lại tiêu đề mọi cửa sổ họ mở.
- **Bằng chứng đứng vững được.** Mỗi vụ việc nằm trong một thư mục riêng có timestamp, kèm ảnh và file `timeline.jsonl` ghi từng sự kiện — thứ bạn có thể đưa ra trước phòng nhân sự, gia đình, hay công an.

Mọi thứ chạy cục bộ trên máy bạn — không máy chủ trung gian, không cần tài khoản, không server của ai khác nhìn thấy camera của bạn. Mã nguồn mở, giấy phép MIT.

WhoSatHere không phải công cụ kiểm soát truy cập, không phải mã hóa, không phải phần mềm chống trộm, và không bao giờ chặn ai. Nó là lớp *phát hiện và chỉ mặt* mà khóa màn hình của bạn còn thiếu: khóa là cánh cửa — còn đây là chiếc camera chĩa vào cánh cửa đó.

## Cách hoạt động

WhoSatHere chạy như một ứng dụng tray nhỏ, vận hành theo state machine:

```
DISARMED --(khóa phiên / tự bật canh)--> ARMED
ARMED --(có chuyển động + mặt KHÔNG khớp chủ, >= N frame trong cửa sổ T)--> INCIDENT
ARMED --(mặt khớp chủ)--> giữ nguyên ARMED, im lặng, không làm gì
ARMED --(mở khóa phiên)--> GRACE   # chưa biết ai vừa mở khóa
GRACE --(mặt chủ khớp trong grace_period_s)--> DISARMED
GRACE --(người lạ, hoặc không thấy mặt chủ trước khi hết hạn)--> INCIDENT (chế độ screenshot)
INCIDENT --(thấy mặt chủ 2 lần liên tiếp, hoặc bấm Disarm trên tray)--> DISARMED
```

Mặc định, cần `suspect_frames = 3` frame mặt không khớp trong vòng `suspect_window_s = 10` giây mới kích hoạt incident — đủ để bỏ qua người đi ngang phía sau bạn trong chốc lát, nhưng vẫn đủ nhanh để bắt được người ngồi xuống và nhìn vào màn hình. Vẫn bị báo vì người đi ngang? Vào *Cài đặt → Chỉ báo khi người lạ ở lại ít nhất* (`min_presence_s`) và đặt 10–20 giây.

**Việc thu bằng chứng diễn ra theo 2 pha**, vì bản thân Windows đã giới hạn những gì có thể làm:

1. **Trong lúc màn hình đang khóa (ARMED):** chỉ chụp ảnh webcam. Windows chặn mọi ứng dụng, kể cả WhoSatHere, truy cập secure desktop (chính màn hình khóa), nên không thể chụp screenshot ở giai đoạn này — và cũng không cần thiết, vì lúc đó màn hình chỉ hiện màn hình khóa.
2. **Khi phiên đã bị mở khóa bởi người không được nhận diện (GRACE → INCIDENT):** WhoSatHere bổ sung screenshot toàn màn hình định kỳ và ghi log tiêu đề cửa sổ đang hoạt động, bên cạnh ảnh webcam. Đây là giai đoạn trả lời câu hỏi "người này đang thực sự làm gì trên máy của tôi?".

Mỗi incident được ghi vào một thư mục riêng có timestamp, kèm file `timeline.jsonl` log lại mọi sự kiện, cùng với các ảnh đã chụp.

## Cài đặt

**Khuyên dùng: bộ cài Windows.**
[Tải **`WhoSatHere-Setup.exe`**](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Setup.exe)
từ [trang Releases](https://github.com/angochieuq/whosathere/releases) rồi
chạy — bộ cài Windows chuẩn (có tiếng Việt), không cần quyền admin, không cần
Python. Nó cài theo từng người dùng, tạo shortcut ở Start Menu và Desktop, và
đăng ký WhoSatHere vào *Settings → Apps → Installed apps*. Hoặc build từ mã
nguồn qua hai bước:

```bash
pyinstaller packaging/whosathere.spec   # -> dist/whosathere/  (bản portable)
iscc packaging/installer.iss            # -> dist/WhoSatHere-Setup.exe
```

Muốn cập nhật bản đã cài sẵn: `packaging/update-local.bat` chép bản build onedir mới
đè lên, không đụng tới trình gỡ cài đặt.

**macOS và Linux (mới ở bản 1.1, thử nghiệm).** Hai bản này do CI build và
qua được bộ test tự động ở đó, nhưng chưa được chạy kỹ trên máy thật như bản
Windows — gặp lỗi xin báo lại.

- **macOS (Apple Silicon):** tải
  [`WhoSatHere-macOS.zip`](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-macOS.zip), giải nén rồi kéo
  `WhoSatHere.app` vào *Applications*. App chưa được ký, nên lần mở đầu phải
  *chuột phải → Open* (hoặc chạy
  `xattr -dr com.apple.quarantine /Applications/WhoSatHere.app`). Cho phép
  **Camera** khi được hỏi, và **Screen Recording** trong *System Settings →
  Privacy & Security* nếu muốn có ảnh chụp màn hình trong incident. App nằm
  trên thanh menu, không có icon ở Dock. Lệnh CLI:
  `/Applications/WhoSatHere.app/Contents/MacOS/whosathere-cli <lệnh>`.
- **Linux (x86_64):** tải
  [`WhoSatHere-Linux-x86_64.tar.gz`](https://github.com/angochieuq/whosathere/releases/latest/download/WhoSatHere-Linux-x86_64.tar.gz),
  giải nén ở đâu cũng được rồi chạy `./whosathere/whosathere` (CLI:
  `./whosathere/whosathere-cli`). Tự canh khi khoá máy dựa vào `LockedHint`
  của systemd-logind qua `loginctl` (GNOME và KDE có đặt); không có thì bật
  canh từ tray. Menu tray cần AppIndicator/StatusNotifier (trên GNOME: tiện
  ích *AppIndicator*), và token được lưu qua Secret Service (GNOME Keyring /
  KWallet).

Khác biệt giữa các nền tảng: tiêu đề cửa sổ đang mở trong log incident chỉ có
trên Windows, và dữ liệu nằm ở `~/Library/Application Support/WhoSatHere`
(macOS) hoặc `~/.local/share/WhoSatHere` (Linux) thay cho
`%LOCALAPPDATA%\WhoSatHere`.

Cách khác:

- **Portable:** chỉ cần chép thư mục `dist/whosathere/` tới đâu tuỳ bạn rồi
  double-click `whosathere.exe` — không cần bước cài đặt nào.
- **pip** (Python 3.11+ trên Windows, macOS hoặc Linux):

  ```bash
  pip install whosathere
  ```

### Gỡ cài đặt

- **Cài bằng `WhoSatHere-Setup.exe`:** gỡ trong *Settings → Apps → Installed
  apps → WhoSatHere* (hoặc chạy `unins000.exe` cạnh `whosathere.exe`). Trình
  gỡ sẽ tắt app, gỡ mục khởi động cùng Windows, xoá token Telegram/Zalo và mật
  khẩu email khỏi Windows Credential Manager, và hỏi bạn có muốn xoá luôn dữ
  liệu không (khuôn mặt đã đăng ký, config, bằng chứng đã chụp).
- **Bản portable:** double-click **`Uninstall.bat`** trong thư mục chương
  trình — dọn dẹp y hệt, sau đó tự xoá cả thư mục chương trình.
- **Bản pip:** chạy `whosathere uninstall` (dọn dẹp y hệt, có hỏi từng bước;
  thêm `--yes` và `--delete-data` nếu muốn chạy không cần hỏi), sau đó
  `pip uninstall whosathere`.

## Bắt đầu nhanh

**Cách 1 (khuyên dùng): double-click `whosathere.exe`.** Nếu chưa đăng ký
khuôn mặt nào, một wizard thiết lập lần đầu sẽ tự hướng dẫn bạn đăng ký mặt
qua camera preview trực tiếp, tuỳ chọn cấu hình cảnh báo Telegram, Zalo,
và/hoặc Email (mỗi cái đều có nút "gửi thử" riêng), và bật khởi động cùng
Windows — không cần dùng dòng lệnh. Bạn có thể mở lại wizard bất cứ lúc nào
bằng `whosathere setup` (hoặc `whosathere-cli.exe setup` với bản đóng gói).

**Cách 2 (dòng lệnh):**

```bash
# 1. Đăng ký khuôn mặt của bạn (mở webcam, chụp mặc định 8 mẫu)
whosathere enroll --name "anh"

# 2. Lưu token bot Telegram an toàn (Windows Credential Manager)
whosathere set-telegram-token <YOUR_BOT_TOKEN>

# 3. Sửa file config để bật Telegram và điền chat id
#    (config nằm tại %LOCALAPPDATA%\WhoSatHere\config.yaml)
#    telegram:
#      enabled: true
#      chat_id: "123456789"

# 4. Chạy WhoSatHere (mở ứng dụng tray, tự bật canh ở lần khóa máy tiếp theo)
whosathere run
```

Tùy chọn: `whosathere calibrate` hiển thị điểm số match theo thời gian thực so với khuôn mặt đã đăng ký, giúp bạn kiểm tra `match_threshold` trước khi tin tưởng nó; `whosathere autostart {on,off}` bật/tắt việc tự động chạy WhoSatHere mỗi khi bạn đăng nhập Windows. `whosathere faces list` / `whosathere faces remove <ten>` quản lý khuôn mặt đã đăng ký từ dòng lệnh.

Icon trên tray cho biết ngay trạng thái đang canh (đỏ) hay đã tắt canh (xanh), với menu chuột phải gồm **Arm now**, **Disarm**, **Open incidents**, **Manage faces** (thêm, đăng ký lại, hoặc xóa khuôn mặt đã đăng ký mà không cần khởi động lại), **Cài đặt** (tên máy và số giây người lạ phải ở lại mới báo; lưu là có hiệu lực ngay), **Start with Windows**, và **Quit**.

## Cấu hình

File config: `%LOCALAPPDATA%\WhoSatHere\config.yaml` (tự tạo với giá trị mặc định ở lần chạy đầu tiên).

| Trường | Mặc định | Ý nghĩa |
|---|---|---|
| `frame_interval_s` | `1.5` | Số giây giữa các frame webcam khi đang canh. Thấp hơn = phản ứng nhanh hơn, tốn CPU hơn. |
| `suspect_frames` | `3` | Số frame mặt không khớp cần có trong `suspect_window_s` để tạo incident. |
| `suspect_window_s` | `10.0` | Cửa sổ thời gian trượt (giây) mà `suspect_frames` phải xảy ra trong đó. |
| `min_presence_s` | `0.0` | Số giây mặt lạ phải ở trong khung hình trước khi báo, để bỏ qua người đi ngang (ví dụ `15`). Hai frame cách nhau quá `suspect_window_s` tính là lượt mới. `0` = báo ngay khi đủ `suspect_frames`. Sửa được ở tray: *Cài đặt*. |
| `grace_period_s` | `60.0` | Số giây sau khi mở khóa để xác nhận đó là chủ máy trước khi leo thang thành `INCIDENT`. |
| `match_threshold` | `0.42` | Ngưỡng cosine-similarity để coi một khuôn mặt là khớp với chủ máy đã đăng ký. Tinh chỉnh bằng `whosathere calibrate`. |
| `screenshot_interval_s` | `5.0` | Số giây tối thiểu giữa các screenshot ở chế độ screenshot. Nhịp chụp còn giãn dần theo tuổi incident (5s trong 30s đầu, 10s đến phút thứ 5, sau đó 60s) — cùng lịch với ảnh webcam — để incident kéo dài không sinh ra hàng nghìn file gần giống hệt nhau. |
| `incident_quota_mb` | `500` | Dung lượng đĩa tối đa cho thư mục incidents, được kiểm tra lại mỗi phút ngay trong lúc incident đang chạy: incident cũ đã đóng bị xóa trước, và nếu riêng incident đang chạy đã vượt quota thì ngừng ghi bằng chứng (cảnh báo và timeline vẫn tiếp tục). |
| `arm_on_lock` | `true` | Tự động bật canh khi Windows khóa phiên (ngoài việc tự bật canh thủ công từ tray). |
| `device_name` | `""` | Đặt tên máy này trong mọi cảnh báo, ví dụ `WhoSatHere [PC HOME]: stranger detected`. Để trống thì lấy tên máy Windows. Cần đặt khi hai máy dùng chung một bot token và chat id — không thì không biết ảnh người lạ đến từ máy nào. |
| `telegram.enabled` | `false` | Có gửi cảnh báo qua notifier Telegram hay không. |
| `telegram.chat_id` | `""` | Chat ID Telegram để gửi cảnh báo (token bot được lưu riêng qua `whosathere set-telegram-token`, không bao giờ nằm trong file này). |
| `zalo.enabled` | `false` | Có gửi cảnh báo qua notifier Zalo Bot hay không. |
| `zalo.chat_id` | `""` | Chat ID Zalo để gửi cảnh báo (token bot được lưu riêng qua `whosathere set-zalo-token`, không bao giờ nằm trong file này). |
| `email.enabled` | `false` | Có gửi cảnh báo qua notifier email (SMTP) hay không. |
| `email.smtp_host` | `""` | Tên host của SMTP server (ví dụ `smtp.gmail.com`). |
| `email.smtp_port` | `587` | Cổng SMTP server (587 cho STARTTLS). |
| `email.username` | `""` | Tài khoản đăng nhập SMTP, cũng được dùng làm địa chỉ `From`. |
| `email.to` | `""` | Địa chỉ nhận cảnh báo. |
| `email.use_tls` | `true` | Có dùng STARTTLS sau khi kết nối hay không (mật khẩu SMTP được lưu riêng qua `whosathere set-email-password`, không bao giờ nằm trong file này). |
| `webhook_url` | `""` | Nếu được đặt, sự kiện incident cũng được POST dưới dạng JSON tới URL này (hoạt động với ntfy, Discord, Slack, hoặc receiver tự viết). |

### Cảnh báo qua Zalo

WhoSatHere cũng có thể gửi cảnh báo qua [Zalo Bot API chính
thức](https://bot.zaloplatforms.com) — tiện khi mạng không truy cập được
Telegram nhưng vẫn dùng được Zalo. Tạo bot tại
[bot.zaloplatforms.com](https://bot.zaloplatforms.com) (đăng nhập bằng cách
quét mã QR với Zalo trên điện thoại), hệ thống sẽ nhắn lại cho bạn token
dạng `id:secret`. Lưu token bằng lệnh `whosathere set-zalo-token <TOKEN>`
(Windows Credential Manager — không bao giờ ghi vào `config.yaml`), sau đó
nhắn một tin bất kỳ cho bot từ tài khoản Zalo của bạn để bot biết chat id
của bạn (xem trong phản hồi API `getUpdates` của bot — chi tiết tại tài
liệu bot.zaloplatforms.com), rồi thiết lập các trường `zalo.*` trong config
như bảng trên. Lưu ý: khác với Telegram, `sendPhoto` của Zalo Bot API chỉ
nhận URL ảnh công khai chứ không nhận dữ liệu ảnh thô, nên cảnh báo qua Zalo
luôn là dạng chữ — ảnh incident vẫn được lưu trong thư mục incidents trên
máy và nội dung cảnh báo có ghi chú điều đó. Tab Zalo trong wizard thiết lập
sẽ làm giúp bạn toàn bộ việc này, kể cả nút "gửi thử".

**Tắt canh từ điện thoại:** khi máy đang canh, nhắn cho bot `tat canh` (hoặc
`tắt canh`) là máy tắt canh, giống mục Tắt canh trên tray, và trả lời kèm tên
máy. Lần khoá máy sau nó canh lại như thường. Zalo chỉ giao mỗi tin cho một
nơi đọc, nên nếu nhiều máy (hoặc công cụ khác) dùng chung một bot thì mỗi
lần nhắn `tat canh` tắt một máy đang canh — nhắn lại lần nữa cho máy kế tiếp. Muốn chọn máy thì thêm `device_name` của
nó: `tat canh PC HOME`.
Nơi nào bắt nhầm tin của công cụ khác sẽ báo bạn gửi lại và ngừng đọc bot
một phút.

### Cảnh báo qua Email

WhoSatHere có thể gửi cảnh báo qua SMTP thuần (dùng `smtplib`/`email` có sẵn
trong Python, không cần thêm thư viện) như một lựa chọn thay thế hoặc bổ
sung cho Telegram. Lưu mật khẩu SMTP bằng lệnh
`whosathere set-email-password <MẬT_KHẨU>` (Windows Credential Manager —
không bao giờ ghi vào `config.yaml`), sau đó thiết lập các trường `email.*`
trong config như bảng trên. Nếu dùng Gmail, Outlook, Yahoo, hoặc iCloud, bạn
cần **App Password** thay vì mật khẩu tài khoản thông thường (bật 2-Step
Verification trước). Tab Email trong wizard thiết lập tự nhận diện cấu hình
SMTP cho các nhà cung cấp phổ biến (Gmail, Outlook/Hotmail/Live, Office365,
Yahoo, iCloud, Zoho, Fastmail) dựa trên tên miền của địa chỉ email bạn nhập,
nên bạn chỉ cần điền email + mật khẩu ứng dụng — mục **Nâng cao / Advanced**
(tự động hiện ra nếu không nhận diện được nhà cung cấp) cho phép bạn tự điền
host/port/TLS cho các trường hợp khác. Wizard cũng có sẵn các nút bấm mở
nhanh trang tạo App Password của Gmail, BotFather, @userinfobot (lấy chat
id), và trang tạo bot Zalo, cùng với nút "gửi thử" trên mỗi tab.

## Riêng tư & Đạo đức

- **Local-first.** Không có máy chủ WhoSatHere trung gian. Nhận diện khuôn mặt, so khớp, và lưu trữ bằng chứng đều diễn ra trên máy bạn. Dữ liệu chỉ rời máy qua kênh do chính bạn cấu hình (bot Telegram của bạn, bot Zalo của bạn, webhook của bạn).
- **Chỉ lưu embedding, không lưu ảnh gốc để so khớp.** Việc đăng ký tạo ra một vector embedding khuôn mặt 512 chiều dùng để so sánh; về mặt thực tế, vector này không thể đảo ngược lại thành ảnh gốc.
- **Đèn LED webcam luôn sáng khi chụp, theo đúng thiết kế.** WhoSatHere không hề cố gắng tắt đèn báo phần cứng. Đây là công cụ phòng thủ minh bạch, công khai — không phải spyware.
- **Sử dụng có trách nhiệm.** Chỉ chạy WhoSatHere trên máy bạn sở hữu hoặc có thẩm quyền quản trị, và tuân thủ luật pháp địa phương về ghi hình cũng như giám sát nơi làm việc. Việc thu bằng chứng có thể bao gồm khuôn mặt và hoạt động màn hình của người khác — đây là trách nhiệm về quyền riêng tư thực sự, hãy đối xử với nó nghiêm túc.

## Giới hạn

- **Không có liveness detection.** Nhận diện dựa trên ảnh 2D (SCRFD để detect + embedding kiểu ArcFace qua InsightFace `buffalo_sc`). Về nguyên tắc, một tấm ảnh in đủ chất lượng hoặc ảnh phát lại trên màn hình của khuôn mặt chủ máy có thể bị nhận nhầm là chủ máy. Liveness detection nằm trong roadmap, chưa có ở bản MVP.
- **Không chống được kẻ tấn công có quyền admin.** Bất kỳ ai có quyền quản trị trên máy đều có thể tắt tiến trình WhoSatHere, vô hiệu hóa nó, hoặc can thiệp vào file của nó. Công cụ không thể bảo vệ trước kẻ tấn công đã kiểm soát được hệ điều hành.
- **Đây là phát hiện & răn đe, không phải kiểm soát truy cập.** WhoSatHere không bao giờ chặn đăng nhập, không khóa ai ra khỏi máy, và không thay thế cho mã hóa ổ đĩa, Windows Hello, hay mật khẩu tài khoản mạnh. Hãy nghĩ về nó như một camera hướng vào chiếc ghế của bạn, chứ không phải ổ khóa trên cửa.

## Khắc phục sự cố

**Không mở được camera, hoặc live preview không hiện hình.** Gần như luôn
là một trong hai nguyên nhân sau:

1. **App khác đang dùng camera** (cuộc gọi video, một phiên WhoSatHere
   khác, app Camera của Windows, v.v.) — đóng app đó rồi thử lại.
2. **Windows đang chặn desktop app truy cập camera.** Mở *Settings →
   Privacy & security → Camera* và bật **"Let desktop apps access your
   camera"**. Màn hình báo lỗi camera của wizard thiết lập có sẵn nút
   **"Mở cài đặt quyền Camera / Open camera privacy settings"** để đi thẳng
   tới đó — không cần tự tìm trong Settings.

`whosathere enroll` cũng in ra gợi ý tương tự nếu không chụp được mẫu nào.

**Ý nghĩa icon trên tray.** Icon luôn là logo WhoSatHere kèm chấm trạng
thái: **đỏ (REC)** = đang canh, **xanh lá** = đang nghỉ (không theo dõi),
**vàng** = camera hiện không khả dụng (cùng hai nguyên nhân ở trên) —
WhoSatHere tự thử lại theo backoff, chấm sẽ trở về đỏ/xanh ngay khi camera
hoạt động lại. Rê chuột lên icon sẽ hiện trạng thái bằng chữ.

**Đèn webcam không sáng — app có chạy không?** Theo thiết kế, camera chỉ mở
(đèn sáng) khi **đang canh**: sau khi khoá màn hình, hoặc bấm *Arm now* trên
tray. Khi đang nghỉ camera được nhả hoàn toàn, đèn tắt — đó là cam kết riêng
tư, không phải lỗi. Muốn biết trạng thái, nhìn chấm màu trên tray.

**Chẩn đoán sự cố.** App ghi log tại
`%LOCALAPPDATA%\WhoSatHere\logs\whosathere.log` (chuyển trạng thái, kết quả
nhận diện, lỗi camera/notifier) — đính kèm file này khi báo lỗi.

## Lộ trình

- Bản macOS được ký và notarize; macOS và Linux được kiểm thử trên máy thật.
- Trigger tùy chọn khi nhập sai mật khẩu (Windows Security Event 4625), cho môi trường có sẵn điều kiện này.
- Liveness detection để giảm rủi ro bị lừa bằng ảnh in.
- Thêm notifier: Discord native, ntfy.
- Mã hóa DPAPI cho timeline incident khi lưu trữ.
- Ký số (code signing) bộ cài và phát hành trên GitHub Releases.

## Đóng góp

Chào đón issue và pull request. Đây là bản MVP giai đoạn đầu, hoàn thiện nhất trên Windows, còn bản macOS/Linux cần người chạy thử trên máy thật; nếu bạn quan tâm đến việc xây dựng lớp abstraction cho macOS/Linux hoặc thêm notifier mới, đó là điểm khởi đầu tốt. Vui lòng kèm test cho các thay đổi về hành vi — xem `docs/testing.md` để biết checklist kiểm thử thủ công end-to-end bổ sung cho bộ test tự động.

## Giấy phép

MIT. Xem [LICENSE](LICENSE).
