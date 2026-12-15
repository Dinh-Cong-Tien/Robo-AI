# Robo-AI: Robot hình người 3D bắt chước cơ thể bạn + nhận diện cử chỉ + phiên dịch + hỏi đáp (Tiếng Việt / English)

Ứng dụng chạy trên máy tính, dùng **webcam + micro + loa**:
- **Robot hình người 3D (Unitree G1, MuJoCo)** chiếm màn hình chính, **camera của bạn ở góc phải**. Robot **bắt chước cơ thể bạn, đúng tay trái/phải như người thật đứng đối diện**: giơ tay → robot giơ tay, dang tay → robot dang tay, cúi / nghiêng / xoay người → robot làm theo, ngồi xổm → robot ngồi xổm, nắm / xoè bàn tay → **bàn tay 5 ngón** của robot nắm / xoè, từng ngón gập theo đúng ngón của bạn.
- **Nhận diện cử chỉ tay & hành động bằng thị giác máy tính**: mỗi cử chỉ có tên, độ tin cậy, Bin phản hồi bằng giọng nói (xem bảng bên dưới).
- **Phiên dịch giọng nói (bật sẵn khi mở)**: nói tiếng Anh, Nhật, Hàn, Trung... → câu gốc hiện ngay lên màn hình → bản dịch tiếng Việt hiện ra và được đọc to.
- **Trò chuyện tự do bằng AI (Claude)**: nói bất cứ câu gì ("kể chuyện cười đi", "giải thích AI là gì", "hôm nay mình buồn quá") → Bin trả lời bằng mô hình AI Claude, nhớ ngữ cảnh cuộc trò chuyện và biết bạn đang làm cử chỉ gì.
- **Hỏi đáp (tra cứu Internet)**: "hôm nay là thứ mấy", "mấy giờ rồi", "thời tiết hôm nay thế nào", "Hà Nội là gì", "Albert Einstein là ai"...
- **Hai ngôn ngữ**: tiếng Việt (mặc định) và tiếng Anh (phím `L`, nói "tiếng Anh", hoặc `--lang en`).
- **Giao diện**: robot hình người 3D lớn, camera góc phải, thẻ cử chỉ, hội thoại kiểu tin nhắn, khung phiên dịch nổi, phím tắt.
- Lưu **nhật ký cử chỉ** ra `logs/gestures.csv` (mở được bằng Excel), ảnh chụp bằng cử chỉ chữ V lưu ở `captures/`.

Dự án phát triển từ repo [Tracking-Physical-Activities-with-MediaPipe-and-OpenCV](https://github.com/Pushtogithub23/Tracking-Physical-Activities-with-MediaPipe-and-OpenCV).

## Cài đặt & chạy

Nhấp đúp **`run.bat`** ở thư mục gốc (lần đầu tự tạo môi trường ảo và cài thư viện; lần đầu bật phiên dịch sẽ tải mô hình Whisper ~145 MB).

Hoặc chạy tay:
```bash
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r smart_trainer\requirements.txt
.venv\Scripts\python smart_trainer\main.py
```

Các tuỳ chọn:
```bash
python smart_trainer/main.py --lang en                 # dùng tiếng Anh
python smart_trainer/main.py --no-translate            # không tự bật phiên dịch
python smart_trainer/main.py --whisper-model small     # phiên dịch chính xác hơn (chậm hơn)
python smart_trainer/main.py --source 1                # dùng camera rời
python smart_trainer/main.py --source video.mp4        # chạy trên file video
python smart_trainer/main.py --save ketqua.mp4         # lưu video màn hình kết quả
python smart_trainer/main.py --no-mic --no-voice       # tắt micro / giọng nói
```

> Cần **Internet** cho giọng đọc, nhận lệnh nói, dịch và hỏi đáp. Nhận diện cử chỉ chạy offline.

## Khi nào Bin nói

Bin **chỉ đọc to khi trả lời câu bạn (hoặc người khác) vừa nói**: câu hỏi, lệnh, trò chuyện, bản dịch. Lời chào, phản hồi cử chỉ, trạng thái phiên dịch, cảnh báo camera... chỉ hiện chữ trong khung hội thoại. Lý do: trong lúc Bin nói, micro phải bỏ qua âm thanh thu được (để Bin không tự nghe giọng mình), nên nếu Bin nói nhiều thì câu của bạn sẽ bị bỏ lỡ.

Khi trả lời, robot còn **làm động tác kèm theo** (vẫy tay khi chào, gật đầu khi cảm ơn, bắn tim khi bạn buồn...) và **gật gù trong lúc nói** như đang trò chuyện.

Cửa sổ dòng lệnh in từng bước nghe để dễ kiểm tra: `[Micro] Thu được đoạn 2.3s...`, `[Micro] -> text: ...`, `[Micro] Không nhận ra câu nào`, `[Micro] Bỏ qua đoạn ... vì lúc đó Bin đang nói`.

## Trò chuyện với AI (Claude)

Câu bạn nói (bằng ngôn ngữ của ứng dụng) mà không phải lệnh có sẵn sẽ được gửi tới mô hình **Claude Opus 5.5** của Anthropic, kèm bối cảnh robot đang thấy (giờ, cử chỉ). Câu trả lời ngắn gọn (1–3 câu, viết để đọc to) hiện trong khung hội thoại và được đọc bằng giọng nói. Bin nhớ các lượt trước nên có thể hỏi tiếp ("thế còn...?").

- Lệnh có sẵn (ngày, giờ, thời tiết, tổng kết, phiên dịch, thoát...) vẫn được xử lý trực tiếp, nhanh và không tốn phí.
- Ô **AI** ở góc phải trên: `Claude` = sẵn sàng, `đang nghĩ...`, `chưa đăng nhập`, `lỗi`.
- Không có đăng nhập / mất mạng / hết tín dụng: Bin báo một lần rồi trả lời theo cách cũ (Wikipedia, lệnh có sẵn).
- Tắt AI: `run.bat --no-ai`. Phím `R` / lệnh "đặt lại" xoá luôn trí nhớ cuộc trò chuyện.

**Kết nối AI (làm một lần):** cần tài khoản Anthropic Console (platform.claude.com, tính phí riêng, không dùng chung với gói claude.ai):
1. Cách 1 — đăng nhập bằng trình duyệt, không cần tạo khoá: cài công cụ `ant` (Windows: tải bản zip ở github.com/anthropics/anthropic-cli/releases) rồi chạy `ant auth login`.
2. Cách 2 — khoá API: tạo khoá tại platform.claude.com/keys/api-keys, rồi trong PowerShell của bạn chạy `setx ANTHROPIC_API_KEY "khoá-của-bạn"` và mở cửa sổ mới. **Không** ghi khoá vào file trong dự án (để không lỡ đẩy lên GitHub).

## Robot bắt chước bạn

| Bạn làm | Robot làm |
|---|---|
| Giơ tay lên, dang tay, đưa tay ra trước, gập khuỷu tay | Tay robot làm y như vậy, **đúng bên**: tay trái bạn → tay trái robot |
| Quay đầu / cúi, ngẩng đầu / nghiêng đầu | **Đầu robot** quay / cúi / nghiêng theo (mắt robot phát sáng để dễ thấy hướng nhìn) |
| Xoay cổ tay, lật lòng bàn tay | Cổ tay robot xoay theo, bàn tay robot cùng hướng với bàn tay bạn |
| Cúi người / nghiêng người / xoay người | Thân robot cúi / nghiêng / xoay theo |
| Co chân, bước chân sang ngang, ngồi xổm | Chân robot làm theo, bàn chân luôn chạm sàn |
| **Nắm tay** / **xoè tay** / giơ ngón cái / chữ V... | 5 ngón tay robot gập / duỗi theo từng ngón của bạn (gập một nửa cũng theo được) |
| Ra khỏi khung hình | Robot về tư thế đứng chờ |

- Ngồi gần camera (chỉ thấy nửa người) thì robot chỉ bắt chước tay và thân, camera 3D tự phóng to phần thân trên. Đứng lùi ra 2–3 m để robot bắt chước cả chân.
- Góc trái trên khung robot ghi trạng thái và các chi đang được bắt chước (xanh = đang theo dõi).

## Ngoại hình Bin

Bin là **robot linh vật kiểu chibi**: đầu tròn to với mặt kính tối, **đôi mắt to phát sáng biết chớp** (khoảng 13 lần / phút), má hồng, tai tròn, ăng-ten có quả cầu hồng, trái tim phát sáng trên ngực, thân trắng sữa với khớp màu lavender, sân khấu và nền màu pastel. Khi Bin nói, **miệng mấp máy** theo. Mắt chớp và miệng chỉ thay đổi khuôn mặt, không thêm cử động tay chân nào (chế độ Bắt chước 100% vẫn giữ nguyên).

Bên dưới vẫn là **khung xương và khớp của Unitree G1** (đã bỏ logo hãng), nên độ chính xác bắt chước không đổi.

## Hai chế độ: Bắt chước 100% và Phản hồi

- **Bắt chước 100% (mặc định)**: robot chỉ làm **đúng y như bạn**, không tự thêm động tác nào (không đáp lại cử chỉ, không gật gù khi nói). Cử chỉ vẫn được nhận diện và hiện chữ trong khung hội thoại. Bạn vẫy tay thì robot vẫy y như bạn vì nó đang bắt chước.
- **Phản hồi**: bấm phím **B** hoặc nói "chế độ phản hồi". Khi nhận ra một cử chỉ, robot **làm một động tác đáp lại** trong 2–3 giây (bảng dưới), gật gù khi trả lời, rồi quay về bắt chước. Nói "chế độ bắt chước" hoặc bấm B lần nữa để quay lại.

Chế độ đang dùng hiện ở góc trên ô robot ("Bắt chước 100% (B)" / "Phản hồi (B)").

## Cử chỉ được nhận diện (và động tác đáp lại ở chế độ Phản hồi)

Câu phản hồi chỉ hiện chữ trong khung hội thoại, Bin không đọc to.

| Cử chỉ | Cách làm | Robot đáp lại | Chữ hiện ra |
|---|---|---|---|
| **Vẫy tay** | Vẫy bàn tay xoè qua lại (ngồi sát camera, không thấy vai cũng được) | **Vẫy lại đúng cách bạn vẫy**: phát lại chuyển động tay bạn vừa vẫy (cùng tay, cùng độ cao, biên độ, tốc độ, dáng bàn tay) | "Chào bạn! Rất vui được gặp bạn." |
| **Cúi chào** | Cúi người hoặc cúi đầu sâu rồi đứng/ngồi thẳng lại (ngồi sát camera: cúi cho mặt hạ hẳn xuống) | Cúi chào lại (gập người, hai tay xuôi) | "Bin cúi chào lại bạn nè!" |
| **Chắp tay chào** | Chắp hai tay trước ngực | Chắp tay và hơi cúi chào lại | "Bin chắp tay chào lại bạn!" |
| **Xoè tay** | Xoè bàn tay | Chỉ bắt chước bàn tay (không tự vẫy: tay xoè để yên rất hay bị nhận nhầm) | "Xin chào bạn!" |
| **Like** | Giơ ngón cái lên | Giơ like lại + gật gù | "Like! Cảm ơn bạn nhé." |
| **Không thích** | Chỉ ngón cái xuống | Lắc đầu | "Ồ, bạn không thích à?..." |
| **Nắm tay** | Nắm chặt tay | Nắm tay giơ lên cổ vũ | "Cố lên nào!" |
| **Chữ V** | Giơ ngón trỏ + ngón giữa | Giơ chữ V lại; **chụp ảnh** lưu vào `captures/` | |
| **Chỉ tay lên** | Chỉ ngón trỏ lên trên | Chỉ tay lên, ngước nhìn | "Bạn có câu hỏi à?..." |
| **I love you** | Ngón cái + ngón trỏ + ngón út | Giơ "I love you" lại | "Mình cũng yêu bạn!" |
| **OK** | Ngón cái chạm ngón trỏ thành vòng tròn | Làm dấu OK + gật đầu | "OK, mình hiểu rồi." |
| **Gọi điện** | Ngón cái + ngón út (🤙) | Đưa tay lên tai như nghe điện thoại | "Bạn gọi mình à?..." |
| **Giơ tay** | Giơ một tay cao hơn đầu | Gật đầu (mời bạn nói) | "Mời bạn phát biểu..." |
| **Giơ hai tay** | Giơ hai tay cao hơn đầu | Giơ hai tay ăn mừng | "Hoan hô!" |
| **Gật đầu** | Gật đầu lên xuống 1–2 lần | Gật đầu lại | "Bạn gật đầu, vậy là đồng ý rồi nhé!" |
| **Lắc đầu** | Lắc đầu qua lại 1–2 lần | Lắc đầu lại | "Bạn lắc đầu à? Không sao đâu." |
| **Vỗ tay** | Vỗ hai tay trước người vài lần | Vỗ tay cùng bạn | "Hoan hô! Bin vỗ tay cùng bạn nè!" |
| **Bắn tim** | Hai tay vòng lên đầu chụm lại | Vòng tay bắn tim lại | "Bin bắn tim lại cho bạn nè!" |
| **Suy nghĩ** | Chống cằm / tay chạm cằm | Chống cằm, nghiêng đầu suy nghĩ | "Bạn đang suy nghĩ gì thế?..." |
| **Ôm đầu** | Hai tay ôm hai bên đầu | Nhún vai | "Có chuyện gì khó à? Bình tĩnh nha..." |
| **Che mặt** | Hai tay che mặt | Che mắt rồi "ú òa" | "Ú òa! Mình thấy bạn rồi nhé!" |
| **Khoanh tay** | Khoanh hai tay trước ngực | Khoanh tay | "Bạn khoanh tay chờ ai thế?..." |

Chống động tác thừa:
- Tư thế cả người (suy nghĩ, che mặt, ôm đầu, khoanh tay, bắn tim, chắp tay) phải **giữ yên ít nhất 1,2 giây**; tay chỉ thoáng chạm mặt / cằm thì bỏ qua. Giữ lâu thì chỉ đáp lại một lần, ít nhất 15 giây mới đáp lại tiếp.
- Cử chỉ bàn tay phải có độ tin cậy **≥ 0,75** thì robot mới làm động tác đáp lại; thấp hơn chỉ được ghi nhận.

### Mắt AI: hiểu hành động bất kỳ

Bảng trên là các hành động máy tự nhận ra. Với những hành động khác (uống nước, vươn vai, giơ đồ vật lên khoe, chỉ vào màn hình, ngáp...), **Mắt AI** dùng mô hình Claude có thị giác để hiểu bạn đang làm gì:

1. Mỗi khung hình đo mức cử động của khung xương và bàn tay. Khi bạn cử động rõ rồi dừng lại (một "hành động"), app giữ tối đa 4 ảnh nhỏ (512 px) trải đều trong lúc cử động.
2. Các ảnh này được gửi cho Claude kèm điều máy đã nhận ra (ví dụ "Like (tay phải)"). Claude trả về JSON có cấu trúc cố định: bạn đang làm gì, robot nên đáp bằng động tác nào (chọn trong danh sách động tác có sẵn), tay trái hay phải, và một câu phản hồi.
3. Khung hội thoại hiện "[AI thấy] Bạn đang ...", robot làm động tác đáp lại, câu phản hồi hiện chữ.

- Hỏi bằng giọng nói **"mình đang làm gì?"**, "bạn thấy gì?", "nhìn xem" thì AI nhìn ngay khung hình hiện tại, và Bin **đọc to** câu trả lời. Chưa đăng nhập AI thì Bin nói cử chỉ máy đang thấy.
- Tối đa 1 lần gửi mỗi 8 giây, chỉ khi có người trong khung hình.
- Ô **Mắt AI** trên thanh trạng thái cho biết đang bật / đang xem / chưa đăng nhập. Phím **A** để tắt / bật; chạy `python main.py --no-vision` để không bao giờ gửi ảnh.
- **Quyền riêng tư**: khi Mắt AI bật, ảnh webcam thu nhỏ được gửi lên Anthropic để phân tích. App không lưu các ảnh này. Robot không nhận xét về ngoại hình hay danh tính.
- Cần đăng nhập Anthropic giống phần trò chuyện bên dưới; chưa đăng nhập thì chỉ dùng nhận diện trên máy (bảng trên vẫn hoạt động đầy đủ).

Cách nhận ra động tác chào:
- **Vẫy tay**: nhận từ khung xương (cổ tay trên vai, qua lại) **hoặc chỉ từ bàn tay** (bàn tay xoè dịch qua lại ≥ 2 lần trong 1,6 giây, biên độ ≥ 0,9 lần cỡ bàn tay), nên ngồi sát camera không thấy vai vẫn nhận được; tay mờ do vẫy nhanh, mất vài khung vẫn tính.
- **Cúi chào**: đo độ cúi người từ góc nghiêng thân 3D (khi thấy hông), khoảng cách mũi tới vai trên ảnh, hoặc độ hạ của mũi trên khung hình khi không thấy vai (ngồi sát camera); cúi sâu tới mức mặt ra khỏi khung hình rồi ngẩng lên cũng được tính. Phải cúi sâu rõ rệt rồi bắt đầu ngẩng lên trong vòng 3 giây mới tính; cúi xuống rồi ở yên không bị tính.
- **Chắp tay**: hai cổ tay gần nhau (dưới 0,4 lần bề rộng vai), ở giữa người, nằm giữa mũi và bụng, giữ khoảng nửa giây.
- Động tác đáp lại tính bằng IK cho tay robot (vị trí khuỷu, cổ tay và hướng bàn tay), có hoà trộn mượt lúc bắt đầu và kết thúc.

## Phím tắt

| Phím | Chức năng | Phím | Chức năng |
|---|---|---|---|
| `T` | Bật/tắt phiên dịch | `L` | Đổi ngôn ngữ Việt ⇄ Anh |
| `R` | Đặt lại bộ đếm cử chỉ | `S` | Đọc tổng kết |
| `A` | Bật/tắt Mắt AI (gửi ảnh cho AI) | `B` | Chế độ Bắt chước 100% ⇄ Phản hồi |
| `V` | Bật/tắt giọng nói | `M` | Bật/tắt micro |
| `Space` | Tạm dừng | `Q` / `Esc` | Thoát |

## Lệnh nói tiếng Việt (ví dụ)

| Bạn nói | Bin làm |
|---|---|
| "alo", "a lô", "Bin ơi", "xin chào" | "Dạ, mình nghe đây! Bạn cần gì nào?" + vẫy tay |
| "bạn tên gì", "bạn khỏe không", "cảm ơn", "bạn giỏi quá", "kể chuyện cười", "mình buồn quá", "bạn làm được gì", "tạm biệt"... | Trả lời ngay trên máy (không cần AI) kèm động tác: vẫy tay, giơ like, gật đầu, bắn tim, nhún vai... |
| Câu bất kỳ khác | Có AI: Claude trả lời. Chưa có AI: Bin nhắc lại ý đã nghe và hỏi thêm, không im lặng |
| "hôm nay là thứ mấy", "hôm nay ngày bao nhiêu" | Đọc thứ, ngày, tháng, năm |
| "mấy giờ rồi" | Đọc giờ |
| "thời tiết hôm nay thế nào" | Thời tiết hiện tại (wttr.in) |
| "... là gì", "... là ai", "... ở đâu" | Tra Wikipedia, đọc 1–2 câu tóm tắt |
| "chế độ bắt chước" / "chế độ phản hồi" | Robot chỉ bắt chước đúng 100% / robot đáp lại cử chỉ bằng động tác |
| "mình đang làm gì", "bạn thấy gì", "nhìn xem" | Mắt AI nhìn và nói bạn đang làm gì |
| "cử chỉ" | Hướng dẫn các cử chỉ |
| "nhận diện được bao nhiêu cử chỉ" | Đọc số cử chỉ đã nhận diện |
| "đặt lại" | Đặt lại bộ đếm cử chỉ |
| "tổng kết", "tạm dừng", "tiếp tục", "hướng dẫn" | Như tên |
| "thoát", "tắt ứng dụng" | Thoát ("tạm biệt" chỉ là lời chào, không tắt app) |
| "tiếng Anh" / "tiếng Việt" | Đổi ngôn ngữ |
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
Webcam ─┬─► MediaPipe Gesture Recognizer (21 điểm khớp bàn tay + mô hình phân loại đã huấn luyện) ─┐
        └─► MediaPipe Pose (33 điểm khớp cơ thể) ─► vẫy tay / giơ tay / giơ hai tay ─────────────┤
                                                                                              ▼
                         Chống nhận nhầm (giữ ổn định 0,45 s) ─► giọng nói / chụp ảnh / nghe lệnh
        33 điểm khớp 3D ─► hướng các đoạn xương ─► động học ngược (IK) ─► robot G1 (MuJoCo) ─► dựng hình 3D
        ngón tay duỗi / gập ──────────────────────────────────────────► ngón tay robot
Micro ─► Whisper (nhận diện ngôn ngữ) ─► ngoại ngữ: Google Translate ─► hiện + đọc bản dịch
                                     └─► tiếng Việt: Google Speech ─► lệnh / câu hỏi ─► tra cứu Internet ─► trả lời
```

- **Cử chỉ tay**: mô hình *Gesture Recognizer* của MediaPipe được Google huấn luyện sẵn trên bộ dữ liệu ảnh bàn tay lớn, nhận 7 cử chỉ (Like, Không thích, Xoè tay, Nắm tay, Chữ V, Chỉ lên, I love you). Chỉ chấp nhận khi độ tin cậy ≥ 60%.
- **Cử chỉ bổ sung bằng hình học** trên 21 điểm khớp: một ngón được coi là duỗi khi khoảng cách đầu ngón → cổ tay lớn hơn 1,15 lần khoảng cách khớp giữa → cổ tay. *OK*: đầu ngón cái và ngón trỏ cách nhau < 0,3 lần cỡ lòng bàn tay, ba ngón còn lại duỗi. *Gọi điện*: chỉ ngón cái và ngón út duỗi.
- **Cử chỉ đầu**: góc đầu (quay, cúi, nghiêng) tính từ mũi, 2 mắt, 2 tai ở toạ độ 3D. *Gật đầu*: góc cúi dao động ≥ 0,16 rad, đổi chiều ≥ 2 lần trong 1,6 giây và lớn hơn hẳn góc quay; *lắc đầu*: góc quay dao động ≥ 0,3 rad, đổi chiều ≥ 2 lần. Chỉ ngoảnh nhìn sang bên hay nhìn quanh chậm không bị tính.
- **Hành động cơ thể**: cổ tay cao hơn mũi = giơ tay; cả hai = giơ hai tay; cổ tay trên vai dao động ngang ≥ 0,35 lần bề rộng vai và đổi hướng ≥ 2 lần trong 1,5 giây = vẫy tay.
- **Robot bắt chước cơ thể (retargeting)**: MediaPipe Pose cho 33 điểm khớp ở toạ độ 3D thật (mét). Với mỗi tay (chân), lấy hướng cánh tay trên và cẳng tay (đùi và cẳng chân) của người, nhân với độ dài chi của robot để có vị trí khuỷu & cổ tay (gối & cổ chân) mong muốn; **động học ngược** (bình phương tối thiểu tắt dần trên Jacobian của MuJoCo, thử nhiều điểm xuất phát để tránh kẹt) tìm 4 góc khớp vai + khuỷu (hông + gối). Góc cúi / nghiêng / xoay của đường nối hông → vai điều khiển 3 khớp eo. Cổ chân luôn giữ bàn chân song song sàn và cả người được hạ xuống để chân chạm sàn. Chi nào camera không thấy rõ thì về tư thế nghỉ. Chuyển động được làm mượt theo thời gian.
- **Đầu robot**: G1 gốc không có cổ nên đầu được tách ra và gắn vào 3 khớp cổ (quay ±75°, cúi/ngẩng, nghiêng). Hướng đầu người được trừ đi hướng thân để ra góc cổ; tư thế "nhìn thẳng" được tự hiệu chỉnh trong ~3 giây đầu cho từng người.
- **Cổ tay robot**: hướng bàn tay (trục dọc ngón giữa + trục ngang từ ngón út sang ngón trỏ) lấy từ 21 khớp 3D của bàn tay. Cánh tay (4 khớp) và cổ tay (3 khớp) được giải **chung một lần** (7 khớp: vị trí khuỷu + cổ tay + hướng bàn tay), có kéo nhẹ về tư thế tự nhiên nên khi giơ thẳng tay bàn tay không bị vặn ngược.
- **Ghép bàn tay với tay robot theo vị trí**: bàn tay gần cổ tay nào của khung xương thì biết đó là tay trái hay tay phải thật, không dựa vào nhãn trái/phải của MediaPipe (nhãn này bị ngược trên ảnh đã lật gương).
- **Đúng tay trái/phải**: ảnh webcam được lật như gương cho dễ nhìn, nên trước khi điều khiển robot, khung xương được "bỏ lật" (đổi nhãn trái/phải và lật trục ngang, cả hướng bàn tay). Nhờ vậy bạn giơ / vẫy / chào bằng tay trái thì robot dùng tay trái của nó (nằm bên phải màn hình vì robot đứng đối diện bạn); bạn quay đầu sang trái thì robot quay sang trái của nó.
- **Bàn tay robot 5 ngón**: bàn tay 3 ngón gốc của G1 được thay bằng bàn tay 5 ngón như người (mỗi ngón 3 đốt, ngón cái chéo ra và xoay vào lòng bàn tay khi nắm). Mức gập mỗi ngón (0 = duỗi, 1 = nắm) tính từ **toạ độ 3D** của 21 khớp bàn tay: tổng góc gập tại 3 khớp của ngón (duỗi ≈ 0,3 rad, nắm ≈ 3,6 rad), nên vẫn đúng khi bàn tay xoay nghiêng; ngón cái dùng thêm khoảng cách đầu ngón cái → gốc ngón út.
- Nhận diện tay và cơ thể chạy song song trên 2 luồng trong khi luồng chính tính tư thế + dựng hình robot (IK ~2 ms, dựng hình ~35 ms); ~13 khung hình/giây trên CPU laptop.

## Các biện pháp tăng độ chính xác

| Vấn đề | Cách xử lý |
|---|---|
| Điểm khớp rung giật giữa các khung hình | Bộ lọc **One Euro** cho cả toạ độ ảnh và 3D: đứng yên thì lọc mạnh (hết rung), chuyển động nhanh thì tự giảm lọc (không bị trễ) |
| Cử chỉ bị nhận nhầm vài khung hình | **Bỏ phiếu theo thời gian**: cử chỉ phải chiếm ≥ 70% số khung hình trong 0,45 giây; một khung hình mất dấu không làm mất cử chỉ |
| Bàn tay nghiêng thì đếm ngón sai | Độ gập ngón tính bằng **góc khớp 3D** thay vì khoảng cách 2D trên ảnh |
| Nhận nhầm bàn tay ở nền | Ngưỡng tin cậy phát hiện / theo dõi bàn tay nâng từ 0,5 lên 0,6 |
| Tay robot lệch so với tay người (đo được lệch TB 11° cánh tay trên, **30° cẳng tay**) | Viết lại động học ngược: (1) sai số tính theo **góc** (chia cho độ dài đoạn tay) thay vì theo mét — trước đây dừng khi còn lệch 3 cm, mà cẳng tay robot chỉ dài 10 cm (≈ 17°); (2) **thư viện 1500 tư thế tay dựng sẵn**, mỗi khung IK xuất phát từ 3 tư thế gần nhất nên không kẹt ở nghiệm sai; (3) dừng khi lệch < ~3°. Kết quả: lệch TB **2° / 4°**, chỉ 5% tư thế lệch > 15° (là các tư thế gập khuỷu sâu vượt giới hạn khớp G1), 7 ms/khung |
| Độ sâu (tay đưa ra trước hay lùi ra sau) sai nhiều — điểm yếu nhất của 1 camera | **Sửa độ sâu bằng chiều dài xương**: vị trí trên ảnh rất chính xác và chiều dài xương mỗi người không đổi, nên độ sâu = √(L² − hình chiếu²); L tự hiệu chỉnh theo từng người (trung vị vài giây gần nhất). Chiều trước/sau lấy theo MediaPipe khi nó chắc chắn, còn khi không chắc thì giữ chiều của khung trước. Đo trên chuyển động tay mô phỏng có nhiễu như MediaPipe: hướng xương lệch **9,9° → 3,4°**, giật giữa 2 khung 14,4° → 5,2°, số lần "nhảy" > 30°: 186 → 28 |
| Muốn nhận diện ít rung hơn | `python main.py --model heavy` dùng mô hình tư thế lớn của MediaPipe (rung 1,4 px thay vì 1,9 px nhưng chậm ~3 lần: 64 ms so với 19 ms / khung). Mặc định vẫn là bản `full` vì nhanh và chiều dài xương 3D ổn định hơn |
| Bàn tay robot úp khi người ngửa bàn tay (lệch 180°) | Sai số hướng tính bằng **góc–trục chuẩn** (công thức tích có hướng cũ bằng 0 ở 180° nên kẹt) + thử thêm hướng xoay cổ tay / cánh tay: 5 tư thế bàn tay thử đều lệch ≤ 1° |
| Ngồi sát camera: khuỷu tay ra ngoài khung hình thì tay robot buông xuống | Chỉ cần thấy vai + cổ tay; vị trí khuỷu lấy theo ước lượng 3D |
| Ngồi sát camera: không thấy hông thì thân robot đứng im | Nghiêng / xoay thân theo đường hai vai |
| Cúi người thì robot ngả ra sau | Đã sửa dấu góc eo (cúi / nghiêng thân giờ đúng chiều) |
| Giơ tay lên thì bàn tay robot bị ngược | Ghép tay theo vị trí + giải tay và cổ tay chung một lần; thử 6 tư thế (giơ thẳng tay lòng bàn tay trước / sau, gập khuỷu, dang ngang, đưa ra trước): hướng bàn tay sai lệch ≤ 7° |

## Kết quả thử nghiệm

- Ảnh mẫu của MediaPipe (ghép thành video): Like → **Like (74%)**, Thumbs down → **Không thích (87%)**, Victory → **Chữ V (93%)** + đã lưu ảnh, Pointing up → **Chỉ tay lên (81%)**: nhận đúng 5/5 lần.
- Bắt chước tư thế (dữ liệu khớp giả lập): đứng nghỉ, dang tay chữ T, giơ một tay, đưa tay ra trước, gập khuỷu, ngồi xổm: robot làm đúng cả 6 tư thế; khi ngồi xổm hông robot hạ từ 0,80 m xuống 0,50 m, chân vẫn chạm sàn.
- Ảnh tay mẫu của MediaPipe → bàn tay robot: *chỉ lên* (chỉ ngón trỏ duỗi, hướng lên), *chữ V* (trỏ + giữa duỗi), *like* (ngón cái hướng lên), *ngón cái chúc xuống* (ngón cái hướng xuống): đúng cả 4.
- Gật / lắc đầu (dữ liệu giả lập): gật đầu → *Gật đầu*, lắc đầu → *Lắc đầu*; đứng yên, ngoảnh sang bên, nhìn quanh chậm → không báo nhầm. Cử chỉ tay mất 1/5 khung hình vẫn được nhận; cử chỉ lẫn 33% khung hình sai không bị nhận nhầm.
- Đầu robot: quay, cúi, nghiêng theo đúng chiều; thân robot cúi / nghiêng đúng chiều.
- Trò chuyện AI (giả lập phía máy chủ): trả lời đúng lượt, nhớ lịch sử, câu bị từ chối được báo lịch sự, hội thoại dài tự bắt đầu lại; khi máy chưa đăng nhập, Bin báo một lần rồi tra Wikipedia như cũ.
- Bàn tay 5 ngón: xoè tay, nắm tay, like (chỉ ngón cái duỗi), chữ V (ngón trỏ + giữa duỗi) hiển thị đúng.
- Chạy thật với webcam: ~12–13 khung hình/giây, robot theo dõi tay và thân.
- **Độ khớp tay robot ↔ tay người** (300–400 tư thế tay ngẫu nhiên trong vùng người làm được): cánh tay trên lệch TB 2°, cẳng tay 4,2° (trước khi sửa: 11° / 30°). Chân (đứng, co gối, đá chân, bước ngang, ngồi xổm): lệch < 1°. Hướng bàn tay (chào, úp, ngửa, buông, dựng trước ngực): ≤ 1°.
- Giới hạn còn lại: độ chính xác cuối cùng phụ thuộc ước lượng 3D của MediaPipe từ một camera (độ sâu trước–sau kém chính xác nhất), và giới hạn khớp của robot G1 (khuỷu không gập sâu bằng người khi đang giơ tay).

## Cấu trúc mã

| File | Vai trò |
|---|---|
| `main.py` | Vòng lặp chính: camera → nhận diện → phản ứng / giọng nói / phím → vẽ giao diện |
| `gestures.py` | Nhận diện cử chỉ tay (mô hình + luật), hành động cơ thể, chống rung, phản hồi |
| `humanoid_sim.py` | Robot hình người 3D G1 (MuJoCo): khung cảnh, bàn tay 5 ngón, cổ 3 khớp, bắt chước tư thế / đầu / cổ tay (động học ngược), camera tự phóng to |
| `pose_detector.py` | Bọc MediaPipe PoseLandmarker (2D + 3D), bộ lọc One Euro, tính góc đầu, vẽ khung xương |
| `ui.py` | Giao diện 1600×900: robot 3D, camera góc phải, thẻ cử chỉ, hội thoại, phiên dịch |
| `hud.py` | Công cụ vẽ: chữ tiếng Việt / Nhật / Hàn, khối bo góc, hình |
| `voice.py` | Đọc (edge-tts / Google TTS + pygame) và nghe (SpeechRecognition) |
| `translator.py` | Phiên dịch: Whisper + Google Translate |
| `vision_ai.py` | Mắt AI: đo cử động, chọn ảnh, gửi Claude (ảnh + JSON schema), trả về hành động + động tác robot + câu phản hồi |
| `chatbot.py` | Trò chuyện tự do bằng mô hình AI Claude (Anthropic SDK): lời dặn hệ thống, bối cảnh, trí nhớ hội thoại, xử lý lỗi |
| `assistant.py` | Hỏi đáp: ngày giờ, thời tiết (wttr.in), kiến thức (Wikipedia) |
| `commands.py` | Hiểu lệnh nói tiếng Việt + tiếng Anh |
| `i18n.py` | Toàn bộ câu nói / chữ giao diện cho 2 ngôn ngữ |
| `models/` | `gesture_recognizer.task` (cử chỉ tay), `pose_landmarker_full.task` (cơ thể; `pose_landmarker_heavy.task` nếu tải về để dùng `--model heavy`), `g1/` (mô hình robot hình người Unitree G1 từ [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), giấy phép BSD-3 trong `models/g1/LICENSE`) |

## Ghi chú kỹ thuật
- Dự án dùng API `mediapipe.tasks` (bản mediapipe mới đã bỏ `mp.solutions`).
- MediaPipe và `cv2.imwrite` lỗi khi đường dẫn có dấu tiếng Việt; model được nạp vào bộ nhớ và ảnh được ghi bằng `cv2.imencode`.
- Nhận tối đa **2 bàn tay**; cử chỉ của bàn tay có độ tin cậy cao nhất được dùng.

## Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Màn hình đen, Bin báo "Camera đang tối đen" | Mở nắp trượt che camera; bật camera bằng phím tắt của laptop (ASUS thường là `F10` hoặc phím có hình camera); đóng Zalo/Zoom/Teams... đang dùng camera; vào *Settings → Privacy & security → Camera* bật quyền cho ứng dụng desktop. Có camera rời thì thử `run.bat --source 1`. |
| Không có tiếng | Kiểm tra Internet. Giọng edge-tts chậm quá 2,5 giây sẽ tự chuyển sang giọng Google. Câu đã đọc được lưu cache nên lần sau đọc ngay. |
| Micro không nghe lệnh | Kiểm tra dòng "Micro" góc phải; nhấn `M` để bật lại; dùng tai nghe để micro không thu tiếng của Bin. |
| Phiên dịch nhận sai ngôn ngữ | Nói cả câu (câu 1–2 từ dễ nhầm), hoặc chạy `--whisper-model small` (chính xác hơn, chậm hơn). |
| Robot không bắt chước chân | Lùi ra xa để camera thấy cả người (từ đầu tới cổ chân), đủ sáng. |
| Tay robot giật / sai | Giữ cả cánh tay (vai, khuỷu, cổ tay) trong khung hình; mặc áo khác màu nền; chuyển động chậm. |
| Không nhận ra cử chỉ | Đưa tay vào giữa khung hình, cách camera 0,5–1,5 m, lòng bàn tay hướng về camera, đủ sáng; giữ cử chỉ khoảng nửa giây. Muốn Bin phản ứng lại cùng cử chỉ thì hạ tay xuống rồi làm lại (chờ 4 giây). |
| Vẫy tay / giơ tay không nhận | Lùi ra để camera thấy được vai và đầu. |
