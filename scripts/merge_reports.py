"""把多趟（Gemini / Groq / 补跑）各自生成的每日 Markdown 合并成一份。

报告结构：头部（「共分析 N 只」计数 + 「## 📊 分析结果摘要」逐股一行），
其后每只股票一段，以 `## 名称 (CODE)` 开头，段与段之间用 \\n---\\n 分隔；
同一只股票的表格等续段没有标题，跟随在前一段之后。

按股票代码去重（保留最后一趟的结果），这样「配额失败留下空段落 → 补跑成功」
会自动用新报告替换旧内容，不会在报告页出现重复卡片。
用法：python scripts/merge_reports.py part1.md part2.md [part3.md ...] out.md
"""
import re
import sys

SUMMARY_RE = re.compile(r"\|\s*评分\s*\d+")
BUY_RE = re.compile(r"\|\s*(买入|强买)\s*\|")
SELL_RE = re.compile(r"\|\s*(卖出|减仓)\s*\|")
COUNT_RE = re.compile(
    r"共分析\s*\*\*\d+\*\*\s*只股票\s*\|\s*🟢买入:\d+\s*🟡观望:\d+\s*🔴卖出:\d+"
)
HEAD_RE = re.compile(r"(?m)^##\s+.+?\s+\(([A-Za-z0-9.\-]+)\)\s*$")
SUM_CODE_RE = re.compile(r"\*\*[^*()]+\(([A-Za-z0-9.\-]+)\)\*\*")


def norm(code):
    return str(code).strip().upper().replace(".", "-").replace("_", "-")


def split(path):
    with open(path, encoding="utf-8") as f:
        parts = re.split(r"\n-{3,}\n", f.read())
    return parts[0], [p for p in parts[1:] if p.strip()]


def summary_lines(head):
    ls = head.splitlines()
    if "## 📊 分析结果摘要" not in ls:
        return []
    i = ls.index("## 📊 分析结果摘要")
    return [l for l in ls[i + 1:] if SUMMARY_RE.search(l)]


def groups(sections):
    """把无标题续段并入前一只股票；返回 [(code, [段...]), ...]。"""
    out, cur = [], None
    for p in sections:
        m = HEAD_RE.search(p)
        if m:
            cur = [norm(m.group(1)), [p]]
            out.append(cur)
        elif cur is not None:
            cur[1].append(p)
    return out


def main():
    args = sys.argv[1:]
    if len(args) < 3:
        raise SystemExit("need >=2 inputs and 1 output")
    paths, out = args[:-1], args[-1]
    heads, all_sections = [], []
    for p in paths:
        head, secs = split(p)
        heads.append(head)
        all_sections.extend(secs)

    # 摘要行按代码去重，保留最后一趟
    summ = {}
    for head in heads:
        for line in summary_lines(head):
            m = SUM_CODE_RE.search(line)
            summ[norm(m.group(1)) if m else line] = line
    lines = list(summ.values())
    buy = sum(1 for l in lines if BUY_RE.search(l))
    sell = sum(1 for l in lines if SELL_RE.search(l))
    watch = len(lines) - buy - sell

    # 正文段落按代码去重，保留最后一趟（补跑覆盖失败占位）
    sec_map = {}
    for code, segs in groups(all_sections):
        sec_map[code] = segs

    head = COUNT_RE.sub(
        "共分析 **%d** 只股票 | 🟢买入:%d 🟡观望:%d 🔴卖出:%d"
        % (len(lines), buy, watch, sell),
        heads[0],
    )
    ls = head.splitlines()
    if "## 📊 分析结果摘要" in ls:
        i = ls.index("## 📊 分析结果摘要")
        before = ls[: i + 1]
        rest = [l for l in ls[i + 1:] if not SUMMARY_RE.search(l)]
        head = "\n".join(before + lines + rest)

    body = ""
    for segs in sec_map.values():
        for s in segs:
            body += "\n---\n" + s.strip() + "\n"
    with open(out, "w", encoding="utf-8") as f:
        f.write(head.rstrip() + "\n" + body)
    print("merged: %d stocks (%d sections from %d parts)"
          % (len(lines), len(all_sections), len(paths)))


if __name__ == "__main__":
    main()
