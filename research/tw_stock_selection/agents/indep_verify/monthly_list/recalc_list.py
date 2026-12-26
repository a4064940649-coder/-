#!/usr/bin/env python3
"""每月換股名單獨立重算（不匯入、不參考 make_list.py；規則只取自 README 與 FINDINGS 文字）。

用法：python3 -I -B recalc_list.py --month 2026-12 --holdings 3311,4938,2480,1802 [--compare X.json]
營收只用「訊號日台北 22:00」以前首見的（可用 --rev-asof 改）。首見紀錄的檔名是台北時間。
保險／金控股的 15 日期限不另外遮蔽：raw/rev_deadline_exceptions/README.md 寫明實盤不讀 ins15_list.csv，
截止前看得到就算、看不到就沒有分數。--ins15-mask 只供查差異。
--month 是換股月份（2026-12 用 2026-11 營收）。結果印到螢幕；不寫任何檔、不下單、不主動 fetch。
退出碼：0 完成（有 --compare 時＝全部相符，賣出也比過）；2 資料不足或比對檔讀不到（不出名單）；
3 有 --compare 而且不相符；4 有 --compare、其他項相符，但沒給 --holdings，賣出未比對（不能當成相符）。
"""
import argparse, csv, datetime as dt, gzip, io, json, math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TW = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
MA_N, RET_N, BUY_TOP, KEEP_TOP, RET_MIN = 60, 20, 10, 20, 0.10
MIN_PRICE, MIN_VALUE = 10.0, 1e7
LOOKBACK = 130          # 往前讀的交易日數（季線 60＋前一成交收盤的緩衝）
INNOV = re.compile(r"-(KY)?創$")
CODE = re.compile(r"^[1-9]\d{3}$")


def short(msg):
    print("資料不足：" + msg)
    sys.exit(2)


class Repo:
    """唯讀 git 倉庫；開頭就固定 commit，跑到一半別人更新也不受影響。"""

    def __init__(self, path):
        self.path = path
        self.head = self.git("rev-parse", "HEAD").decode().strip()
        t = int(self.git("log", "-1", "--format=%ct", self.head))
        self.time = dt.datetime.fromtimestamp(t, dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%dT%H:%M")  # 台北

    def git(self, *a, inp=None):
        # 關掉自動整理，避免讀取時順手重整別人的 clone
        p = subprocess.run(["git", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-C", self.path, *a],
                           input=inp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode:
            raise RuntimeError(f"git {a[0]} 失敗：{p.stderr.decode()[-300:]}")
        return p.stdout

    def ls(self, d):
        out = self.git("ls-tree", "--name-only", self.head, d.rstrip("/") + "/").decode().split("\n")
        return [os.path.basename(x) for x in out if x]

    def read(self, paths):
        buf = self.git("cat-file", "--batch", inp="".join(f"{self.head}:{p}\n" for p in paths).encode())
        pos, res = 0, {}
        for p in paths:
            e = buf.index(b"\n", pos)
            h = buf[pos:e].split()
            if h[-1] == b"missing":
                raise RuntimeError("倉庫裡沒有 " + p)
            n = int(h[2])
            res[p] = buf[e + 1:e + 1 + n].decode("utf-8-sig")
            pos = e + 2 + n
        return res


def rows(text):
    return csv.DictReader(io.StringIO(text))


def num(x):
    try:
        v = float(str(x).replace(",", ""))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def add_month(ym, k):
    n = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def signal_date(days, month, rev_month):
    """10 日（含，遇假日順延）後第一個交易日的下一個交易日；主管機關延期的月份改用延後的期限。"""
    deadline = month + "-10"
    with open(f"{TW}/raw/rev_deadline_exceptions/deadline_exceptions.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["rev_month"] == rev_month and r["apply"] == "1":
                deadline = r["actual_deadline"]
    after = [d for d in days if d >= deadline]
    if len(after) < 2 or after[1][:7] != month:
        short(f"日 K 最新到 {days[-1]}，還沒有 {deadline}（含）之後的第二個交易日")
    return after[1], (after[2] if len(after) > 2 else None)


def load_revenue(repo, rev_month, asof, rev_file=None):
    """千元。基底檔（只到 2026-09）＋公開資訊觀測站彙總表補後面月份；同月上市優先；<=0 當缺值。"""
    rev, base_twse = {}, {}
    need = {add_month(rev_month, -k) for k in range(37)}
    with gzip.open(f"{TW}/raw/revenue_strategy/tw_revenue_ae3126d.csv.gz", "rt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            m = r["month"][:7]
            if m == add_month(rev_month, -1) or m == "2026-09":
                if r["market"] == "sii":
                    base_twse.setdefault(m, set()).add(r["code"])
            last = m
            if m in need:
                k = (r["code"], m)
                if k not in rev or r["market"] == "sii":
                    rev[k] = num(r["revenue_k_twd"])
    cover = {}
    m = add_month(last, 1)
    prev = base_twse.get(last, set())
    while m <= rev_month:
        seen = set()
        for mk in ("tpex", "twse"):                      # 上市後寫＝同月都有時用上市
            p = f"data/mops/revenue_hist/{m}_{mk}.csv"
            try:
                txt = repo.read([p])[p]
            except RuntimeError as e:
                short(str(e))
            if rev_file and m == rev_month and mk == "twse":
                op = gzip.open if rev_file.endswith(".gz") else open
                with op(rev_file, "rt", encoding="utf-8-sig") as f:
                    txt = f.read()
            for r in rows(txt):
                v = num(r["當月營收"])
                rev[(r["stock_id"], m)] = v
                if mk == "twse" and v is not None:
                    seen.add(r["stock_id"])
        cover[m] = len(prev & seen) / max(len(prev), 1)
        if cover[m] < 0.95:
            short(f"{m} 上市營收只涵蓋基底檔公司的 {cover[m]:.1%}（要 95%）")
        m = add_month(m, 1)
    late, revised, lag = [], [], []
    if asof and not repo.git("ls-tree", repo.head, f"data/meta/revenue_seen/{rev_month}").strip():
        if rev_month >= "2026-09":                       # 首見紀錄從 2026-09 營收開始有，之後沒有就是資料缺
            short(f"倉庫沒有 {rev_month} 的營收首見紀錄，無法照截止時間判斷")
        asof = None
    if asof:                                             # 當時看得到的營收（檔名是台北時間）
        d = f"data/meta/revenue_seen/{rev_month}"
        cut = asof.replace(":", "")
        cut = cut + "00" if len(cut) == 15 else cut
        first = {}
        fs = sorted(x for x in repo.ls(d) if x.endswith(".csv"))
        txts = repo.read([f"{d}/{x}" for x in fs])
        for x in fs:
            for r in rows(txts[f"{d}/{x}"]):
                first.setdefault(r["stock_id"], (x[:17], num(r["revenue"])))
        for (c, mm) in list(rev):
            if mm != rev_month:
                continue
            if c not in first or first[c][0] > cut:
                late.append(c)
                rev[(c, mm)] = None
            else:
                if first[c][1] != rev[(c, mm)]:
                    revised.append(c)
                rev[(c, mm)] = first[c][1]
        # 首見紀錄和彙總表由上游兩個不同排程更新，彙總表可能慢；截止前已首見、彙總表還沒有的照規則要算
        lag = sorted(c for c in first if first[c][0] <= cut and (c, rev_month) not in rev) if rev_month in cover else []
        if not rev_file:
            for c in lag:
                rev[(c, rev_month)] = first[c][1]
    return {k: v for k, v in rev.items() if v is not None and v > 0}, cover, late, revised, lag, asof


def ins15_codes(rev_month):
    """適用次月 15 日營收期限的公司（raw/rev_deadline_exceptions/ins15_list.csv）。"""
    with open(f"{TW}/raw/rev_deadline_exceptions/ins15_list.csv", encoding="utf-8-sig") as f:
        return {r["code"] for r in csv.DictReader(f)
                if r["start_month"] <= rev_month and (not r["end_month"] or rev_month <= r["end_month"])}


def surge(rev, code, rev_month):
    d = []
    for k in range(25):
        a = rev.get((code, add_month(rev_month, -k)))
        b = rev.get((code, add_month(rev_month, -k - 12)))
        if a is None or b is None:
            return None
        d.append(a - b)
    past = d[1:]
    mu = math.fsum(past) / 24
    var = math.fsum((x - mu) ** 2 for x in past) / 23
    return (d[0] - mu) / math.sqrt(var) if var > 0 else None


def load_events(repo, d0, d1):
    """除權息參考價（倉庫事件檔＋TWT49U 封存聯集）、減資／面額變更參考價。"""
    ex, red, diff = {}, {}, []
    for y in range(int(d0[:4]), int(d1[:4]) + 1):
        for mth in range(1, 13):
            p = f"{TW}/raw/twt49u/twse-exright/{y}/{y}-{mth:02d}.csv.gz"
            if os.path.exists(p):
                with gzip.open(p, "rt", encoding="utf-8-sig") as f:
                    for r in csv.DictReader(f):
                        if d0 <= r["date"] <= d1:
                            ex[(r["code"], r["date"])] = num(r["ref_price"])
    with open(f"{TW}/raw/twse_reduce/twse_reduce_events.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if d0 <= r["date"] <= d1:
                red[(r["code"], r["date"])] = num(r["ref_price"])
    for d, tgt in (("exright", ex), ("reduce", red), ("parvalue", red)):
        fs = [f"data/universe/{d}/{x}" for x in repo.ls(f"data/universe/{d}")
              if re.match(r"\d{4}-\d\d-\d\d\.csv$", x) and d0 <= x[:10] <= d1]
        for t in repo.read(fs).values():
            for r in rows(t):
                k = (r["stock_id"], r["date"])
                v = num(r["ref_price"])
                if k in tgt and tgt[k] != v:
                    diff.append((d, *k, tgt[k], v))
                tgt[k] = v
    return ex, red, diff


def day_return(close, chg, prev, prev_day_traded, ex_ref, red_ref):
    """含息日報酬；回傳（報酬、可疑旗標）。"""
    if red_ref:
        return close / red_ref - 1, False
    if ex_ref:
        ref = ex_ref if abs(close / ex_ref - 1) <= 0.101 else prev   # 現金增資除權：改用前一成交收盤
        return close / ref - 1, False
    if not prev_day_traded and abs(close / prev - 1) <= 0.105:
        return close / prev - 1, False
    if chg:
        return close / (close - chg) - 1, False
    return 0.0, abs(close / prev - 1) > 1e-9                         # 價差 0 但收盤有變、又沒有事件


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True, help="換股月份 YYYY-MM")
    ap.add_argument("--holdings", default="", help="目前持股代號，逗號分隔（不含 0050）；確定沒有任何個股時寫 none")
    ap.add_argument("--repo", default="/tmp/claude-0/s/487935851133/scratchpad/tsd")
    ap.add_argument("--rev-asof", default="signal",
                    help="營收截止的台北時間；預設訊號日 22:00；可給 2027-01-12T20:00；latest＝不截止")
    ap.add_argument("--rev-file", help="查差異用：最新月份的上市彙總表改讀這個檔（.csv 或 .csv.gz）")
    ap.add_argument("--ins15-mask", action="store_true",
                    help="查差異用：照正式回測引擎，把 15 日期限的保險／金控股當月分數一律遮掉（實盤名單沒有這條，預設關）")
    ap.add_argument("--compare", help="拿別人的名單 JSON 來比（s18_live_list/lists 的格式）")
    ap.add_argument("--json", action="store_true", help="改印 JSON")
    a = ap.parse_args()
    no_stock = a.holdings.strip().lower() == "none"          # 明講空手；和「忘了填」分開
    held = [] if no_stock else [x.strip() for x in a.holdings.split(",") if x.strip()]
    other = None
    if a.compare:                                            # 一開始就讀，免得算完才發現檔不在
        try:
            with open(a.compare, encoding="utf-8") as f:
                other = json.load(f)
        except (OSError, ValueError) as e:
            short(f"比對檔讀不到：{e}")
    rev_month = add_month(a.month, -1)
    repo = Repo(a.repo)
    alldays = sorted(x[:10] for x in repo.ls("data/universe/daily") if re.match(r"\d{4}-\d\d-\d\d\.csv$", x))
    sig, exe = signal_date(alldays, a.month, rev_month)
    i = alldays.index(sig)
    days = alldays[i - LOOKBACK:i + 1]
    ex, red, ev_diff = load_events(repo, days[0], sig)
    asof = {"signal": sig + "T22:00", "latest": None}.get(a.rev_asof, a.rev_asof)
    if asof and not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d$", asof):
        ap.error("--rev-asof 要寫成 2027-01-12T22:00（台北時間）、signal 或 latest")
    rev, cover, late, revised, lag, asof = load_revenue(repo, rev_month, asof, a.rev_file)

    ins15 = ins15_codes(rev_month)
    d15 = [d for d in alldays if d >= a.month + "-15"]
    if a.ins15_mask and (not d15 or sig < d15[0]):
        for c in ins15:
            rev.pop((c, rev_month), None)

    S = {}
    extra = [exe] if exe else []
    texts = repo.read([f"data/universe/daily/{d}.csv" for d in days + extra])
    execq = {}
    for t, d in enumerate(days + extra):
        for r in rows(texts[f"data/universe/daily/{d}.csv"]):
            c = r["stock_id"]
            if r["market"] != "twse" or not CODE.match(c) or c.startswith("91"):
                continue
            if d == exe:
                execq[c] = r
                continue
            s = S.setdefault(c, {"idx": [None] * len(days), "val": [None] * len(days), "lvl": 1.0,
                                 "prev": None, "pt": -9, "bad": []})
            cl, vol, amt = num(r["close"]), num(r["volume"]) or 0, num(r["amount"]) or 0
            traded = cl is not None and cl > 0 and vol > 0
            if traded:
                if s["prev"] is not None:
                    x, bad = day_return(cl, num(r["change"]), s["prev"], s["pt"] == t - 1,
                                        ex.get((c, d)), red.get((c, d)))
                    s["lvl"] *= 1 + x
                    if bad:
                        s["bad"].append(d)
                s["prev"], s["pt"] = cl, t
            if s["prev"] is not None:
                s["idx"][t] = s["lvl"]
            s["val"][t] = amt if traded else 0.0
            s["name"], s["close"], s["last"] = r["name"], (cl if traded else None), t

    T = len(days) - 1
    info = {}
    for c, s in S.items():
        why = []
        if s["last"] != T:
            why.append("訊號日不在上市日 K")
        w, v = s["idx"][T - MA_N + 1:], s["val"][T - MA_N + 1:]
        ok = all(x is not None for x in w)
        bias = w[-1] / (math.fsum(w) / MA_N) - 1 if ok else None
        avg = math.fsum(v) / MA_N if all(x is not None for x in v) else None
        base = s["idx"][T - RET_N]
        ret = s["idx"][T] / base - 1 if s["idx"][T] and base else None
        if INNOV.search(s["name"]):
            why.append("創新板")
        if s["close"] is None or s["close"] < MIN_PRICE:
            why.append("訊號日沒成交或收盤 < 10 元")
        if avg is None or avg < MIN_VALUE:
            why.append("60 日均成交值不足 1,000 萬或不滿 60 日")
        info[c] = dict(code=c, name=s["name"], close=s["close"], bias=bias, ret20=ret, avg=avg,
                       surge=surge(rev, c, rev_month), pool=not why, why=why, bad=s["bad"])
    pool = [x for x in info.values() if x["pool"]]
    scored = [x for x in pool if x["surge"] is not None]
    if len(scored) < 300:
        short(f"有分數的股票只有 {len(scored)} 檔")
    lma = sorted((x for x in scored if x["bias"] is not None and x["bias"] > 0), key=lambda x: (-x["surge"], x["code"]))
    for n, x in enumerate(lma, 1):
        x["rank"] = n
    f1 = [x for x in lma[:BUY_TOP] if x["ret20"] is not None and x["ret20"] > RET_MIN]

    acts = []
    for c in held:
        x = info.get(c)
        if x is None:
            acts.append((c, "", "賣出", "不在上市日 K"))
        elif x["pool"] and x["surge"] is not None and x.get("rank", 999) <= KEEP_TOP:
            acts.append((c, x["name"], "續抱", f"第 {x['rank']} 名"))
        elif x["bias"] is not None and x["bias"] <= 0:
            acts.append((c, x["name"], "賣出", f"跌破季線（距季線 {x['bias']:+.2%}）"))
        elif x["why"]:
            acts.append((c, x["name"], "賣出", "；".join(x["why"])))
        elif x["surge"] is None:
            acts.append((c, x["name"], "賣出", "沒有 SURGE"))
        else:
            acts.append((c, x["name"], "賣出", f"掉出前 {KEEP_TOP} 名（第 {x['rank']} 名）"))
    keep = [z[0] for z in acts if z[2] == "續抱"]
    buys = [x for x in f1 if x["code"] not in keep][:BUY_TOP - len(keep)]

    # 股池內沒有分數的，逐檔歸因：當月營收沒有（被截止遮蔽、還沒公布、<= 0）／過去 36 個月有缺月或 <= 0
    no_now = sorted(x["code"] for x in pool if x["surge"] is None and (x["code"], rev_month) not in rev)
    no_hist = sorted(x["code"] for x in pool if x["surge"] is None and (x["code"], rev_month) in rev)
    lag = [c for c in lag if c in info]
    late_tw = sorted(c for c in late if c in info)
    late_pool = [c for c in late_tw if info[c]["pool"]]
    res = dict(repo_time_taipei=repo.time, no_score_rev_missing=no_now, no_score_history=no_hist, rev_table_lag=lag,
               rev_asof=asof, rev_masked_twse=late_tw, rev_masked_pool=late_pool, commit=repo.head, month=a.month, rev_month=rev_month, sig_date=sig, exec_date=exe,
               pool=len(pool), scored=len(scored), lma=len(lma), coverage=cover,
               top20=lma[:KEEP_TOP], f1=[x["code"] for x in f1], buys=[x["code"] for x in buys],
               sells=[z[0] for z in acts if z[2] == "賣出"], holds=keep, actions=acts)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(f"資料 commit {repo.head[:12]}（台北 {repo.time}）；換股月 {a.month}；營收 {rev_month}；訊號日 {sig}；執行日 {exe or '下一個交易日（日 K 還沒有）'}")
        print(f"股池 {len(pool)}、有 SURGE {len(scored)}、站上季線 {len(lma)}；營收涵蓋率 " +
              "、".join(f"{m} {v:.1%}" for m, v in cover.items()))
        print(f"沒有分數 {len(pool) - len(scored)} 檔＝當月營收沒有、≤ 0 或被遮蔽 {len(no_now)} 檔（15 日期限名單占 {len(ins15 & set(no_now))} 檔：{'、'.join(no_now) or '無'}）"
              f"＋過去 36 個月營收不齊或 ≤ 0 的 {len(no_hist)} 檔")
        if asof:
            if repo.time < asof:
                print(f"注意：倉庫快照（台北 {repo.time}）早於截止時間，實際只看得到快照以前的營收")
            if lag:
                print(f"首見紀錄已有、彙總表還沒有：{'、'.join(lag)}（" + ("本次照 --rev-file，不補" if a.rev_file else "已用首見數字補上；產生器只讀彙總表，會少這幾檔") + "）")
            print(f"營收截止：台北 {asof}。截止前還沒看到而被遮蔽：上市 {len(late_tw)} 檔，其中在股池內 {len(late_pool)} 檔"
                  f"（15 日期限名單占 {len(ins15 & set(late_pool))} 檔）：{'、'.join(late_pool) or '無'}")
            print(f"事後更正、改用首見數字：{'、'.join(sorted(c for c in revised if c in info)) or '無'}")
        else:
            print("營收截止：不截止（用倉庫現在的完整營收，或該月沒有首見紀錄）")
        print("15 日期限遮蔽（查差異用）：" + ("開" if a.ins15_mask else "關，同實盤產生器"))
        print("\n| 名次 | 代號 | 名稱 | SURGE | 站上季線 | 距季線 | 前 20 日漲幅 | 收盤 | 可買 |\n|---|---|---|---|---|---|---|---|---|")
        for x in lma[:KEEP_TOP + 5]:
            print(f"| {x['rank']} | {x['code']} | {x['name']} | {x['surge']:.3f} | 是 | {x['bias']:+.2%} | {x['ret20']:+.2%} | {x['close']} | {'是' if x in f1 else ''} |")
        print("\n持股：")
        for z in acts:
            x = info.get(z[0]) or {}
            f = lambda v, s: format(v, s) if v is not None else "無"
            print(f"- {z[2]} {z[0]} {z[1]}：{z[3]}；SURGE {f(x.get('surge'), '.3f')}、距季線 {f(x.get('bias'), '+.2%')}、收盤 {x.get('close')}")
        print("買進：" + ("、".join(f"{x['code']} {x['name']}（第 {x['rank']} 名，前 20 日 {x['ret20']:+.2%}）" for x in buys) or "無") + "；其餘放 0050")
        for c in held + [x["code"] for x in buys]:
            q = execq.get(c)
            if q:
                print(f"執行日 {exe} {c}：開 {q['open']} 高 {q['high']} 低 {q['low']} 收 {q['close']}；訊號日收盤 {info[c]['close']}")
        near = [x for x in scored if x["bias"] is not None and abs(x["bias"]) < 0.01 and x["surge"] >= lma[min(KEEP_TOP, len(lma)) - 1]["surge"]]
        print("貼近季線 1% 內、分數夠進前 20 名：" + ("、".join(f"{x['code']} {x['bias']:+.2%}" for x in near) or "無"))
        watch = {x["code"] for x in lma[:KEEP_TOP + 5]} | set(held)
        print("可疑報酬格（價差 0、收盤有變、無事件）：" + ("、".join(f"{c} {info[c]['bad']}" for c in sorted(watch) if c in info and info[c]["bad"]) or "無"))
        print(f"除權息／減資兩來源參考價不同：{ev_diff or '無'}")

    if a.compare:
        res["_all"] = list(info.values())
        sys.exit(compare(res, other, bool(held) or no_stock))


def compare(res, j, held_given):
    """和產生器 JSON 逐項比；印出差異。回傳退出碼：0 全部相符、3 不相符、4 其他相符但沒給持股、賣出未比對。"""
    bad = []
    plan = j.get("plan") or {}
    pick = lambda k: [x["code"] for x in plan.get(k) or []]
    pairs = [("訊號日", res["sig_date"], j.get("sig_date")), ("營收月份", res["rev_month"], j.get("rev_month")),
             ("前 20 名（含順序）", [x["code"] for x in res["top20"]], [x["code"] for x in j["top20"]]),
             ("可買名單", res["f1"], [x["code"] for x in j["f1"]])]
    if held_given:
        pairs += [("賣出", sorted(res["sells"]), sorted(pick("sells"))), ("續抱", sorted(res["holds"]), sorted(pick("keeps"))),
                  ("買進", res["buys"], pick("buys"))]
    print("\n比對：")
    for n, x, y in pairs:
        print(f"- {n}：" + ("相同" if x == y else f"不同；本程式 {x}；對方 {y}"))
        if x != y:
            bad.append(n)
    other = {x["code"]: x for x in j["top20"] + (plan.get("sells") or []) + (plan.get("keeps") or [])}
    mine = {x["code"]: x for x in res["_all"]}
    for lab, k1, k2, tol in (("SURGE", "surge", "surge", 1e-6), ("前 20 日漲幅", "ret20", "ret20", 1e-6),
                             ("距季線", "bias", "dist_ma60", 1e-6), ("60 日均成交值", "avg", "v60", 1.0), ("收盤", "close", "close", 1e-9)):
        g = {c: (float("inf") if (mine.get(c, {}).get(k1) is None) != (o.get(k2) is None) else abs((mine.get(c, {}).get(k1) or 0) - (o.get(k2) or 0)))
             for c, o in other.items()}
        w = max(g, key=g.get)
        print(f"- {lab}（{len(g)} 檔）最大差 {g[w]:.3g}（{w}）" + ("" if g[w] <= tol else "  ← 超過容許"))
        if g[w] > tol:
            bad.append(lab)
    for n, x, y in (("股池檔數", res["pool"], j.get("n_univ")), ("有 SURGE 檔數", res["scored"], j.get("n_univ_surge")), ("站上季線檔數", res["lma"], j.get("n_ma"))):
        print(f"- {n}：{x} 對 {y}" + ("" if x == y else "（不同，僅供參考，不計入相符與否）"))
    miss = "" if held_given else "賣出未比對（續抱、買進也沒有比）：請加 --holdings 重跑；確定沒有個股時寫 --holdings none"
    if bad:
        print("結論：不相符：" + "、".join(bad) + ("；另外" + miss if miss else ""))
        return 3
    if miss:
        print("結論：" + miss + "。不能當成相符")
        return 4
    print("結論：全部相符")
    return 0


if __name__ == "__main__":
    main()
