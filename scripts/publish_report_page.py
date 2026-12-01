import glob, os, re, html

files = glob.glob("artifacts/**/report_*.md", recursive=True)
if not files:
    raise SystemExit("no report markdown found")
path = max(files, key=os.path.basename)
text = open(path, encoding="utf-8").read()
head = re.split(r"\n-{3,}\n", text, 1)[0]
m = re.search(r"(20\d{2})(\d{2})(\d{2})", os.path.basename(path))
date = "%s-%s-%s" % (m.group(1), m.group(2), m.group(3)) if m else "今日"
mt = re.search(r"市场状态：(.+)", head)
market = mt.group(1).strip() if mt else ""
st = re.search(r"共分析\s*\*\*(\d+)\*\*.*?买入:(\d+).*?观望:(\d+).*?卖出:(\d+)", head)
counts = st.groups() if st else ("?", "?", "?", "?")

summary_map = {}
for line in head.splitlines():
    mm = re.search(r"\*\*(.+?)\*\*:\s*(.+?)\s*\|\s*评分\s*(\d+)\s*\|\s*(.+)", line)
    if mm:
        raw, verdict, score, trend = (x.strip() for x in mm.groups())
        nm = re.search(r"\(([A-Za-z0-9.\-]+)\)", raw)
        if nm:
            summary_map[nm.group(1)] = (verdict, score, trend)

SHOW_POINTS = os.environ.get("SHOW_POINTS", "1") != "0"
heads = list(re.finditer(r"(?m)^##\s+(.+?)\s+\(([A-Za-z0-9.\-]+)\)\s*$", text))
if not heads:
    raise SystemExit("no stock sections found")

def esc(s):
    return html.escape(str(s))

def inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return s

def render(md):
    out, lines, i, in_ul = [], md.splitlines(), 0, False
    def close_ul():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False
    while i < len(lines):
        raw = lines[i].strip()
        if not raw or re.match(r"^-{3,}$", raw):
            close_ul(); i += 1; continue
        if raw.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|\s*$", lines[i+1].strip()):
            close_ul()
            hdr = [c.strip() for c in raw.strip("|").split("|")]
            i += 2
            body = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                body.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append('<div class="tw"><table><thead><tr>' + "".join("<th>%s</th>" % inline(c) for c in hdr) + "</tr></thead><tbody>")
            for row in body:
                out.append("<tr>" + "".join("<td>%s</td>" % inline(c) for c in row) + "</tr>")
            out.append("</tbody></table></div>")
            continue
        if raw.startswith("### "):
            close_ul(); out.append("<h4>%s</h4>" % inline(raw[4:])); i += 1; continue
        if raw.startswith("## ") or raw.startswith("# "):
            close_ul(); i += 1; continue
        if raw.startswith("> "):
            close_ul(); out.append("<blockquote>%s</blockquote>" % inline(raw[2:])); i += 1; continue
        if re.match(r"^[-*] ", raw):
            if not in_ul:
                out.append("<ul>"); in_ul = True
            out.append("<li>%s</li>" % inline(raw[2:])); i += 1; continue
        close_ul(); out.append("<p>%s</p>" % inline(raw)); i += 1
    close_ul()
    return "\n".join(out)

rows = []
for idx, h in enumerate(heads):
    code = h.group(2)
    name = h.group(1).lstrip("🟢🟡🔴⚪ ").strip()
    end = heads[idx+1].start() if idx+1 < len(heads) else len(text)
    body = text[h.end():end]
    if not SHOW_POINTS:
        body = re.sub(r"(?ms)^### [^\n]*作战计划.*?(?=^### |\Z)", "", body)
    verdict, score, trend = summary_map.get(code, ("", "", ""))
    rows.append(
        '<details class="stock"><summary><span class="nm">%s<span class="code">%s</span></span>'
        '<span class="vd">%s<span class="sc">%s</span><span class="chev">⌄</span></span></summary>'
        '<div class="body">%s</div></details>'
        % (esc(name), esc(code), esc(verdict), esc(score), render(body)))

DOC = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><title>每日股票分析 · __DATE__</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#12151c;color:#e6e9f0;font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:16px}
.wrap{max-width:720px;margin:0 auto}
.hd{font-size:20px;font-weight:600;margin:0 0 4px}.sub{color:#8b93a1;font-size:14px;margin-bottom:14px}
.card{background:#1b2030;border:1px solid #2c3448;border-radius:12px;padding:14px 16px;margin-bottom:12px}
.big{font-size:22px;font-weight:600;color:#8fb8f0}.lbl{color:#8b93a1;font-size:13px;margin-top:4px}
.tools{display:flex;gap:8px;margin:0 0 12px}.tools button{flex:1;background:#1b2030;color:#8fb8f0;border:1px solid #3a4662;border-radius:8px;padding:7px 0;font-size:13px}
.hint{color:#8b93a1;font-size:13px;margin:0 0 10px}
.tip{background:#232a3c;border:1px solid #6686c6;color:#bfd5ff;border-radius:8px;padding:9px 12px;font-size:14px;margin:0 0 12px}
details.stock{background:#1b2030;border:1px solid #2c3448;border-radius:10px;margin-bottom:9px;overflow:hidden}
details.stock summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 14px}
details.stock summary::-webkit-details-marker{display:none}
.nm{font-size:15px;font-weight:500}.code{color:#8b93a1;font-size:13px;font-weight:400;margin-left:7px}
.vd{font-size:14px;white-space:nowrap;color:#f0c674}.sc{color:#bfd5ff;margin-left:9px}
.chev{display:inline-block;margin-left:9px;color:#8b93a1;transition:transform .18s}
details[open] .chev{transform:rotate(180deg)}
details[open] summary{border-bottom:1px solid #2c3448}
.body{padding:6px 14px 14px}
.body h4{font-size:15px;color:#8fb8f0;margin:16px 0 7px;padding-top:9px;border-top:1px solid #2c3448}
.body h4:first-child{border-top:0;margin-top:8px;padding-top:0}
.body p{margin:6px 0;font-size:14px}.body b{color:#fff;font-weight:600}
.body ul{margin:6px 0;padding-left:20px}.body li{font-size:14px;margin:3px 0}
.body blockquote{margin:8px 0;padding:8px 10px;background:#232a3c;border-left:3px solid #6686c6;border-radius:0 6px 6px 0;font-size:14px;color:#cfd6e6}
.tw{overflow-x:auto;margin:8px 0}.body table{border-collapse:collapse;width:100%;min-width:470px;font-size:13px}
.body th,.body td{border:1px solid #33405a;padding:5px 8px;text-align:left;vertical-align:top}
.body th{background:#232a3c;color:#bfd5ff;font-weight:500;white-space:nowrap}
.ft{color:#8b93a1;font-size:13px;line-height:1.7;margin:16px 2px 30px;border-top:1px solid #2c3448;padding-top:12px}
</style></head><body><div class="wrap">
<div class="hd">每日股票分析</div><div class="sub">__DATE____MARKET__ · 点开股票名看完整分析</div>
<div class="card"><div class="big">共分析 __N__ 只</div><div class="lbl">买入 __BUY__ · 观望 __WATCH__ · 卖出 __SELL__</div></div>
<div class="tip">↓ 点下面任意一只股票，展开看完整分析</div>
<div class="tools"><button onclick="ta(1)">全部展开</button><button onclick="ta(0)">全部收起</button></div>
__ROWS__
<div class="ft">本页展示每只股票的完整 AI 分析，不含持仓成本、股数与账户信息。<br>工作日早上 08:10 开始生成，约半小时后更新；此处显示最近一次分析。<br>内容由 AI 生成，仅供研究参考，不构成投资建议。</div>
</div><script>function ta(o){document.querySelectorAll('details.stock').forEach(function(d){d.open=!!o})}document.querySelectorAll('details.stock > summary').forEach(function(s){s.addEventListener('click',function(e){e.preventDefault();var d=s.parentNode;d.open=!d.open})});</script></body></html>"""

doc = (DOC.replace("__DATE__", esc(date))
          .replace("__MARKET__", (" · " + esc(market)) if market else "")
          .replace("__N__", esc(counts[0])).replace("__BUY__", esc(counts[1]))
          .replace("__WATCH__", esc(counts[2])).replace("__SELL__", esc(counts[3]))
          .replace("__ROWS__", "\n".join(rows)))
os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(doc)
print("built", len(doc), "bytes | stocks", len(rows), "| points", SHOW_POINTS, "| from", path)
