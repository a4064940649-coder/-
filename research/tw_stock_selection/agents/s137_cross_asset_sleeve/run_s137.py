#!/usr/bin/env python3
"""S137 執行：python3 -I -B run_s137.py train | valid"""
import json, sys, datetime
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s137lib as S

FILES = ['s137lib.py', 'run_s137.py', 'prep.py', '../s134_market_switch/s134lib.py']
DATA = [S.BASE, S.ETF]


def r4(d):
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()}


def corr_block(b, R, start, end, wts_cells):
    sp = S.stock_part(b, start, end)
    ra = b['navC'].pct_change().loc[start:end]
    out = {}
    for c in ['0050', '00679B', '00635U']:
        a = S.asset_ret(b, R, c)
        out[c] = dict(vs_stock_part=float(a.reindex(sp.index).corr(sp)), vs_surge_acct=float(a.reindex(ra.index).corr(ra)))
    for nm, w in wts_cells.items():
        s = S.sleeve_ret(b, R, w)
        out['sleeve_' + nm] = dict(vs_stock_part=float(s.reindex(sp.index).corr(sp)), vs_surge_acct=float(s.reindex(ra.index).corr(ra)))
    out['n_days_stock_part'] = int(len(sp))
    return out


def train():
    b, R = S.load(S.TRAIN[1])
    a, z = S.TRAIN
    mb = S.met(S.base_ret(b, a, z))
    res = {'base': r4(mb), 'cells': {}, 'controls': {}}
    for nm, w in S.GRID.items():
        o = S.simulate(b, R, w, a, z)
        m = S.met(o['ret']); g = S.gates(m, mb)
        res['cells'][nm] = dict(r4(m), cost=o['cost'], n_reb=o['n_reb'], short_days=o['short_days'], gates=g, all3=all(g.values()))
    for nm, w in S.CONTROLS.items():
        o = S.simulate(b, R, w, a, z); res['controls'][nm] = dict(r4(S.met(o['ret'])), cost=o['cost'])
    res['corr'] = corr_block(b, R, a, z, S.GRID)
    passed = [k for k, v in res['cells'].items() if v['all3']]
    pool = passed if passed else list(res['cells'])
    pick = max(pool, key=lambda k: res['cells'][k]['calmar'])
    res['pick'] = pick; res['none_passed'] = not passed
    json.dump(res, open(HERE / 'results_train.json', 'w'), ensure_ascii=False, indent=1)
    pre = S.sha(HERE / 'PREREG.txt')
    assert pre == open(HERE / 'PREREG.sha256').read().strip()
    c = res['cells'][pick]
    lines = [f'S137 FROZEN（訓練期 {a}～{z} 依 PREREG 第七節選出；驗證期只跑一次）',
             f'時間 {datetime.datetime.now(datetime.timezone.utc).isoformat()}',
             f'PREREG.txt sha256 {pre}',
             f'訓練期無格過三項門檻（依規則凍結 Calmar 最高一格，判定只能是未通過）：{not passed}',
             f'凍結：{pick} {S.GRID[pick]}  訓練期 年化 {c["CAGR"]:.4f} MDD {c["maxDD"]:.4f} Calmar {c["calmar"]:.3f} Sharpe {c["sharpe"]:.3f}',
             f'原版 SURGE 訓練期：年化 {mb["CAGR"]:.4f} MDD {mb["maxDD"]:.4f} Calmar {mb["calmar"]:.3f} Sharpe {mb["sharpe"]:.3f}']
    lines += [f'code {f} {S.sha(HERE / f)}' for f in FILES] + [f'data {p.name} {S.sha(p)}' for p in DATA]
    (HERE / 'FROZEN.txt').write_text('\n'.join(lines) + '\n')
    (HERE / 'FROZEN.sha256').write_text(S.sha(HERE / 'FROZEN.txt') + '\n')
    print(json.dumps(res, ensure_ascii=False, indent=1)); print('\n'.join(lines))


def valid():
    out = HERE / 'results_valid.json'
    if out.exists(): sys.exit('results_valid.json 已存在，驗證期只跑一次')
    fz = (HERE / 'FROZEN.txt').read_text()
    assert S.sha(HERE / 'FROZEN.txt') == (HERE / 'FROZEN.sha256').read_text().strip()
    fix = HERE / 'FROZEN_FIX.txt'   # 資料日曆修正（見 FROZEN_FIX.txt）：以修正檔的雜湊覆蓋 prep.py、etf_tr.csv.gz、run_s137.py
    assert S.sha(fix) == (HERE / 'FROZEN_FIX.sha256').read_text().strip()
    over = {ln.split()[1]: ln.split()[2] for ln in fix.read_text().splitlines() if ln.startswith('code ') or ln.startswith('data ')}
    assert S.sha(HERE / 'run_s137.py') == over['run_s137.py']
    for ln in fz.splitlines():
        if ln.startswith('code ') or ln.startswith('data '):
            if ln.split()[1] in over: ln = ' '.join(ln.split()[:2] + [over[ln.split()[1]]])
            _, f, h = ln.split()
            p = HERE / f if ln.startswith('code ') else {x.name: x for x in DATA}[f]
            assert S.sha(p) == h, f'sha 不符 {f}'
    tr = json.load(open(HERE / 'results_train.json'))
    pick = tr['pick']
    b, R = S.load(S.VALID[1])
    a, z = S.VALID
    rb = S.base_ret(b, a, z); mb = S.met(rb)
    res = {'pick': pick, 'base': r4(mb), 'base_yearly': S.yearly(rb), 'base_2022': S.seg(rb, '2022-01-03', '2022-12-30'),
           'cells': {}, 'controls': {}}
    for nm, w in list(S.GRID.items()):
        o = S.simulate(b, R, w, a, z); o2 = S.simulate(b, R, w, a, z, cost_mult=2.0)
        m = S.met(o['ret']); g = S.gates(m, mb)
        res['cells'][nm] = dict(r4(m), cost=o['cost'], n_reb=o['n_reb'], short_days=o['short_days'], gates=g,
                                cost2=r4(S.met(o2['ret'])), yearly=S.yearly(o['ret']), y2022=S.seg(o['ret'], '2022-01-03', '2022-12-30'))
        if nm == pick:
            o['ret'].rename('ret').to_csv(HERE / f'valid_daily_{nm}.csv.gz', float_format='%.10g')
    for nm, w in S.CONTROLS.items():
        o = S.simulate(b, R, w, a, z); res['controls'][nm] = dict(r4(S.met(o['ret'])), y2022=S.seg(o['ret'], '2022-01-03', '2022-12-30'))
    c = res['cells'][pick]
    j = dict(c['gates']); j['J4_dsr'] = bool(c['dsr'] > 0.95)
    res['judge'] = dict(j, all4=all(j.values()), train_passed=not tr['none_passed'], verdict='通過' if (all(j.values()) and not tr['none_passed']) else '未通過')
    res['corr'] = corr_block(b, R, a, z, S.GRID)
    res['asset_2022'] = {k: S.seg(S.asset_ret(b, R, k).loc[a:z], '2022-01-03', '2022-12-30') for k in ['0050', '00679B', '00635U']}
    res['asset_valid'] = {k: r4(S.met(S.asset_ret(b, R, k).loc[a:z])) for k in ['0050', '00679B', '00635U']}
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'train': train, 'valid': valid}[sys.argv[1]]()
