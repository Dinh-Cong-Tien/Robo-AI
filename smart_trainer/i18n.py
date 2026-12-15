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
    "ask_what": {"vi": "Bạn cần mình giúp gì?", "en": "How can I help you?"},
    "goodbye": {"vi": "Hẹn gặp lại bạn!", "en": "See you next time!"},
    "lang_switched": {"vi": "Đã chuyển sang tiếng Việt.", "en": "Switched to English."},
    # ---------------- tên chế độ ----------------
    "name_posture": {"vi": "dáng ngồi", "en": "sitting posture"},

    "hint_posture": {"vi": "Chế độ theo dõi dáng ngồi. Hãy ngồi thẳng rồi nói hiệu chỉnh, hoặc nhấn phím C, "
                           "để mình ghi nhớ dáng chuẩn của bạn.",
                     "en": "Posture monitoring. Sit up straight, then say calibrate or press C "
                           "so I can remember your correct posture."},

    # ---------------- dáng ngồi ----------------
    "st_good": {"vi": "Ngồi thẳng", "en": "Upright"},
    "st_head_down": {"vi": "Cúi đầu", "en": "Head down"},
    "st_hunched": {"vi": "Gù lưng", "en": "Hunched"},
    "st_leaning": {"vi": "Nghiêng người", "en": "Leaning"},
    "alert_head_down": {"vi": "Bạn đang cúi đầu, hãy ngẩng đầu lên nhé.",
                        "en": "Your head is down, please lift your head up."},
    "alert_hunched": {"vi": "Bạn đang gù lưng, hãy ngồi thẳng lưng lên.",
                      "en": "You are hunching, please straighten your back."},
    "alert_leaning": {"vi": "Bạn đang ngồi nghiêng, hãy cân bằng lại hai vai.",
                      "en": "You are leaning, please level your shoulders."},
    "posture_fixed": {"vi": "Tốt lắm, giữ dáng ngồi thẳng như vậy nhé.",
                      "en": "Great, keep sitting up straight like that."},
    "posture_break": {"vi": "Bạn đã ngồi 30 phút rồi, hãy đứng dậy vận động một chút nhé.",
                      "en": "You've been sitting for 30 minutes, stand up and move around a bit."},
    "fb_posture_good": {"vi": "Dáng ngồi tốt!", "en": "Good posture!"},
    "fb_posture_missing": {"vi": "Chưa thấy rõ vai và đầu", "en": "Shoulders and head not clearly visible"},
    "view_side": {"vi": "Nhìn ngang", "en": "Side view"},
    "view_front": {"vi": "Nhìn thẳng", "en": "Front view"},

    # ---------------- tổng kết ----------------
    "sum_posture": {"vi": "ngồi đúng tư thế {p} phần trăm thời gian", "en": "good posture {p} percent of the time"},
    "summary": {"vi": "Tổng kết: {items}. Thời gian {m} phút.", "en": "Summary: {items}. Time: {m} minutes."},
    "summary_empty": {"vi": "Bạn chưa có kết quả nào. Đã sử dụng {m} phút.",
                      "en": "No results yet. You've been here for {m} minutes."},

    # ---------------- phản hồi lệnh ----------------
    "reset_done": {"vi": "Đã đặt lại kết quả theo dõi.", "en": "Tracking results reset."},
    "calib_ok": {"vi": "Đã ghi nhớ dáng ngồi chuẩn của bạn.", "en": "Got it, I've saved your correct posture."},
    "calib_fail": {"vi": "Mình chưa thấy rõ đầu và vai của bạn, hãy ngồi vào giữa khung hình rồi thử lại.",
                   "en": "I can't see your head and shoulders clearly. Sit in the middle of the frame and try again."},
    "count_posture": {"vi": "Bạn ngồi đúng tư thế {p} phần trăm thời gian, mình đã nhắc {n} lần.",
                      "en": "You had good posture {p} percent of the time, and I reminded you {n} times."},
    "paused": {"vi": "Đã tạm dừng. Nói tiếp tục khi bạn sẵn sàng.", "en": "Paused. Say continue when you're ready."},
    "resumed": {"vi": "Tiếp tục nào!", "en": "Let's continue!"},
    "time_now": {"vi": "Bây giờ là {h} giờ {mi} phút. Bạn đã dùng {m} phút.",
                 "en": "It's {h}:{mi:02d}. You've been here for {m} minutes."},
    "help": {"vi": "Bạn cứ nói tiếng Anh, tiếng Nhật hay ngôn ngữ khác, mình sẽ dịch sang tiếng Việt. "
                   "Lệnh tiếng Việt: hiệu chỉnh, kết quả hiện tại, đặt lại, tạm dừng, tiếp tục, tổng kết, "
                   "mấy giờ rồi, tắt phiên dịch, bật phiên dịch, tiếng Anh, hoặc thoát.",
             "en": "Speak Vietnamese, Japanese or any other language and I'll translate it into English. "
                   "Commands: calibrate, how am I doing, reset, pause, continue, summary, what time is it, "
                   "stop translating, translate, Vietnamese, or exit."},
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
    "ui_view": {"vi": "Góc nhìn", "en": "View"},
    "ui_calibrated": {"vi": "đã hiệu chỉnh", "en": "calibrated"},
    "ui_good_ratio": {"vi": "Đúng tư thế", "en": "Good posture"},
    "ui_reminded": {"vi": "Bị nhắc: {n} lần", "en": "Reminders: {n}"},
    "m_neck": {"vi": "cổ", "en": "neck"},
    "m_torso": {"vi": "thân", "en": "torso"},
    "m_tilt": {"vi": "vai nghiêng", "en": "shoulder tilt"},
    "m_head": {"vi": "đầu", "en": "head"},
    "ui_voice": {"vi": "Giọng nói", "en": "Voice"},
    "ui_mic": {"vi": "Micro", "en": "Mic"},
    "ui_lang": {"vi": "Ngôn ngữ", "en": "Language"},
    "ui_paused": {"vi": "TẠM DỪNG", "en": "PAUSED"},
    "ui_no_person": {"vi": "Không thấy người trong khung hình", "en": "No person in the frame"},
    "ui_you": {"vi": "Bạn nói", "en": "You said"},
    "ui_keys": {"vi": "T phiên dịch  L ngôn ngữ  C hiệu chỉnh dáng ngồi  R đặt lại  S tổng kết  "
                      "V giọng  M micro  Space tạm dừng  Q thoát",
                "en": "T translate  L language  C calibrate posture  R reset  S summary  "
                      "V voice  M mic  Space pause  Q quit"},
    "s_on": {"vi": "bật", "en": "on"},
    "s_off": {"vi": "tắt", "en": "off"},
    "s_listening": {"vi": "đang nghe", "en": "listening"},
    "s_offline": {"vi": "mất mạng", "en": "offline"},
    "s_mic_error": {"vi": "lỗi micro", "en": "mic error"},
    "s_audio_error": {"vi": "lỗi loa", "en": "audio error"},
    "log_reminded": {"vi": "bị nhắc {n} lần", "en": "reminded {n} times"},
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
