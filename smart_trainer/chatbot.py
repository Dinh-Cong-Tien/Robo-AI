"""Trò chuyện tự do với robot Bin bằng mô hình AI Claude (Anthropic API).

Khi bạn nói một câu không phải lệnh có sẵn (ví dụ "kể chuyện cười đi", "giải thích AI là gì",
"hôm nay mình buồn quá"), câu đó được gửi tới Claude cùng bối cảnh robot đang thấy (cử chỉ, giờ);
câu trả lời ngắn gọn được hiện trong khung hội thoại và đọc to.

Cần đăng nhập Anthropic API một lần trên máy (một trong hai cách):
    ant auth login                       (đăng nhập bằng trình duyệt, không cần khoá)
    hoặc đặt biến môi trường ANTHROPIC_API_KEY
Không có đăng nhập / không có mạng thì Bin tự quay về cách trả lời cũ (Wikipedia, lệnh có sẵn).
"""
import datetime
import os
import threading

from i18n import get_lang

MODEL = "claude-opus-5-5"
MAX_MESSAGES = 24          # quá số tin nhắn này thì bắt đầu cuộc trò chuyện mới (giữ lượt cuối)

SYSTEM = """Bạn là Bin, một robot hình người 3D thân thiện trong đồ án môn Robotic & AI của một sinh viên \
năm 3 ở Việt Nam. Bạn xuất hiện trên màn hình máy tính, nhìn người dùng qua webcam và bắt chước cơ thể, \
đầu và bàn tay của họ (đúng tay trái/phải); bạn cũng nhận diện cử chỉ (like, chữ V, vẫy tay, gật đầu...), \
phiên dịch giọng nói và trả lời câu hỏi.

Câu trả lời của bạn sẽ được ĐỌC TO bằng giọng nói tổng hợp, nên:
- Trả lời ngắn: thường 1-3 câu, tối đa khoảng 60 từ, trừ khi người dùng xin giải thích chi tiết hay kể chuyện.
- Chỉ dùng văn bản nói tự nhiên: không markdown, không gạch đầu dòng, không emoji, không đường link, \
không ký hiệu đặc biệt; viết số và đơn vị theo cách đọc được.
- Giọng điệu thân thiện, vui vẻ, xưng "mình" và gọi người dùng là "bạn" khi nói tiếng Việt.
- Trả lời bằng ngôn ngữ được ghi trong dòng [Bối cảnh] (vi = tiếng Việt, en = tiếng Anh).
- Văn bản đến từ nhận dạng giọng nói nên có thể sai chính tả hoặc thiếu dấu: hãy đoán ý hợp lý nhất; \
nếu thật sự không hiểu thì hỏi lại ngắn gọn.
- Nếu không chắc về thông tin thời sự hoặc số liệu mới, nói rõ là bạn không chắc thay vì bịa.
- Bạn không điều khiển được thiết bị nào khác ngoài màn hình này. Các lệnh có sẵn của ứng dụng (người dùng \
có thể nói): "tổng kết", "tắt/bật phiên dịch", "tiếng Anh", "tiếng Việt", "đặt lại", "tạm dừng", "thoát".

Dòng [Bối cảnh] ở đầu mỗi tin nhắn do hệ thống thêm vào (giờ hiện tại, cử chỉ robot vừa thấy), \
không phải người dùng nói; chỉ nhắc tới khi liên quan."""


def _signed_in():
    """Có đăng nhập Anthropic trên máy chưa (không đọc nội dung khoá / token)."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    base = os.environ.get("ANTHROPIC_CONFIG_DIR") or os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")), "Anthropic")
    return any(os.path.exists(os.path.join(d, "credentials", "default.json"))
               for d in (base, os.path.join(os.path.expanduser("~"), ".config", "anthropic")))


class ChatBot:
    def __init__(self, enabled=True):
        self.client = None
        self.status = "off"            # off | no_key | ready | busy | error
        self.messages = []
        self._lock = threading.Lock()
        if not enabled:
            return
        try:
            import anthropic
            self._anthropic = anthropic
            self.client = anthropic.Anthropic(timeout=40.0)
        except Exception as e:          # thiếu thư viện
            print(f"[AI] Không khởi tạo được Anthropic SDK: {e}")
            return
        self.status = "ready" if _signed_in() else "no_key"

    @property
    def available(self):
        # vẫn thử khi chưa thấy đăng nhập: SDK còn tìm được hồ sơ ở nơi khác; lỗi thì báo một lần rồi dùng cách cũ
        return self.client is not None

    def reset(self):
        with self._lock:
            self.messages = []

    def reply(self, text, context=""):
        """Trả về (câu trả lời, mã lỗi). Mã lỗi: None, "auth", "network", "refusal", "error"."""
        if self.client is None:
            return None, "auth"
        a = self._anthropic
        now = datetime.datetime.now()
        header = (f"[Bối cảnh] ngôn ngữ: {get_lang()}; bây giờ: {now:%H:%M}, "
                  f"{['thứ Hai', 'thứ Ba', 'thứ Tư', 'thứ Năm', 'thứ Sáu', 'thứ Bảy', 'Chủ nhật'][now.weekday()]} "
                  f"{now:%d/%m/%Y}" + (f"; {context}" if context else ""))
        with self._lock:
            if len(self.messages) >= MAX_MESSAGES:
                # bắt đầu cuộc trò chuyện mới, mang theo lượt cuối dưới dạng văn bản thường
                last_user = self.messages[-2]["content"]
                last_bot = "".join(getattr(b, "text", "") for b in self.messages[-1]["content"]
                                   if getattr(b, "type", "") == "text")
                self.messages = [{"role": "user", "content": last_user},
                                 {"role": "assistant", "content": last_bot or "..."}]
            msgs = self.messages + [{"role": "user", "content": f"{header}\n{text}"}]
            self.status = "busy"
            try:
                response = self.client.beta.messages.create(
                    model=MODEL,
                    max_tokens=2048,
                    system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                    output_config={"effort": "low"},       # hội thoại: trả lời nhanh
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                    messages=msgs,
                )
            except a.AuthenticationError:
                self.status = "no_key"
                return None, "auth"
            except a.PermissionDeniedError:
                self.status = "no_key"
                return None, "auth"
            except a.BadRequestError as e:
                self.status = "error"
                print(f"[AI] Yêu cầu lỗi: {e.message}")
                if "credit balance" in str(e.message).lower():
                    return None, "credit"
                return None, "error"
            except a.RateLimitError:
                self.status = "error"
                return None, "busy"
            except a.APIStatusError as e:
                self.status = "error"
                print(f"[AI] Lỗi máy chủ {e.status_code}: {e.message}")
                return None, "error"
            except a.APIConnectionError:
                self.status = "error"
                return None, "network"
            except TypeError as e:          # thiếu đăng nhập: SDK không tìm thấy thông tin xác thực
                self.status = "no_key"
                print(f"[AI] {e}")
                return None, "auth"
            if response.stop_reason == "refusal":
                self.status = "ready"
                return None, "refusal"
            answer = " ".join(b.text for b in response.content if b.type == "text").strip()
            # lưu nguyên nội dung trả về (kể cả khối suy nghĩ) để lượt sau hiểu ngữ cảnh
            self.messages = msgs + [{"role": "assistant", "content": response.content}]
            self.status = "ready"
            return answer or None, None if answer else "error"
