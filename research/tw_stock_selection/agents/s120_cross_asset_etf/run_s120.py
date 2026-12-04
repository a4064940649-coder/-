#!/usr/bin/env python3
"""S120 主程式。用法：python3 -I -B run_s120.py prereg|train|freeze|valid
prereg：寫 PREREG.json＋sha256；train：只算到 2021-12-31 → results_train.json；freeze：依事前規則選格 → FROZEN.json；valid：驗證期只跑一次 → results.json"""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import s120lib as L
H = L.HERE
POOL5 = L.ASSETS; POOL4 = ['0050', '00646', '00679B', '00635U']
GRIDS = {
 'A1_dual_12m_top1': {'kind': 'dual', 'lookback_m': 12, 'top_n': 1, 'pool': POOL5},
 'A2_dual_6m_top1': {'kind': 'dual', 'lookback_m': 6, 'top_n': 1, 'pool': POOL5},
 'A3_dual_12m_top2': {'kind': 'dual', 'lookback_m': 12, 'top_n': 2, 'pool': POOL5},
 'A4_dual_6m_top2': {'kind': 'dual', 'lookback_m': 6, 'top_n': 2, 'pool': POOL5},
 'B_fixed_40_30_20_10_quarterly': {'kind': 'fixed', 'weights': {'0050': 0.4, '00646': 0.3, '00679B': 0.2, '00635U': 0.1}},
 'C_riskparity_60d': {'kind': 'riskparity', 'vol_days': 60, 'pool': POOL4},
}
START_SIGNAL = '2016-12-30'; TRAIN_END = '2021-12-31'; VALID = ('2022-01-01', '2026-10-30')
PREREG = {
 'id': 'S120 跨資產 ETF 月頻動能輪動／配置（台灣掛牌 ETF，台幣計價）',
 'written_before_any_strategy_result': True,
 'prior_knowledge': ['本程式尚未跑過任何一格；但研究員的一般市場常識已知：2022 年股債雙殺（長天期美債大跌）、2023～2026 美股與台股大漲、黃金 2024 起大漲、0050 驗證期年化很高。這些常識可能影響資產池與規則的選擇（例如絕對動能不過放現金而非固定放債券）；偏誤方向不明，判讀時要保留。',
                     'S66 已知 0050 含息 2015-07 起年化約 21%、MDD 約 −34%。'],
 'assets': {'0050': '元大台灣50（台股）', '00646': '元大S&P500（美股）', '00662': '富邦NASDAQ100（美股科技）', '00679B': '元大美債20年（債券，上櫃）', '00635U': '期元大S&P黃金（黃金）',
            'excluded': '反向／槓桿（R、L）一律不納入；00757 2018-12 才上市、訓練期太短不納入；公司債 00720B 2018-02 才上市不納入'},
 'data': '官方日 K 倉庫 raw/tsd_extra/daily（未還原）＋除息事件（上市 raw/twt49u、上櫃 tsd_extra/otc_exright）自建含息報酬；0050 2025-06-18 一拆四還原。抽查見 data_check.json。資料用到 2026-10-30。',
 'periods': {'train': ['2017-01-03', '2021-12-30'], 'valid': list(VALID),
             'deviation_from_brief': '題目訓練期寫 2016-01 起，但 00646 於 2015-12-14 才上市，12 個月動能最早 2016-12 月底才算得出；為讓 6 格同窗比較，全部自 2016-12-30 訊號、2017-01-03 起算。00679B 2017-01-17 上市、00662 2016-06-17 上市：動能格要有完整回看期才有資格（00679B 12 個月格自 2018-01 月底、6 個月格自 2017-07 月底）；固定比例格未上市資產的比例留現金；風險平價格需滿 60 個交易日報酬。'},
 'signal_and_execution': {'signal': '每月最後一個交易日收盤後，用含息還原總報酬指數計算；回看＝與 L 個月前的月底收盤比。',
   'main': '次一交易日收盤成交（close）', 'sensitivity': '次一交易日開盤成交（open）；兩種都報，判定以 close 為主、open 也要過才算穩',
   'cash': '現金利率 0%', 'weights': '月中不調整，權重隨價格漂移；雙動能格每月調回目標（top2＝各 50%，動能 ≤0 的那一半留現金）；B 每季（1／4／7／10 月首個交易日）調回；C 每月調回。不考慮整股／零股限制（ETF 可零股）。'},
 'grids(6 格)': GRIDS,
 'costs': {'fee_per_side': L.FEE, 'tax_on_sell': L.TAX, 'slippage_per_side': L.SLIP,
           'bond_etf_tax': '主設定保守用 0.1%（本機查不到債券 ETF 證交稅停徵期間的官方條文）；另報免稅敏感度', 'x2': '另報全部成本 ×2',
           'fx': '全部為台幣計價 ETF，匯率風險已內含在價格裡，不另計換匯成本'},
 'selection_rule(訓練期)': '6 格中訓練期（close 成交、含成本）日報酬 Sharpe 最高者為凍結格；差距 <0.02 時取 MDD 較淺者。B 為被動對照但也可被選。只凍結 1 格。',
 'verdict_rule(驗證期，事前寫死)': {'benchmark': '0050 含息買進持有（不扣成本），同一段日期', 'pass_all_of': ['凍結格 Sharpe ≥ 0050 Sharpe', '凍結格最大回撤比 0050 淺至少 8 個百分點', '凍結格年化 ≥ 0050 年化 × 60%'],
   'stat': 'Sharpe＝日報酬平均／標準差×√252（無風險利率 0）；MDD 用日淨值；年化用 252 日。open 成交與成本×2 也都過才稱「穩健通過」，只有 close 過稱「勉強通過」。',
   'descriptive_only': ['與 SURGE（xq_scripts/site/navs_official.csv.gz 的 E0|W10_70，至 2026-10-22）日／月報酬相關', 'SURGE 兩段空頭（2022 全年、2024-07～2025-04）期間表現', '與 SURGE 各半（每日再平衡）組合的年化／Sharpe／MDD', '每年報酬、換手與成本、各資產持有時間比例、2022 年表現', '其餘 5 格驗證期數字只作描述，不得用來換格']},
 'validation_runs': '只跑一次',
}

def dump(o, name):
    s = json.dumps(o, ensure_ascii=False, indent=1); open(H / name, 'w').write(s); return hashlib.sha256(s.encode()).hexdigest()

def run_all(end, lo, hi):
    cal, pan = L.load_panel(); cal = cal[cal <= end]
    R, RON, RID, TR = L.matrices(cal, pan, L.ASSETS)
    res, series = {}, {}
    for g, spec in GRIDS.items():
        o = {}
        for tag, kw in [('close', {}), ('open', {'exec_mode': 'open'}), ('close_cost_x2', {'cost_mult': 2.0}), ('close_bond_tax_free', {'tax_bond': 0.0})]:
            r, w, tr = L.simulate(spec, cal, R, RON, RID, TR, START_SIGNAL, end, **kw)
            r = r[(r.index >= lo) & (r.index <= hi)]; w = w[(w.index >= lo) & (w.index <= hi)]; tr = tr[(tr.index >= lo) & (tr.index <= hi)]
            o[tag] = L.stats(r); o[tag]['yearly_pct'] = L.yearly(r)
            if tag == 'close':
                yrs = len(r) / 252
                o['turnover_one_way_per_year_pct'] = round(100 * tr.turnover_one_way.sum() / yrs, 1)
                o['cost_per_year_pct'] = round(100 * tr.cost.sum() / yrs, 3); o['n_trade_days'] = int((tr.turnover_one_way > 1e-9).sum())
                hold = w.mean().to_dict(); hold['CASH'] = 1 - w.sum(axis=1).mean()
                o['avg_weight_pct'] = {L.CLASS[k] + '(' + k + ')': round(100 * v, 1) for k, v in hold.items()}
                top = w.idxmax(axis=1).where(w.sum(axis=1) > 0.01, 'CASH')
                o['days_as_largest_holding_pct'] = {k: round(100 * v, 1) for k, v in top.value_counts(normalize=True).items()}
                series[g] = r
        res[g] = o
    b = R['0050'][(R.index >= lo) & (R.index <= hi)]
    bench = {c: dict(L.stats(R[c][(R.index >= lo) & (R.index <= hi)]), yearly_pct=L.yearly(R[c][(R.index >= lo) & (R.index <= hi)].dropna())) for c in L.ASSETS}
    return res, series, bench, b, R

cmd = sys.argv[1]
if cmd == 'prereg':
    h = dump(PREREG, 'PREREG.json'); open(H / 'PREREG.sha256', 'w').write(h + '  PREREG.json\n'); print(h)
elif cmd == 'train':
    res, series, bench, b, R = run_all(TRAIN_END, '2017-01-03', TRAIN_END)
    dump({'period': ['2017-01-03', '2021-12-30'], 'grids': res, 'buy_and_hold_tr_no_cost': bench,
          'prereg_sha256': open(H / 'PREREG.sha256').read().split()[0]}, 'results_train.json')
    for g, o in res.items(): print(g, o['close'], 'open', o['open']['sharpe'], o['open']['cagr_pct'], 'TO', o['turnover_one_way_per_year_pct'], o['cost_per_year_pct'])
    for c, s in bench.items(): print(c, {k: v for k, v in s.items() if k != 'yearly_pct'})
elif cmd == 'freeze':
    tr = json.load(open(H / 'results_train.json'))['grids']
    rk = sorted(tr, key=lambda g: -tr[g]['close']['sharpe']); best = rk[0]
    near = [g for g in rk if tr[best]['close']['sharpe'] - tr[g]['close']['sharpe'] < 0.02]
    pick = max(near, key=lambda g: tr[g]['close']['mdd_pct'])
    fz = {'frozen_grid': pick, 'spec': GRIDS[pick], 'train_sharpe_rank': [(g, tr[g]['close']['sharpe'], tr[g]['close']['mdd_pct']) for g in rk],
          'prereg_sha256': open(H / 'PREREG.sha256').read().split()[0],
          'code_sha256': {f: hashlib.sha256(open(H / f, 'rb').read()).hexdigest() for f in ['s120lib.py', 'run_s120.py', 'prep.py']}}
    h = dump(fz, 'FROZEN.json'); open(H / 'FROZEN.sha256', 'w').write(h + '  FROZEN.json\n'); print(pick, h)
elif cmd == 'valid':
    fz = json.load(open(H / 'FROZEN.json')); g = fz['frozen_grid']
    res, series, bench, b, R = run_all(VALID[1], VALID[0], VALID[1])
    f = res[g]; b0 = bench['0050']
    def judge(s):
        return {'sharpe_ge_0050': bool(s['sharpe'] >= b0['sharpe']), 'mdd_shallower_8pp': bool(s['mdd_pct'] - b0['mdd_pct'] >= 8.0), 'cagr_ge_60pct_of_0050': bool(s['cagr_pct'] >= 0.6 * b0['cagr_pct'])}
    J = {t: judge(f[t]) for t in ['close', 'open', 'close_cost_x2']}
    pc = all(J['close'].values()); pall = all(all(v.values()) for v in J.values())
    verdict = '穩健通過' if pall else ('勉強通過（只有 close 過）' if pc else '不通過')
    # 與 SURGE
    sg = L.surge_returns(); r = series[g]
    j = pd.concat([r, sg, b], axis=1, keys=['s120', 'surge', 'e50']).dropna()
    m = pd.DataFrame({c: L.monthly(j[c]) for c in j})
    combo = 0.5 * j.s120 + 0.5 * j.surge
    def seg(lo, hi):
        x = j[(j.index >= lo) & (j.index <= hi)]
        return {c: {'total_pct': round(100 * ((1 + x[c]).prod() - 1), 2), 'mdd_pct': L.stats(x[c])['mdd_pct']} for c in x}
    surge = {'overlap': [str(j.index[0].date()), str(j.index[-1].date())], 'daily_corr': round(float(j.s120.corr(j.surge)), 3), 'monthly_corr': round(float(m.s120.corr(m.surge)), 3),
             'daily_corr_0050_vs_surge': round(float(j.e50.corr(j.surge)), 3), 'monthly_corr_0050_vs_surge': round(float(m.e50.corr(m.surge)), 3),
             'daily_corr_s120_vs_0050': round(float(j.s120.corr(j.e50)), 3),
             'stats_same_window': {'s120': L.stats(j.s120), 'surge': L.stats(j.surge), '0050': L.stats(j.e50), 'half_half_daily_rebal': L.stats(combo), 'half_surge_half_0050': L.stats(0.5 * j.surge + 0.5 * j.e50)},
             'surge_bear_2022': seg('2022-01-01', '2022-12-31'), 'surge_bear_2024-07_2025-04': seg('2024-07-01', '2025-04-30'),
             'all_grids_corr_with_surge_daily_monthly': {k: [round(float(pd.concat([v, sg], axis=1).dropna().corr().iloc[0, 1]), 3),
                 round(float(pd.concat([L.monthly(v[v.index <= j.index[-1]]), L.monthly(sg[sg.index >= VALID[0]])], axis=1).dropna().corr().iloc[0, 1]), 3)] for k, v in series.items()}}
    dump({'period': list(VALID), 'frozen_grid': g, 'verdict': verdict, 'judgement': J, 'benchmark_0050': b0, 'frozen': f, 'vs_surge(descriptive)': surge,
          'other_grids(descriptive_only)': {k: v for k, v in res.items() if k != g}, 'buy_and_hold_tr_no_cost': bench,
          'prereg_sha256': fz['prereg_sha256'], 'frozen_sha256': open(H / 'FROZEN.sha256').read().split()[0]}, 'results.json')
    r.to_csv(H / 'frozen_daily_returns_valid.csv', header=['ret'])
    print(verdict, J); print(g, f['close']); print('0050', b0); print(json.dumps(surge, ensure_ascii=False, indent=1))
    for k, o in res.items(): print(k, {x: o['close'][x] for x in ['cagr_pct', 'sharpe', 'mdd_pct']}, o['close']['yearly_pct'])
