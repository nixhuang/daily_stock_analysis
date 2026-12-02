import glob, os, re, html, datetime, json, urllib.request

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
# 2026-12-01 用户：抬头原来写「2026-12-01 · 美股 · 盘前」——那是「报告生成日 + 生成那一刻的美东时段」，
# 但这份早报评的是 11-30 收盘的数据（首页 AI报告 标签后的日期就是它）。两套日期摆在一起容易误读，
# 统一改成「收盘日 · 市场 · 盘后」，只保留一个口径；data-close 仍输出收盘日供看板读取。
mkt = (mt.group(1).split("·")[0].strip() if mt else "") or "美股"
head_label = (close or date) + " · " + mkt + " · 盘后"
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


# 2026-12-01 用户：个股标题跟首页一样，用「代码 + 备注名」，不再显示英文公司全名。
# 备注名以看板 holdings.json 为准（改名单自动同步），拉不到才用随脚本提交的快照兜底。
HOLDINGS_URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/holdings.json"
FALLBACK_NOTES = {"BRK-B": "伯克希尔","HII": "亨廷顿工业","APH": "安费诺","AVGO": "博通","CRSP": "基因编辑","GOOGL": "谷歌","LMT": "洛克希德马丁","UNH": "联合健康","UBER": "优步","DRAM": "存储芯片ETF","SPYM": "标普ETF","SCHD": "嘉信红利ETF","QQQM": "纳指ETF","XLI": "工业行业ETF","VRT": "维谛技术","AAPL": "苹果","ANT": "Anthropic","ZS": "云安全","COST": "好市多","TSM": "台积电","MA": "万事达","V": "支付","MSFT": "微软","SYK": "医疗机器人","NXPI": "恩智浦半导体","GEHC": "医疗影像","IBIT": "比特币ETF","XLK": "科技行业ETF","SOXX": "半导体ETF","SKHY": "海力士","MU": "美光科技","SNDK": "闪迪","STX": "希捷科技","NOW": "工作流软件","CRWD": "终端安全","FTNT": "防火墙","ANET": "数据中心网络","INTC": "英特尔","AMAT": "应用材料","LITE": "光模块","MRVL": "迈威尔科技","CRDO": "高速互连","PANW": "网络安全","TER": "泰瑞达","PLTR": "数据分析","LRCX": "拉姆研究","NVDA": "英伟达","SPCX": "商业航天","GLW": "康宁","DELL": "戴尔","ASML": "阿斯麦","NTNX": "混合云","XLV": "医疗保健ETF","ABBV": "艾伯维","TMO": "赛默飞世尔科技","ISRG": "直觉外科","LLY": "礼来","JNJ": "强生","MRNA": "疫苗","MRK": "默沙东","XLF": "金融行业ETF","CB": "安达保险","AXP": "美国运通","BX": "黑石","SPGI": "标普全球","GS": "高盛","CRCL": "稳定币","JPM": "摩根大通","XLE": "能源行业ETF","XOM": "埃克森美孚","AXON": "执法科技","HEI": "航空零部件","CAT": "卡特彼勒","NOC": "诺斯罗普格鲁曼","RTX": "航空防务","DD": "杜邦","XLB": "原材料ETF","LIN": "林德-工业气体","XLU": "公用事业ETF","CEG": "核电","NEE": "新纪元能源","XLP": "必需消费ETF","WMT": "沃尔玛","PG": "宝洁","KO": "可口可乐","XLC": "通信服务ETF","TTWO": "游戏","META": "社交广告","NFLX": "奈飞","XLY": "可选消费ETF","PDD": "拼多多","BKNG": "在线旅游","AMZN": "亚马逊","MCD": "麦当劳","TSLA": "特斯拉","XLRE": "房地产ETF"}

def note_key(code):
    return re.sub(r"[^A-Z0-9]+", "-", str(code).upper()).strip("-")

def load_notes():
    out = dict(FALLBACK_NOTES)
    try:
        req = urllib.request.Request(HOLDINGS_URL, headers={"User-Agent": "daily-report-page"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            cfg = json.load(resp)
        for group in cfg.values():
            if not isinstance(group, dict):
                continue
            for code, rec in group.items():
                if isinstance(rec, dict) and rec.get("note"):
                    out[note_key(code)] = str(rec["note"])
    except Exception:
        pass
    return out

NOTES = load_notes()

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
            if len(hdr) >= 7:
                # 2026-12-01 用户：当日行情 10 个数据栏分两排，页面不许横向滚动。
                # 宽表改成 5 列网格（10 项正好两排，8 项 5+3），每格「标签 + 值」上下排。
                cells = []
                for row in body:
                    for h, c in zip(hdr, row):
                        cells.append('<div class="kv"><b>%s</b><span>%s</span></div>' % (inline(h), inline(c)))
                out.append('<div class="kvs">' + "".join(cells) + "</div>")
                continue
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

# 2026-12-02 用户：精简层也要带原文的图标提示。一张表统一管「行标签 -> 原文图标」，
# 既用来显示图标，也用来定位原文里那一小节；以后加/换图标只改这里。
# 🎯 决策（原文大标题「🎯 决策仪表盘」）｜🚨 风险警报｜✨ 利好催化。
# 没配图标的行留空槽，左列仍然对齐。
BRIEF_ICONS = {"决策": "🎯", "操作": "📍", "风险": "🚨", "利好": "✨"}

def section_items(md, label):
    """取「**🚨 风险警报**:」这类小标题下面那一整段列表项。
    原文有两种写法：带「风险点1：/利好1：」前缀，以及不带前缀的纯句子；
    两种都吃进来、统一去掉前缀，避免有的股票精简层整行消失。"""
    icon = BRIEF_ICONS[label]
    lines = md.splitlines()
    start = None
    for i, l in enumerate(lines):
        if icon in l and l.strip().startswith("**"):
            start = i + 1
            break
    if start is None:
        return []
    out = []
    for l in lines[start:]:
        t = l.strip()
        if not t:
            continue                     # 段内空行跳过，靠下一个非列表行判结束
        if not re.match(r"^[-*] ", t):
            break                        # 碰到下一个小标题/正文，本段结束
        body = re.sub(r"^(?:风险点|利好|风险|催化)\s*\d*\s*[：:]\s*", "", t[2:]).strip()
        if body:
            out.append(body)
    return out

def brief(md):
    def row(label, value):
        if not value:
            return ""
        icon = '<i class="bi" aria-hidden="true">%s</i>' % esc(BRIEF_ICONS.get(label, ""))
        return ('<div class="bl"><span class="bk">%s%s</span><span class="bv">%s</span></div>'
                % (icon, esc(label), esc(value)))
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
        out.append(row("操作", "　".join(pv)))
    pos = one(md, r"\*\*💰 仓位建议\*\*:\s*(.+)")
    pm = re.search(r"[\d\-]+\s*成", pos)
    if pm:
        out.append(row("仓位", pm.group(0)))
    risks = section_items(md, "风险")
    if risks:
        out.append(row("风险", "；".join(risks)))
    goods = section_items(md, "利好")
    if goods:
        out.append(row("利好", "；".join(goods)))
    # 2026-12-02 用户纠正：问「这两段是什么意思」，不是让删。原样恢复两段，
    # 分别是检查清单的通过/不通过/待核计数，以及行情降级/筹码不可用等数据状态标记。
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
    ckey = anchor(code)
    note = NOTES.get(ckey, "")
    note_html = '<span class="nn">%s</span>' % esc(note) if note else ""
    rows.append(
        '<details class="stock" id="stock-%s"><summary><span class="nm"><span class="cd">%s</span>%s</span>'
        '<span class="vd">%s<span class="sc">%s</span><span class="chev">⌄</span></span></summary>'
        '<div class="body">%s%s</div></details>'
        % (esc(ckey), esc(ckey), note_html, esc(verdict), esc(score), brief(body), more))

DOC = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><title>每日股票分析 · __HEAD__</title>
<style>
*{box-sizing:border-box}
html,body{max-width:100%;overflow-x:hidden}   /* 2026-12-01 用户：页面不许横向滚动 */
body{margin:0;background:#12151c;color:#e6e9f0;font:16px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:16px}
.wrap{max-width:720px;margin:0 auto}
.topline{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 10px;margin:0 0 10px}
.hd{font-size:20px;font-weight:600;margin:0}.dt{color:#8b93a1;font-size:14px}
.counts{display:flex;align-items:baseline;flex-wrap:wrap;gap:2px 8px;background:#1b2030;border:1px solid #3a4662;border-radius:10px;padding:9px 14px;margin:0 0 12px;font-size:16px;color:#cfd6e6}
.counts b{font-size:19px;font-weight:600;color:#bfd5ff;margin:0 2px}.counts .sp{color:#4c566b}
details.stock{background:#1b2030;border:1px solid #2c3448;border-radius:10px;margin-bottom:9px;overflow:hidden}
/* 横条框高度锁死 50px（＝原 12px×2 内距 + 15px×1.65 行高）；字号加大靠固定 height + 居中，不撑高。 */
details.stock summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;height:50px;box-sizing:border-box;padding:0 14px}
details.stock summary::-webkit-details-marker{display:none}
/* 参考首页手机档：代码 17px 加粗、备注名 14.5px 常规；右侧结论/分数 17px。 */
.nm{display:flex;align-items:baseline;gap:7px;min-width:0;font-size:17px;font-weight:600;line-height:1.2}
.nm .cd{white-space:nowrap}
.nm .nn{font-size:14.5px;font-weight:400;color:#aeb6c6;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vd{font-size:17px;white-space:nowrap;color:#f0c674;line-height:1.2}.sc{color:#bfd5ff;margin-left:9px}
.chev{display:inline-block;margin-left:9px;color:#8b93a1;transition:transform .18s}
details[open] .chev{transform:rotate(180deg)}
details[open] summary{border-bottom:1px solid #2c3448}
.body{padding:6px 14px 14px}
/* 个股报告文字加大、行距紧凑：正文 15.5px / 1.35，原 13.5px / 1.55。 */
.brief{font-size:15.5px;line-height:1.35}
.bl{display:flex;gap:8px;align-items:baseline;margin:2px 0}
/* 2026-12-02 精简层图标：左列统一 50px（图标槽 16 + 间距 3 + 两字标签 27），
   没配图标的行也留同一个空槽，八行标签与右侧文字仍逐行对齐。 */
.bk{flex:0 0 50px;color:#8b93a1;font-size:13.5px;white-space:nowrap}
.bi{display:inline-block;width:19px;font-style:normal;font-size:14px;line-height:1}
.bv{flex:1;min-width:0;word-break:break-word}
.more{margin-top:10px;padding-top:8px;border-top:1px solid #2c3448}
.more summary{list-style:none;cursor:pointer;color:#8b93a1;font-size:14px}
.more summary::-webkit-details-marker{display:none}
.more[open] summary{color:#8fb8f0;margin-bottom:6px}
.full h4{font-size:16px;color:#8fb8f0;margin:14px 0 6px;padding-top:8px;border-top:1px solid #2c3448}
.full h4:first-child{border-top:0;margin-top:8px;padding-top:0}
.full p{margin:4px 0;font-size:15.5px;line-height:1.4}.full b{color:#fff;font-weight:600}
.full ul{margin:4px 0;padding-left:20px}.full li{font-size:15.5px;margin:2px 0;line-height:1.4}
.full blockquote{margin:6px 0;padding:7px 10px;background:#232a3c;border-left:3px solid #6686c6;border-radius:0 6px 6px 0;font-size:15.5px;line-height:1.4;color:#cfd6e6}
/* 宽表（当日行情 10 栏、财报 8 栏）拆成 5 列 × 2 排键值网格，不再靠横向滚动。 */
.kvs{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin:8px 0}
.kv{background:#232a3c;border:1px solid #33405a;border-radius:6px;padding:5px 6px;min-width:0}
.kv b{display:block;color:#8b93a1;font-size:12.5px;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kv span{display:block;font-size:14.5px;color:#e6e9f0;line-height:1.3;word-break:break-word}
.tw{margin:8px 0}.full table{border-collapse:collapse;width:100%;min-width:0;table-layout:fixed;font-size:14px}
.full th,.full td{border:1px solid #33405a;padding:5px 7px;text-align:left;vertical-align:top;word-break:break-word;overflow-wrap:anywhere}
.full th{background:#232a3c;color:#bfd5ff;font-weight:500}
.ft{color:#8b93a1;font-size:13px;line-height:1.6;margin:16px 2px 30px;border-top:1px solid #2c3448;padding-top:12px}
</style></head><body><div class="wrap">
<div class="topline"><div class="hd">每日股票分析</div><div class="dt" data-close="__CLOSE__">__HEAD__</div></div>
<div class="counts">共 <b>__N__</b> 只<span class="sp">·</span>买入 <b>__BUY__</b><span class="sp">·</span>观望 <b>__WATCH__</b><span class="sp">·</span>卖出 <b>__SELL__</b></div>
__ROWS__
<div class="ft">本页展示每只股票的完整 AI 分析，不含持仓成本、股数与账户信息。<br>首页数据更新后自动开始生成（通常北京时间上午），约一小时内更新；此处显示最近一次分析。<br>内容由 AI 生成，仅供研究参考，不构成投资建议。</div>
</div><script>function closeothers(d){document.querySelectorAll('details.stock').forEach(function(x){if(x!==d)x.open=false})}document.querySelectorAll('details.stock > summary').forEach(function(s){s.addEventListener('click',function(e){e.preventDefault();var d=s.parentNode,y=d.getBoundingClientRect().top;if(!d.open)closeothers(d);d.open=!d.open;window.scrollBy(0,d.getBoundingClientRect().top-y)})});(function(){var h=decodeURIComponent(location.hash.replace(/^#/,''));if(!h)return;var n=function(x){return x.toUpperCase().replace(/[^A-Z0-9]+/g,'-')};var w=n(h.replace(/^stock-/,''));document.querySelectorAll('details.stock').forEach(function(d){if(n(d.id.replace(/^stock-/,''))===w){closeothers(d);d.open=true;d.scrollIntoView({block:'start'})}})})();</script></body></html>"""

doc = (DOC.replace("__HEAD__", esc(head_label))
          .replace("__CLOSE__", esc(close))
          .replace("__N__", esc(str(counts[0]))).replace("__BUY__", esc(str(counts[1])))
          .replace("__WATCH__", esc(str(counts[2]))).replace("__SELL__", esc(str(counts[3])))
          .replace("__ROWS__", "\n".join(rows)))
os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(doc)
print("built", len(doc), "bytes | stocks", len(rows), "| points", SHOW_POINTS, "| from", path)
