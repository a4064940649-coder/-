#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 產品擁有者「實際帳戶」的除權息／減資／分割提醒（EXEC-1204b，2026-12-04 加）。
# 只提醒、只讀檔：不改帳戶、不寫 cash_events.csv、不下單、不連網（官方日 K 倉庫一律 GIT_NO_LAZY_FETCH，本機沒有的檔就列為「讀不到」，不猜）。
#
# 單獨跑（月中想看一下有沒有漏記時）：
#   python3 -I -B xq_scripts/site/owner_events.py [--tsd <官方日K倉庫>] [--asof YYYY-MM-DD]
#   讀 state/owner/fill_log.csv、cash_events.csv（都沒有就當成空手），寫 state/owner/event_reminders.txt。
# owner_fills.py 每次跑也會自動呼叫這裡，把同一份提醒接在 fill_report.txt 後面。
#
# 做兩件事：
#   1. 已經發生、還沒記：持有期間內（除權息日前一天收盤還抱著）的現金股利、配股、分割／面額變更、減資，
#      在 cash_events.csv 找不到對應紀錄（現金股利 → 同代號、日期在除息日當天或之後 120 天內的「現金股利」；股數變動 → 同樣條件的「股數調整」）的列出來。
#   2. 快要發生：目前持股在基準日之後 10 個交易日內、本機資料看得到的事件。
#      注意：本機的事件資料是交易所「計算結果表」，通常只在除權息日當天（最多前一個交易日）才出現，沒有更早的預告表，
#      所以這一段多半只看得到明天的；更早的預告請看券商軟體的除權息行事曆。
# 事件來源（先到先用，同一天同代號同類別只留一筆）：
#   --tsd 的 data/universe/{exright,otcexright,etfsplit,parvalue,otcparvalue,reduce,otcreduce}（git HEAD，本機有的檔）、
#   研究中心封存 raw/twt49u/twse-exright（上市除權息）、raw/official_snapshots/derived/twt49u（官方核對用快照）、
#   raw/twse_reduce/twse_reduce_events.csv（上市減資／面額變更）、raw/tsd_extra/otc_exright／otc_parvalue／otc_reduce（上櫃；parquet，要 pandas）、
#   raw/e50_tr_official/etf_0050_events.csv（0050 配息與分割）。
# 估算口徑（只供對帳參考，實際以券商／銀行入帳為準）：
#   息   → 每股息值 × 股數（沒扣二代健保補充保費、匯費）。
#   權   → 每 1 股約配「權值 ÷（前收 − 權值）」股；現金增資除權時不是配股，以券商庫存為準。
#   權息 → 官方表只有「權值＋息值」合計，分不出現金和配股，只列合計價值。
#   分割／面額變更 → 股數 × （前收 ÷ 參考價，取最接近的整數倍）。
#   減資 → 彌補虧損：股數 × 前收 ÷ 參考價；退還股款：官方表沒有分開退還金額與換股比例，不估股數，只提醒。
import argparse, csv, datetime, glob, gzip, importlib.util, io, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OWNER_DEFAULT = os.path.join(HERE, "state", "owner")
RAW_ROOT_DEFAULT = os.path.join(HERE, "..", "..", "research", "tw_stock_selection", "raw")
# 官方日 K 倉庫內的事件資料夾：（資料夾, 類別, 本機封存的備援群組）
EVENT_DIRS = [("exright", "exright", "上市除權息"), ("otcexright", "exright", "上櫃除權息"), ("etfsplit", "split", "ETF 分割"),
              ("parvalue", "split", "上市減資／面額變更"), ("otcparvalue", "split", "上櫃面額變更"),
              ("reduce", "reduce", "上市減資／面額變更"), ("otcreduce", "reduce", "上櫃減資")]
KIND_MAP = {"息": "息", "權": "權", "權息": "權息", "除息": "息", "除權": "權", "除權息": "權息"}
MATCH_DAYS = 120          # 記帳日可以比除權息日晚多少天還算同一筆（現金股利、配股通常除權息後 2～8 週才入帳）
LOOKAHEAD = 10            # 往後看幾個交易日


def _num(s):
    try:
        x = float(s)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _date(s):
    return datetime.date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def add_weekdays(day, n):
    """day 之後第 n 個「週一到週五」（不知道未來的休市日，所以遇到假日時實際涵蓋的交易日會少於 n）。"""
    d = _date(day)
    while n > 0:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5: n -= 1
    return d.isoformat()


def _git(repo, *a):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")       # 只讀本機有的物件，不向遠端抓
    r = subprocess.run(["git", "-C", repo] + list(a), capture_output=True, env=env)
    return r.stdout.decode("utf-8-sig") if r.returncode == 0 else None


def _ev(date, code, cls, kind, pre, ref, value, src):
    return dict(date=str(date)[:10], code=str(code).strip(), cls=cls, kind=kind, pre=_num(pre), ref=_num(ref), value=_num(value), src=src)


def load_local_events(codes, lo, hi, tsd=None, raw_root=RAW_ROOT_DEFAULT):
    """讀 lo（不含）～hi（含）之間、代號在 codes 裡的事件。回傳（事件清單（依日期）, 涵蓋說明 list, 警告 list）。"""
    codes = set(codes); evs = {}; cover = []; warn = []; last = {}          # last：{備援群組: 本機封存最後一筆日期}

    def put(e):
        if e["code"] in codes and lo < e["date"] <= hi: evs.setdefault((e["date"], e["code"], e["cls"]), e)

    def seen(group, d):
        if d and (group not in last or d > last[group]): last[group] = d

    unread = {}
    if tsd:
        if not os.path.isdir(tsd): warn.append(f"--tsd 指的官方日 K 倉庫 {tsd} 不存在，只用研究中心封存")
        else:
            dk = _git(tsd, "ls-tree", "--name-only", "HEAD", "data/universe/daily/")
            dk_last = max((x.rsplit("/", 1)[1][:10] for x in (dk or "").split() if x.endswith(".csv")), default=None)
            n_ok = 0
            for d, cls, group in EVENT_DIRS:
                txt = _git(tsd, "ls-tree", "--name-only", "HEAD", f"data/universe/{d}/") or ""
                for day in sorted(x.rsplit("/", 1)[1][:-4] for x in txt.split() if x.endswith(".csv") and not x.rsplit("/", 1)[1].startswith("_")):
                    if not (lo < day <= hi): continue
                    body = _git(tsd, "show", f"HEAD:data/universe/{d}/{day}.csv")
                    if body is None: unread.setdefault((d, group), []).append(day); continue
                    n_ok += 1
                    for r in csv.DictReader(io.StringIO(body)):
                        kind = KIND_MAP.get(r.get("kind", ""), r.get("kind") or "?") if cls == "exright" else ((r.get("reason") or "").strip() or ("分割" if d == "etfsplit" else "面額變更" if cls == "split" else "減資"))
                        put(_ev(r.get("date") or day, r.get("stock_id"), cls, kind, r.get("pre_close"), r.get("ref_price"), r.get("value"), f"官方日 K 倉庫 {d}"))
            cover.append(f"官方日 K 倉庫（--tsd）：日 K 到 {dk_last or '？'}；這段期間的事件檔本機讀到 {n_ok} 個")
    else:
        warn.append("沒有給 --tsd：只用研究中心封存的事件資料，封存最後一筆之後的事件看不到（各來源日期見上面；ETF 分割只有 0050 有封存）")

    def rows_csv(path, gz=False):
        try:
            with (gzip.open(path, "rt", encoding="utf-8-sig") if gz else open(path, encoding="utf-8-sig", newline="")) as fh:
                return list(csv.DictReader(fh))
        except Exception as e:
            warn.append(f"讀不到 {path}（{type(e).__name__}）"); return []

    # 上市除權息：TWT49U 封存＋官方核對用快照
    n = 0
    for p in sorted(glob.glob(os.path.join(raw_root, "twt49u", "twse-exright", "*", "*.csv.gz"))):
        ym = os.path.basename(p)[:7]
        if ym < lo[:7] and p != sorted(glob.glob(os.path.join(raw_root, "twt49u", "twse-exright", "*", "*.csv.gz")))[-1]: continue
        for r in rows_csv(p, True):
            n += 1; seen("上市除權息", r["date"]); put(_ev(r["date"], r["code"], "exright", KIND_MAP.get(r["type"], r["type"]), r["prev_close"], r["ref_price"], r["value"], "TWT49U 封存"))
    for p in sorted(glob.glob(os.path.join(raw_root, "official_snapshots", "derived", "twt49u", "*.csv"))):
        for r in rows_csv(p):
            n += 1; seen("上市除權息", r["date"]); put(_ev(r["date"], r["code"], "exright", KIND_MAP.get(r["type"], r["type"]), r["prev_close"], r["ref_price"], r["value"], "證交所 TWT49U 快照"))
    cover.append(f"上市除權息封存：最後一筆 {last.get('上市除權息', '（沒有資料）')}")
    # 上市減資／面額變更
    p = os.path.join(raw_root, "twse_reduce", "twse_reduce_events.csv")
    if os.path.exists(p):
        for r in rows_csv(p):
            seen("上市減資／面額變更", r["date"]); rs = (r.get("reason") or "").strip()
            put(_ev(r["date"], r["code"], "split" if "面額" in rs else "reduce", rs or "減資", r["prev_close"], r["ref_price"], None, "上市減資／面額變更封存"))
    cover.append(f"上市減資／面額變更封存：最後一筆 {last.get('上市減資／面額變更', '（沒有資料）')}（事件少，最後一筆早不代表資料舊）")
    # 0050 配息與分割
    p = os.path.join(raw_root, "e50_tr_official", "etf_0050_events.csv")
    if os.path.exists(p):
        for r in rows_csv(p):
            seen("ETF 分割", r["date"]); k = (r.get("kind") or "").strip()
            put(_ev(r["date"], "0050", "split" if k == "分割" else "exright", KIND_MAP.get(k, k), r["prev_close"], r["ref_price"], r.get("value"), "0050 事件封存"))
    # 上櫃（parquet）
    otc = [("otc_exright", "exright", "上櫃除權息"), ("otc_parvalue", "split", "上櫃面額變更"), ("otc_reduce", "reduce", "上櫃減資")]
    files = {name: sorted(glob.glob(os.path.join(raw_root, "tsd_extra", name, "*", "*.parquet"))) for name, _, _ in otc}
    if any(files.values()):
        try:
            import pandas as pd
            for name, cls, group in otc:
                for f in files[name]:
                    yr = os.path.basename(os.path.dirname(f))
                    if yr < lo[:4] and f != files[name][-1]: continue
                    for r in pd.read_parquet(f).to_dict("records"):
                        d = str(r["date"])[:10]; seen(group, d)
                        kind = KIND_MAP.get(str(r.get("type") or ""), str(r.get("type") or "?")) if cls == "exright" else (str(r.get("reason") or "").strip() or ("面額變更" if cls == "split" else "減資"))
                        put(_ev(d, r["code"], cls, kind, r.get("prev_close"), r.get("ref_price"), r.get("value"), f"上櫃封存 {name}"))
            cover.append("上櫃封存（tsd_extra）：除權息最後一筆 {}、面額變更 {}、減資 {}（後兩種事件少，最後一筆早不代表資料舊）".format(*(last.get(g, "（沒有資料）") for _, _, g in otc)))
        except Exception as e:
            warn.append(f"上櫃事件封存（tsd_extra 的 parquet）讀不到（{type(e).__name__}: {e}）；上櫃持股的除權息／減資這次沒有檢查")
    else:
        cover.append("上櫃封存（tsd_extra）：本機沒有")
    # 官方日 K 倉庫讀不到的事件檔：本機封存已經涵蓋到那一天的不算缺
    for (d, group), days in sorted(unread.items()):
        miss = [x for x in days if x > last.get(group, "")]
        if miss: warn.append(f"官方日 K 倉庫的 {d} 事件檔有 {len(miss)} 個本機讀不到、封存也沒涵蓋（{'、'.join(miss[:5])}{'…' if len(miss) > 5 else ''}），那幾天的{group}事件沒有檢查")
    return sorted(evs.values(), key=lambda e: (e["date"], e["code"])), cover, warn


def _snap(fac):
    for x, inv in ((fac, False), (1 / fac, True)):
        n = round(x)
        if n >= 2 and abs(x / n - 1) < 0.002: return 1.0 / n if inv else float(n)
    return fac


def estimate(ev, n):
    """一筆事件對 n 股的估算。回傳 dict(類型, 每股, 現金, 股數變動, 說明, 要記)；要記＝{'現金股利', '股數調整'} 的子集合。"""
    pre, ref, val = ev["pre"], ev["ref"], ev["value"]; out = dict(現金=None, 股數變動=None)
    if ev["cls"] == "exright" and ev["kind"] == "息":
        if val is None: return dict(out, 類型="現金股利（除息）", 每股="金額缺漏", 說明="本機資料沒有息值，請看券商通知", 要記={"現金股利"})
        return dict(out, 類型="現金股利（除息）", 每股=f"每股 {val:g} 元", 現金=val * n, 要記={"現金股利"},
                    說明=f"{val:g} 元 × {n:,} 股 ≈ {val * n:,.0f} 元（沒扣補充保費、匯費；通常除息後 2～8 週入帳）")
    if ev["cls"] == "exright" and ev["kind"] == "權":
        if not pre or not ref: return dict(out, 類型="配股（除權）", 每股="比例缺漏", 說明="本機資料不足，請看券商通知", 要記={"股數調整"})
        r = val / (pre - val) if (val is not None and 0 < val < pre) else pre / ref - 1; k = int(n * r + 1e-9)
        return dict(out, 類型="配股（除權）", 每股=f"每 1 股約配 {r:.4f} 股（每張約 {r * 1000:,.1f} 股）", 股數變動=k, 要記={"股數調整"},
                    說明=f"{n:,} 股 × {r:.4f} ≈ 多 {k:,} 股（不足 1 股的通常折現金；若是現金增資除權就不是配股，以券商庫存為準；新股通常除權後 4～8 週入庫）")
    if ev["cls"] == "exright":
        tot = None if val is None else val * n
        return dict(out, 類型="現金股利＋配股（除權息）" if ev["kind"] == "權息" else f"除權息（{ev['kind']}）", 每股=f"每股權值＋息值合計 {val:g} 元" if val is not None else "金額缺漏", 要記={"現金股利", "股數調整"},
                    說明=(f"合計價值約 {tot:,.0f} 元；" if tot is not None else "") + "官方表沒有把現金股利和配股分開，請照券商通知分別記一筆現金股利、一筆股數調整")
    if not pre or not ref: return dict(out, 類型=ev["kind"], 每股="比例缺漏", 說明="本機資料不足，請看券商通知", 要記={"股數調整"})
    if ev["cls"] == "split":
        f = _snap(pre / ref); k = int(round(n * f)) - n
        return dict(out, 類型=ev["kind"] if ev["kind"] in ("分割", "面額變更") else f"分割／面額變更（{ev['kind']}）", 每股=f"1 股變 {f:g} 股（前收 {pre:g} → 參考價 {ref:g}）", 股數變動=k, 要記={"股數調整"},
                    說明=f"{n:,} 股 → 約 {n + k:,} 股（{k:+,} 股）；成本總額不變")
    f = pre / ref
    if "退還" in ev["kind"]:
        return dict(out, 類型=f"減資（{ev['kind']}）", 每股=f"前收 {pre:g} → 恢復買賣參考價 {ref:g}", 要記={"股數調整"},
                    說明="股數會變少、另外退一筆現金；官方表沒有分開換股比例與退還金額，程式不估，請照券商通知記一筆股數調整（負數）＋一筆入金（備註寫減資退還股款）")
    k = int(n * f + 1e-9) - n
    return dict(out, 類型=f"減資（{ev['kind']}）", 每股=f"1 股變 {f:.4f} 股（前收 {pre:g} → 參考價 {ref:g}）", 股數變動=k, 要記={"股數調整"},
                說明=f"{n:,} 股 → 約 {n + k:,} 股（{k:+,} 股；不足 1 股的折現金，以券商庫存為準）；成本總額不變")


def shares_before(fills, events, code, day):
    """day 前一天收盤的持股數（day 當天買的不算、當天賣的還算）。"""
    n = sum((f["成交股數"] if f["買賣"] == "買" else -f["成交股數"]) for f in fills if f["代號"] == code and f["日期"] < day)
    return n + sum(e["股數變動"] for e in events if e["類別"] == "股數調整" and e["代號"] == code and e["日期"] < day)


def check(fills, events, asof=None, tsd=None, raw_root=RAW_ROOT_DEFAULT, lookahead=LOOKAHEAD):
    """fills／events＝owner_fills.read_fills()／read_events() 的結果。回傳 dict（missing、recorded、upcoming、cover、warn…）。完全不寫檔。"""
    asof = asof or datetime.date.today().isoformat()
    done = [f for f in fills if f["成交股數"]]
    codes = sorted({f["代號"] for f in done} | {e["代號"] for e in events if e["類別"] == "股數調整" and e["代號"]})
    res = dict(asof=asof, first=min((f["日期"] for f in done), default=None), until=add_weekdays(asof, lookahead), lookahead=lookahead,
               missing=[], recorded=[], upcoming=[], cover=[], warn=[], codes=codes, now={})
    if not codes: return res
    evs, res["cover"], res["warn"] = load_local_events(codes, res["first"], res["until"], tsd, raw_root)
    far = add_weekdays(asof, 400)
    res["now"] = {c: n for c in codes for n in [shares_before(done, events, c, far)] if n > 0}
    used = set()                                              # cash_events 已經配對過的列

    def find(kind, code, day):
        lim = (_date(day) + datetime.timedelta(days=MATCH_DAYS)).isoformat()
        for e in sorted(events, key=lambda e: (e["日期"], e["row"])):
            if e["row"] in used or e["類別"] != kind or e["代號"] != code or not (day <= e["日期"] <= lim): continue
            used.add(e["row"]); return e
        return None

    for ev in evs:
        if ev["date"] <= asof:
            n = shares_before(done, events, ev["code"], ev["date"])
            if n <= 0: continue
            est = estimate(ev, n); got = {k: find(k, ev["code"], ev["date"]) for k in sorted(est["要記"])}
            item = dict(ev=ev, 股數=n, est=est, 已記={k: v for k, v in got.items() if v}, 沒記=[k for k, v in got.items() if not v])
            (res["missing"] if item["沒記"] else res["recorded"]).append(item)
        else:
            n = res["now"].get(ev["code"], 0)
            if n > 0: res["upcoming"].append(dict(ev=ev, 股數=n, est=estimate(ev, n)))
    return res


HOW = {"現金股利": "類別填「現金股利」、代號、金額填實際入帳金額、日期填入帳日", "股數調整": "類別填「股數調整」、代號、股數變動（增加填正、減少填負）、日期填入庫／生效日"}


def render(res, title=True):
    L = []
    if title: L += ["產品擁有者實際帳戶：除權息／減資／分割提醒（owner_events.py）", "=" * 80]
    L.append(f"基準日 {res['asof']}。只提醒，沒有改任何帳、沒有寫 cash_events.csv；金額是依持股估的，實際以券商／銀行入帳為準。")
    if not res["codes"]:
        return L + ["  還沒有任何成交紀錄（空手），沒有要檢查的持股。", ""]
    L.append(f"檢查範圍：第一筆成交 {res['first']} 之後到基準日；目前持股 {len(res['now'])} 檔（{'、'.join(sorted(res['now'])) or '無'}）。")
    L += ["", f"（一）已經發生、cash_events.csv 還沒有對應紀錄：{len(res['missing'])} 筆" + ("　← 請人工記帳後重跑 owner_fills.py" if res["missing"] else "")]
    for i, it in enumerate(res["missing"], 1):
        ev, est = it["ev"], it["est"]
        L.append(f"  {i}. {ev['code']}　{ev['date']}　{est['類型']}　{est['每股']}")
        L.append(f"     除權息日前一天持有 {it['股數']:,} 股：{est['說明']}")
        for k in it["沒記"]: L.append(f"     → 還沒記「{k}」：入帳後在 cash_events.csv 加一列，{HOW[k]}。")
        for k, e in it["已記"].items(): L.append(f"     （「{k}」已記：{e['日期']} " + (f"{e['金額']:,.0f} 元" if k == "現金股利" else f"{e['股數變動']:+,} 股") + "）")
    if not res["missing"]: L.append("  沒有。")
    L += ["", f"（二）已經有對應紀錄的事件：{len(res['recorded'])} 筆"]
    for it in res["recorded"]:
        ev, est = it["ev"], it["est"]; memo = []
        for k, e in it["已記"].items():
            if k == "現金股利":
                s = f"記 {e['日期']} {e['金額']:,.0f} 元"
                if est["現金"] and abs(e["金額"] - est["現金"]) > max(0.05 * est["現金"], 50): s += f"（和估算 {est['現金']:,.0f} 元差超過 5%，請核對）"
            else:
                s = f"記 {e['日期']} {e['股數變動']:+,} 股"
                if est["股數變動"] is not None and abs(e["股數變動"] - est["股數變動"]) > max(1, 0.02 * abs(est["股數變動"])): s += f"（和估算 {est['股數變動']:+,} 股不同，請核對）"
            memo.append(s)
        L.append(f"  {ev['code']}　{ev['date']}　{est['類型']}　{est['每股']}　持有 {it['股數']:,} 股　{'；'.join(memo)}")
    if not res["recorded"]: L.append("  沒有。")
    L += ["", f"（三）未來 {res['lookahead']} 個交易日內（到 {res['until']}；以週一到週五計）本機資料看得到的事件：{len(res['upcoming'])} 筆"]
    for i, it in enumerate(res["upcoming"], 1):
        ev, est = it["ev"], it["est"]
        L.append(f"  {i}. {ev['code']}　{ev['date']}　{est['類型']}　{est['每股']}")
        L.append(f"     目前持有 {it['股數']:,} 股：{est['說明']}")
        L.append("     那一天若剛好要下單：漲跌停以券商軟體顯示的為準（下單表是用除權息前的收盤算的）。")
    if not res["upcoming"]: L.append("  沒有。")
    L.append("  注意：本機的事件資料通常在除權息日當天（最多前一個交易日）才出現，沒有更早的預告表；這裡「沒有」不代表未來 10 天真的沒有，請另外看券商軟體的除權息行事曆。")
    L += ["", "（四）資料來源與涵蓋"] + ["  " + x for x in res["cover"]] + ["  注意：" + x for x in res["warn"]] + [""]
    return L


def main(argv=None):
    ap = argparse.ArgumentParser(description="產品擁有者實際帳戶：除權息／減資／分割提醒（只讀本機資料、只提醒）")
    ap.add_argument("--state-dir", default=OWNER_DEFAULT); ap.add_argument("--fills"); ap.add_argument("--events")
    ap.add_argument("--tsd", help="官方日 K 倉庫（選用；只讀本機已有的事件檔，不連網）")
    ap.add_argument("--raw-root", default=RAW_ROOT_DEFAULT, help="研究中心 raw 資料夾（事件封存）")
    ap.add_argument("--asof", help="基準日 YYYY-MM-DD（預設今天）"); ap.add_argument("--days", type=int, default=LOOKAHEAD, help="往後看幾個交易日（預設 10）")
    ap.add_argument("--out", help="輸出檔（預設 <state-dir>/event_reminders.txt）"); ap.add_argument("--dry-run", action="store_true", help="只印不寫檔")
    a = ap.parse_args(argv)
    sp = importlib.util.spec_from_file_location("owner_fills", os.path.join(HERE, "owner_fills.py")); OF = importlib.util.module_from_spec(sp); sp.loader.exec_module(OF)
    sd = os.path.abspath(a.state_dir)
    fills = OF.read_fills(a.fills or os.path.join(sd, "fill_log.csv")); events = OF.read_events(a.events or os.path.join(sd, "cash_events.csv"))
    res = check(fills, events, OF.chk_date(a.asof, "--asof") if a.asof else None, a.tsd, a.raw_root, a.days)
    txt = "\n".join(render(res)) + "\n"; print(txt)
    if a.dry_run: print("（--dry-run：沒有寫檔）"); return 0
    out = a.out or os.path.join(sd, "event_reminders.txt")
    open(out, "w", encoding="utf-8").write(txt); print(f"已寫：{out}（只有這一個檔；cash_events.csv 沒有動）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
