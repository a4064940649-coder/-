#!/usr/bin/env python3
"""S113 第 0 步（PREREG 之前，不算任何報酬）：資料驗收、時點、訊號檔數與比率分布。輸出 data_check.json。python3 -I -B data_check.py"""
import json, resource, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s113lib as L

H = Path(__file__).resolve().parent
P = L.load()
dc = {}
dc['timing'] = ('三大法人買賣超（證交所 T86）在交易日收盤後才公布：訊號日 t 用到 t 日（含）的投信買賣超，最早 t+1 開盤進場。'
                '本研究所有訊號只用 t 日收盤（含）以前的資料：投信買賣超、成交金額、60 日均成交值、收盤價、全額交割名單；進場日開盤是否漲停用 t+1 當日開盤價判斷（開盤後才知道，實務上掛漲停價買不到即放棄）。')
dc['sources'] = dict(daily='raw/tsd_extra/daily（官方日 K，上市，四碼 [1-9]xxx）', inst='raw/tsd_extra/inst_twse（T86 逐股，單位股）',
                     fulldelivery='raw/tsd_extra/fulldelivery_twse', exright='raw/twt49u（cslib.exright_fix_chg）', reduce='raw/twse_reduce（cslib.reduce_fix_chg）',
                     e50='raw/e50_tr_official/etf_0050_tr.csv（官方含息）')
dc['panel'] = dict(days=P.T, stocks=P.N, first=str(P.IDX[0].date()), last=str(P.IDX[-1].date()), e50_last=P.e50_last,
                   exright_info=P.exright_info, reduce_info=P.reduce_info, bad_ret_cells=P.bad_ret)
dset, iset = set(P.IDX), set(P.INST_DAYS)
dc['calendar'] = dict(inst_days=len(iset), daily_days_without_inst=[str(d.date()) for d in sorted(dset - iset)],
                      inst_days_not_in_daily=[str(d.date()) for d in sorted(iset - dset)])
cov = {}
for y in range(2015, 2027):
    m = (P.IDX.year == y)
    liq = (P.V60[m] >= L.MIN_V60) & P.has[m] & (P.C[m] >= L.MIN_PX) & P.not91[None, :]
    cov[y] = dict(liq_cells=int(liq.sum()), inst_row_share=float(P.TRROW[m][liq].mean()), trust_nonzero_share=float((P.TR[m][liq] != 0).mean()),
                  trust_buy_share=float((P.TR[m][liq] > 0).mean()))
dc['inst_coverage_in_liquid_pool_by_year'] = cov
S = L.signal_table(P)
S['y'] = S['sig_date'].dt.year
dc['signals_by_year_all_ratio'] = {int(k): int(v) for k, v in S.groupby('y').size().items()}
dc['signals_by_year_ratio_ge'] = {f'{x:.2f}': {int(k): int(v) for k, v in S[S['ratio'] >= x].groupby('y').size().items()} for x in L.GRID_X}
qs = (0.1, 0.25, 0.5, 0.75, 0.9, 0.95)
dc['ratio_quantiles_train_signals'] = {str(q): float(S.loc[(S['sig_date'] < '2022-01-01'), 'ratio'].quantile(q)) for q in qs}
dc['note_period'] = '訓練＝進場日 2016-01-01～2021-12-31；驗證＝進場日 2022-01-01～2026-10-31（出場最晚可到 2026-11）。2015 年只當 60 日回看。'
dc['prior_overlap_warning'] = ('w1_trust_first_buy_small（2022～2026，市值 < 150 億、持有到投信連 3 賣或 60 日、門檻 0.1% 股數）已看過相近規則在 2022～2026 的結果'
                               '（驗證 −4.77%／筆）；本題驗證期與其樣本重疊，驗證期不是盲的。2016～2021 的投信逐股資料本研究中心過去沒用過（S22 只找到 2021-10 起）。')
dc['limits'] = ['處置股名單 2021-09 起才有，本題不排除處置股（與訓練期一致起見）。', '下市股：tsd daily 含下市前的日 K；持有中下市以最後成交收盤平倉。',
                '投信買超金額用「股數 × 當日收盤」近似（T86 沒有金額）。', '0050 官方含息到 ' + P.e50_last + '，組合比較期在此之前結束。']
dc['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
json.dump(dc, open(H / 'data_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(dc, ensure_ascii=False, indent=1, default=str)[:6000])
