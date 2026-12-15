# Smart Trainer: Robot trợ lý giọng nói "Bin": phiên dịch + theo dõi tư thế (Tiếng Việt / English)

Ứng dụng chạy trên máy tính, dùng **micro + loa + webcam**:
- **Robot phiên dịch giọng nói (bật sẵn khi mở)**: bạn nói **tiếng Anh, tiếng Nhật, tiếng Hàn, tiếng Trung...**, Bin **tự nhận diện ngôn ngữ**, hiện câu gốc + bản dịch tiếng Việt lên màn hình và **đọc to bản dịch**.
- **Nhận lệnh nói tiếng Việt**: nói tiếng Việt thì Bin hiểu là lệnh ("mấy giờ rồi", "tổng kết", "tắt phiên dịch"...).
- **Theo dõi tư thế bằng thị giác máy tính** (MediaPipe Pose + OpenCV): ngồi thẳng / cúi đầu / gù lưng / nghiêng người, nhắc bằng giọng nói, nhắc đứng dậy sau 30 phút ngồi.
- **Hai ngôn ngữ**: **tiếng Việt (mặc định)** và **tiếng Anh** (phím `L`, nói "tiếng Anh", hoặc `--lang en`; khi dùng tiếng Anh thì bản dịch là tiếng Anh).
- Lưu **nhật ký** ra `logs/sessions.csv` (mở được bằng Excel).

Dự án phát triển từ repo [Tracking-Physical-Activities-with-MediaPipe-and-OpenCV](https://github.com/Pushtogithub23/Tracking-Physical-Activities-with-MediaPipe-and-OpenCV).

## Cài đặt & chạy

Nhấp đúp **`run.bat`** ở thư mục gốc (lần đầu tự tạo môi trường ảo và cài thư viện). Mở lên là Bin chào và **tự bật phiên dịch**: lần đầu tải mô hình Whisper (~145 MB), các lần sau khoảng 5 giây là sẵn sàng.

Hoặc chạy tay:
```bash
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r smart_trainer\requirements.txt
.venv\Scripts\python smart_trainer\main.py
```

Các tuỳ chọn:
```bash
python smart_trainer/main.py --lang en                 # dùng tiếng Anh (dịch sang tiếng Anh)
python smart_trainer/main.py --whisper-model small     # phiên dịch chính xác hơn (chậm hơn)
python smart_trainer/main.py --no-translate            # không tự bật phiên dịch
python smart_trainer/main.py --source 1                # dùng camera rời
python smart_trainer/main.py --save ketqua.mp4         # lưu video kết quả
python smart_trainer/main.py --no-mic --no-voice       # tắt micro / giọng nói
```
(`run.bat` cũng nhận các tuỳ chọn này, ví dụ `run.bat --lang en`.)

> Cần **Internet** cho giọng đọc, nhận lệnh nói (Google) và dịch (Google Translate). Không có mạng thì phần thị giác vẫn chạy.
> Nên dùng **tai nghe** hoặc để loa nhỏ để micro không thu lại tiếng của Bin.

## Phím tắt

| Phím | Chức năng | Phím | Chức năng |
|---|---|---|---|
| `T` | Bật/tắt phiên dịch | `L` | Đổi ngôn ngữ Việt ⇄ Anh |
| `C` | Hiệu chỉnh dáng ngồi chuẩn | `R` | Đặt lại kết quả theo dõi |
| `S` | Đọc tổng kết | `Space` | Tạm dừng |
| `V` | Bật/tắt giọng nói | `M` | Bật/tắt micro |
| `Q` / `Esc` | Thoát | | |

## Lệnh nói tiếng Việt (ví dụ)

| Bạn nói | Bin làm |
|---|---|
| "xin chào", "Bin ơi" | Chào hỏi |
| "hiệu chỉnh" | Ghi nhớ dáng ngồi thẳng hiện tại |
| "kết quả hiện tại", "ngồi thế nào" | Đọc % thời gian ngồi đúng tư thế |
| "đặt lại", "tạm dừng", "tiếp tục" | Điều khiển theo dõi |
| "tổng kết", "mấy giờ rồi", "hướng dẫn", "thoát" | Như tên |
| "tiếng Anh" / "Vietnamese" | Đổi ngôn ngữ |
| "tắt phiên dịch" / "bật phiên dịch" | Tắt / bật phiên dịch |

## Chế độ phiên dịch

```
Micro ─► (Google STT: có phải lệnh "tắt phiên dịch"?) ─► Whisper base (offline, CPU)
      ─► tự nhận diện ngôn ngữ + chuyển thành chữ ─► Google Translate ─► hiện lên màn hình + đọc bằng giọng tiếng Việt
```
- Dịch sang **ngôn ngữ đang dùng của ứng dụng** (mặc định tiếng Việt; nếu chuyển sang English thì dịch sang tiếng Anh).
- Nếu bạn nói đúng ngôn ngữ của ứng dụng, câu đó được hiểu là **lệnh** chứ không dịch.
- Lần đầu bật sẽ tải mô hình Whisper (~145 MB), sau đó dùng offline. Mỗi câu mất khoảng 2–4 giây.
- Thử nghiệm: "Hello, how are you today? I am very happy to meet you." → "Xin chào, hôm nay bạn thế nào? Tôi rất vui được gặp bạn." · "こんにちは、今日はとても良い天気ですね。" → "Xin chào, thời tiết hôm nay rất đẹp." · "ありがとうございます、また明日会いましょう。" → "Cảm ơn. Hẹn gặp lại vào ngày mai." · "안녕하세요. 만나서 반갑습니다." → "Xin chào. Rất vui được gặp bạn". Mỗi câu khoảng 4 giây.
- Câu tiếng Việt được nghe lại bằng Google (chính xác hơn Whisper với tiếng Việt) để hiểu lệnh.
- Câu quá ngắn (1–2 từ) có thể bị nhận nhầm ngôn ngữ; nói cả câu sẽ chính xác hơn, hoặc dùng `--whisper-model small`.

## Nguyên lý hoạt động

```
Camera/Video ─► MediaPipe PoseLandmarker (33 điểm khớp) ─► Tính góc cổ/thân/vai ─► Phân loại dáng ngồi ─┐
Micro ─► Whisper (nhận diện ngôn ngữ) ─► ngoại ngữ: Google Translate ─► hiện + đọc bản dịch ────────────┤
                                     └─► tiếng Việt: Google Speech ─► hiểu lệnh (từ khoá) ──────────────┤
                                                                                                       ▼
                                  Giao diện OpenCV + giọng đọc edge-tts / Google TTS (tiếng Việt / tiếng Anh)
```

- **Góc khớp**: góc ABC tại khớp B tính bằng tích vô hướng: `cos θ = (BA·BC)/(|BA||BC|)`; làm mượt bằng EMA.
- **Dáng ngồi**: tự nhận góc nhìn.
  - *Nhìn ngang*: góc cổ (vai→tai) > 40° = cúi đầu, góc thân (hông→vai) > 20° = gù lưng.
  - *Nhìn thẳng (webcam laptop)*: hai vai lệch > 8° = nghiêng người; độ cao đầu so với vai (chia cho bề rộng vai) giảm mạnh = cúi đầu; vai co hẹp + đầu thấp = gù lưng. Nên **hiệu chỉnh** khi đang ngồi thẳng để so với dáng chuẩn của chính bạn.
  - Chỉ nhắc khi sai liên tục ≥ 3 giây, nhắc lại sau 15 giây; khen khi đã sửa; nhắc vận động sau 30 phút ngồi.

## Cấu trúc mã

| File | Vai trò |
|---|---|
| `main.py` | Vòng lặp chính, giao diện, phiên dịch, xử lý phím và lệnh nói, nhật ký |
| `pose_detector.py` | Bọc MediaPipe PoseLandmarker, vẽ khung xương |
| `geometry.py` | Hàm tính góc, khoảng cách, làm mượt EMA |
| `posture.py` | Phân loại dáng ngồi |
| `voice.py` | Đọc (edge-tts + pygame) và nghe (SpeechRecognition) |
| `commands.py` | Hiểu lệnh nói tiếng Việt + tiếng Anh |
| `translator.py` | Phiên dịch: Whisper (nhận diện ngôn ngữ + chuyển giọng thành chữ) + Google Translate |
| `i18n.py` | Toàn bộ câu nói / chữ giao diện cho 2 ngôn ngữ (thêm ngôn ngữ mới tại đây) |
| `hud.py` | Vẽ chữ tiếng Việt có dấu lên khung hình |
| `models/pose_landmarker_full.task` | Mô hình MediaPipe Pose |

## Ghi chú kỹ thuật
- Bản mediapipe mới đã bỏ API `mp.solutions` mà code gốc dùng, nên dự án dùng API `mediapipe.tasks`.
- MediaPipe lỗi khi đường dẫn có dấu tiếng Việt; `pose_detector.py` đã xử lý bằng cách nạp model vào bộ nhớ.
- Hiện theo dõi **1 người** (người rõ nhất trong khung hình).

## Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Màn hình đen, Bin báo "Camera đang tối đen" | Mở nắp trượt che camera; bật camera bằng phím tắt của laptop (ASUS thường là `F10` hoặc phím có hình camera); đóng Zalo/Zoom/Teams... đang dùng camera; vào *Settings → Privacy & security → Camera* bật quyền cho ứng dụng desktop. Có camera rời thì thử `run.bat --source 1`. |
| Không có tiếng | Kiểm tra Internet. Giọng edge-tts chậm quá 2,5 giây sẽ tự chuyển sang giọng Google. Câu đã đọc được lưu cache nên lần sau đọc ngay. |
| Micro không nghe lệnh | Kiểm tra dòng "Micro" góc phải; nhấn `M` để bật lại; dùng tai nghe để micro không thu tiếng của Bin. |
| Phiên dịch nhận sai ngôn ngữ | Nói cả câu (câu 1–2 từ dễ nhầm), hoặc chạy `--whisper-model small` (chính xác hơn, chậm hơn). |
| Nhắc sai tư thế | Ngồi thẳng rồi nói "hiệu chỉnh" (hoặc nhấn `C`) để Bin học dáng chuẩn của bạn. |
