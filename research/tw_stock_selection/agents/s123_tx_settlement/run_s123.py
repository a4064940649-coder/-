#!/usr/bin/env python3
"""S123 台指期結算日／結算週效應：資料檢查 → 事前登記 → 訓練選格＋長歷史描述 → 凍結 → 驗證（只跑一次）。
用法：python3 -I -B run_s123.py check | prereg | train | validate
"""
import json, sys, datetime, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s123lib as L

CODE_FILES = ['s123lib.py', 'run_s123.py']
SLIPS = [1.0, 2.0, 3.0, 5.0]


def wjson(name, obj, outdir=HERE):
    p = Path(outdir) / name
    p.write_text(json.dumps(L.rnd(obj), ensure_ascii=False, indent=1), encoding='utf-8')
    if name in ('PREREG.json', 'FROZEN.json'):
        (Path(outdir) / name.replace('.json', '.sha256')).write_text(L.sha(p) + '  ' + name + '\n')
    return p


def code_sha():
    return {f: L.sha(HERE / f) for f in CODE_FILES}


def data_sha():
    return {str(p): L.sha(p) for p in [L.TXDIR / 'input/prices.csv', L.TXDIR / 'input/all_contracts.csv', L.RAW, L.TAIEX, L.NAV]}


# ---------------------------------------------------------------- check
def check():
    near, allc = L.load_tx()
    raw = L.load_raw().set_index(['contract', 'date']).sort_index()
    tw = L.load_taiex(near['date'])
    cal = pd.DatetimeIndex(near['date'])
    px = allc.set_index(['contract', 'date']).sort_index()
    out = {'data_sha256': data_sha(),
           'tx': {'rows': int(len(near)), 'start': str(cal.min().date()), 'end': str(cal.max().date())}}
    sett = L.settlements(near, allc)
    rows = []
    for s in sett:
        c, S, N, i = s['contract'], s['S'], s['N'], s['i']
        y, m = int(c[2:6]), int(c[6:8])
        tw3 = L.third_wed(y, m); rule = L.rule_settle(cal, y, m)
        re_, rn = raw.loc[(c, S)], raw.loc[(N, S)]
        r = {'expiring': c, 'third_wed': str(tw3.date()), 'rule_date': str(rule.date()), 'data_last_trade_date': str(S.date()),
             'match': bool(rule == S), 'shifted_by_holiday': bool(S != tw3), 'next_contract_N': N,
             'exp_close': float(re_['收盤價']), 'exp_settle_col': float(re_['結算價']), 'exp_bid': float(re_['最後最佳買價']), 'exp_ask': float(re_['最後最佳賣價']),
             'exp_volume': int(re_['成交量']),
             'N_open': float(rn['開盤價']), 'N_close': float(rn['收盤價']), 'N_settle_col': float(rn['結算價']), 'N_bid': float(rn['最後最佳買價']), 'N_ask': float(rn['最後最佳賣價']),
             'N_volume_S': int(rn['成交量']),
             'N_close_matches_all_contracts': bool(float(px.loc[(N, S), 'close']) == float(rn['收盤價']) and float(px.loc[(N, S), 'open']) == float(rn['開盤價'])),
             'taiex_close': float(tw['close'].get(S, np.nan))}
        for k in (1, 3, 4):
            d = cal[i - k] if i - k >= 0 else None
            r[f'N_volume_S-{k}'] = int(raw.loc[(N, d), '成交量']) if d is not None and (N, d) in raw.index else None
            r[f'exp_volume_S-{k}'] = int(raw.loc[(c, d), '成交量']) if d is not None and (c, d) in raw.index else None
        if i + 1 < len(cal):
            r['N_volume_S+1'] = int(raw.loc[(N, cal[i + 1]), '成交量'])
        rows.append(r)
    T = pd.DataFrame(rows)
    in_ba = lambda cl, b, a: ((T[cl] >= T[b]) & (T[cl] <= T[a]))
    out['expiry_check'] = {
        'months_checked': int(len(T)), 'first': T['expiring'].iloc[0], 'last': T['expiring'].iloc[-1],
        'rule': '第三個週三；若該日不是交易日（以 TX 實際交易日曆判斷），順延到之後第一個交易日',
        'rule_matches_data': int(T['match'].sum()), 'mismatch': T.loc[~T['match'], ['expiring', 'rule_date', 'data_last_trade_date']].to_dict('records'),
        'shifted_by_holiday': T.loc[T['shifted_by_holiday'], ['expiring', 'third_wed', 'data_last_trade_date']].to_dict('records'),
        'weekday_counts(2=週三)': {str(k): int(v) for k, v in pd.to_datetime(T['data_last_trade_date']).dt.weekday.value_counts().items()},
        'not_yet_expired_excluded': sorted(c for c in near['contract'].unique() if c not in set(T['expiring']))}
    d_en = (T['exp_close'] - T['N_close']); d_et = (T['exp_close'] - T['taiex_close'])
    out['price_basis_on_settlement_day'] = {
        '到期契約_結算價欄為0的月數': int((T['exp_settle_col'] == 0).sum()),
        '到期契約_收盤價落在最後最佳買賣價之間的月數': int(in_ba('exp_close', 'exp_bid', 'exp_ask').sum()),
        '到期契約_收盤價減加權指數收盤_平均絕對值_點': float(d_et.abs().mean()), '到期契約_收盤價減加權指數收盤_最大絕對值_點': float(d_et.abs().max()),
        '次近月_結算價欄非0的月數': int((T['N_settle_col'] > 0).sum()),
        '次近月_收盤價落在最後最佳買賣價之間的月數': int(in_ba('N_close', 'N_bid', 'N_ask').sum()),
        '次近月_收盤買賣價差_中位數_點': float((T['N_ask'] - T['N_bid']).median()), '次近月_收盤買賣價差_最大_點': float((T['N_ask'] - T['N_bid']).max()),
        '次近月_收盤價與每日結算價欄_平均絕對差_點': float((T['N_close'] - T['N_settle_col']).abs().mean()),
        '次近月_開收盤與all_contracts一致的月數': int(T['N_close_matches_all_contracts'].sum()),
        '到期契約收盤(13:30)減次近月收盤(13:45)_平均_點': float(d_en.mean()), '同上_標準差_點': float(d_en.std()),
        '結論': ('期交所原始列裡，到期契約在結算日的「收盤價」是 13:30 最後成交價（落在最後最佳買賣價之間），不是最後結算價；'
                 '「結算價」欄在結算日填 0，本機沒有最後結算價。到期契約收盤雖可成交，但比次近月早 15 分鐘收盤、且最後 30 分鐘被最後結算價（加權指數最後 30 分鐘均價）拉住，'
                 '拿它和前一日收盤比，會混進基差收斂與時間差。初篩（prescreen.py 的 futsum）用的是 prices.csv 近月＝到期契約，所以初篩 +0.22% 的口徑不乾淨。'
                 '本研究一律用次近月 N 的開盤（08:45）與收盤（13:45）成交價，六格都不受影響。')}
    vol = {}
    for k in ('S-4', 'S-3', 'S-1', 'S', 'S+1'):
        col = f'N_volume_{k}'
        vol[k] = {'median': float(T[col].median()), 'min': float(T[col].min()), 'p10': float(T[col].quantile(0.1))}
    vol['到期契約 S-4 中位數（對照）'] = float(T['exp_volume_S-4'].median())
    out['next_contract_liquidity(成交量_口)'] = vol
    spots = ['TX201906', 'TX202001', 'TX202301', 'TX202504', 'TX202602', 'TX202609']
    out['spot_checks'] = T[T['expiring'].isin(spots)].to_dict('records')
    # 六格缺價檢查（只看有沒有價，不看報酬）
    miss = {}
    for g in L.GRIDS:
        t, _ = L.build_trades(near, allc, g)
        miss[g] = {'trades': int(len(t)), 'missing_price': int((~t['ok']).sum()),
                   'train_n': int(len(L.in_period(t, *L.TRAIN))), 'valid_n': int(len(L.in_period(t, *L.VALID))),
                   'first_S': str(t['S'].min().date()), 'last_S': str(t['S'].max().date())}
    out['grid_price_availability'] = miss
    # 與 S117 窗口是否重疊（只看日期）
    ov = {}
    for g in L.GRIDS:
        t, dd = L.build_trades(near, allc, g)
        held = set(dd.index)
        ov[g] = {f'S117({a},{b})': sorted(str(d.date()) for d in held & L.s117_days(cal, a, b)) for a, b in [(1, 3), (2, 3), (3, 4)]}
    out['overlap_with_S117_windows'] = {'note': '本題持有日與 S117 月底月初窗口持有日的交集（只比日期）。S117 凍結格是 (1,3)。', 'overlap_days': ov}
    lo, hi = cal.min(), cal.max()
    twr = pd.read_csv(L.TAIEX, parse_dates=['date'])
    ovl = twr[(twr['date'] >= lo) & (twr['date'] <= hi)]
    out['calendar_tx_vs_taiex'] = {'tx_not_in_taiex': sorted(str(d.date()) for d in set(cal) - set(ovl['date'])),
                                   'taiex_not_in_tx(已剔除)': sorted(str(d.date()) for d in set(ovl['date']) - set(cal))}
    # 長歷史：規則推算的結算日
    twl = L.load_taiex()
    twl = twl[(twl.index >= L.LONG[0]) & (twl.index <= L.LONG[1])]
    ls = [(p, L.rule_settle(twl.index, p.year, p.month)) for p in pd.period_range(L.LONG[0], L.LONG[1], freq='M')]
    out['long_history_index'] = {'period': L.LONG, 'months': len(ls),
                                 'shifted': [f'{p}: {str(S.date())}' for p, S in ls if S is not None and S != L.third_wed(p.year, p.month)],
                                 'note': '1999～2016-09 沒有逐契約期貨資料，結算日用規則推算（第三個週三，非交易日順延），無法逐月核對；'
                                         '2008-12 以前最後結算價的算法不同（最後交易日的次一營業日開盤特別報價），這段的「結算日」＝最後交易日。只做描述。'}
    out['monthly_table'] = rows
    wjson('data_check.json', out)
    print(json.dumps(L.rnd({k: out[k] for k in ['expiry_check', 'price_basis_on_settlement_day', 'next_contract_liquidity(成交量_口)', 'grid_price_availability', 'overlap_with_S117_windows']}), ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- prereg
def prereg():
    obj = {
        'id': 'S123', 'title': '台指期（TX）結算日／結算週效應', 'written_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'hypothesis': '月結算日前後，套利與避險部位平倉／轉倉造成機械性價格壓力：(a) 結算日與結算前數日偏多；(b) 結算日的價格壓力在結算後反轉。',
        'literature_and_direction': {
            'G1～G4 做多': 'I03 初篩（結算日每筆淨 +0.22%、t 2.09；結算週 [-4,0] 同為正）與台灣「結算行情偏多」的說法；方向一律寫死做多。'
                          '注意：國外文獻（Stoll & Whaley 1987）講的是到期日「有價格壓力與反轉」，壓力方向本身沒有定號；做多的依據主要是初篩與台灣市場經驗，文獻支持偏弱。',
            'G5～G6 反向': 'Stoll & Whaley 1987：到期日的價格壓力在次日反轉。方向寫死為「與結算日日內（次近月開盤→收盤）方向相反」；結算日日內剛好平盤則不做。',
            '未逐篇核對台灣文獻': True},
        'contract_rule': '結算日 S＝到期契約在資料中的最後交易日。每筆都用次近月 N（S 當天有交易、結算日晚於 S 的最近月份契約），整筆同一契約；不用到期契約的任何價格，不換月、不持有到結算，所以沒有換倉成本。',
        'grids(最多6格)': {g: {'desc': L.GRID_DESC[g], 'spec(進場偏移,進場價,出場偏移,出場價,方向)': list(L.GRIDS[g])} for g in L.GRIDS},
        'execution': '開盤＝日盤 08:45 開盤價，收盤＝日盤 13:45 收盤價（次近月）。名目曝險＝1 倍。',
        'cost': {'tax_per_side': L.TAX, 'fee_ntd_per_contract_side': L.FEE, 'slippage_points_per_side_primary': L.PRIMARY_SLIP, 'slippage_sensitivity': [1, 3, 5],
                 'roll_cost': '無（不跨到期）'},
        'periods': {'train': L.TRAIN, 'valid': L.VALID, 'rule': '訓練＝進場日與出場日都在訓練期；驗證＝進場日 ≥ 2022-01-01 且出場日在資料內。',
                    'long_history_index': list(L.LONG) + ['加權指數、不扣成本、結算日用規則推算、不參與判定']},
        'selection_rule': '訓練期在「每筆淨平均 > 0 且 t ≥ 2」（主成本）的格子裡取 t 最高者凍結。若沒有任何一格過門檻，仍凍結 t 最高的一格跑一次驗證，但標記「訓練期未過門檻」，且即使驗證過關也只能算線索、不能判通過。',
        'verdict_rule(驗證期，凍結格，主成本 2 點)': {
            'C1': '每筆淨報酬平均 > 0 且 t ≥ 2', 'C2': '滑價每邊 3 點時每筆淨平均仍 > 0', 'C3': '拿掉最賺 5 筆後每筆淨平均仍 > 0',
            'pass': 'C1、C2、C3 全過，且訓練期該格過門檻',
            'also_report(不入判定)': ['年化貢獻（1 倍名目下每年淨報酬合計）', '所需保證金（假設原始保證金＝名目 15%）', '每年筆數與檢定力',
                                'SURGE 日報酬相關', 'SURGE 兩段空頭（2022 全年、2024-07～2025-04）表現', '小台／微台最低資金',
                                '對照組：非結算日套同一進出場規則的平均（結算日是否真的比平常日子好）', '滑價 1／5 點、手續費×2']},
        'power_caveat': '一年約 12 筆，驗證期約 57 筆。t ≥ 2 的門檻下，只有每筆效應大約 ≥ 0.38 個標準差才有八成機會被測出來；真實效應小於此時，「不通過」不代表沒有效應。',
        'validation_once': 'results.json 已存在就拒跑；驗證後不得換格。事後分析另存 results_posthoc.json 並標明不改判定。',
        'prior_exposure': ['idea01 初篩用 2016～2021（即訓練期）看過結算日與結算週的數字，但口徑是到期契約（prices.csv 近月）。',
                           '資料檢查（data_check.json）為了核對口徑，看過全期結算日當天的價位、成交量與買賣價差，但沒有計算任何一格的報酬。',
                           'S117／S114／S119 的驗證期結果已知（TX 2022～2026 整體大漲、2026 年 +64%）；做多的格子會受這個已知背景偏袒。'],
        'overlap_with_S117': '見 data_check.json 的 overlap_with_S117_windows；重疊日不剔除（事前寫死），只報告。',
        'code_sha256': code_sha(), 'data_sha256': data_sha(),
    }
    if (HERE / 'PREREG.json').exists():
        sys.exit('PREREG.json 已存在，拒絕覆寫')
    wjson('PREREG.json', obj)
    print((HERE / 'PREREG.sha256').read_text())


# ---------------------------------------------------------------- shared evaluation
def eval_cell(near, allc, g, lo, hi, full=False):
    t, dd = L.build_trades(near, allc, g)
    tp = L.in_period(t, lo, hi)
    st = L.trade_stats(tp)
    st['gross_mean_pct'] = float(tp['gross'].mean() * 100); st['gross_t'] = L.tstat(tp['gross'])
    st['cost_mean_bps'] = float(tp['cost'].mean() * 1e4)
    st['n_flat(方向為0)'] = int((tp['dir'] == 0).sum()); st['n_short'] = int((tp['dir'] < 0).sum())
    st['passes_gate'] = bool(st['mean_pct'] > 0 and st['t'] >= 2)
    sl = {}
    for s in SLIPS:
        ts, _ = L.build_trades(near, allc, g, slip=s)
        v = L.in_period(ts, lo, hi)['net']
        sl[f'{s:g}pt'] = {'mean_pct': float(v.mean() * 100), 't': L.tstat(v)}
    st['slippage'] = sl
    tf, _ = L.build_trades(near, allc, g, fee_mult=2.0)
    st['fee_x2_mean_pct'] = float(L.in_period(tf, lo, hi)['net'].mean() * 100)
    # 對照組：非結算日套同一規則（毛報酬）
    pt, _ = L.build_trades(near, allc, g, anchors=L.placebo_anchors(near, allc, g))
    st['vs_placebo_gross'] = L.welch(tp['gross'], L.in_period(pt, lo, hi)['gross'])
    if not full:
        return st, tp, dd
    cal = pd.DatetimeIndex(near['date'])
    hi2 = min(pd.Timestamp(hi), cal.max())
    ddp = dd[(dd.index >= pd.Timestamp(lo)) & (dd.index <= hi2)]
    ddp = ddp[ddp.index.isin(set(d for _, r in tp.iterrows() for d in cal[(cal >= r['entry']) & (cal <= r['exit'])]))]
    s, inm = L.daily_series(ddp, cal, lo, hi2)
    years = len(s) / L.ANN
    st['daily'] = L.series_metrics(s); st['daily']['in_market_frac'] = float(inm.mean())
    st['annual'] = {'years': years, 'trades_per_year': st['n'] / years, 'annual_contribution_pct_at_1x_notional': st['sum_pct'] / years,
                    'margin_rate_assumed': L.MARGIN_RATE, 'annual_return_on_margin_pct': st['sum_pct'] / years / L.MARGIN_RATE,
                    'worst_trade_as_frac_of_margin': st['worst_pct'] / 100 / L.MARGIN_RATE}
    st['power'] = L.power(st['std_pct'], st['n'], max(st['mean_pct'], 1e-9))
    # SURGE
    sr = L.surge_returns()
    j = pd.concat([s.rename('x'), sr.rename('surge'), inm.rename('inm')], axis=1, join='inner').dropna()
    su = {'corr_all_days': float(j['x'].corr(j['surge'])), 'corr_in_position_days': float(j.loc[j['inm'], 'x'].corr(j.loc[j['inm'], 'surge'])),
          'n_days': int(len(j)), 'n_in_position_days': int(j['inm'].sum()), 'surge_metrics_same_period': L.series_metrics(j['surge'])}
    bears = {}
    for name, (b0, b1) in L.BEARS.items():
        tb = tp[(tp['S'] >= pd.Timestamp(b0)) & (tp['S'] <= pd.Timestamp(b1))]
        jb = j[(j.index >= pd.Timestamp(b0)) & (j.index <= pd.Timestamp(b1))]
        bears[name] = {'n': int(len(tb)), 'mean_pct': float(tb['net'].mean() * 100) if len(tb) else None, 'sum_pct': float(tb['net'].sum() * 100),
                       't': L.tstat(tb['net']), 'win_rate': float((tb['net'] > 0).mean()) if len(tb) else None,
                       'surge_total_return_pct': float(((1 + jb['surge']).prod() - 1) * 100), 'strategy_total_return_pct': float(((1 + jb['x']).prod() - 1) * 100)}
    su['bear_periods'] = bears
    st['surge'] = su
    # 小台／微台
    last = float(near['close'].iloc[-1]) if pd.Timestamp(hi) >= cal.max() else float(near.loc[near['date'] <= pd.Timestamp(hi), 'close'].iloc[-1])
    small = {}
    for name, mult in L.MULT.items():
        tm, _ = L.build_trades(near, allc, g, mult=mult)
        v = L.in_period(tm, lo, hi)['net']
        small[name] = {'ntd_per_point': mult, 'notional_1lot_ntd_at_last_close': last * mult, 'margin_1lot_ntd(假設15%)': last * mult * L.MARGIN_RATE,
                       'roundtrip_cost_points': 2 * L.side_pts(last, L.PRIMARY_SLIP, mult), 'mean_pct': float(v.mean() * 100), 't': L.tstat(v),
                       'expected_ntd_per_trade_1lot': float(v.mean() * last * mult), 'expected_ntd_per_year_1lot': float(v.mean() * last * mult * st['n'] / years)}
    st['small_contracts'] = {'last_close': last, 'by_contract': small,
                             'note': 'MTX／TMF 本機沒有自己的行情，價格用 TX 近似；手續費同樣假設 50 元/口/邊；TMF 2024-07 才上市。'}
    st['trades'] = [{'S': str(r['S'].date()), 'N': r['N'], 'entry': str(r['entry'].date()), 'exit': str(r['exit'].date()), 'dir': r['dir'],
                     'p_entry': r['p_entry'], 'p_exit': r['p_exit'], 'net_pct': round(r['net'] * 100, 3)} for _, r in tp.iterrows()]
    return st, tp, dd


def long_history():
    tw = L.load_taiex()
    out = {}
    for g in L.GRIDS:
        t = L.index_trades(tw, g, *L.LONG)
        v = t['gross']
        sub = {}
        for a, b in [('1999', '2004'), ('2005', '2010'), ('2011', '2016')]:
            x = t[(t['S'] >= a + '-01-01') & (t['S'] <= b + '-12-31')]['gross']
            sub[f'{a}-{b}'] = {'n': int(len(x)), 'mean_pct': float(x.mean() * 100), 't': L.tstat(x)}
        out[g] = {'n': int(len(v)), 'mean_pct': float(v.mean() * 100), 't': L.tstat(v), 'win_rate': float((v > 0).mean()), 'subperiods': sub}
    return {'note': '加權指數（不含息）、不扣成本、結算日用規則推算；指數開盤價是 09:00 開盤指數，有平盤偏誤（接近昨收），含「開盤」的格子（G1、G3、G5）只能粗看。不參與判定。',
            'period': L.LONG, 'grids': out}


# ---------------------------------------------------------------- train
def train(outdir=HERE):
    pre = json.loads((HERE / 'PREREG.json').read_text())
    ok = pre['code_sha256'] == code_sha()
    near, allc = L.load_tx()
    res = {'period': L.TRAIN, 'code_matches_prereg': ok, 'data_matches_prereg': pre['data_sha256'] == data_sha(), 'grids': {}}
    for g in L.GRIDS:
        st, tp, _ = eval_cell(near, allc, g, *L.TRAIN)
        st['desc'] = L.GRID_DESC[g]
        res['grids'][g] = st
    passed = [g for g in L.GRIDS if res['grids'][g]['passes_gate']]
    pool = passed if passed else list(L.GRIDS)
    pick = max(pool, key=lambda g: res['grids'][g]['t'])
    res['selection'] = {'passed_gate': passed, 'frozen': pick, 'train_gate_passed': bool(passed)}
    res['long_history'] = long_history()
    wjson('results_train.json', res, outdir)
    fz = {'id': 'S123', 'frozen_at': datetime.datetime.now().isoformat(timespec='seconds'), 'frozen_grid': pick, 'desc': L.GRID_DESC[pick],
          'spec': list(L.GRIDS[pick]), 'train_gate_passed': bool(passed),
          'train_stats': {k: res['grids'][pick][k] for k in ['n', 'mean_pct', 't', 'mean_ex_top5_pct', 'win_rate']},
          'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'code_sha256': code_sha(), 'data_sha256': data_sha(), 'code_matches_prereg': ok}
    if outdir == HERE and (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    wjson('FROZEN.json', fz, outdir)
    for g in L.GRIDS:
        s = res['grids'][g]
        print(g, L.GRID_DESC[g], 'n', s['n'], 'net%% %.3f t %.2f exTop5 %s gross%% %.3f placebo diff %s t %s' % (
            s['mean_pct'], s['t'], s['mean_ex_top5_pct'], s['gross_mean_pct'], s['vs_placebo_gross']['diff_pct'], s['vs_placebo_gross']['t']))
    print('frozen', pick, 'gate passed', passed)


# ---------------------------------------------------------------- validate
def validate(period=L.VALID, outdir=HERE):
    fz = json.loads((HERE / 'FROZEN.json').read_text())
    if outdir == HERE and (HERE / 'results.json').exists():
        sys.exit('results.json 已存在：驗證只能跑一次')
    near, allc = L.load_tx()
    g = fz['frozen_grid']
    st, tp, _ = eval_cell(near, allc, g, *period, full=True)
    c1 = bool(st['mean_pct'] > 0 and st['t'] >= 2)
    c2 = bool(st['slippage']['3pt']['mean_pct'] > 0)
    c3 = bool(st['mean_ex_top5_pct'] is not None and st['mean_ex_top5_pct'] > 0)
    res = {'period': period, 'frozen_grid': g, 'desc': L.GRID_DESC[g],
           'code_matches_frozen': fz['code_sha256'] == code_sha(), 'data_matches_frozen': fz['data_sha256'] == data_sha(),
           'frozen_sha256_ok': (HERE / 'FROZEN.sha256').read_text().split()[0] == L.sha(HERE / 'FROZEN.json'),
           'verdict': {'C1_net>0_and_t>=2': c1, 'C2_slip3_still_positive': c2, 'C3_ex_top5_positive': c3, 'train_gate_passed': fz['train_gate_passed'],
                       'PASS': bool(c1 and c2 and c3 and fz['train_gate_passed'])},
           'frozen': st, 'other_grids_reference_only(未凍結，不算數)': {}}
    for h in L.GRIDS:
        if h == g:
            continue
        s2, _, _ = eval_cell(near, allc, h, *period)
        s2['desc'] = L.GRID_DESC[h]
        res['other_grids_reference_only(未凍結，不算數)'][h] = s2
    # TX 買進持有背景（次近月不適合長抱，這裡用近月收盤對收盤、不扣成本，只當背景）
    n = near[(near['date'] >= pd.Timestamp(period[0])) & (near['date'] <= pd.Timestamp(period[1]))]
    res['background'] = {'tx_near_close_first': float(n['close'].iloc[0]), 'tx_near_close_last': float(n['close'].iloc[-1]),
                         'tx_price_change_pct(含換月價差，只當背景)': float((n['close'].iloc[-1] / n['close'].iloc[0] - 1) * 100)}
    wjson('results.json', res, outdir)
    print(json.dumps(L.rnd({k: v for k, v in res.items() if k not in ('frozen', 'other_grids_reference_only(未凍結，不算數)')}), ensure_ascii=False, indent=1))
    print(json.dumps(L.rnd({k: v for k, v in st.items() if k != 'trades'}), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'check':
        check()
    elif cmd == 'prereg':
        prereg()
    elif cmd == 'train':
        train()
    elif cmd == 'validate':
        validate()
    elif cmd == 'dryrun':
        # 只測程式能不能跑：把「驗證流程」套在訓練期，輸出寫到指定暫存資料夾，不碰驗證期資料
        validate(period=L.TRAIN, outdir=Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
