#!/usr/bin/env python3
# 網站「本月排名前 20」補「進榜當天價格」與「到現在的漲跌」（D-517 ①）。接在 build_site_data.py（每日清單第 5 步）之後跑。
# 用法：python3 -I -B xq_scripts/site/make_top20_perf.py <當月名單 json（空倉版）> <網站資料夾 data> <官方日 K 倉庫> [--twt49u <除權息封存>]
# 讀：名單 json（出名單日、前 20 名、入選）、data/top20.json、官方日 K 倉庫的每日行情與除權息／減資／分割檔。不讀任何帳戶檔，不連網。
# 寫：只改 data/top20.json。原有各列的原有欄位一個都不動，只在後面加欄位；最後加兩列對照（列別＝對照）：20 檔簡單平均、0050 同期。重跑結果相同。
# 價格一律是官方日 K 原始價，沒有還原除權息；期間有除權息、減資、分割的在「未還原」欄寫明日期與種類。
# 這是「排名上的股票後來漲跌」，不是策略績效。不比較入選與沒入選，不算 t 值、勝率、門檻（那是另一題研究，要先寫計畫；總監 12-30）。
# 有任何對不上就停，結束碼 1，不改檔：前 20 名和名單不同、出名單日收盤和官方日 K 不同、日 K 或除權息檔讀不到、0050 沒有價格。
import argparse, importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); TWT = os.path.join(HERE, "..", "..", "research", "tw_stock_selection", "raw", "twt49u", "twse-exright")
NEW = ["進榜日", "隔天開盤日", "隔天開盤", "最新收盤", "最新收盤日", "從進榜日收盤%", "從隔天開盤%", "未還原", "漲跌備註", "列別"]
NOTE = "這是排名上的股票後來的漲跌，不是策略績效：策略只買入選的，其他沒有買。只有一個月，不能當成規律。用原始收盤價算，沒有還原除權息，也沒有扣手續費、稅與滑價。平均是每檔一樣重。"
E50 = "0050"; K = ("從進榜日收盤%", "從隔天開盤%")


def stop(msg): raise SystemExit("停，沒有改檔：" + msg)


def load(name):
    p = os.path.join(HERE, name + ".py"); sp = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("list_json"); ap.add_argument("data"); ap.add_argument("tsd"); ap.add_argument("--twt49u", default=TWT); a = ap.parse_args()
    LG, LT, MR = load("ledger"), load("live_tr"), load("monthly_rebalance")
    L = json.load(open(a.list_json, encoding="utf-8")); p = os.path.join(a.data, "top20.json"); T = json.load(open(p, encoding="utf-8"))
    rows = [{k: v for k, v in r.items() if k not in NEW} for r in T["rows"] if r.get("列別") != "對照"]
    codes = [r["代號"] for r in rows]; sig = L.get("sig_date")
    if L.get("status") != "有訊號" or not rows or codes != [t["code"] for t in L["top20"]]: stop("top20.json 的股票和名單不同（先跑第 5 步，名單檔要同一份）")
    if {r["代號"] for r in rows if r["入選"] == "是"} != {t["code"] for t in L["f1"]}: stop("入選的股票和名單不同")
    last = next((m["value"] for m in T["meta"] if m["label"] == "資料最後一天"), None); days = LG.trade_days(a.tsd)
    if sig not in days or last not in days or last < sig: stop(f"日 K 沒有出名單日 {sig} 或資料最後一天 {last}")
    span = [d for d in days if sig <= d <= last]; tab = {d: LG.day_table(a.tsd, d) for d in span}
    if any(t is None for t in tab.values()): stop("日 K 讀不到：" + "、".join(d for d, t in tab.items() if t is None))
    ex = span[1] if len(span) > 1 else None                       # 下單日＝出名單日的下一個交易日；出名單日當晚還沒有，就先空著
    px = lambda d, c, k: (lambda v: v if v and v > 0 else None)((tab[d].get(c) or {}).get(k))
    want = set(codes) | {E50}; ev, cov = LT.load_events(a.tsd, sig, last, want, a.twt49u)
    if cov["unreadable"]: stop("除權息檔讀不到：" + "、".join(cov["unreadable"][:3]))
    sus = LT.suspicious_cells(a.tsd, span, want, ev, sig); short = lambda d: f"{int(d[5:7])}/{int(d[8:])}"

    def calc(c, base):
        o = px(ex, c, "open") if ex else None; note = []
        lastd = next(d for d in reversed(span) if px(d, c, "close")); cl = px(lastd, c, "close"); has = bool(ex) and lastd >= ex
        es = sorted((d, e["kind"]) for d, x in ev.items() for e in x if e["code"] == c); q = [x.split()[1] for x in sus if x.split()[0] == c]
        if ex and o is None: note.append("下單日沒有開盤價")
        if o is not None and c != E50 and all(d != ex for d, _ in es) and o >= MR.limit_prices(base, False)[0] - 1e-9: note.append("下單日開盤就漲停，買不到")
        if has and lastd != last: note.append(f"{short(last)} 沒有收盤價，用 {short(lastd)} 的")
        if ex and not has: note.append("下單日以後沒有成交")
        if q: note.append("疑似有除權息但查不到公告，待查：" + "、".join(short(d) for d in q))
        return {"進榜日": sig, "隔天開盤日": ex, "隔天開盤": o, "最新收盤": cl if has else None, "最新收盤日": lastd if has else None,
                K[0]: (cl / base - 1) * 100 if has else None, K[1]: (cl / o - 1) * 100 if has and o else None,
                "未還原": "、".join(f"{short(d)} {k}" for d, k in es), "漲跌備註": "；".join(note), "列別": "個股"}

    P = []
    for r in rows:
        s = px(sig, r["代號"], "close")
        if s is None or r["收盤"] is None or abs(s - r["收盤"]) > 1e-9: stop(f"{r['代號']} 出名單日收盤：名單 {r['收盤']}、官方日 K {s}")
        P.append(calc(r["代號"], s))
    b0 = px(sig, E50, "close")
    if b0 is None: stop("0050 出名單日沒有收盤價")
    B = calc(E50, b0); blank = {k: None for k in rows[0]}
    if ex and (B[K[0]] is None or B[K[1]] is None): stop("0050 的價格不齊")
    m20 = dict(blank, 代號="平均", 名稱=f"{len(rows)} 檔簡單平均", 入選="", **{k: None for k in NEW}); m20.update(進榜日=sig, 隔天開盤日=ex, 最新收盤日=last if ex else None, 未還原="", 列別="對照"); miss = []
    for k in K:
        v = [q[k] for q in P if q[k] is not None]; m20[k] = sum(v) / len(v) if v else None
        if ex and len(v) != len(P): miss.append(f"{k[:-1]}只有 {len(v)} 檔算得出來")
    m20["漲跌備註"] = "；".join(miss)
    tail = [m20, dict(blank, 代號=E50, 名稱="0050 同期", 收盤=b0, 入選="", **dict(B, 列別="對照"))]
    out = [dict(r, **q) for r, q in zip(rows, P)] + tail
    for r in out:
        for k in K:
            if r[k] is not None: r[k] = round(r[k], 4)      # 留四位，頁面顯示一位時才不會重複四捨五入
    meta = [m for m in T["meta"] if m["label"] not in ("漲跌說明", "漲跌期間", "漲跌產生程式", "漲跌警告")]
    meta += [{"label": "漲跌說明", "value": NOTE}, {"label": "漲跌期間", "value": f"進榜日 {sig} 收盤、下單日 {ex or '還沒到'} 開盤 → {last} 收盤"}, {"label": "漲跌產生程式", "value": "make_top20_perf.py"}]
    if sus: meta.append({"label": "漲跌警告", "value": "疑似除權息待查：" + "、".join(sus), "warning": True})
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump({"rows": out, "meta": meta}, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)
    f = lambda v: "—" if v is None else f"{v:+.2f}%"
    print(f"出名單日 {sig}、下單日 {ex}、最新 {last}")
    for r in tail: print(f"{r['名稱']}：從進榜日收盤 {f(r[K[0]])}、從隔天開盤 {f(r[K[1]])}" + (f"（{r['漲跌備註']}）" if r["漲跌備註"] else ""))
    print("期間有除權息、減資或分割（未還原）：" + ("；".join(f"{r['代號']} {r['未還原']}" for r in out if r["未還原"]) or "沒有")); print("待查：" + ("、".join(sus) or "沒有"))


if __name__ == "__main__": main()
