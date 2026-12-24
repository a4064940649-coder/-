#!/usr/bin/env python3
"""N07b F-CAP 獨立重算（獨立複核研究員）。

依據：agents/n07b_bear_contra_cap/PREREG.txt（定版）第三節 3.3、第四節 4.2～4.4、第十節；FCAP_QUESTIONS.md 的裁定（D-346、D-348）。
本程式沒有讀研究員的 fcaplib.py／fcap.py／n07blib.py，也沒有讀任何研究員的結果檔。
共用引擎照 PREREG 3.2：s140lib.load()（五個開關全開）、s10lib.make_signal_s10、s10lib.simulate_s10 W10_70 嚴成本。
共用檔都不改；面板快取用本程式自己的 scratchpad 目錄（從 s140 快取複製）。

算法（逐條對應 PREREG）：
  D_MA200B：TAIEX（agents/integrate_o6/data/taiex_twii.csv，sha 核對；刪 2026-09-20），MA200 含當天；
            on 時收盤 < MA200×0.98 轉 off；off 時收盤 > MA200×1.02 轉 on；起始狀態＝MA200 第一次有值那天收盤 ≥ MA200。
            面板日 t 的狀態＝TAIEX 在 t 的狀態（t 收盤得到，t+1 收盤執行）。
  建籃形成日 t（訓練窗 2016-01-29 ≤ t ≤ 2021-12-30）：state(t)＝off，且 state(t−1)＝on（轉弱）或 t 為月底最後交易日（off 期間月重建）。執行日 e＝t+1。
  合格：UA[t] 且 V60[t] ≥ 3,000 萬 且 nbar[t] ≥ 253 且 t ≥ 252（G[t−252] 有值）且不在該路徑 E0 於 t 收盤後的衛星持股
        （持股＝ent_t ≤ t < exit_t 的交易）。合格 < 20 → 不建籃、不計入比例，只記次數（Q10）。
  分數：CT12＝G[t−21]/G[t−252]−1；CT1＝G[t]/G[t−21]−1；取最低 5 檔，同分依代號由小到大。
  目標金額（MON M1）＝c × w50(e) × 0.5，w50(e)＝1 − E0 在 e 日收盤的個股市值占比（Q4，含現金）；每檔目標＝÷5。
  每檔：e 日收盤無成交或收盤 ≥ 漲停價 → 0（Q2 主口徑）；張數＝floor(每檔目標 ÷ (收盤×1000))；
        5% 上限：股數 ≤ int(0.05×AMT[e]/收盤)，張數取 floor(股數/1000)；嚴格口徑：AMT[e] < 1,000 萬 → 0，上限 1%。
  比例＝Σ 張數×1000×收盤 ÷ 目標（不含成本）。每（資金、位移、格）取訓練窗各次建籃比例的中位數。
  C*＝最小 c，使 c、c+10、c+20、c+30 萬 × 位移 0～3 × 兩格的 32 個中位數都 ≥ 0.60；c+30 萬 > 500 萬即找不到。
  另算（報告用）：累積淨值口徑（目標改用 E0 在 e 日的實際淨值）。

用法：python3 -I -B recheck.py selftest   （只跑 100 萬、150 萬，位移 0；核 E0@100 萬的五個統計量）
      python3 -I -B recheck.py full <out.json>
"""
import sys, json, hashlib, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]                    # research/tw_stock_selection
AG = ROOT / 'agents'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/indep_fcap')
TMP = SCR / 'cache'
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                           # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib   # noqa: E402
for _m, _a in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
               (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_m, _a, TMP)

TAIEX = AG / 'integrate_o6' / 'data' / 'taiex_twii.csv'
TAIEX_SHA = '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'
LT_RES = AG / 'long_timing' / 'results.json'                 # 只讀 main.D_MA200B.events 的日期與方向（PREREG K4）
TA, TB = pd.Timestamp('2016-01-29'), pd.Timestamp('2021-12-30')
CAPS = [int(x) for x in range(500_000, 5_000_001, 100_000)]  # 50 萬～500 萬，46 格
SHIFTS = (0, 1, 2, 3)
CELLS = ('CT12_HALF', 'CT1_HALF')
K = 5
THR = 0.60


def rss_gb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def taiex_state():
    assert hashlib.sha256(TAIEX.read_bytes()).hexdigest() == TAIEX_SHA
    t = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date')
    t = t[t.date != '2026-09-20'].reset_index(drop=True)
    c = t.close.to_numpy(float)
    ma = pd.Series(c).rolling(200, min_periods=200).mean().to_numpy()
    first = int(np.flatnonzero(np.isfinite(ma))[0])
    st = np.zeros(len(c), bool)
    s = bool(c[first] >= ma[first])
    for i in range(first, len(c)):
        if s and c[i] < ma[i] * 0.98:
            s = False
        elif (not s) and c[i] > ma[i] * 1.02:
            s = True
        st[i] = s
    return pd.DatetimeIndex(t.date), st, first


def k4_check(td, st):
    """事件＝TAIEX 日 i 的目標狀態（前一日狀態）改變；2008-01-02 起；與 LONG-TIMING 的 25 筆比日期與方向。"""
    ds = td.strftime('%Y-%m-%d')
    tgt = np.r_[False, st[:-1]]
    i0 = int(np.searchsorted(np.asarray(ds), '2008-01-02'))
    ev = [(ds[i], 'entry' if tgt[i] else 'exit') for i in range(i0 + 1, len(ds)) if tgt[i] != tgt[i - 1]]
    lt = [(e['date'], e['dir']) for e in json.loads(LT_RES.read_text())['main']['D_MA200B']['events']]
    return dict(n=len(ev), n_lt=len(lt), identical=ev == lt)


def build_schedule(P, td, st):
    s = pd.Series(st, index=td)
    miss = pd.DatetimeIndex(P.IDX).difference(td)
    assert len(miss) == 0, f'面板日不在 TAIEX：{len(miss)}'
    on = s.reindex(pd.DatetimeIndex(P.IDX)).to_numpy(bool)
    idx = pd.DatetimeIndex(P.IDX)
    per = idx.to_period('M')
    mend = np.r_[per[1:] != per[:-1], True]
    rows = []
    for t in range(1, P.T - 1):
        if idx[t] < TA or idx[t] > TB:
            continue
        if on[t]:
            continue
        if on[t - 1] or mend[t]:
            rows.append(t)
    return on, mend, rows


def base_eligible(P, UA, t):
    nbar = P._nbar[t]
    ok = UA[t] & (np.nan_to_num(P.V60s[t].astype(np.float64), nan=0.0) >= 3e7) & (nbar >= 253) & (t >= 252)
    G = P.G
    ok &= np.isfinite(G[t]) & np.isfinite(G[t - 21]) & np.isfinite(G[t - 252])
    return ok


def scores(P, t):
    G = P.G
    with np.errstate(divide='ignore', invalid='ignore'):
        ct12 = G[t - 21] / G[t - 252] - 1
        ct1 = G[t] / G[t - 21] - 1
    return dict(CT12_HALF=ct12, CT1_HALF=ct1)


def pick(P, ok, sc):
    idx = np.flatnonzero(ok & np.isfinite(sc))
    if len(idx) == 0:
        return idx
    o = idx[np.lexsort((P.COLS[idx], sc[idx]))]               # 分數小者優先，同分代號小者優先
    return o[:K]


def fill(P, e, names, target, strict):
    per = target / K
    tot = 0.0
    for j in names:
        px = P.C[e, j]
        if not (np.isfinite(px) and px > 0):
            continue
        if px >= P.LIMUP[e, j] - 1e-9:
            continue
        amt = P.AMT[e, j]
        lots = int(np.floor(per / (px * 1000.0)))
        if strict:
            if not (np.isfinite(amt) and amt >= 1e7):
                continue
            capp = 0.01
        else:
            capp = 0.05
        if np.isfinite(amt):
            lots = min(lots, int(capp * amt / px) // 1000)
        if lots > 0:
            tot += lots * 1000.0 * px
    return tot / target if target > 0 else np.nan


def holdings_at(lg, t):
    if not len(lg):
        return np.array([], int)
    m = (lg['ent_t'].to_numpy() <= t) & (lg['exit_t'].to_numpy() > t)
    return lg['j'].to_numpy()[m]


def run(caps, shifts, out=None, selftest=False):
    t0 = time.time()
    P, UA, UT, RT = B.load()
    P._nbar = np.cumsum(P.MK > 0, axis=0).astype(np.int32)
    s19lib.e50_fix_suspension  # 已在 load() 內呼叫
    td, st, first = taiex_state()
    k4 = k4_check(td, st)
    print('K4', k4, flush=True)
    assert k4['identical'], 'K4 不符'
    on, mend, rows = build_schedule(P, td, st)
    idx = pd.DatetimeIndex(P.IDX)
    base = {t: base_eligible(P, UA, t) for t in rows}
    SC = {t: scores(P, t) for t in rows}
    meta = dict(n_builds_schedule=len(rows), n_transitions=int(sum(1 for t in rows if on[t - 1])),
                k6_eligible_20160129=int(base[rows[0]].sum()) if idx[rows[0]] == TA else None,
                first_build=str(idx[rows[0]].date()) if rows else None)
    print('schedule', meta, round(time.time() - t0, 1), 's', flush=True)
    res = {}
    e0chk = None
    for s in shifts:
        S0 = s10lib.make_signal_s10(P, UT, RT, shift=s)
        for c in caps:
            nav, lg, stt = B.sim(P, S0, UT, cap=float(c))
            sf = stt['stockfrac'].reindex(idx).to_numpy()
            navv = nav.reindex(idx).to_numpy()
            if s == 0 and c == 1_000_000:
                D0, DE = P.IDX[P.t0], P.IDX[-1]
                D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
                e0chk = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
                             n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
                e0chk['ok'] = bool(all(abs(e0chk[k] - B.TARGET[k]) < 1e-9 for k in ('since2019', 'full', 'maxdd'))
                                   and e0chk['n_closed'] == B.TARGET['n_closed'] and e0chk['n_all'] == B.TARGET['n_all'])
                assert e0chk['ok'], f'E0@100 萬與正式數字不符 {e0chk}'
            for cell in CELLS:
                for mode in ('main', 'strict', 'cumnav'):
                    r = []; nskip = 0
                    for t in rows:
                        e = t + 1
                        ok = base[t].copy()
                        h = holdings_at(lg, t)
                        if len(h):
                            ok[h] = False
                        if ok.sum() < 20:
                            nskip += 1; continue
                        names = pick(P, ok, SC[t][cell])
                        w50 = 1.0 - sf[e]
                        tgt = (navv[e] if mode == 'cumnav' else c) * w50 * 0.5
                        r.append(fill(P, e, names, tgt, strict=(mode == 'strict')))
                    r = np.array(r, float)
                    res[f'{c}|{s}|{cell}|{mode}'] = dict(median=float(np.median(r)) if len(r) else None, min=float(r.min()) if len(r) else None,
                                                        n=int(len(r)), n_skip_lt20=nskip, ratios=[float(v) for v in r])
            print(f'shift {s} cap {c/1e4:.0f}萬 done  {time.time()-t0:.0f}s rss {rss_gb():.2f}GB', flush=True)
            del nav, lg, stt; gc.collect()
            assert rss_gb() < 3.0, '記憶體 > 3GB'
    out_d = dict(meta=meta, k4=k4, e0_check=e0chk, results=res)
    if not selftest:
        for mode in ('main', 'strict', 'cumnav'):
            out_d[f'cstar_{mode}'] = cstar(res, caps, shifts, CELLS, mode)
            for cell in CELLS:
                out_d[f'cstar_{mode}_{cell}'] = cstar(res, caps, shifts, (cell,), mode)
    if out:
        Path(out).write_text(json.dumps(out_d, ensure_ascii=False, indent=1))
    return out_d


def cstar(res, caps, shifts, cells, mode):
    def ok(c):
        return all(res[f'{c}|{s}|{cell}|{mode}']['median'] is not None and res[f'{c}|{s}|{cell}|{mode}']['median'] >= THR
                   for s in shifts for cell in cells)
    for i, c in enumerate(caps):
        if i + 3 >= len(caps):
            return None
        if all(ok(caps[i + d]) for d in range(4)):
            return c
    return None


if __name__ == '__main__':
    import os
    os.nice(19)
    if sys.argv[1] == 'selftest':
        d = run([1_000_000, 1_500_000], (0,), selftest=True)
        print('E0 check', d['e0_check'], 'TARGET', B.TARGET)
        for k, v in d['results'].items():
            print(k, v['median'], v['min'], v['n'], v['n_skip_lt20'])
    else:
        d = run(CAPS, SHIFTS, out=sys.argv[2])
        print({k: v for k, v in d.items() if k.startswith('cstar')})
