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
check('R9 自讀帳尾 N_upper（對帳備註最新記錄）', isinstance(nu, int) and nu >= 12222)
print('   帳尾 N_upper', nu, '序', seq)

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
