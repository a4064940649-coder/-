#!/usr/bin/env python3
"""任務 1(c)：在沙盒重跑正式回測（official_nav/run_official.py 的複本，輸出全部改寫到 scratchpad；不覆蓋正式檔）。
用法：python3 -I -B rerun.py
三個版本：
  V0＝現行（不改，應重現 48.86／34.46／−31.61／381／46.42）
  V1＝單純順延：事件日不是交易日的 TWT49U 事件改掛到下一個交易日，規則 (a) 不變（只有官方漲跌價差＝0 的格子才改用參考價）
  R2＝任務 2 用：除權息不改，營收基底檔的上市數字以倉庫最新彙總表覆蓋（24 格、13 檔），看回測數字動不動
  V2＝順延＋強制：順延後的事件一律 CHG＝收盤 − TWT49U 參考價（收盤在參考價 ±10.1% 內才套；蓋掉官方已對「開盤競價基準」算的漲跌）
做法同 audit_daily/daily_check.py：字串替換 HERE／SITE／OUT，再插入一段 monkeypatch（只在複本裡包住 cslib.exright_fix_chg）。"""
import sys, json, subprocess, shutil, time
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
AG = HERE.parent
SITE = Path('/home/user/-/xq_scripts/site')
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/aud1204b')
PATCH = '''
# ---- AUD-1204b 沙盒 monkeypatch（只在複本裡）----
_MODE = %r
_orig_fix = cslib.exright_fix_chg
POSTPONED = []
def _fix(IDX, COLS, C, CHG, MK, ev):
    idx = pd.DatetimeIndex(IDX); ev = ev.copy()
    pos = idx.searchsorted(ev['date'].values)
    non = (~ev['date'].isin(idx)).to_numpy() & (pos < len(idx)) & (ev['date'] >= idx[0]).to_numpy()
    ev['orig_date'] = ev['date']; ev['postponed'] = non
    ev.loc[non, 'date'] = idx[pos[non]]
    ev = ev.sort_values('postponed', kind='stable').drop_duplicates(['date', 'code'], keep='first')     # 同日原本就有事件的留原本那筆
    CHG0 = np.array(CHG, dtype=float, copy=True)
    out, info = _orig_fix(IDX, COLS, C, CHG, MK, ev)
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(idx)}
    for d, od, c, ref in ev.loc[ev['postponed'], ['date', 'orig_date', 'code', 'ref_price']].itertuples(index=False):
        if c not in ci: continue
        t, j = di[d], ci[c]
        ok = MK[t, j] == 1 and np.isfinite(C[t, j]) and C[t, j] > 0
        if _MODE == 'V2' and ok and 0.899 <= C[t, j] / ref <= 1.101:
            out[t, j] = C[t, j] - ref
        POSTPONED.append(dict(orig_date=str(od.date()), date=str(d.date()), code=c, ref_price=float(ref), close=float(C[t, j]), listed_twse=bool(MK[t, j] == 1),
                              chg_official=float(CHG0[t, j]), chg_used=float(out[t, j])))
    info['n_postponed'] = len(POSTPONED); info['n_postponed_changed'] = sum(1 for x in POSTPONED if abs(x['chg_official'] - x['chg_used']) > 1e-9)
    return out, info
if _MODE in ('V1', 'V2'):
    cslib.exright_fix_chg = _fix
if _MODE == 'R2':                                            # 任務 2：營收基底檔的上市數字以倉庫最新彙總表覆蓋（暫存檔，只在 scratchpad）
    stlib.REV_CSV = _REV_R2
    for _m in (s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib):
        assert not hasattr(_m, 'REV_CSV')
'''
RR = AG.parent / 'raw/tsd_extra/revenue_raw'
def make_rev_r2():
    """同 lists_check.py 的 R2：倉庫有封存的月份（到 2026-09），基底檔上市（sii）數字改用倉庫最新版彙總表。"""
    b = pd.read_csv('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', dtype={'code': str}); n = 0
    for p in sorted((RR / 'first/mops/revenue_hist').glob('*_twse.csv.gz')):
        mon = p.name[:7]
        if mon > '2026-09': continue
        cand = sorted((RR / 'rev/mops/revenue_hist').glob(f'{mon}_twse.csv.*.gz'), key=lambda q: q.stat().st_mtime)
        d = pd.read_csv(cand[-1] if cand else p, dtype={'stock_id': str}); d = d[d['stock_id'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates('stock_id')
        L = d.set_index('stock_id')['當月營收']
        m = (b['month'] == mon + '-01') & (b['market'] == 'sii') & b['code'].isin(L.index)
        new = b.loc[m, 'code'].map(L).astype(float); n += int(((new - b.loc[m, 'revenue_k_twd']).abs() > 0.5).sum())
        b.loc[m, 'revenue_k_twd'] = new
    TMP.mkdir(parents=True, exist_ok=True); f = TMP / 'tw_revenue_R2.csv'; b.to_csv(f, index=False); print('R2 覆蓋格數', n)
    return str(f)
REV_R2 = None
def run(mode):
    d = TMP / mode; (d / 'site').mkdir(parents=True, exist_ok=True); (d / 'out').mkdir(exist_ok=True)
    src = (AG / 'official_nav' / 'run_official.py').read_text(encoding='utf-8')
    rep = [("HERE = Path(__file__).resolve().parent", f"HERE = Path({str(AG / 'official_nav')!r})"),
           ("SITE = Path('/home/user/-/xq_scripts/site')", f"SITE = Path({str(d / 'site')!r})"),
           ("OUT = HERE / 'out'; OUT.mkdir(exist_ok=True)", f"OUT = Path({str(d / 'out')!r})"),
           ("cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV                  # 2026-11-21 起：0050 官方含息序列\n",
            "cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV\n" + PATCH.replace('%r', repr(mode), 1).replace('_REV_R2', repr(REV_R2))),
           ("res['acceptance'] = acc\n", "res['acceptance'] = acc; res['postponed'] = POSTPONED\n"),
           ("assert acc['pass'], '驗收失敗'", "print('acc pass', acc['pass'])")]
    for a, b in rep:
        assert src.count(a) == 1, a
        src = src.replace(a, b)
    assert str(d / 'site') in src and str(d / 'out') in src and "/xq_scripts/site')" not in src
    (d / 'run_copy.py').write_text(src, encoding='utf-8')
    t0 = time.time()
    r = subprocess.run([sys.executable, '-I', '-B', str(d / 'run_copy.py')], capture_output=True, text=True,
                       env={'GIT_NO_LAZY_FETCH': '1', 'PATH': '/usr/bin:/bin:/usr/local/bin', 'HOME': '/root'})
    print(mode, 'rc', r.returncode, round(time.time() - t0), 's', (r.stderr or '')[-400:], flush=True)
    assert r.returncode == 0
    return d

def main():
    global REV_R2
    REV_R2 = make_rev_r2()
    out = {}
    for mode in ('V0', 'V1', 'V2', 'R2'):
        d = run(mode)
        res = json.loads((d / 'out' / 'res_official.json').read_text(encoding='utf-8'))
        e0 = res['strats']['E0|W10_70']
        nav = pd.read_csv(d / 'site' / 'navs_official.csv.gz')
        ref = pd.read_csv(SITE / 'navs_official.csv.gz')
        num = [c for c in ref.columns if c != 'date']
        o = dict(cagr_since2019=e0['std']['cagr_since2019'], cagr_full=e0['std']['cagr_full'], maxdd=e0['std']['maxdd'], n_trades_closed=e0['std']['n_trades_closed'],
                 paths_median=e0['paths_summary']['cagr19_median'], paths_min=e0['paths_summary']['cagr19_min'], paths_max=e0['paths_summary']['cagr19_max'],
                 final_nav=e0['std']['final_nav'], yearly=e0['std']['yearly'], exright_info=res['exright_info'],
                 nav_max_abs_diff_vs_official={c: float((nav[c] - ref[c]).abs().max()) for c in num},
                 nav_first_diff_date={c: (str(nav['date'][(nav[c] - ref[c]).abs() > 0].iloc[0]) if ((nav[c] - ref[c]).abs() > 0).any() else None) for c in num},
                 targets_same_as_official=None, postponed=res.get('postponed', []),
                 other_strats={k: dict(cagr_since2019=v['std']['cagr_since2019'], cagr_full=v['std']['cagr_full'], maxdd=v['std']['maxdd'], n_trades_closed=v['std']['n_trades_closed'])
                               for k, v in res['strats'].items() if k != 'E0|W10_70'})
        off = json.loads((AG / 'official_nav' / 'out' / 'res_official.json').read_text(encoding='utf-8'))
        o['targets_same_as_official'] = {k: json.loads(json.dumps(res['strats'][k]['targets'])) == off['strats'][k]['targets'] for k in off['strats']}
        o['targets_diff_months'] = {k: [m for m in off['strats'][k]['targets'] if res['strats'][k]['targets'].get(m) != off['strats'][k]['targets'][m]] for k in off['strats']}
        # 交易明細逐筆比對
        tr = pd.read_csv(d / 'out' / 'trades_E0.csv', dtype={'code': str}); t0_ = pd.read_csv(AG / 'official_nav' / 'out' / 'trades_E0.csv', dtype={'code': str})
        key = ['code', 'ent_date']
        m = t0_.merge(tr, on=key, how='outer', suffixes=('_off', '_new'), indicator=True)
        chg = m[(m['_merge'] != 'both') | ((m['pnl_off'] - m['pnl_new']).abs() > 0.005) | (m['exit_date_off'] != m['exit_date_new']) | (m['shares_off'] != m['shares_new'])]
        o['trades_n'] = dict(official=int(len(t0_)), new=int(len(tr)), changed=int(len(chg)), only_official=int((m['_merge'] == 'left_only').sum()), only_new=int((m['_merge'] == 'right_only').sum()))
        o['trades_changed'] = chg[key + ['exit_date_off', 'exit_date_new', 'shares_off', 'shares_new', 'ret_off', 'ret_new', 'pnl_off', 'pnl_new', 'why_off', 'why_new', '_merge']].astype(object).where(chg.notna(), None).to_dict('records')
        # 直接受影響：持有期間跨過順延後的除權息日、而且該格的漲跌被改
        cells = [x for x in o['postponed'] if abs(x['chg_official'] - x['chg_used']) > 1e-9]
        held = []
        for x in o['postponed']:
            h = t0_[(t0_['code'] == x['code']) & (t0_['ent_date'] <= x['date']) & (t0_['exit_date'] >= x['date'])]
            for _, r_ in h.iterrows():
                held.append(dict(code=x['code'], event=x['orig_date'], applied=x['date'], ent_date=r_['ent_date'], exit_date=r_['exit_date'], why=r_['why'],
                                 chg_official=x['chg_official'], chg_used=x['chg_used'], cell_changed=abs(x['chg_official'] - x['chg_used']) > 1e-9))
        o['official_trades_holding_postponed_event'] = held
        o['n_cells_changed'] = len(cells)
        out[mode] = o
        print(mode, {k: (round(v * 100, 4) if isinstance(v, float) and abs(v) < 5 else v) for k, v in o.items() if k in ('cagr_since2019', 'cagr_full', 'maxdd', 'n_trades_closed', 'paths_median')},
              o['nav_max_abs_diff_vs_official'], o['trades_n'], o['targets_diff_months'], 'cells changed', len(cells), 'held', len(held), flush=True)
    json.dump(out, open(HERE / 'rerun_results.json', 'w'), ensure_ascii=False, indent=1, default=str)
    shutil.rmtree(TMP, ignore_errors=True)

if __name__ == '__main__':
    main()
