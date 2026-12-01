import glob, os, re, html
files = glob.glob("artifacts/**/report_*.md", recursive=True)
if not files:
    raise SystemExit("no report markdown found")
path = max(files, key=os.path.basename)
text = open(path, encoding="utf-8").read()
head = re.split(r"\n-{3,}\n", text, 1)[0]
m = re.search(r"(20\d{2})(\d{2})(\d{2})", os.path.basename(path))
date = "%s-%s-%s" % m.groups() if m else "今日"
mt = re.search(r"市场状态：(.+)", head)
market = mt.group(1).strip() if mt else ""
st = re.search(r"共分析\s*\*\*(\d+)\*\*\s*只股票\s*\|\s*🟢买入:(\d+)\s*🟡观望:(\d+)\s*🔴卖出:(\d+)", head)
counts = st.groups() if st else ("?", "?", "?", "?")
items = []
for line in head.splitlines():
    mm = re.search(r"\*\*(.+?)\*\*:\s*(.+?)\s*\|\s*评分\s*(\d+)\s*\|\s*(.+)", line)
    if mm:
        raw, verdict, score, trend = (x.strip() for x in mm.groups())
        nm = re.match(r"(.+)\(([A-Za-z0-9.\-]+)\)", raw)
        name, code = (nm.group(1).strip(), nm.group(2)) if nm else (raw, "")
        items.append((name, code, verdict, score, trend))
def esc(s): return html.escape(str(s))
rows = "".join(
    '<div class="row"><div class="nm">%s%s</div><div class="vd">%s<span class="sc">%s</span><span class="tr">%s</span></div></div>'
    % (esc(n), '<span class="code">%s</span>' % esc(c) if c else "", esc(v), esc(s), esc(t))
    for n, c, v, s, t in items)
doc = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>每日股票分析 · %s</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#12151c;color:#e6e9f0;font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:16px}
.wrap{max-width:680px;margin:0 auto}.hd{font-size:20px;font-weight:600;margin:0 0 4px}.sub{color:#8b93a1;font-size:14px;margin-bottom:18px}
.card{background:#1b2030;border:1px solid #2c3448;border-radius:12px;padding:16px;margin-bottom:14px}
.big{font-size:22px;font-weight:600;color:#8fb8f0}.lbl{color:#8b93a1;font-size:13px;margin-top:6px}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 0;border-bottom:1px solid #2c3448}
.row:last-child{border-bottom:0}.nm{font-size:15px}.code{color:#8b93a1;font-size:13px;margin-left:6px}
.vd{font-size:14px;white-space:nowrap}.sc{display:inline-block;margin-left:10px;color:#f0c674}.tr{display:inline-block;margin-left:10px;color:#8b93a1;font-size:13px}
.ft{color:#8b93a1;font-size:13px;line-height:1.7;margin-top:18px}
</style></head><body><div class="wrap">
<div class="hd">每日股票分析 · 摘要</div><div class="sub">%s%s</div>
<div class="card"><div class="big">共分析 %s 只</div><div class="lbl">买入 %s · 观望 %s · 卖出 %s</div></div>
<div class="card">%s</div>
<div class="ft">本页只公开当天摘要，不含买卖点位、操作建议、持仓成本与个股明细。<br>工作日 18:00（北京时间）更新；此处显示的是最近一次分析。<br>内容由 AI 生成，仅供研究参考，不构成投资建议。</div>
</div></body></html>""" % (esc(date), esc(date), (" · " + esc(market)) if market else "", esc(counts[0]), esc(counts[1]), esc(counts[2]), esc(counts[3]), rows)
os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(doc)
print("built site/index.html", len(doc), "bytes, items", len(items), "from", path)
