"""从 Groq 官方模型列表里自动挑一个当前可用的对话模型。

Groq 会下线旧模型（例如 llama-3.3-70b-versatile 在 2026-12 已 404），
硬编码模型名会导致整趟分析失败。每天开工前现查一次，永远用当下真实存在的模型。
只输出模型 ID，不输出任何密钥。
"""
import json
import os
import sys
import urllib.request

BAD = ("whisper", "tts", "guard", "embed", "playai", "distil", "rerank", "speech")
PREFER = ("instant", "8b", "20b", "gpt-oss-20b", "llama-3.1", "qwen3-8b", "gpt-oss", "llama", "qwen", "kimi")


def main():
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return 1
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": "Bearer " + key, "User-Agent": "matrix-groq-pick"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.load(resp)
    ids = [
        str(x.get("id", ""))
        for x in data.get("data", [])
        if x.get("id") and not any(k in str(x["id"]).lower() for k in BAD)
    ]
    pref = [i for i in ids if any(k in i.lower() for k in PREFER)]
    pick = pref[0] if pref else (ids[0] if ids else "")
    if not pick:
        return 1
    print("|".join(ids[:12]), file=sys.stderr)
    print(pick)
    return 0


if __name__ == "__main__":
    sys.exit(main())
