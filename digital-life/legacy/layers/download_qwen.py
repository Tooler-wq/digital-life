"""一次性脚本：从 hf-mirror 拉 Qwen/Qwen2.5-0.5B 到本地（器官侧权重仓）。

用法：
    python layers/download_qwen.py

说明：
    - LM Studio 的 API 只吐 token，吐不出 hidden state；
      §7.3 真训练 head 必须器官侧本地跑模型，所以权重要落到本地。
    - 走 hf-mirror.com（国内可达），只取推理必需文件。
"""
import os
import sys

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # hf-mirror 不代理 xet CAS，401

DEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "organs", "models", "qwen2.5-0.5b")


def main() -> None:
    from huggingface_hub import snapshot_download
    print(f"目标目录：{DEST}")
    path = snapshot_download(
        "Qwen/Qwen2.5-0.5B",
        local_dir=DEST,
        allow_patterns=["*.json", "*.safetensors", "*.txt", "merges.txt", "vocab.json"],
    )
    print("完成：", path)
    for f in sorted(os.listdir(path)):
        size = os.path.getsize(os.path.join(path, f))
        print(f"  {f}  {size / 1e6:.1f} MB")


if __name__ == "__main__":
    sys.exit(main())
