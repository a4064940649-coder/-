#!/usr/bin/env python3
"""S138 主程式。python3 -I -B run_s138.py {check|train|validate}
check    → data_check.json（00632R／0050 資料、分割、停牌、引擎自我檢查；只用訓練期，不算任何格的績效）
train    → results_train.json、FROZEN.txt、FROZEN.sha256（只用 2015-07-02～2021-12-31）
validate → results_valid.json（已存在就拒跑；只跑一次）：凍結格判定＋全部格與分解、實務、TMF 估算（描述）"""
import sys, json, datetime
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s138lib as L

N_PRIOR = 4179 + 6
N_TRIALS = N_PRIOR + len(L.grid())          # 4,189
SR_VAR = 0.25
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s138_etf_raw.csv')
CODE = ('s138lib.py', 'run_s138.py')
FUT1 = dict(cell='S135_FUT_h1.0', kind='s135fut', h=1.0)


def code_sha():
    d = {f: L.sha(HERE / f) for f in CODE}
    d['../s135_hedge_switch/s135lib.py'] = L.sha(L.S135 / 's135lib.py')
    d['../s134_market_switch/s134lib.py'] = L.sha(L.L4.HERE / 's134lib.py')
    return d


def data_sha():
    ps = [L.L5.TXF, L.L5.BASE, L.L4.DSUM, L.L4.SOX, L.L4.ALIGN, L.L4.TAIEX] + sorted(L.DAILY.glob('*/*.parquet'))
    return {str(Path(p).relative_to(L.TW)): L.sha(p) for p in ps}


def prereg_ok():
    txt = (HERE / 'PREREG_ADDENDUM.txt').read_text(encoding='utf-8')      # v2：程式 sha 以補充登記為準（PREREG.txt 本文不改）
    ok = {f: (h in txt) for f, h in code_sha().items()}
    reg = (HERE / 'PREREG.sha256').read_text().split()[0] == L.sha(HERE / 'PREREG.txt')
    add = (HERE / 'PREREG_ADDENDUM.sha256').read_text().split()[0] == L.sha(HERE / 'PREREG_ADDENDUM.txt')
    return ok, reg and add and (L.sha(HERE / 'PREREG.txt') in txt)


def check():
    W = L.World(CACHE)
    st, en = L.TRAIN
    b = W.base
    out = {}
    inv = W.raw[W.raw.code == '00632R'].set_index('date').sort_index()
    i = inv.index.get_loc(pd.Timestamp(L.INV_RSPLIT[0]))
    out['inv_first_date'] = str(inv.index[0].date())
    out['inv_rsplit'] = dict(date=L.INV_RSPLIT[0], prev_close=float(inv['close'].iloc[i - 1]), close=float(inv['close'].iloc[i]),
                            change=float(inv['change'].iloc[i]), ref_implied=float(inv['close'].iloc[i] - inv['change'].iloc[i]),
                            ratio=float((inv['close'].iloc[i] - inv['change'].iloc[i]) / inv['close'].iloc[i - 1]),
                            shares_ratio=float(inv['shares'].iloc[i - 1] / inv['shares'].iloc[i]))
    # 其他天：close − change 應等於前收（排除反分割日）
    pcx = inv['close'].shift(1); gap = (inv['close'] - inv['change'] - pcx).abs()
    out['inv_close_minus_change_vs_prevclose_maxgap_excl_rsplit'] = float(gap.drop(pd.Timestamp(L.INV_RSPLIT[0])).iloc[1:].max())
    e = W.raw[W.raw.code == '0050'].set_index('date').sort_index()
    j = e.index.get_loc(pd.Timestamp(L.E50_SPLIT[0]))
    out['e50_split'] = dict(date=L.E50_SPLIT[0], prev_close=float(e['close'].iloc[j - 1]), ref_implied=float(e['close'].iloc[j] - e['change'].iloc[j]))
    out['inv_halt_days_in_base'] = [str(x.date()) for x in W.inv.index[~W.inv['trade'].values]]
    out['e50_halt_days_in_base'] = [str(x.date()) for x in W.tw50.index[~W.tw50['trade'].values]]
    exd = b.index[b['exec_day'].astype(bool).values]
    out['exec_days_in_inv_halt'] = [str(x.date()) for x in exd if not W.inv.loc[x, 'trade']]
    # 00632R 沒有配息：TWT49U 全部月檔搜 00632R
    hits = 0
    for f in sorted((L.TW / 'raw/twt49u/twse-exright').glob('*/*.csv.gz')):
        hits += int(pd.read_csv(f, dtype=str).apply(lambda r: r.str.contains('00632R', na=False)).any(axis=1).sum())
    out['twt49u_rows_00632R'] = hits
    # 引擎自我檢查（訓練期）
    zero = pd.Series(0.0, index=b.index)
    rs = b['navC'].pct_change().loc[st:en]
    for fund in ('e50', 'mgn'):
        o = L.overlay_etf(b, zero, W.inv[['o', 'c', 'trade']], 1, fund, 1.0, st, en)
        out[f'selfcheck_never_{fund}_maxdiff'] = float((o['ret'] - rs.loc[o['ret'].index]).abs().max())
    # 「賣 0050 買 0050（含息序列）」且成本 0：應等於原版
    e50ins = pd.DataFrame(dict(o=b['e50O'], c=b['e50C'], trade=True))
    one = pd.Series(1.0, index=b.index)
    o = L.overlay_etf(b, one, e50ins, 1, 'e50', 1.0, st, en, cost_mult=0.0)
    out['selfcheck_swap_0050_for_0050_nocost_maxdiff'] = float((o['ret'] - rs.loc[o['ret'].index]).abs().max())
    one = pd.Series(1.0, index=b.index)
    # v3 新增：永遠避險、成本 0 時，組合日報酬 ≈ 原版 ＋ 前一日避險比例 ×（工具報酬 − 0050 含息報酬）［e50］或 − 前一日避險比例 × 0050 價格報酬［mgn］，
    # 換股日也要成立（v2 的錯誤就出在換股日）
    r50p = W.tw50['c'].pct_change(); re = b['e50C'].pct_change()
    for nm, ins, sign, fund in (('e50_ideal', W.ideal, 1, 'e50'), ('e50_inv', W.inv, 1, 'e50'), ('mgn_ideal', W.ideal, 1, 'mgn'), ('mgn_short50', W.tw50, -1, 'mgn')):
        o = L.overlay_etf(b, one, ins[['o', 'c', 'trade']], sign, fund, 1.0, st, en, cost_mult=0.0)
        ix = o['ret'].index; h = o['hedge'].shift(1).loc[ix]
        ri = ins['c'].pct_change().loc[ix]
        ap = rs.loc[ix] + h * (ri - re.loc[ix]) if fund == 'e50' else rs.loc[ix] + h * ri * 1.0 * (1 if sign > 0 else 1)
        if fund == 'mgn' and sign < 0:
            ap = rs.loc[ix] - h * r50p.loc[ix]
        dd = (o['ret'] - ap).iloc[1:]
        exm = b['exec_day'].astype(bool).loc[ix].iloc[1:]
        out[f'selfcheck_always_{nm}'] = dict(corr=float(o['ret'].iloc[1:].corr(ap.iloc[1:])), absdiff_median=float(dd.abs().median()),
                                             absdiff_max_exec_days=float(dd[exm.values].abs().max()), absdiff_max_other=float(dd[~exm.values].abs().max()),
                                             sum_diff=float(dd.sum()))
    # 理想反向指數：日報酬 ＝ −0050 價格日報酬
    r50 = W.tw50['c'].pct_change(); ri = W.ideal['c'].pct_change()
    out['selfcheck_ideal_vs_minus_tw50_maxdiff'] = float((ri + r50).abs().iloc[1:].max())
    # 訓練期 00632R 覆蓋
    tr = W.inv.loc[st:en]
    out['inv_train_days_traded'] = int(tr['trade'].sum()); out['inv_train_days'] = int(len(tr))
    out['inv_train_volume_median_shares'] = float(tr['volume'].median()); out['inv_train_amount_median_ntd'] = float(tr['amount'].median())
    out['stockfrac_train'] = dict(mean=float(b['stockfrac'].loc[st:en].mean()), max=float(b['stockfrac'].loc[st:en].max()),
                                  frac_gt_0p5=float((b['stockfrac'].loc[st:en] > 0.5).mean()))
    out['risk_frac_train'] = float(W.risk.loc[st:en].mean())
    out['n_cells'] = len(L.grid()); out['n_trials_total'] = N_TRIALS
    out['etf_cost'] = dict(buy=L.ETF_BUY, sell=L.ETF_SELL)
    json.dump(out, open(HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def judge(m, base):
    return dict(J1_mdd=bool((m['maxDD'] - base['maxDD']) >= 0.05 - 1e-12), J2_cagr=bool(m['CAGR'] >= base['CAGR'] - 0.03),
                J3_calmar=bool(m['calmar'] > base['calmar']))


def row(o, c):
    m = L.metrics(o['ret'])
    m.update({k: v for k, v in c.items()})
    m.update(n_switch=o['n_switch'], n_adj=o['n_adj'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_hedge=o['mean_hedge'],
             minC=o['minC'], cap_n=o['cap_n'], deferred=o['deferred'])
    return m


def train():
    ok, pok = prereg_ok()
    assert all(ok.values()) and pok, ('code/PREREG mismatch', ok, pok)
    W = L.World(CACHE)
    W.base = W.base.loc[:L.TRAIN[1]]
    st, en = L.TRAIN
    base = L.metrics(W.base['navC'].pct_change().loc[st:en])
    rows = []
    for c in L.grid() + [FUT1]:
        m = row(W.run(c, st, en), c)
        m.update(judge(m, base)); m['qualify'] = m['J1_mdd'] and m['J2_cagr'] and m['J3_calmar']
        m['cost_x2'] = L.metrics(W.run(c, st, en, cost_mult=2.0)['ret'])
        rows.append(m)
    sel = [r for r in rows if r.get('select')]
    q = sorted([r for r in sel if r['qualify']], key=lambda r: -r['calmar'])
    train_fail = not q
    frozen = q[0] if q else max(sel, key=lambda r: r['calmar'])
    t = datetime.datetime.now(datetime.timezone.utc).isoformat()
    res = dict(stage='train', period=[st, en], base_SURGE=base, cells=rows, frozen=frozen['cell'], train_fail=train_fail,
               code_sha=code_sha(), prereg_sha=L.sha(HERE / 'PREREG.txt'), time=t)
    json.dump(res, open(HERE / 'results_train.json', 'w'), ensure_ascii=False, indent=1)
    lines = ['S138 FROZEN（訓練期 2015-07-02～2021-12-31 依 PREREG 規則選出；驗證期只跑一次）', f'時間 {t}',
             f'PREREG.txt sha256 {res["prereg_sha"]}', f'可選格（INV_e50_k0.5、INV_e50_k1.0）無格過三項門檻（判定只能是未通過）：{train_fail}',
             f'凍結：{frozen["cell"]}  訓練期 年化 {frozen["CAGR"]:.4f} MDD {frozen["maxDD"]:.4f} Calmar {frozen["calmar"]:.3f} Sharpe {frozen["sharpe"]:.3f}',
             f'原版 SURGE 訓練期：年化 {base["CAGR"]:.4f} MDD {base["maxDD"]:.4f} Calmar {base["calmar"]:.3f} Sharpe {base["sharpe"]:.3f}']
    lines += [f'code {k} {v}' for k, v in code_sha().items()]
    (HERE / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (HERE / 'FROZEN.sha256').write_text(L.sha(HERE / 'FROZEN.txt') + '  FROZEN.txt\n')
    print(f'{"cell":16s} {"CAGR":>7s} {"MDD":>7s} {"Shrp":>5s} {"Calm":>5s} {"sw":>3s} {"cost":>6s} {"hed":>5s} {"minC":>6s} cap J  x2CAGR x2MDD')
    print(f'{"SURGE":16s} {base["CAGR"]:7.4f} {base["maxDD"]:7.4f} {base["sharpe"]:5.3f} {base["calmar"]:5.3f}')
    for r in rows:
        print(f'{r["cell"]:16s} {r["CAGR"]:7.4f} {r["maxDD"]:7.4f} {r["sharpe"]:5.3f} {r["calmar"]:5.3f} {r["n_switch"]:3d} {r["cost_sum"]:6.4f} '
              f'{r["mean_hedge"]:5.3f} {r["minC"]:6.3f} {r["cap_n"]:3d} {int(r["J1_mdd"])}{int(r["J2_cagr"])}{int(r["J3_calmar"])} '
              f'{r["cost_x2"]["CAGR"]:7.4f} {r["cost_x2"]["maxDD"]:7.4f}')
    print('FROZEN', frozen['cell'], 'train_fail', train_fail)


def inst_stats(W, st, en):
    """00632R 相對理想 −1×台灣 50（0050 價格代理）與 −TX 的日差、月持有耗損（描述）。"""
    inv, tw, ide, tx = W.inv.loc[st:en], W.tw50.loc[st:en], W.ideal.loc[st:en], W.tx.loc[st:en]
    ok = inv['trade'] & tw['trade']
    ri = W.inv['c'].pct_change().loc[st:en]; r50 = W.tw50['c'].pct_change().loc[st:en]
    rtx = (tx['pc'] / tx['pcp'] - 1)
    d = (ri - (-r50))[ok].dropna()
    dtx = (ri - (-rtx))[ok].dropna()
    reg = np.polyfit(r50[ok].dropna().loc[d.index], ri.loc[d.index], 1)
    out = dict(days=int(len(d)), gap_vs_ideal_mean_ann=float(d.mean() * L.ANN), te_vs_ideal_ann=float(d.std() * np.sqrt(L.ANN)),
               beta_vs_tw50=float(reg[0]), gap_vs_minus_tx_mean_ann=float(dtx.mean() * L.ANN), te_vs_minus_tx_ann=float(dtx.std() * np.sqrt(L.ANN)),
               tx_minus_tw50_price_ann=float((rtx - r50).dropna().mean() * L.ANN),
               gap_by_year={int(y): float(v.mean() * L.ANN) for y, v in d.groupby(d.index.year)})
    # 月持有（換股日開盤→下個換股日開盤）：−1×期間報酬 vs 理想每日重設 vs 實際 00632R
    b = W.base.loc[st:en]
    exd = list(b.index[b['exec_day'].astype(bool).values])
    rows = []
    for a, z in zip(exd[:-1], exd[1:]):
        p50 = W.tw50.loc[z, 'o'] / W.tw50.loc[a, 'o'] - 1
        pid = W.ideal.loc[z, 'o'] / W.ideal.loc[a, 'o'] - 1
        piv = W.inv.loc[z, 'o'] / W.inv.loc[a, 'o'] - 1
        rows.append((a, -p50, pid, piv))
    m = pd.DataFrame(rows, columns=['d', 'neg_period', 'ideal', 'inv']).set_index('d')
    out['monthly'] = dict(n=int(len(m)), reset_decay_mean_per_month=float((m['ideal'] - m['neg_period']).mean()),
                          reset_decay_sum=float((m['ideal'] - m['neg_period']).sum()),
                          reset_decay_worst=float((m['ideal'] - m['neg_period']).min()),
                          inv_vs_ideal_mean_per_month=float((m['inv'] - m['ideal']).mean()),
                          inv_vs_ideal_sum=float((m['inv'] - m['ideal']).sum()))
    # 長期耗損：整段持有
    out['hold_whole_period'] = dict(neg_tw50=float(-(tw['c'].iloc[-1] / tw['c'].iloc[0] - 1)),
                                    ideal=float(ide['c'].iloc[-1] / ide['c'].iloc[0] - 1), inv=float(inv['c'].iloc[-1] / inv['c'].iloc[0] - 1))
    return out


def practical(W, c, st, en, T0=1_000_000):
    """100 萬帳戶：交易筆數、金額、整張／零股、占當日成交量（只描述）。"""
    o = W.run(c, st, en, log=True)
    eq = (1 + o['ret']).cumprod()
    tr = []
    for x in o['trades']:
        dt = pd.Timestamp(x['date'])
        i = o['ret'].index.get_loc(dt)
        nav_prev = T0 * (eq.iloc[i - 1] if i > 0 else 1.0)
        amt = abs(x['dV']) / x['T'] * nav_prev
        amt50 = abs(x['d0050']) / x['T'] * nav_prev
        px = float(W.inv.loc[dt, 'o'] / (L.INV_RSPLIT[1] if dt < pd.Timestamp(L.INV_RSPLIT[0]) else 1.0))
        px50 = float(W.raw[(W.raw.code == '0050') & (W.raw.date == dt)]['open'].iloc[0])
        sh = amt / px
        tr.append(dict(date=x['date'], ntd_inv=round(amt), px_inv=px, lots_inv=int(sh // 1000), odd_inv=int(round(sh % 1000)),
                       inv_day_amount_ntd=float(W.inv.loc[dt, 'amount']), pct_of_day_amount=float(amt / W.inv.loc[dt, 'amount']),
                       ntd_0050=round(amt50), px_0050=px50, lots_0050=int((amt50 / px50) // 1000), odd_0050=int(round((amt50 / px50) % 1000)),
                       buy_inv=bool(x['dV'] > 0), risk=x['risk']))
    return dict(cell=c['cell'], T0=T0, n_trade_days=len(tr), trades=tr, cost_sum_frac=o['cost_sum'],
                max_pct_of_day_amount=max([t['pct_of_day_amount'] for t in tr], default=0.0),
                nav_end=float(T0 * eq.iloc[-1]))


def tmf_estimate(W, T0=1_000_000):
    d = pd.read_csv(L.TW / 'raw/ext_taifex/tables/fut_daily_TMF.csv.gz', dtype={'expiry': str})
    d = d[(d['session'] == 'regular') & (d['is_spread'] == 0)]
    first = str(d['date'].min())
    vol = d.groupby('date')['volume'].sum()
    mg = pd.read_csv(L.TW / 'raw/ext_taifex/tables/margin_index_current.csv', header=None, skiprows=2)
    row = mg[mg[0] == '微型臺指期貨'].iloc[0]
    b = W.base
    exd = b.index[(b['exec_day'].astype(bool).values) & (b.index >= first)]
    rows = []
    for t in exd:
        i = b.index.get_loc(t)
        sfp = b['stockfrac'].iloc[i - 1]
        px = W.tx.loc[t, 'po']
        need = sfp * T0 / (10 * px)
        rows.append(dict(date=str(t.date()), risk=int(W.risk.loc[t] > 0.5), stockfrac=float(sfp), tx_open=float(px),
                         tmf_notional=float(10 * px), contracts_exact=float(need), contracts_round=int(round(need)),
                         hedge_ratio_after_round=float(round(need) / need) if need > 0 else None))
    return dict(first_date=first, median_daily_volume_regular=float(vol.median()), margin_table=dict(updated='2026/08/12 (官方現行表)',
                settle=int(row[1]), maint=int(row[2]), initial=int(row[3])), exec_rows=rows)


def validate():
    out_p = HERE / 'results_valid.json'
    if out_p.exists():
        sys.exit('results_valid.json 已存在，驗證只准跑一次，拒跑。')
    ok, pok = prereg_ok()
    assert all(ok.values()) and pok, ('code/PREREG mismatch', ok, pok)
    ftxt = (HERE / 'FROZEN.txt').read_text(encoding='utf-8')
    assert (HERE / 'FROZEN.sha256').read_text().split()[0] == L.sha(HERE / 'FROZEN.txt')
    for k, v in code_sha().items():
        assert v in ftxt, ('code changed since FROZEN', k)
    tr = json.load(open(HERE / 'results_train.json'))
    W = L.World(CACHE)
    st, en = L.VALID
    rs = W.base['navC'].pct_change().loc[st:en]
    base = L.metrics(rs)
    base['dsr'] = L.dsr(base['sharpe'], base['n_days'], N_TRIALS, base['skew'], base['kurt'], SR_VAR)
    res = dict(stage='validate', period=[st, en], base_SURGE=base, base_0050=L.metrics(W.base['e50C'].pct_change().loc[st:en]),
               n_trials=N_TRIALS, sr_var_ann=SR_VAR, train_fail=tr['train_fail'], frozen=tr['frozen'], cells={},
               code_sha=code_sha(), time=datetime.datetime.now(datetime.timezone.utc).isoformat())
    for c in L.grid() + [FUT1]:
        o = W.run(c, st, en)
        m = row(o, c)
        m['dsr'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR)
        m.update(judge(m, base)); m['J4_dsr'] = bool(m['dsr'] > 0.95)
        m['cost_x2'] = L.metrics(W.run(c, st, en, cost_mult=2.0)['ret'])
        m['by_year'] = {y: float((1 + o['ret'].loc[str(y)]).prod() - 1) for y in range(2022, 2027)}
        if c['cell'] == tr['frozen']:
            m['pass'] = bool(m['J1_mdd'] and m['J2_cagr'] and m['J3_calmar'] and m['J4_dsr'] and not tr['train_fail'])
            pd.DataFrame({'ret': o['ret'], 'hedge': o['hedge']}).to_csv(HERE / f'valid_nav_{c["cell"]}.csv.gz', float_format='%.10g')
        res['cells'][c['cell']] = m
    res['base_SURGE']['by_year'] = {y: float((1 + rs.loc[str(y)]).prod() - 1) for y in range(2022, 2027)}
    # 分解（描述；合成工具不是可投資策略）：A TX 期貨 → B 放空台灣 50 價格（不重設）→ C 理想每日重設 −1× → D 實際 00632R（同 mgn 結構）
    chain = [FUT1, dict(cell='SYN_short50_mgn_k1.0', kind='etf', inst='short50', fund='mgn', k=1.0),
             dict(cell='SYN_ideal_mgn_k1.0', kind='etf', inst='ideal', fund='mgn', k=1.0), L.grid()[2], L.grid()[1], L.grid()[0],
             dict(cell='SYN_ideal_e50_k0.5', kind='etf', inst='ideal', fund='e50', k=0.5)]
    dec = {}
    for nm, (a, z) in (('train', L.TRAIN), ('valid', L.VALID)):
        dec[nm] = {}
        for c in chain:
            for cm in (1.0, 0.0):
                o = W.run(c, a, z, cost_mult=cm)
                mm = L.metrics(o['ret'])
                dec[nm][f'{c["cell"]}|cost{cm:g}'] = dict(CAGR=mm['CAGR'], maxDD=mm['maxDD'], calmar=mm['calmar'], sharpe=mm['sharpe'],
                                                          cost_sum=o['cost_sum'], mean_hedge=o['mean_hedge'])
    res['decomposition'] = dec
    res['inst_stats'] = {nm: inst_stats(W, a, z) for nm, (a, z) in (('train', L.TRAIN), ('valid', L.VALID))}
    cfz = {c['cell']: c for c in L.grid()}
    res['practical'] = {nm: {cc: practical(W, cfz[cc], a, z) for cc in ('INV_e50_k0.5', 'INV_e50_k1.0')}
                        for nm, (a, z) in (('train', L.TRAIN), ('valid', L.VALID))}
    res['tmf'] = tmf_estimate(W)
    json.dump(res, open(out_p, 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in res.items() if k not in ('practical', 'tmf')}, ensure_ascii=False, indent=1, default=str)[:20000])


if __name__ == '__main__':
    {'check': check, 'train': train, 'validate': validate}[sys.argv[1]]()
