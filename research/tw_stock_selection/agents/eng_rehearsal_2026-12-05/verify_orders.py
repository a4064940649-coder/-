#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# EXEC-1205 預演用：獨立重算產品擁有者下單表（股數、整張＋零股、漲跌停、掛單價、金額），逐檔和 owner_orders.py 的輸出比對。
# 刻意不 import make_list.py／monthly_rebalance.py／owner_orders.py：
#   - 收盤價自己從官方日 K 倉庫的 git 物件讀（data/universe/daily/<日>.csv），不用下單表上的「參考價」；
#   - 全部用分數（fractions.Fraction）做精確運算，不用浮點數；
#   - 規則照文件寫的重做一次：state/README.md「跨月銜接」成本口徑、「產品擁有者實際帳戶流程」、order_guide_1214.txt 三之 2。
# 只有「買哪幾檔、順序」取自下單表（那是選股結果，不在這支程式的核對範圍）。只讀、不寫任何檔、不連網。
# 用法：python3 -I -B verify_orders.py <owner_orders_*.json> <官方日K倉庫> <訊號日 YYYY-MM-DD> [本金=1000000] [緩衝=0.97]
import csv, io, json, os, subprocess, sys
from fractions import Fraction as F

E50 = "0050"
FEE = F(1425, 1000000) * F(28, 100)       # 手續費 0.1425% × 0.28
MINFEE = F(20)
SLIP = F(3, 1000)                         # 每邊 0.3% 滑價
SAT_W, SLOTS, SWEEP_MIN, MIN_FRAC = F(70, 100), 10, F(20000), F(1, 2)


def stock_tick(p):
    """個股跳動單位（證交所級距）。"""
    for hi, t in ((10, "0.01"), (50, "0.05"), (100, "0.1"), (500, "0.5"), (1000, "1")):
        if p < hi: return F(t)
    return F(5)


def etf_tick(p):
    return F("0.01") if p < 50 else F("0.05")


def floor_to(x, t):
    return (x // t) * t


def ceil_to(x, t):
    return -((-x) // t) * t


def limit_up(ref, tk):
    """漲停價＝參考價 × 1.10 往下取到跳動單位（級距看取整後落在哪一級；跨級距時重取一次）。"""
    raw = ref * F(110, 100); p = floor_to(raw, tk(raw))
    return floor_to(raw, tk(p)) if tk(p) != tk(raw) else p


def limit_down(ref, tk):
    """跌停價＝參考價 × 0.90 往上取到跳動單位。"""
    raw = ref * F(90, 100); p = ceil_to(raw, tk(raw))
    return ceil_to(raw, tk(p)) if tk(p) != tk(raw) else p


def one_tick_below(p, tk):
    """比 p 低一檔：用「p 下方」那個級距的跳動單位。"""
    eps = F(1, 1000)
    return p - tk(p - eps)


def one_tick_above(p, tk):
    return p + tk(p)


def read_closes(tsd, day):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="protocol.allow", GIT_CONFIG_VALUE_0="never")
    r = subprocess.run(["git", "-C", tsd, "show", f"HEAD:data/universe/daily/{day}.csv"], capture_output=True, env=env)
    if r.returncode != 0: raise SystemExit(f"讀不到官方日 K {day}：{r.stderr.decode()[:200]}")
    out = {}
    for row in csv.DictReader(io.StringIO(r.stdout.decode("utf-8-sig"))):
        c = row.get("stock_id") or row.get("code"); px = (row.get("close") or "").strip()
        if c and px:
            try: out[c] = (F(px), row.get("name", ""))
            except (ValueError, ZeroDivisionError): pass
    return out


def main():
    jp, tsd, day = sys.argv[1:4]
    capital = F(sys.argv[4]) if len(sys.argv) > 4 else F(1000000)
    buffer = F(sys.argv[5]) if len(sys.argv) > 5 else F(97, 100)
    J = json.load(open(jp, encoding="utf-8"))
    rows = [r for r in J["下單表"] if r["動作"] == "買進"]
    if any(r["動作"] != "買進" for r in J["下單表"]): raise SystemExit("這支核對程式只處理空手（只有買進）的下單表")
    if J["訊號日"] != day: raise SystemExit(f"下單表訊號日 {J['訊號日']} 和指定的 {day} 不同")
    px = read_closes(tsd, day)
    invest = capital * buffer                       # 投入計算的總資產
    reserve = capital - invest
    unit = invest * SAT_W / SLOTS                   # 新開始：衛星 70% ÷ 10 檔
    cash = invest
    mine = []
    for r in rows:
        if r["代號"] == E50: continue
        o, name = px[r["代號"]]
        est = o * (1 + SLIP) + stock_tick(o) / 2    # 估計買價＝收盤 ×(1＋0.3%)＋半個跳動點
        budget = min(unit, cash)
        sh = int(budget // (est * (1 + FEE)))
        fee = max(MINFEE, sh * est * FEE) if sh else F(0)
        while sh > 0 and sh * est + fee > cash:
            sh -= 1; fee = max(MINFEE, sh * est * FEE) if sh else F(0)
        if sh <= 0 or sh * o < MIN_FRAC * unit: raise SystemExit(f"{r['代號']} 照規則不該買（金額不到目標一半），但下單表有買")
        cash -= sh * est + fee
        mine.append((r["代號"], sh, o, stock_tick))
    p50, _ = px[E50]
    e50_rows = [r for r in rows if r["代號"] == E50]
    if cash >= SWEEP_MIN:
        est50 = p50 + etf_tick(p50) / 2             # 0050 只算半個跳動點
        add = int((cash - max(MINFEE, cash * FEE)) // (est50 * (1 + FEE)))
        cash -= add * est50 + max(MINFEE, add * p50 * FEE)
        mine.append((E50, add, p50, etf_tick))
    elif e50_rows: raise SystemExit("剩餘現金不到 2 萬，照規則不買 0050，但下單表有買")
    if [m[0] for m in mine] != [r["代號"] for r in rows]: raise SystemExit(f"檔數或順序不同：我算 {[m[0] for m in mine]}，下單表 {[r['代號'] for r in rows]}")
    ok_all = True
    print(f"獨立重算（本金 {float(capital):,.0f}、緩衝 {float(buffer)}：投入 {float(invest):,.0f}、每檔目標 {float(unit):,.0f}；收盤價取自官方日 K {day}）")
    print("代號   項目        我算的        下單表     結果")
    for (code, sh, o, tk), r in zip(mine, rows):
        lu = limit_up(o, tk); ld = limit_down(o, tk); bid = one_tick_below(lu, tk)
        chk = [("股數", sh, r["股數"]), ("整張數", sh // 1000, r["整張數"]), ("零股數", sh % 1000, r["零股數"]), ("參考價", o, F(str(r["參考價"]))),
               ("漲停價", lu, F(str(r["漲停價"]))), ("跌停價", ld, F(str(r["跌停價"]))), ("掛單價", bid, F(str(r["掛單價"]))),
               ("約金額", round(sh * o), r["約金額"]), ("掛單價金額", round(sh * bid), r["掛單價金額"])]
        bad = [k for k, a, b in chk if F(a) != F(b)]
        ok_all &= not bad
        for k, a, b in chk:
            print(f"{code:<6} {k:<8} {float(a):>12,.2f} {float(b):>12,.2f}   {'相同' if F(a) == F(b) else '不同！'}")
        print(f"{code:<6} → {'全部相同' if not bad else '不同：' + '、'.join(bad)}　（{sh // 1000} 張 {sh % 1000} 股；掛 {float(bid):g}）")
    S = J["合計"]
    left = cash + reserve
    tot = [("每檔目標金額", unit, F(str(S["每檔目標金額"]))), ("買進約金額", sum(round(m[1] * m[2]) for m in mine), S["買進約金額"]),
           ("預估現金剩餘(元,四捨五入)", round(left), round(S["預估現金剩餘"])), ("其中保留緩衝(元)", round(reserve), round(S["其中保留緩衝"])),
           ("換股後0050股數", mine[-1][1] if mine[-1][0] == E50 else 0, round(S["換股後0050股數"]))]
    for k, a, b in tot:
        same = F(a) == F(b); ok_all &= same
        print(f"合計   {k}：我算 {float(a):,.2f}、下單表 {float(b):,.2f} → {'相同' if same else '不同！'}")
    worst = sum(round(m[1] * one_tick_below(limit_up(m[2], m[3]), m[3])) for m in mine)
    same = worst == S["買進掛單價金額_最壞"]; ok_all &= same
    print(f"合計   買進掛單價金額（最壞）：我算 {worst:,}、下單表 {S['買進掛單價金額_最壞']:,} → {'相同' if same else '不同！'}")
    print(f"精確的預估現金剩餘（分數運算）＝{float(left):,.4f} 元；現金{'不為負' if left >= 0 else '為負！'}")
    print("【逐檔核對通過】" if ok_all else "【核對不通過】")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
