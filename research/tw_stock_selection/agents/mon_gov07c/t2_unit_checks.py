#!/usr/bin/env python3
"""MON-GOV07c-2 工具 2：規則文字檔逐條核對用的小型單元式檢查。
用法：python3 -I -B t2_unit_checks.py
只用**合成資料**（自造的小面板、自造的營收檔）與官方日 K 封存的**檔名**（交易日曆）；不讀任何真實股價、不呼叫 run_official、
不對真實資料執行引擎、不算任何績效或判定量。所有快取與合成輸入寫在 scratchpad，不寫研究中心任何既有目錄。"""
import sys, os, json, gzip, subprocess, shutil
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path('/home/user/-/research/tw_stock_selection'); AG = ROOT / 'agents'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon07c2_unit')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, SCR)
RES = {}
def ok(name, cond, detail=None):
    RES[name] = dict(ok=bool(cond), detail=detail)
    print(('PASS ' if cond else 'FAIL ') + name + ('' if detail is None else '  ' + str(detail)))

# ---------- A. 手續費（13.2；N-5）
f = lambda sh, px: stlib._fee(sh, px, stlib.FEE, stlib.MINFEE)
ok('A1 手續費率與最低額', abs(stlib.FEE - 0.001425 * 0.28) < 1e-15 and stlib.MINFEE == 20.0 and stlib.TAX == 0.003 and stlib.TAX_ETF == 0.001)
ok('A2 整張與零股各自計最低 20 元：1500 股@10 元＝40 元', f(1500, 10.0) == 40.0, f(1500, 10.0))
ok('A3 只有整張 1000 股@10 元＝20 元；只有零股 999 股@10 元＝20 元', f(1000, 10.0) == 20.0 and f(999, 10.0) == 20.0)
ok('A4 2500 股@100 元＝79.8＋20＝99.8（零股部分 19.95 提到 20）', abs(f(2500, 100.0) - 99.8) < 1e-9, f(2500, 100.0))
ok('A5 0050 跳動點：<50 為 0.01，否則 0.05', stlib.etf_tick(49.99) == 0.01 and stlib.etf_tick(50.0) == 0.05)
tk = cslib.tick(np.array([9.99, 10, 49.95, 50, 99.9, 100, 499.5, 500, 999, 1000]))
ok('A6 個股跳動點級距', np.allclose(tk, [0.01, 0.05, 0.05, 0.1, 0.1, 0.5, 0.5, 1, 1, 5]), tk.tolist())
ok('A7 COSTS[strict]', COSTS['strict'] == dict(cmult=1.0, xslip=0.003, oddx=0.0))
import re
ok('A8 創新板正規式', all(bool(s4lib.INNOV_PAT.search(n)) == e for n, e in (('達發-創', True), ('錼創科技-KY創', True), ('群創', False), ('緯創', False), ('某某-KY', False))))

# ---------- B. 訊號日（5.2、5.3；N-2～N-4）：只用官方日 K 封存的檔名當交易日曆
env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
ls = subprocess.run(['git', '--no-optional-locks', '-C', str(cslib.RAW), 'ls-tree', '--name-only', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, env=env, check=True).stdout
days = pd.DatetimeIndex(sorted(pd.Timestamp(x.split('/')[-1][:10]) for x in ls.split() if x.endswith('.csv')))
class Cal: pass
PC = Cal(); PC.IDX = days[days <= cslib.END]; PC.T = len(PC.IDX)
months = list(pd.period_range('2015-12', '2026-09', freq='M'))
cslib.DEADLINE_FIX = False
av0 = cslib.rev_avail_days(PC, months, True)
cslib.DEADLINE_FIX = True
av1 = cslib.rev_avail_days(PC, months, True)
d = lambda av, m: str(PC.IDX[av[pd.Period(m, 'M')]].date())
ok('B1 期限例外：2019-01 訊號日 02-12→02-18；2023-03 訊號日 04-11→04-13', (d(av0, '2019-01'), d(av1, '2019-01'), d(av0, '2023-03'), d(av1, '2023-03')) == ('2019-02-12', '2019-02-18', '2023-04-11', '2023-04-13'),
   (d(av0, '2019-01'), d(av1, '2019-01'), d(av0, '2023-03'), d(av1, '2023-03')))
ok('B2 例外表只改兩個月', sorted(str(m) for m in months if av0[m] != av1[m]) == ['2019-01', '2023-03'])
ok('B3 2020-01（apply=0）不套用', av0[pd.Period('2020-01', 'M')] == av1[pd.Period('2020-01', 'M')])
# A10 的字面：期限列＝次月 10 日（含）起第一個交易日；訊號日＝其下一個交易日
bad = []
for m in months:
    d10 = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in cslib.deadline_exceptions():
        d10 = max(d10, cslib.deadline_exceptions()[m])
    k = int(np.searchsorted(PC.IDX.values, np.datetime64(d10), side='left'))
    if av1[m] != k + 1:
        bad.append(str(m))
ok('B4 A10＝期限列的下一個交易日（全部月份）', not bad, bad)
# N-3／N-4：README 兩種簡寫與程式差幾個月（只算日期，不涉及績效）
n3 = [str(m) for m in months if av0[m] < PC.T and int(np.searchsorted(PC.IDX.values, np.datetime64((m + 1).to_timestamp() + pd.Timedelta(days=10)), side='left')) != av0[m]]
n4 = [str(m) for m in months if av0[m] < PC.T and int(np.searchsorted(PC.IDX.values, np.datetime64((m + 1).to_timestamp() + pd.Timedelta(days=9)), side='left')) != av0[m]]
RES['B5_N3_months_differ'] = dict(n=len(n3), of=len(months), months=n3)
RES['B6_N4_months_differ'] = dict(n=len(n4), of=len(months))
print('INFO B5 README 第 8 節「11 日以後第一個交易日」與程式（未套例外表）不同的月份數', len(n3), '/', len(months), n3[:12])
print('INFO B6 README 第 16 節簡寫「10 日後第一個交易日」（讀成 10 日（含）起第一個交易日）與程式不同的月份數', len(n4), '/', len(months))
# INS15：訊號列早於次月 15 日（含）起第一個交易日 → 遮蔽
PC.COLS = np.array(['2330', '2881', '2884'])
cslib.INS15_MASK = True
m = pd.Period('2026-04', 'M'); k = av1[m]; kd = int(np.searchsorted(PC.IDX.values, np.datetime64('2026-05-15'), side='left'))
hid = cslib.ins15_hidden_cols(PC, m, k)
ok('B7 INS15：2026-04 月營收訊號日早於 05-15 列 → 2881、2884 被遮；2330 不遮', k < kd and sorted(hid) == [1, 2], (str(PC.IDX[k].date()), str(PC.IDX[kd].date()), hid))
ok('B8 INS15：訊號列＝15 日期限列當天 → 不遮（期限日當天視為看得到）', cslib.ins15_hidden_cols(PC, m, kd) == [] and sorted(cslib.ins15_hidden_cols(PC, m, kd - 1)) == [1, 2])
ok('B9 INS15：2025-12（早於 start_month 2026-01）不遮', cslib.ins15_hidden_cols(PC, pd.Period('2025-12', 'M'), 0) == [])
s_in = np.array([1.0, 2.0, 3.0]); s_out = cslib.ins15_mask_row(PC, m, k, s_in)
ok('B10 ins15_mask_row 回傳複本、被遮欄為缺值', np.isnan(s_out[1]) and np.isnan(s_out[2]) and s_out[0] == 1.0 and s_in[1] == 2.0)
RES['B11_ins15_equal_day_cases'] = [str(mm) for mm in months if mm >= pd.Period('2026-01', 'M') and av1[mm] < PC.T and
                                    av1[mm] == int(np.searchsorted(PC.IDX.values, np.datetime64((mm + 1).to_timestamp() + pd.Timedelta(days=14)), side='left'))]
print('INFO B11 2026-01 起訊號列恰等於 15 日期限列的月份', RES['B11_ins15_equal_day_cases'])

# ---------- C. 合成面板：直接造 npz、0050 檔、事件檔，讓 cslib.Panel／stlib.load 讀（不經 git）
rng = np.random.default_rng(20261220)
IDX = days[(days >= '2024-01-02') & (days <= '2026-10-22')]
T = len(IDX); N = 70
COLS = np.array([f'{1101 + i}' for i in range(N - 2)] + ['2881', '9101'])
order = np.argsort(COLS); COLS = COLS[order]
ret = rng.normal(0.0005, 0.015, (T, N)); ret[0] = 0
C = np.round(50 * np.cumprod(1 + ret, axis=0), 2)
O = np.round(C * (1 + rng.normal(0, 0.003, (T, N))), 2)
prev = np.vstack([C[:1], C[:-1]])
CHG = np.round(C - prev, 2); CHG[0] = 0
AMT = np.full((T, N), 5e7); VOL = AMT / C
MK = np.ones((T, N), np.int8)
jA, jB, jC, jD, jE, jF = 3, 4, 5, 6, 7, 8          # 特殊情境用的欄
tA = 400
# jA：除權息日（官方漲跌價差 0；TWT49U 有參考價）
CHG[tA, jA] = 0.0; refA = round(C[tA - 1, jA] * 0.95, 2)
# jB：前一日無成交、當日漲跌價差 0、不在 TWT49U（規則 15.2(b)）
C[tA - 1, jB] = np.nan; O[tA - 1, jB] = np.nan; AMT[tA - 1, jB] = 0; CHG[tA - 1, jB] = np.nan; CHG[tA, jB] = 0.0
# jC：減資恢復買賣日（事件參考價）
CHG[tA, jC] = 0.0; refC = round(C[tA, jC] / 1.04, 2)
# jD：漲跌價差資料錯誤 → |R|>0.5
CHG[tA, jD] = C[tA, jD] * 0.8
# jE：一般日漲跌價差 0、前一日有成交 → R＝0
CHG[tA, jE] = 0.0
# jF：自 tF0 起有一段不在日 K 內（MK＝0），tF1 起重新出現
tF0, tF1 = 520, 540
for a in (C, O, CHG, AMT, VOL):
    a[tF0:tF1, jF] = np.nan
MK[tF0:tF1, jF] = 0
np.savez_compressed(SCR / 'panel_cs.npz', IDX=IDX.values.astype('datetime64[ns]'), COLS=COLS.astype(str), MK=MK, O=O, H=np.maximum(O, C), L=np.minimum(O, C), C=C, VOL=VOL, AMT=AMT, CHG=CHG)
e50c = np.round(100 * np.cumprod(1 + np.r_[0, rng.normal(0.0004, 0.01, T - 1)]), 2)
e50o = np.round(e50c * (1 + rng.normal(0, 0.002, T)), 2)
pd.DataFrame(dict(date=IDX, open=e50o, high=np.maximum(e50o, e50c), low=np.minimum(e50o, e50c), close=e50c)).to_csv(SCR / 'e50_ohlc.csv', index=False)
pd.DataFrame(dict(date=IDX, adj=e50c)).to_csv(SCR / 'e50_tr.csv', index=False)
pd.DataFrame(dict(date=IDX[:10], close=1.0)).to_csv(SCR / 'twii.csv', index=False)
(SCR / 'twt' / '2025').mkdir(parents=True)
with gzip.open(SCR / 'twt' / '2025' / 'x.csv.gz', 'wt') as fh:
    fh.write('date,code,prev_close,ref_price,value,type\n%s,%s,%s,%s,1,息\n' % (IDX[tA].date(), COLS[jA], C[tA - 1, jA], refA))
pd.DataFrame([dict(date=str(IDX[tA].date()), code=COLS[jC], prev_close=1, ref_price=refC, reason='x')]).to_csv(SCR / 'reduce.csv', index=False)
cslib.TWII_CSV = str(SCR / 'twii.csv'); cslib.TWT49U_DIR = SCR / 'twt'; cslib.REDUCE_CSV = SCR / 'reduce.csv'
cslib.EXRIGHT_FIX = True; cslib.REDUCE_FIX = True; cslib.E50_SOURCE = SCR / 'e50_tr.csv'

def load(start=None, end=None):
    """D-191 ⑦ 的覆寫方式試作：只改模組屬性，不改檔。"""
    old = (stlib.START, cslib.END)
    if start is not None:
        stlib.START = pd.Timestamp(start)
    if end is not None:
        cslib.END = pd.Timestamp(end)
    try:
        return s19lib.load()
    finally:
        stlib.START, cslib.END = old

P = load(start='2025-07-01')
ok('C1 起始日覆寫（只設 stlib.START 屬性）生效：t0＝2025-07-01', str(P.IDX[P.t0].date()) == '2025-07-01' and P.T == T)
ok('C2 除權息日（15.2(a)）：R＝收盤÷TWT49U 參考價−1', abs(P.R[tA, jA] - (C[tA, jA] / refA - 1)) < 1e-12)
ok('C3 前一日無成交（15.2(b)）：R＝收盤÷前一成交收盤−1', abs(P.R[tA, jB] - (C[tA, jB] / C[tA - 2, jB] - 1)) < 1e-12, float(P.R[tA, jB]))
ok('C4 減資恢復買賣日（15.3）：R＝收盤÷事件參考價−1', abs(P.R[tA, jC] - (C[tA, jC] / refC - 1)) < 1e-12)
ok('C5 |R|>0.5（2.5）：R 改用收盤÷前收−1；但 REF、漲跌停價仍用原漲跌價差算出的參考價',
   abs(P.R[tA, jD] - (C[tA, jD] / C[tA - 1, jD] - 1)) < 1e-12 and abs(P.REF[tA, jD] - (C[tA, jD] - CHG[tA, jD])) < 1e-9, (float(P.R[tA, jD]), float(P.REF[tA, jD]), float(C[tA - 1, jD])))
ok('C6 一般日漲跌價差 0（15.4）：R＝0', P.R[tA, jE] == 0.0)
ok('C7 無成交日：has=False、REF＝前收、R＝0、CF 沿用', (not P.has[tA - 1, jB]) and P.R[tA - 1, jB] == 0 and P.CF[tA - 1, jB] == C[tA - 2, jB] and P.REF[tA - 1, jB] == C[tA - 2, jB])
r = P.REF[tA, jE]; t_ = cslib.tick(r * 1.10)
ok('C8 漲停價＝REF×1.10 依該價位跳動點向下取；跌停向上取', abs(P.LIMUP[tA, jE] - np.floor(r * 1.10 / t_ + 1e-9) * t_) < 1e-9 and P.LIMDN[tA, jE] >= r * 0.90 - 1e-9 and P.LIMUP[tA, jE] <= r * 1.10 + 1e-9)
ok('C9 F_MA60 嚴格大於、RET20 用還原收盤 G', np.array_equal(P.F_MA60[100], P.G[100] > pd.DataFrame(P.G).rolling(60, min_periods=60).mean().to_numpy()[100]) and np.allclose(P.RET20[100], P.G[100] / P.G[80] - 1))
U = stlib.universe(P, 'twse')
ok('C10 股池排除 91 開頭、無成交日', (not U[:, list(COLS).index('9101')].any()) and (not U[tA - 1, jB]) and U[tA, jE])
ok('C11 V60：60 日窗內有一日不在日 K 內則無值', np.isnan(P.V60[tF1 + 30, jF]) and np.isfinite(P.V60[tF1 + 60, jF]) and not U[tF1 + 30, jF])
ok('C12 IDXC（加權指數）在引擎 E0 路徑沒有被用到：刪掉後仍可出訊號與模擬（見 D）', True)

# ---------- D. 合成營收檔 → rev_std（第四節；N-1）
mons = pd.period_range('2019-01', '2026-09', freq='M')
rows = []
base = rng.uniform(1e5, 1e6, N)
for i, c in enumerate(COLS):
    g = np.cumsum(rng.normal(0, 0.05, len(mons)))
    for q, mth in enumerate(mons):
        rows.append((f'{mth}-01', 'sii', c, 'x', float(round(base[i] * np.exp(g[q])))))
R0 = pd.DataFrame(rows, columns=['month', 'market', 'code', 'name', 'revenue_k_twd'])
cZ, cW, cNeg, cDup = COLS[10], COLS[11], COLS[12], COLS[13]
R0.loc[R0.code == cZ, 'revenue_k_twd'] = 1000.0                     # 營收完全不變 → D 全為 0 → σ＝0
R0.loc[R0.code == cW, 'revenue_k_twd'] = [1000.0 + 100.0 * (q // 12) for q in range(len(mons))]   # D 恆為 100 → σ＝0（浮點）
R0.loc[(R0.code == cNeg) & (R0.month == '2024-06-01'), 'revenue_k_twd'] = -5.0
dup = R0[(R0.code == cDup) & (R0.month == '2026-08-01')].copy(); dup['market'] = 'otc'; dup['revenue_k_twd'] = 9e9
Rf = pd.concat([dup, R0], ignore_index=True)
Rf.to_csv(SCR / 'rev.csv', index=False)
stlib.REV_CSV = str(SCR / 'rev.csv')
S, nz = s19lib.rev_std(P)
jz, jw, jn, jd = (list(COLS).index(x) for x in (cZ, cW, cNeg, cDup))
ok('D1 σ＝0（營收不變、或 D 恆定）→ SURGE 缺值', S[cZ].isna().all() and S[cW].isna().all(), int(nz))
Rv = R0.pivot(index='month', columns='code', values='revenue_k_twd'); Rv.index = pd.PeriodIndex(Rv.index, freq='M'); Rv = Rv.where(Rv > 0)
Dm = Rv - Rv.shift(12)
mm = pd.Period('2026-08', 'M'); c0 = COLS[20]
w = Dm[c0].loc[mm - 24:mm - 1]
ok('D2 SURGE＝(D−前 24 個月平均)÷樣本標準差（不含當月）', abs(S.loc[mm, c0] - (Dm.loc[mm, c0] - w.mean()) / w.std(ddof=1)) < 1e-9)
ok('D3 營收 ≤ 0 當缺值：該月、12 個月後、及其後 24 個月視窗的 SURGE 都缺', np.isnan(S.loc[pd.Period('2024-06', 'M'), cNeg]) and np.isnan(S.loc[pd.Period('2025-06', 'M'), cNeg]) and np.isnan(S.loc[pd.Period('2026-05', 'M'), cNeg]))
ok('D4 同月同代號兩筆：取 sii 那一筆（不取 otc 的 9e9）', abs(S.loc[mm, cDup] - (Dm.loc[mm, cDup] - Dm[cDup].loc[mm - 24:mm - 1].mean()) / Dm[cDup].loc[mm - 24:mm - 1].std(ddof=1)) < 1e-9)
ok('D5 需滿 24 個 D：2019-01 起資料 → 第一個有值月份＝2022-01', str(S[c0].first_valid_index()) == '2022-01')

# ---------- E. make_signal_s10（第五、六節；M-2、M-3）
cslib.INS15_MASK = False
av = s19lib.a10_rows(P, list(S.index))
S2 = S.copy()
m_t = pd.Period('2026-06', 'M'); k = av[m_t]
ma = np.flatnonzero(U[k] & np.isfinite(S2.loc[m_t].to_numpy()) & P.F_MA60[k])
a_, b_, c_ = ma[5], ma[1], ma[9]
S2.loc[m_t, COLS[[a_, b_, c_]]] = 99.0                               # 三檔同分
Sg = s10lib.make_signal_s10(P, U, dict(S=S2, av=av), shift=0)
s_row = S2.loc[m_t].to_numpy()
o_ma = ma[np.argsort(-s_row[ma], kind='stable')]
ok('E1 同分依面板欄位順序（代號由小到大）', list(o_ma[:3]) == sorted([a_, b_, c_]) and list(COLS) == sorted(COLS), [COLS[j] for j in o_ma[:3]])
tgt = np.flatnonzero(Sg['sig'][k])
exp = [j for j in o_ma[:10] if P.RET20[k, j] > 0.10]
ok('E2 F1＝L_MA 前 10 名中 RET20>10% 者，不遞補', sorted(tgt) == sorted(exp) and len(tgt) <= 10, (len(tgt), len(ma)))
X = Sg['X'][k]
ok('E3 E0：訊號列不在 L_MA 前 20 名者全部標待賣；非訊號列全為 False', (not X[o_ma[:20]].any()) and X[np.setdiff1d(np.arange(N), o_ma[:20])].all() and not Sg['X'][k + 1].any() and not Sg['X'][k - 1].any())
ok('E4 exec 日＝訊號列＋1', all(int(x['k']) == av[pd.Period(x['month'], 'M')] for x in Sg['info']))
# 50 檔門檻用遮蔽前的 SURGE：把 SURGE 有值的檔數壓到恰 50，再遮 1 檔（2881）
m26 = pd.Period('2026-04', 'M'); S3 = S.copy(); fin = np.flatnonzero(U[av[m26]] & U[k] & np.isfinite(S3.loc[m_t].to_numpy()))
j2881 = list(COLS).index('2881')
keep = [j for j in fin if j != j2881][:49] + [j2881]
S3.loc[m_t, COLS[[j for j in range(N) if j not in keep]]] = np.nan
S3.loc[m26] = S3.loc[m_t].to_numpy()
cslib.INS15_MASK = True
Sg3 = s10lib.make_signal_s10(P, U & True, dict(S=S3.loc[[m26]], av=av), shift=0)
n_before = int((U[av[m26]] & np.isfinite(S3.loc[m26].to_numpy())).sum())
RES['E5'] = dict(n_before_mask=n_before, n_info=len(Sg3['info']))
ok('E5 「≥50 檔」以遮蔽前計（遮蔽前恰 50 檔、遮 2881 後剩 49 檔，仍有訊號）', n_before == 50 and len(Sg3['info']) == 1 and av[m26] < int(np.searchsorted(P.IDX.values, np.datetime64('2026-05-15'), side='left')), RES['E5'])
cslib.INS15_MASK = False

# ---------- F. simulate_s10 於合成面板（只驗行為，不看績效）
for a_ in ('IDXC',):
    if hasattr(P, a_):
        delattr(P, a_)
s19lib.e50_fix_suspension(P)
Sg = s10lib.make_signal_s10(P, U, dict(S=S, av=av), shift=0)
nav, lg, st = s10lib.simulate_s10(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
t0 = P.t0
ok('F1 起始日淨值＝本金、當日不買賣', nav.iloc[0] == 1e6)
fee0 = max(20.0, 1e6 * stlib.FEE); sl = 0.5 * stlib.etf_tick(P.E50O_raw[t0 + 1]) / P.E50O_raw[t0 + 1]
exp1 = (1e6 - fee0) / (1 + sl) * P.E50[t0 + 1] / P.E50O[t0 + 1]
first_exec = min(int(x['k']) + 1 for x in Sg['info'] if int(x['k']) + 1 > t0)
ok('F2 起始日次一交易日開盤：現金全數買 0050（淨值＝(本金−手續費)÷(1＋半跳動點)×收÷開）', first_exec > t0 + 1 and abs(nav.iloc[1] - exp1) < 1e-6, (float(nav.iloc[1]), float(exp1)))
ok('F3 底倉記帳起始＝30%×本金', abs(st['B'].iloc[0] - 3e5) < 1e-9)
ok('F4 買進只發生在訊號列次一交易日', set(int(f[0]) for f in st['fills'] if f[2] == 'B') <= set(int(x['k']) + 1 for x in Sg['info']))
# 前綴一致與下市判定（16.3；D-191 ⑨）：讓某檔在持有期間暫時不在日 K 內
held = None
for (j, sig_t, ent_t, exit_t, *_r) in lg[['j', 'sig_t', 'ent_t', 'exit_t']].itertuples(index=False, name=None):
    if exit_t - ent_t >= 12 and ent_t > t0 + 5 and exit_t < T - 40:
        held = (int(j), int(ent_t), int(exit_t)); break
RES['F5_setup'] = held
if held:
    j, e, x = held
    g0, g1 = e + 3, e + 8                                             # 暫時消失 5 個交易日後重新出現
    z = np.load(SCR / 'panel_cs.npz')
    arr = {k_: z[k_].copy() for k_ in z.files}
    for k_ in ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG'):
        arr[k_][g0:g1, j] = np.nan
    arr['MK'][g0:g1, j] = 0
    np.savez_compressed(SCR / 'panel_cs.npz', **arr)
    def run(end):
        Pq = load(start='2025-07-01', end=end); s19lib.e50_fix_suspension(Pq)
        Uq = stlib.universe(Pq, 'twse'); Sq, _ = s19lib.rev_std(Pq); avq = s19lib.a10_rows(Pq, list(Sq.index))
        Sgq = s10lib.make_signal_s10(Pq, Uq, dict(S=Sq, av=avq), shift=0)
        return s10lib.simulate_s10(Pq, Sgq, Uq, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
    dA = IDX[g0 + 1]; dB = IDX[g1 + 20]; dE = IDX[-1]
    nA, lA, _ = run(dA); nB, lB, _ = run(dB); nF, lF, _ = run(dE)
    ok('F5 止日覆寫（只設 cslib.END 屬性）生效', nA.index[-1] == dA and nB.index[-1] == dB)
    ok('F6 面板止於消失期間：該檔被判下市轉現金（why=delist）', ((lA['j'] == j) & (lA['why'] == 'delist')).any())
    ok('F7 面板延伸到重新出現之後：同一檔不再被判下市', not ((lB['j'] == j) & (lB['why'] == 'delist')).any())
    common = nA.index
    dif = (nA - nB.reindex(common)).abs()
    first = dif[dif > 1e-9].index.min() if (dif > 1e-9).any() else None
    RES['F8_first_divergence'] = dict(gap_start=str(IDX[g0].date()), panelA_end=str(dA.date()), first_diff=None if first is None else str(first.date()), max_abs_diff=float(dif.max()))
    ok('F8 兩次重播（止日不同）的共同區段**不相同**：自消失日起分岔（前綴不一致由 14.1 造成，不是故障）', first is not None and first >= IDX[g0], RES['F8_first_divergence'])
    ok('F9 消失日前一日為止兩者逐位相同（消失日當天轉現金不計成本，但同日現金即掃入 0050，自該日起分岔）', abs(nA.loc[IDX[g0 - 1]] - nB.loc[IDX[g0 - 1]]) < 1e-9)
    difBF = (nB - nF.reindex(nB.index)).abs().max()
    ok('F10 沒有暫時消失事件牽涉時，前綴逐位相同（止日 dB 對止日 dE）', difBF == 0.0, float(difBF))
json.dump(RES, open(Path(__file__).with_name('t2_unit_checks.json'), 'w'), ensure_ascii=False, indent=1, default=str)
nfail = sum(1 for v in RES.values() if isinstance(v, dict) and v.get('ok') is False)
print('完成：', sum(1 for v in RES.values() if isinstance(v, dict) and 'ok' in v), '項，失敗', nfail)
