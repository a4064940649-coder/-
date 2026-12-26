#!/usr/bin/env python3
"""獨立核對 COST_ASSUMPTION_REVIEW.md 的數字：只讀既有研究的結果檔與已存的回測淨值，不跑引擎、不讀帳戶與前推。
用法：python3 -I -B check_numbers.py。退出碼 1＝有數字對不上。"""
import csv, datetime as dt, gzip, json, math, os
from statistics import NormalDist

AG = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
J = lambda p: json.load(open(f"{AG}/{p}", encoding="utf-8"))
bad = 0


def ck(name, wrote, got, nd):
    """wrote 是受核檔寫的數字；got 四捨五入到 nd 位後要相同（容許邊界 1e-9）。"""
    global bad
    ok = abs(round(got + 1e-12, nd) - wrote) < 1e-9 or abs(got - wrote) <= 0.5 * 10 ** -nd + 1e-9
    bad += not ok
    print(f"{'對' if ok else '不對'}｜{name}｜寫 {wrote}｜結果檔 {got:.5g}")


def table(p):
    with gzip.open(f"{AG}/{p}", "rt", encoding="utf-8-sig") as f:
        r = list(csv.reader(f))
    return r[0], r[1:]


def series(p, col):
    h, r = table(p)
    k = h.index(col)
    return [(x[0][:10], float(x[k])) for x in r if x[k] != ""]


def cagr(s, a, b, basis=365.25):
    """a、b＝期初與期末日期（期初值取 a 當日或之前最後一筆）。basis=245 用交易日數。"""
    i = max(k for k, x in enumerate(s) if x[0] <= a)
    j = max(k for k, x in enumerate(s) if x[0] <= b)
    n = (j - i) / 245 if basis == 245 else (dt.date.fromisoformat(s[j][0]) - dt.date.fromisoformat(s[i][0])).days / basis
    return ((s[j][1] / s[i][1]) ** (1 / n) - 1) * 100


print("== 一、整張衝擊（o_cap2 results.json；buy_imp＝中位數、75、90、95 分位、平均；%）")
C = J("o_cap2_impact_calib/results.json")["MAIN"]
imp = lambda lv, g: [v * 100 for v in C[lv][g]["0"]["buy_imp"]]
ck("1,000 萬 低 中位數", 0.07, imp("1000萬", "LOW")[0], 2)
ck("1,000 萬 中 中位數", 0.10, imp("1000萬", "MID")[0], 2)
ck("1,000 萬 低 95 分位", 0.19, imp("1000萬", "LOW")[3], 2)
ck("1,000 萬 中 95 分位", 0.27, imp("1000萬", "MID")[3], 2)
ck("100 萬 高 中位數", 0.29, imp("100萬", "HIGH")[0], 2)
for lv in ("100萬", "1000萬"):
    for g in ("LOW", "MID", "HIGH"):
        v = imp(lv, g)
        print(f"   參考 {lv} {g}：中位數 {v[0]:.3f}、95 分位 {v[3]:.3f}；加研究另計的 0.1% 基礎滑價後 {v[0]+.1:.3f}、{v[3]+.1:.3f}；2019 起年化 {C[lv][g]['0']['c19']*100:.2f}")

print("== 二、盤後零股（s153 desc.json；%）")
D = J("s153_oddlot_cost/desc.json")
s = D["B_surge_codes_all_days"]; p = s["px_prem"]
ck("檔數", 281, D["B_universe"]["surge_codes_in_window"], 0); ck("股日", 18259, p["n"], 0); ck("天數", 71, D["A_nature"]["days"], 0)
for n, w, k in (("買方平均", .29, "mean"), ("買方中位數", .11, "p50"), ("75 分位", .48, "p75"), ("95 分位", 1.48, "p95")):
    ck(n, w, p[k] / 100, 2)
ck("賣方平均", -.09, s["sell_cost"]["mean"] / 100, 2); ck("賣方中位數", 0, s["sell_cost"]["p50"] / 100, 2)
for lab, key in (("依股價", "B_surge_by_price"), ("依成交值", "B_surge_by_value")):
    v = [x["px_prem"] for x in D[key].values()]; n = sum(x["n"] for x in v)
    print(f"   交叉檢查 {lab}分層加權平均 {sum(x['n']*x['mean'] for x in v)/n/100:.4f}（{n} 股日）")
print(f"   賣方樣本 {s['sell_cost']['n']} 股日；買進日：標準路徑 {D['B_surge_buy_days_std_path']['px_prem']['n']} 筆平均 {D['B_surge_buy_days_std_path']['px_prem']['mean']/100:.3f}，20 條路徑 {D['B_surge_buy_days_20paths']['px_prem']['n']} 筆平均 {D['B_surge_buy_days_20paths']['px_prem']['mean']/100:.3f}")
lo = D["B_surge_by_value"]["<0.5億"]
ck("0.5 億以下 盤後成交中位數（千元）", 3, lo["odd_amt_median"] / 1000, 0); ck("0.5 億以下 賣價 95 分位", 6.3, lo["buy_cost"]["p95"] / 100, 1)
r = D["C_drift_buy_20paths"]["r0900"]
ck("09:05 平均", -.05, r["mean"] / 100, 2); ck("09:05 標準差", 1.69, r["sd"] / 100, 2); ck("09:05 筆數", 255, r["n"], 0)

print("== 三、零股再加成本（s153 results.json，並由 navs.csv.gz 重算年化差）")
R = J("s153_oddlot_cost/results.json"); M = R["MAIN"]; N = "s153_oddlot_cost/navs.csv.gz"; P = R["period"]
for sc, w19, w21 in (("MID", .66, .86), ("HIGH", 2.00, 2.59), ("STRESS", 5.00, 6.46)):
    d = M["100萬"]["H"][sc]["0"]
    a, b = series(N, f"100萬|H|{sc}"), series(N, "100萬|H|Z0")
    r19, r21 = (cagr(b, P[k], P["end"]) - cagr(a, P[k], P["end"]) for k in ("d19", "d21"))
    ck(f"{sc} 2019 起", w19, -d["d_c19"] * 100, 2); ck(f"{sc} 2021 起", w21, -d["d_c21"] * 100, 2)
    ck(f"{sc} 2019 起（淨值重算）", w19, r19, 2); ck(f"{sc} 2021 起（淨值重算）", w21, r21, 2)
ck("不加時策略", 48.97, cagr(series(N, "100萬|H|Z0"), P["d19"], P["end"]), 2); ck("0050 同期", 28.91, R["e50"]["c19"] * 100, 2)
ck("30 萬 高", 3.00, -M["30萬"]["H"]["HIGH"]["0"]["d_c19"] * 100, 2); ck("300 萬 高", .97, -M["300萬"]["H"]["HIGH"]["0"]["d_c19"] * 100, 2)
z = M["100萬"]["H"]["Z0"]["0"]
print(f"   100 萬零股占買進金額：2019 起 {z['odd19']['odd_share_buy']:.1%}、2021 起 {z['odd21']['odd_share_buy']:.1%}；30 萬 2019 起 {M['30萬']['H']['Z0']['0']['odd19']['odd_share_buy']:.1%}")
Q = J("rep_s154b/out_cd.json")["D"]
z4 = Q["H|Z0|0"]
for sc, w in (("MID", .23), ("HIGH", .68), ("STRESS", 1.70)):
    x = Q[f"H|{sc}|0"]
    ck(f"全期 {sc}（REP-S154B）", w, (z4["full"] - x["full"]) * 100, 2)
    print(f"   REP-S154B 重現的 {sc}：2019 起 {(z4['s3']-x['s3'])*100:.2f}、2021 起 {(z4['s2021']-x['s2021'])*100:.2f}")

print("== 四、成本加倍（surge_diag results.json，並由 long_base_v3 淨值重算）")
K = J("surge_diag/results.json")["cost"]["sensitivity_rerun"]
X, Y = "long_base_v3/base_daily_v3_x2.csv.gz", "long_base_v3/base_daily_v3.csv.gz"
T = ("2008-01-02", "2018-12-28"); F = ("2008-01-02", "2026-10-22")
x2, st, e5 = series(X, "navC"), series(Y, "navC"), series(X, "e50C")
ck("加倍 2008～2018", 5.44, K["strict_x2"]["訓練_2008-2018"], 2); ck("0050 2008～2018", 5.29, K["0050"]["訓練_2008-2018"], 2)
ck("加倍 全期", 19.98, K["strict_x2"]["全期"], 2); ck("0050 全期", 14.51, K["0050"]["全期"], 2)
print(f"   2018 年最後交易日 {max(d for d, _ in x2 if d < '2019')}")
for n, w, q, t in (("加倍 2008～2018", 5.44, x2, T), ("0050 2008～2018", 5.29, e5, T), ("加倍 全期", 19.98, x2, F), ("0050 全期", 14.51, e5, F)):
    ck(n + "（淨值重算，245 日）", w, cagr(q, *t, 245), 2)
print(f"   同一段改用日曆天：加倍 {cagr(x2,*T):.2f}、0050 {cagr(e5,*T):.2f}；現行成本 {cagr(st,*T):.2f}")
ck("每多 0.1% 全期", .57, -K["per_0.1pct_slip_pp"]["全期"], 2); ck("每多 0.1% 2008～2018", .40, -K["per_0.1pct_slip_pp"]["訓練_2008-2018"], 2)

print("== 五、樣本數與月數")
sd1, sd2 = D["B_surge_buy_days_20paths"]["px_prem"]["sd"], p["sd"]
a, b = math.hypot(sd1, 20), sd2
za, zb = NormalDist().inv_cdf(.95), NormalDist().inv_cdf(.80)
rate = z["odd21"]["n_odd_buy_per_yr"]
print(f"   σ：買進日 {sd1:.2f} 與 1 分鐘雜訊 20（假設值）合成 {a:.2f}bp；全部交易日 {b:.2f}bp；每年零股買單 {rate:.2f} 筆")
for n, w, sg, raw, mw in (("少", 49, a, 84, 13), ("多", 70, b, 101, 19)):
    v = ((1.645 + .84) * raw / 30) ** 2; e = ((za + zb) * sg / 30) ** 2
    ck(f"筆數（{n}；照原文係數、無條件進位）", w, math.ceil(v), 0); ck(f"月數（{n}）", mw, w / rate * 12, 0)
    print(f"   精確係數與 σ：{e:.2f} → {math.ceil(e)} 筆；只估 ±30bp 區間（95%）要 {math.ceil((1.96*sg/30)**2)} 筆")
print(f"   3 次換股約 {rate/12*3:.0f} 筆；照最近兩次每次只選 1 檔，49 筆要 49 個月")
print("== 六、其他引用數字")
ck("額外 0.3% 占全期總成本", 47.9, J("surge_diag/results.json")["cost"]["periods"]["全期"]["share_of_total_cost"]["滑價_額外0.3%"], 1)
W = [v for v in J("o_open_impact_calib/iterations.json")["rounds"][2]["versions"] if "crowd_ALL_descriptive" in v][0]["crowd_ALL_descriptive"]["TOP10"]
ck("換股日擁擠溢價", -.02, W["mean_pp"], 2); print(f"   {W['n_days']} 個換股日，95% 區間 {W['ci95_pp'][0]:.2f}～{W['ci95_pp'][1]:.2f}")
k4 = J("o_cap2_impact_calib/calib.json")["K4"]["V60"]
ck("買進股成交值中位數（億）", 3.0, k4["p50"] / 1e8, 1)
c0 = C["100萬"]["ZERO"]["0"] if C["100萬"]["ZERO"]["0"].get("buy_partV60") else C["100萬"]["LOW"]["0"]
print(f"   這只用了 {k4['n']:.0f} 筆；全部 {c0['n_buy']} 筆由單筆金額 ÷ 占比中位數反推約 {c0['buy_Q'][0]/c0['buy_partV60'][0]/1e8:.2f} 億")
with open(f"{AG}/s155_intraday_oddlot/events.csv", encoding="utf-8-sig") as f:
    v = sorted(float(r["whole_v60"]) for r in csv.DictReader(f) if r["side"] == "B" and r["shift"] == "0" and r["whole_v60"])
q = lambda a, b: sum(a <= x < b for x in v) / len(v)
print(f"   直接數 2020-11 起標準路徑買進 {len(v)} 筆：中位數 {v[len(v)//2]/1e8:.2f} 億；5 億以上 {q(5e8,9e99):.0%}、1～5 億 {q(1e8,5e8):.0%}、3,000 萬～1 億 {q(3e7,1e8):.0%}、不到 3,000 萬 {q(0,3e7):.0%}")
h, rr = table("s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz")
mask = [c for c in h if "MASK" in c][0]
ms = series("s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz", mask)
print(f"   現行凍結規則（{mask}）2008～2018、現行成本：245 日 {cagr(ms,*T,245):.2f}、日曆天 {cagr(ms,*T):.2f}")

print(f"\n不對的有 {bad} 個")
raise SystemExit(1 if bad else 0)
