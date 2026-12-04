#!/usr/bin/env python3
"""S121 台指選擇權 PCR 擇時（TX 執行）：資料檢查 → 事前登記 → 訓練選格＋長歷史描述 → 凍結 → 驗證（只跑一次）。
用法：python3 -I -B run_s121.py check | prereg | train | validate
"""
import json, sys, datetime, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s121lib as L

CODE_FILES = ['s121lib.py', 'run_s121.py']
PRIMARY = 'open'


def wjson(name, obj):
    p = HERE / name
    p.write_text(json.dumps(L.rnd(obj), ensure_ascii=False, indent=1), encoding='utf-8')
    if name in ('PREREG.json', 'FROZEN.json'):
        (HERE / name.replace('.json', '.sha256')).write_text(L.sha(p) + '  ' + name + '\n')
    return p


def code_sha():
    return {f: L.sha(HERE / f) for f in CODE_FILES}


def data_sha():
    return {str(p): L.sha(p) for p in [L.TXDIR / 'input/prices.csv', L.TXDIR / 'input/all_contracts.csv', L.TAIEX, L.NAV, L.PCR]}


def base():
    near, allc = L.load_tx()
    mk = L.Market(near, allc)
    pcr = L.load_pcr()
    return near, allc, mk, pcr


# ---------------------------------------------------------------- check
def check():
    near, allc, mk, pcr = base()
    out = {'data_sha256': data_sha()}
    raw = pd.read_csv(L.PCR)
    d = pd.to_datetime(raw['date'])
    out['pcr_file'] = {'path': str(L.PCR), 'columns': list(raw.columns), 'rows': int(len(raw)), 'start': str(d.min().date()), 'end': str(d.max().date()),
                       'duplicated_dates': int(d.duplicated().sum()), 'nan': int(raw['pcr'].isna().sum()), 'non_positive': int((raw['pcr'] <= 0).sum()),
                       'sorted': bool(d.is_monotonic_increasing), 'weekend_rows(皆為補行交易的週六，與 TX、加權日曆一致)': [str(x.date()) for x in d[d.dt.weekday >= 5]]}
    q = pcr.quantile([0, .01, .05, .25, .5, .75, .95, .99, 1])
    ch = pcr.diff()
    out['pcr_distribution'] = {'quantiles': {str(k): float(v) for k, v in q.items()}, 'mean': float(pcr.mean()), 'std': float(pcr.std()),
                               'share_above_100': float((pcr > 100).mean()), 'autocorr_lag1': float(pcr.autocorr(1)), 'autocorr_lag5': float(pcr.autocorr(5)),
                               'autocorr_lag20': float(pcr.autocorr(20)), 'daily_change_abs_median': float(ch.abs().median()),
                               'daily_change_abs_p99': float(ch.abs().quantile(.99)),
                               'by_year_median': {str(k): float(v) for k, v in pcr.groupby(pcr.index.year).median().items()}}
    out['pcr_is_OI_ratio'] = {
        'verdict': '未平倉量比（買賣權未平倉量比率%＝賣權未平倉 ÷ 買權未平倉 × 100），不是成交量比。',
        'evidence': [
            '同 repo 的 src/pcr.py 抓期交所 pcRatioDown 的 CSV，取第 7 欄，程式註解寫明「買賣權未平倉量比率%」；docstring 也寫「買賣權未平倉量 P/C ratio」。',
            '數值分布：中位數約 112、72% 的日子 > 100、日對日自相關 0.89（未平倉比的特徵是水位高、變動慢；成交量比通常在 70～110、自相關低很多）。',
            '月結算日當天 PCR 的平均絕對變動是平常日的兩倍多（到期序列未平倉歸零），這是未平倉比才有的現象，見 settlement_effect。'],
        'cannot_verify': '本機沒有期交所原始下載檔，無法逐筆核對；也沒有成交量比的欄位可對照。seed 檔由該 repo 的研究工具凍結，是否為「當時初次公布值」無法驗證（期交所此欄一般不修訂）。'}
    tx = pd.DatetimeIndex(near['date'])
    inside = pcr.loc[tx.min():tx.max()]
    out['calendar_pcr_vs_tx'] = {'tx_days': int(len(tx)), 'tx_start': str(tx.min().date()), 'tx_end': str(tx.max().date()),
                                 'tx_days_without_pcr': sorted(str(x.date()) for x in set(tx) - set(inside.index)),
                                 'pcr_days_not_tx_day': sorted(str(x.date()) for x in set(inside.index) - set(tx)),
                                 'pcr_after_tx_end(未用)': int((pcr.index > tx.max()).sum()),
                                 'rule': 'TX 交易日若無 PCR，沿用前一個有 PCR 的交易日的目標部位；PCR 有而 TX 沒有的日子只進入滾動分位數的計算。'}
    tw = L.load_taiex()
    twl = tw.loc[L.LONG[0]:L.LONG[1]]
    pl = pcr.loc[L.LONG[0]:L.LONG[1]]
    out['calendar_pcr_vs_taiex_2010_2016'] = {'taiex_days': int(len(twl)), 'taiex_days_without_pcr': int(len(set(twl.index) - set(pl.index))),
                                              'pcr_days_not_in_taiex': int(len(set(pl.index) - set(twl.index))),
                                              'examples_taiex_without_pcr': sorted(str(x.date()) for x in set(twl.index) - set(pl.index))[:10]}
    exp = L.expiry_map(allc)
    e = exp[exp < pd.Timestamp('2099-01-01')]
    sd = pd.DatetimeIndex(e.values)
    on_set = ch.reindex(sd).dropna()
    out['settlement_effect'] = {'monthly_settlement_days_with_pcr': int(len(on_set)), 'mean_pcr_change_on_settlement_day': float(on_set.mean()),
                                'mean_abs_change_on_settlement_day': float(on_set.abs().mean()), 'mean_abs_change_all_days': float(ch.abs().mean()),
                                'note': '月結算日當天到期序列的未平倉歸零，PCR 會機械式跳動；週選（2012-11 起）每週三也有同樣效應但較小。本研究不做調整，列為存疑。'}
    out['tx'] = {'rows': int(len(near)), 'start': str(near['date'].min().date()), 'end': str(near['date'].max().date()), 'rolls': int(mk.roll.sum()),
                 'nan_in_held_prices': int(np.isnan(mk.pc[1:]).sum() + np.isnan(mk.o[1:]).sum() + np.isnan(mk.c[1:]).sum()),
                 'note': 'TX 逐契約行情只從 2016-10-05 起，訓練期實際起日＝2016-10-06（第一個有前收的交易日）。2010-01～2016-09 用加權指數做長歷史描述。'}
    sig = {}
    for g, (W, qq, side, a, b) in L.GRIDS.items():
        p, thr = L.target_series(pcr, *L.GRIDS[g])
        first = thr.first_valid_index()
        sig[g] = {'first_signal_date': str(first.date()), 'warmup_ok_before_tx_start': bool(first < tx.min())}
    out['signal_warmup'] = sig
    s = L.surge_returns()
    out['surge'] = {'file': str(L.NAV), 'col': L.SURGE_COL, 'start': str(s.index.min().date()), 'end': str(s.index.max().date()),
                    'tx_days_missing_in_surge': int((~near['date'].iloc[1:].isin(s.index)).sum())}
    out['timing'] = ('期交所 PCR 在交易日 d 收盤後（約 15:00 以後）才公布。訊號＝PCR[d] 對「含 d 的最近 W 個公布日」滾動分位數。'
                     'open 版在 d+1 的 TX 日盤開盤（08:45）成交；nclose 版在 d+1 的 TX 日盤收盤（13:45）成交。沒有任何版本在 d 當日收盤成交。未使用夜盤（本機沒有夜盤資料；'
                     '實際上 d 當天 15:00 夜盤開盤後就能成交，本研究保守用隔日日盤）。')
    out['seen_before_prereg'] = '資料檢查時看過 PCR 各年水位（含驗證期年份的中位數），沒有看過任何驗證期報酬或訊號績效。'
    wjson('data_check.json', out)
    print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1)[:6000])


# ---------------------------------------------------------------- prereg
PREREG = {
    'id': 'S121 台指選擇權 Put/Call Ratio（未平倉比）擇時，TX 執行',
    'hypothesis': ('台指選擇權的賣權多由法人／大戶賣出收權利金，PCR（未平倉比）高代表有人願意在下方大量賣 Put，後續大盤偏強；PCR 低代表下方支撐少或買權賣壓重，後續偏弱。'
                   '所以主假設是「PCR 相對自己過去一年偏高 → 持有 TX 多單；偏低 → 空手」（對散戶情緒是反向、對 PCR 數值是順向）。G4 是鏡像對照（PCR 低才做多），用來確認方向。'),
    'prior_knowledge(已看過)': [
        'jonatw/finlab-txd 的 src/pcr.py docstring 與 docs/paper-lane-review.md：該 repo 自稱「PCR > 自身 trailing-252 p60 → 隔日做多加權指數、否則空手」全期 2010～2026 Sharpe 1.07／MDD −25%（含驗證期，口徑是加權指數、2bps／邊、非 TX），並稱已過其自家稽核。這是別人的全期結果，本題 G2 與它最接近。',
        '同檔提到 2026-06-22 起紙上追蹤約一個月 −2.0%、某日空手躲過 −4.4%。',
        'S119／S117／S114／S112 的 FINDINGS：驗證期 TX 買進持有年化約 24～26%、Sharpe 約 1.1、MDD 約 −30～−31%；在場比例低的擇時在 2026 年大漲時年化都輸買進持有。',
        '資料檢查時看過 PCR 各年的水位（2022 年中位數約 90，其餘年份 100～136）；沒有看過本題任何格子的驗證期報酬。',
        '偏誤方向：只會讓「通過」更可疑；若不通過，不影響結論。'],
    'periods': {'train': L.TRAIN, 'train_actual_start': '2016-10-06（TX 逐契約資料 2016-10-05 起）', 'valid': L.VALID, 'valid_actual_end': '2026-10-05（TX 資料終點）',
                'long_history_descriptive': L.LONG,
                'note': '逐日報酬依日期切段；訓練階段程式只模擬到 2021-12-31。驗證期由 2016-10 起連續模擬後切出 2022-01-03 以後的日報酬（模擬是因果的）。'},
    'signal': ('交易日 d 收盤後公布的 PCR[d]，對「到 d 為止、含 d 的最近 W 個 PCR 公布日」的滾動分位數（線性內插；滿 W 筆才有值）。'
               '不用全樣本分位數、不用任何 d 之後的資料。相等視為條件不成立。TX 交易日若無 PCR，沿用前一交易日的目標部位。無緩衝帶、無停損、無其他濾網。'),
    'grids(共 6 格)': {g: {'window': W, 'quantile': q, 'condition': ('PCR > 分位數' if side == 'gt' else 'PCR < 分位數'),
                        'pos_if_true': a, 'pos_if_false': b} for g, (W, q, side, a, b) in L.GRIDS.items()},
    'execution': {
        'open(主判定)': '訊號日 d 的次一交易日 d+1，TX 日盤開盤（08:45）成交；d 收盤→d+1 開盤的隔夜仍是舊部位。',
        'nclose(另報)': '訊號日 d 的次一交易日 d+1，TX 日盤收盤（13:45）成交。',
        'forbidden': '任何在 d 當日收盤成交的版本都是偷看，程式不提供。'},
    'contract_and_roll': 'H(d)＝最後交易日嚴格晚於 d 的最近月份契約；結算日的前一交易日收盤換到次月（賣舊買新各一邊成本），不持有到期契約進入結算日，損益同一契約計算。',
    'exposure': '名目＝淨值 × 1，每日重設、口數不取整；空手現金 0 利率。',
    'costs': {'tax': '期交稅 0.002% 每邊', 'fee': '每口每邊 50 元（TX 0.25 點）', 'slippage': '主設定每邊 2 點；另報 1、3、5 點', 'roll': '換月兩邊（策略在場時與買進持有都付）'},
    'benchmark': 'TX 買進持有：同一套契約與換月規則、同成本口徑、名目 × 1。',
    'vol_matched_leverage': 'k＝min(1.5, 買進持有年化波動 ÷ 策略年化波動)，用訓練期波動算好寫進 FROZEN，驗證期不重算（另報事後 k 與不設上限的 k 當描述）。槓桿版日報酬＝k × 淨日報酬。',
    'selection_rule': ('訓練期、主成本（2 點）、open 版：每格算三道門檻 T1 Sharpe ≥ 買進持有；T2 MDD 比買進持有淺 ≥ 8 個百分點；T3 k 倍後年化 ≥ 買進持有。'
                       '在三道全過的格子裡取 open 版 Sharpe 最高者凍結；若沒有格子全過，仍凍結 open 版 Sharpe 最高者並註記「訓練期未過門檻」。只凍結一格。長歷史描述不參與選格。'),
    'validation_criteria': {
        'J1': '驗證期 Sharpe ≥ TX 買進持有 Sharpe（rf 0、×√245）',
        'J2': '驗證期 MDD 比買進持有淺至少 8 個百分點',
        'J3': '用凍結 k 放大後的驗證期年化 ≥ 買進持有年化（k 上限 1.5）',
        'PASS': 'open 版（主成本 2 點）J1、J2、J3 全部成立才算通過。nclose 版與 1／3／5 點另報；若 open 過而 nclose 或 3 點不過，仍判通過但必須在結論標明「對成交時點／成本敏感」。'},
    'validation_runs_once': 'results.json 存在就拒跑。驗證後不換格、不改門檻；事後分析另存 results_posthoc.json 並標明不改判定。',
    'must_report': ['對買進持有的 alpha／beta 與 alpha t 值（OLS 與 Newey-West 10 階）', '成對 20 日區塊 bootstrap 的 Sharpe 差（2000 次）', '逐年報酬',
                    '最賺 5 筆持有段占全部對數報酬的比例、持有段統計', '滑價 1／3／5 點',
                    '與 SURGE（navs_official E0|W10_70）日報酬相關（全部日、在場日）', 'SURGE 兩段空頭（2022 全年；2024-07-01～2025-04-30）本策略、買進持有、SURGE 的報酬與回撤',
                    'SURGE 50%＋本策略 50%（每日再平衡近似）', '未凍結格的驗證期數字（只列參考、不算數）'],
    'long_history': '加權價格指數（不含息）2010-01～2016-09（分位數暖機後實際約 2011-01 起）：d 的訊號在 d+1 開盤（指數開盤價，不可直接交易）與 d+1 收盤成交兩種，不扣成本、不參與判定。',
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
        rb = cut(bh, per)['net']
        m['vs_bh'] = L.alpha_beta(s['net'], rb)
        m['vs_bh'].update({'alpha_t_hac10': L.alpha_hac(s['net'], rb)['alpha_t_hac']})
    return m


def gates(m, mb, lev_cagr):
    return {'J1_sharpe_ge_bh': bool(m['sharpe'] >= mb['sharpe']), 'J2_mdd_shallower_8pp': bool(m['maxDD'] - mb['maxDD'] >= L.MDD_GAP),
            'J3_levered_cagr_ge_bh': bool(lev_cagr >= mb['CAGR'])}


def eval_grid(mk, p, per, end=None, k_fixed=None, **kw):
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


def long_history(pcr):
    tw = L.load_taiex()
    lo, hi = L.LONG
    tw = tw.loc[:hi]
    c, o = tw['close'], tw['open']
    pc = c.shift(1)
    r_cc = c / pc - 1; r_on = o / pc - 1; r_day = c / o - 1
    out = {'note': '加權價格指數（不含息）、不扣成本、只描述、不參與判定。open 版用指數開盤價（不可直接交易，開盤價有延遲撮合偏誤）；nclose 版＝d 的訊號持有 d+1 收盤→d+2 收盤。'
                   '250 日暖機後訊號約 2011-01 起，之前視為空手，所以統計期間從第一個有訊號的日子起算。'}
    first = pcr.rolling(250, min_periods=250).median().first_valid_index()
    rb = r_cc.loc[first:hi].iloc[1:]
    out['period'] = [str(rb.index[0].date()), str(rb.index[-1].date())]
    out['BH_index'] = L.series_metrics(rb)
    for g in L.GRIDS:
        p, _ = L.target_series(pcr, *L.GRIDS[g])
        p = p.reindex(tw.index, method='ffill').fillna(0.0)
        p1, p2 = p.shift(1).fillna(0.0), p.shift(2).fillna(0.0)
        r_open = (1 + p2 * r_on) * (1 + p1 * r_day) - 1
        r_ncl = p2 * r_cc
        row = {}
        for lab, rs, pp in (('open', r_open, p1), ('nclose', r_ncl, p2)):
            rs = rs.reindex(rb.index)
            m = L.series_metrics(rs)
            m['in_market'] = float((pp.reindex(rb.index) != 0).mean())
            m['vs_bh'] = L.alpha_beta(rs, rb)
            m['switches_per_year'] = float(p.reindex(rb.index).diff().abs().sum() / (len(rb) / L.ANN))
            row[lab] = m
        out[g] = row
    return out


# ---------------------------------------------------------------- train
def train():
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    near, allc, mk, pcr = base()
    end = L.TRAIN[1]
    pcr_tr = pcr.loc[:end]                      # 訓練階段連 PCR 也只讀到 2021-12-31
    surge = L.surge_returns()
    res = {'stage': 'train', 'period': L.TRAIN, 'code_matches_prereg': code_sha() == pre['code_sha256'],
           'data_matches_prereg': data_sha() == pre['data_sha256'], 'grids': {}}
    for g in L.GRIDS:
        p = L.target_on(mk.dates, pcr_tr, g)
        o, mb = eval_grid(mk, p, L.TRAIN, end=end)
        for e in L.EXECS:
            sim = L.simulate(mk, p, e, end=end)
            j = pd.concat([cut(sim, L.TRAIN)['net'].rename('x'), surge.rename('s')], axis=1, join='inner').dropna()
            o[e]['corr_surge'] = float(j['x'].corr(j['s']))
            o[e]['legs'] = L.leg_stats(cut(sim, L.TRAIN))
            o[e]['slip_sens'] = {}
            for sl in (1.0, 3.0, 5.0):
                o3, mb3 = eval_grid(mk, p, L.TRAIN, end=end, slip=sl)
                o[e]['slip_sens'][f'slip{int(sl)}'] = {'CAGR': o3[e]['CAGR'], 'sharpe': o3[e]['sharpe'], 'maxDD': o3[e]['maxDD'], 'bh_sharpe': mb3['sharpe'], 'gates_all': o3[e]['gates_all']}
        res['grids'][g] = o
        res['bh_tx'] = mb
    passing = [g for g, o in res['grids'].items() if o[PRIMARY]['gates_all']]
    pool = passing if passing else list(res['grids'])
    pick = max(pool, key=lambda g: res['grids'][g][PRIMARY]['sharpe'])
    res['selection'] = {'passing_open': passing, 'frozen': pick, 'note': '' if passing else '沒有格子在 open 版過訓練門檻，依事前規則仍凍結 open 版 Sharpe 最高者'}
    res['long_history_taiex_2010_2016_descriptive'] = long_history(pcr.loc[:L.LONG[1]])
    wjson('results_train.json', res)
    fz = {'frozen_grid': pick, 'definition': pre['grids(共 6 格)'][pick], 'train_gate_passed_open': pick in passing,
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
                  'k', round(m['lev_k'], 2), 'levCAGR', round(m['levered']['CAGR'], 4), 'a_t', round(m['vs_bh']['alpha_t'], 2), list(m['gates'].values()))
    print('FROZEN', pick, 'passing', passing)
    lh = res['long_history_taiex_2010_2016_descriptive']
    print('LONG BH', lh['BH_index']['CAGR'], lh['BH_index']['sharpe'], lh['BH_index']['maxDD'])
    for g in L.GRIDS:
        for e in L.EXECS:
            m = lh[g][e]
            print('LONG', g, e, round(m['CAGR'], 4), round(m['sharpe'], 2), round(m['maxDD'], 4), round(m['in_market'], 2), round(m['vs_bh']['alpha_t'], 2))


# ---------------------------------------------------------------- validate
def window_perf(series, a, b):
    out = {}
    for k, r in series.items():
        x = r.loc[a:b]
        eq = (1 + x).cumprod()
        out[k] = {'return': float(eq.iloc[-1] - 1), 'maxDD_in_window': float((eq / eq.cummax() - 1).min())}
    return out


def validate():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在，驗證只跑一次，拒跑')
    pre = json.loads((HERE / 'PREREG.json').read_text(encoding='utf-8'))
    fz = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
    g = fz['frozen_grid']; kf = fz['lev_k']
    near, allc, mk, pcr = base()
    surge = L.surge_returns()
    p = L.target_on(mk.dates, pcr, g)
    o, mb = eval_grid(mk, p, L.VALID, k_fixed=kf)
    bh = bh_sim(mk); rb = cut(bh, L.VALID)['net']
    sims = {e: L.simulate(mk, p, e) for e in L.EXECS}
    crit = {}
    for e in L.EXECS:
        j = dict(o[e]['gates'])
        crit[e] = {'values': {'sharpe': o[e]['sharpe'], 'bh_sharpe': mb['sharpe'], 'maxDD': o[e]['maxDD'], 'bh_maxDD': mb['maxDD'],
                              'mdd_gap_pp': (o[e]['maxDD'] - mb['maxDD']) * 100, 'lev_k_frozen': kf[e], 'levered_CAGR': o[e]['levered']['CAGR'], 'bh_CAGR': mb['CAGR']},
                   'gates': j, 'pass': bool(all(j.values()))}
    res = {'stage': 'validate', 'frozen_grid': g, 'period': L.VALID, 'data_end': str(near['date'].max().date()),
           'code_matches_prereg': code_sha() == pre['code_sha256'], 'data_matches_prereg': data_sha() == pre['data_sha256'],
           'frozen_sha256': L.sha(HERE / 'FROZEN.json'), 'bh_tx': mb, 'frozen_result': o, 'criteria': crit,
           'PASS': bool(crit[PRIMARY]['pass']), 'PASS_rule': 'open 版主成本 J1、J2、J3 全過'}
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
        fr['expost_k_capped'] = min(L.LEV_CAP, mb['vol'] / fr['vol'])
        fr['expost_k_capped_levered_CAGR'] = L.series_metrics(r * fr['expost_k_capped'], yearly=False)['CAGR']
        ku = mb['vol'] / fr['vol']
        fr['expost_k_uncapped'] = ku
        fr['expost_k_uncapped_levered_CAGR'] = L.series_metrics(r * ku, yearly=False)['CAGR']
        fr['boot_sharpe_diff_vs_bh'] = L.boot_sharpe_diff(r, rb)
        ss = {}
        for sl in (1.0, 3.0, 5.0):
            o3, mb3 = eval_grid(mk, p, L.VALID, k_fixed=kf, slip=sl)
            ss[f'slip{int(sl)}'] = {'CAGR': o3[e]['CAGR'], 'sharpe': o3[e]['sharpe'], 'maxDD': o3[e]['maxDD'], 'levered_CAGR': o3[e]['levered']['CAGR'],
                                    'bh_CAGR': mb3['CAGR'], 'bh_sharpe': mb3['sharpe'], 'bh_maxDD': mb3['maxDD'], 'gates': o3[e]['gates']}
        fr['sensitivity'] = ss
        # 在場時與空手時，TX 買進持有的日均報酬（看訊號有沒有分辨力）
        gb = cut(bh, L.VALID)['gross']
        on = s['pos_day'] != 0
        fr['bh_mean_bps_when_in'] = float(gb[on].mean() * 1e4); fr['bh_mean_bps_when_out'] = float(gb[~on].mean() * 1e4)
        fr['in_out_diff_t'] = float((gb[on].mean() - gb[~on].mean()) / math.sqrt(gb[on].var() / on.sum() + gb[~on].var() / (~on).sum())) if on.any() and (~on).any() else None
        fr['in_market_by_year'] = {str(k): float(v) for k, v in on.groupby(on.index.year).mean().items()}
    # SURGE 空頭段與組合
    ser = {'SURGE': surge, 'TX_BH': rb, 'strategy_open': cut(sims['open'], L.VALID)['net'], 'strategy_nclose': cut(sims['nclose'], L.VALID)['net']}
    J = pd.concat([v.rename(k) for k, v in ser.items()], axis=1, join='inner').dropna()
    ser = {k: J[k] for k in J}
    wins = {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30')}
    res['surge_bear_windows'] = {k: window_perf(ser, a, b) for k, (a, b) in wins.items()}
    combo = {}
    for lab, r in {'SURGE_alone': J['SURGE'], 'SURGE50_strategy_open50': 0.5 * J['SURGE'] + 0.5 * J['strategy_open'],
                   'SURGE50_strategy_nclose50': 0.5 * J['SURGE'] + 0.5 * J['strategy_nclose'],
                   'SURGE50_TXBH50(對照)': 0.5 * J['SURGE'] + 0.5 * J['TX_BH'], 'SURGE50_cash50(對照)': 0.5 * J['SURGE'],
                   'strategy_open_alone': J['strategy_open'], 'TX_BH_alone': J['TX_BH']}.items():
        combo[lab] = L.series_metrics(r)
    combo['note'] = '每日再平衡近似、不計再平衡成本；共同交易日。只描述、不參與判定。'
    res['surge_combo_valid'] = combo
    res['corr_matrix_valid'] = J.corr().to_dict()
    # 未凍結格：只列參考
    other = {}
    for g2 in L.GRIDS:
        if g2 == g:
            continue
        p2 = L.target_on(mk.dates, pcr, g2)
        oo, _ = eval_grid(mk, p2, L.VALID)
        other[g2] = {e: {'CAGR': oo[e]['CAGR'], 'vol': oo[e]['vol'], 'sharpe': oo[e]['sharpe'], 'maxDD': oo[e]['maxDD'], 'in_market_day': oo[e]['in_market_day'],
                         'expost_k': oo[e]['lev_k'], 'expost_levered_CAGR': oo[e]['levered']['CAGR'], 'gates_expost_k': oo[e]['gates'],
                         'alpha_t': oo[e]['vs_bh']['alpha_t'], 'yearly': oo[e]['yearly']} for e in L.EXECS}
    res['other_grids_reference_only'] = other
    full = ('2016-10-01', '2026-10-31')
    of, mbf = eval_grid(mk, p, full)
    res['full_period_descriptive'] = {'bh': {k: mbf[k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD']},
                                      **{e: {k: of[e][k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD', 'in_market_day']} for e in L.EXECS}}
    wjson('results.json', res)
    print(json.dumps(L.rnd({k: res[k] for k in ['frozen_grid', 'criteria', 'PASS']}), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'check': check, 'prereg': prereg, 'train': train, 'validate': validate}[sys.argv[1]]()
