"""Daily analysis list = NIX-Matrix watchlist, split by AI provider (2026-12-02).

Usage:
  python scripts/matrix_watchlist.py gemini   -> 长持仓 (hold=long)，走 Gemini
  python scripts/matrix_watchlist.py groq     -> 短持仓 (hold=short) + 重点组，走 Groq
  python scripts/matrix_watchlist.py          -> 全部 26 只（兼容旧调用）

Fork-only file: upstream sync does not overwrite it. On any failure it prints
nothing and the workflow keeps the repository-configured STOCK_LIST as fallback.
"""
import json
import sys
import urllib.request

URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/holdings.json"


def load(kind):
    req = urllib.request.Request(URL, headers={"User-Agent": "matrix-watchlist-sync"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        cfg = json.load(resp)
    positions = cfg.get("positions") or {}
    focus = cfg.get("focus") or {}
    longs = [str(k).strip().upper() for k, v in positions.items()
             if (v or {}).get("hold") == "long"]
    shorts = [str(k).strip().upper() for k, v in positions.items()
              if (v or {}).get("hold") == "short"]
    focus_codes = [str(k).strip().upper() for k in focus]
    if kind == "gemini":
        wanted = longs
    elif kind == "groq":
        wanted = shorts + focus_codes
    else:
        wanted = longs + shorts + focus_codes
    codes = []
    for code in wanted:
        if code and code not in codes:
            codes.append(code)
    return codes


def main():
    kind = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
    try:
        codes = load(kind)
    except Exception as exc:
        print("watchlist fetch failed: %s" % exc, file=sys.stderr)
        return 1
    if not codes:
        print("watchlist is empty", file=sys.stderr)
        return 1
    print(",".join(codes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
