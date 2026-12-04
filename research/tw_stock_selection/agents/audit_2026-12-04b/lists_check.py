#!/usr/bin/env python3
"""任務 1(c) 名單影響＋任務 2：用正式名單產生器 make_list.py（只 import、不改檔、-B 不寫 pycache）在記憶體裡換掉兩樣東西重算名單：
  除權息：X0＝現行；X1＝事件日休市者順延到下一個交易日（規則 (a) 不變）；X2＝順延＋順延事件一律用 TWT49U 參考價
  營收：  R0＝現行（tw_revenue.csv 到 2026-09＋倉庫只補更新的月份）；R1＝2026-09 上市改用倉庫最新彙總表；R2＝倉庫有的近月份全部以倉庫最新版覆蓋基底檔上市數字
訊號月份：2026-10（訊號日照規則）、2026-11（已出的名單，訊號日 2026-11-11）、TRIAL＝10 月營收＋最新收盤日（12/11 名單的替身，11 月營收還沒到齊）。
倉庫本機沒有的營收 blob 從 raw/tsd_extra/revenue_raw（逐位元封存，檔名帶 blob sha）補，不連外。用法：python3 -I -B lists_check.py"""
import sys, json, gzip, hashlib, subprocess, os, io, tempfile, shutil
from pathlib import Path
import numpy as np, pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection')
HERE = Path(__file__).resolve().parent
RR = RS / 'raw/tsd_extra/revenue_raw'
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/aud1204b_lists'); TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(RS / 'agents/s18_live_list/live_surge'))
import make_list as ML
os.environ['GIT_NO_LAZY_FETCH'] = '1'
# ---- 本機沒有的 blob 由封存補（先驗 sha）
SHA = {}
for p in list(RR.glob('first/**/*.csv.gz')) + list(RR.glob('rev/**/*.gz')):
    if 'revenue_hist' in str(p) or 'revenue_seen' in str(p):
        b = gzip.open(p).read(); SHA[hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()] = b
LOCAL = set(x.split()[0] for x in subprocess.run(['git', '-C', ML.RAW_DEFAULT, 'cat-file', '--batch-check', '--batch-all-objects'], capture_output=True, text=True).stdout.splitlines())
_read0 = ML.Repo.read
FALLBACK = set()
def _read(self, shas):
    loc = [s for s in shas if s in LOCAL]; out = _read0(self, loc) if loc else {}
    for s in shas:
        if s not in out:
            out[s] = SHA[s]; FALLBACK.add(s)          # 封存也沒有就 KeyError（不猜）
    return out
ML.Repo.read = _read
# ---- 除權息變體
_fix0 = ML.exright_fix_chg
XMODE = ['X0']; XLOG = []
def _fix(IDX, COLS, C, CHG, MK, ev):
    if XMODE[0] == 'X0': return _fix0(IDX, COLS, C, CHG, MK, ev)
    idx = pd.DatetimeIndex(IDX); ev = ev.copy()
    pos = idx.searchsorted(ev['date'].values)
    non = (~ev['date'].isin(idx)).to_numpy() & (pos < len(idx)) & (ev['date'] >= idx[0]).to_numpy()
    ev['orig_date'] = ev['date']; ev['postponed'] = non
    ev.loc[non, 'date'] = idx[pos[non]]
    ev = ev.sort_values('postponed', kind='stable').drop_duplicates(['date', 'code'], keep='first')
    CHG_in = np.array(CHG, dtype=float, copy=True)
    out, info, zx, m3 = _fix0(IDX, COLS, C, CHG, MK, ev)
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(idx)}
    XLOG.clear()
    for d, od, c, ref in ev.loc[ev['postponed'], ['date', 'orig_date', 'code', 'ref_price']].itertuples(index=False):
        if c not in ci: continue
        t, j = di[d], ci[c]
        if XMODE[0] == 'X2' and MK[t, j] == 1 and np.isfinite(C[t, j]) and C[t, j] > 0 and 0.899 <= C[t, j] / ref <= 1.101:
            out[t, j] = C[t, j] - ref
        XLOG.append(dict(orig_date=str(od.date()), date=str(d.date()), code=c, ref_price=float(ref), close=float(C[t, j]), chg_official=float(CHG_in[t, j]), chg_used=float(out[t, j])))
    return out, info, zx, m3
ML.exright_fix_chg = _fix
# ---- 營收變體：做出暫存的基底檔（只在 scratchpad）
base = pd.read_csv(ML.REV_DEFAULT, dtype={'code': str})
def latest(mon):
    cand = sorted((RR / 'rev/mops/revenue_hist').glob(f'{mon}_twse.csv.*.gz'), key=lambda q: q.stat().st_mtime)
    p = cand[-1] if cand else RR / f'first/mops/revenue_hist/{mon}_twse.csv.gz'
    d = pd.read_csv(p, dtype={'stock_id': str}); d = d[d['stock_id'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates('stock_id')
    return d.set_index('stock_id')['當月營收']
def make_rev(months):
    b = base.copy(); cells = []
    for mon in months:
        L = latest(mon); m = (b['month'] == mon + '-01') & (b['market'] == 'sii') & b['code'].isin(L.index)
        new = b.loc[m, 'code'].map(L).astype(float)
        ch = m.copy(); ch[m] = (new - b.loc[m, 'revenue_k_twd']).abs() > 0.5
        for i in b.index[ch]: cells.append(dict(month=mon, code=b.at[i, 'code'], base=float(b.at[i, 'revenue_k_twd']), repo=float(new[i])))
        b.loc[m, 'revenue_k_twd'] = new
    return b, cells
REV = {'R0': (ML.REV_DEFAULT, [])}
for name, months in (('R1', ['2026-09']), ('R2', [str(p) for p in pd.period_range('2015-01', '2026-09', freq='M') if (RR / f'first/mops/revenue_hist/{p}_twse.csv.gz').exists()])):
    b, cells = make_rev(months); f = TMP / f'tw_revenue_{name}.csv'; b.to_csv(f, index=False); REV[name] = (str(f), cells)
    print(name, '覆蓋格數', len(cells), sorted({c['code'] for c in cells}))
AFF = sorted({c['code'] for c in REV['R2'][1]})
_sig0 = ML.signal_day
def run(month, rmode, xmode, trial=False, cutoff=None):
    XMODE[0] = xmode
    D = ML.Data([ML.RAW_DEFAULT], rev_csv=REV[rmode][0], rev_cutoff=cutoff)
    ML.signal_day = (lambda D_, m, deadline=False: (len(D_.dates) - 1, None, '')) if trial else _sig0
    try:
        res = ML.compute(D, month, exright=True, deadline=True, reduce=True, extra_codes=AFF)
    finally:
        ML.signal_day = _sig0
    S = D.surge_table()
    row = res['_row']; ci = res['_ci']
    aff = {c: {k: row(ci[c])[k] for k in ('surge', 'rank_ma', 'in_univ', 'above_ma60', 'dist_ma60', 'ret20', 'close')} for c in AFF if c in ci}
    allr = {str(c): row(j) for c, j in ci.items()}
    return dict(status=res['status'], sig_date=res.get('sig_date'), exec_date=res.get('exec_date'), n_univ_surge=res.get('n_univ_surge'), n_ma=res.get('n_ma'),
                top20=[(r['code'], round(r['surge'], 4)) for r in res.get('top20', [])], f1=[r['code'] for r in res.get('f1', [])],
                top25_cut=None, affected=aff, rev_info=D.rev_info.get('supplement'), xlog=list(XLOG) if xmode != 'X0' else [],
                exright={k: v for k, v in (res.get('exright') or {}).items() if k in ('n_twt49u', 'twt49u_last', 'unverified')}), allr, S, D
out = dict(rev_cells=REV['R2'][1], affected_codes=AFF, runs={})
CASES = [('2026-10', False, None), ('2026-11', False, '2026-11-11T14:00:00Z'), ('2026-11', True, None)]
for month, trial, cutoff in CASES:
    key = ('TRIAL_' if trial else '') + month
    base_run = None
    for rmode, xmode in (('R0', 'X0'), ('R0', 'X1'), ('R0', 'X2'), ('R1', 'X0'), ('R2', 'X0')):
        r, allr, S, D = run(month, rmode, xmode, trial, cutoff)
        if base_run is None: base_run = (r, allr)
        b, ballr = base_run
        r['top20_same_codes_and_order'] = [c for c, _ in r['top20']] == [c for c, _ in b['top20']]
        r['f1_same'] = r['f1'] == b['f1']
        dd = [(c, abs((allr[c]['dist_ma60'] or 0) - (ballr[c]['dist_ma60'] or 0)), abs((allr[c]['ret20'] or 0) - (ballr[c]['ret20'] or 0)), abs((allr[c]['surge'] or 0) - (ballr[c]['surge'] or 0))) for c in allr if c in ballr]
        r['n_stocks_dist_ma60_changed'] = sum(1 for x in dd if x[1] > 1e-12); r['max_dist_ma60_change'] = max(x[1] for x in dd)
        r['max_ret20_change'] = max(x[2] for x in dd); r['n_stocks_surge_changed'] = sum(1 for x in dd if x[3] > 1e-12); r['max_surge_change'] = max(x[3] for x in dd)
        r['above_ma60_flips'] = [c for c in allr if c in ballr and allr[c]['above_ma60'] != ballr[c]['above_ma60'] and allr[c]['in_univ']]
        r['rank_changes_top30'] = [(c, ballr[c]['rank_ma'], allr[c]['rank_ma']) for c in allr if c in ballr and allr[c]['rank_ma'] != ballr[c]['rank_ma'] and min(allr[c]['rank_ma'] or 999, ballr[c]['rank_ma'] or 999) <= 30]
        r['surge_old_new'] = {c: (ballr[c]['surge'], allr[c]['surge'], ballr[c]['rank_ma'], allr[c]['rank_ma'], allr[c]['in_univ'], allr[c]['above_ma60']) for c in AFF if c in allr} if rmode != 'R0' else None
        out['runs'][f'{key}|{rmode}|{xmode}'] = r
        print(key, rmode, xmode, r['status'], r['sig_date'], 'n_ma', r['n_ma'], 'top20同', r['top20_same_codes_and_order'], 'F1同', r['f1_same'], r['f1'],
              '季線距離有變', r['n_stocks_dist_ma60_changed'], '%.2e' % r['max_dist_ma60_change'], '翻季線', r['above_ma60_flips'], 'SURGE有變', r['n_stocks_surge_changed'], round(r['max_surge_change'], 4), '名次變(前30)', r['rank_changes_top30'], flush=True)
        if rmode != 'R0':
            for c, v in r['surge_old_new'].items(): print('    ', c, [None if x is None else (round(x, 3) if isinstance(x, float) else x) for x in v])
        if xmode != 'X0': print('    順延事件', [(x['code'], x['date'], x['chg_official'], round(x['chg_used'], 3)) for x in r['xlog']])
# ---- 已出的 2026-11 名單（lists/2026-11.json）與 R0|X0 重算比對
pub = json.loads((RS / 'agents/s18_live_list/lists/2026-11.json').read_text())
r0 = out['runs']['2026-11|R0|X0']
out['published_2026_11'] = dict(sig_date=pub['sig_date'], top20=[r['code'] for r in pub['top20']], f1=[r['code'] for r in pub['f1']],
                                same_top20_as_recalc=[r['code'] for r in pub['top20']] == [c for c, _ in r0['top20']], same_f1=[r['code'] for r in pub['f1']] == r0['f1'])
print('已出 2026-11 名單 vs 重算', out['published_2026_11']['same_top20_as_recalc'], out['published_2026_11']['same_f1'])
# ---- 12/11 名單（11 月營收）：受影響股票的 24 個月基準（平均、標準差）新舊，與「進前 20 名所需 11 月營收」的移動
def surge_parts(rev_csv):
    D = ML.Data([ML.RAW_DEFAULT], rev_csv=rev_csv); D.surge_table(); Rv = D._Rv
    Dm = Rv - Rv.shift(12); m = pd.Period('2026-11', freq='M')
    mu = Dm.shift(1).rolling(24, min_periods=24).mean().loc[m]; sd = Dm.shift(1).rolling(24, min_periods=24).std(ddof=1).loc[m]
    return mu, sd, Rv.loc[pd.Period('2025-11', freq='M')], Rv.loc[pd.Period('2026-10', freq='M')]
thr = r0['top20'][-1][1]
mu0, sd0, ly, oc = surge_parts(REV['R0'][0]); mu2, sd2, _, _ = surge_parts(REV['R2'][0])
nov = {}
for c in AFF:
    need0 = ly[c] + mu0[c] + thr * sd0[c]; need2 = ly[c] + mu2[c] + thr * sd2[c]
    nov[c] = dict(mu_old=float(mu0[c]), mu_new=float(mu2[c]), sd_old=float(sd0[c]), sd_new=float(sd2[c]), rev_2025_11=float(ly[c]), rev_2026_10=float(oc[c]),
                  nov_rev_needed_old=float(need0), nov_rev_needed_new=float(need2), needed_shift_pct=float((need2 / need0 - 1) * 100), needed_vs_oct_rev=float(need2 / oc[c]),
                  surge_shift_if_nov_equals_oct=float((oc[c] - ly[c] - mu2[c]) / sd2[c] - (oc[c] - ly[c] - mu0[c]) / sd0[c]))
    print('  12月名單', c, {k: round(v, 3) for k, v in nov[c].items()})
out['dec_list_sensitivity'] = dict(threshold_surge_used=thr, note='門檻用 11/11 名單第 20 名的 SURGE；needed＝要達到這個 SURGE 所需的 11 月營收（千元）', per_code=nov)
out['blobs_served_from_tsd_extra_archive'] = len(FALLBACK)
json.dump(out, open(HERE / 'lists_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
shutil.rmtree(TMP, ignore_errors=True)
