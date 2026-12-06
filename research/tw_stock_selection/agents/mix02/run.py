#!/usr/bin/env python3
"""MIX-02 主程式。python3 -I -B run.py --synthetic [輸出資料夾]   或   python3 -I -B run.py --real
--real：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑。全部規則見 PREREG.txt。"""
import sys, json, time, hashlib, itertools, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mixlib as M  # noqa: E402

LEDGER = HERE.parent / 'data_monitor' / 'trial_ledger.csv'
N_LEDGER_AT_PREREG = None      # 由 PREREG.txt 第十節寫入值（run 時讀 PREREG_N.json）


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ================================================================ 格定義（PREREG 第五節）
CORE4 = ['TMVG', 'MVG', 'TMV', 'TMG']


def cell_specs():
    C = {}
    d = dict(L=120, mom='M52', gr='GR')
    for nm, f, cfg in (('REF_T120', 'T', d), ('REF_M52', 'M', d), ('REF_M61', 'M', dict(d, mom='M61')), ('REF_V', 'V', d),
                       ('REF_GR', 'G', d), ('REF_X20', 'X', d)):
        C[nm] = dict(fam='G1', kind='comp', facs=f, cfg=cfg, N=20, reb='M', E='E1')
    for k in (2, 3, 4, 5):
        for sub in itertools.combinations(M.FACTORS, k):
            s = ''.join(sub)
            C[f'C_{s}'] = dict(fam='G2', kind='comp', facs=s, cfg=d, N=20, reb='M', E='E1')
    for s in CORE4:
        Ls = (60, 120, 200) if 'T' in s else (120,)
        for L in Ls:
            for mom in ('M52', 'M61'):
                for N in (10, 20):
                    for reb in ('M', 'Q'):
                        if L == 120 and mom == 'M52' and N == 20 and reb == 'M':
                            continue
                        C[f'P_{s}_L{L}_{mom}_N{N}{reb}'] = dict(fam='G3', kind='comp', facs=s, cfg=dict(L=L, mom=mom, gr='GR'), N=N, reb=reb, E='E1')
    for L in (60, 120, 200):
        for sc in ('V', 'G', 'VG'):
            for mom in ('M52', 'M61'):
                C[f'K_L{L}_{sc}_{mom}'] = dict(fam='G4', kind='casc', cfg=dict(L=L, screen=sc, mom=mom, gr='GR'), N=20, reb='M', E='E1')
    for s in CORE4:
        for E in ('E2', 'E3', 'E4'):
            C[f'X_{s}_{E}'] = dict(fam='G5', kind='comp', facs=s, cfg=d, N=20, reb='M', E=E)
    for E in ('E1', 'E2', 'E3', 'E4'):
        C[f'RS_{E}'] = dict(fam='G5', kind='rs', cfg=d, N=20, reb='M', E=E)
    return C


def scores_for(P, spec, rs_map=None, gr=None):
    cfg = dict(spec['cfg'])
    if gr:
        cfg['gr'] = gr
    if spec['kind'] == 'comp':
        return M.composite(P, spec['facs'], cfg)
    if spec['kind'] == 'casc':
        return M.cascade(P, cfg)
    comps = {s: M.composite(P, s, cfg) for s in set(rs_map.values())}
    out = np.full(P['U'].shape, np.nan)
    for k in range(len(P['S'])):
        out[k] = comps[rs_map[int(P['reg'][k])]][k]
    return out


def run_cell(D, P, spec, cost_k=1.0, rs_map=None, gr=None, ban=None):
    sc = scores_for(P, spec, rs_map, gr)
    return M.simulate(D, P, sc, spec['N'], spec['reb'], M.EXPO[spec['E']], cost_k=cost_k, ban=ban)


def fit_rs(navs_g2, P, IDX, end_month):
    """環境切換權重：每個環境在 [2008-01, end_month] 內，挑 G2 子集中「該環境訊號日起算到下個訊號日」期間報酬 平均÷標準差 最高者（≥6 期）；
    不足 6 期的環境用整段日 Sharpe 最高的子集。"""
    S = P['S']; dates = IDX[S]; endp = pd.Period(end_month, 'M').to_timestamp(how='end')
    best_all, best_v = None, -np.inf
    per = {}
    for nm, nav in navs_g2.items():
        v = nav.reindex(dates).to_numpy()
        pr = v[1:] / v[:-1] - 1
        ok = dates[1:] <= endp
        per[nm] = (pr, ok)
        sh = M.sharpe_r(nav.loc[:endp].pct_change().dropna().to_numpy())
        if sh > best_v:
            best_all, best_v = nm, sh
    out, detail = {}, {}
    for c in range(3):
        bn, bv = None, -np.inf
        for nm, (pr, ok) in per.items():
            m = ok & (P['reg'][:-1] == c) & np.isfinite(pr)
            if m.sum() < 6:
                continue
            x = pr[m]; sd = x.std(ddof=1)
            v = x.mean() / sd if sd > 0 else -np.inf
            if v > bv:
                bn, bv = nm, v
        out[c] = (bn or best_all)[2:]
        detail[M.REG_NAMES[c]] = dict(subset=out[c], score=(None if bn is None else float(bv)), fallback=bn is None)
    return out, detail


def select(navs, elig, tr, tu):
    sh_tr = {n: M.stats(navs[n], *tr)['sharpe'] for n in elig}
    top5 = sorted(elig, key=lambda n: (-np.nan_to_num(sh_tr[n], nan=-9), n))[:5]
    sh_tu = {n: M.stats(navs[n], *tu)['sharpe'] for n in top5}
    pick = sorted(top5, key=lambda n: (-np.nan_to_num(sh_tu[n], nan=-9), n))[0]
    return pick, top5, sh_tr, sh_tu


def trade_report(res, D, a, b):
    tr = res['trades']; IDX = D['IDX']
    pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
    t_in = IDX[tr['t_in'].to_numpy()]
    w = (t_in >= pa) & (t_in <= pb)
    x = tr[w]
    pnl = x['proceeds'] - x['cost']
    nav = M.window(res['nav'], a, b)
    yrs = (len(nav) - 1) / M.ANN
    avgnav = float(nav.mean())
    cw = res['costd'].loc[nav.index[1:]].sum(); bw = res['buyd'].loc[nav.index[1:]].sum()
    gain = float(nav.iloc[-1] - nav.iloc[0])
    pos = pnl[pnl > 0].sort_values(ascending=False)
    return dict(n_trades=int(len(x)), win_rate=float((pnl > 0).mean()) if len(x) else None,
                avg_hold_days=float((x['t_out'] - x['t_in']).mean()) if len(x) else None,
                turnover_per_year=float(bw / avgnav / yrs), cost_pct_nav_per_year=float(cw / avgnav / yrs * 100),
                cost_share_of_gross=float(cw / (gain + cw)) if (gain + cw) > 0 else None,
                top10_share_of_pnl=float(pos.head(10).sum() / pnl.sum()) if pnl.sum() > 0 else None,
                avg_stock_frac=float(res['frac'].loc[nav.index[1:]].mean()))


def main():
    real = '--real' in sys.argv
    t_start = time.time()
    if real:
        out = HERE
        exp = dict(l.split()[::-1] for l in open(HERE / 'CODE.sha256').read().strip().splitlines() if l.strip() and not l.startswith('#'))
        for f in ('mixlib.py', 'run.py'):
            assert sha(HERE / f) == exp[f], f'CODE.sha256 不符：{f}'
        assert sha(HERE / 'PREREG.txt') == open(HERE / 'PREREG.sha256').read().split()[0], 'PREREG.sha256 不符'
        assert not (HERE / 'results.json').exists(), 'results.json 已存在，拒跑'
        N_LED = json.load(open(HERE / 'PREREG_N.json'))['ledger_cum_at_prereg']
        log('核對 PREREG／CODE sha256 通過；載入真實資料')
        D = M.load_real()
    else:
        out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'dry'
        out.mkdir(parents=True, exist_ok=True)
        N_LED = 4570
        log('合成資料乾跑（不讀任何真實價格／財報／營收）')
        D = M.make_synth()
    IDX = D['IDX']
    P = M.prepare(D); M.add_trend_sign(D, P)
    log(f"訊號日 {len(P['S'])} 個（{IDX[P['S'][0]].date()}～{IDX[P['S'][-1]].date()}），股池中位數 {int(np.median(P['nU']))} 檔；"
        f"價值首個可得訊號日 {IDX[P['S'][np.argmax(P['avail']['V'])]].date()}、營收成長 {IDX[P['S'][np.argmax(P['avail']['GR'])]].date()}、"
        f"財報成長 {IDX[P['S'][np.argmax(P['avail']['GF'])]].date()}；定存最後月 {D['rate_last']}")
    specs = cell_specs()
    fam_n = pd.Series([s['fam'] for s in specs.values()]).value_counts().to_dict()
    n_cells = len(specs) + 1                         # ＋財報成長替代版 1 格
    N_TOT = N_LED + n_cells
    log(f'格數 {len(specs)}（{fam_n}）＋財報替代 1＝{n_cells}；DSR 試驗數 N＝{N_LED}＋{n_cells}＝{N_TOT}')
    e50 = pd.Series(D['E50C'], index=IDX)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(M.T0)))
    e50nav = e50.iloc[t0:] / e50.iloc[t0] * M.CAPITAL
    navs, res_all = {}, {}
    # ---- 1) 固定格
    for i, (nm, sp) in enumerate(specs.items()):
        if sp['kind'] == 'rs':
            continue
        r = run_cell(D, P, sp)
        navs[nm] = r['nav']; res_all[nm] = r
        if i % 20 == 0:
            log(f'  已跑 {i + 1}/{len(specs)}：{nm}')
    g2 = {n: navs[n] for n, s in specs.items() if s['fam'] == 'G2'}
    # ---- 2) 環境切換（訓練段擬合）
    rs_map, rs_detail = fit_rs(g2, P, IDX, M.TRAIN[1])
    log(f'環境切換權重（訓練段）：{rs_detail}')
    for E in ('E1', 'E2', 'E3', 'E4'):
        r = run_cell(D, P, specs[f'RS_{E}'], rs_map=rs_map)
        navs[f'RS_{E}'] = r['nav']; res_all[f'RS_{E}'] = r
    elig = [n for n, s in specs.items() if s['fam'] in ('G2', 'G3', 'G4', 'G5')]
    # ---- 3) 選格（訓練 Sharpe 前 5 → 調校驗證 Sharpe 最高）
    pick, top5, sh_tr, sh_tu = select(navs, elig, M.TRAIN, M.TUNE)
    log(f'訓練段前 5：{[(n, round(sh_tr[n], 3)) for n in top5]}；調校驗證 Sharpe：{ {n: round(v, 3) for n, v in sh_tu.items()} }；凍結＝{pick}')
    # ---- 4) 全部格成績表（嚴成本）
    table = {}
    for n in list(specs):
        table[n] = {w: M.stats(navs[n], *ab) for w, ab in (('train', M.TRAIN), ('tune', M.TUNE), ('oos', M.OOS), ('full', M.FULL))}
        table[n]['fam'] = specs[n]['fam']
    table['E50'] = {w: M.stats(e50nav, *ab) for w, ab in (('train', M.TRAIN), ('tune', M.TUNE), ('oos', M.OOS), ('full', M.FULL))}
    # ---- 5) PBO（CSCV，2008-01～2019-03 月報酬，合格 136 格）
    mr = pd.DataFrame({n: M.monthly_returns(navs[n]) for n in elig})
    mr = mr.loc[(mr.index >= '2008-01-01') & (mr.index <= '2019-03-31')].dropna(how='any')
    pbo = M.pbo_cscv(mr.to_numpy(), S=16)
    mr_full = pd.DataFrame({n: M.monthly_returns(navs[n]) for n in elig}).loc['2008-01-01':].dropna(how='any')
    pbo_full = M.pbo_cscv(mr_full.to_numpy(), S=16)
    log(f"PBO（選格資料 2008-01～2019-03）{pbo['pbo']:.3f}；描述：全期 PBO {pbo_full['pbo']:.3f}")
    # ---- 6) 凍結格：成本×2、判定
    sp = specs[pick]
    rsm = rs_map if sp['kind'] == 'rs' else None
    r2 = run_cell(D, P, sp, cost_k=2.0, rs_map=rsm)
    nav1, nav2 = navs[pick], r2['nav']
    s1 = M.stats(nav1, *M.OOS, n_trials=N_TOT); s2 = M.stats(nav2, *M.OOS); sb = M.stats(e50nav, *M.OOS)
    # ---- 7) walk-forward
    rs_cache = {}
    wf_rows, wf_r, prev = [], [], None
    for Y in M.WF_YEARS:
        endm = f'{Y - 1}-12'
        mp, det = fit_rs(g2, P, IDX, endm)
        key = tuple(mp[c] for c in range(3))
        navs_y = {n: navs[n] for n in elig if not n.startswith('RS_')}
        for E in ('E1', 'E2', 'E3', 'E4'):
            if (key, E) not in rs_cache:
                rs_cache[(key, E)] = run_cell(D, P, specs[f'RS_{E}'], rs_map=mp)['nav']
            navs_y[f'RS_{E}'] = rs_cache[(key, E)]
        pk, t5, a_tr, a_tu = select(navs_y, list(navs_y), ('2008-01', endm), (f'{Y - 2}-01', endm))
        nv = navs_y[pk]
        x = nv.loc[str(Y)]; r = (x / nv.shift(1).loc[x.index] - 1).to_numpy()
        if pk != prev:
            r = r.copy(); r[0] = (1 + r[0]) * (1 - M.SWITCH_COST) - 1
        wf_r.append(pd.Series(r, index=x.index))
        e = e50nav.loc[str(Y)]; re = (e / e50nav.shift(1).loc[e.index] - 1).to_numpy()
        wf_rows.append(dict(year=Y, pick=pk, rs_map=key, switched=pk != prev, sharpe=M.sharpe_r(r), ret=float(np.prod(1 + r) - 1),
                            e50_sharpe=M.sharpe_r(re), e50_ret=float(np.prod(1 + re) - 1)))
        prev = pk
        log(f"  WF {Y}：選 {pk}（環境子集 {key}）年報酬 {wf_rows[-1]['ret']:.4f}，0050 {wf_rows[-1]['e50_ret']:.4f}")
    wfr = pd.concat(wf_r)
    wf_nav = pd.Series(np.cumprod(1 + wfr.to_numpy()), index=wfr.index)
    wf_nav = pd.concat([pd.Series([1.0], index=[e50nav.index[e50nav.index < wfr.index[0]][-1]]), wf_nav])
    wf_st = M.stats(wf_nav, '2012-01', '2026-10'); wf_e50 = M.stats(e50nav, '2012-01', '2026-10')
    wf_mean_year_sharpe = float(np.nanmean([w['sharpe'] for w in wf_rows])); wf_mean_year_sharpe_e50 = float(np.nanmean([w['e50_sharpe'] for w in wf_rows]))
    # ---- 8) 判定
    K1 = s1['sharpe'] > sb['sharpe']
    K2 = s1['mdd'] >= sb['mdd'] + 0.10
    K3 = s1['cagr'] >= sb['cagr'] - 0.05
    K4 = (s2['sharpe'] > sb['sharpe']) and (s2['mdd'] >= sb['mdd'] + 0.10) and (s2['cagr'] >= sb['cagr'] - 0.05)
    K5 = (pbo['pbo'] < 0.5) and (wf_st['sharpe'] > wf_e50['sharpe'])
    verdict = '通過' if all([K1, K2, K3, K4, K5]) else '不通過'
    log(f"凍結 {pick} 最終樣本外（嚴）年化 {s1['cagr']:.4f} MDD {s1['mdd']:.4f} Sharpe {s1['sharpe']:.3f} DSR {s1['dsr']:.3f}｜"
        f"×2 年化 {s2['cagr']:.4f} MDD {s2['mdd']:.4f} Sharpe {s2['sharpe']:.3f}｜0050 年化 {sb['cagr']:.4f} MDD {sb['mdd']:.4f} Sharpe {sb['sharpe']:.3f}")
    log(f"WF 2012～2026 串接 Sharpe {wf_st['sharpe']:.3f}（0050 {wf_e50['sharpe']:.3f}），年化 {wf_st['cagr']:.4f}（0050 {wf_e50['cagr']:.4f}）")
    log(f'K1 {K1} K2 {K2} K3 {K3} K4 {K4} K5 {K5} → {verdict}')
    # ---- 9) 描述：D4、環境表、交易統計、財報替代、參考格 ×2、SURGE 相關
    trs = res_all[pick]['trades'].copy()
    oos0 = pd.Timestamp('2019-04-01')
    trs['pnl'] = trs['proceeds'] - trs['cost']
    ov = trs[IDX[trs['t_out'].to_numpy()] >= oos0].sort_values('pnl', ascending=False)
    d4 = {}
    for k in (5, 10):
        ban = {}
        for _, x in ov.head(k).iterrows():
            ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
        rb = run_cell(D, P, sp, rs_map=rsm, ban=ban)
        d4[f'ban_top{k}'] = dict(oos=M.stats(rb['nav'], *M.OOS), codes=[str(D['COLS'][int(j)]) for j in ov.head(k)['j']])
        log(f"  D4 禁前 {k} 大贏家：樣本外年化 {d4[f'ban_top{k}']['oos']['cagr']:.4f}")
    lab = pd.Series(np.r_[1, P['reg_daily'][:-1]], index=IDX)
    def rtab(nav, a, b):
        x = M.window(nav, a, b); r = x.pct_change().dropna()
        rb_ = e50nav.reindex(x.index).pct_change().dropna().reindex(r.index)
        return M.regime_table(r.to_numpy(), rb_.to_numpy(), lab.reindex(r.index).to_numpy())
    reg = {n: {w: rtab(navs[n], *ab) for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))}
           for n in [pick] + [n for n in specs if specs[n]['fam'] == 'G1'] + ['C_TMVGX']}
    regdays = {w: {M.REG_NAMES[c]: int((lab.loc[M.window(e50nav, *ab).index[1:]] == c).sum()) for c in range(3)}
               for w, ab in (('train', M.TRAIN), ('tune', M.TUNE), ('oos', M.OOS), ('full', M.FULL))}
    # 月勝率（對 0050）
    def mwin(nav, a, b):
        m1 = M.monthly_returns(nav); m0 = M.monthly_returns(e50nav)
        x = pd.concat([m1, m0], axis=1).dropna(); x = x.loc[pd.Period(a, 'M').to_timestamp():pd.Period(b, 'M').to_timestamp(how='end')]
        return dict(month_pos=float((x.iloc[:, 0] > 0).mean()), month_beat_e50=float((x.iloc[:, 0] > x.iloc[:, 1]).mean()), n=int(len(x)))
    refs = [n for n in specs if specs[n]['fam'] == 'G1']
    tstats = {}
    for n in [pick] + refs:
        tstats[n] = {w: dict(trade_report(res_all[n], D, *ab), **mwin(navs[n], *ab)) for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))}
    x2 = {pick: {w: M.stats(nav2, *ab) for w, ab in (('train', M.TRAIN), ('tune', M.TUNE), ('oos', M.OOS), ('full', M.FULL))}}
    x2_trade = {pick: trade_report(r2, D, *M.OOS)}
    for n in refs:
        rr = run_cell(D, P, specs[n], cost_k=2.0)
        x2[n] = {w: M.stats(rr['nav'], *ab) for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))}
    # 財報成長替代版
    def has_g(n):
        s = specs[n]
        if s['kind'] == 'comp':
            return 'G' in s['facs']
        if s['kind'] == 'casc':
            return 'G' in s['cfg']['screen']
        return any('G' in v for v in rs_map.values())
    alt_on = pick if has_g(pick) else sorted([n for n in elig if has_g(n)], key=lambda n: -np.nan_to_num(sh_tr[n], nan=-9))[0]
    ra = run_cell(D, P, specs[alt_on], rs_map=(rs_map if specs[alt_on]['kind'] == 'rs' else None), gr='GF')
    fin_alt = dict(cell=alt_on, is_frozen=alt_on == pick,
                   rev={w: M.stats(navs[alt_on], *ab) for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))},
                   fin={w: M.stats(ra['nav'], *ab) for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))})
    log(f"財報成長替代版（{alt_on}）樣本外年化 {fin_alt['fin']['oos']['cagr']:.4f}（營收版 {fin_alt['rev']['oos']['cagr']:.4f}）")
    # 逐年
    yr = {}
    for n in (pick, 'E50'):
        nv = navs[pick] if n == pick else e50nav
        y = nv.resample('YE').last(); y = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), y])
        yr[n] = {str(d.year): float(v) for d, v in y.pct_change().dropna().items()}
    # SURGE 相關（描述）
    surge = None
    if real:
        sg = pd.read_csv(M.AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
        a = navs[pick].pct_change(); b = sg.reindex(a.index).pct_change()
        surge = {w: float(pd.concat([a, b], axis=1).loc[pd.Period(ab[0], 'M').to_timestamp():pd.Period(ab[1], 'M').to_timestamp(how='end')].dropna().corr().iloc[0, 1])
                 for w, ab in (('train', M.TRAIN), ('oos', M.OOS), ('full', M.FULL))}
    # ---- 10) 寫檔
    R = dict(meta=dict(real=real, n_cells=n_cells, fam_n=fam_n, N_ledger_at_prereg=N_LED, N_total=N_TOT, capital=M.CAPITAL,
                       signal_first=str(IDX[P['S'][0]].date()), signal_last=str(IDX[P['S'][-1]].date()), n_signal=len(P['S']),
                       universe_median=int(np.median(P['nU'])), universe_min=int(P['nU'].min()), rate_last=D['rate_last'],
                       value_first=str(IDX[P['S'][np.argmax(P['avail']['V'])]].date()), gr_first=str(IDX[P['S'][np.argmax(P['avail']['GR'])]].date()),
                       gf_first=str(IDX[P['S'][np.argmax(P['avail']['GF'])]].date()), regime_days=regdays,
                       regime_at_signal_counts={w: {M.REG_NAMES[c]: int(((P['reg'] == c) & (IDX[P['S']] >= pd.Period(ab[0], 'M').to_timestamp()) & (IDX[P['S']] <= pd.Period(ab[1], 'M').to_timestamp(how='end'))).sum()) for c in range(3)} for w, ab in (('train', M.TRAIN), ('tune', M.TUNE), ('oos', M.OOS))},
                       runtime_sec=None, peak_rss_mb=None),
             selection=dict(rs_map_train={M.REG_NAMES[c]: v for c, v in rs_map.items()}, rs_detail_train=rs_detail, top5=top5,
                            train_sharpe_top5={n: sh_tr[n] for n in top5}, tune_sharpe_top5=sh_tu, frozen=pick, frozen_spec=specs[pick],
                            train_sharpe_rank=sorted(elig, key=lambda n: -np.nan_to_num(sh_tr[n], nan=-9))[:20]),
             verdict=dict(K1=bool(K1), K2=bool(K2), K3=bool(K3), K4=bool(K4), K5=bool(K5), result=verdict,
                          oos_strict=s1, oos_x2=s2, oos_e50=sb, pbo=pbo, pbo_full_desc=pbo_full,
                          wf=dict(stitched=wf_st, e50=wf_e50, mean_year_sharpe=wf_mean_year_sharpe, mean_year_sharpe_e50=wf_mean_year_sharpe_e50, years=wf_rows)),
             table=table, x2=x2, x2_trade=x2_trade, trade_stats=tstats, regime=reg, d4=d4, fin_alt=fin_alt, yearly=yr, surge_corr=surge)
    R['meta']['runtime_sec'] = round(time.time() - t_start, 1)
    R['meta']['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    json.dump(R, open(out / 'results.json', 'w'), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    nd = pd.DataFrame(navs); nd['E50'] = e50nav; nd[f'{pick}__x2'] = nav2; nd['WF_stitched'] = wf_nav.reindex(nd.index) * M.CAPITAL
    nd.index.name = 'date'
    nd.round(2).to_csv(out / 'nav_main.csv.gz', compression='gzip')
    t = res_all[pick]['trades'].copy()
    t['code'] = D['COLS'][t['j'].to_numpy()]; t['ent_date'] = IDX[t['t_in'].to_numpy()].date; t['exit_date'] = IDX[t['t_out'].to_numpy()].date
    t[['code', 'ent_date', 'exit_date', 'cost', 'proceeds', 'closed']].round(2).to_csv(out / 'trades_main.csv.gz', index=False, compression='gzip')
    log(f"完成，{R['meta']['runtime_sec']} 秒，峰值記憶體 {R['meta']['peak_rss_mb']} MB → {out}")


if __name__ == '__main__':
    main()
