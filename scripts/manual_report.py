# -*- coding: utf-8 -*-
"""手动出报告（2026-12-04 定稿）：一次最多 3 只，只走 Gemini，模型自己上网查资料。

链路：首页点「出报告」→ 写 triggers/manual-report.json → 本脚本被云端工作流叫醒
→ 每只按定稿指令问一次 Gemini（开 Google Search 查财报/新闻/事件/历史价位）
→ 结果写成 reports/manual-report.json，交给 publish_manual_page.py 发到报告页。

绝不瞎编：成本/股数/占比/盈亏只从用户设置与首页行情算，算不出就写「未提供」；
Gemini 给不出正文就整次标失败，不拿占位文字冒充报告。
"""
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

MAX_STOCKS = 3
TRIGGER_FILE = "triggers/manual-report.json"
OUT_FILE = "reports/manual-report.json"
HOLDINGS_URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/main/holdings.json"
COSTS_URL = "https://raw.githubusercontent.com/nixhuang/market-monitor/data/position-costs.json"
HOME_URL = "https://nixhuang.github.io/market-monitor/"
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"

# 2026-12-09 用户定稿：持仓 / 未持仓两套，ETF 只换第一句里的查资料口径。
# 不喂现价、不喂浮盈亏（盘后夜盘跳空或次日盘中会过时），让 Gemini 用最新价和成本现算。
# 未持仓不带已持仓代码清单。联网查资料是给模型开的开关，不写进正文。
RESEARCH_STOCK = ("先上网查它的最新成交价、最近一季财报、近期重大事件和近一年高低点。"
                  "查不到就直说，不要猜、不要编。")
RESEARCH_ETF = ("先上网查它的最新成交价、跟踪指数与核心持仓、近期资金流向、近期重大事件和近一年高低点。"
                "查不到就直说，不要猜、不要编，不要按定投写。")

PROMPT_HELD = """帮我判断一只美股。__RESEARCH__
股票：__STOCK__
我的情况：__MINE__

按下面固定版式用中文写，所有金额带 US$：
1. 结论：持有不动 / 加 / 减 / 清仓，仅用一句话说清为什么。
2. 操作节奏：给出加 / 减 / 清仓的价位和比例节奏，你来判断。
   - 结论是「持有不动」时，也要写出等到什么价才值得动手及调仓节奏。
   - 每个价后面必须跟一句话依据，仅一句话。
3. 前提与失效：什么情况下这些价位全部作废。
4. 结合我的成本、仓位、盈亏和手头现金，给我交易策略。
"""

PROMPT_NEW = """帮我判断一只美股，我对这只股票有兴趣，想建仓，帮我分析。__RESEARCH__
股票：__STOCK__
我的情况：__MINE__

按下面固定版式用中文写，所有金额带 US$：
1. 结论：等待 / 买入建仓，仅用一句话说清为什么。
2. 操作节奏：给出买入建仓的价位和比例节奏，你来判断。
   - 结论是「等待」时，也要写出等到什么价才值得动手及建仓节奏。
   - 每个价后面必须跟一句话依据，仅一句话。
3. 前提与失效：什么情况下这些价位全部作废。
4. 结合我的仓位和手头现金，给我交易策略。
"""

# 报告页标题与页头计数用的三类短词；新结论词一律归到这里。
CONCLUSION_MAP = {"买入建仓": "买入", "加": "买入",
                  "持有不动": "观望", "等待": "观望",
                  "减": "卖出", "清仓": "卖出"}

CODE_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
PRICE_RE = re.compile(r'data-symbol="([A-Z0-9.\-]+)"[^>]*data-price="([0-9.]+)"')
ETF_ROW_RE = re.compile(r'<tr[^>]*data-symbol="([A-Z0-9.\-]+)"[^>]*>(.*?)</tr>', re.S)


def fetch(url, timeout=12):
    req = urllib.request.Request(url, headers={
        "User-Agent": "nix-matrix-manual-report", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_json(url, timeout=12):
    try:
        return json.loads(fetch(url, timeout))
    except Exception:
        return {}


def read_trigger():
    """返回 (run_id, symbols)。push 触发读信号文件；网页手动补跑读环境变量。"""
    raw = os.environ.get("MANUAL_SYMBOLS", "").strip()
    run_id = os.environ.get("MANUAL_RUN_ID", "").strip()
    symbols = []
    if raw:
        symbols = [x.strip().upper() for x in raw.split(",") if x.strip()]
    else:
        try:
            with open(TRIGGER_FILE, encoding="utf-8") as f:
                data = json.load(f)
            symbols = [str(x).strip().upper() for x in (data.get("symbols") or [])]
            run_id = run_id or str(data.get("run_id") or "")
        except Exception as exc:
            raise SystemExit("manual trigger unreadable: %s" % exc)
    symbols = [s for s in symbols if CODE_RE.match(s)][:MAX_STOCKS]
    return run_id, symbols


def trigger_failed():
    """派发链路自己失败时写进信号文件的 state，直接产出失败记号，不再去问 Gemini。"""
    try:
        with open(TRIGGER_FILE, encoding="utf-8") as f:
            return str(json.load(f).get("state") or "").lower() == "failed"
    except Exception:
        return False


def load_context():
    """成本/股数来自设置页保存的 position-costs.json；中文名与 ETF 标记来自首页/持仓配置。"""
    holdings = fetch_json(HOLDINGS_URL)
    costs = fetch_json(COSTS_URL)
    prices, etf_codes, home = {}, set(), ""
    try:
        home = fetch(HOME_URL + "?t=%d" % int(time.time()), timeout=15)
        prices = {k: float(v) for k, v in PRICE_RE.findall(home) if v}
        etf_codes = {k for k, row in ETF_ROW_RE.findall(home) if "etf-code" in row}
    except Exception:
        pass
    notes = {}
    for group in holdings.values():
        if isinstance(group, dict):
            for code, rec in group.items():
                if isinstance(rec, dict) and rec.get("note"):
                    notes[str(code).upper()] = str(rec["note"])

    items = (costs.get("items") or {}) if isinstance(costs.get("items"), dict) else {}
    # 仓位分母跟首页个股行那格完全一致：股票/ETF 现值 + 现金合计（cash 已含 SGOV 那一笔）。
    # 固收不计入；cash_extra 不再单独加一次（它本来就在 cash 里）；SGOV 不在 items 里。
    cash = float(costs.get("cash") or 0)
    market = 0.0
    for code, rec in items.items():
        try:
            qty = float(rec.get("qty") or 0)
            px = prices.get(str(code).upper())
            if qty > 0 and px:
                market += qty * px
        except (TypeError, ValueError):
            continue
    return {"notes": notes, "items": items, "prices": prices, "etf_codes": etf_codes,
            "cash": cash, "market": market,
            "weight_base": market + cash if market and cash else 0.0}


def pct_text(value):
    return "未提供" if value is None else "%.1f%%" % value


def held_record(code, ctx):
    rec = ctx["items"].get(code) or ctx["items"].get(code.replace("-", ".")) or {}
    try:
        qty, cost = float(rec.get("qty") or 0), float(rec.get("cost") or 0)
    except (TypeError, ValueError):
        qty, cost = 0.0, 0.0
    return (qty, cost) if qty > 0 and cost > 0 else None


def funds_text(ctx):
    """占比跟首页同口径（不含固收）；缺分母写「未提供」，不编数字。"""
    wb, cash, market = ctx["weight_base"], ctx["cash"], ctx["market"]
    return ("股票持仓占总资金 %s，现金占总资金 %s，金额 US$%s"
            % (pct_text(market / wb * 100 if wb else None),
               pct_text(cash / wb * 100 if wb else None), format(cash, ",.2f")))


def mine_text(code, ctx):
    """只喂不会过时的硬数字；现价与浮盈亏交给 Gemini 用最新价和成本现算。"""
    held = held_record(code, ctx)
    if not held:
        return ("%s。我的资金只以我给的为准；这只的现价以你查到的最新价为准。"
                % funds_text(ctx))
    qty, cost = held
    wb, px = ctx["weight_base"], ctx["prices"].get(code)
    own = pct_text(qty * px / wb * 100) if px and wb else "未提供"
    return ("摊薄成本价 US$%.2f/股，持有 %s 股，这只仓位 %s；%s。"
            "我的成本、股数和资金只以我给的为准；现价和浮盈亏由你按最新价和我的成本现算。"
            % (cost, ("%g" % qty), own, funds_text(ctx)))


def is_etf(code, ctx):
    return code in ctx["etf_codes"] or "ETF" in str(ctx["notes"].get(code, "")).upper()


def stock_line(code, ctx):
    note = str(ctx["notes"].get(code, "")).strip()
    return "%s %s" % (code, note) if note else code


def make_prompt(code, ctx):
    """持仓 / 未持仓两套；ETF 只换第一句的查资料口径，不换版式。"""
    tpl = PROMPT_HELD if held_record(code, ctx) else PROMPT_NEW
    return (tpl.replace("__RESEARCH__", RESEARCH_ETF if is_etf(code, ctx) else RESEARCH_STOCK)
               .replace("__STOCK__", stock_line(code, ctx))
               .replace("__MINE__", mine_text(code, ctx)))


RESEARCH_PAGES = [
    ("行情与历史区间", "https://stockanalysis.com/stocks/{q}/"),
    ("报价与公司事件", "https://finance.yahoo.com/quote/{C}/"),
    ("公司资料与新闻", "https://www.nasdaq.com/market-activity/stocks/{q}"),
]


def collect_research(code):
    """免费层不给 Gemini 搜索工具额度时，由 runner 先抓公开资料喂给模型；出处一并列出。"""
    mats, urls = [], []
    for label, tmpl in RESEARCH_PAGES:
        url = tmpl.format(C=code, q=code.lower())
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (manual-report)"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read(600000).decode("utf-8", "replace")
        except Exception:
            continue
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", html.unescape(text)).strip()[:3000]
        if text:
            mats.append("%s：%s" % (label, text))
            urls.append({"title": label, "uri": url})
    return mats, urls


def materials_prompt(prompt, mats):
    if not mats:
        return prompt + "\n\n公开资料这次没抓到，查不到就直说，不要猜、不要编。"
    return (prompt + "\n\n已查到的公开资料（只以这些为准，查不到就直说，不要猜、不要编）：\n"
            + "\n".join(mats))


def gemini_call(prompt, key, model, use_search=False, timeout=180):
    """Gemini REST；use_search=True 时开官方搜索工具，否则用已抓好的公开资料。"""
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 4096},
    }
    if use_search and os.environ.get("MANUAL_NO_SEARCH") != "1":
        body["tools"] = [{"google_search": {}}]
    req = urllib.request.Request(
        GEMINI_API % model,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        # 429 / 400 的具体原因在响应体里，带出来才知道是额度、模型还是联网开关的问题。
        try:
            detail = exc.read().decode("utf-8", "replace")[:600]
        except Exception:
            detail = ""
        raise RuntimeError("HTTP %s %s" % (exc.code, detail)) from None
    if data.get("promptFeedback", {}).get("blockReason"):
        raise RuntimeError("blocked: %s" % data["promptFeedback"]["blockReason"])
    cands = data.get("candidates") or []
    if not cands:
        raise RuntimeError("no candidate (quota / safety / transient)")
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "\n".join(str(p.get("text") or "") for p in parts).strip()
    if not text:
        raise RuntimeError("empty answer")
    sources = []
    for chunk in ((cands[0].get("groundingMetadata") or {}).get("groundingChunks") or []):
        web = chunk.get("web") or {}
        if web.get("uri"):
            sources.append({"title": web.get("title") or "", "uri": web["uri"]})
    return text, sources


def conclusion_of(text):
    """新结论词归一到报告页标题与页头计数用的三类短词。"""
    m = re.search(r"(?m)^\s*1[.、]\s*结论[：:]\s*(.+)", text)
    line = (m.group(1) if m else "")[:40]
    for word, label in CONCLUSION_MAP.items():
        if word in line:
            return label
    return "见正文"


def main():
    run_id, symbols = read_trigger()
    if not run_id:
        run_id = str(int(time.time() * 1000))
    if trigger_failed():
        write({"run_id": run_id, "state": "failed", "error": "派发链路失败",
               "stocks": [], "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        return
    if not symbols:
        raise SystemExit("no symbols in manual trigger")
    keys = [k.strip() for k in (os.environ.get("GEMINI_API_KEYS", "").split(",")
                                + [os.environ.get("GEMINI_API_KEY", "")]) if k.strip()]
    if not keys:
        # 没钥匙也是「这次出不了」，留给发布端写失败记号，不生成假报告。
        result = {"run_id": run_id, "state": "failed", "error": "GEMINI_API_KEY 未配置",
                  "stocks": [], "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
        write(result)
        return
    model = os.environ.get("MANUAL_GEMINI_MODEL", "gemini-3.8-flash")
    ctx = load_context()
    stocks, errors = [], []
    for code in symbols:
        mats, mat_urls = collect_research(code)
        prompt = make_prompt(code, ctx)
        p_mats = materials_prompt(prompt, mats)
        # 先走官方搜索工具；被免费层额度拒了，就自动改吃已抓好的公开资料，必要时换 Lite 模型。
        attempts = [(prompt, True, model), (prompt, True, model),
                    (p_mats, False, "gemini-3.5-flash-lite"),
                    (p_mats, False, "gemini-3.5-flash-lite")]
        delays = [4, 15, 30]
        text, sources = "", []
        last = ""
        for attempt, (p, use_search, use_model) in enumerate(attempts):
            try:
                text, sources = gemini_call(p, keys[attempt % len(keys)], use_model,
                                            use_search=use_search)
                if not use_search and not sources:
                    sources = mat_urls
                break
            except Exception as exc:
                last = str(exc)
                if attempt < len(attempts) - 1:
                    time.sleep(delays[attempt])
        if not text:
            errors.append("%s: %s" % (code, last or "Gemini 没有给出正文"))
            continue
        stocks.append({
            "code": code,
            "note": ctx["notes"].get(code, ""),
            "conclusion": conclusion_of(text),
            "body": text,
            "sources": sources,
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        })
    result = {
        "run_id": run_id,
        "state": "ok" if stocks and not errors else "failed",
        "error": "；".join(errors) if errors else "",
        "stocks": stocks,
        "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }
    write(result)


def write(result):
    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("manual report: state=%s stocks=%d run_id=%s" %
          (result["state"], len(result["stocks"]), result["run_id"]))


if __name__ == "__main__":
    main()
