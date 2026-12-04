#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 沙盒測試用：從 owner_orders.py 的下單表 json 造一份「假」成交紀錄（不是實際成交；只給 owner_fills.py 演練）。
#   python3 -I -B make_fake_fills.py <owner_orders_*.json> <成交日 YYYY-MM-DD> <輸出 fill_log.csv> [--append] [--miss 代號 ...] [--odd-worse 0.3]
# 假設：整股照開盤價成交；零股比開盤價差 0.3%（買貴、賣便宜，取到跳動點，不超過掛單價）；
#       手續費 0.1425%（每筆最低 20 元）、交易稅個股 0.3%／0050 0.1%。--miss 的代號當作開盤漲停／跌停沒成交（成交股數 0）。
#       開盤價取下單表 json 的「執行日開盤_事後才有」；沒有（訊號日就是資料最後一天）時用訊號日收盤當假開盤價，備註會標明。
import argparse, csv, importlib.util, json, math, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
sp = importlib.util.spec_from_file_location("owner_fills", os.path.join(ROOT, "xq_scripts", "site", "owner_fills.py")); OF = importlib.util.module_from_spec(sp); sp.loader.exec_module(OF)
sp = importlib.util.spec_from_file_location("monthly_rebalance", os.path.join(ROOT, "xq_scripts", "site", "monthly_rebalance.py")); MR = importlib.util.module_from_spec(sp); sp.loader.exec_module(MR)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("plan"); ap.add_argument("day"); ap.add_argument("out")
    ap.add_argument("--append", action="store_true"); ap.add_argument("--miss", nargs="*", default=[]); ap.add_argument("--odd-worse", type=float, default=0.3)
    a = ap.parse_args()
    J = json.load(open(a.plan, encoding="utf-8")); opens = J.get("執行日開盤_事後才有") or {}
    rows = []
    for r in J["下單表"]:
        if r["動作"] not in ("買進", "賣出"): continue
        side = "買" if r["動作"] == "買進" else "賣"; etf = r["代號"] == "0050"; px = r["掛單價"]
        o = opens.get(r["代號"]); memo = "假成交（演練）"
        if not o: o = r["參考價"]; memo += "；沒有執行日資料，用訊號日收盤當假開盤價"
        for kind, n in (("整股", r["整張數"] * 1000), ("零股", r["零股數"])):
            if not n: continue
            if r["代號"] in a.miss:
                rows.append([a.day, r["代號"], side, kind, px, 0, "", "", "", o, memo + "；假設開盤" + ("漲停" if side == "買" else "跌停") + "沒成交、刪單"]); continue
            f = o
            if kind == "零股":
                t = MR.tick_of(o, etf); k = a.odd_worse / 100
                f = round(math.ceil(o * (1 + k) / t - 1e-9) * t, 2) if side == "買" else round(math.floor(o * (1 - k) / t + 1e-9) * t, 2)
                f = min(f, px) if side == "買" else max(f, px)
            amt = n * f; fee = max(20, round(amt * 0.001425)); tax = 0 if side == "買" else round(amt * (0.001 if etf else 0.003))
            rows.append([a.day, r["代號"], side, kind, px, n, f, fee, tax, o, memo])
    new = not (a.append and os.path.exists(a.out))
    with open(a.out, "w" if new else "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(OF.FILL_COLS)
        w.writerows(rows)
    print(f"已寫 {len(rows)} 列假成交到 {a.out}")


if __name__ == "__main__":
    main()
