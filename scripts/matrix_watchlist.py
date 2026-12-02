"""Daily analysis list = NIX-Matrix 持仓 + 重点里，当天有红/黄/紫灯预警的股票。

用户口径（2026-12-02）：
  - 只出红/黄/紫灯股票的 AI 报告（紫灯＝目标空间提示，也算有动静）；
  - 某天一只红/黄灯都没有 -> 输出空串，调用方不跑分析、不出报告；
  - 读不到看板数据 -> 退出码 1，调用方沿用仓库原配置（宁可多出，不要漏出）。

用法：
  python scripts/matrix_watchlist.py           -> 全部红/黄灯股票
  python scripts/matrix_watchlist.py gemini    -> 长持仓中的红/黄灯股票
  python scripts/matrix_watchlist.py groq      -> 短持仓 + 重点组中的红/黄灯股票
"""
import json
import sys
import time
import urllib.request

HOLDINGS_URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/holdings.json"
STATUS_URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/status.json"


def norm(code):
    return str(code).strip().upper().replace(".", "-").replace("_", "-")


def fetch(url):
    # raw.githubusercontent.com 有 CDN 缓存；带时间戳拿当天首页刚发布的 status.json
    req = urllib.request.Request(
        url + ("&" if "?" in url else "?") + "t=" + str(int(time.time())),
        headers={"User-Agent": "matrix-watchlist-sync", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def load(kind):
    cfg = fetch(HOLDINGS_URL)
    positions = cfg.get("positions") or {}
    focus = cfg.get("focus") or {}
    longs = [k for k, v in positions.items() if (v or {}).get("hold") == "long"]
    shorts = [k for k, v in positions.items() if (v or {}).get("hold") == "short"]
    focus_codes = list(focus)
    if kind == "gemini":
        wanted = longs
    elif kind == "groq":
        wanted = shorts + focus_codes
    else:
        wanted = longs + shorts + focus_codes

    status = fetch(STATUS_URL)
    active = set()
    for bucket in (status.get("signal_members") or {}).values():
        if not isinstance(bucket, dict):
            continue
        for level in ("red", "yellow", "purple"):
            for item in bucket.get(level) or []:
                if isinstance(item, dict) and item.get("symbol"):
                    active.add(norm(item["symbol"]))

    codes = []
    for code in wanted:
        if norm(code) in active and code not in codes:
            codes.append(code)
    return codes


def main():
    kind = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
    try:
        codes = load(kind)
    except Exception as exc:
        print("watchlist fetch failed: %s" % exc, file=sys.stderr)
        return 1
    print(",".join(codes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
