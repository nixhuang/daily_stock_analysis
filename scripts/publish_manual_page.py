# -*- coding: utf-8 -*-
"""手动报告页：恒 6 份，新报告顶掉最旧的；同一只股票的新报告覆盖旧的那份并按最新排。

2026-12-04 定稿：
  - 报告页只留最近 6 份，首页不再提示「满了」；
  - 同一只再出一次 → 覆盖旧的那份，并排到最新位置；
  - 出完在页面上留 data-manual-run / data-manual-state，首页刷新时据此显示
    「报告已出 / 报告失败」；还在出时页面上是上一次的记号，首页继续「报告在出」；
  - Gemini 给不出报告、超额限流、页面生成失败 → 只把记号标成 failed，
    保留原来 6 份报告，不拿占位文字冒充新报告；
  - 网络一时读不到页面不算失败（首页自己会保持在出）。
"""
import datetime
import glob
import html
import json
import os
import re
import urllib.request

MAX_CARDS = 6
OUT_HTML = "site/index.html"
OUT_LIB = "site/reports.json"
TRIGGER_FILE = "triggers/manual-report.json"
REPORTS_URL = "https://raw.githubusercontent.com/nixhuang/daily_stock_analysis/gh-pages/reports.json"
INDEX_URL = "https://raw.githubusercontent.com/nixhuang/daily_stock_analysis/gh-pages/index.html"

DOC = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><title>AI 报告 · 最近 6 只</title>
<style>
*{box-sizing:border-box}
html,body{max-width:100%;overflow-x:hidden}
body{margin:0;background:#12151c;color:#e6e9f0;font:16px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:16px}
.wrap{max-width:720px;margin:0 auto}
.topline{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 10px;margin:0 0 10px}
.hd{font-size:20px;font-weight:600;margin:0}
details.stock{background:#1b2030;border:1px solid #2c3448;border-radius:10px;margin-bottom:9px;overflow:hidden}
details.stock summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;height:50px;box-sizing:border-box;padding:0 14px}
details.stock summary::-webkit-details-marker{display:none}
.nm{display:flex;align-items:baseline;gap:7px;min-width:0;font-size:17px;font-weight:600;line-height:1.2}
.nm .cd{white-space:nowrap}
.nm .nn{font-size:14.5px;font-weight:400;color:#aeb6c6;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 出报告时间单行放在代码／备注名与评价之间，和中文备注名同号同重，不用小字、不上下两排；日期与时间再拉开一点。 */
.rt{display:inline-flex;align-items:baseline;gap:9px;font-size:14.5px;font-weight:400;color:#aeb6c6;line-height:1.2;white-space:nowrap}
.vd{font-size:17px;white-space:nowrap;color:#f0c674;line-height:1.2}
/* 评价词分色：买入绿、卖出红，沿用首页涨跌色 #3fb950 / #f85149；观望/见正文仍黄。 */
.vd.buy{color:#3fb950}.vd.sell{color:#f85149}
.chev{display:inline-block;margin-left:9px;color:#8b93a1;transition:transform .18s}
details[open] .chev{transform:rotate(180deg)}
details[open] summary{border-bottom:1px solid #2c3448}
.body{padding:6px 14px 14px}
.full h4{font-size:16px;color:#8fb8f0;margin:14px 0 6px;padding-top:8px;border-top:1px solid #2c3448}
.full h4:first-child{border-top:0;margin-top:8px;padding-top:0}
.full p{margin:4px 0;font-size:15.5px;line-height:1.4}.full b{color:#fff;font-weight:600}
.full ul{margin:4px 0;padding-left:20px}.full li{font-size:15.5px;margin:2px 0;line-height:1.4}
.full blockquote{margin:6px 0;padding:7px 10px;background:#232a3c;border-left:3px solid #6686c6;border-radius:0 6px 6px 0;font-size:15.5px;line-height:1.4;color:#cfd6e6}
.tw{margin:8px 0}.full table{border-collapse:collapse;width:100%;min-width:0;table-layout:fixed;font-size:14px}
.full th,.full td{border:1px solid #33405a;padding:5px 7px;text-align:left;vertical-align:top;word-break:break-word;overflow-wrap:anywhere}
.full th{background:#232a3c;color:#bfd5ff;font-weight:500}
.ft{color:#8b93a1;font-size:13px;line-height:1.6;margin:16px 2px 30px;border-top:1px solid #2c3448;padding-top:12px}
.kvs{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin:8px 0}
.kv{background:#232a3c;border:1px solid #33405a;border-radius:6px;padding:5px 6px;min-width:0}
.kv b{display:block;color:#8b93a1;font-size:12.5px;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kv span{display:block;font-size:14.5px;color:#e6e9f0;line-height:1.3;word-break:break-word}
.src{font-size:12.5px;color:#8b93a1;margin-top:8px;word-break:break-all}.src a{color:#8fb8f0}
</style></head><body data-manual-run="__RUN__" data-manual-state="__STATE__"><div class="wrap">
<div class="topline"><div class="hd">AI 报告</div></div>
__ROWS__
<div class="ft">这里只留最近 6 份手动出的报告；同一只股票再出一次会覆盖旧的那份。<br>内容由 AI 生成，仅供研究参考，不构成投资建议。</div>
</div><script>function closeothers(d){document.querySelectorAll('details.stock').forEach(function(x){if(x!==d)x.open=false})}document.querySelectorAll('details.stock > summary').forEach(function(s){s.addEventListener('click',function(e){e.preventDefault();var d=s.parentNode,y=d.getBoundingClientRect().top;if(!d.open)closeothers(d);d.open=!d.open;window.scrollBy(0,d.getBoundingClientRect().top-y)})});(function(){var h=decodeURIComponent(location.hash.replace(/^#/,''));if(!h)return;var n=function(x){return x.toUpperCase().replace(/[^A-Z0-9]+/g,'-')};var w=n(h.replace(/^stock-/,''));document.querySelectorAll('details.stock').forEach(function(d){if(n(d.id.replace(/^stock-/,''))===w){closeothers(d);d.open=true;d.scrollIntoView({block:'start'})}})})();</script></body></html>"""

SEP = re.compile(r"^\|[\s:|-]+\|\s*$")


def esc(s):
    return html.escape(str(s))


def inline(s):
    s = esc(s)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


def render(md):
    """通用 Markdown（标题/列表/引用/表格/段落），不解析旧版的评分与操作点位表。"""
    out, lines, i, in_ul = [], str(md or "").splitlines(), 0, False

    def close_ul():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    while i < len(lines):
        raw = lines[i].strip()
        if not raw or re.match(r"^-{3,}$", raw):
            close_ul()
            i += 1
            continue
        if raw.startswith("|") and i + 1 < len(lines) and SEP.match(lines[i + 1].strip()):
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
            close_ul()
            out.append("<h4>%s</h4>" % inline(raw[4:]))
            i += 1
            continue
        if raw.startswith("## ") or raw.startswith("# "):
            close_ul()
            i += 1
            continue
        if raw.startswith("> "):
            close_ul()
            out.append("<blockquote>%s</blockquote>" % inline(raw[2:]))
            i += 1
            continue
        if re.match(r"^[-*] ", raw):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>%s</li>" % inline(raw[2:]))
            i += 1
            continue
        close_ul()
        out.append("<p>%s</p>" % inline(raw))
        i += 1
    close_ul()
    return "\n".join(out)


def anchor(code):
    return re.sub(r"[^A-Z0-9]+", "-", str(code).upper()).strip("-")


def read_url(url, timeout=12):
    if os.environ.get("MANUAL_OFFLINE") == "1":
        return ""
    try:
        req = urllib.request.Request(url + ("&" if "?" in url else "?") + "t=1",
                                     headers={"User-Agent": "manual-report-page", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception:
        return ""


def read_local(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def load_lib():
    src = os.environ.get("MANUAL_REPORTS_FILE")
    raw = read_local(src) if src else (read_local(OUT_LIB) if os.environ.get("MANUAL_OFFLINE") == "1" else read_url(REPORTS_URL))
    if not raw:
        raw = read_local(OUT_LIB)
    if not raw:
        return []
    try:
        obj = json.loads(raw)
        items = obj.get("stocks") if isinstance(obj, dict) else obj
        return [x for x in (items or []) if isinstance(x, dict) and x.get("code")]
    except Exception:
        return []


def load_index():
    src = os.environ.get("MANUAL_INDEX_FILE")
    if src:
        return read_local(src)
    if os.environ.get("MANUAL_OFFLINE") == "1":
        return read_local(OUT_HTML)
    return read_url(INDEX_URL) or read_local(OUT_HTML)


def newest_artifact():
    files = glob.glob("artifacts/**/manual-report*.json", recursive=True)
    return max(files, key=os.path.getmtime) if files else ""


def trigger_run_id():
    try:
        with open(TRIGGER_FILE, encoding="utf-8") as f:
            return str(json.load(f).get("run_id") or "")
    except Exception:
        return os.environ.get("MANUAL_RUN_ID", "")


def report_time(ts):
    """每只报告的出报告时间：UTC ISO → 北京时间，不带秒；同年省年份，与首页数据时间同口径。"""
    bj = datetime.timezone(datetime.timedelta(hours=8))
    try:
        t = datetime.datetime.fromisoformat(str(ts))
        if t.tzinfo is None:
            t = t.replace(tzinfo=datetime.timezone.utc)
        local = t.astimezone(bj)
    except (ValueError, TypeError):
        return ""
    fmt = "%m-%d %H:%M" if local.year == datetime.datetime.now(bj).year else "%Y-%m-%d %H:%M"
    return local.strftime(fmt)


def ts_key(ts):
    """报告排序键：统一换成 UTC 时间，从新到旧；缺／坏时间排最后。"""
    try:
        t = datetime.datetime.fromisoformat(str(ts))
        if t.tzinfo is None:
            t = t.replace(tzinfo=datetime.timezone.utc)
        return t.astimezone(datetime.timezone.utc).timestamp()
    except (ValueError, TypeError, OverflowError, OSError):
        return float("-inf")


def order_newest_first(stocks):
    return sorted(stocks, key=lambda x: ts_key(x.get("ts")), reverse=True)


def card(s):
    key = anchor(s["code"])
    note = s.get("note") or ""
    note_html = '<span class="nn">%s</span>' % esc(note) if note else ""
    stamp = report_time(s.get("ts"))
    day, _, clock = stamp.rpartition(" ")
    rt_html = ('<span class="rt"><span class="rd">%s</span><span class="rtm">%s</span></span>'
               % (esc(day), esc(clock))) if stamp else ""
    sources = s.get("sources") or []
    src_html = ""
    if sources:
        links = " · ".join('<a href="%s" target="_blank" rel="noopener">%s</a>' %
                           (esc(x.get("uri", "")), esc(x.get("title") or x.get("uri", "")))
                           for x in sources if x.get("uri"))
        if links:
            src_html = '<div class="src">出处：%s</div>' % links
    conclusion = s.get("conclusion") or "见正文"
    return ('<details class="stock" id="stock-%s"><summary><span class="nm"><span class="cd">%s</span>%s</span>'
            '%s<span class="vd%s">%s<span class="chev">⌄</span></span></summary>'
            '<div class="body full">%s%s</div></details>'
            % (esc(key), esc(key), note_html, rt_html, verdict_tone(conclusion), esc(conclusion),
               render(s.get("body")), src_html))


BUY_WORDS = ("买", "加", "买入")
SELL_WORDS = ("减", "卖出")


def verdict_tone(conclusion):
    """评价词分色：买入绿、卖出红；观望与「见正文」保持原有黄字。"""
    if conclusion in BUY_WORDS:
        return " buy"
    if conclusion in SELL_WORDS:
        return " sell"
    return ""


def build(stocks, run_id, state):
    # 页面本身就是从新到旧，不管传进来的顺序怎样（列表 / 覆盖 / DEMO 都走这一条）。
    stocks = order_newest_first(stocks)
    return (DOC.replace("__RUN__", esc(run_id)).replace("__STATE__", esc(state))
               .replace("__ROWS__", "\n".join(card(s) for s in stocks)))


def mark_failed(old, run_id):
    """失败时保留原来 6 份报告，只把记号换成本次的 failed。"""
    def inject(attrs):
        attrs = re.sub(r'\s*data-manual-(?:run|state)="[^"]*"', "", attrs)
        return attrs + ' data-manual-run="%s" data-manual-state="failed"' % esc(run_id)

    if old and "<body" in old:
        return re.sub(r"<body([^>]*)>", lambda m: "<body" + inject(m.group(1)) + ">", old, count=1)
    return build([], run_id, "failed")


def write(html_text, lib=None):
    os.makedirs("site", exist_ok=True)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html_text)
    if lib is not None:
        with open(OUT_LIB, "w", encoding="utf-8") as f:
            json.dump({"updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                       "stocks": lib}, f, ensure_ascii=False, indent=1)


def main():
    art = newest_artifact()
    failed_only = os.environ.get("MANUAL_STATE") == "failed"
    data = {}
    if art:
        try:
            with open(art, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    state = data.get("state") or ("failed" if failed_only else "ok")
    run_id = str(data.get("run_id") or trigger_run_id() or "")
    lib = load_lib()

    if state != "ok":
        # 出报告失败：旧报告一字不动，只留失败记号供首页刷新时显示红字。
        write(mark_failed(load_index(), run_id), None)
        print("manual page: failed marker for run %s (old %d cards kept)" % (run_id, len(lib)))
        return

    fresh = [s for s in (data.get("stocks") or []) if isinstance(s, dict) and s.get("code")]
    if not fresh:
        write(mark_failed(load_index(), run_id), None)
        print("manual page: empty answer -> failed marker")
        return
    by_code = {str(s["code"]).upper(): s for s in lib}
    for s in fresh:
        by_code[str(s["code"]).upper()] = s
    ordered = order_newest_first(by_code.values())[:MAX_CARDS]
    write(build(ordered, run_id, "ok"), ordered)
    print("manual page: %d cards (new %d, capped %d) run %s" % (len(ordered), len(fresh), MAX_CARDS, run_id))


if __name__ == "__main__":
    main()
