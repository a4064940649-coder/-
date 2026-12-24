#!/usr/bin/env python3
"""R2008 P 段（PREREG 3.2b；PERIODS.txt CASE=B：**只描述，不判定**）。只跑一次；P_SEG_RESULTS.json 已存在就拒跑。
  python3 -I -B p_seg.py
門禁：K9、PREREG、資料版本、CODE.sha256、DEPS.sha256、FROZEN.txt＋FROZEN.sha256 且 FROZEN、DEV_RESULTS 已 commit（K5）、
  放行檔 RELEASE_p_seg.txt（總監寫入並 commit；MON H1）、RUN_LOG（只跑一次）。延伸面板的除權息修正格數照實記在輸出（S154 面板與 S75 不同，沒有事前值可比）。
面板：S154 延伸面板（scratchpad/s154/cache_ext；PERIODS 第四節 4）＋延伸營收檔（tw_revenue_ext.csv，2003-01 起）；除權息 DIV-U1；股池上市、不含創新板；
  起日 P_START（帳戶在此開張，路徑起點重設；PREREG 3.2b），截斷到 P_END（之後的價格不讀）。營收分數 FIRST_MONTH＝2006-01（3.2b (i)：營收 2003-01＋36 個月）。
  漲跌停：2015-06-01 前 7%（P 段全在此前；2008-10 的 3.5% 不在 P 段）。引擎與選股器同 dev.py（r2008lib.run_cell）。
跑：凍結格（FROZEN）與現行格 G01 各 20 條路徑；成本 ×2 只跑凍結格。
描述項（3.2b P 段判法 ①～④，情況 B 只描述）：
  ① 對全放 0050（CUR）的年化差（245 日口徑），判定路徑中位數與 > 0 的條數；② 對 B-VOL 的 s（σ* 用 FROZEN 值），判定路徑中位數；
  ③ 主跑最大回撤與 0050 最大回撤；④ 成本 ×2 下 ① 的中位數。
必寫句子（PERIODS 第七節）：「P 段的行情已被 S154 用現行規則看過，不是乾淨的樣本外。」；「2006-01 以前」一列寫「無」。"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

OUT = H / 'P_SEG_RESULTS.json'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods()
R.check_prereg(); R.check_data(); R.check_code()
FZ = R.read_frozen()
for f in ('FROZEN.txt', 'DEV_RESULTS.json'):
    if not R.committed(H / f):
        raise R.Refuse(f'K5：{f} 尚未 commit')
REL = R.require_release('p_seg', frozen_sha=FZ['sha256'])['DECISION']
if OUT.exists():
    raise R.Refuse('P_SEG_RESULTS.json 已存在：只跑一次')
assert PER.CASE == 'B' and PER.P_UNIVERSE == '上市'
if FZ['frozen'] is None:
    OUT.write_text(json.dumps(dict(frozen=None, note='凍結「無」：P 段不跑', release=REL), ensure_ascii=False, indent=1))
    print('frozen 無：P 段不跑'); sys.exit(0)

# ---------------------------------------------------------------- 延伸面板（同 agents/s154_long_horizon/run_ext.py 的 load()，只換起日與除權息目錄）
sys.path.insert(0, str(R.AG / 'long_tool')); sys.path.insert(0, str(R.AG / 'long_s17'))
import longtool as T                                    # noqa: E402  （不呼叫 T.panel()）
from longtool import K, cslib                           # noqa: E402
import s17long as SL                                    # noqa: E402
stlib = K.stlib
EXT = R.SCR / 's154' / 'cache_ext'
cslib.TWT49U_DIR = R.DIV_U1_DIR
R._LOADED['div'] = 'U1（S154 延伸面板）'
cslib.E50_SOURCE = R.AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
K.R.point_cache(EXT); stlib.START = pd.Timestamp(PER.P_START)
assert cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK
R.check_deps()
R.run_log_start('p_seg')
P0 = K.s20lib.load()
EXR = dict(P0.exright_info or {})
R._LOADED['exright_info'] = EXR
INNOV, _ = K.s4lib.innov_panel(P0)
U0 = stlib.universe(P0, 'twse') & ~INNOV
K.s17lib.e50_fix_suspension(P0)
assert str(P0.IDX[P0.t0].date()) == PER.P_START
cut = int(np.searchsorted(P0.IDX.values, np.datetime64('2015-06-01'), side='left'))
u7, d7 = T._limits(P0.REF[:cut], 0.07, 0.07)
P0.LIMUP = P0.LIMUP.copy(); P0.LIMDN = P0.LIMDN.copy(); P0.LIMUP[:cut] = u7; P0.LIMDN[:cut] = d7
T._STATE['t_e50o'] = int(np.searchsorted(P0.IDX.values, np.datetime64('2015-01-05'), side='left'))
REV0 = stlib.REV_CSV
stlib.REV_CSV = str(EXT / 'tw_revenue_ext.csv')
assert R.sha(stlib.REV_CSV) == R.DATA_FILES['S154 tw_revenue_ext.csv'][1]
K.FIRST_MONTH = '2006-01'; SL.FIRST_MONTH = pd.Period('2006-01', 'M')
try:
    F, RT = K.surge(P0, 'B2')
    Z, _F = R.scores(P0, 'B2')
finally:
    stlib.REV_CSV = REV0
del F, _F; gc.collect()
P, U = R.truncate(P0, U0, PER.P_END)
assert P.IDX[P.t0] == pd.Timestamp(PER.P_START) and P.IDX[-1] == pd.Timestamp(PER.P_END)
B = R.benchlib()
e50 = pd.Series(P.E50, index=P.IDX).loc[PER.P_START:PER.P_END]
D = B._truncate_data(B.Data(start=pd.Timestamp(PER.P_START)), pd.Timestamp(PER.P_END))
bv = B.b_vol(D, FZ['sigma_star'])
bvn = bv['nav'].reindex(bv.index.union(e50.index)).ffill().reindex(e50.index)
rb = R.logret(bvn)


def stats(cell, cost='strict'):
    out = {}
    for cap, s in R.PATHS:
        r = R.run_cell(T, P, U, Z, cell, cap, s, RT=RT, cost=cost)
        n = r.nav.loc[PER.P_START:PER.P_END]
        out[R.pkey(cap, s)] = dict(cagr=R.cagr245(n), cagr_0050=R.cagr245(e50), diff_vs_cur=R.cagr245(n) - R.cagr245(e50),
                                   s_vs_bvol=R.s_stat(R.logret(n), rb.reindex(R.logret(n).index)), mdd=R.mdd(n), mdd_0050=R.mdd(e50))
        del r; gc.collect()
    jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
    return dict(paths=out, diff_median=float(np.median([out[k]['diff_vs_cur'] for k in jp])), n_pos=int(sum(out[k]['diff_vs_cur'] > 0 for k in jp)),
                s_median=float(np.median([out[k]['s_vs_bvol'] for k in jp])), mdd_main=out[R.pkey(*R.MAIN)]['mdd'], mdd_0050=out[R.pkey(*R.MAIN)]['mdd_0050'])


res = dict(case='B（只描述，不判定）', release=REL, provenance=R.provenance(), exright_info_ext_panel=EXR, PERIODS_sha256=PER.sha256, FROZEN_sha256=FZ['sha256'], frozen=FZ['frozen'], window=[PER.P_START, PER.P_END],
           must_say=['P 段的行情已被 S154 用現行規則看過，不是乾淨的樣本外。', '「2006-01 以前」：無（本 P 段沒有 2006-01 以前的部分）。'],
           frozen_cell=stats(FZ['frozen']), current_G01=(stats(R.CURRENT) if FZ['frozen'] != R.CURRENT else '凍結格即現行格'),
           frozen_cost_x2=stats(FZ['frozen'], cost='x2'))
res['describe'] = {'①_diff_vs_CUR_median': res['frozen_cell']['diff_median'], '①_n_pos_of_12': res['frozen_cell']['n_pos'],
                   '②_s_vs_BVOL_median': res['frozen_cell']['s_median'], '③_mdd_main_vs_0050': [res['frozen_cell']['mdd_main'], res['frozen_cell']['mdd_0050']],
                   '④_cost_x2_diff_median': res['frozen_cost_x2']['diff_median']}
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
R.run_log_end('p_seg', [OUT])
print('wrote', OUT)
