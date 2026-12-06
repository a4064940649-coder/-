# MON-24：D1 針對性抽查——FINDINGS 裡的衍生數字，用基底檔、研究員淨值檔（m3 已證明與自算逐日相同到 1e-10）與 results.json 自己再算
import json, math, numpy as np, pandas as pd
from statistics import NormalDist
AG = '/home/user/-/research/tw_stock_selection/agents/'
r = json.load(open(AG + 'long_timing/results.json'))
b = pd.read_csv(AG + 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
nm = pd.read_csv(AG + 'long_timing/nav_main.csv.gz', parse_dates=['date']).set_index('date')
npth = pd.read_csv(AG + 'long_timing/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
s54p = pd.read_csv(AG + 'long_s54/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date').reindex(b.index)
m3 = json.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon24/m3_out_twii.json'))
sf = b.stockfrac
print('2008 平均 stockfrac', round(sf.loc['2008'].mean(), 4), '；2008-06-11/12/13', sf.loc['2008-06-10':'2008-06-13'].round(3).to_dict())
q = b.navC.loc['2008-01-02':'2008-03-31']; print('2008-01-02～03 月底最大跌', round((q / q.iloc[0] - 1).min() * 100, 2), '；到 05-19', round((b.navC['2008-05-19'] / b.navC.iloc[0] - 1) * 100, 2))
ev = r['main']['D_MA200B']['episodes']; print('D_MA200B off 段', len(ev)); [print('   ', e['start'], e['end'], round(e['base_ret'] * 100, 1), e['days']) for e in ev]
print('首次回場', {c: next(e['date'] for e in r['main'][c]['events'] if e['dir'] == 'entry') for c in r['cells']['select']}, '起始 on', {c: r['main'][c]['start_state_on'] for c in r['cells']['select']})
def yearly(s):
    ye = s.groupby(s.index.year).last(); prev = s.iloc[0]; o = {}
    for y, v in ye.items(): o[y] = v / prev - 1; prev = v
    return o
yb, yd = yearly(nm.BASE), yearly(nm.D_MA200B)
print('逐年 D_MA200B／基底', {y: (round(yd[y] * 100, 1), round(yb[y] * 100, 1)) for y in (2008, 2009, 2011, 2012, 2016, 2018, 2020, 2022, 2023)})
def mmdd(s):
    m = s.groupby([s.index.year, s.index.month]).last(); m = pd.concat([pd.Series([s.iloc[0]]), m.reset_index(drop=True)]); return round(float((m / m.cummax() - 1).min()) * 100, 2)
print('月底 MDD 基底／D_MA200B／M_MA200', mmdd(nm.BASE), mmdd(nm.D_MA200B), mmdd(nm.M_MA200))
for c in ('BASE', 'D_MA200B', 'M_MA200'):
    x = m3['main'][c]['full_ex2008']; print('扣 2008 主跑', c, round(x['CAGR'] * 100, 2), round(x['maxDD'] * 100, 2), round(x['calmar'], 3))
print('全期日曆天', {c: round((nm[c].iloc[-1] / nm[c].iloc[0]) ** (365.25 / (nm.index[-1] - nm.index[0]).days) * 100 - 100, 2) for c in ('BASE', 'D_MA200B', 'M_MA200')})
L = m3['labels']['D_MA200B']
print('D_MA200B 訓練 cagr 中位數', round(L['train']['cagr_med'] * 100, 2), '基底', round(m3['base_paths']['train']['cagr_med'] * 100, 2),
      '| 驗證 MDD 中位數', round(L['valid']['mdd_med'] * 100, 2), '基底', round(m3['base_paths']['valid']['mdd_med'] * 100, 2), '| 研究員 dMDD_med_pp', round(r['judge']['D_MA200B']['valid']['dMDD_med_pp'], 2))
print('D_MA200B 扣 2008 全期 dC 正條數', L['full_ex2008']['dC_pos'], '；訓練扣 2008 dC', round(L['train_ex2008']['dC_med'], 3), '正', L['train_ex2008']['dC_pos'], '年化差', round(L['train_ex2008']['dCAGR_med_pp'], 2),
      '；訓練扣 2008 Calmar 中位數 格／基底', round(L['train_ex2008']['calmar_med'], 3), '/ 研究員 path_medians', round(r['path_medians']['BASE']['train_ex2008']['calmar'], 3))
LABS = [f'{c}萬|+{s}' for s in range(4) for c in (60, 80, 100, 150, 200)]
def bear(s, a, z):
    x = s.loc[a:z].values; return (x / np.maximum.accumulate(x) - 1).min()
for cell, s54, yrs in (('D_MA200B', 'MA120_CASH', ('2008',)), ('M_MA200', 'MA120_CASH', ('2008', '2011')), ('M_MA200_SAT', 'MA120_CASH', ('2008',))):
    for y in yrs:
        d = [(bear(npth[f'{cell}|{l}'], y, y + '-12-31') - bear(s54p[f'{s54}|{l}'], y, y + '-12-31')) * 100 for l in LABS]
        print(f'  {cell}−{s54} {y} 段內跌幅差 中位數 {np.median(d):+.2f}pp 較淺條數 {sum(x > 0 for x in d)}；主跑差 {(bear(nm[cell], y, y + "-12-31") - bear(s54p[f"{s54}|100萬|+0"], y, y + "-12-31")) * 100:+.2f}')
for col in ('M_MA200_SAT', 'M_MA200_SAT|ideal_tclose'):
    print(' ', col, '2008 段內跌幅', round(bear(nm[col], '2008', '2008-12-31') * 100, 2), '改善', round((bear(nm[col], '2008', '2008-12-31') - bear(nm.BASE, '2008', '2008-12-31')) * 100, 2))
d = [(bear(npth[f'M_MA200_SAT|{l}'], '2008', '2008-12-31') - bear(npth[f'BASE|{l}'], '2008', '2008-12-31')) * 100 for l in LABS]; print('  SAT 2008 改善 20 條中位數', round(np.median(d), 2))
# DSR（自寫，同 Bailey & López de Prado；N=4382、年化 SR 變異 0.25、245 日）
def dsr(nav, a, z, N=4382):
    idx = nav.index; lo = pd.Period(a, 'M').to_timestamp(); hi = pd.Period(z, 'M').to_timestamp(how='end')
    w = np.flatnonzero((idx >= lo) & (idx <= hi)); s = nav.values[max(w[0] - 1, 0):w[-1] + 1]; rr = np.diff(s) / s[:-1]
    sr = rr.mean() / rr.std(ddof=1); n = len(rr); sk = pd.Series(rr).skew(); ku = pd.Series(rr).kurt() + 3
    nd = NormalDist(); v = 0.25 / 245; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))
print('DSR D_MA200B 驗證／全期', round(dsr(nm.D_MA200B, '2019-01', '2026-10'), 3), round(dsr(nm.D_MA200B, '2008-01', '2026-10'), 3), '基底驗證', round(dsr(nm.BASE, '2019-01', '2026-10'), 3),
      '| results n_trials', r['reports']['D_MA200B']['n_trials'], round(r['reports']['D_MA200B']['train_valid']['驗證_2019-01～2026-10']['dsr'], 3))
print('敏感度 D_MA200B 驗證 vs_bench：', {k: round(v['D_MA200B']['vs_bench']['valid_CAGR_pp'], 2) if 'vs_bench' in v.get('D_MA200B', {}) and 'valid_CAGR_pp' in v['D_MA200B']['vs_bench'] else list(v.get('D_MA200B', {}).keys())[:5] for k, v in r['sensitivity'].items()})
