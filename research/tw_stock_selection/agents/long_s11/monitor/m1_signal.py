#!/usr/bin/env python3
"""MON-28 m1：獨立重建 LONG-S11 的 SUE⊥ 季訊號（PX 主口徑、XB 原資料），不 import 研究員程式（run_long_s11.py、probe_signal.py）、
也不 import 原 S11 s11lib.py。只用引擎面板（longtool.panel：價格、股池 U、F_MA60、RET20）與 V_BRIDGE 的月營收工具（s71lib 的 rev_table／scope_ratio／_d_b2）。
標準差用自己寫的兩段式（先平均再平方和），不用 pandas rolling。
輸出：monitor/m1_signals.pkl（各口徑×位移×腿的 sig/rank/X/info）、m1_out.txt（訊號核對、PER 反推檢查、單位、上傳日）。
python3 -I -B m1_signal.py"""
import sys, pickle, json, glob, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
ROOT = AG.parent
RAW = ROOT / 'raw' / 'tsd_extra'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T            # noqa: E402  引擎面板
S71 = T.K.S71                   # V_BRIDGE 月營收工具（rev_table、scope_ratio、_d_b2）
OUT = open(HERE / 'm1_out.txt', 'w', encoding='utf-8')


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); OUT.write(s + '\n'); OUT.flush()


P, U = T.panel()
IDX = P.IDX; iv = IDX.values; COLS = [str(c) for c in P.COLS]; ci = {c: j for j, c in enumerate(COLS)}


def deadline(y, q):
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def qrow(kq):  # 訊號列＝第一個 ≥ 期限的交易日 +1
    y, q = kq // 4, kq % 4 + 1
    return int(np.searchsorted(iv, np.datetime64(deadline(y, q)), side='left')) + 1


# ---------------------------------------------------------------- 季報
f = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention' / 'data' / 'fin_long.parquet', columns=['code', 'y', 'q', 'industry', 'eps_s', 'rev_s'])
f = f[f.code.str.match(r'^[1-9][0-9]{3}$') & ~f.code.str.startswith('91')]
f['kq'] = f.y * 4 + f.q - 1
ind_last = f.sort_values('kq').groupby('code').industry.last()
FIN = {'bd', 'basi', 'ins', 'fh', 'mim'}
codes = sorted(set(f.code) | set(COLS))
K0, K1 = 2010 * 4, int(f.kq.max())
KS = np.arange(K0, K1 + 1)
cpos = {c: i for i, c in enumerate(codes)}


def wide(col):
    W = np.full((len(codes), len(KS)), np.nan)
    for c, k, v in zip(f.code, f.kq, f[col]):
        W[cpos[c], k - K0] = v
    return W


def dmat(W):
    D = np.full_like(W, np.nan); D[:, 4:] = W[:, 4:] - W[:, :-4]
    return D


def sue(D):
    S = np.full_like(D, np.nan); SD = np.full_like(D, np.nan)
    for t in range(8, D.shape[1]):
        win = D[:, t - 8:t]; n = np.isfinite(win).sum(1)
        m = np.nanmean(win, axis=1)
        dev = np.where(np.isfinite(win), win - m[:, None], 0.0)
        var = (dev ** 2).sum(1) / np.maximum(n - 1, 1)
        sd = np.where(n >= 6, np.sqrt(var), np.nan)
        SD[:, t] = sd
        S[:, t] = np.where(sd > 0, D[:, t] / sd, np.nan)
    S[~np.isfinite(S)] = np.nan
    return S, SD


import warnings; warnings.filterwarnings('ignore')
We, Wr = wide('eps_s'), wide('rev_s')
De_x, Dr_x = dmat(We), dmat(Wr)

# ---------------------------------------------------------------- 本益比反推 TTM（raw/tsd_extra/per_twse_early）
per = pd.concat([pd.read_parquet(p, columns=['date', 'code', 'per']) for p in sorted(glob.glob(str(RAW / 'per_twse_early' / '*' / '*.parquet')))])
per['date'] = pd.to_datetime(per.date); per['per'] = per.per.astype(float).round(2)
per = per.drop_duplicates(['date', 'code'])
say('PER rows', len(per), per.date.min().date(), per.date.max().date())
PE = per.pivot(index='date', columns='code', values='per')
CS = pd.DataFrame(P.C, index=IDX, columns=COLS)


def ttm(row):
    d = IDX[row]
    assert d in PE.index, d
    pe = PE.loc[d].reindex(codes); c = CS.loc[d].reindex(codes)
    return (c / pe).where(pe > 0).to_numpy(float)


SNAP = {2011 * 4 + 2: int(np.searchsorted(iv, np.datetime64('2012-01-02')))}
for kq in range(2011 * 4 + 3, 2014 * 4):
    SNAP[kq] = qrow(kq) + (15 if kq == 2012 * 4 + 1 else 10)
say('PER snapshots', {f'{k // 4}Q{k % 4 + 1}': str(IDX[r].date()) for k, r in SNAP.items()})
TT = {k: ttm(r) for k, r in SNAP.items()}
De = De_x.copy()
for kq in range(2011 * 4 + 3, 2014 * 4):
    De[:, kq - K0] = TT[kq] - TT[kq - 1]

# 月營收 B2 按季合計 ×單位
Rv = S71.rev_table(P.COLS); k3, _ = S71.scope_ratio(Rv, 3); Dm = S71._d_b2(Rv, k3)
ratios = []
for kq in range(2014 * 4, 2016 * 4):
    y, q = kq // 4, kq % 4 + 1
    ms = [pd.Period(f'{y}-{3 * q - 2 + i:02d}', 'M') for i in range(3)]
    rs = Rv.loc[ms].sum(min_count=3); rs.index = [str(c) for c in rs.index]
    xb = f[f.kq == kq].set_index('code').rev_s
    z = pd.concat([xb, rs], axis=1).dropna(); z = z[(z.iloc[:, 0] > 0) & (z.iloc[:, 1] > 0)]
    r_ = z.iloc[:, 0] / z.iloc[:, 1]
    ratios.append((f'{y}Q{q}', len(z), float(r_.median()), float((np.abs(r_ / 1000 - 1) < 0.01).mean())))
say('rev unit XBRL/monthly (quarter, n, median, share within 1% of 1000):', ratios)
Dr = Dr_x.copy()
for kq in range(2010 * 4, 2014 * 4):
    y, q = kq // 4, kq % 4 + 1
    ms = [pd.Period(f'{y}-{3 * q - 2 + i:02d}', 'M') for i in range(3)]
    if all(m in Dm.index for m in ms):
        s_ = Dm.loc[ms].sum(min_count=3); s_.index = [str(c) for c in s_.index]
        Dr[:, kq - K0] = s_.reindex(codes).to_numpy(float) * 1000.0
del Rv, Dm

Se_x, SDe_x = sue(De_x); Sr_x, _ = sue(Dr_x)      # XB（只用 XBRL）
Se_h, SDe_h = sue(De); Sr_h, _ = sue(Dr)          # PX 混合
# PX：2014Q1 前 SUE 設缺
k14 = 2014 * 4 - K0
Se_h[:, :k14] = np.nan
# 2016Q1 起混合與純 XBRL 的差（兩段式標準差，應只有浮點差）
k16 = 2016 * 4 - K0
for nm, a, b in (('eps', Se_h, Se_x), ('rev', Sr_h, Sr_x)):
    A, B = a[:, k16:], b[:, k16:]
    say(f'mine {nm} SUE 2016Q1+ hybrid vs XBRL: nan same', bool(np.array_equal(np.isnan(A), np.isnan(B))), 'max rel', float(np.nanmax(np.abs(A - B) / np.maximum(np.abs(B), 1e-12))))
say('mine D eps 2014Q1+ hybrid==XBRL', bool(np.array_equal(De[:, k14:], De_x[:, k14:], equal_nan=True)), 'rev', bool(np.array_equal(Dr[:, k14:], Dr_x[:, k14:], equal_nan=True)))

# ---------------------------------------------------------------- 可得日：A（缺→期限）與上傳日取大
av = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention' / 'data' / 'avail_dates.parquet', columns=['code', 'y', 'q', 'A'])
AV = {(c, y * 4 + q - 1): a for c, y, q, a in zip(av.code, av.y, av.q, av.A)}
fd = pd.concat([pd.read_parquet(p, columns=['code', 'year', 'season', 'uploaded_at']) for p in sorted(glob.glob(str(RAW / 'filing_dates' / '*' / '*.parquet')))])
fd['kq'] = fd.year * 4 + fd.season - 1
UP = pd.to_datetime(fd.uploaded_at).groupby([fd.code, fd.kq]).min().dt.normalize().to_dict()


def avail(c, kq):
    y, q = kq // 4, kq % 4 + 1
    a = AV.get((c, kq), pd.NaT)
    a = deadline(y, q) if pd.isna(a) else pd.Timestamp(a)
    u = UP.get((c, kq))
    return max(a, u) if u is not None else a


nonfin = np.array([not (isinstance(ind_last.get(c), str) and ind_last.get(c) in FIN) for c in COLS])
crow = np.array([cpos[c] for c in COLS])


def scores(Se, Sr, kq, k, kind, use_upload=True):
    s = Se[crow, kq - K0]; r = Sr[crow, kq - K0]
    dk = IDX[k]
    if use_upload:
        aok = np.array([avail(c, kq) <= dk for c in COLS])
    else:
        y, q = kq // 4, kq % 4 + 1; dl = deadline(y, q)
        aok = np.array([(pd.Timestamp(AV[(c, kq)]) if pd.notna(AV.get((c, kq), pd.NaT)) else dl) <= dk for c in COLS])
    ok = U[k] & nonfin & np.isfinite(s) & aok
    if kind == 'perp':
        ok &= np.isfinite(r)
    w = np.flatnonzero(ok)
    sc = np.full(P.N, np.nan)
    if len(w) < 50:
        return w, sc
    ps = pd.Series(s[w]).rank(pct=True).to_numpy()
    if kind == 'perp':
        pr = pd.Series(r[w]).rank(pct=True).to_numpy()
        b = np.polyfit(pr, ps, 1)            # 斜率、截距（自己的 OLS 寫法）
        sc[w] = ps - (b[1] + b[0] * pr)
    else:
        sc[w] = ps
    return w, sc


def build(Se, Sr, kq_start, shift, kind, filt):
    sig = np.zeros((P.T, P.N), bool); X = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); info = []
    for kq in range(kq_start, K1 + 1):
        k0 = qrow(kq)
        if k0 >= P.T or k0 < 61:
            continue
        w0, _ = scores(Se, Sr, kq, k0, kind)
        if len(w0) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        w, sc = scores(Se, Sr, kq, k, kind)
        if len(w) < 50:
            continue
        cand = w if filt is None else w[P.F_MA60[k, w]]
        o = cand[np.argsort(-sc[cand], kind='stable')]
        pool = o[:10]
        tgt = pool if filt is None else pool[P.RET20[k, pool] > 0.10]
        sig[k, tgt] = True; rank[k, tgt] = sc[tgt]; X[k, :] = True; X[k, pool] = False
        info.append(dict(kq=kq, fq=f'{kq // 4}Q{kq % 4 + 1}', k=int(k), sig_date=str(IDX[k].date()), n_tgt=int(len(tgt)), n_elig=int(len(w)),
                         targets=[COLS[j] for j in tgt], keep=[COLS[j] for j in pool]))
    sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sr, RQ={})


LEGS = {'Q': ('perp', None), 'QF': ('perp', 'F1'), 'QR': ('raw', None)}
DS = {'PX': (Se_h, Sr_h, 2014 * 4), 'XB': (Se_x, Sr_x, 2015 * 4)}
SIG = {}
t0 = time.time()
for ds, (Se, Sr, ks) in DS.items():
    for s in range(4):
        for x, (kind, filt) in LEGS.items():
            SIG[(ds, s, x)] = build(Se, Sr, ks, s, kind, filt)
say('signals built', round(time.time() - t0, 1), 's')

# ---------------------------------------------------------------- 與研究員 results.json 的 q_info（Q、位移 0）及 trades 對照
R = json.load(open(HERE.parent / 'results.json'))
for ds in ('PX', 'XB'):
    qi = R['q_info'][ds]; mine = SIG[(ds, 0, 'Q')]['info']
    same = len(qi) == len(mine) and all(a['sig_date'] == b['sig_date'] and a['targets'].split() == b['targets'] and a['n_elig'] == b['n_elig'] for a, b in zip(qi, mine))
    say(f'{ds} Q shift0: researcher quarters {len(qi)} mine {len(mine)}; targets & n_elig & dates identical: {same}; first {mine[0]["sig_date"]}')
    if not same:
        for a, b in zip(qi, mine):
            if a['targets'].split() != b['targets'] or a['n_elig'] != b['n_elig']:
                say('  diff', a['fq'], a['n_elig'], b['n_elig'], set(a['targets'].split()) ^ set(b['targets']))
say('PX n_elig min/median', min(x['n_elig'] for x in SIG[('PX', 0, 'Q')]['info']), int(np.median([x['n_elig'] for x in SIG[('PX', 0, 'Q')]['info']])),
    '2014Q1', SIG[('PX', 0, 'Q')]['info'][0]['n_elig'])
# PX 與 XB 2016Q1 起名單相同？
for s in range(4):
    r16 = qrow(2016 * 4) + s
    say('PX==XB from 2016Q1 shift', s, all(np.array_equal(SIG[('PX', s, x)]['sig'][r16:], SIG[('XB', s, x)]['sig'][r16:]) for x in LEGS))
# 上傳日規則多排除家數（PX 位移 0）
ex = {}
for x in SIG[('PX', 0, 'Q')]['info']:
    w1, _ = scores(Se_h, Sr_h, x['kq'], x['k'], 'perp', True); w0, _ = scores(Se_h, Sr_h, x['kq'], x['k'], 'perp', False)
    n = len(set(w0) - set(w1))
    if n:
        ex[x['fq']] = n
say('upload rule extra exclusions PX shift0:', len(ex), 'quarters', ex)
ra = R['acceptance']['upload_rule_extra_exclusions_PX']
say('  researcher nonzero quarters', sum(1 for v in ra.values() if v), 'same as mine:', {k: v for k, v in ra.items() if v} == ex)
# 上傳日 ≤ 訊號日（買進股票）、可得日
bad = 0; nchk = 0
for key, S in SIG.items():
    for x in S['info']:
        for c in x['targets']:
            nchk += 1
            u = UP.get((c, x['kq']))
            if (u is not None and u > IDX[x['k']]) or avail(c, x['kq']) > IDX[x['k']] or IDX[x['k']] <= deadline(x['kq'] // 4, x['kq'] % 4 + 1):
                bad += 1
say('PIT check (upload ≤ signal date, A ≤ signal date, signal date > deadline) on all targets:', nchk, 'bad', bad)
pickle.dump({k: v for k, v in SIG.items()}, open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/signals.pkl', 'wb'))
# 存 SUE 矩陣供 m3 用
np.savez_compressed('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/sue.npz', Se_h=Se_h, Sr_h=Sr_h, Se_x=Se_x, Sr_x=Sr_x, De=De, De_x=De_x,
                    codes=np.array(codes), K0=K0)
EL = {}
for ds, (Se, Sr, ks) in DS.items():
    EL[ds] = [(x['kq'], x['k']) + scores(Se, Sr, x['kq'], x['k'], 'perp') for x in SIG[(ds, 0, 'Q')]['info']]
pickle.dump(EL, open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/elig.pkl', 'wb'))
say('done')
