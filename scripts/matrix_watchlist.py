"""Daily analysis list = NIX-Matrix watchlist (holdings only).

Fork-only file: upstream sync does not overwrite it. The workflow calls this
script before analysis; on any failure it prints nothing and the workflow keeps
the repository-configured STOCK_LIST as a fallback.
The focus group is intentionally excluded (2026-12-01).
"""
import json
import sys
import urllib.request

URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/holdings.json"


def load():
    req = urllib.request.Request(URL, headers={"User-Agent": "matrix-watchlist-sync"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        cfg = json.load(resp)
    codes = []
    for key in ("positions",):
        for raw in (cfg.get(key) or {}):
            code = str(raw).strip().upper()
            if code and code not in codes:
                codes.append(code)
    return codes


def main():
    try:
        codes = load()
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
