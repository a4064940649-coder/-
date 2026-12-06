#!/usr/bin/env python3
"""MON-39 任務二：共用面板 cslib.exright_fix_chg 規則 (b) 在 2015-08-24 前減資恢復日是否記入機械跳升。
python3 -I -B mon39_panel.py → panel_rule_b_cases.csv、panel_rule_b_all_reduce.csv、surge_impact.csv、panel_check.txt（皆寫在本資料夾）
做法（獨立於 NEW-04 程式，不 import evlib）：
 1. 讀 s75/cache_cont/panel_cs.npz 原始 C、CHG、MK（截到 2026-10-22，同 longtool／NEW-04）。
 2. 自寫規則 (b) 遮罩（上市、不在 TWT49U、CHG＝0、收盤≠前一成交收盤、前一日無成交、|漲跌| ≤ 10.5%），並與 cslib.exright_fix_chg 的結果逐格比對。
 3. 掃描 2015-08-24 前所有「≥2 個交易日無成交後的恢復日」，用外資持股月快照發行股數判斷是否減資（股數降 ≥ 1%）；
    以重大訊息主旨分類（現金退還類／彌補虧損類／其他），並自算參考價 (停止前收盤 − 10r)÷(1 − r)。
 4. 錯誤報酬＝面板記入的日報酬（收盤 ÷ (收盤 − 修正後 CHG) − 1）− 正確日報酬（收盤 ÷ 參考價 − 1）。
 5. SURGE（long_base_v3 V_BRIDGE，trades_v3.csv.gz）：跨過受影響恢復日的持有部位 × 錯誤報酬 → 每日報酬修正 → 全期／訓練年化差。
只讀、不改任何既有檔、不連網。"""
import sys, glob, json
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
AG = RS / 'agents'
OUT = Path(__file__).resolve().parent
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
END = pd.Timestamp('2026-10-22')
SPLIT = pd.Timestamp('2015-08-24')
LIM_CUT = pd.Timestamp('2015-06-01')
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402  只用來「重現受檢函式」的輸出，以便與自寫遮罩比對

CASH_RE = '現金減資|退還股款|現金退還|返還股款|退還股東|現金返還|發還股款|退回股款'
LOSS_RE = '彌補虧損|彌補累積虧損'


def main():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    IDX = idx[keep]; COLS = np.array(z['COLS']).astype(str)
    C, O, CHG0, MK = z['C'][keep], z['O'][keep], z['CHG'][keep], z['MK'][keep]
    T, N = C.shape
    ci = {c: j for j, c in enumerate(COLS)}
    has = np.isfinite(C) & (C > 0)
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    prev_tr = np.vstack([np.zeros((1, N), bool), has[:-1]])
    tw = cslib.load_twt49u()
    TW = np.zeros((T, N), bool)
    e = tw[tw['code'].isin(ci) & tw['date'].isin(set(IDX))]
    di = {d: i for i, d in enumerate(IDX)}
    TW[e['date'].map(di).to_numpy(), e['code'].map(ci).to_numpy()] = True
    zero = np.nan_to_num(CHG0) == 0
    with np.errstate(invalid='ignore', divide='ignore'):
        myb = has & np.isfinite(prevC) & zero & (np.abs(C - prevC) > 1e-9) & ~(TW & (MK == 1)) & ~prev_tr & (MK == 1) & (np.abs(C / prevC - 1) <= 0.105)
    CHG1, info1 = cslib.exright_fix_chg(IDX, COLS, C, CHG0, MK, tw)
    CHG2, info2 = cslib.reduce_fix_chg(IDX, COLS, C, CHG1, MK, cslib.load_reduce())
    rule_b_cslib = (np.nan_to_num(CHG1) != np.nan_to_num(CHG0)) & ~(TW & (MK == 1))
    # 規則 (b) 改的格＝CHG1 與原值不同、且不是 (a)
    agree = int((rule_b_cslib & ~myb).sum()), int((myb & ~rule_b_cslib).sum()), int(myb.sum())

    # ---- 掃描 2015-08-24 前所有恢復日（前面連續 ≥2 個交易日無成交、且之前有成交）
    rows = []
    t_split = int(np.searchsorted(IDX.values, np.datetime64(SPLIT), 'left'))
    for j in range(N):
        h = has[:, j]
        t = 1
        while t < t_split:
            if h[t] and not h[t - 1]:
                u = t - 1
                while u >= 0 and not h[u]:
                    u -= 1
                if u >= 0 and (t - 1 - u) >= 2 and MK[t, j] == 1:
                    rows.append((COLS[j], j, t, u + 1))      # 恢復日 t、停止首日 u+1
            t += 1
    gaps = pd.DataFrame(rows, columns=['code', 'j', 't', 'gs_t'])
    gaps['date'] = IDX[gaps['t'].to_numpy()]; gaps['gap_start'] = IDX[gaps['gs_t'].to_numpy()]
    gaps['gap_len'] = gaps['t'] - gaps['gs_t']
    # 發行股數月快照（上市）
    fs = sorted(glob.glob(str(RS / 'raw/ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))
    sh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs], ignore_index=True)
    sh = sh[(sh['market'] == 'twse') & (sh['issued_shares'] > 0)].rename(columns={'stock_id': 'code'})
    sh['date'] = pd.to_datetime(sh['date'])
    shg = {c: g.sort_values('date') for c, g in sh.groupby('code')}
    # 重大訊息主旨（含「減資」）
    nl = []
    for f in sorted(glob.glob(str(RS / 'raw/ext_events/news_subjects/news_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'subject'])
        nl.append(d[d['subject'].str.contains('減資', na=False)])
    news = pd.concat(nl, ignore_index=True); news['date'] = pd.to_datetime(news['date'])
    news['s'] = news['subject'].str.replace(r'\s', '', regex=True)
    ng = {c: g for c, g in news.groupby('stock_id')}
    out = []
    for c, j, t, gs_t, d, gs, gl in gaps[['code', 'j', 't', 'gs_t', 'date', 'gap_start', 'gap_len']].itertuples(index=False):
        g = shg.get(c)
        r = np.nan
        if g is not None:
            b = g[g['date'] < gs]; a = g[g['date'] >= d]
            if len(b) and len(a):
                r = 1 - float(a['issued_shares'].iloc[0]) / float(b['issued_shares'].iloc[-1])
        nn = ng.get(c)
        cls = ''
        if nn is not None:
            w = nn[(nn['date'] <= d) & (nn['date'] >= d - pd.Timedelta(days=500))]
            cash = w['s'].str.contains(CASH_RE).any(); loss = w['s'].str.contains(LOSS_RE).any()
            cls = '現金退還+彌補虧損' if (cash and loss) else ('現金退還' if cash else ('彌補虧損' if loss else ('其他減資主旨' if len(w) else '')))
        pc = float(C[gs_t - 1, j]); cc = float(C[t, j]); oo = float(O[t, j])
        ref = (pc - 10 * r) / (1 - r) if np.isfinite(r) and r < 1 else np.nan
        ref_rec = cc - CHG2[t, j]
        rec = cc / ref_rec - 1 if ref_rec > 0 else np.nan
        if not np.isfinite(rec) or abs(rec) > 0.5:      # 同 finish_prices／Panel 退路
            rec = cc / pc - 1 if abs(cc / pc - 1) <= 0.5 else (cc / pc - 1)
        lim = 0.07 if d < LIM_CUT else 0.10
        cor = cc / ref - 1 if np.isfinite(ref) and ref > 0 else np.nan
        ok = bool(np.isfinite(r) and r >= 0.01 and np.isfinite(ref) and ref > 0 and abs(cor) <= lim + 0.005)
        out.append(dict(code=c, date=d.date(), gap_start=gs.date(), gap_len=int(gl), prev_close=pc, open=oo, close=cc, chg_raw=float(np.nan_to_num(CHG0[t, j])),
                        chg_fixed=float(CHG2[t, j]), rule_b=bool(myb[t, j]), rule_b_cslib=bool(rule_b_cslib[t, j]), in_twt49u=bool(TW[t, j]),
                        r_shares=r, ref_rebuilt=ref, ref_ok=ok, ret_recorded=rec, ret_correct=cor if ok else 0.0,
                        err=(rec - (cor if ok else 0.0)), news_class=cls, j=int(j), t=int(t)))
    A = pd.DataFrame(out)
    red = A[(A['r_shares'] >= 0.01)].copy()             # 減資（股數降 ≥ 1%）
    red.drop(columns=['j', 't']).to_csv(OUT / 'panel_rule_b_all_reduce.csv', index=False, float_format='%.6f')

    # ---- 與 NEW-04 的 63 件比對
    R = json.load(open(AG / 'new04/results.json'))
    rb = pd.DataFrame(R['data_check']['rebuilt']); rb['date'] = pd.to_datetime(rb['date']).dt.date
    m = rb.merge(A, on=['code', 'date'], how='left', suffixes=('_new04', ''))
    m['ref_diff'] = m['ref_rebuilt'] / m['ref_price'] - 1
    keepc = ['code', 'date', 'gap_start', 'gap_len', 'news_class', 'prev_close', 'open', 'close', 'chg_raw', 'chg_fixed', 'rule_b', 'rule_b_cslib', 'r', 'r_shares',
             'ref_price', 'ref_rebuilt', 'ref_diff', 'ok', 'ref_ok', 'src', 'ret_recorded', 'ret_correct', 'err']
    m[keepc].to_csv(OUT / 'panel_rule_b_cases.csv', index=False, float_format='%.6f')
    hit = m[m['rule_b'] == True]
    # 2015-01-23 3040 的正確報酬用官方 41.28
    res = dict(rule_b_agree=dict(cslib_not_mine=agree[0], mine_not_cslib=agree[1], n_rule_b_cells=agree[2]), exright_info=info1, reduce_info=info2,
               n63=len(m), n63_matched=int(m['close'].notna().sum()), n63_rule_b=int(len(hit)),
               n63_rule_b_by_year={str(k): int(v) for k, v in pd.to_datetime(hit['date']).dt.year.value_counts().sort_index().items()},
               n_reduce_resume_pre2015_08=len(red), n_reduce_rule_b=int(red['rule_b'].sum()),
               reduce_rule_b_by_class=red[red['rule_b']].groupby('news_class').size().to_dict(),
               rebuilt_ref_vs_new04=dict(n=int(m['ref_diff'].notna().sum()), max_abs=float(m['ref_diff'].abs().max())))

    # ---- SURGE 影響（V_BRIDGE）
    G = None
    ref_all = C - CHG2; ref_all[~(ref_all > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        Rr = C / ref_all - 1
    Rr[np.abs(Rr) > 0.5] = np.nan
    Rr = np.where(np.isfinite(Rr), Rr, np.where(has, C / prevC - 1, 0.0)); Rr = np.where(np.isfinite(Rr), Rr, 0.0)
    G = np.cumprod(1 + Rr, axis=0)
    tr = pd.read_csv(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz', dtype={'code': str})
    tr = tr[tr['version'] == 'V_BRIDGE'].copy()
    for k in ('ent_date', 'exit_date'):
        tr[k] = pd.to_datetime(tr[k])
    base = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
    navC = base['navC']
    # 受影響事件：全部 2015-08-24 前「減資且規則 (b) 改寫」的恢復日（含 NEW-04 63 件以外者）
    aff = red[red['rule_b']].copy()
    imp = []
    for _, a in aff.iterrows():
        d = pd.Timestamp(a['date']); j = a['j']; t = a['t']
        x = tr[(tr['code'] == a['code']) & (tr['ent_date'] < d) & (tr['exit_date'] >= d)]
        for _, p in x.iterrows():
            te = int(np.searchsorted(IDX.values, np.datetime64(p['ent_date']), 'left'))
            v_prev = p['shares'] * C[te, j] * G[t - 1, j] / G[te, j]     # 前一日收盤部位市值（含息，未計拉回減碼）
            dprev = navC.index[navC.index < d][-1]
            w = v_prev / navC.loc[dprev]
            sold_at_open = p['exit_date'] == d
            if sold_at_open:   # 恢復日開盤賣：引擎以 v×開盤÷REF 結算；REF 錯用停止前收盤
                e_ = a['open'] / a['prev_close'] - (a['open'] / a['ref_rebuilt'] if a['ref_ok'] else a['open'] / a['close'])
            else:
                e_ = a['err']
            imp.append(dict(code=a['code'], date=d.date(), news_class=a['news_class'], ent_date=p['ent_date'].date(), exit_date=p['exit_date'].date(),
                            shares=p['shares'], cost=p['cost'], v_prev_est=v_prev, nav_prev=navC.loc[dprev], weight=w, err=e_, sold_at_open=bool(sold_at_open),
                            nav_ret_err=w * e_, cost_weight=p['cost'] / navC.loc[navC.index[navC.index < p['ent_date']][-1]]))
    I = pd.DataFrame(imp)
    I.to_csv(OUT / 'surge_impact.csv', index=False, float_format='%.6f')
    r = navC.pct_change()
    adj = pd.Series(0.0, index=r.index)
    for _, q in I.iterrows():
        adj.loc[pd.Timestamp(q['date'])] += q['nav_ret_err']
    rc = r - adj

    def cagr(rr, a, b):
        x = rr.loc[a:b].dropna()
        return float((1 + x).prod() ** (245 / len(x)) - 1)
    segs = dict(full=('2008-01-01', '2026-10-31'), train=('2008-01-01', '2018-12-31'), valid=('2019-01-01', '2026-10-31'),
                pre2015h1=('2008-01-01', '2015-06-30'))
    res['surge'] = dict(n_positions=len(I), n_events_hit=int(I[['code', 'date']].drop_duplicates().shape[0]) if len(I) else 0,
                        sum_nav_ret_err=float(I['nav_ret_err'].sum()) if len(I) else 0.0,
                        cagr={k: dict(orig=cagr(r, *v), corrected=cagr(rc, *v), diff_pp=100 * (cagr(rc, *v) - cagr(r, *v))) for k, v in segs.items()})
    # 上界：權重以成本權重（進場時占淨值）與 7.7%（W10_70 × 1.1 拉回帶）取小
    if len(I):
        I2 = I.copy(); I2['w_cap'] = np.minimum(I2['weight'], 0.077)
        adj2 = pd.Series(0.0, index=r.index)
        for _, q in I2.iterrows():
            adj2.loc[pd.Timestamp(q['date'])] += q['w_cap'] * q['err']
        rc2 = r - adj2
        res['surge']['cagr_wcap'] = {k: dict(corrected=cagr(rc2, *v), diff_pp=100 * (cagr(rc2, *v) - cagr(r, *v))) for k, v in segs.items()}
    # 只用 NEW-04 63 件中被改寫的 28 件（現金退還類）
    k28 = set(zip(hit['code'], hit['date']))
    if len(I):
        I3 = I[[(c, d) in k28 for c, d in zip(I['code'], I['date'])]]
        adj3 = pd.Series(0.0, index=r.index)
        for _, q in I3.iterrows():
            adj3.loc[pd.Timestamp(q['date'])] += q['nav_ret_err']
        rc3 = r - adj3
        res['surge']['only_28'] = dict(n_positions=len(I3), cagr={k: dict(diff_pp=100 * (cagr(rc3, *v) - cagr(r, *v))) for k, v in segs.items()})
    (OUT / 'panel_check.txt').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(hit[['code', 'date', 'news_class', 'prev_close', 'close', 'ref_price', 'ref_rebuilt', 'ret_recorded', 'ret_correct', 'err']].to_string())
    print(I.to_string() if len(I) else 'SURGE 無跨越部位')


if __name__ == '__main__':
    main()
