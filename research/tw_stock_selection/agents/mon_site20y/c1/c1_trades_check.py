#!/usr/bin/env python3
# MON C1 步驟 3：用交易明細對淨值檔做合理性檢查（只讀 nav_strict、trades_strict）。python3 -I -B c1_trades_check.py
import csv, gzip, json, bisect
from pathlib import Path
HERE = Path(__file__).resolve().parent; S = HERE.parents[1] / 'rep_s154c'
nav = list(csv.DictReader(gzip.open(S / 'nav_strict_2006_10_20.csv.gz', 'rt')))
tr = list(csv.DictReader(gzip.open(S / 'trades_strict.csv.gz', 'rt')))
dates = [r['date'] for r in nav]; V = [float(r['strict_nav']) for r in nav]; E = [float(r['e50_per_1m']) for r in nav]
W = [float(r['stock_w']) if r['stock_w'] else 0.0 for r in nav]; NP = [float(r['npos']) if r['npos'] else 0.0 for r in nav]
out = {}
out['交易筆數'] = len(tr); out['最早進場日'] = min(t['ent_date'] for t in tr); out['最晚出場日'] = max(t['exit_date'] for t in tr)
out['出場原因分布'] = {w: sum(t['why'] == w for t in tr) for w in sorted(set(t['why'] for t in tr))}
out['2006-11-14進場'] = [(t['code'], round(float(t['cost']))) for t in tr if t['ent_date'] == '2006-11-14']
out['淨值檔首個有持股日'] = next(d for d, n in zip(dates, NP) if n > 0)
out['進出場日不在淨值檔日期內的筆數'] = sum((t['ent_date'] not in set(dates)) or (t['exit_date'] not in set(dates)) for t in tr)
# 首次進場前是否等於 0050（第 2 個交易日起）
i0 = dates.index('2006-11-14')
out['開張後第一天淨值變動(只有買0050成本)'] = V[1] / V[0] - 1
out['2006-10-24～2006-11-13 策略日報酬對0050日報酬最大絕對差'] = max(abs(V[i] / V[i - 1] - E[i] / E[i - 1]) for i in range(2, i0))
# 持股檔數對帳：ent_date <= d < exit_date（出場日當天已賣）；open_end 視為期末仍持有
def cnt(d, incl_exit):
    n = 0
    for t in tr:
        if t['ent_date'] <= d and (d < t['exit_date'] or (incl_exit and d == t['exit_date']) or (t['why'] == 'open_end' and d <= t['exit_date'])): n += 1
    return n
mis = [(d, NP[i], cnt(d, False)) for i, d in enumerate(dates) if i > 0 and NP[i] != cnt(d, False)]
out['npos對交易明細不符日數(出場日不算持有)'] = len(mis); out['不符前5'] = mis[:5]
out['npos最大'] = max(NP); out['stock_w範圍'] = [min(W), max(W)]
# 每筆 pnl、ret 內部一致
out['pnl≠proceeds−cost筆數'] = sum(abs(float(t['pnl']) - (float(t['proceeds']) - float(t['cost']))) > 1e-6 for t in tr)
out['ret≠pnl÷cost筆數'] = sum(abs(float(t['ret']) - float(t['pnl']) / float(t['cost'])) > 1e-9 for t in tr)
out['個股已實現損益合計'] = sum(float(t['pnl']) for t in tr); out['淨值增加合計'] = V[-1] - V[0]
# 抽 3 年：以「當年出場的個股損益」＋「0050 部位粗估」對淨值變動
res = []
for y in ['2008', '2012', '2020']:
    idx = [i for i, d in enumerate(dates) if d[:4] == y]; a = idx[0] - 1; b = idx[-1]
    dV = V[b] - V[a]
    realized = sum(float(t['pnl']) for t in tr if t['exit_date'][:4] == y and t['why'] != 'open_end')
    nwin = sum(float(t['pnl']) > 0 for t in tr if t['exit_date'][:4] == y); n = sum(t['exit_date'][:4] == y for t in tr)
    e50part = sum(V[i - 1] * (1 - W[i - 1]) * (E[i] / E[i - 1] - 1) for i in idx)       # 非個股部位全當 0050 的粗估
    stock_implied = dV - e50part
    avg_ret = sum(float(t['ret']) for t in tr if t['exit_date'][:4] == y) / max(n, 1)
    res.append(dict(年度=y, 淨值變動=round(dV), 年報酬=V[b] / V[a] - 1, 當年出場筆數=n, 賺錢筆數=nwin, 當年出場個股已實現損益=round(realized), 平均每筆報酬=avg_ret,
                    粗估0050部位損益=round(e50part), 淨值變動減0050粗估_即個股部位推估=round(stock_implied), 平均持股比重=sum(W[i] for i in idx) / len(idx),
                    方向一致=(realized > 0) == (stock_implied > 0)))
out['抽查三年'] = res
json.dump(out, open(HERE / 'c1_trades_check.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))
