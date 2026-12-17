#!/usr/bin/env python3
"""S152 機制檢驗（描述；只用訓練窗 2016-02 → 2021-12-30；不扣成本；不作判定、不選格）。PREREG 第七節。
董事長變更：CHX（非例行）、ROUTINE（其餘）；池內（列 a−1 在 UA）；a 日開盤買 → a＋H−1 日收盤，H＝5／20／60／120；
解除全額交割／變更交易方法：ALL（不設流動性門檻）、L（UL）、U（UA）；d＋1 日開盤買 → d＋H 日收盤，H＝5／20／60。
每筆減同窗 0050 含息（開盤 → 收盤），另減同窗「UA 池等權平均」。整個持有窗必須落在訓練窗內（出場列 ≤ 2021-12-30）；驗證窗的事件一筆都不算。
n < 30 的組只報筆數，不報平均。t＝事件層；t_month＝先按進場月份平均、再對月份做 t（處理同月群聚）。
輸出 mech_train.json。PREREG.txt 的 sha256 與登記程式碼 sha256 必須相符；mech_train.json 已存在就拒絕重跑。python3 -I -B mech_train.py"""
import sys, json, hashlib, time, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s152lib as L
from s152lib import B

H0 = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(H0 / 'PREREG.txt') == (H0 / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 sha256 不符'
for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H0 / 'PREREG.txt').read_text()):
    assert sha((H0 / n).resolve()) == v, f'{n} 在登記後被改過'
assert not (H0 / 'mech_train.json').exists(), 'mech_train.json 已存在，拒絕重跑'
t0 = time.time()
P, UA, UT, RT = B.load()
UL = L.loose_pool(P, UA)
EV = L.Events(P)
idx = pd.DatetimeIndex(P.IDX)
lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
TAi, TBi = lastb('2016-02-01'), lastb('2022-01-01')
O, C, G = P.O, P.CF, P.G
MINN = 30


def study(ent, j, Hs, label):
    """ent＝進場列（開盤買），出場＝ent＋H−1 列收盤。只留 ent−1 > TAi 且 ent＋H−1 ≤ TBi。"""
    out = {}
    for Hh in Hs:
        ok = (ent - 1 > TAi) & (ent + Hh - 1 <= TBi)
        e, jj = ent[ok], j[ok]
        assert len(e) == 0 or (e + Hh - 1).max() <= TBi
        with np.errstate(invalid='ignore', divide='ignore'):
            r = C[e, jj] / O[e, jj] * G[e + Hh - 1, jj] / G[e, jj] - 1
            rb = P.E50[e + Hh - 1] / P.E50O[e] - 1
            rp = np.full(len(e), np.nan)
            for u in np.unique(e):
                m = UA[u - 1]
                x = C[u, m] / O[u, m] * G[u + Hh - 1, m] / G[u, m] - 1
                rp[e == u] = np.nanmean(x)
        fin = np.isfinite(r)
        o = dict(n_events=int(len(e)), n_valid=int(fin.sum()), n_dropped_nan=int((~fin).sum()))
        if fin.sum() >= MINN:
            mon = idx[e[fin]].to_period('M').astype(str)
            for nm, ex in (('raw', r[fin]), ('vs_0050', (r - rb)[fin]), ('vs_pool_ew', (r - rp)[fin])):
                mm = pd.Series(ex).groupby(np.asarray(mon)).mean()
                o[nm] = dict(mean_pct=float(ex.mean() * 100), median_pct=float(np.median(ex) * 100), win=float((ex > 0).mean()),
                             t=float(ex.mean() / ex.std(ddof=1) * np.sqrt(len(ex))), n_months=int(len(mm)),
                             t_month=float(mm.mean() / mm.std(ddof=1) * np.sqrt(len(mm))) if len(mm) > 2 else None,
                             p10_pct=float(np.quantile(ex, 0.1) * 100), p90_pct=float(np.quantile(ex, 0.9) * 100))
        else:
            o['note'] = f'n < {MINN}：資料不足，不報平均'
        out[f'H{Hh}'] = o
    print(label, json.dumps(out, ensure_ascii=False), flush=True)
    return out


res = dict(PREREG_sha256=(H0 / 'PREREG.sha256').read_text().split()[0], window=[str(idx[TAi].date()), str(idx[TBi].date())],
           note='訓練窗內事件；不扣成本（來回嚴成本約 1.0%～1.2%，冷門股加倍約 2%～2.4%）；含息；持有窗內下市或無價者剔除（n_dropped_nan，會使平均偏樂觀）', chairman={}, fd={})
ch = EV.chair
a, j = ch['a'].to_numpy(), ch['j'].to_numpy()
inp = UA[a - 1, j]
for nm, m in (('CHX', ch['chx'].to_numpy() & inp), ('ROUTINE', ~ch['chx'].to_numpy() & inp)):
    res['chairman'][nm] = study(a[m], j[m], (5, 20, 60, 120), nm)
# 公告前 20 日（a−21 收盤 → a−1 收盤）減 0050：描述事件發生前的狀態
m = ch['chx'].to_numpy() & inp & (a - 1 > TAi) & (a - 1 <= TBi)
with np.errstate(invalid='ignore', divide='ignore'):
    pre = G[a[m] - 1, j[m]] / G[a[m] - 21, j[m]] - 1 - (P.E50[a[m] - 1] / P.E50[a[m] - 21] - 1)
pre = pre[np.isfinite(pre)]
res['chairman']['CHX_pre20_vs_0050'] = dict(n=int(len(pre)), mean_pct=float(pre.mean() * 100), median_pct=float(np.median(pre) * 100), t=float(pre.mean() / pre.std(ddof=1) * np.sqrt(len(pre))))
fd = EV.fd
d, j = fd['d'].to_numpy(), fd['j'].to_numpy()
for nm, m in (('ALL', np.ones(len(fd), bool)), ('L', UL[d, j]), ('U', UA[d, j])):
    res['fd'][nm] = study(d[m] + 1, j[m], (5, 20, 60), 'FD_' + nm)
tr = (d > TAi) & (d <= TBi)
res['fd']['liquidity_train_all'] = dict(n=int(tr.sum()), v60_wan_median=float(np.nanmedian(P.V60s[d[tr], j[tr]].astype(float)) / 1e4),
                                        n_v60_ge_300wan=int((P.V60s[d[tr], j[tr]] >= 3e6).sum()), n_v60_ge_1000wan=int((P.V60s[d[tr], j[tr]] >= 1e7).sum()),
                                        n_close_lt10=int((P.C[d[tr], j[tr]] < 10).sum()))
res['meta'] = dict(runtime_s=round(time.time() - t0, 1), max_row_used=int(TBi), max_row_date=str(idx[TBi].date()))
(H0 / 'mech_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(res['meta'])
