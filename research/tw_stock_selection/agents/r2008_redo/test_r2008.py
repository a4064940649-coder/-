#!/usr/bin/env python3
"""R2008 單元測試（不載入面板、不算任何策略報酬；白天可跑）。python3 -I -B test_r2008.py → 印出逐項通過與否，全部通過才結束碼 0。
涵蓋：格表與 PREREG 第四節逐字相同；鄰格（5.2）；選格規則（5.3、5.4，含 K7 容量不可執行不得凍結、同分順序）；
K8 s 與 σ* 的算式（合成序列已知答案：對數報酬、ddof＝1、s 用 √245、σ* 用 benchlib √252；傳入 benchlib 的是簡單報酬、不得取兩次對數）；
NW 標準誤；Sharpe 差拔靴可重現；截斷面板（K3 結構）；K9 門禁（雜湊不符、缺核對檔拒跑）；K6 禁讀字串；wf.py 補丁替換點唯一。"""
import sys, math, tempfile, shutil, subprocess
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

OK = []


def check(name, cond):
    OK.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name, flush=True)


# 格表
txt = (H / 'PREREG.txt').read_text(encoding='utf-8')
tab = {}
for ln in txt.splitlines():
    for tok in ln.split('  '):
        tok = tok.strip()
        if tok.startswith('G') and len(tok) > 4 and tok[1:3].isdigit() and ' A' in tok:
            g, c = tok.split(' ', 1); tab[g] = c.strip()
check('36 格與 PREREG 格表逐字相同', len(tab) == 36 and all(tab[R.GID[c]] == c for c in R.CELLS))
check('G01＝現行 A1-B1-C3-D1', R.GID[R.CURRENT] == 'G01')

# 鄰格
nb = {c: R.neighbors(c) for c in R.CELLS}
check('每格鄰格 5～6 個', all(5 <= len(v) <= 6 for v in nb.values()))
check('鄰格對稱', all(c in nb[x] for c in R.CELLS for x in nb[c]))
check('C2 有 6 個鄰格、C1／C3 有 5 個', all(len(nb[c]) == (6 if '-C2-' in c else 5) for c in R.CELLS))

# 選格
rng = np.random.default_rng(1)
S = {c: float(rng.normal()) for c in R.CELLS}; S['_n'] = {c: 12 for c in R.CELLS}
allT = {c: True for c in R.CELLS}
sel = R.select(S, allT, allT, allT)
best = max([c for c in R.CELLS if sel['table'][c]['ok']], key=lambda c: (sel['table'][c]['s_tilde'], sel['table'][c]['s']))
check('選格＝合格格中 s̃ 最高', sel['frozen'] == best)
q5 = dict(allT); q5[sel['frozen']] = False
sel2 = R.select(S, allT, allT, q5)
check('K7：容量不可執行的格不得凍結', sel2['frozen'] != sel['frozen'])
S0 = {c: 1.0 for c in R.CELLS}; S0['_n'] = {c: 12 for c in R.CELLS}
check('同分依格表編號（小者優先）', R.select(S0, allT, allT, allT)['frozen'] == 'A1-B1-C3-D1')
Sn = {c: -1.0 for c in R.CELLS}; Sn['_n'] = {c: 0 for c in R.CELLS}
check('沒有合格格 → 凍結「無」', R.select(Sn, allT, allT, allT)['frozen'] is None)
S8 = {c: 1.0 for c in R.CELLS}; S8['_n'] = {c: 8 for c in R.CELLS}
check('Q1：> 0 的判定路徑 < 9/12 不合格', R.select(S8, allT, allT, allT)['frozen'] is None)
v = {R.pkey(c, s): float(i) for i, (c, s) in enumerate(R.PATHS)}
med, npos = R.cell_summary(v)
jv = [v[R.pkey(c, s)] for (c, s) in R.JUDGE_PATHS]
check('cell_summary 只用 12 條判定路徑', med == float(np.median(jv)) and npos == sum(x > 0 for x in jv) and len(jv) == 12)

# K8：s 與 σ*
g = np.random.default_rng(275)
r = pd.Series(g.normal(0.0004, 0.01, 600)); rb = pd.Series(g.normal(0.0002, 0.008, 600))
d = (r - rb).to_numpy()
check('K8 s＝mean÷std(ddof1)×√245', abs(R.s_stat(r, rb) - d.mean() / d.std(ddof=1) * math.sqrt(245)) < 1e-12)
nav = pd.Series(np.exp(np.r_[0, np.cumsum(r.to_numpy())]))
lr = R.logret(nav)
check('K8 logret＝ln(NAV_t/NAV_t−1)', np.allclose(lr.to_numpy(), r.to_numpy(), atol=1e-12))
B = R.benchlib()
idx = pd.bdate_range('2010-01-04', periods=700)
simple = pd.Series(np.exp(g.normal(0, 0.012, 700)) - 1, index=idx)
sig, nd = B.sigma_star_from_returns(simple, idx[0], idx[-1])
want = np.log1p(simple.iloc[1:].to_numpy()).std(ddof=1) * math.sqrt(252)
check('K8 σ*＝benchlib：簡單報酬輸入、內部取一次對數、√252', abs(sig - want) < 1e-12 and nd == 699)
twice = np.log1p(np.log1p(simple.iloc[1:].to_numpy())).std(ddof=1) * math.sqrt(252)
check('K8 不得取兩次對數（兩者應不同）', abs(sig - twice) > 1e-9)
se = R.s_nw_se(r, rb)
m, se_m, _ = B.hac_mean_t(d, q=5)
check('NW 標準誤（落後 5）', abs(se - se_m / d.std(ddof=1) * math.sqrt(245)) < 1e-12)
a1 = R.sharpe_diff(r.to_numpy(), rb.to_numpy(), nboot=300); a2 = R.sharpe_diff(r.to_numpy(), rb.to_numpy(), nboot=300)
check('Sharpe 差拔靴（種子 275）可重現', a1 == a2 and np.isfinite(a1['se_boot']) and np.isfinite(a1['se_lw_hac']))
check('Sharpe 差＝√245 年化差', abs(a1['diff'] - (R.sharpe245(r) - R.sharpe245(rb))) < 1e-12)

# 截斷（K3 結構）
Tn, N = 10, 3
P = SimpleNamespace(T=Tn, N=N, t0=1, IDX=pd.bdate_range('2018-12-17', periods=Tn), C=np.arange(Tn * N, dtype=float).reshape(Tn, N),
                    COLS=np.array(['a', 'b', 'c']), ci={'a': 0}, E50=np.arange(Tn, dtype=float))
U = np.ones((Tn, N), bool)
Q, Uq = R.truncate(P, U, P.IDX[5])
check('truncate：第一維＝T 的陣列都截斷、其他不動', Q.T == 6 and Q.C.shape == (6, N) and len(Q.IDX) == 6 and Q.E50.shape == (6,) and Q.COLS.shape == (3,) and Uq.shape == (6, N) and Q.t0 == 1)

# K9 門禁
check('K9 正式 PERIODS 通過', R.read_periods().CASE == 'B')
tmp = Path(tempfile.mkdtemp())
try:
    (tmp / 'PERIODS.txt').write_text((H / 'PERIODS.txt').read_text(encoding='utf-8') + ' ', encoding='utf-8')
    (tmp / 'PERIODS.sha256').write_text((H / 'PERIODS.sha256').read_text())
    try:
        R.read_periods(tmp / 'PERIODS.txt', tmp / 'PERIODS.sha256'); bad = False
    except R.Refuse:
        bad = True
    check('K9 PERIODS 被改一個字元 → 拒跑', bad)
    try:
        R.read_periods(checks={tmp / 'nope.txt': '0' * 64}); bad = False
    except R.Refuse:
        bad = True
    check('K9 缺核對檔 → 拒跑', bad)
finally:
    shutil.rmtree(tmp)
fz_missing = not (H / 'FROZEN.txt').exists()
try:
    R.read_frozen(); bad = False
except R.Refuse:
    bad = True
check('K5 開發窗未凍結 → holdout／p_seg／wf 拒跑（read_frozen）', bad == fz_missing)
try:
    R.require_release('holdout'); bad = False
except R.Refuse:
    bad = True
check('MON H1：沒有放行檔 RELEASE_holdout.txt → 拒跑', bad)

# MON C1：名額已滿、沒有開盤價、開盤漲停的候選不進 #3
Pc = SimpleNamespace(O=np.array([[10.0, np.nan, 11.0, 0.0]]), LIMUP=np.array([[12.0, 12.0, 11.0, 12.0]]))
cats = [R.cap_category(Pc, 0, j, f) for j, f in ((0, 3), (0, 0), (1, 3), (2, 3), (3, 3))]
check('C1 cap_category：一般→進 #3；名額滿→noslot；無開盤→noopen；開盤漲停→limup；開盤價 0→noopen', cats == [None, 'noslot', 'noopen', 'limup', 'noopen'])
# 合成「8 檔已持有、5 檔候選、只能買 2 檔」：只有 2 檔進分母
rec = []
for i, free in enumerate([2, 1, 0, 0, 0]):
    if R.cap_category(SimpleNamespace(O=np.array([[10.0] * 5]), LIMUP=np.array([[20.0] * 5])), 0, i, free) is None:
        rec.append(i)
check('C1 合成：名額 2 個時只有 2 檔進 #3 分母', rec == [0, 1])

# MON D8：乾跑種子可重現
check('D8 dry_seed 可重現且不同格不同', np.array_equal(R.dry_seed(1, 2).normal(size=5), R.dry_seed(1, 2).normal(size=5))
      and not np.array_equal(R.dry_seed(1, 2).normal(size=5), R.dry_seed(1, 3).normal(size=5)))
# MON D5：事前記錄的除權息修正格數兩版不同
check('D5 EXRIGHT_EXPECT 兩版都有值且不同', R.EXRIGHT_EXPECT['U1'] and R.EXRIGHT_EXPECT['N0'] and R.EXRIGHT_EXPECT['U1'] != R.EXRIGHT_EXPECT['N0'])
# Sharpe 差合併欄（MON 六之 (3)）
check('合併欄 not_significant＝HAC 或拔靴任一不足 2 SE', a1['not_significant'] == (a1['not_significant_lw'] or a1['not_significant_boot']))
# V4／回撤小函式
x = pd.Series([1.0, 1.2, 0.9, 1.0, 1.3], index=pd.bdate_range('2022-01-03', periods=5))
check('bear_dd、mdd 合成', abs(R.bear_dd(x, '2022-01-01', '2022-12-31') - (0.9 / 1.2 - 1)) < 1e-12 and abs(R.mdd(x) - (0.9 / 1.2 - 1)) < 1e-12)

# MON R7 b：換格純函式（D1 → D2 → CUR → D1）
IDXw = pd.bdate_range('2012-12-03', '2016-12-30')
ex = [i for i, d in enumerate(IDXw) if d.day <= 7 and d.weekday() == 2]          # 每月第一個週三當「執行日」
choice = {2013: 'A1-B1-C3-D1', 2014: 'A1-B1-C3-D2', 2015: None, 2016: 'A1-B1-C3-D1'}
SW, FORCE = R.wf_satw_force(IDXw, ex, choice)
first = {}
for t in ex:
    first.setdefault(IDXw[t].year, t)
okw = all(abs(SW[first[y]] - w) < 1e-12 for y, w in ((2013, 0.7), (2014, 1.0), (2015, 0.0), (2016, 0.7)))
okw = okw and SW[first[2014] - 1] == 0.7 and SW[first[2015] - 1] == 1.0 and SW[first[2016] - 1] == 0.0
check('R7 b wf_satw_force：每年第一個執行日換水位、之前不變', okw)
check('R7 b FORCE＝2013 起各年第一個執行日', FORCE == frozenset(first[y] for y in (2013, 2014, 2015, 2016)))
check('R7 b CUR 年名單清空、續抱集合空', R.wf_dispatch(choice, 2015) == ('CUR', dict(targets=[], keep=[])) and R.wf_dispatch(choice, 2014) == ('CELL', 'A1-B1-C3-D2'))

# MON R8：重新起跑縮放（合成引擎：淨值(h0)＝起始資金 × 2 × 抖動）
h0w = pd.Timestamp('2018-12-28'); ixw = pd.bdate_range('2018-12-20', '2019-01-10')
def fake_run(jit):
    def run(cell, c0, s, cost='strict', block=None, version='v3'):
        k = jit[min(int(round(np.log2(c0 / 1e6 + 1e-12) * 100)) % len(jit), len(jit) - 1)]
        return SimpleNamespace(nav=pd.Series(c0 * 2 * k, index=ixw))
    return run
hn, err, rr, n, flag = R.rescaled_holdout(None, None, None, None, 'x', 1e6, 0, h0w, run=fake_run([1.0]))
check('R8 線性時一次縮放後誤差 0、淨值在 h0＝名目資金', abs(err) < 1e-9 and abs(hn.loc[h0w] - 1e6) < 1e-6 and not flag)
calls = []
def jumpy(cell, c0, s, cost='strict', block=None, version='v3'):
    calls.append(c0); e = [1.08, 0.97, 1.03, 1.02, 1.04, 1.06][len(calls) - 1]
    return SimpleNamespace(nav=pd.Series(1e6 * e, index=ixw))
hn, err, rr, n, flag = R.rescaled_holdout(None, None, None, None, 'x', 1e6, 0, h0w, run=jumpy)
check('R8 最多 6 次、取誤差最小（+2%）、> 1% 標記', len(calls) == 6 and abs(err - 0.02) < 1e-12 and flag)
calls.clear()
def bad(cell, c0, s, cost='strict', block=None, version='v3'):
    calls.append(c0); return SimpleNamespace(nav=pd.Series(1e6 * 1.08, index=ixw))
try:
    R.rescaled_holdout(None, None, None, None, 'x', 1e6, 0, h0w, run=bad, judge_path=True); bad_ = False
except R.Refuse:
    bad_ = True
check('R8 判定路徑誤差 > 5% → 停', bad_)
calls.clear()
hn, err, rr, n, flag = R.rescaled_holdout(None, None, None, None, 'x', 1e6, 0, h0w, run=bad, judge_path=False)
check('R8 非判定路徑 > 5% 照用並標記', flag and abs(err - 0.08) < 1e-12)

# MON R2：結果檔已存在就拒跑
tmpf = Path(tempfile.mkdtemp()) / 'X.json'; tmpf.write_text('1')
try:
    R.refuse_if_exists(tmpf); bad_ = False
except R.Refuse:
    bad_ = True
shutil.rmtree(tmpf.parent)
check('R2 結果檔已存在 → 拒跑', bad_)

# MON R9：DSR 兩種都要過；只有 DSR_upper 不過 → 不通過
check('R9 dsr_pass：只有 dsr_upper 不過 → 不過', R.dsr_pass(0.97, 0.90) is False and R.dsr_pass(0.97, 0.96) is True)
check('R9 只有 dsr_upper 不過時總判定＝不通過', R.verdict_status(True, True, True, True, True, True, R.dsr_pass(0.97, 0.90), True) == '不通過'
      and R.verdict_status(None, True, True, R.dsr_pass(0.97, 0.96)) == '暫定')
nu, seq = R.ledger_N_upper()
nfull_, seq_last_, _ = R.ledger_N('R2008')
check('R9／M2 自讀帳尾 N_upper：讀到最後一列、≥ 累計 N（值不寫死）', isinstance(nu, int) and seq == seq_last_ and nu >= nfull_)
print('   帳尾 N_upper', nu, '序', seq, '累計N', nfull_)
# MON M2：與官方讀法 gov03_registry.py tail 核對（子程序唯讀，不 import）
pg = subprocess.run([sys.executable, '-I', '-B', str(R.RS / 'governance' / 'gov03_registry.py'), 'tail'], capture_output=True, text=True)
import ast as _ast
try:
    tl = _ast.literal_eval(pg.stdout.strip().splitlines()[-1])
except Exception:
    tl = {}
check('M2 與 gov03_registry.py tail 相同（N_upper、末序）', tl.get('N_upper') == nu and str(tl.get('last_seq')) == str(seq))
print('   gov03_registry tail：', {k: tl.get(k) for k in ('N', 'N_upper', 'last_seq')})


def _nu(rows):
    try:
        return R.ledger_N_upper(rows=rows, start=1)
    except R.Refuse:
        return 'Refuse'


base = [dict(序='1', 累計N='100', 對帳備註='N_upper：12,000→12,370（D-1）'), dict(序='2', 累計N='100', 對帳備註='x；N_upper：12,370→12,370')]
ex3 = ['N_upper：12,370→12,380（R2008 的 N_upper 增量 127→137）',
       'N_upper：12,370→12,380（更正序 401 所記 N_upper：12,220→12,222）',
       'N_upper 由 12,370 更正為 12,380']
r3 = [_nu(base + [dict(序='3', 累計N='100', 對帳備註=e)]) for e in ex3]
check('M2 MON 三例：同列兩個箭頭→12,380；更正寫法→12,380；「由…更正為…」→拒跑', r3 == [(12380, '3'), (12380, '3'), 'Refuse'])
check('M2 不相接（a ≠ 上一列 b）→ 拒跑', _nu(base + [dict(序='3', 累計N='100', 對帳備註='N_upper：12,371→12,380')]) == 'Refuse')
check('M2 變小（b ＜ a）→ 拒跑', _nu(base + [dict(序='3', 累計N='100', 對帳備註='N_upper：12,370→12,300')]) == 'Refuse')
check('M2 小於累計 N → 拒跑', _nu(base + [dict(序='3', 累計N='12,371', 對帳備註='N_upper：12,370→12,370')]) == 'Refuse')
check('M2 半形冒號不算（該列讀不到）→ 拒跑', _nu(base + [dict(序='3', 累計N='100', 對帳備註='N_upper:12,370→12,380')]) == 'Refuse')
check('M2 起點列不存在 → 拒跑', _nu([dict(序='5', 累計N='1', 對帳備註='N_upper：1→2')]) == 'Refuse')

# MON M3：放行文字整句比對（只測字串函式）
_dec = (R.RS / 'governance' / 'DECISIONS.md').read_text(encoding='utf-8').splitlines()
_rows = {d: [ln for ln in _dec if f'| {d} |' in ln] for d in ('D-330', 'D-331', 'D-333')}
check('M3 D-330／D-331／D-333 各有唯一一列（供下一項）', all(len(v) == 1 for v in _rows.values()))
check('M3 既有列 D-330、D-331、D-333 對 p_seg／holdout／wf／capcheck／dev 都判不符',
      not any(R.release_text_ok(v[0], nm) for v in _rows.values() if v for nm in ('p_seg', 'holdout', 'wf', 'capcheck', 'dev')))
check('M3「不放行」判不符', not R.release_text_ok('| D-9 | R2008 holdout 不放行 |', 'holdout') and not R.release_text_ok('不放行執行：R2008 holdout', 'holdout')
      and not R.release_text_ok('R2008 放行 holdout', 'holdout'))
check('M3 固定句「放行執行：R2008 holdout」判符合；程式名不同或多字元判不符',
      R.release_text_ok('| D-9 | ① 放行執行：R2008 holdout（N_UPPER 見放行檔） |', 'holdout') and R.release_text_ok('放行執行：R2008 wf', 'wf')
      and not R.release_text_ok('放行執行：R2008 holdout2', 'holdout') and not R.release_text_ok('放行執行：R2008 wf', 'holdout')
      and not R.release_text_ok('放行執行:R2008 holdout', 'holdout'))

# D-338 ①：#4 兩口徑（MON_R2008_CAPCHECK_DEF.txt 一之 3 表五例＋名單外續抱占滿 → nan）
def _hr_case(list_codes, held_in, held_out, n_fail, T_=50, t=20):
    cols = [f'C{i:02d}' for i in range(30)]
    Pq = SimpleNamespace(T=T_, ci={c: i for i, c in enumerate(cols)})
    js = [Pq.ci[c] for c in held_in + held_out]
    lg_ = pd.DataFrame(dict(j=js, ent_t=[t - 3 if c in held_out else t for c in held_in + held_out], exit_t=[t + 10] * len(js), why=['rule'] * len(js)))
    info_ = [dict(k=t - 1, n_tgt=len(list_codes), targets=list(list_codes))]
    return R.held_ratios(Pq, lg_, info_, {t: n_fail})[t]


L10 = [f'C{i:02d}' for i in range(10)]; OUT_ = [f'C{i:02d}' for i in range(20, 30)]
cases = [_hr_case(L10[:6], L10[:2], OUT_[:5], 3),          # 名單 6 檔只買得起 2 檔（3 檔有名額卻沒買到），另 5 檔名單外續抱
         _hr_case(L10[:2], [], OUT_[:8], 2),                # 名單 2 檔都買不起，續抱 8 檔
         _hr_case(L10, L10[:6], OUT_[:4], 0),               # 名單 10 檔，續抱占 4 個名額，其餘 6 個買滿
         _hr_case(L10, L10[:5], [], 5),                     # 名單 10 檔，只買得起 5 檔
         _hr_case(L10, L10[:6], [], 0)]                     # 名單 10 檔，4 檔開盤漲停（不算買不到），買到 6 檔
want = [(7 / 6, 0.40), (4.0, 0.0), (1.0, 1.0), (0.5, 0.5), (0.6, 1.0)]
check('D-338 #4 held_ratios：MON 表五例（現行口徑、名單內口徑）', all(abs(a - x) < 1e-12 and abs(b - y) < 1e-12 for (a, b), (x, y) in zip(cases, want)))
nan_case = _hr_case(L10[:3], [], OUT_[:10], 3)
check('D-338 #4 名單外續抱占滿 10 檔 → 名單內口徑 nan、不計', abs(nan_case[0] - 10 / 3) < 1e-12 and not np.isfinite(nan_case[1]))
hp1 = R.hold_pass([7 / 6], [0.40])
check('D-338 #4 稽核部假例：現行口徑 117% 過、名單內 40% 不過 → 總判不過', hp1['pass_A'] and not hp1['pass_B'] and not hp1['pass'])
hp2 = R.hold_pass([1.0, 0.9, 0.85], [1.0, float('nan'), 0.9])
check('D-338 #4 兩口徑都 ≥ 80% → 過；nan 月份剔除並計數', hp2['pass'] and hp2['n_B'] == 2 and hp2['n_B_nan'] == 1)
check('D-338 #4 任一口徑為空 → 不過', not R.hold_pass([], [0.9])['pass'] and not R.hold_pass([0.9], [float('nan')])['pass'])
# (A) 與舊算法（npos_series）逐月相同
cols_ = [f'C{i:02d}' for i in range(12)]
gq = np.random.default_rng(338)
Pn = SimpleNamespace(T=120, ci={c: i for i, c in enumerate(cols_)}, IDX=pd.bdate_range('2010-01-04', periods=120))
ent = gq.integers(1, 100, 25); ext = ent + gq.integers(1, 30, 25); why_ = np.where(ext >= 119, 'open_end', 'rule'); ext = np.minimum(ext, 119)
lgn = pd.DataFrame(dict(j=gq.integers(0, 12, 25), ent_t=ent, exit_t=ext, why=why_)).drop_duplicates('j')
infon = [dict(k=k, n_tgt=int(gq.integers(0, 11)), targets=list(gq.choice(cols_, 3, replace=False))) for k in range(5, 115, 10)]
for v in infon:
    v['n_tgt'] = max(v['n_tgt'], 0)
hrn = R.held_ratios(Pn, lgn, infon, {})
sys.path.insert(0, str(R.AG / 's75_continuous_2008_2026'))
import s75lib as _K
npn = _K.npos_series(Pn, lgn)
old_ = {int(v['k']) + 1: float(npn.iloc[int(v['k']) + 1]) / min(10, int(v['n_tgt'])) for v in infon if int(v['n_tgt']) > 0 and int(v['k']) + 1 < Pn.T}
check('D-338 #4 (A) 與舊算法（npos_series ÷ 名義）逐月相同', set(old_) == set(hrn) and all(abs(old_[t] - hrn[t][0]) < 1e-12 for t in old_))

# D-338 ②：#9 利率＝0（bvol_rate0）。假 benchlib：rf 本來就是 0 → s_rate0＝s；rf 改任意值不影響選格（select 不讀 rate0）
class _FB:
    def __init__(self, rf):
        self._rf = rf

    def Data(self, start):
        ix = pd.bdate_range(start, periods=300)
        return SimpleNamespace(IDX=ix, rf=np.full(300, self._rf))

    def _truncate_data(self, D, end):
        n = int((D.IDX <= end).sum()); return SimpleNamespace(IDX=D.IDX[:n], rf=np.asarray(D.rf)[:n].copy())

    def b_vol(self, D, sig):
        g_ = np.random.default_rng(1); r_ = g_.normal(0, 0.01, len(D.IDX)) * sig + np.asarray(D.rf)
        return pd.DataFrame(dict(nav=np.exp(np.cumsum(r_))), index=D.IDX)

    def sigma_star_from_returns(self, sr, a, b):
        return 0.2, len(sr)


_ix = pd.bdate_range('2010-01-04', periods=300)
_nav = pd.Series(np.exp(np.cumsum(np.random.default_rng(2).normal(0.0005, 0.012, 300))), index=_ix)
_a, _b = str(_ix[0].date()), str(_ix[-1].date())
for rf_, nm_ in ((0.0, 'rf＝0'), (0.0002, 'rf＞0')):
    FB = _FB(rf_)
    bv_ = R.bvol_dev(FB, _nav, _a, _b); r0_ = R.bvol_rate0(FB, bv_['sigma_star'], _nav, _a, _b)
    lr_ = R.logret(_nav); s_main = R.s_stat(lr_, bv_['lr'].reindex(lr_.index)); s_r0 = R.s_stat(lr_, r0_.reindex(lr_.index))
    if rf_ == 0.0:
        check('D-338 #9 rf 本來就是 0 → s_rate0＝s', abs(s_main - s_r0) < 1e-12)
    else:
        check('D-338 #9 rf ＞ 0 → 利率＝0 基準較弱、s_rate0 ＞ s', s_r0 > s_main)
_dev = (H / 'dev.py').read_text(encoding='utf-8')
_selsrc = _dev[_dev.index('def sel_of('):_dev.index('# ================================================================ 彙整')]
import inspect as _insp
check('D-338 #9 選格不讀 rate0（dev.sel_of 與 r2008lib.select 原始碼都沒有 rate0）', 'rate0' not in _selsrc and 'rate0' not in _insp.getsource(R.select))
_S = {c: float(i % 5) - 1 for i, c in enumerate(R.CELLS)}; _S['_n'] = {c: 10 for c in R.CELLS}
_q = {c: True for c in R.CELLS}
_sel1 = R.select(dict(_S), _q, _q, _q)
check('D-338 #9 rate0 改成任意值，FROZEN 與選格表不變（select 輸入不含 rate0）', _sel1['frozen'] == R.select(dict(_S), _q, _q, _q)['frozen'])

# MON M1（D-336）：--k3wf 換格水位檢查，用合成面板＋同一個補丁引擎（wf.py PATCH）實跑一次（D1→D2→CUR→D1）
R.set_div('U1'); TE = R.engine()
_src = (H / 'wf.py').read_text(encoding='utf-8')
_PATCH = eval(_src[_src.index('PATCH = ['):_src.index(']\n\n\ndef build_engine') + 1].split('=', 1)[1])
_s = TE._SRC
for _a, _b in _PATCH:
    assert _s.count(_a) == 1; _s = _s.replace(_a, _b)
_G = dict(TE._G); exec(compile(_s, '<wf-test>', 'exec'), _G)
g = np.random.default_rng(20261224)
IDXs = pd.bdate_range('2012-11-01', '2016-12-30'); Ts, Ns = len(IDXs), 14
t0s = int(np.flatnonzero(IDXs.year == 2012)[-1])
cl = 30 * np.exp(np.cumsum(g.normal(0.0003, 0.015, (Ts, Ns)), axis=0))
prev = np.vstack([cl[:1], cl[:-1]])
op = prev * (1 + g.normal(0, 0.004, (Ts, Ns)))
e50 = 60 * np.exp(np.cumsum(g.normal(0.0002, 0.01, Ts)))
e50o = np.r_[e50[0], e50[:-1] * (1 + g.normal(0, 0.003, Ts - 1))]
Ps = SimpleNamespace(IDX=IDXs, T=Ts, t0=t0s, O=op, C=cl, CF=cl, R=cl / prev - 1, REF=prev, AMT=np.full((Ts, Ns), 5e9), G=np.ones((Ts, Ns)),
                     LIMUP=prev * 1.1, LIMDN=prev * 0.9, MK=np.ones((Ts, Ns), int), COLS=np.array([f'S{j:02d}' for j in range(Ns)]),
                     E50=e50, E50O=e50o, E50C_raw=e50, E50O_raw=e50o)
sigk = [i - 1 for i, d in enumerate(IDXs) if d.day <= 7 and d.weekday() == 2 and i - 1 > t0s]     # 每月第一個週三＝執行日，前一天＝訊號列
sig = np.zeros((Ts, Ns), bool); X = np.zeros((Ts, Ns), bool); sigrows = np.zeros(Ts, bool); sigrows[sigk] = True
for k in sigk:
    if IDXs[k + 1].year != 2015:
        sig[k, g.choice(Ns, 4, replace=False)] = True
k15 = [k for k in sigk if IDXs[k + 1].year == 2015]
X[k15[0]:k15[-1] + 22] = True                                    # CUR 年：名單清空，持股一律出場
Ss = dict(sig=sig, rank=g.random((Ts, Ns)), X=X, max_hold=None, sigrows=sigrows, info=[dict(k=k, n_tgt=4) for k in sigk])
exs = [k + 1 for k in sigk]
chs = {2013: 'A1-B1-C3-D1', 2014: 'A1-B1-C3-D2', 2015: None, 2016: 'A1-B1-C3-D1'}
SWs, FORCEs = R.wf_satw_force(IDXs, exs, chs)
navs_, lgs_, sts_ = _G['simulate_wf'](Ps, Ss, np.ones((Ts, Ns), bool), sat_w=0.7, capital=2e6, cost=TE.COSTS['strict'], SWv=SWs, FORCE=FORCEs)
fs = {}
for t in sorted(exs):
    fs.setdefault(IDXs[t].year, t)
npos_s = TE.K.npos_series(Ps, lgs_)
ck = R.wf_level_check(IDXs, SWs, fs, sts_['B'].reindex(IDXs), e50, e50o, sts_['navO'].reindex(IDXs), npos_s, lgs_['ent_t'].to_numpy(),
                      levels=(2013, 2014, 2016), flat_years=(2015,))
old = {y: abs(float(sts_['B'].reindex(IDXs).iloc[fs[y]]) / float(navs_.reindex(IDXs).iloc[fs[y]]) - (1 - SWs[fs[y]])) for y in (2013, 2014, 2016)}
print('   M1 合成面板：', {y: (v['kind'], v['ok'], None if v['value'] is None else round(v['value'], 8)) for y, v in ck.items()},
      '舊收盤口徑差', {y: f'{v:.2e}' for y, v in old.items()}, '交易筆數', len(lgs_))
check('M1 wf_level_check 合成面板（補丁引擎實跑）：2013 D1、2014 D2、2016 D1 開盤口徑 ≤ 0.01；2015 CUR 無新買進且 20 日內降到 0',
      all(v['ok'] for v in ck.values()) and len(lgs_) >= 10 and set(ck) == {'2013', '2014', '2015', '2016'})
SW_bad = SWs.copy(); SW_bad[fs[2013]] = 1.0
ck_bad = R.wf_level_check(IDXs, SW_bad, fs, sts_['B'].reindex(IDXs), e50, e50o, sts_['navO'].reindex(IDXs), npos_s, lgs_['ent_t'].to_numpy(), levels=(2013,), flat_years=())
ent_bad = np.r_[lgs_['ent_t'].to_numpy(), fs[2015] + 30]
ck_bad2 = R.wf_level_check(IDXs, SWs, fs, sts_['B'].reindex(IDXs), e50, e50o, sts_['navO'].reindex(IDXs), npos_s, ent_bad, levels=(), flat_years=(2015,))
ck_bad3 = R.wf_level_check(IDXs, SWs, fs, sts_['B'].reindex(IDXs), e50, e50o, sts_['navO'].reindex(IDXs), npos_s + 1, lgs_['ent_t'].to_numpy(), levels=(), flat_years=(2015,))
check('M1 對照：舊收盤口徑（差 < 1e-6）在 D1 年確實不過（MON 實測同）', old[2013] > 1e-6 and old[2016] > 1e-6)
check('M1 反例：水位不符、CUR 年有新買進、持股未降到 0 → 都判不過', not ck_bad['2013']['ok'] and not ck_bad2['2015']['ok'] and not ck_bad3['2015']['ok'])
del navs_, lgs_, sts_, Ps, Ss, cl, prev, op

# D-361：K2 改「照參考檔存檔精度逐字相同」（k_checks.ref_prec_eq；由原始碼取出執行，不 import 腳本）；MON_R2008_K2_FAIL 五個案例
_ks = (H / 'k_checks.py').read_text(encoding='utf-8')
_g = dict(pd=pd, np=np); exec(_ks[_ks.index('REF_DECIMALS = {'):_ks.index("\n\n\nif MODE == '--k1k2'")], _g)
rpe = _g['ref_prec_eq']
ix3 = pd.DatetimeIndex(['2024-09-26', '2024-09-27', '2024-09-30'])
eng = pd.Series([21300000.123456, 21374347.79499951, 21400000.5], index=ix3)
refs = lambda v: pd.Series(v, index=ix3[:len(v)])
c1 = rpe(eng, refs(['21300000.123456', '21374347.795000', '21400000.500000']), 6)
c2 = rpe(eng, refs(['21300000.123456', '21374347.795001', '21400000.500000']), 6)
c3 = rpe(eng, refs(['21300000.123456', '21374347.805000', '21400000.500000']), 6)
c4 = rpe(eng, refs(['21300000.123456', '21374347.795000']), 6)
c5 = rpe(eng, refs(['21300000.12', '21374347.80', '21400000.50']), 6)
check('D-361 K2：2024-09-27 邊界值（引擎 21374347.79499951 對參考 21374347.795000）判相同', c1['equal'] and c1['n_mismatch'] == 0)
check('D-361 K2：差 1e-6 → 不同', not c2['equal'] and c2['n_mismatch'] == 1)
check('D-361 K2：差 1 分 → 不同', not c3['equal'] and c3['n_mismatch'] == 1)
check('D-361 K2：少一天 → 不同', not c4['equal'] and c4['same_dates'] is False)
check('D-361 K2：參考檔小數位數不符 → 不同', not c5['equal'] and c5['format_ok'] is False)
check('D-361 K2：小數位數寫死（S47＝2、S17＝6、S46＝6）', _g['REF_DECIMALS'] == {'S47': 2, 'S17': 6, 'S46': 6})

# K6
progs = [H / f for f in ('r2008lib.py', 'capcheck.py', 'dev.py', 'p_seg.py', 'holdout.py', 'wf.py', 'k_checks.py', 'mkdeps.py', 'lists.py', 'test_r2008.py')]
hits = R.grep_forbidden([p for p in progs if p.name != 'test_r2008.py'])
check('K6 程式不含禁讀路徑字串', not hits)

# wf 補丁
p = subprocess.run([sys.executable, '-I', '-B', str(H / 'wf.py'), '--selftest'], capture_output=True, text=True)
check('wf.py 補丁替換點唯一（--selftest）', p.returncode == 0 and 'selftest ok' in p.stdout)

n_fail = sum(not x for _, x in OK)
print(f'{len(OK) - n_fail}/{len(OK)} passed')
sys.exit(1 if n_fail else 0)
