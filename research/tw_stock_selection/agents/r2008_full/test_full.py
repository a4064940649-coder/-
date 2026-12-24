#!/usr/bin/env python3
"""R2008-FULL 單元測試（不算任何報酬；合成序列與門禁）。nice -n 19 python3 -I -B test_full.py"""
import sys, json, tempfile, shutil
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import fulllib as F                                     # noqa: E402
R = F.R
OK = []


def check(name, cond):
    OK.append((name, bool(cond)))
    print('PASS' if cond else 'FAIL', name, flush=True)


def refuses(f, *a, **k):
    try:
        f(*a, **k); return False
    except F.Refuse:
        return True


# 依賴鎖
check('R2008 依賴鎖：CODE.sha256＝9685ff718c2f…、10 檔逐檔、DEPS＝831daf6a…', F.check_r2008_lock())
check('PREREG 未定版（PREREG_SHA＝None）→ 正式步驟拒跑', refuses(F.check_prereg))
_ps = F.PREREG_SHA; F.PREREG_SHA = '0' * 64
check('PREREG 雜湊不符 → 拒跑（定版後用）', refuses(F.check_prereg)); F.PREREG_SHA = _ps
check('C3：R2008 DEV_RESULTS.json 雜湊＝afb385d5… 才載入', F.load_r2008_dev()['table'].keys() >= set(R.CELLS))
_d = F.R2008_DEV_RESULTS_SHA; F.R2008_DEV_RESULTS_SHA = '0' * 64
check('C3：DEV_RESULTS 雜湊不符 → 拒跑', refuses(F.load_r2008_dev)); F.R2008_DEV_RESULTS_SHA = _d
check('C7：帳本沒有唯一的 R2008-FULL 列 → 拒跑（現況未入帳）', refuses(F.check_ledger) or len(F.check_ledger()) == 3)
_t = F.TOPIC; F.TOPIC = 'NO-SUCH-TOPIC-XYZ'
check('C7：題目代號不在帳本 → 拒跑', refuses(F.check_ledger)); F.TOPIC = _t
check('（丁）check_deps 只放行 CODE.sha256 列出的檔名', 'agents/r2008_full/full.py' in F.code_listed(H / 'CODE.sha256', 'agents/r2008_full/')
      and 'agents/r2008_redo/r2008lib.py' in F.code_listed(F.R2D / 'CODE.sha256', 'agents/r2008_redo/')
      and not any(x.endswith('PREREG.txt') for x in F.code_listed(H / 'CODE.sha256', 'agents/r2008_full/')))
import types
_m = types.ModuleType('zz_unlisted'); _m.__file__ = str(H / 'zz_unlisted.py'); sys.modules['zz_unlisted'] = _m
check('（丁）目錄內未列在 CODE.sha256 的模組 → 拒跑', refuses(F.check_deps)); del sys.modules['zz_unlisted']
check('（丁）正常載入時 check_deps 通過', isinstance(F.check_deps(), str))
check('（七）整股邊界常數 ODD＝2020-10-26', F.ODD == pd.Timestamp('2020-10-26'))
nv3 = pd.Series(np.exp(np.linspace(0, 1, 5)), index=pd.DatetimeIndex(['2012-12-28', '2013-06-28', '2018-12-28', '2019-06-28', '2026-10-22']))
sg = F.seg3_cagr(nv3)
check('三段年化：各段自段前最後一日起算；不足兩點為 None', set(sg) == {'y2008_2012', 'y2013_2018', 'y2019_2026'} and sg['y2008_2012'] is None and sg['y2013_2018'] is not None and sg['y2019_2026'] is not None)
check('Q4 依 D-376 ④ 寫死為乙（前一半、後一半）', F.Q4_PLAN == '乙')
check('K6 程式不含禁讀路徑字串', not R.grep_forbidden([H / f for f in ('fulllib.py', 'full.py', 'capcheck_full.py', 'test_full.py')]))
check('沿用 R2008 的 36 格、鄰格、判定路徑 12 條、主跑 200 萬位移 0', len(R.CELLS) == 36 and R.CURRENT == 'A1-B1-C3-D1' and len(R.JUDGE_PATHS) == 12 and R.MAIN == (2e6, 0)
      and sorted(R.neighbors('A1-B1-C3-D1')) == sorted(['A2-B1-C3-D1', 'A3-B1-C3-D1', 'A1-B2-C3-D1', 'A1-B1-C2-D1', 'A1-B1-C3-D2']))

# RUN_LOG 與結果檔
tmp = Path(tempfile.mkdtemp()); lg = tmp / 'RUN_LOG.jsonl'
F.run_log_start('x', log=lg)
check('RUN_LOG：有開始沒結束 → 拒跑', refuses(F.run_log_start, 'x', log=lg))
F.run_log_end('x', [lg], log=lg)
check('RUN_LOG：已完成 → 拒跑；結束列可讀', refuses(F.run_log_start, 'x', log=lg) and 'RUN_LOG.jsonl' in F.run_log_end_of('x', log=lg))
(tmp / 'A.json').write_text('{}')
check('結果檔已存在 → 拒跑', refuses(F.refuse_if_exists, tmp / 'A.json'))
shutil.rmtree(tmp)

# Q4 兩案的分段
ix = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])[1:]   # 實際交易日（報酬日：2008-01-02 的下一日起）
m = F.seg_masks(ix, '甲')
check('Q4 甲：三段互斥、合起來等於全期；第一段終於 2012-12-28、第二段起於 2013-01-02 終於 2018-12-28、第三段起於 2019-01-02',
      len(m) == 3 and int(sum(x.sum() for x in m)) == len(ix) and not (m[0] & m[1]).any() and not (m[1] & m[2]).any()
      and ix[m[0]][-1] <= pd.Timestamp('2012-12-28') and ix[m[1]][0] >= pd.Timestamp('2013-01-02') and ix[m[1]][-1] <= pd.Timestamp('2018-12-28')
      and ix[m[2]][0] >= pd.Timestamp('2019-01-02'))
m2 = F.seg_masks(ix, '乙')
check('Q4 乙：前一半與後一半（h＝len//2）', len(m2) == 2 and int(m2[0].sum()) == len(ix) // 2 and int(m2[1].sum()) == len(ix) - len(ix) // 2 and not (m2[0] & m2[1]).any())
check('Q4 通過：各段都 > 0 才過', F.q4_pass([0.1, 0.2, 0.01]) and not F.q4_pass([0.1, -0.01, 0.3]) and not F.q4_pass([0.0, 0.1]))
g = np.random.default_rng(3)
r = pd.Series(g.normal(0.001, 0.01, len(ix)), index=ix); rb = pd.Series(g.normal(0.0005, 0.01, len(ix)), index=ix)
ss = F.seg_s(r, rb, '甲')
check('分段 s＝R.s_stat 在各段遮罩上', all(abs(a - R.s_stat(r[mm], rb[mm])) < 1e-12 for a, mm in zip(ss, m)))
nav = pd.Series(np.r_[100.0, 110.0, 121.0, 133.1], index=pd.DatetimeIndex(['2008-12-31', '2009-12-31', '2010-12-31', '2011-06-30']))
yr = F.yearly(nav)
check('逐年報酬：首年自起點、其後年末對年末', abs(yr[2009] - 0.10) < 1e-12 and abs(yr[2010] - 0.10) < 1e-12 and abs(yr[2011] - 0.10) < 1e-12 and 2008 in yr and yr[2008] == 0.0)

# 選格：全期版 Q4 由方案決定
S = {c: 0.3 for c in R.CELLS}; S['_n'] = {c: 12 for c in R.CELLS}
q = {c: True for c in R.CELLS}
X = dict(cells={c: dict(s_median=0.3 + 0.01 * (i == 5), n_pos=12, Q3=True, Q4=True) for i, c in enumerate(R.CELLS)})
X2 = dict(cells={c: dict(s_median=0.3 + 0.01 * (i == 5), n_pos=12, Q3=True, Q4=(i != 5)) for i, c in enumerate(R.CELLS)})
sys.argv = ['full.py', '--dry']
import full as FU                                       # noqa: E402  （--dry 旗標下 import 不執行任何步驟）
a = FU.sel_of(X2, q); b = FU.sel_of(X, q)
check('選格：Q4 不過的格不會被選；Q4 過時選到 s̃ 最高者', a['frozen'] != R.CELLS[5] and b['frozen'] == R.CELLS[5])
q5 = dict(q); q5[R.CELLS[5]] = False
check('K7：容量不可執行的格不會被選', FU.sel_of(X, q5)['frozen'] != R.CELLS[5])
q0 = {c: False for c in R.CELLS}
s36 = FU.sel_of(X, q0)
check('（乙）36 格全被標 → TOP＝無，36 格照列', s36['frozen'] is None and len(s36['table']) == 36)
xm = dict(tag='N0', dry=False, PREREG_sha256=F.PREREG_SHA, provenance=dict(div='N0'), cells={c: dict(paths={str(i): 0 for i in range(12)}) for c in R.CELLS})
check('C6：part 檔 tag、除權息版本、PREREG、乾跑旗標、路徑數核對', not refuses(FU.check_part_meta, xm, 'N0', False)
      and refuses(FU.check_part_meta, xm, 'MASK', False) and refuses(FU.check_part_meta, xm, 'N0', True)
      and refuses(FU.check_part_meta, dict(xm, provenance=dict(div='U1')), 'N0', False) and refuses(FU.check_part_meta, dict(xm, PREREG_sha256='x'), 'N0', False))
nv = pd.Series([1.0, 1.2, 0.9, 1.3], index=pd.DatetimeIndex(['2008-01-02', '2008-06-02', '2008-12-01', '2009-06-01']))
dd = FU.dd_dates(nv)
check('最大回撤與高點、低點、收復日期', abs(dd['mdd'] - (0.9 / 1.2 - 1)) < 1e-12 and dd['peak'] == '2008-06-02' and dd['trough'] == '2008-12-01' and dd['recovered'] == '2009-06-01')

n_fail = sum(not x for _, x in OK)
print(f'{len(OK) - n_fail}/{len(OK)} passed')
sys.exit(1 if n_fail else 0)
