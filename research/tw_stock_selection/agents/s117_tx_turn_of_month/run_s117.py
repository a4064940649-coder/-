#!/usr/bin/env python3
"""S117 台指期月底月初效應：資料檢查 → 事前登記 → 訓練選格＋長歷史描述 → 凍結 → 驗證（只跑一次）。
用法：python3 -I -B run_s117.py check | prereg | train | validate
"""
import json, sys, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s117lib as L

CODE_FILES = ['s117lib.py', 'run_s117.py']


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
    ab = L.taiex_above20(tw)
    return near, allc, tw, ab


# ---------------------------------------------------------------- check
def check():
    near, allc, tw, ab = base()
    out = {'data_sha256': data_sha()}
    out['tx'] = {'rows': int(len(near)), 'start': str(near['date'].min().date()), 'end': str(near['date'].max().date()),
                 'contracts': int(near['contract'].nunique())}
    # 窗口完整性（只檢查資料，不算報酬）
    px = allc.set_index(['contract', 'date']).sort_index()
    exp = L.expiry_map(allc)
    near_c = near.set_index('date')['contract']
    chk = {}
    for g, (a, b, f) in L.GRIDS.items():
        if f:
            continue
        ws = L.windows(near['date'], a, b)
        bad, min_gap, notnear = [], 99, []
        for w in ws:
            c = L.pick_contract(allc, w['entry'], w['exit'])
            if c != near_c[w['entry']]:
                notnear.append(f"{w['month']}：進場日近月 {near_c[w['entry']]} 結算日 {exp[near_c[w['entry']]].date()} 在窗口內，改用 {c}")
            sub = px.loc[c].reindex([w['entry']] + w['held'])
            if sub['close'].isna().any() or sub['open'].iloc[1:].isna().any():
                bad.append(w['month'])
            if exp[c] < pd.Timestamp('2099-01-01'):
                min_gap = min(min_gap, int(np.busday_count(w['exit'].date(), exp[c].date())))
        chk[f'({a},{b})'] = {'windows': len(ws), 'first': ws[0]['month'], 'last': ws[-1]['month'], 'missing_price': bad,
                             'not_prices_csv_near': notnear, 'min_weekdays_exit_to_settlement': min_gap}
    out['tx_windows'] = chk
    # 交易日曆：TX 與加權的日期是否一致（重疊期）
    twr = pd.read_csv(L.TAIEX, parse_dates=['date'])
    lo, hi = near['date'].min(), near['date'].max()
    ov = twr[(twr['date'] >= lo) & (twr['date'] <= hi)]
    out['calendar_tx_vs_taiex'] = {'tx_not_in_taiex': sorted(str(d.date()) for d in set(near['date']) - set(ov['date'])),
                                   'taiex_not_in_tx(已剔除)': sorted(str(d.date()) for d in set(ov['date']) - set(near['date']))}
    # 加權長歷史資料缺口
    d = twr['date'].sort_values()
    gaps = d[d.diff().dt.days > 10]
    out['taiex_long'] = {'start': str(d.min().date()), 'end': str(d.max().date()), 'rows': int(len(d)),
                         'gaps_gt_10d': [str(x.date()) + f'(前一日 {str(d[d < x].max().date())})' for x in gaps],
                         'weekend_rows_by_year': {str(k): int(v) for k, v in d[d.dt.weekday >= 5].groupby(d.dt.year).size().items()},
                         'months_with_zero_rows_1999_2016': [str(m) for m in pd.period_range('1999-01', '2016-09', freq='M') if m not in set(d.dt.to_period('M'))],
                         'note': '1999～2000 有週六半日交易，視為交易日；2000-07 整月缺資料，2000-06 與 2000-07 的窗口因 M+1 月缺失而略過。'}
    lw = L.windows(L.load_taiex().loc[L.LONG[0]:L.LONG[1]].index, 1, 3)
    out['taiex_long_windows_(1,3)'] = {'n': len(lw), 'first': lw[0]['month'], 'last': lw[-1]['month']}
    out['taiex_above20_missing_on_tx_days'] = int(ab.reindex(near['date']).isna().sum())
    s = L.surge_returns()
    out['surge'] = {'file': str(L.NAV), 'col': L.SURGE_COL, 'start': str(s.index.min().date()), 'end': str(s.index.max().date()),
                    'tx_days_missing_in_surge(2016-10～2026-10)': int((~near['date'].isin(s.index)).sum())}
    out['price_level'] = {'tx_first_close': float(near['close'].iloc[0]), 'tx_last_close': float(near['close'].iloc[-1]),
                          'tx_close_2022_01_03': float(near.set_index('date').loc['2022-01-03', 'close'])}
    out['timing'] = ('進出場都在 TX 日盤收盤（13:45）。進出場日只由交易所事前公告的交易日曆決定；濾網用加權指數當天 13:30 收盤與其 20 日均線，'
                     '早於期貨收盤 15 分鐘，可執行。沒有用到當天收盤後的資訊。風險：颱風臨時休市會改變「月底倒數第 k 日」，本研究用實際交易日曆，未模擬此情形。')
    wjson('data_check.json', out)
    print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1)[:4000])


# ---------------------------------------------------------------- prereg
PREREG = {
    'id': 'S117 台指期月底月初效應（TX 期貨版）',
    'prior_knowledge': [
        'idea01_candidates 初篩看過 TX (1,3) 窗口 2016-10～2021 的結果（64 筆、每筆淨 +0.46%、t 2.07，成本 0.04% 來回），即訓練期 G1 的近似數字。',
        'tw_rule_edges/TAIEX_index_tests.json：加權 1999～2026 全期月初 t 3.41（含驗證期）。',
        'w12_turn_of_month_0050/FINDINGS：加權指數 (1,3) 窗口在 2019-05～2026 的窗口內外日均差只有 +0.035%（t 0.14），亦即驗證期在指數層面的效應已部分被看過且偏弱；此偏誤只會讓本研究「通過」更可疑，不會讓「不通過」變成誤判。',
        'S114（隔夜）、S112（外資部位）FINDINGS：成本口徑、換月、收盤成交假設、探索稿前視問題。',
    ],
    'periods': {'train': L.TRAIN, 'valid': L.VALID, 'long_history_descriptive': L.LONG,
                'assignment': '訓練＝出場日 ≤ 2021-12-31 的交易；驗證＝進場日 ≥ 2022-01-01 且出場日在資料內（資料到 2026-10-05）。跨年那一筆（2021-12 月底→2022-01）兩邊都不用，另列。'},
    'window_definition': '窗口 (a,b)：月 M 倒數第 (a+1) 個交易日 TX 日盤收盤買進，次月第 b 個交易日日盤收盤賣出。持有月 M 最後 a 日＋次月前 b 日。交易日＝實際資料日曆（TX 期間用 TX 日期）。',
    'contract_and_settlement': '用「進場日有交易、且結算日嚴格晚於出場日」的最近月份契約（一般＝進場日近月＝次月到期契約），整筆用同一契約收盤價計價，窗口內不換月、不持有到結算。春節使結算日順延到月底（2023-01、2026-02）時近月會在窗口內到期，改用次一月份（data_check 列出）。',
    'grids': {g: {'a': a, 'b': b, 'taiex_20ma_filter': f} for g, (a, b, f) in L.GRIDS.items()},
    'filter': '加權指數進場日收盤 > 含當日的 20 日均線才進場（加權 13:30 收盤，早於 TX 13:45），否則該月不做。',
    'exposure': '1 倍名目（名目＝帳戶淨值），口數不取整；窗口外空手、現金 0 利率。',
    'costs': {'tax': '期交稅 0.002% 每邊（按成交價）', 'fee': '每口每邊 50 元（TX 0.25 點、MTX 1 點、TMF 5 點）', 'slippage': '主設定每邊 2 點；敏感度 1、3 點',
              'other_sensitivity': ['手續費×2', '全部成本×2'], 'per_trade': '每筆一趟來回'},
    'benchmark': 'TX 近月買進持有：同契約收盤→收盤，結算日收盤換月扣兩邊成本（2 點滑價），1 倍名目。',
    'metrics': '逐筆淨報酬平均、t（逐筆，每月最多 1 筆，彼此不重疊）、勝率、拿掉最賺 5 筆後平均、最差單筆、逐年；逐日序列（窗口外 0）的年化、波動、Sharpe（rf 0、×√245）、MDD；與 SURGE（navs_official E0|W10_70）日報酬相關；隔夜／日內拆解（與 S114 重疊程度）。',
    'selection_rule': '訓練期主成本下，先篩「逐筆淨平均 > 0 且 t ≥ 2」的格子，在其中取逐筆淨 t 最高者凍結；若沒有格子過門檻，仍凍結 t 最高者並註記「訓練期未過門檻」。只凍結一格。長歷史描述不參與選格。',
    'validation_criteria(四項全成立才算通過)': {
        'C1': '驗證期主成本逐筆淨平均 > 0 且 t ≥ 2',
        'C2': '驗證期逐日序列 Sharpe > TX 買進持有 Sharpe（同期間、同成本口徑）',
        'C3': '拿掉淨報酬最高的 5 筆後，平均仍 > 0',
        'C4': '全部成本×2 時逐筆淨平均仍 > 0'},
    'validation_runs_once': 'results.json 存在就拒跑。',
    'long_history': '加權指數 1999-01～2016-09，六格同窗口（含 20MA 濾網），收盤→收盤、不扣成本，只描述效應穩定度（分段、逐年、窗口內外日均）。不參與判定。',
    'mini_micro': '凍結格驗證期另用 MTX（50 元/點）、TMF（10 元/點）計算成本，價格用 TX 近似；報 1 口名目＝最低資金門檻、成本占毛報酬比。',
    'surge_combo': '只描述不判定：SURGE 單獨；50/50 每日再平衡；SURGE 85%＋期貨保證金帳戶 15%（窗口內 TX 名目＝總資產 1 倍）。',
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
SENS = {'slip1': dict(slip=1.0), 'slip3': dict(slip=3.0), 'fee_x2': dict(fee_mult=2.0), 'all_cost_x2': dict(cost_mult=2.0)}


def in_period(t, per, kind):
    e = pd.to_datetime(t['entry']); x = pd.to_datetime(t['exit'])
    return t[(e >= pd.Timestamp(per[0])) & (x <= pd.Timestamp(per[1]))]


def grid_eval(near, allc, ab, g, per, kind, mult=200, surge=None, bh=None):
    a, b, f = L.GRIDS[g]
    t, dd = L.tx_trades(near, allc, ab, a, b, f, mult=mult)
    t = in_period(t, per, kind)
    okt = t[t['ok']]
    keep = set()
    for _, r in okt.iterrows():
        keep.update(pd.date_range(r['entry'], r['exit'])[1:])
    dd = dd[dd.index.isin(keep)]
    lo = max(pd.Timestamp(per[0]), near['date'].min()); hi = min(pd.Timestamp(per[1]), near['date'].max())
    s, inm = L.daily_series(dd, near['date'], lo, hi)
    out = {'window': f'({a},{b})', 'filter20': f, 'bad_trades': t.loc[~t['ok'], 'month'].tolist() if 'ok' in t else [],
           'trades_net': L.trade_stats(okt, 'net'), 'trades_gross': {k: v for k, v in L.trade_stats(okt, 'gross').items() if k != 'by_entry_year'},
           'daily': L.series_metrics(s), 'in_market': float(inm.mean()),
           'cost_share_of_gross': float(okt['cost'].sum() / okt['gross'].sum()) if okt['gross'].sum() > 0 else None,
           'avg_cost_bps': float(okt['cost'].mean() * 1e4),
           'overnight_vs_intraday': {'overnight_mean_pct': float(okt['overnight'].mean() * 100), 'intraday_mean_pct': float(okt['intraday'].mean() * 100),
                                     't_overnight': L.tstat(okt['overnight']), 't_intraday': L.tstat(okt['intraday'])}}
    sens = {}
    for k, kw in SENS.items():
        t2, _ = L.tx_trades(near, allc, ab, a, b, f, mult=mult, **kw)
        t2 = in_period(t2, per, kind); t2 = t2[t2['ok']]
        sens[k] = {'mean_pct': float(t2['net'].mean() * 100), 't': L.tstat(t2['net'])}
    out['sensitivity'] = sens
    if surge is not None:
        j = pd.concat([s.rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
        im = inm.reindex(j.index).fillna(False).astype(bool)
        out['corr_surge'] = {'same_day_all': float(j['x'].corr(j['s'])), 'same_day_in_window_only': float(j.loc[im, 'x'].corr(j.loc[im, 's'])), 'n': int(len(j))}
    if bh is not None:
        out['sharpe_minus_bh'] = out['daily']['sharpe'] - bh['sharpe']
    return out, okt, s, inm


def bh_eval(near, allc, per, surge=None):
    r, rolls = L.bh_daily(near, allc)
    r = r.loc[per[0]:per[1]]
    m = L.series_metrics(r)
    if surge is not None:
        j = pd.concat([r.rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
        m['corr_surge'] = float(j['x'].corr(j['s']))
    return m, r


def position_decomp(near, allc, per):
    """月底／月初各位置的日均報酬（TX 近月同契約，毛），描述用。"""
    r, _ = L.bh_daily(near, allc, slip=0.0)
    r = r.loc[per[0]:per[1]]
    idx = r.index
    per_m = idx.to_period('M')
    pos_s = pd.Series(idx, index=idx).groupby(per_m).cumcount() + 1
    pos_e = -(pd.Series(idx, index=idx).groupby(per_m).cumcount(ascending=False))
    out = {}
    for k in [-3, -2, -1, 0]:
        out[f'月底倒數第{-k + 1}日'] = r[pos_e.values == k]
    for k in [1, 2, 3, 4, 5]:
        out[f'月初第{k}日'] = r[pos_s.values == k]
    res = {k: {'mean_bps': float(v.mean() * 1e4), 't': L.tstat(v), 'n': int(len(v))} for k, v in out.items()}
    res['所有日'] = {'mean_bps': float(r.mean() * 1e4), 'n': int(len(r))}
    return res


def long_history():
    tw = L.load_taiex()
    tw = tw.loc[:'2026-10-05']
    tw = tw[tw.index != pd.Timestamp('2026-09-20')]
    ab = L.taiex_above20(tw)
    twl = tw.loc[L.LONG[0]:L.LONG[1]]
    c = twl['close']; dr = c.pct_change().dropna()
    out = {'note': '加權價格指數（不含息）、收盤→收盤、不扣成本；只描述，不參與判定。1999～2000 週六半日交易算交易日；2000-07 缺資料。'}
    for g, (a, b, f) in L.GRIDS.items():
        t = L.index_trades(twl, ab, a, b, f)
        t = t[pd.to_datetime(t['exit']) <= pd.Timestamp(L.LONG[1])]
        held = set(d for h in t['held'] for d in h)
        inw = dr[dr.index.isin(held)]; outw = dr[~dr.index.isin(held)]
        st = L.trade_stats(t.assign(ok=True), 'gross')
        e = pd.to_datetime(t['entry']).dt.year
        eras = {}
        for lab, (y0, y1) in {'1999-2004': (1999, 2004), '2005-2010': (2005, 2010), '2011-2016/09': (2011, 2016)}.items():
            v = t.loc[(e >= y0) & (e <= y1), 'gross']
            eras[lab] = {'n': int(len(v)), 'mean_pct': float(v.mean() * 100), 't': L.tstat(v), 'win': float((v > 0).mean())}
        yrs = st.pop('by_entry_year')
        out[g] = {'window': f'({a},{b})', 'filter20': f, 'trades_gross': st, 'eras': eras,
                  'years_positive': f"{sum(1 for v in yrs.values() if v['mean_pct'] > 0)}/{len(yrs)}",
                  'yearly_mean_pct': {k: v['mean_pct'] for k, v in yrs.items()},
                  'daily_in_window_bps': float(inw.mean() * 1e4), 'daily_other_bps': float(outw.mean() * 1e4),
                  'welch_t_in_vs_out': float((inw.mean() - outw.mean()) / np.sqrt(inw.var() / len(inw) + outw.var() / len(outw)))}
        # 同曝險對照：每筆窗口報酬 − 窗口日數 × 全期日均
        v = t['gross'] - t['held'].apply(len) * dr.mean()
        out[g]['excess_vs_avg_day'] = {'mean_pct': float(v.mean() * 100), 't': L.tstat(v)}
    return out


def same_window_taiex(per, g):
    """（驗證後才算，描述）同窗口加權指數報酬，對照期貨與指數差異。"""
    near, allc, tw, ab = base()
    a, b, f = L.GRIDS[g]
    t = L.index_trades(tw, ab, a, b, f)
    t = t[(pd.to_datetime(t['entry']) >= pd.Timestamp(per[0])) & (pd.to_datetime(t['exit']) <= pd.Timestamp(per[1]))]
    st = L.trade_stats(t.assign(ok=True), 'gross'); st.pop('by_entry_year')
    return st


# ---------------------------------------------------------------- train
def train():
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    near, allc, tw, ab = base()
    surge = L.surge_returns()
    bh, _ = bh_eval(near, allc, L.TRAIN, surge)
    res = {'stage': 'train', 'period': L.TRAIN, 'code_matches_prereg': code_sha() == pre['code_sha256'],
           'data_matches_prereg': data_sha() == pre['data_sha256'], 'bh_tx': bh, 'grids': {}}
    for g in L.GRIDS:
        o, _, _, _ = grid_eval(near, allc, ab, g, L.TRAIN, 'train', surge=surge, bh=bh)
        tn = o['trades_net']
        o['train_gate(net>0 且 t≥2)'] = bool(tn['mean_pct'] > 0 and tn['t'] >= 2)
        res['grids'][g] = o
    res['position_decomposition_tx_train_gross'] = position_decomp(near, allc, L.TRAIN)
    passing = [g for g, o in res['grids'].items() if o['train_gate(net>0 且 t≥2)']]
    pool = passing if passing else list(res['grids'])
    pick = max(pool, key=lambda g: res['grids'][g]['trades_net']['t'])
    res['selection'] = {'passing': passing, 'frozen': pick, 'note': '' if passing else '沒有格子過訓練門檻，依事前規則仍凍結 t 最高者'}
    res['long_history_taiex_1999_2016_descriptive'] = long_history()
    wjson('results_train.json', res)
    fz = {'frozen_grid': pick, 'definition': pre['grids'][pick], 'train_summary': {k: res['grids'][pick][k] for k in ['trades_net', 'daily', 'in_market']},
          'train_gate_passed': pick in passing, 'frozen_at': str(datetime.datetime.now().isoformat(timespec='seconds')),
          'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'code_sha256': code_sha(), 'code_matches_prereg': res['code_matches_prereg']}
    wjson('FROZEN.json', fz)
    for g, o in res['grids'].items():
        tn = o['trades_net']
        print(g, o['window'], o['filter20'], 'n', tn['n'], 'net%', round(tn['mean_pct'], 3), 't', round(tn['t'], 2), 'sharpe', round(o['daily']['sharpe'], 2), 'gate', o['train_gate(net>0 且 t≥2)'])
    print('BH sharpe', round(bh['sharpe'], 2), 'FROZEN', pick)


# ---------------------------------------------------------------- validate
def combo(r_s, r_t, r_bh):
    j = pd.concat([r_s.rename('s'), r_t.rename('t'), r_bh.rename('bh')], axis=1, join='inner').dropna()
    out = {}
    for lab, r in {'SURGE_alone': j['s'], 'SURGE50_TOM50_daily_rebal': 0.5 * j['s'] + 0.5 * j['t'],
                   'SURGE85_plus_TOM_overlay_1x(15%保證金帳戶)': 0.85 * j['s'] + 1.0 * j['t'],
                   'SURGE50_TXBH50_daily_rebal(對照)': 0.5 * j['s'] + 0.5 * j['bh'], 'TOM_alone': j['t']}.items():
        m = L.series_metrics(r); m['worst_day'] = float(r.min()); m['worst_day_date'] = str(r.idxmin().date())
        out[lab] = m
    out['note'] = '每日再平衡近似、不計再平衡成本；overlay 版窗口內期貨名目＝總資產 1 倍、保證金放 15%（假設），保證金現金 0 利率、未模擬追繳。'
    return out


def validate():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在，驗證只跑一次，拒跑')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    fz = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
    g = fz['frozen_grid']
    near, allc, tw, ab = base()
    surge = L.surge_returns()
    bh, r_bh = bh_eval(near, allc, L.VALID, surge)
    o, okt, s, inm = grid_eval(near, allc, ab, g, L.VALID, 'valid', surge=surge, bh=bh)
    tn = o['trades_net']
    crit = {'C1': {'value': [tn['mean_pct'], tn['t']], 'pass': bool(tn['mean_pct'] > 0 and tn['t'] >= 2)},
            'C2': {'value': [o['daily']['sharpe'], bh['sharpe']], 'pass': bool(o['daily']['sharpe'] > bh['sharpe'])},
            'C3': {'value': tn['mean_ex_top5_pct'], 'pass': bool(tn['mean_ex_top5_pct'] is not None and tn['mean_ex_top5_pct'] > 0)},
            'C4': {'value': o['sensitivity']['all_cost_x2']['mean_pct'], 'pass': bool(o['sensitivity']['all_cost_x2']['mean_pct'] > 0)}}
    res = {'stage': 'validate', 'frozen_grid': g, 'period': L.VALID, 'data_end': str(near['date'].max().date()),
           'code_matches_prereg': code_sha() == pre['code_sha256'], 'data_matches_prereg': data_sha() == pre['data_sha256'],
           'frozen_sha256': L.sha(HERE / 'FROZEN.json'),
           'frozen_result': o, 'bh_tx': bh, 'criteria': crit, 'PASS': all(c['pass'] for c in crit.values())}
    res['trades'] = [{'month': r['month'], 'entry': str(pd.Timestamp(r['entry']).date()), 'exit': str(pd.Timestamp(r['exit']).date()), 'contract': r['contract'],
                      'p_entry': r['p_entry'], 'p_exit': r['p_exit'], 'gross_pct': round(r['gross'] * 100, 3), 'net_pct': round(r['net'] * 100, 3)} for _, r in okt.iterrows()]
    # 跨年那一筆（兩邊都不用）
    a, b, f = L.GRIDS[g]
    tall, _ = L.tx_trades(near, allc, ab, a, b, f)
    bd = tall[(tall['month'] == '2021-12')]
    res['boundary_trade_2021_12_excluded'] = bd[['month', 'net']].to_dict('records') if len(bd) else []
    # 小台／微台
    px_last = float(near['close'].iloc[-1]); px_22 = float(near.set_index('date').loc['2022-01-03', 'close'])
    mm = {}
    for name, mult in L.MULT.items():
        oo, ok2, _, _ = grid_eval(near, allc, ab, g, L.VALID, 'valid', mult=mult)
        mm[name] = {'mult_per_pt': mult, 'one_lot_notional_2026_10_05': px_last * mult, 'one_lot_notional_2022_01_03': px_22 * mult,
                    'margin_assumed_15pct_2026_10': px_last * mult * 0.15,
                    'round_trip_cost_pts_at_2026_10': 2 * L.side_pts(px_last, L.PRIMARY_SLIP, mult), 'round_trip_cost_bps_at_2026_10': 2 * L.side_pts(px_last, L.PRIMARY_SLIP, mult) / px_last * 1e4,
                    'valid_net_mean_pct': oo['trades_net']['mean_pct'], 'valid_t': oo['trades_net']['t'], 'valid_sharpe': oo['daily']['sharpe'],
                    'valid_CAGR': oo['daily']['CAGR'], 'cost_share_of_gross': oo['cost_share_of_gross'], 'avg_cost_bps': oo['avg_cost_bps']}
    mm['note'] = 'MTX、TMF 價格用 TX 近似（本機無其行情）；TMF 2024-07 才上市，之前為假想；保證金 15% 為假設（本機無期交所保證金表）。'
    res['mini_micro'] = mm
    res['surge_combo_valid'] = combo(surge, s, r_bh)
    # 只列參考：未凍結格的驗證期
    other = {}
    for g2 in L.GRIDS:
        if g2 == g:
            continue
        o2, _, _, _ = grid_eval(near, allc, ab, g2, L.VALID, 'valid', bh=bh)
        t2 = o2['trades_net']
        other[g2] = {'window': o2['window'], 'filter20': o2['filter20'], 'n': t2['n'], 'net_mean_pct': t2['mean_pct'], 't': t2['t'],
                     'ex_top5_pct': t2['mean_ex_top5_pct'], 'sharpe': o2['daily']['sharpe'], 'cost_x2_pct': o2['sensitivity']['all_cost_x2']['mean_pct']}
    res['other_grids_reference_only'] = other
    res['position_decomposition_tx_valid_gross'] = position_decomp(near, allc, L.VALID)
    res['same_window_taiex_valid_descriptive'] = same_window_taiex(L.VALID, g)
    res['same_window_taiex_train_descriptive'] = same_window_taiex(L.TRAIN, g)
    wjson('results.json', res)
    print(json.dumps(L.rnd({k: res[k] for k in ['frozen_grid', 'criteria', 'PASS']}), ensure_ascii=False))


if __name__ == '__main__':
    {'check': check, 'prereg': prereg, 'train': train, 'validate': validate}[sys.argv[1]]()
