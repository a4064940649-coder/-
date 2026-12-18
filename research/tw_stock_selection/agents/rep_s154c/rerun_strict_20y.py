#!/usr/bin/env python3
"""REP-S154 補件（MON-SITE-20Y C1）：把「fresh start 2006-10-20」那一段的逐日淨值與逐年存檔。
執行：python3 -I -B rerun_strict_20y.py
這不是新試驗：與 agents/rep_s154/audit_3_coverage_exdiv.py 第 1～4、27、64～66 行逐字相同的呼叫
（同一支 replib.py、同規則 B2／with_early=True、同名單 SG、同輸入檔），只多了「存檔」。選股試驗數 +0。
原程式與 replib.py 都沒有改、沒有複製；直接 import 原 replib（sha256 於執行時核對）。
"""
import sys, json, hashlib, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
REP = HERE.parent / 'rep_s154'
sys.path.insert(0, str(REP))
import numpy as np, pandas as pd, replib as L

t_start = time.time()


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ---- 0. 程式與輸入指紋
code_sha = {l.split()[1]: l.split()[0] for l in (REP / 'code.sha256').read_text().split('\n') if l.strip()}
lib_sha = sha(REP / 'replib.py')
LOG_LINE = (REP / 'audit_3_coverage_exdiv.log').read_text().rstrip('\n').split('\n')[-1]
inputs = {}
for p in [REP / 'replib.py', REP / 'audit_3_coverage_exdiv.py', REP / 'audit_3_coverage_exdiv.log', L.OFF / 'panel_cs.npz', L.OFF / 'innov.npz', L.OFF / 'e50_ohlc.csv',
          L.E50_OLD, L.E50_OFF, L.REV_CSV, L.RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz'] + sorted((L.RS / 'data_panel/panel').glob('*.parquet')):
    inputs[str(p)] = dict(bytes=p.stat().st_size, sha256=sha(p))

# ---- 1. 與 audit_3_coverage_exdiv.py 相同的呼叫（第 3、4、27、64、65 行）
raw = L.assemble('2005-01-03'); P = L.derive(raw, '2006-01-02'); I = P.IDX
Z, M = L.surge(P, 'B2', '2006-01', True); SG = L.signals(P, Z)
nav, tr, st = L.simulate(P, SG)                                   # 第 27 行：帳戶 2006-01-02 開張（原程式在 fresh start 之前也跑了這一次）
P.t0 = int(I.searchsorted(pd.Timestamp('2006-10-20'))); n2, t2, s2 = L.simulate(P, SG)   # 第 64 行
b = pd.Series(P.E50, index=I).reindex(n2.index)                   # 第 65 行
# 第 66 行的字串，逐字相同的格式
line = ' '.join(str(x) for x in ('fresh start 2006-10-20: cagr', L.cagr(n2), L.drawdown(n2), 'final', n2.iloc[-1], 'years win', sum(y['win'] for y in L.yearly(n2, b))))
print(line)
print('LOG :', LOG_LINE)
match_line = (line == LOG_LINE)
print('逐字相符' if match_line else '!!! 不相符：停止，不調整', flush=True)

# ---- 2. 存檔（不論相符與否都照實存；不相符時檔名加 MISMATCH）
tag = '' if match_line else '_MISMATCH'
yr = L.yearly(n2, b); dd = L.drawdown(n2); dd50 = L.drawdown(b)
navdf = pd.DataFrame({'strict_nav': n2, 'e50_tr_index': b, 'e50_per_1m': b / b.iloc[0] * 1e6, 'stock_w': s2['stock_w'], 'npos': s2['npos']}).rename_axis('date')
navdf.to_csv(HERE / f'nav_strict_2006_10_20{tag}.csv.gz', float_format='%.17g', compression={'method': 'gzip', 'mtime': 0})
t2.drop(columns=['j']).to_csv(HERE / f'trades_strict{tag}.csv.gz', index=False, compression={'method': 'gzip', 'mtime': 0})

# 帳戶 2006-01 開張版：同一次執行的 nav（第 27 行），取 2006-10-20 起的窗（網站現有逐年 21 列的算法）
w = nav.loc[n2.index[0]:]; bw = b
yrA = L.yearly(w, bw)
stored = pd.read_csv(REP / 'nav_rep_2006_2026.csv.gz', parse_dates=['date']).set_index('date')['V_BRIDGE']
chkA = float((nav.round(2) - stored.reindex(nav.index)).abs().max())

rows = []
for a, c in zip(yr, yrA):
    assert a['year'] == c['year'] and abs(a['e0050'] - c['e0050']) < 1e-15
    g = n2[n2.index.year == a['year']]
    rows.append(dict(year=a['year'], first_day=str(g.index[0].date()), last_day=str(g.index[-1].date()), nav_end=float(g.iloc[-1]),
                     strict=a['strat'], e0050=a['e0050'], strict_minus_0050=a['strat'] - a['e0050'], strict_win=a['win'],
                     acct2006_01=c['strat'], acct2006_01_minus_0050=c['strat'] - c['e0050'], acct2006_01_win=c['win'], strict_minus_acct2006_01=a['strat'] - c['strat']))
ydf = pd.DataFrame(rows); ydf.to_csv(HERE / f'yearly_strict{tag}.csv', index=False, float_format='%.17g')

# 2006-10-20 時兩個帳戶的狀態（解釋差異用）
d0 = n2.index[0]
open_at = tr[(tr['ent_date'] <= d0) & ((tr['exit_date'] > d0) | (tr['why'] == 'open_end'))]
state = dict(date=str(d0.date()), acct2006_01_nav=float(nav.loc[d0]), acct2006_01_npos=float(st['npos'].loc[d0]), acct2006_01_stock_w=float(st['stock_w'].loc[d0]),
             acct2006_01_open_positions=[dict(code=c, ent=str(e.date()), exit=str(z.date()), why=y, ret=float(r)) for c, e, z, y, r in
                                         zip(open_at['code'], open_at['ent_date'], open_at['exit_date'], open_at['why'], open_at['ret'])],
             strict_first_entry=str(t2['ent_date'].min().date()), strict_n_trades=int(len(t2)), acct2006_01_n_trades=int(len(tr)),
             acct2006_01_n_trades_entered_after_d0=int((tr['ent_date'] > d0).sum()))

out = dict(task='REP-S154 補件（MON-SITE-20Y C1）', trials_added=0, replib_sha256=lib_sha, replib_sha256_registered=code_sha.get('replib.py'),
           replib_unchanged=bool(lib_sha == code_sha.get('replib.py')),
           call='assemble(2005-01-03) → derive(start=2006-01-02) → surge(B2, 2006-01, with_early=True) → signals(shift=0) → simulate() → P.t0=2006-10-20 → simulate()',
           log_line=LOG_LINE, new_line=line, line_identical=match_line,
           strict=dict(start=str(n2.index[0].date()), end=str(n2.index[-1].date()), days=int((n2.index[-1] - n2.index[0]).days), n_rows=int(len(n2)),
                       cagr=L.cagr(n2), dd=dd, final=float(n2.iloc[-1]), years=len(yr), years_win=int(sum(y['win'] for y in yr)), years_lost=[y['year'] for y in yr if not y['win']],
                       cagr_0050=L.cagr(b), dd_0050=dd50, final_per_1m_0050=float(b.iloc[-1] / b.iloc[0] * 1e6), counts=s2['cnt'], yearly=yr),
           acct2006_01_window=dict(cagr=L.cagr(w), dd=L.drawdown(w), final_per_1m=float(w.iloc[-1] / w.iloc[0] * 1e6), years_win=int(sum(y['win'] for y in yrA)),
                                   years_lost=[y['year'] for y in yrA if not y['win']], yearly=yrA, nav_max_abs_diff_vs_stored_file=chkA),
           state_at_start=state, inputs=inputs, runtime_s=round(time.time() - t_start, 1))
(HERE / f'out_strict{tag}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(ydf.to_string())
print({k: v for k, v in out['strict'].items() if k != 'yearly'})
print({k: v for k, v in out['acct2006_01_window'].items() if k != 'yearly'})
print(state)
sys.exit(0 if match_line else 2)
