#!/usr/bin/env python3
"""MON-SITE-20Y 重算程式（數據稽核部）。只讀既有結果檔做描述性計算；不 import 任何引擎、不重跑回測、試驗數 +0。
用法：python3 -I -B recalc_strict.py  → recalc_strict_out.txt、recalc_yearly_2006open.csv、recalc_strict_result.json
輸入（全部只讀）：
  agents/rep_s154/nav_rep_2006_2026.csv.gz        REP-S154 逐日淨值（帳戶 2006-01-02 開張；V_BRIDGE、0050）
  agents/s154_long_horizon/nav_ext_2006_2026.csv.gz  S154 逐日淨值（同口徑；V_MASK、V_BRIDGE、0050）
  agents/rep_s154/audit_3_coverage_exdiv.log      嚴格版（帳戶 2006-10-20 開張）唯一的原始輸出（最後一行）
  agents/rep_s154/audit_3_coverage_exdiv.py       確認嚴格版淨值 n2 沒有存檔
"""
import csv, gzip, json, re, hashlib
from pathlib import Path
from datetime import date
HERE = Path(__file__).resolve().parent
AG = HERE.parent
OUT = []
def P(*a):
    s = ' '.join(str(x) for x in a); OUT.append(s); print(s)
def load(p):
    with gzip.open(p, 'rt', encoding='utf-8') as f:
        rd = csv.DictReader(f); rows = list(rd)
    return [date.fromisoformat(r['date']) for r in rows], {k: [float(r[k]) for r in rows] for k in rows[0] if k != 'date'}
def cagr(d, v):
    return (v[-1] / v[0]) ** (365.25 / (d[-1] - d[0]).days) - 1
def maxdd(d, v):
    pk = v[0]; pkd = d[0]; best = (0.0, d[0], d[0])
    for x, y in zip(d, v):
        if y > pk: pk, pkd = y, x
        if y / pk - 1 < best[0]: best = (y / pk - 1, pkd, x)
    mdd, peak, trough = best; pv = v[d.index(peak)]
    rec = next((x for x, y in zip(d, v) if x > trough and y >= pv), None)
    return mdd, peak, trough, rec
def yearly(d, v):
    """各曆年報酬＝該年最後一日 ÷ 前一年最後一日（第一年用視窗第一日）−1"""
    out = {}; base = v[0]
    for i, x in enumerate(d):
        if i + 1 == len(d) or d[i + 1].year != x.year:
            out[x.year] = v[i] / base - 1; base = v[i]
    return out
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]

res = {}
f_rep = AG / 'rep_s154/nav_rep_2006_2026.csv.gz'; f_s = AG / 's154_long_horizon/nav_ext_2006_2026.csv.gz'
f_log = AG / 'rep_s154/audit_3_coverage_exdiv.log'; f_py = AG / 'rep_s154/audit_3_coverage_exdiv.py'
P('MON-SITE-20Y 重算輸出（recalc_strict.py）'); P('輸入檔 sha256 前 16 碼：')
for f in (f_rep, f_s, f_log, f_py): P('  ', f.relative_to(AG), sha(f))
d, c = load(f_rep); ds, cs = load(f_s)
D0, D1 = date(2006, 10, 20), date(2026, 10, 22)
i0 = d.index(D0); assert d[-1] == D1
dw = d[i0:]; days = (dw[-1] - dw[0]).days
P(f'\n一、帳戶 2006-01 開張版（由 REP-S154 逐日淨值重算；視窗 {D0}～{D1}，{days} 日曆天，{len(dw)} 個交易日）')
blk = {}
for k in ('V_BRIDGE', '0050'):
    v = c[k][i0:]; g = cagr(dw, v); m = maxdd(dw, v)
    blk[k] = dict(cagr=g, maxdd=m[0], peak=str(m[1]), trough=str(m[2]), recovered=str(m[3]), final_per_1m=v[-1] / v[0] * 1e6)
    P(f'  {k:9s} 年化 {g*100:.4f}%　最大回撤 {m[0]*100:.4f}%（高點 {m[1]} → 低點 {m[2]} → 收復 {m[3]}）　100 萬期末 {v[-1]/v[0]*1e6:,.0f}')
ya, yb = yearly(dw, c['V_BRIDGE'][i0:]), yearly(dw, c['0050'][i0:])
wins = [y for y in ya if ya[y] > yb[y]]; lost = [y for y in ya if not ya[y] > yb[y]]
blk['years_win'] = len(wins); blk['years'] = len(ya); blk['years_lost'] = lost
P(f'  贏 0050 年數 {len(wins)}／{len(ya)}；輸的年：{lost}')
# 與 S154 的淨值檔交叉（兩方各自的引擎）
js = ds.index(D0); assert ds[js:] == dw
mx = max(abs(a / c['V_BRIDGE'][i0] - b / cs['V_BRIDGE'][js]) / (a / c['V_BRIDGE'][i0]) for a, b in zip(c['V_BRIDGE'][i0:], cs['V_BRIDGE'][js:]))
mx0 = max(abs(a / c['0050'][i0] - b / cs['0050'][js]) / (a / c['0050'][i0]) for a, b in zip(c['0050'][i0:], cs['0050'][js:]))
P(f'  與 S154 淨值檔逐日比（視窗內、正規化後相對差最大值）：V_BRIDGE {mx:.2e}、0050 {mx0:.2e}')
vm = cs['V_MASK'][js:]; gm = cagr(dw, vm); mm = maxdd(dw, vm); ym = yearly(dw, vm)
blk['V_MASK_from_S154_nav'] = dict(cagr=gm, maxdd=mm[0], years_win=sum(ym[y] > yb[y] for y in ym))
P(f'  V_MASK（取自 S154 淨值檔，補充）：年化 {gm*100:.4f}%、最大回撤 {mm[0]*100:.4f}%、贏 0050 {sum(ym[y] > yb[y] for y in ym)}／{len(ym)}')
res['open_2006_01'] = blk
with open(HERE / 'recalc_yearly_2006open.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f); w.writerow(['年', '策略_帳戶2006-01開張版(%)', '完全照現行規則_V_MASK(%)', '0050(%)', '贏0050_帳戶2006-01開張版', '策略_嚴格版(%)', '贏0050_嚴格版'])
    P('\n  逐年（帳戶 2006-01 開張版；嚴格版欄＝資料不足）')
    P('  年    策略      V_MASK    0050      贏0050   ｜嚴格版策略  嚴格版贏0050')
    for y in ya:
        w.writerow([y, f'{ya[y]*100:.2f}', f'{ym[y]*100:.2f}', f'{yb[y]*100:.2f}', '是' if ya[y] > yb[y] else '否', '資料不足', '資料不足'])
        P(f'  {y}  {ya[y]*100:8.2f}  {ym[y]*100:8.2f}  {yb[y]*100:8.2f}   {"是" if ya[y] > yb[y] else "否"}     ｜資料不足    資料不足')
res['yearly_open_2006_01'] = {y: dict(strat=ya[y], vmask=ym[y], etf=yb[y]) for y in ya}

P('\n二、嚴格版（帳戶 2006-10-20 當天才開張）')
last = f_log.read_text(encoding='utf-8').strip().split('\n')[-1]
P('  唯一原始輸出（audit_3_coverage_exdiv.log 最後一行）：'); P('   ', last)
m = re.search(r"fresh start 2006-10-20: cagr ([\d.]+) \{'maxdd': (-[\d.]+), 'peak': '([\d-]+)', 'trough': '([\d-]+)', 'recovered': '([\d-]+)'\} final ([\d.]+) years win (\d+)", last)
assert m, '嚴格版原始輸出行格式不符'
g, md, pk, tr, rc, fin, yw = float(m[1]), float(m[2]), m[3], m[4], m[5], float(m[6]), int(m[7])
g2 = (fin / 1e6) ** (365.25 / days) - 1
src = f_py.read_text(encoding='utf-8')
saved = bool(re.search(r'n2\.(to_csv|to_pickle|to_parquet)|to_csv\([^)]*fresh', src))
strict = dict(cagr_log=g, maxdd_log=md, peak=pk, trough=tr, recovered=rc, final_log=fin, years_win_log=yw, cagr_from_final=g2, cagr_diff=abs(g - g2), nav_saved=saved)
P(f'  (1) 年化：紀錄值 {g*100:.4f}% → 四捨五入 {g*100:.2f}%。由期末值獨立回推 ({fin:,.2f}÷1,000,000)^(365.25÷{days})−1＝{g2*100:.4f}%，差 {abs(g-g2)*100:.6f} 個百分點 → 與 23.82% {"相符" if round(g2*100,2)==23.82 else "不符"}（期末 {fin/1e4:,.0f} 萬）')
P(f'  (2) 最大回撤：紀錄值 {md*100:.4f}% → {md*100:.2f}%；高點 {pk} → 低點 {tr} → 收復 {rc}。逐日淨值未存檔，無法由淨值重算 → 只能確認「草稿數字＝紀錄值」，不能獨立重算。')
P(f'  (3) 贏 0050 年數：紀錄值 {yw}（／21）。逐年明細未存檔 → 無法重算、無法列出輸的 5 年。')
P(f'  嚴格版淨值（n2）有沒有存檔：{"有" if saved else "沒有"}（audit_3_coverage_exdiv.py 第 64～66 行只 print，沒有寫檔；rep_s154／rep_s154b／s154_long_horizon 內無此淨值、無逐年、無交易明細）')
# 合理性旁證（不是重算）：同一高低點日，帳戶 2006-01 開張版的跌幅
a = c['V_BRIDGE']; x = a[d.index(date.fromisoformat(tr))] / a[d.index(date.fromisoformat(pk))] - 1
strict['open2006_same_dates_dd'] = x
P(f'  旁證：同樣的高點日與低點日，帳戶 2006-01 開張版的跌幅是 {x*100:.2f}%（嚴格版 {md*100:.2f}%，差 {abs(x-md)*100:.2f} 個百分點；兩版高低點日相同，收復日不同：{blk["V_BRIDGE"]["recovered"]} 對 {rc}）')
P(f'  旁證：期末值比 嚴格版÷2006-01 開張版＝{fin/blk["V_BRIDGE"]["final_per_1m"]:.4f}；年化差 {(blk["V_BRIDGE"]["cagr"]-g)*100:.2f} 個百分點')
P('  嚴格版逐年 21 列：0050 欄與上表相同（基準與帳戶無關）；策略欄與勝負欄＝資料不足。')
P('  缺什麼：REP-S154 嚴格版的逐日淨值（audit_3_coverage_exdiv.py 的 n2）或其逐年報酬。要補只能重跑該段既有程式並存檔（規則、名單不變，選股試驗 +0），本次稽核依限制不重跑。')
res['strict'] = strict
(HERE / 'recalc_strict_result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
(HERE / 'recalc_strict_out.txt').write_text('\n'.join(OUT) + '\n', encoding='utf-8')
