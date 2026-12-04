#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# owner_orders.py／owner_fills.py 的單元測試（不需要日 K 資料；只需要 numpy／pandas 是因為有一項比對 make_list.tick）。
#   python3 -I -B xq_scripts/site/test_owner_tools.py
# 1. 漲跌停、跳動單位、掛單價：owner_orders 用的（＝monthly_rebalance.limit_prices）對「用整數（分）獨立重算」與手算的已知價位。
# 2. owner_fills：造一小份成交紀錄，逐元核對現金、持股、平均成本、已實現損益、差%，以及錯誤輸入會被擋下。
import contextlib, csv, importlib.util, io, json, os, sys, tempfile, shutil
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path=None):
    sp = importlib.util.spec_from_file_location(name, path or os.path.join(HERE, name + ".py")); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


OO = load("owner_orders"); OF = load("owner_fills"); MR = load("monthly_rebalance")
FAIL = []


def ok(cond, msg):
    print(("  通過 " if cond else "  失敗 ") + msg)
    if not cond: FAIL.append(msg)


# ---- 獨立算法：全部用分數，不用浮點
def tick_x(p, etf):                      # p：Fraction（元）
    if etf: return Fraction(1, 100) if p < 50 else Fraction(5, 100)
    for hi, t in ((10, Fraction(1, 100)), (50, Fraction(5, 100)), (100, Fraction(1, 10)), (500, Fraction(1, 2)), (1000, Fraction(1))):
        if p < hi: return t
    return Fraction(5)


def limits_x(ref, etf):
    r = Fraction(str(ref)); up = r * Fraction(11, 10); dn = r * Fraction(9, 10)
    t = tick_x(up, etf); lu = (up // t) * t                       # 漲停：往下取到跳動點
    t = tick_x(dn, etf); ld = -((-dn) // t) * t                   # 跌停：往上取到跳動點
    b = lu - (tick_x(lu - Fraction(1, 10 ** 6), etf))             # 漲停價下一檔：用「比漲停低一點」那一級的跳動單位
    s = ld + tick_x(ld, etf)                                      # 跌停價上一檔：用跌停價所在那一級的跳動單位
    return tuple(float(x) for x in (lu, ld, b, s))


def test_limits():
    print("一、漲跌停／跳動單位／掛單價")
    ok(OO.limit_prices is OO.MR.limit_prices and OO.tick_of is OO.MR.tick_of and os.path.samefile(OO.MR.__file__, os.path.join(HERE, "monthly_rebalance.py")),
       "owner_orders 沒有另寫一份：直接用 monthly_rebalance.py 的 limit_prices／tick_of")
    known = [  # (參考價, ETF, 漲停, 跌停, 買掛單, 賣掛單)：手算
        (139.5, False, 153.0, 126.0, 152.5, 126.5), (58.1, False, 63.9, 52.3, 63.8, 52.4), (92.4, True, 101.6, 83.2, 101.55, 83.25),
        (9.5, False, 10.45, 8.55, 10.4, 8.56), (9.09, False, 9.99, 8.19, 9.98, 8.2), (45.5, False, 50.0, 40.95, 49.95, 41.0),
        (91.0, False, 100.0, 81.9, 99.9, 82.0), (455.0, False, 500.0, 409.5, 499.5, 410.0), (910.0, False, 1000.0, 819.0, 999.0, 820.0),
        (1000.0, False, 1100.0, 900.0, 1095.0, 901.0), (1111.5, False, 1220.0, 1005.0, 1215.0, 1010.0), (111.0, False, 122.0, 99.9, 121.5, 100.0),
        (45.5, True, 50.05, 40.95, 50.0, 40.96), (55.5, True, 61.05, 49.95, 61.0, 49.96), (65.7, False, 72.2, 59.2, 72.1, 59.3), (99.2, True, 109.1, 89.3, 109.05, 89.35)]
    bad = [(k, OO.limit_prices(k[0], k[1])) for k in known if tuple(OO.limit_prices(k[0], k[1])) != k[2:]]
    ok(not bad, f"手算的 {len(known)} 個價位全部相同" + (f"；不同：{bad}" if bad else ""))
    n = 0; diff = []
    for etf in (False, True):
        refs = [round(1 + i * 0.01, 2) for i in range(0, 5000)] + [round(50 + i * 0.05, 2) for i in range(0, 1100)] + [round(100 + i * 0.5, 1) for i in range(0, 1900)] + [1000 + i * 5 for i in range(0, 400)]
        for r in refs:
            if r != round(r / MR.tick_of(r, etf)) * MR.tick_of(r, etf) and abs(r - round(r / MR.tick_of(r, etf)) * MR.tick_of(r, etf)) > 1e-9: continue   # 只測落在跳動點上的參考價
            n += 1
            if tuple(OO.limit_prices(r, etf)) != limits_x(r, etf): diff.append((r, etf, OO.limit_prices(r, etf), limits_x(r, etf)))
    ok(not diff, f"對獨立的分數算法：{n:,} 個參考價（個股＋ETF 級距）全部相同" + (f"；不同 {len(diff)} 個，例 {diff[:3]}" if diff else ""))
    try:
        import numpy as np
        ML = load("make_list", MR.ML_DEFAULT)
        ps = [0.5, 9.99, 10, 49.95, 50, 99.9, 100, 499.5, 500, 999, 1000, 2500]
        ok(all(abs(float(ML.tick(p)) - MR.tick_of(p, False)) < 1e-12 for p in ps) and all(ML.etf_tick(p) == MR.tick_of(p, True) for p in ps), "跳動單位和名單產生器 make_list.tick／etf_tick 在級距邊界相同")
    except Exception as e:
        print(f"  略過 make_list.tick 比對（{type(e).__name__}: {e}）")


def write_csv(p, cols, rows):
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)


def run_fills(d, expect_fail=False):
    try:
        with contextlib.redirect_stdout(io.StringIO()): OF.main(["--state-dir", d])
        return None
    except SystemExit as e:
        if not expect_fail: raise
        return str(e)


def test_fills():
    print("二、owner_fills 記帳")
    d = tempfile.mkdtemp(prefix="owner_test_")
    try:
        json.dump({"現金": 1000000, "底倉股數": None, "截至": "t0"}, open(os.path.join(d, "account_init.json"), "w"))
        os.makedirs(os.path.join(d, "orders"))
        json.dump({"訊號日": "2026-12-11", "換股後底倉股數": 2900}, open(os.path.join(d, "orders", "owner_orders_2026-12.json"), "w"))
        rows = [["2026-12-14", "1111", "買", "整股", 110, 1000, 100, 143, 0, 100, ""],
                ["2026-12-14", "1111", "買", "零股", 110, 500, 100.3, 71, 0, 100, ""],
                ["2026-12-14", "2222", "買", "整股", 55, 0, "", "", "", 50, "開盤漲停刪單"],
                ["2026-12-14", "0050", "買", "整股", 109.05, 3000, 99, 423, 0, 99, ""],
                ["範例", "範例代號", "買", "整股", 1, 1, 1, 1, 1, 1, "這列要被略過"],
                ["2027-01-13", "1111", "賣", "整股", 99, 1000, 120, 171, 360, 121, ""],
                ["2027-01-13", "1111", "賣", "零股", 99, 200, 119, 34, 71, 121, ""]]
        write_csv(os.path.join(d, "fill_log.csv"), OF.FILL_COLS, rows)
        write_csv(os.path.join(d, "cash_events.csv"), OF.EVENT_COLS, [["2026-12-30", "現金股利", "0050", 3000, "", ""], ["2027-01-05", "股數調整", "1111", "", 150, "配股 10%"]])
        run_fills(d)
        A = json.load(open(os.path.join(d, "account.json"), encoding="utf-8")); H = {r["代號"]: r for r in csv.DictReader(open(os.path.join(d, "holdings.csv"), encoding="utf-8"))}
        # 手算：買 1111 1000×100+143＝100,143；500×100.3+71＝50,221 → 1500 股、成本 150,364；0050 3000×99+423＝297,423；現金＝1,000,000−100,143−50,221−297,423＝552,213
        # 12/30 股利 +3,000；1/5 配股 +150 → 1650 股、成本 150,364。1/13 賣 1000：淨 120,000−171−360＝119,469，沖成本 150,364×1000/1650＝91,129.70；
        # 賣 200：淨 23,800−34−71＝23,695，沖成本（150,364−91,129.70）×200/650＝18,225.94。現金＝552,213+3,000+119,469+23,695＝698,377
        c1 = 150364 * 1000 / 1650; c2 = (150364 - c1) * 200 / 650
        ok(abs(A["現金"] - 698377) < 0.01, f"現金 {A['現金']:,.2f}＝手算 698,377")
        ok(H["1111"]["股數"] == "450" and abs(float(H["1111"]["總成本"]) - (150364 - c1 - c2)) < 0.01, f"1111 剩 450 股、成本 {float(H['1111']['總成本']):,.2f}＝手算 {150364 - c1 - c2:,.2f}")
        ok(H["0050"]["股數"] == "3000" and abs(float(H["0050"]["總成本"]) - 297423) < 0.01 and "2222" not in H, "0050 3,000 股成本 297,423；沒成交的 2222 不在持股")
        ok(abs(A["已實現損益"] - ((119469 - c1) + (23695 - c2))) < 0.01, f"已實現損益 {A['已實現損益']:,.2f}＝手算 {(119469 - c1) + (23695 - c2):,.2f}")
        ok(A["底倉股數"] == 2900 and A["截至"] == "2027-01-13", "底倉取下單表的 2,900 股；截至日＝最後一筆")
        S = list(csv.DictReader(open(os.path.join(d, "fill_stats.csv"), encoding="utf-8-sig")))
        ok(len(S) == 6, "範例列略過，逐筆 6 列")
        g = lambda i, k: float(S[i][k])
        ok(abs(g(0, "不利差%")) < 1e-9 and abs(g(1, "不利差%") - 0.3) < 1e-6, "買進：整股照開盤 0%、零股貴 0.3% → 不利差 +0.3%")
        ok(abs(g(4, "不利差%") - (1 - 120 / 121) * 100) < 1e-3 and abs(g(5, "不利差%") - (1 - 119 / 121) * 100) < 1e-3, "賣出：成交比開盤低 → 不利差為正（0.826%、1.653%）")
        rep = open(os.path.join(d, "fill_report.txt"), encoding="utf-8").read()
        ok("零股金額加權不利差" in rep and "整股金額加權不利差" in rep and "沒成交的委託" in rep, "報告有整股／零股分開統計與沒成交清單")
        before = open(os.path.join(d, "account.json"), encoding="utf-8").read(); run_fills(d)
        ok(before == open(os.path.join(d, "account.json"), encoding="utf-8").read(), "重跑一次結果完全相同（從起始狀態重算，不會重複累加）")
        # 錯誤輸入
        write_csv(os.path.join(d, "fill_log.csv"), OF.FILL_COLS, rows + [["2027-01-14", "0050", "賣", "整股", 90, 4000, 100, 100, 100, 100, ""]])
        ok("帳上只有" in (run_fills(d, True) or ""), "賣超過持有股數會停下來")
        write_csv(os.path.join(d, "fill_log.csv"), OF.FILL_COLS, rows + [["2027-01-14", "3333", "買", "整股", 900, 1000, 800, 1140, 0, 800, ""]])
        ok("現金變成負的" in (run_fills(d, True) or ""), "現金變負會停下來、不寫檔")
        ok(before == open(os.path.join(d, "account.json"), encoding="utf-8").read(), "停下來時帳戶狀態檔沒有被改")
        write_csv(os.path.join(d, "fill_log.csv"), OF.FILL_COLS, [["2026-12-14", "1111", "買進", "整股", 110, 1000, 100, 143, 0, 100, ""]])
        ok("買賣" in (run_fills(d, True) or ""), "買賣欄填錯會停下來")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_account_reader():
    print("三、owner_orders 讀帳戶狀態")
    A = OO.read_account(os.path.join(HERE, "state", "owner"))
    ok(A["cash"] > 0 and isinstance(A["hold"], dict), f"正式 state/owner 讀得到（現金 {A['cash']:,.0f}、持股 {len(A['hold'])} 檔）")
    d = tempfile.mkdtemp(prefix="owner_test_")
    try:
        json.dump({"現金": 5000, "底倉股數": 100}, open(os.path.join(d, "account.json"), "w"))
        write_csv(os.path.join(d, "holdings.csv"), ["代號", "股數", "總成本", "平均成本"], [["2330", "1,500", 900000, 600], ["0050", 300, 30000, 100]])
        A = OO.read_account(d)
        ok(A["hold"] == {"2330": 1500, "0050": 300} and A["base"] == 100 and A["cash"] == 5000, "持股、底倉、現金讀取正確（股數有千分位也可以）")
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_limits(); test_fills(); test_account_reader()
    print("\n結果：" + ("全部通過" if not FAIL else f"{len(FAIL)} 項失敗：" + "；".join(FAIL)))
    sys.exit(1 if FAIL else 0)
