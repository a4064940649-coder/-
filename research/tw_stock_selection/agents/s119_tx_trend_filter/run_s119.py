#!/usr/bin/env python3
"""S119 台指期均線趨勢濾網：資料檢查 → 事前登記 → 訓練選格＋長歷史描述 → 凍結 → 驗證（只跑一次）。
用法：python3 -I -B run_s119.py check | prereg | train | validate
"""
import json, sys, datetime, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s119lib as L

CODE_FILES = ['s119lib.py', 'run_s119.py']


def wjson(name, obj):
    p = HERE / name
    p.write_text(json.dumps(L.rnd(obj), ensure_ascii=False, indent=1), encoding='utf-8')
    if name in ('PREREG.json', 'FROZEN.json'):
        (HERE / name.replace('.json', '.sha256')).write_text(L.sha(p) + '  ' + name + '\n')
    return p


def code_sha():
    return {f: L.sha(HERE / f) for f in CODE_FILES}


def data_sha():
    return {str(p): L.sha(p) for p in [L.TXDIR / 'input/prices.csv', L.TXDIR / 'input/all_contracts.csv', L.TAIEX, L.NAV]}


def base():
    near, allc = L.load_tx()
    tw = L.load_taiex(near['date'])
    mk = L.Market(near, allc)
    return near, allc, tw, mk


def pos_array(tw, mk, g):
    ma, below = L.GRIDS[g]
    return L.target_pos(tw['close'], ma, below).reindex(mk.dates).values


# ---------------------------------------------------------------- check
def check():
    near, allc, tw, mk = base()
    out = {'data_sha256': data_sha()}
    out['tx'] = {'rows': int(len(near)), 'start': str(near['date'].min().date()), 'end': str(near['date'].max().date())}
    exp = L.expiry_map(allc)
    # 結算日是否＝第三個週三（或順延）；只看日期，不看報酬
    e = exp[exp < pd.Timestamp('2099-01-01')]
    wd = e.dt.weekday.value_counts().to_dict()
    not_wed = {k: str(v.date()) for k, v in e.items() if v.weekday() != 2}
    out['settlement'] = {'expired_contracts': int(len(e)), 'weekday_counts(2=週三)': {str(k): int(v) for k, v in wd.items()},
                         'not_wednesday': not_wed, 'note': '契約最後一筆資料日＝最後交易日（結算日）。非週三者為假日順延。'}
    out['held_contract'] = {
        'rule': 'H(d)＝最後交易日嚴格晚於 d 的最近月份契約；在結算日的前一交易日收盤換月。',
        'rolls': int(mk.roll.sum()),
        'missing_prev_close': int(np.isnan(mk.pc[1:]).sum()), 'missing_open': int(np.isnan(mk.o[1:]).sum()), 'missing_close': int(np.isnan(mk.c[1:]).sum()),
        'missing_high_low': int(np.isnan(mk.hi[1:]).sum() + np.isnan(mk.lo[1:]).sum()),
        'held_differs_from_prices_csv_near_days': int(sum(1 for h, c in zip(mk.H, near['contract']) if h != c)),
        'held_differs_note': '差異日應只有結算日當天（prices.csv 的近月在結算日仍是到期契約，本研究已換到次月）。',
        'held_differs_all_on_settlement_day': bool(all(exp[c] == d for h, c, d in zip(mk.H, near['contract'], near['date']) if h != c)),
        'first_rolls': [f"{str(mk.dates[i - 1].date())} 收盤：{mk.H[i - 1]}→{mk.H[i]}" for i in np.where(mk.roll)[0][:3]]}
    twr = pd.read_csv(L.TAIEX, parse_dates=['date'])
    lo, hi = near['date'].min(), near['date'].max()
    ov = twr[(twr['date'] >= lo) & (twr['date'] <= hi)]
    out['calendar_tx_vs_taiex'] = {'tx_not_in_taiex': sorted(str(d.date()) for d in set(near['date']) - set(ov['date'])),
                                   'taiex_not_in_tx(已剔除)': sorted(str(d.date()) for d in set(ov['date']) - set(near['date']))}
    chi = pd.read_csv(L.TXDIR / 'input/taiex.csv', encoding='utf-8-sig')
    chi.columns = [c.lower() for c in chi.columns]
    if 'date' in chi.columns and 'close' in chi.columns:
        chi['date'] = pd.to_datetime(chi['date'])
        j = chi.set_index('date')['close'].to_frame('a').join(tw['close'].rename('b'), how='inner')
        out['taiex_cross_check_vs_chijiun'] = {'overlap_days': int(len(j)), 'max_abs_diff': float((j['a'] - j['b']).abs().max())}
    d = twr['date'].sort_values()
    gaps = d[d.diff().dt.days > 10]
    out['taiex_long'] = {'start': str(d.min().date()), 'end': str(d.max().date()), 'rows': int(len(d)),
                         'gaps_gt_10d': [str(x.date()) + f'(前一日 {str(d[d < x].max().date())})' for x in gaps],
                         'months_with_zero_rows_1999_2016': [str(m) for m in pd.period_range('1999-01', '2016-09', freq='M') if m not in set(d.dt.to_period('M'))]}
    sig = {}
    for g in L.GRIDS:
        p = pos_array(tw, mk, g)
        sig[g] = {'nan_on_tx_days': int(np.isnan(p).sum())}
    out['signal_alignment'] = sig
    out['ma_warmup'] = '加權指數 1999 起，TX 首日（2016-10-05）以前已有足夠資料，MA100 不需在樣本內暖機。'
    s = L.surge_returns()
    out['surge'] = {'file': str(L.NAV), 'col': L.SURGE_COL, 'start': str(s.index.min().date()), 'end': str(s.index.max().date()),
                    'tx_days_missing_in_surge': int((~near['date'].iloc[1:].isin(s.index)).sum())}
    out['price_level'] = {'tx_first_close': float(near['close'].iloc[0]), 'tx_last_close': float(near['close'].iloc[-1]),
                          'tx_close_2022_01_03': float(near.set_index('date').loc['2022-01-03', 'close'])}
    out['timing'] = ('訊號＝交易日 d 的加權指數收盤（13:30）對含當日的 L 日均線。close 版在同日 TX 日盤收盤（13:45）成交，晚於訊號 15 分鐘；'
                     'open 版在次一交易日 TX 日盤開盤（08:45）成交。兩版都沒有用到成交時點之後的資訊。未使用夜盤。')
    wjson('data_check.json', out)
    print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1)[:5000])


# ---------------------------------------------------------------- prereg
PREREG = {
    'id': 'S119 台指期波段：加權指數均線趨勢濾網（TX 多／空手／反手）',
    'prior_knowledge(全期探索數字已看過)': [
        'research/tw_rule_edges/tx_futures_tests.py 與 output/tx_futures_tests.json（探索、無事前登記、全期 2016-10～2026-10 含驗證期都已看過）：TX 近月收盤站上均線才持有——MA20 年化 15.2%／波動 12.6%／MDD −18.2%／在場 65%；MA50 13.7%／13.6%／−27.8%；MA100 14.5%／14.8%／−28.4%；買進持有 22.4%／19.4%／−30.9%。',
        '該探索稿的口徑與本研究不同：它用 TX 近月收盤（13:45）自己算均線、並假設同一個收盤成交（訊號與成交同一價，嚴格說不可執行），來回成本 3 點、未計換月成本。',
        'S114 FINDINGS：加權 > 20MA 才抱隔夜（O3）驗證期 Sharpe 0.66 < 買進持有 1.08；並寫到「MA20 趨勢過濾全期 15.2%／−18.2%」。',
        'S117 FINDINGS：20MA 濾網在月初窗口訓練期讓每一格變差；驗證期 TX 買進持有年化 24.4%、Sharpe 1.08、MDD −31.0%（即本題驗證期基準的近似數字已知）。',
        'S112 FINDINGS：驗證期各種「在場四成」的擇時都因 2026 年大漲而年化大輸買進持有；2022 年逐年數字已知。',
        '以上偏誤的方向：只會讓「通過」更可疑；若不通過，不影響結論。',
    ],
    'periods': {'train': L.TRAIN, 'valid': L.VALID, 'long_history_descriptive': L.LONG,
                'note': '逐日報酬依日期切段。驗證期由 2016-10 起連續模擬後切出 2022-01-03 以後的日報酬（模擬是因果的，訓練階段程式只算到 2021-12-31）。資料到 2026-10-05。'},
    'signal': '交易日 d 的加權指數收盤（13:30）> 含當日的 L 日簡單均線 → 目標 +1；否則 LF 版 0、LS 版 −1。相等視為未站上。無緩衝帶、無停損、無其他濾網。',
    'grids(共 5 格)': {g: {'MA': ma, 'below': '空手' if b == 0 else '反手做空'} for g, (ma, b) in L.GRIDS.items()},
    'execution(兩種都報、都要過)': {
        'close': '訊號日 d 的 TX 日盤收盤（13:45）成交，部位自 d 收盤起算。',
        'open': '次一交易日 d+1 的 TX 日盤開盤（08:45）成交（等於只用前一日加權收盤的訊號）；d 收盤→d+1 開盤的隔夜仍是舊部位。'},
    'contract_and_roll': 'H(d)＝最後交易日嚴格晚於 d 的最近月份契約；結算日的前一交易日收盤換到次月（賣舊買新各一邊成本），不持有到期契約進入結算日，損益同一契約計算。open 版遇換月日隔天要變更部位時仍先換月再於開盤調整（多付成本，保守）。',
    'exposure': '名目＝淨值 × 1，每日重設、口數不取整；空手現金 0 利率；不模擬追繳（另報追繳風險）。',
    'costs': {'tax': '期交稅 0.002% 每邊', 'fee': '每口每邊 50 元（TX 0.25 點、MTX 1 點、TMF 5 點）', 'slippage': '主設定每邊 2 點；敏感度 1、3、5 點',
              'x2': '全部成本 × 2（策略與買進持有同時加倍）', 'roll': '換月兩邊'},
    'benchmark': 'TX 買進持有：同一套契約與換月規則、同成本口徑、名目 × 1。',
    'vol_matched_leverage': 'k＝min(1.5, 買進持有年化波動 ÷ 策略年化波動)。訓練期選格用訓練期波動算 k；驗證期判定用「訓練期算出、寫進 FROZEN 的 k」（各成交版本各一個），不用驗證期波動（另報事後 k 當描述）。槓桿版日報酬＝k ×（毛報酬 − 成本）。',
    'selection_rule': '訓練期主成本下，每格在 close、open 兩個版本各算三道門檻（T1 Sharpe ≥ 買進持有；T2 MDD 比買進持有淺 ≥ 5 個百分點；T3 同波動槓桿後年化 ≥ 買進持有）。在「兩個版本、三道門檻全過」的格子裡取兩版本 Sharpe 平均最高者凍結；若沒有格子全過，仍凍結兩版本 Sharpe 平均最高者並註記「訓練期未過門檻」。只凍結一格。長歷史描述不參與選格。',
    'validation_criteria': {
        'J1': '驗證期 Sharpe ≥ TX 買進持有 Sharpe（rf 0、×√245）',
        'J2': '驗證期 MDD 比買進持有淺至少 5 個百分點',
        'J3': '用凍結 k 放大後的驗證期年化 ≥ 買進持有年化（k 上限 1.5）',
        'J4': '全部成本 × 2 時，J1～J3 的判定與主成本相同',
        'PASS': 'close 版與 open 版都要 J1、J2、J3 成立且 J4（成本加倍不改判定）才算通過；任何一版不過即不通過。'},
    'validation_runs_once': 'results.json 存在就拒跑。',
    'must_report': ['與 SURGE（navs_official E0|W10_70）日報酬相關', 'SURGE 空頭段（2022 全年；2024-07-01～2025-04-30；以及 SURGE 驗證期最大回撤的峰谷區間）本策略、買進持有、SURGE 的報酬與回撤',
                    'SURGE 50%＋本策略 50%（每日再平衡近似）年化／Sharpe／MDD（描述）', '資金門檻：TX／小台 MTX／微台 TMF 的 1 口名目、保證金（假設 15%）、成本與績效',
                    '追繳風險：在場日的最差收盤對收盤、最差隔夜跳空、最差盤中逆向幅度；逆向幅度超過「只放 1 倍原始保證金」與「放 1.5 倍原始保證金」緩衝的天數（保證金 15%、維持 75% 為假設）',
                    '滑價 1／3／5 點敏感度', '對買進持有的迴歸 alpha／beta（看擇時是否只是降曝險）', '成對 20 日區塊 bootstrap 的 Sharpe 差（描述）', '未凍結格的驗證期數字（只列參考、不算數）'],
    'long_history': '加權價格指數（不含息）1999-01～2016-09：d 收盤訊號、d 收盤成交（指數收盤對收盤），不扣成本、不參與判定。報全期、逐年、以及兩段空頭（2000-01～2001-12 內最高收盤→其後最低收盤；2007-07～2008-12 內最高收盤→其後最低收盤，日期由資料決定）。',
}


def prereg():
    if (HERE / 'PREREG.json').exists():
        sys.exit('PREREG.json 已存在，拒絕覆寫')
    p = dict(PREREG)
    p['written'] = str(datetime.datetime.now().isoformat(timespec='seconds'))
    p['data_sha256'] = data_sha()
    p['code_sha256'] = code_sha()
    wjson('PREREG.json', p)
    print('PREREG written', L.sha(HERE / 'PREREG.json'))


# ---------------------------------------------------------------- helpers
def cut(s, per):
    return s.loc[per[0]:per[1]]


def bh_sim(mk, end=None, **kw):
    return L.simulate(mk, np.ones(len(mk.dates)), 'close', end=end, **kw)


def summarize(sim, per, bh=None):
    s = cut(sim, per)
    m = L.series_metrics(s['net'])
    yrs = len(s) / L.ANN
    m.update({'in_market_day': float((s['pos_day'] != 0).mean()), 'long_share': float((s['pos_day'] > 0).mean()), 'short_share': float((s['pos_day'] < 0).mean()),
              'sides_per_year': float(s['sides'].sum() / yrs), 'cost_pp_per_year': float(s['cost'].sum() / yrs * 100),
              'gross_CAGR': float((1 + s['gross']).prod() ** (1 / yrs) - 1)})
    if bh is not None:
        m['vs_bh'] = L.alpha_beta(s['net'], cut(bh, per)['net'])
    return m


def gates(m, mb, lev_cagr):
    return {'J1_sharpe_ge_bh': bool(m['sharpe'] >= mb['sharpe']), 'J2_mdd_shallower_5pp': bool(m['maxDD'] - mb['maxDD'] >= 0.05),
            'J3_levered_cagr_ge_bh': bool(lev_cagr >= mb['CAGR'])}


def eval_grid(mk, p, per, end=None, k_fixed=None, **kw):
    """回傳各成交版本的摘要、門檻、k。k_fixed＝{exec: k} 時用固定 k，否則用該期間波動算。"""
    bh = bh_sim(mk, end=end, **kw)
    mb = L.series_metrics(cut(bh, per)['net'])
    out = {}
    for e in L.EXECS:
        sim = L.simulate(mk, p, e, end=end, **kw)
        m = summarize(sim, per, bh)
        k = k_fixed[e] if k_fixed else min(L.LEV_CAP, mb['vol'] / m['vol'])
        lev = L.series_metrics(cut(sim, per)['net'] * k)
        m['lev_k'] = k
        m['levered'] = {x: lev[x] for x in ['CAGR', 'vol', 'sharpe', 'maxDD', 'worst_day', 'worst_day_date', 'yearly']}
        m['gates'] = gates(m, mb, lev['CAGR'])
        m['gates_all'] = bool(all(m['gates'].values()))
        out[e] = m
    return out, mb


def long_history():
    tw = L.load_taiex()
    c = tw['close']
    r = c.pct_change()
    lo, hi = L.LONG
    out = {'note': '加權價格指數（不含息；買進持有因此每年少約 3～4% 股息，策略在場時也少）、d 收盤訊號＋d 收盤成交、不扣成本；只描述、不參與判定。1999～2000 週六半日算交易日；2000-07 整月缺資料（缺口報酬記在缺口後第一天）。'}

    def seg(a, b):
        w = c.loc[a:b]; pk = w.idxmax(); tr = w.loc[pk:].idxmin()
        return pk, tr
    bears = {'2000_bear': seg('2000-01-01', '2001-12-31'), '2008_bear': seg('2007-07-01', '2008-12-31')}
    out['bear_windows'] = {k: {'peak': str(a.date()), 'trough': str(b.date()), 'index_return': float(c[b] / c[a] - 1)} for k, (a, b) in bears.items()}
    rb = r.loc[lo:hi].dropna()
    out['BH_index'] = L.series_metrics(rb)
    for g, (ma, below) in L.GRIDS.items():
        p = L.target_pos(c, ma, below)
        rs = (p.shift(1) * r).loc[lo:hi].dropna()
        m = L.series_metrics(rs)
        pp = p.shift(1).reindex(rs.index)
        m['in_market'] = float((pp != 0).mean()); m['long_share'] = float((pp > 0).mean())
        m['switches_per_year'] = float(p.loc[lo:hi].diff().abs().sum() / (len(rs) / L.ANN))
        m['vs_bh'] = L.alpha_beta(rs, rb)
        m['lev_k_expost'] = min(L.LEV_CAP, out['BH_index']['vol'] / m['vol'])
        m['levered_CAGR_expost'] = L.series_metrics(rs * m['lev_k_expost'], yearly=False)['CAGR']
        m['bears'] = {}
        for k, (a, b) in bears.items():
            x = rs.loc[a:b].iloc[1:]
            eq = (1 + x).cumprod()
            m['bears'][k] = {'strategy_return': float(eq.iloc[-1] - 1), 'strategy_maxDD_in_window': float((eq / eq.cummax() - 1).min()),
                             'in_market': float((pp.loc[x.index] != 0).mean())}
        eras = {}
        for lab, (y0, y1) in {'1999-2004': ('1999', '2004'), '2005-2010': ('2005', '2010'), '2011-2016/09': ('2011', '2016')}.items():
            a = L.series_metrics(rs.loc[y0:y1], yearly=False); b = L.series_metrics(rb.loc[y0:y1], yearly=False)
            eras[lab] = {'CAGR': a['CAGR'], 'sharpe': a['sharpe'], 'maxDD': a['maxDD'], 'bh_CAGR': b['CAGR'], 'bh_sharpe': b['sharpe'], 'bh_maxDD': b['maxDD']}
        m['eras'] = eras
        out[g] = m
    return out


# ---------------------------------------------------------------- train
def train():
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    near, allc, tw, mk = base()
    end = L.TRAIN[1]
    surge = L.surge_returns()
    res = {'stage': 'train', 'period': L.TRAIN, 'code_matches_prereg': code_sha() == pre['code_sha256'],
           'data_matches_prereg': data_sha() == pre['data_sha256'], 'grids': {}}
    for g in L.GRIDS:
        p = pos_array(tw, mk, g)
        o, mb = eval_grid(mk, p, L.TRAIN, end=end)
        o2, mb2 = eval_grid(mk, p, L.TRAIN, end=end, cost_mult=2.0)
        for e in L.EXECS:
            sim = L.simulate(mk, p, e, end=end)
            j = pd.concat([cut(sim, L.TRAIN)['net'].rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
            o[e]['corr_surge'] = float(j['x'].corr(j['s']))
            o[e]['legs'] = L.leg_stats(cut(sim, L.TRAIN))
            o[e]['cost_x2'] = {'CAGR': o2[e]['CAGR'], 'sharpe': o2[e]['sharpe'], 'gates_all': o2[e]['gates_all']}
            o[e]['slip_sens'] = {}
            for sl in (1.0, 3.0, 5.0):
                o3, mb3 = eval_grid(mk, p, L.TRAIN, end=end, slip=sl)
                o[e]['slip_sens'][f'slip{int(sl)}'] = {'CAGR': o3[e]['CAGR'], 'sharpe': o3[e]['sharpe'], 'bh_sharpe': mb3['sharpe']}
        o['mean_sharpe'] = float(np.mean([o[e]['sharpe'] for e in L.EXECS]))
        o['train_gate_both_exec'] = bool(all(o[e]['gates_all'] for e in L.EXECS))
        res['grids'][g] = o
        res['bh_tx'] = mb
    bh = bh_sim(mk, end=end)
    j = pd.concat([cut(bh, L.TRAIN)['net'].rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
    res['bh_tx']['corr_surge'] = float(j['x'].corr(j['s']))
    passing = [g for g, o in res['grids'].items() if o['train_gate_both_exec']]
    pool = passing if passing else list(res['grids'])
    pick = max(pool, key=lambda g: res['grids'][g]['mean_sharpe'])
    res['selection'] = {'passing': passing, 'frozen': pick, 'note': '' if passing else '沒有格子在兩個成交版本都過訓練門檻，依事前規則仍凍結兩版本 Sharpe 平均最高者'}
    res['long_history_taiex_1999_2016_descriptive'] = long_history()
    wjson('results_train.json', res)
    fz = {'frozen_grid': pick, 'definition': pre['grids(共 5 格)'][pick], 'train_gate_passed': pick in passing,
          'lev_k': {e: res['grids'][pick][e]['lev_k'] for e in L.EXECS},
          'train_summary': {e: {k: res['grids'][pick][e][k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD', 'in_market_day', 'gates']} for e in L.EXECS},
          'train_bh': {k: res['bh_tx'][k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD']},
          'frozen_at': str(datetime.datetime.now().isoformat(timespec='seconds')),
          'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'code_sha256': code_sha(), 'code_matches_prereg': res['code_matches_prereg']}
    wjson('FROZEN.json', fz)
    mb = res['bh_tx']
    print('BH', round(mb['CAGR'], 4), round(mb['vol'], 4), round(mb['sharpe'], 2), round(mb['maxDD'], 4))
    for g, o in res['grids'].items():
        for e in L.EXECS:
            m = o[e]
            print(g, e, 'CAGR', round(m['CAGR'], 4), 'vol', round(m['vol'], 4), 'SR', round(m['sharpe'], 2), 'MDD', round(m['maxDD'], 4), 'in', round(m['in_market_day'], 2),
                  'k', round(m['lev_k'], 2), 'levCAGR', round(m['levered']['CAGR'], 4), m['gates'], 'x2', m['cost_x2']['gates_all'])
    print('FROZEN', pick, 'passing', passing)


# ---------------------------------------------------------------- validate
def window_perf(series, a, b):
    out = {}
    for k, r in series.items():
        x = r.loc[a:b]
        eq = (1 + x).cumprod()
        out[k] = {'return': float(eq.iloc[-1] - 1), 'maxDD_in_window': float((eq / eq.cummax() - 1).min())}
    return out


def margin_risk(mk, sim, per, k):
    s = cut(sim, per)
    idx = [mk.dates.get_loc(d) for d in s.index]
    pc, o, hi, lo = mk.pc[idx], mk.o[idx], mk.hi[idx], mk.lo[idx]
    pon, pday = s['pos_on'].values, s['pos_day'].values
    gap = pon * (o / pc - 1)                                   # 隔夜跳空（對隔夜部位）
    adv_long = np.where(pday > 0, lo / o - 1, 0.0); adv_short = np.where(pday < 0, -(hi / o - 1), 0.0)
    intr = adv_long + adv_short                                 # 開盤後的最大逆向（對日內部位，以開盤為基準）
    # 以「前一日收盤結算後補足到 f×原始保證金」為基準，單日最大逆向（部位未變時＝前收→盤中最差；部位在開盤才建立時＝開盤→盤中最差）
    same = (pon == pday) & (pday != 0)
    exc = np.where(same, np.where(pday > 0, lo / pc - 1, -(hi / pc - 1)), np.where(pday != 0, intr, np.where(pon != 0, gap, 0.0)))
    exc = np.minimum(exc, 0.0)
    im, mm = L.MARGIN_IM, L.MARGIN_IM * L.MARGIN_MM
    wi = int(np.argmin(exc)); gi = int(np.argmin(gap))
    return {'assumption': f'原始保證金＝名目 {im:.0%}、維持保證金＝原始 × {L.MARGIN_MM}（假設；本機無期交所保證金表）。逆向幅度以名目為分母。',
            'worst_close_to_close_1x': float(s['gross'].min()), 'worst_close_to_close_date': str(s['gross'].idxmin().date()),
            'worst_overnight_gap_1x': float(gap.min()), 'worst_overnight_gap_date': str(s.index[gi].date()),
            'worst_adverse_excursion_1x': float(exc.min()), 'worst_adverse_excursion_date': str(s.index[wi].date()),
            'days_excursion_gt_3.75pct(只放 1 倍原始保證金就會低於維持)': int((exc < -(im - mm)).sum()),
            'days_excursion_gt_11.25pct(放 1.5 倍原始保證金仍低於維持)': int((exc < -(1.5 * im - mm)).sum()),
            'lev_k': k, 'worst_day_equity_loss_at_k': float(s['gross'].min() * k), 'worst_excursion_equity_loss_at_k': float(exc.min() * k),
            'fully_funded_note': f'若整個帳戶淨值都放在期貨戶（名目＝淨值 × {k:.2f}），所需原始保證金只占淨值 {k * im:.1%}；要跌破維持保證金，需單日逆向超過 {(1 - k * mm) / k:.0%}，樣本內不會發生。追繳風險只出現在「期貨戶只放保證金、其餘資金放別處」的做法。'}


def validate():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在，驗證只跑一次，拒跑')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    fz = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
    g = fz['frozen_grid']; kf = fz['lev_k']
    near, allc, tw, mk = base()
    surge = L.surge_returns()
    p = pos_array(tw, mk, g)
    o, mb = eval_grid(mk, p, L.VALID, k_fixed=kf)
    o2, mb2 = eval_grid(mk, p, L.VALID, k_fixed=kf, cost_mult=2.0)
    bh = bh_sim(mk); rb = cut(bh, L.VALID)['net']
    sims = {e: L.simulate(mk, p, e) for e in L.EXECS}
    crit = {}
    for e in L.EXECS:
        j = dict(o[e]['gates'])
        j2 = o2[e]['gates']
        j['J4_cost_x2_same_verdict'] = bool(all(j[k] == j2[k] for k in j2))
        crit[e] = {'values': {'sharpe': o[e]['sharpe'], 'bh_sharpe': mb['sharpe'], 'maxDD': o[e]['maxDD'], 'bh_maxDD': mb['maxDD'],
                              'mdd_gap_pp': (o[e]['maxDD'] - mb['maxDD']) * 100, 'lev_k_frozen': kf[e], 'levered_CAGR': o[e]['levered']['CAGR'], 'bh_CAGR': mb['CAGR']},
                   'gates': j, 'cost_x2_gates': j2,
                   'cost_x2_values': {'sharpe': o2[e]['sharpe'], 'bh_sharpe': mb2['sharpe'], 'maxDD': o2[e]['maxDD'], 'bh_maxDD': mb2['maxDD'], 'levered_CAGR': o2[e]['levered']['CAGR'], 'bh_CAGR': mb2['CAGR']},
                   'pass': bool(j['J1_sharpe_ge_bh'] and j['J2_mdd_shallower_5pp'] and j['J3_levered_cagr_ge_bh'] and j['J4_cost_x2_same_verdict'])}
    res = {'stage': 'validate', 'frozen_grid': g, 'period': L.VALID, 'data_end': str(near['date'].max().date()),
           'code_matches_prereg': code_sha() == pre['code_sha256'], 'data_matches_prereg': data_sha() == pre['data_sha256'],
           'frozen_sha256': L.sha(HERE / 'FROZEN.json'), 'bh_tx': mb, 'frozen_result': o, 'criteria': crit,
           'PASS': bool(all(c['pass'] for c in crit.values()))}
    js = pd.concat([rb.rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
    res['bh_tx']['corr_surge'] = float(js['x'].corr(js['s']))
    for e in L.EXECS:
        s = cut(sims[e], L.VALID)
        r = s['net']
        fr = res['frozen_result'][e]
        j = pd.concat([r.rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
        inm = (s['pos_day'] != 0).reindex(j.index)
        fr['corr_surge'] = {'all_days': float(j['x'].corr(j['s'])), 'in_market_days_only': float(j.loc[inm, 'x'].corr(j.loc[inm, 's'])), 'n': int(len(j))}
        fr['legs'] = L.leg_stats(s)
        fr['expost_k'] = min(L.LEV_CAP, mb['vol'] / fr['vol'])
        fr['expost_k_levered_CAGR'] = L.series_metrics(r * fr['expost_k'], yearly=False)['CAGR']
        fr['boot_sharpe_diff_vs_bh'] = L.boot_sharpe_diff(r, rb)
        fr['margin_risk'] = margin_risk(mk, sims[e], L.VALID, kf[e])
        ss = {}
        for sl in (1.0, 3.0, 5.0):
            o3, mb3 = eval_grid(mk, p, L.VALID, k_fixed=kf, slip=sl)
            ss[f'slip{int(sl)}'] = {'CAGR': o3[e]['CAGR'], 'sharpe': o3[e]['sharpe'], 'maxDD': o3[e]['maxDD'], 'levered_CAGR': o3[e]['levered']['CAGR'],
                                    'bh_CAGR': mb3['CAGR'], 'bh_sharpe': mb3['sharpe'], 'bh_maxDD': mb3['maxDD'], 'gates': o3[e]['gates']}
        ss['all_cost_x2'] = {'CAGR': o2[e]['CAGR'], 'sharpe': o2[e]['sharpe'], 'maxDD': o2[e]['maxDD'], 'levered_CAGR': o2[e]['levered']['CAGR'],
                             'bh_CAGR': mb2['CAGR'], 'bh_sharpe': mb2['sharpe'], 'bh_maxDD': mb2['maxDD'], 'gates': o2[e]['gates']}
        fr['sensitivity'] = ss
    # SURGE 空頭段與組合
    ser = {'SURGE': surge, 'TX_BH': rb, 'strategy_close': cut(sims['close'], L.VALID)['net'], 'strategy_open': cut(sims['open'], L.VALID)['net'],
           'strategy_close_levered_k': cut(sims['close'], L.VALID)['net'] * kf['close']}
    J = pd.concat([v.rename(k) for k, v in ser.items()], axis=1, join='inner').dropna()
    ser = {k: J[k] for k in J}
    eqs = (1 + J['SURGE']).cumprod(); dd = eqs / eqs.cummax() - 1; tr = dd.idxmin(); pk = eqs.loc[:tr].idxmax()
    wins = {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30'),
            f'SURGE_maxDD_window_{pk.date()}_{tr.date()}': (str((pk + pd.Timedelta(days=1)).date()), str(tr.date()))}
    eq22 = (1 + J['SURGE'].loc['2022']).cumprod(); dd22 = eq22 / eq22.cummax() - 1; tr22 = dd22.idxmin(); pk22 = eq22.loc[:tr22].idxmax()
    wins[f'SURGE_2022_peak_trough_{pk22.date()}_{tr22.date()}'] = (str((pk22 + pd.Timedelta(days=1)).date()), str(tr22.date()))
    res['surge_bear_windows'] = {k: window_perf(ser, a, b) for k, (a, b) in wins.items()}
    combo = {}
    for lab, r in {'SURGE_alone': J['SURGE'], 'SURGE50_strategy_close50': 0.5 * J['SURGE'] + 0.5 * J['strategy_close'],
                   'SURGE50_strategy_open50': 0.5 * J['SURGE'] + 0.5 * J['strategy_open'],
                   'SURGE50_strategy_close_levered50': 0.5 * J['SURGE'] + 0.5 * J['strategy_close_levered_k'],
                   'SURGE50_TXBH50(對照)': 0.5 * J['SURGE'] + 0.5 * J['TX_BH'], 'strategy_close_alone': J['strategy_close'], 'TX_BH_alone': J['TX_BH']}.items():
        combo[lab] = L.series_metrics(r)
    combo['note'] = '每日再平衡近似、不計再平衡成本；共同交易日。只描述、不參與判定。'
    res['surge_combo_valid'] = combo
    res['corr_matrix_valid'] = J.corr().to_dict()
    # 小台／微台
    px_last = float(near['close'].iloc[-1]); px_22 = float(near.set_index('date').loc['2022-01-03', 'close'])
    mm = {}
    for name, mult in L.MULT.items():
        oo, mbb = eval_grid(mk, p, L.VALID, k_fixed=kf, mult=mult)
        mm[name] = {'mult_per_pt': mult, 'one_lot_notional_2026_10_05': px_last * mult, 'one_lot_notional_2022_01_03': px_22 * mult,
                    'margin_assumed_15pct_2026_10': px_last * mult * L.MARGIN_IM,
                    'side_cost_pts_at_2026_10': L.side_pts(px_last, L.PRIMARY_SLIP, mult), 'side_cost_bps_at_2026_10': L.side_pts(px_last, L.PRIMARY_SLIP, mult) / px_last * 1e4,
                    **{f'{e}_{k}': oo[e][k] for e in L.EXECS for k in ['CAGR', 'sharpe', 'maxDD', 'cost_pp_per_year']}, 'bh_CAGR': mbb['CAGR'], 'bh_sharpe': mbb['sharpe']}
    mm['note'] = 'MTX、TMF 價格用 TX 近似（本機無其行情）；TMF 2024-07 才上市，之前為假想；保證金 15% 為假設。名目＝淨值 × 1 時，1 口名目＝最低資金。'
    res['mini_micro'] = mm
    # 未凍結格：只列參考
    other = {}
    for g2 in L.GRIDS:
        if g2 == g:
            continue
        p2 = pos_array(tw, mk, g2)
        oo, _ = eval_grid(mk, p2, L.VALID)
        other[g2] = {e: {'CAGR': oo[e]['CAGR'], 'vol': oo[e]['vol'], 'sharpe': oo[e]['sharpe'], 'maxDD': oo[e]['maxDD'], 'in_market_day': oo[e]['in_market_day'],
                         'expost_k': oo[e]['lev_k'], 'expost_levered_CAGR': oo[e]['levered']['CAGR'], 'gates_expost_k': oo[e]['gates'], 'yearly': oo[e]['yearly']} for e in L.EXECS}
    res['other_grids_reference_only'] = other
    # 全期描述
    full = ('2016-10-01', '2026-10-31')
    of, mbf = eval_grid(mk, p, full)
    res['full_period_descriptive'] = {'bh': {k: mbf[k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD']},
                                      **{e: {k: of[e][k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD', 'in_market_day']} for e in L.EXECS}}
    wjson('results.json', res)
    print(json.dumps(L.rnd({k: res[k] for k in ['frozen_grid', 'criteria', 'PASS']}), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'check': check, 'prereg': prereg, 'train': train, 'validate': validate}[sys.argv[1]]()
