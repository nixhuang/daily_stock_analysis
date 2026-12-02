"""把两趟（Gemini / Groq）各自生成的每日 Markdown 合并成一份，供报告页发布脚本消费。

报告结构：头部（含「共分析 N 只」计数行 + 「## 📊 分析结果摘要」逐股一行），
其后每只股票一段，用 \\n---\\n 分隔。发布脚本只读一份 report_*.md，所以必须合并。
"""
import re
import sys


def split(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    parts = re.split(r"\n-{3,}\n", text)
    return parts[0], [p for p in parts[1:] if p.strip()]


SUMMARY_RE = re.compile(r"\|\s*评分\s*\d+")
BUY_RE = re.compile(r"\|\s*(买入|强买)\s*\|")
SELL_RE = re.compile(r"\|\s*(卖出|减仓)\s*\|")
COUNT_RE = re.compile(
    r"共分析\s*\*\*\d+\*\*\s*只股票\s*\|\s*🟢买入:\d+\s*🟡观望:\d+\s*🔴卖出:\d+"
)


def summary_lines(head):
    ls = head.splitlines()
    if "## 📊 分析结果摘要" not in ls:
        return []
    i = ls.index("## 📊 分析结果摘要")
    return [l for l in ls[i + 1:] if SUMMARY_RE.search(l)]


def main():
    first, second, out = sys.argv[1], sys.argv[2], sys.argv[3]
    head1, seg1 = split(first)
    head2, seg2 = split(second)
    lines = summary_lines(head1) + summary_lines(head2)
    buy = sum(1 for l in lines if BUY_RE.search(l))
    sell = sum(1 for l in lines if SELL_RE.search(l))
    watch = len(lines) - buy - sell

    head = COUNT_RE.sub(
        "共分析 **%d** 只股票 | 🟢买入:%d 🟡观望:%d 🔴卖出:%d"
        % (len(lines), buy, watch, sell),
        head1,
    )
    ls = head.splitlines()
    if "## 📊 分析结果摘要" in ls:
        i = ls.index("## 📊 分析结果摘要")
        before = ls[: i + 1]
        rest = [l for l in ls[i + 1:] if not SUMMARY_RE.search(l)]
        head = "\n".join(before + lines + rest)

    text = head.rstrip() + "\n" + "".join(
        "\n---\n" + s.lstrip("\n").rstrip() + "\n" for s in seg1 + seg2
    )
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print("merged: %d stocks (%d + %d sections)" % (len(lines), len(seg1), len(seg2)))


if __name__ == "__main__":
    main()
