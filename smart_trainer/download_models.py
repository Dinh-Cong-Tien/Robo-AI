"""Tải mô hình AI trò chuyện chạy trên máy cho Bin (miễn phí, không cần tài khoản).

    python download_models.py            # bản 1.5B, mặc định (~1,5 GB)
    python download_models.py 3b         # bản 3B: thông minh hơn, chậm hơn (~3,1 GB), chạy main.py --llm 3b

Mô hình: Qwen2.5 Instruct (Alibaba, giấy phép Apache 2.0 / Qwen) đã chuyển sang CTranslate2 int8
(Hugging Face: jncraton/Qwen2.5-*-Instruct-ct2-int8). Lưu vào models/llm/ — không đẩy lên git.
"""
import os
import sys

from huggingface_hub import snapshot_download

HERE = os.path.dirname(os.path.abspath(__file__))
REPOS = {"3b": "jncraton/Qwen2.5-3B-Instruct-ct2-int8", "small": "jncraton/Qwen2.5-1.5B-Instruct-ct2-int8"}

if __name__ == "__main__":
    which = (sys.argv[1] if len(sys.argv) > 1 else "small").lower()
    repo = REPOS.get(which, REPOS["small"])
    dest = os.path.join(HERE, "models", "llm", repo.split("/")[1])
    print(f"Đang tải {repo} vào {dest} ...")
    snapshot_download(repo, local_dir=dest,
                      allow_patterns=["model.bin", "config.json", "vocabulary.json", "tokenizer.json",
                                      "tokenizer_config.json"])
    print("Xong. Chạy lại run.bat, ô AI trên thanh trạng thái sẽ là 'bật (trên máy)'.")
