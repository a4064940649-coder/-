#!/usr/bin/env python3
"""S128 恐慌後做多大盤。用法：python3 -I -B run_s128.py check|train|freeze|valid
check ：資料與時點檢查 → data_check.json（只用到 2021-12-31 的報酬無關檢查）
train ：訓練期（資料讀入即截到 2021-12-31）→ results_train.json
freeze：依 PREREG 選格規則凍結 → FROZEN.json＋sha256
valid ：驗證期 2022-01～2026-10，只跑一次（results.json 已存在就拒絕）→ results.json
"""
import hashlib, json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).parent
sys.path.insert(0, str(D))
import s128lib as L

def J(name, o):
    (D / name).write_text(json.dumps(L.rnd(o), ensure_ascii=False, indent=1), encoding='utf-8')

def chk_prereg():
    h = hashlib.sha256((D / 'PREREG.json').read_bytes()).hexdigest()
    assert h == (D / 'PREREG.sha256').read_text().split()[0], 'PREREG 雜湊不符'
    P = json.loads((D / 'PREREG.json').read_text())
    assert P['lib_sha256'] == L.sha(D / 's128lib.py'), 's128lib.py 在事前登記後被改過'
    return h

def sig_hash(s, hi):
    x = s[s.index <= hi][['A', 'B', 'AB']].astype(int)
    return hashlib.sha256((','.join(map(str, x.index.strftime('%Y%m%d'))) + '|' + x.to_csv(index=False)).encode()).hexdigest()

# ------------------------------------------------------------------ check
def do_check():
    chk_prereg()
    cut = L.TRAIN_CUT
    o = {'id': 'S128', 'stage': 'check（資料截到 2021-12-31；不含任何報酬）'}
    ld = L.load_ld_ratio(cut); mg = L.load_margin(cut); e = L.load_e50(cut); s = L.build_signals(cut)
    o['limit_down_ratio'] = {'first': ld.index[0], 'last': ld.index[-1], 'days': len(ld), 'src_days': ld['src'].value_counts().to_dict(),
                             'n_listed_median_by_year': {str(k): float(v) for k, v in ld['n'].groupby(ld.index.year).median().items()}}
    # 自算 vs 官方（2015H1 重疊；7% 與 10% 兩種幅度都有）
    p = pd.read_csv(L.PRE, dtype={'code': str}); p = p[p['date'] >= '2015-01-01']
    p['prev'] = p['close'] - p['change']; p = p[(p['close'] > 0) & (p['prev'] > 0)]
    lim = np.where(p['date'] >= '2015-06-01', 0.10, 0.07)
    raw = p['prev'].values * (1 - lim); tk = L._tick(raw)
    p['ld'] = (p['close'].values <= np.ceil(raw / tk - 1e-6) * tk + 1e-6) & (p['xflag'].values == 0)
    a = p.groupby('date').agg(ld=('ld', 'sum'), n=('code', 'size')); a.index = pd.to_datetime(a.index)
    b = ld[ld['src'] == 'official'].reindex(a.index)
    j = pd.DataFrame({'self_ld': a['ld'], 'self_n': a['n'], 'off_ld': b['ld'], 'off_n': b['n']}).dropna()
    o['self_vs_official_2015H1'] = {'days': len(j), 'corr_count': float(j['self_ld'].corr(j['off_ld'])),
        'corr_ratio': float((j['self_ld'] / j['self_n']).corr(j['off_ld'] / j['off_n'])),
        'max_abs_ratio_diff': float(((j['self_ld'] / j['self_n']) - (j['off_ld'] / j['off_n'])).abs().max()),
        'self_n_median': float(j['self_n'].median()), 'off_n_median': float(j['off_n'].median()),
        'top3_days': {str(d.date()): {'self': int(r['self_ld']), 'official': int(r['off_ld'])} for d, r in j.sort_values('off_ld').tail(3).iterrows()},
        'note': 'asoul 檔家數約為官方的 83%（缺一部分股票，可能偏存活者）；跌停「比例」兩邊幾乎相同，所以訊號用比例不用家數。'}
    q = pd.read_csv(L.PRE, dtype={'code': str}, usecols=['date', 'close', 'change'])
    q = q[(q['date'] >= '2008-10-01') & (q['date'] <= '2008-11-07')]; q['ret'] = q['change'] / (q['close'] - q['change'])
    o['halved_limit_2008'] = {'p02_daily_return': {k: round(float(v), 4) for k, v in q.groupby('date')['ret'].quantile(0.02).items()},
                              'note': '2008-10-13～10-24 每天最低約 −3.5%（跌幅減半），前後為 −7%；程式這 10 天用 3.5% 判跌停。'}
    f = pd.concat([L._tsd('marginmkt_twse_market_early', cut), L._tsd('marginmkt_twse_market', cut)])
    f = f[f['item'] == '融資金額(仟元)'].set_index('date').sort_index()
    idn = (f['prev'] + f['buy'] - f['sell'] - f['repay'] - f['balance']).abs()
    gap = (f['prev'] - f['balance'].shift(1)).abs() / f['balance']
    o['margin'] = {'first': mg.index[0], 'last': mg.index[-1], 'days': len(mg), 'identity_violations_gt_1k': int((idn > 1).sum()),
                   'prev_vs_yesterday_balance_gap_max_pct': float(gap.max() * 100), 'gap_gt_0.5pct_days': int((gap > 0.005).sum()),
                   'min_1d_change_pct': float((mg.pct_change().min()) * 100), 'min_1d_change_day': mg.pct_change().idxmin(),
                   'note': '餘額＝前日餘額＋買進−賣出−現償：誤差超過 1 仟元的天數如上（幾乎全部成立）；「前日餘額」與前一日「今日餘額」有小差（停資／下市調整），最大值如上。'}
    o['calendar'] = {'signal_days': len(s), 'first_defined': s.index[s['defined'].values][0],
                     'ld_days_missing_margin': int(len(ld.index.difference(mg.index))), 'margin_days_missing_ld_since_2007': int(len(mg.index[mg.index >= ld.index[0]].difference(ld.index))),
                     'signal_days_missing_e50': int(len(s.index.difference(e.index))), 'e50_days_missing_signal': int(len(e.index[e.index >= s.index[0]].difference(s.index)))}
    off = pd.read_csv(L.E50_OFF, parse_dates=['date']).set_index('date')['adj']; old = pd.read_csv(L.E50_OLD, parse_dates=['date']).set_index('date')['adj']
    jj = pd.concat([off.pct_change().rename('o'), old.pct_change().rename('j')], axis=1).loc['2015-01-06':'2021-12-31'].dropna()
    o['e50'] = {'adj_first': e.index[0], 'open_first': e['adjo'].first_valid_index(), 'open_missing_since_2015': int(e.loc['2015':, 'adjo'].isna().sum()),
                'official_vs_jonatw_daily_ret_2015_2021': {'days': len(jj), 'max_abs_diff': float((jj['o'] - jj['j']).abs().max()), 'corr': float(jj['o'].corr(jj['j']))},
                'note': '2015 年以前本機沒有 0050 開盤價（asoul 檔只有四碼股票），所以 2008～2014 只能做隔日收盤版。'}
    tx = L.load_tx(cut); o['tx'] = {'first': tx['date'].min(), 'last_in_train': tx['date'].max(), 'contracts': int(tx['contract'].nunique())}
    # 時點檢查
    tc = {}
    r = s['ratio']; ok = True
    for t in s.index[s['defined'].values][::97]:
        k = s.index.get_loc(t); w = r.iloc[k - L.WIN:k]
        ok &= abs(float(w.quantile(L.A_Q)) - float(s.at[t, 'a_thr'])) < 1e-12
    tc['A_threshold_uses_only_prior_250_days'] = bool(ok)
    chg = mg / mg.shift(L.B_K) - 1; ok = True
    for t in s.index[s['defined'].values][::97]:
        k = chg.index.get_loc(t); w = chg.iloc[k - L.WIN:k]
        ok &= abs(float(w.quantile(L.B_Q)) - float(s.at[t, 'b_thr'])) < 1e-12
    tc['B_threshold_uses_only_prior_250_days'] = bool(ok)
    s18 = L.build_signals('2018-12-31')
    cols = ['ratio', 'a_thr', 'chg5', 'b_thr']
    tc['truncation_invariance_cut2018_vs_cut2021'] = {'days': len(s18), 'max_abs_diff': float((s18[cols] - s.loc[s18.index, cols]).abs().max().max()),
                                                     'signal_flags_identical': bool((s18[['A', 'B', 'AB']] == s.loc[s18.index, ['A', 'B', 'AB']]).all().all())}
    e0 = L.E50(e); bad = 0; n = 0
    for t in s.index[s['A'] | s['B']]:
        for ent in ('open', 'close'):
            x = e0.trade(t, 3, ent)
            if x: n += 1; bad += int(not x['entry'] > t)
    tc['entry_strictly_after_signal_day'] = {'checked': n, 'violations': bad}
    tc['items'] = {
        '跌停家數': 't 日 13:30 收盤後才有；用在 t+1 日開盤（0050 09:00、TX 08:45）以後。',
        '融資金額': 't 日餘額在 t 日晚間約 21:00 公布（比 TX 夜盤開盤晚，但早於 t+1 日 08:45）；用在 t+1 日開盤以後。本機檔沒有公布時戳，無法逐日核對是否有延後公布。',
        '門檻': '過去 250 個交易日的滾動分位數，shift(1) 不含當日；另加事前寫死的絕對下限（2%、−3%）。沒有用全樣本分位數。',
        '跌停幅度制度': '7%（2015-05-29 以前）、10%（2015-06-01 起）、2008-10-13～10-24 跌幅減半 3.5%：是當時已公告的制度。滾動分位數會自動適應制度改變，但 2015-06 之後 250 天內的分位數混有兩種制度。',
        '0050 含息開盤': '含息收盤×當日開盤÷當日收盤；除息日當天的倍數同時作用在開盤與收盤，不偷看。',
        '訓練資料': '訓練階段每個載入函式讀入即丟掉 2021-12-31 之後的列（tsd_extra 以檔名跳過 2022 以後的分檔）。',
        '已知瑕疵': 'asoul 2007～2014 的股票家數約為官方 83%，可能缺已下市股票（存活者偏誤只影響訊號 A 的家數比，不影響 0050 報酬）；融資資料是今天看到的版本，若官方事後更正無法得知。'}
    o['timing_checks'] = tc
    o['train_signal_days_by_year'] = {c: {str(k): int(v) for k, v in s[s[c]].groupby(s[s[c]].index.year).size().items()} for c in ('A', 'B', 'AB')}
    o['input_sha256'] = {str(p): L.sha(p) for p in (L.PRE, L.E50_OFF, L.E50_OLD, L.TXC)}
    J('data_check.json', o); print(json.dumps(L.rnd(o['timing_checks']), ensure_ascii=False)[:600])

# ------------------------------------------------------------------ train
def cell_block(inst, s, col, H, period, entry, tx=False):
    tr, allr = L.run_cell(inst, s, col, H, period, entry)
    st = L.stats(tr, allr)
    if len(tr):
        st['panics'] = L.panic_table(tr)
        if tx:
            for sl in (3.0, 5.0):
                st[f'net_mean_pct_slip{int(sl)}'] = float(L.tx_net(tr['p_entry'].values, tr['p_exit'].values, sl).mean() * 100)
    return tr, allr, st

def do_train():
    h = chk_prereg()
    cut = L.TRAIN_CUT
    s = L.build_signals(cut); e0 = L.E50(L.load_e50(cut)); tx = L.TX(L.load_tx(cut))
    assert s.index.max() <= pd.Timestamp(cut) and e0.days.max() <= pd.Timestamp(cut) and tx.days.max() <= pd.Timestamp(cut)
    out = {'id': 'S128', 'stage': 'train', 'prereg_sha256': h, 'data_cut': cut, 'signal_hash_le_2021': sig_hash(s, pd.Timestamp(cut)), 'cells': {}}
    for g, (col, H) in L.CELLS.items():
        c = {'signal': col, 'H': H}
        _, _, c['long_close_2008_2021'] = cell_block(e0, s, col, H, L.TRAIN, 'close')
        _, _, c['open_2015_2021'] = cell_block(e0, s, col, H, ('2015-01-01', '2021-12-31'), 'open')
        _, _, c['close_2015_2021'] = cell_block(e0, s, col, H, ('2015-01-01', '2021-12-31'), 'close')
        _, _, c['tx_open_2016_2021'] = cell_block(tx, s, col, H, ('2016-10-01', '2021-12-31'), 'open', tx=True)
        out['cells'][g] = c
        a = c['long_close_2008_2021']; b = c['open_2015_2021']
        print(g, col, H, 'long n', a['n'], 'ep', a.get('episodes'), 'net', round(a.get('net_mean_pct', 0), 3), 't', a.get('t_episode_cluster'), 'any', round(a.get('anyday_net_mean_pct', 0), 3),
              '| open15 n', b['n'], 'net', round(b.get('net_mean_pct', 0), 3), 't', b.get('t_episode_cluster'))
    J('results_train.json', out)

def do_freeze():
    h = chk_prereg()
    assert not (D / 'FROZEN.json').exists(), 'FROZEN.json 已存在'
    R = json.loads((D / 'results_train.json').read_text())
    cand = {g: c['long_close_2008_2021'] for g, c in R['cells'].items() if c['long_close_2008_2021']['n'] >= 10 and c['long_close_2008_2021'].get('t_episode_cluster') is not None}
    best = max(v['t_episode_cluster'] for v in cand.values())
    pick = sorted(g for g, v in cand.items() if best - v['t_episode_cluster'] < 0.10)[0]
    c = R['cells'][pick]; a = c['long_close_2008_2021']; b = c['open_2015_2021']
    pos = [k for k, v in a['panics'].items() if v['n'] > 0 and v['net_mean_pct'] > 0]
    gate = {'T1': bool(a['net_mean_pct'] > 0 and a['t_episode_cluster'] >= 2), 'T2': bool(b['n'] > 0 and b['net_mean_pct'] > 0), 'T3': bool(len(pos) >= 3)}
    F = {'id': 'S128', 'frozen_cell': pick, 'signal': c['signal'], 'H': c['H'], 'prereg_sha256': h, 'results_train_sha256': L.sha(D / 'results_train.json'),
         'lib_sha256': L.sha(D / 's128lib.py'), 'signal_hash_le_2021': R['signal_hash_le_2021'],
         'selection': {g: {'n': v['n'], 't_episode_cluster': v['t_episode_cluster'], 'net_mean_pct': v['net_mean_pct']} for g, v in cand.items()},
         'train_gate': gate, 'train_gate_detail': {'T1_net_pct': a['net_mean_pct'], 'T1_t': a['t_episode_cluster'], 'T2_net_pct': b.get('net_mean_pct'), 'T2_n': b['n'],
                                                   'T3_positive_panics': pos, 'T3_all_five_positive': bool(len(pos) == 5), 'T3_panics': a['panics']},
         'train_gate_pass': bool(all(gate.values())),
         'note': '訓練門檻沒過仍跑一次驗證，但最終判定一律不通過（PREREG）。' if not all(gate.values()) else '訓練門檻通過。'}
    J('FROZEN.json', F)
    hh = hashlib.sha256((D / 'FROZEN.json').read_bytes()).hexdigest(); (D / 'FROZEN.sha256').write_text(hh + '  FROZEN.json\n')
    print(pick, gate, hh)

# ------------------------------------------------------------------ valid
def do_valid():
    h = chk_prereg()
    assert not (D / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次'
    fh = hashlib.sha256((D / 'FROZEN.json').read_bytes()).hexdigest()
    assert fh == (D / 'FROZEN.sha256').read_text().split()[0]
    F = json.loads((D / 'FROZEN.json').read_text())
    assert F['lib_sha256'] == L.sha(D / 's128lib.py')
    s = L.build_signals(None); ee = L.load_e50(None); e0 = L.E50(ee); tx = L.TX(L.load_tx(None))
    assert sig_hash(s, pd.Timestamp(L.TRAIN_CUT)) == F['signal_hash_le_2021'], '2021 以前的訊號與訓練時不同（截斷不變性失敗）'
    col, H, g = F['signal'], F['H'], F['frozen_cell']
    out = {'id': 'S128', 'stage': 'valid（只跑一次）', 'prereg_sha256': h, 'frozen_sha256': fh, 'frozen_cell': g, 'signal': col, 'H': H, 'period': L.VALID,
           'truncation_check': '用全部資料重建的 2021 以前訊號，與訓練階段（截斷資料）逐日相同'}
    tr, allr, st = cell_block(e0, s, col, H, L.VALID, 'open')
    out['frozen_open'] = st
    trc, _, out['frozen_close'] = cell_block(e0, s, col, H, L.VALID, 'close')
    txp = ('2022-01-01', '2026-10-05')
    _, _, out['frozen_tx_open'] = cell_block(tx, s, col, H, txp, 'open', tx=True)
    _, _, out['frozen_tx_close'] = cell_block(tx, s, col, H, txp, 'close', tx=True)
    out['trades_open'] = [{k: x[k] for k in ('sig', 'entry', 'exit', 'gross', 'net', 'mae', 'episode')} for _, x in tr.iterrows()]
    # 逐日序列、在場比例、年化貢獻
    cal = e0.days[(e0.days >= L.VALID[0]) & (e0.days <= L.VALID[1])]
    dm = L.daily_mtm_e50(e0, tr, 'open').reindex(cal).fillna(0.0) if len(tr) else pd.Series(0.0, index=cal)
    yrs = len(cal) / L.ANN
    inm = int(len(tr) * H)
    out['exposure'] = {'trading_days': len(cal), 'years': yrs, 'in_market_days': inm, 'in_market_frac': inm / len(cal),
                       'annual_contribution_pct_simple': float(tr['net'].sum() * 100 / yrs) if len(tr) else 0.0,
                       'compounded_total_pct': float(((1 + dm).prod() - 1) * 100), 'trades_per_year': len(tr) / yrs,
                       'e50_buy_hold_total_pct': float((ee['adj'].reindex(cal).iloc[-1] / ee['adj'].reindex(cal).iloc[0] - 1) * 100)}
    sg = L.surge_returns()
    jn = pd.concat([dm.rename('x'), sg.rename('s')], axis=1, join='inner').dropna()
    act = jn['x'] != 0
    out['corr_surge'] = {'all_days': float(jn['x'].corr(jn['s'])) if jn['x'].std() > 0 else None,
                         'in_market_days_only': float(jn.loc[act, 'x'].corr(jn.loc[act, 's'])) if act.sum() > 5 else None, 'n_all': len(jn), 'n_in_market': int(act.sum()),
                         'surge_mean_daily_pct_on_in_market_days': float(jn.loc[act, 's'].mean() * 100) if act.sum() else None}
    e50r = ee['adj'].pct_change()
    bw = {}
    for k, (a, b) in {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30')}.items():
        t2 = tr[(tr['entry'] >= a) & (tr['entry'] <= b)] if len(tr) else tr
        bw[k] = {'trades': len(t2), 'net_mean_pct': float(t2['net'].mean() * 100) if len(t2) else None, 'sum_net_pct': float(t2['net'].sum() * 100) if len(t2) else 0.0,
                 'worst_pct': float(t2['net'].min() * 100) if len(t2) else None,
                 'strategy_compounded_pct': float(((1 + dm.loc[a:b]).prod() - 1) * 100), 'surge_pct': float(((1 + sg.loc[a:b]).prod() - 1) * 100),
                 'e50_pct': float(((1 + e50r.loc[a:b]).prod() - 1) * 100)}
    out['surge_bear_windows'] = bw
    # 檢定力
    G = st.get('episodes', 0); sd = st.get('episode_sd_of_means_pct')
    out['power'] = {'n_trades': st['n'], 'episodes': G, 'episode_sd_of_means_pct': sd,
                    'min_mean_for_t2_pct': (2 * sd / math.sqrt(G)) if sd and G else None, 'mde_80pct_power_pct': (2.84 * sd / math.sqrt(G)) if sd and G else None,
                    'note': '以 episode 平均的標準差近似：要 t ≥ 2，真實平均至少要 2·sd/√G；80% 檢定力約需 2.84·sd/√G。'}
    # 判定
    n = st['n']
    C = {'C1': bool(n > 0 and st['net_mean_pct'] > 0 and (st.get('t_episode_cluster') or -9) >= 2),
         'C2': bool(n > 0 and (st.get('diff_vs_other_days_pct') or -9) > 0 and (st.get('diff_t_month_cluster') or -9) >= 2),
         'C3': bool(n > 5 and (st.get('net_ex_top5_pct') or -9) > 0),
         'C4': bool(F['train_gate_pass']), 'C5': bool(n >= 8 and G >= 4)}
    out['verdict'] = {'conditions': C, 'pass': bool(all(C.values())), 'text': '通過' if all(C.values()) else '不通過'}
    # 其他五格（描述，不改判定）
    oth = {}
    for g2, (c2, H2) in L.CELLS.items():
        if g2 == g: continue
        _, _, a = cell_block(e0, s, c2, H2, L.VALID, 'open'); _, _, b = cell_block(tx, s, c2, H2, txp, 'open', tx=True)
        keep = ('n', 'episodes', 'net_mean_pct', 't_episode_cluster', 'win_rate', 'anyday_net_mean_pct', 'diff_vs_other_days_pct', 'diff_t_month_cluster', 'net_ex_top5_pct', 'worst_pct', 'worst_entry')
        oth[g2] = {'signal': c2, 'H': H2, 'e50_open': {k: a.get(k) for k in keep}, 'tx_open': {k: b.get(k) for k in keep}}
    out['other_cells_descriptive_only'] = oth
    J('results.json', out)
    print(json.dumps(L.rnd({k: st.get(k) for k in ('n', 'episodes', 'net_mean_pct', 't_episode_cluster', 'anyday_net_mean_pct', 'diff_vs_other_days_pct', 'diff_t_month_cluster', 'net_ex_top5_pct', 'worst_pct')}), ensure_ascii=False))
    print(out['verdict'])

if __name__ == '__main__':
    {'check': do_check, 'train': do_train, 'freeze': do_freeze, 'valid': do_valid}[sys.argv[1]]()
