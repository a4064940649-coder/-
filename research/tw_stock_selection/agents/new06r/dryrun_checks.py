#!/usr/bin/env python3
"""NEW-06 乾跑不變式：只用合成資料（mlib.make_synth 與手工小資料），不讀任何真實價格、貨幣、利率數值。
用法：python3 -I -B dryrun_checks.py  → 印出並寫 dry/dryrun_checks_log.txt"""
import sys, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import mlib as M

res = []
def ck(name, cond, info=''):
    res.append((name, bool(cond), info)); print(('PASS ' if cond else 'FAIL ') + name + (f'  [{info}]' if info else ''))

D = M.make_synth()
IDX = D['IDX']; t0 = M.t0_index(IDX)
e50 = M.e50_nav(D, t0=t0); cash = M.cash_nav(D, t0=t0)
ex = M.exec_days(IDX, t0)

# 1 執行日＝起始日＋每月第 2 個交易日
mon = pd.PeriodIndex(IDX, freq='M')
okx = True
for t in ex[1:]:
    first = np.where(mon == mon[t])[0][0]
    okx &= (t == first + 1)
ck('執行日＝每月第 2 個交易日', okx and ex[0] == t0, f'{len(ex)} 個')

# 2 永遠持有（零成本）＝0050
ov1 = {int(t): 1.0 for t in ex}
nav, w, lg, cs = M.simulate(D, 'gap0', 0.0, cost='zero', t0=t0, override=ov1)
ck('永遠持有零成本＝0050', np.allclose(nav.values, e50.values, rtol=1e-12), f'max rel {np.max(np.abs(nav.values/e50.values-1)):.2e}')
ck('永遠持有只交易 1 次', len(lg) == 1)
# 3 永遠持有嚴成本＝0050×(1−買進成本率) 常數
nav, w, lg, cs = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0, override=ov1)
ratio = nav.values / e50.values
x = lg['amount'].iloc[0]; c = lg['cost'].iloc[0]
ck('嚴成本買進成本手算', abs(c - (max(M.FEE * x, M.MINFEE) + M.SLIP * x)) < 1e-6 and abs(x + c - M.CAPITAL) < 1e-4, f'x={x:.2f} c={c:.2f}')
ck('永遠持有嚴成本比例固定', np.allclose(ratio, ratio[0], rtol=1e-12) and abs(ratio[0] - (1 - c / M.CAPITAL)) < 1e-12)
# 4 永遠空手＝定存
ov0 = {int(t): 0.0 for t in ex}
nav, w, lg, cs = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0, override=ov0)
ck('永遠空手＝定存（無交易）', np.allclose(nav.values, cash.values, rtol=1e-12) and len(lg) == 1 and lg['amount'].iloc[0] == 0)

# 5 單次切換手算：t0 買入、第 k 個執行日賣出（零成本以外用嚴成本）
ovs = {int(t): (1.0 if i < 5 else 0.0) for i, t in enumerate(ex)}
nav, w, lg, cs = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0, override=ovs)
ts = ex[5]
E = D['E50']; R = D['RATE']
x0 = lg['amount'].iloc[0]; c0 = lg['cost'].iloc[0]
ve = x0 * E[ts] / E[t0]; vc = (M.CAPITAL - x0 - c0) * np.prod(1 + R[t0 + 1:ts + 1])
csell = max(M.FEE * ve, M.MINFEE) + (M.TAX_ETF + M.SLIP) * ve
ck('切出日淨值手算', abs(nav.loc[IDX[ts]] - (ve + vc - csell)) < 1e-4, f'{nav.loc[IDX[ts]]:.4f} vs {ve + vc - csell:.4f}')
t_end = len(IDX) - 1
ck('切出後只賺定存', abs(nav.iloc[-1] / nav.loc[IDX[ts]] - np.prod(1 + R[ts + 1:t_end + 1])) < 1e-10)
# 6 成本單調（8 主格＋描述格）
mono = True
for nm, (kind, offw) in {**M.CELLS, **M.DESC_CELLS}.items():
    z = M.simulate(D, kind, offw, cost='zero', t0=t0)[0].iloc[-1]
    s_ = M.simulate(D, kind, offw, cost='strict', t0=t0)[0].iloc[-1]
    x2 = M.simulate(D, kind, offw, cost='x2', t0=t0)[0].iloc[-1]
    mono &= (z >= s_ >= x2)
ck('9 格成本單調 零≥嚴≥×2', mono)
# 7 半倉：切到 0.5 當日（零成本）0050 占 50%
ovh = {int(t): (1.0 if i < 3 else 0.5) for i, t in enumerate(ex)}
nav, w, lg, cs = M.simulate(D, 'gap0', 0.5, cost='zero', t0=t0, override=ovh)
th = ex[3]; th1 = th + 1
r_mix = nav.iloc[th1 - t0] / nav.iloc[th - t0] - 1
r_exp = 0.5 * (E[th1] / E[th] - 1) + 0.5 * R[th1]
ck('半倉切換次日報酬＝0.5×0050＋0.5×定存', abs(r_mix - r_exp) < 1e-12)
ck('同狀態不再交易（只 2 筆）', len(lg) == 2)
# 8 貨幣訊號時點：改動 c−1、c 月資料不影響；改動 c−2 月會影響
money = D['MONEY'].copy()
c = pd.Period('2015-06', 'M')
base = M.money_signal(money, 'gap0', c)
m2 = money.copy(); m2.loc[c - 1, 'm1b_yoy'] += 100; m2.loc[c, 'm1b_yoy'] += 100
ck('訊號不看 c−1、c 月', M.money_signal(m2, 'gap0', c) == base)
m3 = money.copy(); m3.loc[c - 2, 'm1b_yoy'] = m3.loc[c - 2, 'm2_yoy'] + (-5 if base == 1 else 5)
ck('訊號使用 c−2 月', M.money_signal(m3, 'gap0', c) != base)
# GAPUP／M1BUP 用 L 與 L−3
L = c - 2
mm = money.copy(); mm.loc[L, 'm1b_yoy'] = 10; mm.loc[L, 'm2_yoy'] = 5; mm.loc[L - 3, 'm1b_yoy'] = 4; mm.loc[L - 3, 'm2_yoy'] = 5
ck('GAPUP 手算（L 缺口 5 > L−3 缺口 −1）', M.money_signal(mm, 'gapup', c) == 1 and M.money_signal(mm, 'gap0', c) == 1)
mm.loc[L, 'm1b_yoy'] = 3
ck('M1BUP 手算（3 < 4 → 0）', M.money_signal(mm, 'm1bup', c) == 0)
ck('EITHER 手算（缺口 −2、比 −1 小 → 0）', M.money_signal(mm, 'either', c) == 0)
mm.loc[L, 'm1b_yoy'] = 4.5
ck('EITHER 手算（缺口 −0.5 > −1 → 1）', M.money_signal(mm, 'either', c) == 1 and M.money_signal(mm, 'gap0', c) == 0)
# 截斷資料重算 → 相同（無前視）
full_t = M.targets(D, 'either', 0.0, t0)
D2 = dict(D); D2['MONEY'] = D['MONEY'].loc[:pd.Period('2016-03', 'M')]
cut_t = M.targets(D2, 'either', 0.0, t0)
same = all(full_t[t] == cut_t[t] for t in full_t if mon[t] <= pd.Period('2016-05', 'M'))
ck('貨幣資料截到 2016-03，2016-05 以前訊號逐月相同', same)
# 9 升息訊號：生效日當天仍 1、次日 0、365 天後 1
hk = [pd.Timestamp('2012-05-10')]
ck('升息生效日當天不算', M.rate_signal(hk, pd.Timestamp('2012-05-10')) == 1)
ck('升息生效次日看空', M.rate_signal(hk, pd.Timestamp('2012-05-11')) == 0)
ck('365 天內看空、之後看多', M.rate_signal(hk, pd.Timestamp('2013-05-10')) == 0 and M.rate_signal(hk, pd.Timestamp('2013-05-11')) == 1)
pol = pd.DataFrame({'date': pd.to_datetime(['2010-01-01', '2010-06-01', '2011-01-01']), 'rate': [1.0, 1.25, 1.0]})
ck('hike_dates 只取調升', M.hike_dates(pol) == [pd.Timestamp('2010-06-01')])
# 10 均線訊號只用 t−1 以前
t = 3000
E2 = D['E50'].copy(); s1 = M.ma_signal(E2, t); E2[t:] *= 5
ck('MA200 不看當日與之後', M.ma_signal(E2, t) == s1)
# 11 段落與中和：零成本中和全部段落＝0050
for nm in ['GAP0', 'GAPUP_H', 'RATE12']:
    kind, offw = M.CELLS[nm]
    nav, w, lg, cs = M.simulate(D, kind, offw, cost='zero', t0=t0)
    eps = M.episodes(w)
    nn = M.neutralize(nav, e50, eps)
    ck(f'{nm} 零成本中和全部空手段＝0050', np.allclose(nn.values, e50.values, rtol=1e-10), f'{len(eps)} 段')
    con = M.episode_contrib(nav, e50, eps)
    tot = float(np.log(nav.iloc[-1] / nav.iloc[0]) - np.log(e50.iloc[-1] / e50.iloc[0]))
    ck(f'{nm} 段落貢獻加總＝全期對數超額（零成本）', abs(sum(x['contrib_log'] for x in con) - tot) < 1e-9)
# 12 段落限制在驗證窗
nav, w, lg, cs = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0)
ev = M.episodes(w, *M.VALID)
d0, w0, w1 = M._bounds(w.dropna().index, *M.VALID)
ck('驗證段段落都在窗內', all(s >= w0 and e <= w1 for s, e in ev))
# 13 安慰劑平移 0 ＝原格
tg = M.targets(D, 'gap0', 0.0, t0)
ov = {t: v[0] for t, v in tg.items()}
a = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0)[0]; b = M.simulate(D, 'gap0', 0.0, cost='strict', t0=t0, override=ov)[0]
ck('override 原目標＝原格', np.allclose(a.values, b.values, rtol=0, atol=1e-9))
# 14 成績單口徑：年化 245 日、Sharpe×√245
wn = M.win(e50, *M.FULL, 1)
s = e50.loc[wn['base']:wn['end']]; r = s.pct_change().iloc[1:]
ck('年化 245 日口徑', abs(wn['CAGR'] - ((s.iloc[-1] / s.iloc[0]) ** (245 / len(r)) - 1)) < 1e-12)
ck('Sharpe×√245', abs(wn['sharpe'] - r.mean() / r.std(ddof=1) * math.sqrt(245)) < 1e-12)
# 15 定存日利率（合成）＝(1＋年率)^(1/245)−1
rm = D['RATE_M']; p = pd.PeriodIndex(IDX, freq='M')
ck('定存日利率換算', abs(D['RATE'][100] - ((1 + rm[p[100]] / 100) ** (1 / 245) - 1)) < 1e-15)

n_ok = sum(1 for _, ok, _ in res if ok)
msg = f'合計 {n_ok}／{len(res)} 通過'
print(msg)
(HERE / 'dry').mkdir(exist_ok=True)
with open(HERE / 'dry' / 'dryrun_checks_log.txt', 'a') as f:
    import time
    f.write(f'==== {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC\n')
    for nm, ok, info in res:
        f.write(('PASS ' if ok else 'FAIL ') + nm + (f'  [{info}]' if info else '') + '\n')
    f.write(msg + '\n')
sys.exit(0 if n_ok == len(res) else 1)
