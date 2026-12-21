#!/usr/bin/env python3
"""MON（D-225 補充）：2314 在 2016-10-12 訊號日的名次核對。**尚未執行、尚未測試；須總監另行准許才跑**（會以真實輸入呼叫引擎的載入與分數函式；
不呼叫模擬、不產生淨值、不算績效；預估 1 分鐘內、峰值約 1.8 GB）。
背景：HOLIDAY_GATE_CHECK.json 顯示，四筆缺口裡只有 2314 在 2016-10-12 的「站上 60 日均線」判定會因更正而由不過變成過（20 日漲幅仍不過，所以它自己不會被買）。
  它若進了「過均線者依分數排序」的前 10 名，會擠掉第 10 名（可能少買一檔）；若進了前 20 名，會擠掉第 20 名（可能多賣一檔）。本程式只回答：它排第幾。
做法：照 forward_entry.py（鎖定版；H1 已證明與正式結果逐位元相同）的覆寫順序載入面板與分數，取 2016-09 營收月那一列，
  印出：2314 是否在股池且有分數、現行是否過均線、「過均線者中分數高於 2314 的家數」。不印任何價格、報酬或淨值。
判讀：家數 ≥ 20 → 完全無影響；10～19 → 續抱名單第 20 名被擠出（再看該檔當時是否持有）；< 10 → 買進名單可能少一檔。
用法：python3 -I -B holiday_rank_check_2314.py <歷史重播組好的輸入目錄（止日 2026-10-22）> <全新快取目錄> <輸出 json>"""
import sys, os, json
from pathlib import Path
for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_k] = '1'
for _k in [k for k in os.environ if k.startswith('GIT_')]:
    del os.environ[_k]
INP, CACHE, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
assert not CACHE.exists(); CACHE.mkdir(parents=True)
AG = Path(__file__).resolve().parents[1]
import numpy as np, pandas as pd
sys.dont_write_bytecode = True; sys.pycache_prefix = str(CACHE / '_no_bytecode')
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
for m, a in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'), (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(m, a, CACHE)
cslib.END = pd.Timestamp('2026-10-22'); stlib.START = pd.Timestamp('2015-07-01')
cslib.RAW = INP / 'daily_repo'; cslib.TWT49U_DIR = INP / 'twt49u' / 'twse-exright'; cslib.REDUCE_CSV = INP / 'twse_reduce_events.csv'
cslib.REV_DEADLINE_DIR = INP / 'rev_deadline'; cslib.E50_OFFICIAL_CSV = INP / 'etf_0050_tr.csv'; cslib.TWII_CSV = str(INP / 'taiex_twii.csv'); stlib.REV_CSV = str(INP / 'tw_revenue.csv')
cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True; cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV
P = s19lib.load()
s19lib.e50_fix_suspension(P)
INNOV, _ = s4lib.innov_panel(P)
U = stlib.universe(P, 'twse') & ~INNOV
S, _ = s19lib.rev_std(P)
m = pd.Period('2016-09', 'M'); av = s19lib.a10_rows(P, [m]); k = int(av[m])
s = cslib.ins15_mask_row(P, m, k, S.loc[m].to_numpy())
j = P.ci['2314']; fin = U[k] & np.isfinite(s); ok_ma = fin & P.F_MA60[k]
res = dict(signal_day=str(P.IDX[k].date()), expect_signal_day='2016-10-12', code='2314', in_universe=bool(U[k, j]), has_score=bool(np.isfinite(s[j])),
           passes_MA60_as_engine_has_it=bool(P.F_MA60[k, j]), n_pass_MA60=int(ok_ma.sum()), expect_n_pass_MA60=167,
           n_MA60_passers_with_score_above_2314=(int((s[ok_ma] > s[j]).sum()) if np.isfinite(s[j]) else None),
           n_MA60_passers_with_score_equal_2314=(int((s[ok_ma] == s[j]).sum()) if np.isfinite(s[j]) else None))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(res, ensure_ascii=False))
