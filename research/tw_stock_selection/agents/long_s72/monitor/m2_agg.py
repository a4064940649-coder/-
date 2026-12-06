# MON-21：從 m1_out.json（監控員自己重跑的結果）彙總 FINDINGS 的每個數字，並與 results.json 比對。python3 -I -B m2_agg.py
import json, numpy as np, pandas as pd
H = '/home/user/-/research/tw_stock_selection/agents/long_s72/'
M = json.load(open(H + 'monitor/m1_out.json')); R = json.load(open(H + 'results.json'))
pp = lambda x: round(100 * x, 2)
def dist(a, cur, n_div=None):
    a = np.asarray(a, float); k = int((a >= cur).sum())
    return dict(med=float(np.median(a)), p5=float(np.percentile(a, 5)), p95=float(np.percentile(a, 95)), mx=float(a.max()), mn=float(a.min()),
                diff_pp=(cur - float(np.median(a))) * 100, pct=float((a < cur).mean() * 100), k=k, p=(1 + k) / (len(a) + 1), cur=cur)
def verdict(d):
    return '明確' if d['p'] < 0.05 and d['diff_pp'] >= 5 else ('小' if d['p'] < 0.05 else '看不出')
CV = {'c': 'CAGR', 'cal': 'CAGR_cal', 'mdd': 'maxDD'}
WIN = ['train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'd05_1003_1812', 'o16_18', 'o19_23', 'o24_26', 'orig_1507_2610']
maxdiff = [0.0, '']
def chk(tag, mine, theirs):
    d = abs(mine - theirs) * (100 if abs(theirs) < 5 else 1)
    if d > maxdiff[0]: maxdiff[0] = d; maxdiff[1] = tag
print('== 1. P1 300 次（主路徑）各口徑：現行／中位數／P5～P95／最高／差／百分位／≥現行次數／p／等級')
for var in ('v3s', 'v3x125', 'v3x2', 'v2s'):
    cur = M['cur'][var]; dr = M['P1'][var]
    for w in WIN:
        for cv in ('c', 'cal'):
            d = dist([x[w][cv] for x in dr], cur[w][cv]); rr = R['placebo'][f'P1_{var}']['windows'][w][CV[cv]]
            chk(f'{var}{w}{cv}med', d['med'], rr['median']); chk(f'{var}{w}{cv}cur', d['cur'], rr['current']); chk(f'{var}{w}{cv}p', d['p'], rr['p_one_sided'])
            if var == 'v3s' or (cv == 'c' and w in ('train', 'valid', 'full', 'd05_1003_1812')):
                print(var, w, cv, pp(d['cur']), pp(d['med']), f"{pp(d['p5'])}～{pp(d['p95'])}", 'max', pp(d['mx']), 'diff', round(d['diff_pp'], 2), 'pct', round(d['pct'], 1), 'k', d['k'], 'p', round(d['p'], 4), verdict(d),
                      '| results p', round(rr['p_one_sided'], 4), 'k', rr['n_ge_current'])
    for w in ('full', 'valid'):
        d = dist([x[w]['mdd'] for x in dr], cur[w]['mdd'])
        if var == 'v3s': print(var, w, 'MDD cur', pp(d['cur']), 'P1 med', pp(d['med']), 'pct', round(d['pct'], 1), 'p', round(d['p'], 3))
print('== 2. 20 條路徑')
c20 = M['cur20']; keys = list(c20)
for w in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812'):
    cm = float(np.median([c20[k][w]['c'] for k in keys]))
    meds = [float(np.median([M['P1_20'][str(i)][k][w]['c'] for k in keys])) for i in range(30)]
    d = dist(meds, cm)
    pdiff = [float(np.median([(c20[k][w]['c'] - M['P1_20'][str(i)][k][w]['c']) * 100 for k in keys])) for i in range(30)]
    allp = np.array([M['P1_20'][str(i)][k][w]['c'] for i in range(30) for k in keys])
    rr = R['P1_paths20'][w]['CAGR']
    chk('p20' + w, d['med'], rr['draw_medians']['median']); chk('c20' + w, cm, R['current_paths20_median'][w]['CAGR'])
    print(w, 'cur20med', pp(cm), 'P1 30 med', pp(d['med']), f"({pp(d['p5'])}～{pp(d['p95'])}, max {pp(d['mx'])})", 'p', round(d['p'], 3),
          'paired med', round(float(np.median(pdiff)), 2), f'({round(min(pdiff),2)}～{round(max(pdiff),2)})', '600 max', pp(allp.max()), '600 >=cur', int((allp >= cm).sum()))
print('== 3. 七段空頭（主路徑）現行／P1 中位數（P5～P95）／百分位（P1 更深比例）／p；段內報酬 現行／P1 中位數')
dr = M['P1']['v3s']; cur = M['cur']['v3s']
for b in cur['bear']:
    d = dist([x['bear'][b]['mdd'] for x in dr], cur['bear'][b]['mdd']); e = dist([x['bear'][b]['ret'] for x in dr], cur['bear'][b]['ret'])
    print(b, pp(d['cur']), pp(d['med']), f"({pp(d['p5'])}～{pp(d['p95'])})", round(d['pct'], 1), round(d['p'], 3), '| ret', pp(e['cur']), pp(e['med']))
print('== 4. 逐年百分位')
print({y: round(dist([x['yr'][y] for x in dr], cur['yr'][y])['pct'], 1) for y in cur['yr']})
print('2012 cur', pp(cur['yr']['2012']), 'P1 med', pp(np.median([x['yr']['2012'] for x in dr])), '2020 cur', pp(cur['yr']['2020']), 'med', pp(np.median([x['yr']['2020'] for x in dr])))
print('== 5. P2／P6（前 25 次，自己重跑；對檔案淨值見 m1）——全部 300 次的中位數另在 m3 由 nav 檔算')
for kind in ('P2', 'P6'):
    for w in ('train', 'valid', 'full', 'A_0801_1506'):
        print(kind, w, '25 次中位數', pp(np.median([x[w]['c'] for x in M[kind]])))
print('== 6. 換手（主路徑；現行／P1 300 次中位數）')
for f in ('n_tgt', 'npos', 'idle', 'n_closed', 'hold'):
    print(f, round(cur[f], 3), round(float(np.nanmedian([x[f] for x in dr])), 3))
print('== 7. 確定性排名：主路徑／20 條中位數／對現行逐條配對差中位數（正條數）')
for kind, dd in M['det'].items():
    row = []
    for w in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812'):
        main = dd['100萬|+0'][w]['c']; med = float(np.median([dd[k][w]['c'] for k in keys]))
        df = np.array([(dd[k][w]['c'] - c20[k][w]['c']) * 100 for k in keys])
        pct = float((np.array([x[w]['c'] for x in dr]) < main).mean() * 100)
        row.append(f"{w}:{pp(main)}/{pp(med)}/{round(float(np.median(df)),2)}({int((df>1e-9).sum())}) P1pct {round(pct,1)}")
        chk(kind + w, main, R['deterministic'][kind]['main'][w]['CAGR'])
    print(kind, ' | '.join(row))
    print('   MDD20med full', pp(np.median([dd[k]['full']['mdd'] for k in keys])), 'bears main', {b: pp(v['mdd']) for b, v in dd['100萬|+0']['bear'].items()})
print('== 8. 0050（long_base_v3 基底檔 e50C，自己算）')
b = pd.read_csv('/home/user/-/research/tw_stock_selection/agents/long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['e50C']
def win(s, a, z):
    st = pd.Period(a, 'M').start_time; en = pd.Period(z, 'M').end_time
    pre = s[s.index < st]; x = pd.concat([pre.iloc[-1:], s[(s.index >= st) & (s.index <= en)]]) if len(pre) else s[(s.index >= st) & (s.index <= en)]
    g = x.iloc[-1] / x.iloc[0]; return g ** (245 / (len(x) - 1)) - 1, g ** (365.25 / (x.index[-1] - x.index[0]).days) - 1
for w, (a, z) in dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), full=('2008-01', '2026-10')).items():
    e, ec = win(b, a, z); med = float(np.median([x[w]['c'] for x in dr]))
    print(w, '0050', pp(e), pp(ec), 'shell-0050', round((med - e) * 100, 2), 'cur-0050', round((cur[w]['c'] - e) * 100, 2))
print('== 9. 驗收型檢查：現行主路徑 v3s 驗證', pp(cur['valid']['c']), '現行 20 條中位數驗證', pp(np.median([c20[k]['valid']['c'] for k in keys])),
      '期末', round(cur['final'], 2), '20 條期末對 results', max(abs(c20[k]['final'] - R['current_paths20'][k]['turn']['final']) for k in keys))
print('== 與 results.json 最大差（百分點或比值）', maxdiff)
print('meta', M['meta'])
