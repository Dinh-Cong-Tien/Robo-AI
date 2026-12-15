"""Đa ngôn ngữ: tiếng Việt (mặc định) và tiếng Anh.

Dùng:  from i18n import t, set_lang, get_lang
       t("greeting")               -> câu theo ngôn ngữ hiện tại
       t("count_posture", p=90, n=2)
"""

LANGS = {
    "vi": {"label": "Tiếng Việt", "tts_voice": "vi-VN-HoaiMyNeural", "stt": "vi-VN"},
    "en": {"label": "English", "tts_voice": "en-US-JennyNeural", "stt": "en-US"},
}

_lang = "vi"

STRINGS = {
    # ---------------- chung ----------------
    "greeting": {"vi": "Xin chào, mình là Bin, robot trợ lý của bạn.",
                 "en": "Hi, I'm Bin, your robot assistant."},
    "hello_reply": {"vi": "Dạ, mình nghe đây! Bạn cần gì nào?", "en": "Yes, I'm listening! What can I do for you?"},
    "ask_what": {"vi": "Bạn cần mình giúp gì?", "en": "How can I help you?"},
    "goodbye": {"vi": "Hẹn gặp lại bạn!", "en": "See you next time!"},
    "lang_switched": {"vi": "Đã chuyển sang tiếng Việt.", "en": "Switched to English."},
    # ---------------- cử chỉ ----------------
    "g_Thumb_Up": {"vi": "Like", "en": "Like"},
    "g_Thumb_Down": {"vi": "Không thích", "en": "Dislike"},
    "g_Open_Palm": {"vi": "Xoè tay", "en": "Open palm"},
    "g_Closed_Fist": {"vi": "Nắm tay", "en": "Fist"},
    "g_Victory": {"vi": "Chữ V", "en": "Victory"},
    "g_Pointing_Up": {"vi": "Chỉ tay lên", "en": "Pointing up"},
    "g_ILoveYou": {"vi": "I love you", "en": "I love you"},
    "g_OK": {"vi": "OK", "en": "OK"},
    "g_Call": {"vi": "Gọi điện", "en": "Call me"},
    "g_wave": {"vi": "Vẫy tay", "en": "Waving"},
    "g_raise_hand": {"vi": "Giơ tay", "en": "Hand raised"},
    "g_both_up": {"vi": "Giơ hai tay", "en": "Both hands up"},
    "say_Thumb_Up": {"vi": "Like! Cảm ơn bạn nhé.", "en": "Like! Thank you."},
    "say_Thumb_Down": {"vi": "Ồ, bạn không thích à? Mình sẽ cố gắng hơn.", "en": "Oh, you don't like it? I'll try harder."},
    "say_Open_Palm": {"vi": "Xin chào bạn!", "en": "Hello there!"},
    "say_Closed_Fist": {"vi": "Cố lên nào!", "en": "Come on!"},
    "say_Victory": {"vi": "Chữ V! Mình chụp ảnh cho bạn nhé.", "en": "Victory! Taking a photo."},
    "say_Pointing_Up": {"vi": "Bạn có câu hỏi à? Cứ nói đi, mình đang nghe.", "en": "Got a question? Go ahead, I'm listening."},
    "say_ILoveYou": {"vi": "Mình cũng yêu bạn!", "en": "I love you too!"},
    "say_OK": {"vi": "OK, mình hiểu rồi.", "en": "OK, got it."},
    "say_Call": {"vi": "Bạn gọi mình à? Bin đây!", "en": "Calling me? Bin is here!"},
    "say_wave": {"vi": "Chào bạn! Rất vui được gặp bạn.", "en": "Hi! Nice to see you."},
    "say_raise_hand": {"vi": "Mời bạn phát biểu, mình đang nghe.", "en": "Go ahead, I'm listening."},
    "say_both_up": {"vi": "Hoan hô! Tuyệt vời!", "en": "Hooray! Awesome!"},
    "hint_gesture": {"vi": "Hãy đứng hoặc ngồi trước camera. Robot sẽ bắt chước cơ thể và bàn tay của bạn, đúng tay trái/phải như người thật. Thử giơ tay, dang tay, nắm tay hoặc giơ ngón cái nhé.", "en": "Stand or sit in front of the camera. The robot mirrors your body and hands. Try raising your arms, spreading them, making a fist or a thumbs up."},
    "rs_idle": {"vi": "Đang chờ bạn vào khung hình", "en": "Waiting for you"},
    "ai_st_off": {"vi": "tắt", "en": "off"},
    "ai_thinking": {"vi": "Để mình nghĩ một chút...", "en": "Let me think..."},
    "ai_st_missing": {"vi": "chưa có mô hình", "en": "no model"},
    "ai_st_loading": {"vi": "đang nạp...", "en": "loading..."},
    "ai_st_ready": {"vi": "bật (trên máy)", "en": "on (local)"},
    "ai_st_busy": {"vi": "đang nghĩ...", "en": "thinking..."},
    "ai_st_error": {"vi": "lỗi", "en": "error"},
    "ai_loading": {"vi": "Bộ não AI của mình đang khởi động, lần này mình trả lời đơn giản trước nhé.",
                   "en": "My AI brain is still starting up, so here's a simple answer for now."},
    "limb_head": {"vi": "đầu", "en": "head"},
    "g_nod": {"vi": "Gật đầu", "en": "Nod"},
    "g_bow": {"vi": "Cúi chào", "en": "Bow"},
    "mode_mimic_on": {"vi": "Chế độ bắt chước: robot làm đúng y như bạn, không thêm động tác nào.",
                      "en": "Mimic mode: the robot copies you exactly, no extra moves."},
    "mode_react_on": {"vi": "Chế độ phản hồi: robot sẽ đáp lại cử chỉ của bạn bằng động tác.",
                      "en": "Response mode: the robot answers your gestures with its own moves."},
    "rs_mode_mimic": {"vi": "Bắt chước 100%", "en": "Exact mimic"},
    "rs_mode_react": {"vi": "Phản hồi", "en": "Responding"},
    "talking": {"vi": "trò chuyện với bạn", "en": "chatting with you"},
    "see_local": {"vi": "Mình thấy bạn đang làm cử chỉ {g}.", "en": "I can see you doing: {g}."},
    "see_nothing": {"vi": "Mình chưa thấy bạn làm cử chỉ nào rõ ràng.", "en": "I can't see any clear gesture yet."},
    "g_clap": {"vi": "Vỗ tay", "en": "Clapping"},
    "g_heart": {"vi": "Bắn tim", "en": "Heart"},
    "g_think": {"vi": "Suy nghĩ", "en": "Thinking"},
    "g_hands_on_head": {"vi": "Ôm đầu", "en": "Hands on head"},
    "g_cover_face": {"vi": "Che mặt", "en": "Covering face"},
    "g_cross_arms": {"vi": "Khoanh tay", "en": "Arms crossed"},
    "say_clap": {"vi": "Hoan hô! Bin vỗ tay cùng bạn nè!", "en": "Yay! Bin claps with you!"},
    "say_heart": {"vi": "Bin bắn tim lại cho bạn nè!", "en": "Bin sends a heart back!"},
    "say_think": {"vi": "Bạn đang suy nghĩ gì thế? Cần mình giúp không?", "en": "What are you thinking about? Need help?"},
    "say_hands_on_head": {"vi": "Có chuyện gì khó à? Bình tĩnh nha, mình ở đây.", "en": "Something tough? Stay calm, I'm here."},
    "say_cover_face": {"vi": "Ú òa! Mình thấy bạn rồi nhé!", "en": "Peekaboo! I see you!"},
    "say_cross_arms": {"vi": "Bạn khoanh tay chờ ai thế? Mình khoanh tay cùng nè.", "en": "Waiting for someone? I'll cross my arms too."},
    "g_namaste": {"vi": "Chắp tay chào", "en": "Namaste"},
    "say_bow": {"vi": "Bin cúi chào lại bạn nè!", "en": "Bin bows back to you!"},
    "say_namaste": {"vi": "Bin chắp tay chào lại bạn!", "en": "Bin greets you back with joined hands!"},
    "rs_react": {"vi": "Đang đáp lại: {g}", "en": "Responding: {g}"},
    "g_shake": {"vi": "Lắc đầu", "en": "Head shake"},
    "say_nod": {"vi": "Bạn gật đầu, vậy là đồng ý rồi nhé!", "en": "You nodded, so that's a yes!"},
    "say_shake": {"vi": "Bạn lắc đầu à? Không sao đâu.", "en": "You shook your head? That's okay."},
    "limb_left_arm": {"vi": "tay trái", "en": "left arm"},
    "limb_right_arm": {"vi": "tay phải", "en": "right arm"},
    "limb_left_leg": {"vi": "chân trái", "en": "left leg"},
    "limb_right_leg": {"vi": "chân phải", "en": "right leg"},
    "rs_follow": {"vi": "Đang bắt chước bạn", "en": "Mirroring you"},
    "ui_camera": {"vi": "CAMERA CỦA BẠN", "en": "YOUR CAMERA"},
    "sum_gestures": {"vi": "cử chỉ đã nhận diện: {items}", "en": "gestures recognized: {items}"},
    "count_gestures": {"vi": "Mình đã nhận diện {n} cử chỉ. {detail}", "en": "I've recognized {n} gestures. {detail}"},
    "photo_saved": {"vi": "Đã lưu ảnh: {f}", "en": "Photo saved: {f}"},
    "ui_gesture_title": {"vi": "CỬ CHỈ", "en": "GESTURE"},
    "ui_no_gesture": {"vi": "Chưa thấy cử chỉ", "en": "No gesture"},
    "ui_fingers": {"vi": "ngón tay", "en": "fingers"},
    "ui_hand_Left": {"vi": "tay trái", "en": "left hand"},
    "ui_hand_Right": {"vi": "tay phải", "en": "right hand"},
    "ui_confidence": {"vi": "độ tin cậy", "en": "confidence"},
    "ui_total": {"vi": "lần nhận diện", "en": "recognized"},
    "ui_no_hand": {"vi": "Đưa tay vào khung hình", "en": "Show your hand"},

    # ---------------- tổng kết ----------------
    "summary": {"vi": "Tổng kết: {items}. Thời gian {m} phút.", "en": "Summary: {items}. Time: {m} minutes."},
    "summary_empty": {"vi": "Bạn chưa có kết quả nào. Đã sử dụng {m} phút.",
                      "en": "No results yet. You've been here for {m} minutes."},

    # ---------------- phản hồi lệnh ----------------
    "reset_done": {"vi": "Đã đặt lại bộ đếm cử chỉ.", "en": "Gesture counter reset."},
    "paused": {"vi": "Đã tạm dừng. Nói tiếp tục khi bạn sẵn sàng.", "en": "Paused. Say continue when you're ready."},
    "resumed": {"vi": "Tiếp tục nào!", "en": "Let's continue!"},
    "time_now": {"vi": "Bây giờ là {h} giờ {mi} phút. Bạn đã dùng {m} phút.",
                 "en": "It's {h}:{mi:02d}. You've been here for {m} minutes."},
    "help": {"vi": "Bạn cứ nói tiếng Anh, tiếng Nhật hay ngôn ngữ khác, mình sẽ dịch sang tiếng Việt. "
                   "Bạn cũng có thể hỏi mình: hôm nay thứ mấy, mấy giờ rồi, thời tiết thế nào, "
                   "hay hỏi kiến thức như Hà Nội là gì, hoặc trò chuyện bất cứ điều gì với mình. Hoặc làm cử chỉ như like, chữ V, vẫy tay, gật đầu, lắc đầu. Lệnh khác: tổng kết, tắt phiên dịch, thoát.",
             "en": "Speak any foreign language and I'll translate it. You can also ask me: what day is it, "
                   "what time is it, what's the weather, or questions like who is Albert Einstein, or just chat with me about anything. "
                   "Or show gestures like thumbs up, victory, waving, nodding or shaking your head. Other commands: summary, stop translating, exit."},
    "weather_today": {"vi": "Thời tiết ở {place} bây giờ: {desc}, {temp} độ, cảm giác như {feels} độ. Hôm nay từ {lo} đến {hi} độ, khả năng mưa {rain} phần trăm.",
                      "en": "Weather in {place} now: {desc}, {temp} degrees, feels like {feels}. Today {lo} to {hi} degrees, {rain} percent chance of rain."},
    "weather_day": {"vi": "{when} ở {place}: {desc}, nhiệt độ từ {lo} đến {hi} độ, khả năng mưa {rain} phần trăm.",
                    "en": "{when} in {place}: {desc}, {lo} to {hi} degrees, {rain} percent chance of rain."},
    "act_wave": {"vi": "vẫy tay", "en": "wave"},
    "act_bow": {"vi": "cúi chào", "en": "bow"},
    "act_namaste": {"vi": "chắp tay chào", "en": "greet with joined hands"},
    "act_clap": {"vi": "vỗ tay", "en": "clap"},
    "act_heart": {"vi": "bắn tim", "en": "make a heart"},
    "act_thumbs_up": {"vi": "giơ ngón cái", "en": "give a thumbs up"},
    "act_thumbs_down": {"vi": "chúc ngón cái xuống", "en": "give a thumbs down"},
    "act_victory": {"vi": "làm chữ V", "en": "make a V sign"},
    "act_point_up": {"vi": "chỉ tay lên", "en": "point up"},
    "act_ok": {"vi": "làm dấu OK", "en": "make an OK sign"},
    "act_call": {"vi": "làm động tác gọi điện", "en": "make a call sign"},
    "act_ily": {"vi": "làm ký hiệu I love you", "en": "make the I love you sign"},
    "act_cheer": {"vi": "giơ hai tay hoan hô", "en": "raise both hands"},
    "act_high_five": {"vi": "giơ tay", "en": "raise my hand"},
    "act_fist_pump": {"vi": "nắm tay cổ vũ", "en": "do a fist pump"},
    "act_nod": {"vi": "gật đầu", "en": "nod"},
    "act_shake": {"vi": "lắc đầu", "en": "shake my head"},
    "act_think": {"vi": "làm bộ suy nghĩ", "en": "do a thinking pose"},
    "act_shrug": {"vi": "nhún vai", "en": "shrug"},
    "act_peekaboo": {"vi": "ú òa", "en": "play peekaboo"},
    "act_hands_on_head": {"vi": "đặt tay lên đầu", "en": "put my hands on my head"},
    "act_cross_arms": {"vi": "khoanh tay", "en": "cross my arms"},
    "act_dance": {"vi": "nhảy", "en": "dance"},
    "act_side_left": {"vi": "trái", "en": "with my left hand"},
    "act_side_right": {"vi": "phải", "en": "with my right hand"},
    "act_hand_left": {"vi": "tay trái", "en": "with my left hand"},
    "act_hand_right": {"vi": "tay phải", "en": "with my right hand"},
    "act_then": {"vi": " rồi ", "en": " and then "},
    "act_reply": {"vi": "Được luôn, mình {a} nè!|Ok, xem mình {a} nhé!|Đây, mình {a} đây!",
                  "en": "Sure, watch me {a}!|Okay, here I {a}!|Here you go, I {a}!"},
    "weather_looking": {"vi": "Để mình xem dự báo thời tiết...", "en": "Let me check the forecast..."},
    "weather_here": {"vi": "chỗ bạn", "en": "your area"},
    "weather_tomorrow": {"vi": "Ngày mai", "en": "Tomorrow"},
    "weather_no_place": {"vi": "Mình không tìm thấy nơi nào tên {place}. Bạn nói lại tên tỉnh hoặc thành phố giúp mình nhé.",
                         "en": "I couldn't find a place called {place}. Could you say the city name again?"},
    "weather": {"vi": "Thời tiết {place} hiện tại: {desc}, {temp} độ C, cảm giác như {feels} độ, độ ẩm {hum} phần trăm.",
                "en": "Weather in {place} now: {desc}, {temp} degrees Celsius, feels like {feels}, humidity {hum} percent."},
    "web_error": {"vi": "Mình không tra cứu được, hãy kiểm tra kết nối mạng.",
                  "en": "I couldn't look that up. Please check your internet connection."},
    "web_not_found": {"vi": "Mình không tìm thấy thông tin về {q}.", "en": "I couldn't find anything about {q}."},
    "thinking": {"vi": "Để mình tra cứu một chút.", "en": "Let me look that up."},
    "unknown": {"vi": "Mình chưa hiểu. Bạn hãy nói hướng dẫn để nghe các lệnh nhé.",
                "en": "Sorry, I didn't get that. Say help to hear the commands."},
    "cam_dark": {"vi": "Camera đang tối đen. Hãy mở nắp che camera, bật camera bằng phím tắt trên laptop, "
                        "hoặc đóng ứng dụng khác đang dùng camera.",
                 "en": "The camera image is completely dark. Open the camera cover, turn the camera on with "
                       "the laptop's camera key, or close other apps using the camera."},
    "absent": {"vi": "Mình không thấy bạn, hãy vào giữa khung hình nhé.",
               "en": "I can't see you, please step into the middle of the frame."},

    # ---------------- phiên dịch ----------------
    "tr_on": {"vi": "Phiên dịch đã sẵn sàng. Bạn nói tiếng Anh, tiếng Nhật hay bất kỳ ngôn ngữ nào, "
                    "mình sẽ dịch sang tiếng Việt.",
              "en": "Translation is ready. Speak any language and I'll translate it into English."},
    "tr_off": {"vi": "Đã tắt phiên dịch.", "en": "Translation mode off."},
    "tr_loading": {"vi": "Đang tải mô hình phiên dịch, bạn đợi một chút nhé.",
                   "en": "Loading the translation model, please wait a moment."},
    "tr_load_fail": {"vi": "Không tải được mô hình phiên dịch. Hãy kiểm tra kết nối mạng.",
                     "en": "Couldn't load the translation model. Please check your internet connection."},
    "tr_error": {"vi": "Mình nghe được nhưng chưa dịch được, hãy kiểm tra kết nối mạng.",
                 "en": "I heard you but couldn't translate. Please check your internet connection."},
    "ui_translate": {"vi": "Phiên dịch", "en": "Translate"},
    "ui_tr_title": {"vi": "PHIÊN DỊCH", "en": "TRANSLATION"},
    "ui_tr_hint": {"vi": "Hãy nói bất kỳ ngôn ngữ nào...", "en": "Speak any language..."},
    "ui_tr_detected": {"vi": "Nghe được ({lname})", "en": "Heard ({lname})"},
    "ui_tr_result": {"vi": "Dịch sang {lname}", "en": "Translated to {lname}"},
    "tr_st_idle": {"vi": "tắt", "en": "off"},
    "tr_st_loading": {"vi": "đang tải mô hình...", "en": "loading model..."},
    "tr_st_ready": {"vi": "đang nghe", "en": "listening"},
    "tr_st_busy": {"vi": "đang dịch...", "en": "translating..."},
    "tr_st_error": {"vi": "lỗi", "en": "error"},

    # ---------------- giao diện ----------------
    "ui_voice": {"vi": "Giọng nói", "en": "Voice"},
    "ui_mic": {"vi": "Micro", "en": "Mic"},
    "ui_lang": {"vi": "Ngôn ngữ", "en": "Language"},
    "ui_paused": {"vi": "TẠM DỪNG", "en": "PAUSED"},
    "ui_no_person": {"vi": "Không thấy người trong khung hình", "en": "No person in the frame"},
    "ui_you": {"vi": "Bạn nói", "en": "You said"},
    "app_subtitle": {"vi": "Bin · robot hình người 3D bắt chước bạn, phiên dịch & hỏi đáp",
                     "en": "Bin · 3D humanoid robot that mirrors you, translator & Q&A"},
    "ui_tr_off_hint": {"vi": "Phiên dịch đang tắt. Nhấn T hoặc nói \"bật phiên dịch\".",
                       "en": "Translation is off. Press T or say \"translate\"."},
    "ui_waiting": {"vi": "Chưa thấy người", "en": "No one detected"},
    "ui_chat": {"vi": "HỘI THOẠI", "en": "CONVERSATION"},
    "ui_chat_empty": {"vi": "Hãy nói gì đó với Bin...", "en": "Say something to Bin..."},
    "ui_keys_title": {"vi": "PHÍM TẮT", "en": "SHORTCUTS"},
    "keys_list": {"vi": [("T", "Phiên dịch"), ("L", "Ngôn ngữ"), ("R", "Đặt lại"),
                         ("S", "Tổng kết"), ("V", "Giọng"), ("M", "Micro"), ("Space", "Tạm dừng"), ("Q", "Thoát")],
                  "en": [("T", "Translate"), ("L", "Language"), ("R", "Reset"),
                         ("S", "Summary"), ("V", "Voice"), ("M", "Mic"), ("Space", "Pause"), ("Q", "Quit")]},
    "s_on": {"vi": "bật", "en": "on"},
    "s_off": {"vi": "tắt", "en": "off"},
    "s_listening": {"vi": "đang nghe", "en": "listening"},
    "s_offline": {"vi": "mất mạng", "en": "offline"},
    "s_mic_error": {"vi": "lỗi micro", "en": "mic error"},
    "s_audio_error": {"vi": "lỗi loa", "en": "audio error"},
    "loading": {"vi": "Đang tải mô hình nhận diện tư thế...", "en": "Loading pose model..."},
}


def set_lang(lang):
    global _lang
    if lang in LANGS:
        _lang = lang


def get_lang():
    return _lang


def lang_info(lang=None):
    return LANGS[lang or _lang]


def t(key, lang=None, **kw):
    entry = STRINGS.get(key)
    if entry is None:
        return key
    value = entry.get(lang or _lang, entry["vi"])
    return value.format(**kw) if kw and isinstance(value, str) else value
