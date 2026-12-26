#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成交紀錄 → 研究用的比例檔與累積報表（只讀一個成交紀錄檔、只寫 --out 資料夾；不連網、只用標準函式庫）。

用法：python3 -I -B fill_ratio_export.py --fills <成交紀錄.csv> --out <輸出資料夾>
  --fills 沒有預設值：正式紀錄屬帳戶內容，由有權限的人指定。fill_log.csv 與換股紀錄表 exec_log.csv 的欄名都認得；一次只給一個檔，兩份一起給會重複算。
輸出
  fill_ratios.csv  逐筆：日期, 標的類別（個股／0050）, 買賣, 整股或零股, 對開盤價差%, 對當下整股價差%, 時間分段
  fill_cost_report.txt  累積報表：筆數、平均、離能分辨 0.3% 與 0.6% 還差幾筆
  fill_cost_decision.json  正式結論；第一次達到筆數時寫一次，之後只讀不改（所以每次都要用同一個 --out）
  三個檔都沒有股數、金額、價格、代號。畫面與錯誤訊息只講「第幾列、哪一欄」，不印內容。

差%＝成交均價 ÷ 基準 − 1（基準＝當日整股開盤價，或成交當下整股價）。買進正的＝吃虧；賣出負的＝吃虧。取到小數 2 位（0.01%）。
筆數要求（照 S153 FINDINGS 7.3）：n ＝ ((1.645 ＋ 0.84) × σ ÷ 0.30)²，無條件進位
  1.645＝單尾 5%；0.84＝檢定力 80%；0.30＝0.60%−0.30%（個百分點）；σ＝單筆「對當下整股價差%」的標準差。
  σ 還沒有盤中實測：累積不到 20 筆時用 S153 的盤後代理 0.84%～1.01%，要求筆數取較大的那個；滿 20 筆改用實際的 σ。
  主要統計只看「個股、零股、買進、有填成交當下整股價」。沒滿筆數以前只報進度，不下結論。
正式結論只下一次（稽核部 MON_FILL_COST_REVIEW 第三節、D-427 ⑤）：依日期排序、同一天整天一起算，累積筆數第一次達到當時要求的那一天下結論；
  之後的報表只更新數字，不重新下結論。每個月都重看會把 5% 的誤判機會放大到一成多到兩成。
"""
import argparse, csv, json, math, os, re, statistics, sys

Z_A, Z_B, MID, HIGH = 1.645, 0.84, 0.30, 0.60
SD_PROXY = (0.84, 1.01)       # S153 7.3：盤後代理（買進日＋1 分鐘雜訊；281 檔全部交易日），單位 %
MIN_N_SD = 20                 # S153 7.3：累積 20～30 筆後用實際 σ 重算；取 20
MAX_DIFF = 10.5               # 和 owner_fills.py 相同：超過漲跌幅＝有欄位填錯
PROVISIONAL = ("暫估", "暫用", "暫填", "待券商", "待更正", "待對帳")
OPEN_NAMES = ("當日整股開盤價", "整股開盤價")
NEED = ("日期", "代號", "買賣", "整股或零股", "成交股數", "成交均價")
DECISION_KEYS = ("作成年月", "最後一筆成交日", "筆數", "當時要求筆數", "平均%", "標準差%", "單邊95%上限%", "結論")
OUT_COLS = ["日期", "標的類別", "買賣", "整股或零股", "對開盤價差%", "對當下整股價差%", "時間分段"]
BINS = [(9 * 3600, 9 * 3600 + 300, "09:00-09:05"), (9 * 3600 + 300, 9 * 3600 + 600, "09:05-09:10"), (9 * 3600 + 600, 9 * 3600 + 1800, "09:10-09:30"),
        (9 * 3600 + 1800, 13 * 3600 + 1801, "09:30-13:30"), (13 * 3600 + 1801, 15 * 3600, "盤後")]


def n_required(sd, delta=HIGH - MID, za=Z_A, zb=Z_B):
    return math.ceil(((za + zb) * sd / delta) ** 2 - 1e-9)


def num(s):
    s = str(s or "").replace(",", "").strip()
    if not s: return None
    try: v = float(s)
    except ValueError: return math.nan
    return v if math.isfinite(v) else math.nan


def time_bin(s):
    s = str(s or "").strip()
    if not s: return "沒填"
    m = re.match(r"(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)", s)          # 分批寫「第一筆～最後一筆」時取第一筆
    if not m or int(m[2]) > 59 or int(m[3] or 0) > 59: return "看不懂"
    t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0)
    return next((b for lo, hi, b in BINS if lo <= t < hi), "看不懂")


def convert(path):
    """回傳（逐筆列, 計數, 提醒）。提醒只含列號與欄名。"""
    out, notes, cnt = [], [], dict(沒成交=0, 暫估=0, 填錯=0)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh); cols = rd.fieldnames or []
        miss = [c for c in NEED if c not in cols]; oc = next((c for c in OPEN_NAMES if c in cols), None)
        if oc is None: miss.append("當日整股開盤價")
        if miss: raise SystemExit("成交紀錄少了欄位：" + "、".join(miss))
        for i, r in enumerate(rd, start=2):
            code, d0 = (r["代號"] or "").strip(), (r["日期"] or "").strip()
            if (not code and not d0) or code.startswith(("範例", "#")) or d0.startswith(("範例", "#")): continue
            def bad(c): notes.append(f"第 {i} 列「{c}」看不懂或不合理"); cnt["填錯"] += 1
            m = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", d0); side = (r["買賣"] or "").strip(); kind = (r["整股或零股"] or "").strip()
            if not m: bad("日期"); continue
            if side not in ("買", "賣"): bad("買賣"); continue
            if kind != "整股" and "零" not in kind: bad("整股或零股"); continue
            n = num(r["成交股數"])
            if n is None or not n >= 0: bad("成交股數"); continue
            if n == 0: cnt["沒成交"] += 1; continue
            if any(w in (r.get("備註") or "") + (r.get("價格來源") or "") for w in PROVISIONAL): cnt["暫估"] += 1; continue
            px, op, now = num(r["成交均價"]), num(r[oc]), num(r.get("成交當下整股價"))
            if px is None or not px > 0: bad("成交均價"); continue
            def diff(base, name):
                if base is None: return None
                if not base > 0 or abs(px / base - 1) * 100 > MAX_DIFF: bad(name); return None
                return round((px / base - 1) * 100, 2) + 0.0
            out.append({"日期": f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}", "標的類別": "0050" if code == "0050" else "個股", "買賣": side,
                        "整股或零股": "整股" if kind == "整股" else "零股", "對開盤價差%": diff(op, oc), "對當下整股價差%": diff(now, "成交當下整股價"),
                        "時間分段": time_bin(r.get("成交時間"))})
    return out, cnt, notes


def progress(x):
    """x＝個股零股買進的對當下整股價差%。回傳 dict（n、平均、σ、要求筆數、還差、σ 來源）。不下結論。"""
    n = len(x); sd = statistics.stdev(x) if n >= 2 else None; use_real = n >= MIN_N_SD
    need = max(MIN_N_SD, n_required(sd)) if use_real else n_required(max(SD_PROXY))
    return dict(n=n, mean=statistics.fmean(x) if n else None, sd=sd, need=need, left=max(need - n, 0), src="實際紀錄的 σ" if use_real else f"S153 盤後代理 σ＝{max(SD_PROXY)}%")


def target(rows):
    """主要統計的 [(日期, 差%)]，依日期排序。"""
    return sorted((r["日期"], r["對當下整股價差%"]) for r in rows if (r["標的類別"], r["整股或零股"], r["買賣"]) == ("個股", "零股", "買") and r["對當下整股價差%"] is not None)


def first_decision(dx):
    """從頭逐日累積（同一天整天一起算），第一次達到當時要求筆數的那一天下結論；還沒達到回傳 None。"""
    for d in sorted({d for d, _ in dx}):
        p = progress([v for e, v in dx if e <= d])
        if p["left"]: continue
        up = p["mean"] + Z_A * p["sd"] / math.sqrt(p["n"])
        return {"作成年月": d[:7], "最後一筆成交日": d, "筆數": p["n"], "當時要求筆數": p["need"], "平均%": round(p["mean"], 4), "標準差%": round(p["sd"], 4), "單邊95%上限%": round(up, 4),
                "結論": f"可以排除「貴 {HIGH}%」" if up < HIGH else f"不能排除「貴 {HIGH}%」"}
    return None


def settle(path, dx):
    """有紀錄就照紀錄（事後補資料也不改）；沒有才算，達標時寫入一次。回傳（正式結論或 None, 提醒）。"""
    now = first_decision(dx)
    if not os.path.exists(path):
        if now:
            with open(path, "x", encoding="utf-8") as fh: json.dump(now, fh, ensure_ascii=False, indent=1)
        return now, []
    try:
        with open(path, encoding="utf-8") as fh: old = json.load(fh)
        ok = isinstance(old, dict) and set(old) == set(DECISION_KEYS)
    except ValueError: ok = False
    if not ok: raise SystemExit("正式結論紀錄檔讀不懂，先查清楚，不要刪掉重算：fill_cost_decision.json")
    return old, ([] if old == now else ["作成正式結論以後，那段期間的紀錄被補過或改過；正式結論照原紀錄，不改"])


def report(rows, cnt, notes, dec=None):
    f = lambda v: "—" if v is None else f"{v:+.2f}%"
    L = ["實際成交成本：累積報表（只有比例與筆數）", "",
         f"可用 {len(rows)} 筆；不列入：沒成交 {cnt['沒成交']}、暫估價 {cnt['暫估']}；有欄位填錯 {cnt['填錯']} 處",
         f"日期範圍：{min(r['日期'] for r in rows)}～{max(r['日期'] for r in rows)}" if rows else "日期範圍：—", "",
         "一、平均差多少（買進正的＝吃虧；賣出負的＝吃虧）", "標的  類別  買賣   對開盤價（筆數、平均）   對成交當下整股價（筆數、平均）"]
    for t in ("個股", "0050"):
        for k in ("整股", "零股"):
            for s in ("買", "賣"):
                g = [r for r in rows if (r["標的類別"], r["整股或零股"], r["買賣"]) == (t, k, s)]
                if not g: continue
                a, b = ([r[c] for r in g if r[c] is not None] for c in ("對開盤價差%", "對當下整股價差%"))
                L.append(f"{t}  {k}  {s}   {len(a):>4} 筆 {f(statistics.fmean(a) if a else None)}   {len(b):>4} 筆 {f(statistics.fmean(b) if b else None)}")
    odd = [r for r in rows if r["標的類別"] == "個股" and r["整股或零股"] == "零股" and r["買賣"] == "買"]
    x = [v for _, v in target(rows)]; p = progress(x)
    L += ["", "二、離能分辨「零股貴 0.3%」和「貴 0.6%」還差幾筆（只算個股零股買進）",
          f"目前 {p['n']} 筆；平均 {f(p['mean'])}；單筆標準差 {'—' if p['sd'] is None else format(p['sd'], '.2f') + '%'}", *([f"需要 {p['need']} 筆（{p['src']}）；還差 {p['left']} 筆", "還沒有正式結論；筆數沒滿以前，現在的平均不能拿來下結論"] if dec is None else
            [f"正式結論已於 {dec['作成年月']} 作成，不再改：{dec['結論']}", f"  當時 {dec['筆數']} 筆（要求 {dec['當時要求筆數']} 筆），平均 {dec['平均%']:+.2f}%，單邊 95% 上限 {dec['單邊95%上限%']:.2f}%", "  上一行「目前」的數字只供參考，不是新的結論"]),
          f"公式：n＝(({Z_A}＋{Z_B})×σ÷{HIGH - MID:.2f})²；σ＝{SD_PROXY[0]}% 要 {n_required(SD_PROXY[0])} 筆，σ＝{SD_PROXY[1]}% 要 {n_required(SD_PROXY[1])} 筆",
          f"另有 {len(odd) - len(x)} 筆零股買進沒有可用的「成交當下整股價」，沒有算進來", "", "三、個股零股買進的成交時間分段"]
    for b in [b[2] for b in BINS] + ["沒填", "看不懂"]:
        c = sum(r["時間分段"] == b for r in odd)
        if c: L.append(f"{b}：{c} 筆")
    if notes: L += ["", "請核對"] + notes
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--fills", required=True); ap.add_argument("--out", required=True); a = ap.parse_args(argv)
    if not os.path.isfile(a.fills): raise SystemExit("找不到成交紀錄檔")
    rows, cnt, notes = convert(a.fills); os.makedirs(a.out, exist_ok=True)
    dec, more = settle(os.path.join(a.out, "fill_cost_decision.json"), target(rows)); rep = report(rows, cnt, notes + more, dec)
    with open(os.path.join(a.out, "fill_ratios.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, OUT_COLS, lineterminator="\n"); w.writeheader()
        for r in sorted(rows, key=lambda r: [str(r[c]) for c in OUT_COLS]):       # 固定排序，不留原檔順序
            w.writerow({c: "" if r[c] is None else (f"{r[c]:.2f}" if c.endswith("%") else r[c]) for c in OUT_COLS})
    with open(os.path.join(a.out, "fill_cost_report.txt"), "w", encoding="utf-8") as fh: fh.write(rep)
    print(rep, end=""); return 0


if __name__ == "__main__":
    sys.exit(main())
