# Robo-AI: Robot hình người 3D bắt chước cơ thể bạn

Đồ án môn Robotic & AI: dùng thị giác máy tính theo dõi cơ thể, bàn tay và cử chỉ của người qua webcam; một **robot hình người 3D** dáng linh vật chibi dễ thương (khung xương Unitree G1, mô phỏng bằng MuJoCo) bắt chước bạn, đúng tay trái/phải như người thật: quay / cúi / nghiêng đầu, giơ tay, dang tay, xoay cổ tay, cúi người, ngồi xổm, nắm/xoè **bàn tay 5 ngón** theo từng ngón của bạn. Kèm trợ lý giọng nói "Bin" biết nhận diện cử chỉ, phiên dịch và hỏi đáp.

- **Robot hình người 3D bắt chước toàn thân** (MediaPipe Pose 3D → động học ngược → robot G1): màn hình chính là robot, camera của bạn ở góc phải.
- **Nhận diện cử chỉ qua webcam** (MediaPipe Gesture Recognizer + Pose): like, không thích, xoè tay, nắm tay, chữ V (chụp ảnh), chỉ lên, I love you, OK, gọi điện, vẫy tay, giơ tay, giơ hai tay, **gật đầu, lắc đầu**.
- **Phiên dịch giọng nói (bật sẵn khi mở)**: nói tiếng Anh, tiếng Nhật, tiếng Hàn... → Bin hiện bản dịch tiếng Việt lên màn hình và đọc to.
- **Hiểu hành động và đáp lại**: robot nhận ra bạn vẫy tay, cúi chào, chắp tay, vỗ tay, bắn tim, chống cằm, khoanh tay, giơ like/chữ V... rồi đáp lại bằng động tác phù hợp, đúng tay. **Mắt AI** (Claude có thị giác) hiểu thêm các hành động khác như uống nước, vươn vai, khoe đồ vật; hỏi "mình đang làm gì?" là Bin trả lời.
- **Trò chuyện tự do bằng AI**: nói bất cứ điều gì, Bin trả lời bằng mô hình AI Claude (cần đăng nhập Anthropic, xem hướng dẫn).
- **Hỏi đáp**: "hôm nay thứ mấy", "thời tiết thế nào", "Hà Nội là gì"... (tra cứu Internet)
- **Lệnh nói tiếng Việt**: "tổng kết", "tắt phiên dịch", "thoát"...

**Chạy:** nhấp đúp `run.bat`.

Hướng dẫn đầy đủ: [smart_trainer/README.md](smart_trainer/README.md)

Phát triển từ repo [Tracking-Physical-Activities-with-MediaPipe-and-OpenCV](https://github.com/Pushtogithub23/Tracking-Physical-Activities-with-MediaPipe-and-OpenCV) (giấy phép trong `LICENSE`). Mô hình robot Unitree G1 từ MuJoCo Menagerie (giấy phép BSD-3 trong `smart_trainer/models/g1/LICENSE`).
