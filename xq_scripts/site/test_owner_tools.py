#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# owner_orders.py／owner_fills.py 的單元測試（不需要日 K 資料；只需要 numpy／pandas 是因為有一項比對 make_list.tick）。
#   python3 -I -B xq_scripts/site/test_owner_tools.py
# 1. 漲跌停、跳動單位、掛單價：owner_orders 用的（＝monthly_rebalance.limit_prices）對「用整數（分）獨立重算」與手算的已知價位。
# 2. owner_fills：造一小份成交紀錄，逐元核對現金、持股、平均成本、已實現損益、差%，以及錯誤輸入會被擋下。
# 4. owner_events（EXEC-1204b）：沙盒裡造事件封存，核對沒有事件／現金股利／配股／分割／已記帳／未來事件，且不會寫 cash_events.csv。
# 5. owner_fills 沒成交提醒（EXEC-1204b）：賣單未成交（隔天掛單價）、買單未成交（錢留現金）、交割現金不足的估算。
import contextlib, csv, gzip, hashlib, importlib.util, io, json, os, sys, tempfile, shutil
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path=None):
    sp = importlib.util.spec_from_file_location(name, path or os.path.join(HERE, name + ".py")); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


OO = load("owner_orders"); OF = load("owner_fills"); MR = load("monthly_rebalance"); OE = load("owner_events")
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


def make_raw(root, twt, e50=(), reduce=()):
    """沙盒事件封存（和正式 raw/ 同樣的資料夾與欄位）。"""
    by = {}
    for r in twt: by.setdefault(r[0][:7], []).append(r)
    for ym, rows in by.items():
        d = os.path.join(root, "twt49u", "twse-exright", ym[:4]); os.makedirs(d, exist_ok=True)
        with gzip.open(os.path.join(d, ym + ".csv.gz"), "wt", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh); w.writerow(["date", "code", "prev_close", "ref_price", "value", "type"]); w.writerows(rows)
    if e50:
        os.makedirs(os.path.join(root, "e50_tr_official"), exist_ok=True)
        write_csv(os.path.join(root, "e50_tr_official", "etf_0050_events.csv"), ["date", "kind", "prev_close", "ref_price", "value", "factor", "source", "prev_close_matches_daily"], e50)
    if reduce:
        os.makedirs(os.path.join(root, "twse_reduce"), exist_ok=True)
        write_csv(os.path.join(root, "twse_reduce", "twse_reduce_events.csv"), ["date", "code", "prev_close", "ref_price", "reason"], reduce)


def test_events():
    print("四、除權息／減資／分割提醒（owner_events；沙盒事件封存）")
    d = tempfile.mkdtemp(prefix="owner_test_")
    try:
        raw = os.path.join(d, "raw"); os.makedirs(raw)
        json.dump({"現金": 1000000, "底倉股數": None, "截至": "t0"}, open(os.path.join(d, "account_init.json"), "w"))
        fp = os.path.join(d, "fill_log.csv"); ep = os.path.join(d, "cash_events.csv")
        write_csv(fp, OF.FILL_COLS, [["2026-12-14", "1111", "買", "整股", 110, 1000, 100, 143, 0, 100, ""], ["2026-12-14", "1111", "買", "零股", 110, 500, 100, 71, 0, 100, ""],
                                     ["2026-12-14", "2222", "買", "整股", 55, 2000, 50, 143, 0, 50, ""], ["2026-12-14", "0050", "買", "整股", 220, 1000, 200, 285, 0, 200, ""],
                                     ["2026-12-21", "1111", "賣", "零股", 80, 500, 95, 68, 143, 95, "除息日當天才賣，仍領得到"]])
        chk = lambda ev=(), asof="2026-12-30": OE.check(OF.read_fills(fp), OF.read_events(ep) if ev is None else list(ev), asof, None, raw)
        # (a) 沒有事件
        make_raw(raw, [["2026-12-10", "1111", 100, 97, 3, "息"], ["2026-12-23", "3333", 30, 29, 1, "息"]])
        R = chk()
        ok(not R["missing"] and not R["recorded"] and not R["upcoming"], "沒有事件：買進前（12/10）與沒持有的股票（3333）的事件都不列")
        ok("沒有。" in "\n".join(OE.render(R)) and "請另外看券商軟體" in "\n".join(OE.render(R)), "沒有事件時報告寫「沒有」，並提醒本機沒有預告表")
        ok(OE.check([], [], "2026-12-30", None, raw)["codes"] == [] and "空手" in "\n".join(OE.render(OE.check([], [], "2026-12-30", None, raw))), "空手（沒有成交紀錄）不會出錯")
        # (b) 現金股利、配股、0050 分割、減資、未來事件
        make_raw(raw, [["2026-12-10", "1111", 100, 97, 3, "息"], ["2026-12-21", "1111", 100, 95, 5, "息"], ["2026-12-22", "2222", 50, 45.4545, 4.5455, "權"],
                       ["2026-12-23", "3333", 30, 29, 1, "息"], ["2027-01-06", "1111", 96, 94, 2, "息"], ["2027-01-20", "2222", 50, 49, 1, "息"]],
                 e50=[["2026-12-28", "分割", 200, 50, "", 4, "tsd事件檔", 1]], reduce=[["2026-12-29", "2222", 40, 50, "彌補虧損"]])
        R = chk(); M = {(x["ev"]["code"], x["ev"]["date"]): x for x in R["missing"]}
        ok(len(R["missing"]) == 4 and not R["recorded"], "已發生沒記的 4 筆（1111 息、2222 權、0050 分割、2222 減資）")
        m = M[("1111", "2026-12-21")]
        ok(m["股數"] == 1500 and abs(m["est"]["現金"] - 7500) < 1e-6 and m["沒記"] == ["現金股利"], "現金股利：除息日當天賣的 500 股仍算，1,500 股 × 5 元＝7,500 元")
        m = M[("2222", "2026-12-22")]
        ok(m["est"]["股數變動"] == 200 and m["沒記"] == ["股數調整"], "配股：權值 4.5455 ÷（50 − 4.5455）＝每股 0.1 股，2,000 股 → 多 200 股")
        ok(M[("0050", "2026-12-28")]["est"]["股數變動"] == 3000, "0050 一拆四：1,000 股 → 多 3,000 股")
        ok(M[("2222", "2026-12-29")]["股數"] == 2000 and M[("2222", "2026-12-29")]["est"]["股數變動"] == -400, "減資（彌補虧損）40 → 50：2,000 股 → 少 400 股（配股還沒記，所以用 2,000 股算）")
        ok([(x["ev"]["code"], x["ev"]["date"], x["股數"]) for x in R["upcoming"]] == [("1111", "2027-01-06", 1000)] and abs(R["upcoming"][0]["est"]["現金"] - 2000) < 1e-6,
           f"未來 10 個交易日（到 {R['until']}）只列 1111 1/6 除息（目前 1,000 股 ≈ 2,000 元）；1/20 的超出範圍不列")
        txt = "\n".join(OE.render(R))
        ok(all(k in txt for k in ("1111", "2026-12-21", "現金股利", "每股 5 元", "7,500 元", "類別填「現金股利」", "類別填「股數調整」")), "白話清單有代號、日期、類型、每股金額、估算金額與怎麼記")
        # (c) 記了之後就不再提醒；金額差太多會請核對
        write_csv(ep, OF.EVENT_COLS, [["2027-01-15", "現金股利", "1111", 7342, "", "扣補充保費後"], ["2027-01-25", "股數調整", "2222", "", 200, "配股"], ["2026-12-28", "股數調整", "0050", "", 3000, "分割"]])
        R = chk(None, "2027-01-28")
        ok([(x["ev"]["code"], x["ev"]["date"]) for x in R["missing"]] == [("2222", "2026-12-29"), ("1111", "2027-01-06"), ("2222", "2027-01-20")] and len(R["recorded"]) == 3,
           "記了現金股利／配股／分割的 3 筆移到「已有紀錄」；沒記的（減資、後兩次除息）繼續提醒，一筆紀錄不會重複抵兩個事件")
        ok("請核對" not in "\n".join(OE.render(R)), "記的金額和估算差在 5% 內不囉嗦")
        write_csv(ep, OF.EVENT_COLS, [["2027-01-15", "現金股利", "1111", 750, "", "少打一個 0"]])
        ok("差超過 5%，請核對" in "\n".join(OE.render(chk(None, "2026-12-30"))), "記的金額和估算差太多會請他核對")
        # (d) 接進 owner_fills；不會動 cash_events.csv
        before = open(ep, "rb").read()
        with contextlib.redirect_stdout(io.StringIO()): OF.main(["--state-dir", d, "--asof", "2026-12-30", "--event-raw-root", raw])
        rep = open(os.path.join(d, "fill_report.txt"), encoding="utf-8").read(); er = open(os.path.join(d, "event_reminders.txt"), encoding="utf-8").read()
        ok("六、除權息／減資／分割提醒" in rep and "還沒記「股數調整」" in rep and "2222" in er and "基準日 2026-12-30" in er, "owner_fills 的報告第六節與 event_reminders.txt 都有提醒")
        ok(open(ep, "rb").read() == before and sorted(os.listdir(d)) == sorted(["raw", "account_init.json", "fill_log.csv", "cash_events.csv", "holdings.csv", "account.json", "fill_stats.csv", "fill_report.txt", "event_reminders.txt"]),
           "cash_events.csv 逐位元沒變，也沒有多寫別的檔")
        H = {r["代號"]: r for r in csv.DictReader(open(os.path.join(d, "holdings.csv"), encoding="utf-8"))}
        ok(H["2222"]["股數"] == "2000" and H["0050"]["股數"] == "1000", "提醒不會自動調整帳戶：沒記的配股、分割，持股股數不變")
        with contextlib.redirect_stdout(io.StringIO()): OE.main(["--state-dir", d, "--asof", "2026-12-30", "--raw-root", raw, "--dry-run"])
        with contextlib.redirect_stdout(io.StringIO()): OF.main(["--state-dir", d, "--no-event-check", "--dry-run"])
        ok(open(ep, "rb").read() == before, "單獨跑 owner_events、--no-event-check 都正常")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_unfilled():
    print("五、沒成交提醒（owner_fills 對照下單表）")
    d = tempfile.mkdtemp(prefix="owner_test_")
    try:
        json.dump({"現金": 300000, "底倉股數": None, "截至": "t0"}, open(os.path.join(d, "account_init.json"), "w"))
        os.makedirs(os.path.join(d, "orders")); raw = os.path.join(d, "raw"); os.makedirs(raw)
        row = lambda act, c, n, ref: {"動作": act, "代號": c, "名稱": "測試" + c, "股數": n, "整張數": n // 1000, "零股數": n % 1000, "參考價": ref}
        json.dump({"訊號日": "2026-12-11", "換股後底倉股數": 0, "合計": {"預估現金剩餘": 69000},
                   "下單表": [row("賣出", "4444", 2500, 40), row("買進", "5555", 3000, 60), row("買進", "6666", 1000, 50), row("續抱", "7777", 100, 10)]},
                  open(os.path.join(d, "orders", "owner_orders_2026-12.json"), "w"))
        old = [["2026-11-16", "4444", "買", "整股", 44, 2000, 40, 100, 0, 40, ""], ["2026-11-16", "4444", "買", "零股", 44, 500, 40, 20, 0, 40, ""]]      # 現金 300,000 − 80,100 − 20,020＝199,880
        s0 = [["2026-12-14", "4444", "賣", "整股", 36.05, 0, "", "", "", 36, "開盤跌停刪單"], ["2026-12-14", "4444", "賣", "零股", 36.05, 0, "", "", "", 36, "開盤跌停沒送"]]
        b5 = [["2026-12-14", "5555", "買", "整股", 65.9, 3000, 60, 256, 0, 60, ""]]
        b6_no = [["2026-12-14", "6666", "買", "整股", 54.9, 0, "", "", "", 55, "開盤漲停刪單"]]
        fp = os.path.join(d, "fill_log.csv")
        run = lambda: (lambda buf: (contextlib.redirect_stdout(buf).__enter__(), OF.main(["--state-dir", d, "--asof", "2026-12-14", "--event-raw-root", raw]), buf.getvalue())[2])(io.StringIO())
        # (a) 全部成交：沒有提醒項目
        write_csv(fp, OF.FILL_COLS, old + [["2026-12-14", "4444", "賣", "整股", 36.05, 2000, 39, 111, 234, 39, ""], ["2026-12-14", "4444", "賣", "零股", 36.05, 500, 39, 28, 58, 39, ""]] + b5 + [["2026-12-14", "6666", "買", "整股", 54.9, 1000, 50, 71, 0, 50, ""]])
        with contextlib.redirect_stdout(io.StringIO()): OF.main(["--state-dir", d, "--asof", "2026-12-14", "--event-raw-root", raw])
        rep = open(os.path.join(d, "fill_report.txt"), encoding="utf-8").read()
        ok("該賣沒賣到：0 檔" in rep and "該買沒買到：0 檔" in rep and "交割現金夠不夠" not in rep, "全部成交：賣、買都 0 檔，沒有交割現金警示")
        # (b) 賣單沒成交＋一檔買單沒成交：現金 199,880 − 180,256＝19,624，夠付
        write_csv(fp, OF.FILL_COLS, old + s0 + b5 + b6_no)
        with contextlib.redirect_stdout(io.StringIO()): OF.main(["--state-dir", d, "--asof", "2026-12-14", "--event-raw-root", raw])
        rep = open(os.path.join(d, "fill_report.txt"), encoding="utf-8").read()
        ok("該賣沒賣到：1 檔" in rep and "還有 2,500 股（2 張 500 股，約 100,000 元）沒賣掉" in rep and "下一個交易日開盤再掛" in rep and "跌停價再加一個跳動單位" in rep, "賣單未成交：列出 4444 還有 2,500 股沒賣、隔天再掛與掛單價算法")
        ok("該買沒買到：1 檔" in rep and "6666" in rep and "1,000 股沒買到（約 50,000 元留在現金）" in rep and "下個月的下單表會把它算進總資產重新分配" in rep and "5555 測試5555：應買" not in rep,
           "買單未成交：6666 約 50,000 元留現金、下月重新分配；有買到的 5555 不列")
        ok("買進應付 180,256 元、賣出實收 0 元" in rep and "交割後現金 19,624 元。照紀錄夠付。" in rep and "大約剩 -31,000 元，會不夠" in rep, "交割現金估算：照紀錄剩 19,624 元夠付；並提示若買單全成交會不夠（69,000 − 100,000）")
        A = json.load(open(os.path.join(d, "account.json"), encoding="utf-8")); H = {r["代號"]: r for r in csv.DictReader(open(os.path.join(d, "holdings.csv"), encoding="utf-8"))}
        ok(abs(A["現金"] - 19624) < 0.01 and H["4444"]["股數"] == "2500" and "6666" not in H, "只提醒不改帳：現金 19,624、4444 仍 2,500 股、沒買到的 6666 不在持股")
        # (c) 有官方收盤時算出隔天掛單價（和 monthly_rebalance.limit_prices 同一個函式）
        fills = OF.read_fills(fp); _, pos, _, _, daily = OF.replay(300000, fills, [])
        U = OF.unfilled(os.path.join(d, "orders"), fills, pos, daily, lambda day: {"4444": 36.0} if day == "2026-12-14" else None)
        ok(len(U["sells"]) == 1 and U["sells"][0]["下一日掛單價"] == MR.limit_prices(36.0, False)[3] == 32.45 and U["sells"][0]["跌停價"] == 32.4 and "掛單價 32.45" in "\n".join(U["lines"]),
           "隔天參考掛單價：12/14 收盤 36 → 跌停 32.4 → 掛 32.45")
        # (d) 只賣掉整張、零股沒賣；買單只買到一部分
        write_csv(fp, OF.FILL_COLS, old + [["2026-12-14", "4444", "賣", "整股", 36.05, 2000, 39, 111, 234, 39, ""], s0[1]] + [["2026-12-14", "5555", "買", "整股", 65.9, 2000, 60, 171, 0, 60, ""]] + b6_no)
        fills = OF.read_fills(fp); _, pos, _, _, daily = OF.replay(300000, fills, [])
        U = OF.unfilled(os.path.join(d, "orders"), fills, pos, daily)
        ok(U["sells"][0]["還沒賣"] == 500 and {x["代號"]: x["沒買到"] for x in U["buys"]} == {"5555": 1000, "6666": 1000}, "部分成交：4444 還有 500 股沒賣；5555、6666 各 1,000 股沒買到")
        # (e) 賣單沒成交、買單全成交 → 現金不足：先印提醒再停、不寫檔
        with contextlib.redirect_stdout(io.StringIO()):
            write_csv(fp, OF.FILL_COLS, old + s0 + b5 + b6_no); OF.main(["--state-dir", d, "--asof", "2026-12-14", "--event-raw-root", raw])
        before = open(os.path.join(d, "account.json"), encoding="utf-8").read()
        write_csv(fp, OF.FILL_COLS, old + s0 + b5 + [["2026-12-14", "6666", "買", "整股", 54.9, 1000, 50, 71, 0, 50, ""]])
        buf = io.StringIO(); err = ""
        try:
            with contextlib.redirect_stdout(buf): OF.main(["--state-dir", d, "--asof", "2026-12-14", "--event-raw-root", raw])
        except SystemExit as e: err = str(e)
        ok("現金變成負的" in err and "【可能不足 30,447 元】" in buf.getvalue() and "該賣沒賣到：1 檔" in buf.getvalue(), "賣單未成交又買滿：估出交割現金不足 30,447 元（199,880 − 180,256 − 50,071），先印提醒再停")
        ok(before == open(os.path.join(d, "account.json"), encoding="utf-8").read(), "現金不足時照舊不寫帳戶檔")
        # (f) 沒送單／不在表上的成交／還沒執行
        write_csv(fp, OF.FILL_COLS, old + b5 + [["2026-12-14", "8888", "買", "零股", 11, 100, 10, 20, 0, 10, ""]])
        fills = OF.read_fills(fp); _, pos, _, _, daily = OF.replay(300000, fills, [])
        U = OF.unfilled(os.path.join(d, "orders"), fills, pos, daily); t = "\n".join(U["lines"])
        ok("成交紀錄裡沒有這一筆" in t and "8888 100 股不在這張下單表上" in t, "下單表有、成交紀錄完全沒記的會註明；不在下單表上的成交會請核對")
        U = OF.unfilled(os.path.join(d, "orders"), OF.read_fills(fp)[:2], {"4444": [2500, 100120.0]}, {})
        ok(not U["sells"] and not U["buys"] and "還沒有任何成交紀錄" in "\n".join(U["lines"]), "下單表產生後還沒有成交紀錄：不會把整張表都當成沒成交")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def snapshot_official():
    sd = os.path.join(HERE, "state", "owner"); out = {}
    for base, _, fs in os.walk(sd):
        for f in fs: out[os.path.relpath(os.path.join(base, f), sd)] = hashlib.sha256(open(os.path.join(base, f), "rb").read()).hexdigest()
    return out


def test_official_untouched(before):
    print("六、正式帳戶檔沒有被動到")
    after = snapshot_official()
    ok(after == before, f"跑完全部測試，正式 state/owner 的 {len(before)} 個檔逐位元沒變、沒有多出檔案")


if __name__ == "__main__":
    SNAP = snapshot_official()
    test_limits(); test_fills(); test_account_reader(); test_events(); test_unfilled(); test_official_untouched(SNAP)
    print("\n結果：" + ("全部通過" if not FAIL else f"{len(FAIL)} 項失敗：" + "；".join(FAIL)))
    sys.exit(1 if FAIL else 0)
