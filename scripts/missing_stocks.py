"""列出当天该出报告、但合并后的 Markdown 里没有的股票。"""
import os
import re

WANT = [x.strip() for x in os.environ.get("WANT_LIST", "").split(",") if x.strip()]
PATH = os.environ.get("REPORT_PATH", "")


def norm(c):
    return str(c).strip().upper().replace(".", "-").replace("_", "-")


def main():
    text = open(PATH, encoding="utf-8").read()
    have = {
        norm(m) for m in re.findall(r"(?m)^##\s+.+?\s+\(([A-Za-z0-9.\-]+)\)\s*$", text)
    }
    print(",".join(c for c in WANT if norm(c) not in have))


if __name__ == "__main__":
    main()
