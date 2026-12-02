import glob, os, re, html, datetime

files = glob.glob("artifacts/**/report_*.md", recursive=True)
if not files:
    raise SystemExit("no report markdown found")
path = max(files, key=os.path.basename)
text = open(path, encoding="utf-8").read()
head = re.split(r"\n-{3,}\n", text, 1)[0]
m = re.search(r"(20\d{2})(\d{2})(\d{2})", os.path.basename(path))
date = "%s-%s-%s" % (m.group(1), m.group(2), m.group(3)) if m else "今日"
# 2026-12-01：看板「AI报告」旁要标出这份早报评的是哪天收盘的行情。
# 北京早上跑 = 美东前一天盘后，所以收盘日是报告日减一天；撞上周末回退到最近周五。
# 只按周末回退，美国节假日不做历法判断（数据源本身也可能滞后，宁可显示最近交易日）。
close = ""
if m:
    us = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) - datetime.timedelta(days=1)
    while us.weekday() >= 5:
        us -= datetime.timedelta(days=1)
    close = us.strftime("%m-%d")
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

SEP = re.compile(r"^\|[\s:|-]+\|\s*$")

def table_rows(md, key):
    lines = md.splitlines()
    for i, l in enumerate(lines):
        s = l.strip()
        if not (s.startswith("|") and key in s and not SEP.match(s)):
            continue
        hdr = [c.strip() for c in s.strip("|").split("|")]
        j = i + 1
        if j < len(lines) and SEP.match(lines[j].strip()):
            j += 1
        out = []
        while j < len(lines) and lines[j].strip().startswith("|"):
            vals = [c.strip() for c in lines[j].strip().strip("|").split("|")]
            out.append(dict(zip(hdr, vals)))
            j += 1
        return out
    return []

def first_num(s):
    mm = re.search(r"\d+(?:\.\d+)?", s or "")
    return mm.group(0) if mm else ""

def one(md, pat, default=""):
    mm = re.search(pat, md, re.M)
    return mm.group(1).strip() if mm else default

def brief(md):
    def row(label, value):
        return '<div class="bl"><span class="bk">%s</span><span class="bv">%s</span></div>' % (esc(label), esc(value)) if value else ""
    out = []
    decision = one(md, r"(?m)^>\s*\*\*一句话决策\*\*:\s*(.+)$")
    if decision:
        out.append(row("决策", re.sub(r"\*\*", "", decision)))
    quote = table_rows(md, "涨跌幅")
    q = quote[0] if quote else {}
    src = (table_rows(md, "行情来源") or [{}])[0]
    vol = one(md, r"\*\*成交量\*\*:\s*量比\s*([^\s|]+)") or src.get("量比", "")
    turn = one(md, r"\*\*成交量\*\*:.*?换手率\s+([^\s|]+)") or src.get("换手率", "")
    quote_bits = [x for x in ("收 " + q.get("收盘", ""), q.get("涨跌幅", ""),
                              "量比 " + vol, "换手 " + turn,
                              src.get("行情来源", "")) if x.strip() not in ("", "收", "量比", "换手")]
    if quote_bits:
        out.append(row("行情", "　".join(quote_bits)))
    prices = {}
    for r in table_rows(md, "操作点位"):
        label = r.get("操作点位", "")
        for key, short in (("理想买入点", "买"), ("次优买入点", "次"), ("止损位", "止损"), ("目标位", "目标")):
            if key in label:
                prices[short] = first_num(r.get("当前价", ""))
    pv = ["%s %s" % (k, prices[k]) for k in ("买", "次", "止损", "目标") if prices.get(k)]
    if pv:
        out.append(row("价位", "　".join(pv)))
    pos = one(md, r"\*\*💰 仓位建议\*\*:\s*(.+)")
    pm = re.search(r"[\d\-]+\s*成", pos)
    if pm:
        out.append(row("仓位", pm.group(0)))
    risks = [x.strip() for x in re.findall(r"(?m)^-\s*风险点\d+[：:]\s*(.+)$", md)]
    if risks:
        out.append(row("风险", "；".join(risks)))
    goods = [x.strip() for x in re.findall(r"(?m)^-\s*利好\d+[：:]\s*(.+)$", md)]
    if goods:
        out.append(row("利好", "；".join(goods)))
    ok = len(re.findall(r"(?m)^-\s*✅\s*检查项", md))
    no = len(re.findall(r"(?m)^-\s*❌\s*检查项", md))
    warn = len(re.findall(r"(?m)^-\s*⚠", md))
    checks = []
    if ok: checks.append("过 %d" % ok)
    if no: checks.append("不过 %d" % no)
    if warn: checks.append("待核 %d" % warn)
    if checks:
        out.append(row("清单", " · ".join(checks)))
    conf = one(md, r"综合评估置信度为([^。\s]+)")
    flags = []
    if "降级" in md: flags.append("行情降级")
    if "筹码分布数据不可用" in md or "筹码分布未启用" in md: flags.append("筹码不可用")
    if "新闻舆情上下文缺失" in md or "无法判断近期新闻" in md: flags.append("新闻缺失")
    if conf: flags.append("置信度" + conf)
    if flags:
        out.append(row("数据", " · ".join(flags)))
    return '<div class="brief">' + "".join(out) + "</div>" if out else ""

def anchor(code):
    return re.sub(r"[^A-Z0-9]+", "-", code.upper()).strip("-")

rows = []
for idx, h in enumerate(heads):
    code = h.group(2)
    name = h.group(1).lstrip("🟢🟡🔴⚪ ").strip()
    end = heads[idx+1].start() if idx+1 < len(heads) else len(text)
    body = text[h.end():end]
    if not SHOW_POINTS:
        body = re.sub(r"(?ms)^### [^\n]*作战计划.*?(?=^### |\Z)", "", body)
    verdict, score, trend = summary_map.get(code, ("", "", ""))
    more = ('<details class="more"><summary>更多 · 完整原文</summary><div class="full">%s</div></details>'
            % render(body))
    rows.append(
        '<details class="stock" id="stock-%s"><summary><span class="nm">%s<span class="code">%s</span></span>'
        '<span class="vd">%s<span class="sc">%s</span><span class="chev">⌄</span></span></summary>'
        '<div class="body">%s%s</div></details>'
        % (esc(anchor(code)), esc(name), esc(code), esc(verdict), esc(score), brief(body), more))

DOC = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><title>每日股票分析 · __DATE__</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#12151c;color:#e6e9f0;font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:16px}
.wrap{max-width:720px;margin:0 auto}
.topline{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 10px;margin:0 0 10px}
.hd{font-size:20px;font-weight:600;margin:0}.dt{color:#8b93a1;font-size:13.5px}
.counts{display:flex;align-items:baseline;flex-wrap:wrap;gap:2px 8px;background:#1b2030;border:1px solid #3a4662;border-radius:10px;padding:9px 14px;margin:0 0 12px;font-size:16px;color:#cfd6e6}
.counts b{font-size:19px;font-weight:600;color:#bfd5ff;margin:0 2px}.counts .sp{color:#4c566b}
details.stock{background:#1b2030;border:1px solid #2c3448;border-radius:10px;margin-bottom:9px;overflow:hidden}
details.stock summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 14px}
details.stock summary::-webkit-details-marker{display:none}
.nm{font-size:15px;font-weight:500}.code{color:#8b93a1;font-size:13px;font-weight:400;margin-left:7px}
.vd{font-size:14px;white-space:nowrap;color:#f0c674}.sc{color:#bfd5ff;margin-left:9px}
.chev{display:inline-block;margin-left:9px;color:#8b93a1;transition:transform .18s}
details[open] .chev{transform:rotate(180deg)}
details[open] summary{border-bottom:1px solid #2c3448}
.body{padding:6px 14px 14px}
.brief{font-size:13.5px;line-height:1.55}
.bl{display:flex;gap:8px;align-items:baseline;margin:3px 0}
.bk{flex:0 0 32px;color:#8b93a1;font-size:12.5px}
.bv{flex:1;min-width:0;word-break:break-word}
.more{margin-top:10px;padding-top:8px;border-top:1px solid #2c3448}
.more summary{list-style:none;cursor:pointer;color:#8b93a1;font-size:13px}
.more summary::-webkit-details-marker{display:none}
.more[open] summary{color:#8fb8f0;margin-bottom:6px}
.full h4{font-size:15px;color:#8fb8f0;margin:16px 0 7px;padding-top:9px;border-top:1px solid #2c3448}
.full h4:first-child{border-top:0;margin-top:8px;padding-top:0}
.full p{margin:6px 0;font-size:14px}.full b{color:#fff;font-weight:600}
.full ul{margin:6px 0;padding-left:20px}.full li{font-size:14px;margin:3px 0}
.full blockquote{margin:8px 0;padding:8px 10px;background:#232a3c;border-left:3px solid #6686c6;border-radius:0 6px 6px 0;font-size:14px;color:#cfd6e6}
.tw{overflow-x:auto;margin:8px 0}.full table{border-collapse:collapse;width:100%;min-width:470px;font-size:13px}
.full th,.full td{border:1px solid #33405a;padding:5px 8px;text-align:left;vertical-align:top}
.full th{background:#232a3c;color:#bfd5ff;font-weight:500;white-space:nowrap}
.ft{color:#8b93a1;font-size:13px;line-height:1.7;margin:16px 2px 30px;border-top:1px solid #2c3448;padding-top:12px}
</style></head><body><div class="wrap">
<div class="topline"><div class="hd">每日股票分析</div><div class="dt" data-close="__CLOSE__">__DATE____MARKET__</div></div>
<div class="counts">共 <b>__N__</b> 只<span class="sp">·</span>买入 <b>__BUY__</b><span class="sp">·</span>观望 <b>__WATCH__</b><span class="sp">·</span>卖出 <b>__SELL__</b></div>
__ROWS__
<div class="ft">本页展示每只股票的完整 AI 分析，不含持仓成本、股数与账户信息。<br>首页数据更新后自动开始生成（通常北京时间上午），约一小时内更新；此处显示最近一次分析。<br>内容由 AI 生成，仅供研究参考，不构成投资建议。</div>
</div><script>function closeothers(d){document.querySelectorAll('details.stock').forEach(function(x){if(x!==d)x.open=false})}document.querySelectorAll('details.stock > summary').forEach(function(s){s.addEventListener('click',function(e){e.preventDefault();var d=s.parentNode,y=d.getBoundingClientRect().top;if(!d.open)closeothers(d);d.open=!d.open;window.scrollBy(0,d.getBoundingClientRect().top-y)})});(function(){var h=decodeURIComponent(location.hash.replace(/^#/,''));if(!h)return;var n=function(x){return x.toUpperCase().replace(/[^A-Z0-9]+/g,'-')};var w=n(h.replace(/^stock-/,''));document.querySelectorAll('details.stock').forEach(function(d){if(n(d.id.replace(/^stock-/,''))===w){closeothers(d);d.open=true;d.scrollIntoView({block:'start'})}})})();</script></body></html>"""

doc = (DOC.replace("__DATE__", esc(date))
          .replace("__CLOSE__", esc(close))
          .replace("__MARKET__", (" · " + esc(market)) if market else "")
          .replace("__N__", esc(str(counts[0]))).replace("__BUY__", esc(str(counts[1])))
          .replace("__WATCH__", esc(str(counts[2]))).replace("__SELL__", esc(str(counts[3])))
          .replace("__ROWS__", "\n".join(rows)))
os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(doc)
print("built", len(doc), "bytes | stocks", len(rows), "| points", SHOW_POINTS, "| from", path)
