#!/usr/bin/env python3
"""MIX-05 治理標準附帶報告 4.4(c) 的 V_MIX05 v1.1（GOV；T3；D-044、D-045、D-047）。

用法：cd governance && python3 -I -B mix05_v_calc_v11.py   → 輸出 governance/MIX05_V_VALUES_v11.txt（決定性；不含時間戳）

v1.1（D-047，更正 D-046）：v1.0（mix05_v_calc.py、MIX05_V_VALUES.txt）不改；口徑同 D-045，另加逐位置篩選——每個讀法的每個窗位置
（終點固定窗亦同），條數須 ≥30 才可估（THR）。各組列合格位置中的最大值、該位置條數與起迄、合格位置數；V_MIX05＝全部合格讀法的最大值。
另列敏感度表（門檻 ≥10／≥30／≥50／≥100 各自的最大值），只報告，不採用。條數：日／月為該頻條數，日＋月為兩者合計。

口徑（D-045：規則不清時取較嚴，全部讀法取最大值）
- 方法＝governance/c3_v_calc_v11.py（凍結 sha d0acab84…，本程式 import 其函式，不改）：同一白名單判欄、排除清單（S77、pre_holiday、NEW-10、
  NEW-06／NEW-06-POST／NEW-06R 整檔不讀）、禁區過濾、帳本只讀前 338 行、近似 B-VOL、成員 (i)(ii)、覆蓋 {完整, ≥98%, min_obs24}、
  口徑 {V_abs, V_IR0050, V_IRBVOL_d, V_IRBVOL_dt}、日 ×252、月 ×12、日＋月合併。MIX-05 自身 nav_hist 的 M3、M4 依白名單為 S 類，已在試驗集合內。
- 範圍兩種，都算：
    「全帳」＝c3_v_calc_v11 全帳方法（日頻全部白名單序列＋o5 月頻訊號窗＋S78／S81／S85 月超額）；頻率組 日／月／日＋月。
    「F13 日頻」＝帳本家族 F13_MULTIFACTOR 的日頻序列（mix02、mix03、mix04、mix05/nav_hist），頻率組只有 日。
- 窗長 L＝490／735／980／1,225 個網格交易日（benchmark/out/review/bvol_grid_daily.csv.gz 日曆）。位置兩種，都算：
    「終點固定」＝終點 2026-10-22（含）往前 L 日；
    「滾動」＝網格日曆上全部可用位置（起點第 1 日起、終點不晚於網格末日 2026-11-20），逐日滾動。
- V_MIX05＝全部讀法估值的最大值（年化）；每期（日）＝年化／252。附帶報告 4.4(c)：V_ann＝max(0.25, V_F, V_MIX05)，本檔一併列出。
- 計算：終點固定窗以 c3_v_calc_v11.run_readings 原函式逐窗計算（官方值）；滾動窗以累積和（cumsum）快速引擎計算同一公式，
  先在終點固定窗與原函式逐讀法核對（|Δ|≤1e-9 且條數相同，不符即拒絕），再用於全部位置。成員 (i) 的「窗內逐位元相同只留第一條」
  在快速引擎以 64 位元位置加權雜湊（種子 20261231 產生權重）判定；月頻部分與原函式相同（逐欄 sha256）。
- 只用 2026-12-31 以前的已保存序列（帳本前 338 行所列檔，最晚觀測 2026-11-20）；不讀 MIX-05 前推序列、live_tracking、禁區、NEW-06*、MIX-07、C3。
- 不產生 p 值；不寫任何其他檔案。
"""
from __future__ import annotations
import hashlib, importlib.util, math, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
V11_FILE = HERE / 'c3_v_calc_v11.py'
V11_SHA = 'd0acab841a61137f0201a0a01a157f476f399e5e2d5cf372732357915a780ef9'
V11_OUT_SHA = '8c58cedd076b4998b838d86d9b42bf0f0bbecf83991396c15ae258dae7f80634'
V_F_V11 = 0.7962588181465327
ADDENDUM = ROOT / 'agents/mix05/GOV_ADDENDUM_PREREG.txt'
OUT = HERE / 'MIX05_V_VALUES_v11.txt'
THR = 30                      # D-047：條數 ≥30 才可估（採用）
SENS = [10, 30, 50, 100]      # D-047：敏感度表門檻（只報告，不採用）
HASH_SEED = 20261231
LENS = [490, 735, 980, 1225]
FIX_END = '2026-10-22'
DATA_CUTOFF = pd.Timestamp('2026-12-31')
TOL = 1e-9

if hashlib.sha256(V11_FILE.read_bytes()).hexdigest() != V11_SHA:
    raise SystemExit('拒絕：c3_v_calc_v11.py sha 與凍結值不符')
_spec = importlib.util.spec_from_file_location('c3v11', V11_FILE)
V = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(V)
COVS, MEMS, MEAS = V.COVS, V.MEMS, V.MEAS


# ------------------------------------------------------------ 資料載入（同 c3_v_calc_v11.main 前半）
def load_all():
    rows = V.registry_rows()
    V.sha_file(HERE / 'mtlib.py'); V.sha_file(HERE / 'MULTIPLE_TESTING_SPEC.txt'); V.sha_file(V11_FILE)
    if V.sha_file(HERE / 'C3_V_VALUES_v11.txt') != V11_OUT_SHA:
        raise SystemExit('拒絕：C3_V_VALUES_v11.txt sha 與凍結值不符')
    V.sha_file(ADDENDUM)
    grid = pd.read_csv(V.GRID, parse_dates=['date']).set_index('date'); V.sha_file(V.GRID)
    gcols = [c for c in grid.columns if V.re.fullmatch(r'BVOL\d\d', c)]
    if grid[['rf', 'B0050'] + gcols].isna().any().any():
        raise SystemExit('拒絕：網格有缺值')
    levels = np.array([int(c[4:]) / 100 for c in gcols])
    cal = grid.index
    fam, files, excluded = {}, {}, []
    for x in rows:
        cov = x['序列覆蓋']
        if not (cov.startswith('完整') or cov.startswith('部分')):
            continue
        rid, f = x['題目代號'], x['序列檔'].strip()
        if rid in V.EXCL_IDS:
            excluded.append((x['序'], rid, f, V.EXCL_IDS[rid])); continue
        V.guard(V.AG / f)
        if 'family_excess' in f:
            files.setdefault('o5', []).append(rid); continue
        files.setdefault(f, []).append(rid); fam.setdefault(f, set()).add(x['家族'])
    o5_ids = files.pop('o5')
    if set(files) != set(V.WL):
        raise SystemExit('拒絕：序列檔清單與白名單不一致')
    daily, mexcess, names, cls11, wl_rows, nonret, used = {}, {}, {}, {}, [], [], []
    for f in sorted(files):
        raw = V.read_raw(f)
        c11, k11 = V.classify_v11(f, raw, nonret, wl_rows)
        for c, k in k11.items():
            cls11[(f, c)] = k
        names[f] = list(c11)
        tgt = mexcess if f in V.MONTHLY_EXCESS else daily
        for c, s in c11.items():
            tgt[f'{f}::{c}'] = s
        used.append((','.join(files[f]), f, len(c11), '/'.join(sorted(fam[f]))))
    last_obs = max([s.dropna().index.max() for s in daily.values()])
    if last_obs > DATA_CUTOFF:
        raise SystemExit('拒絕：有 2026-12-31 以後的觀測')
    if hashlib.sha256((V.O5 / 'family_members.csv').read_bytes()).hexdigest() != V.O5_MEMBERS_SHA:
        raise SystemExit('拒絕：o5 族群檔 sha 不符凍結值')
    V.sha_file(V.O5 / 'family_members.csv')
    fe = pd.read_parquet(V.O5 / 'family_excess.parquet'); V.sha_file(V.O5 / 'family_excess.parquet')
    fr = pd.read_parquet(V.O5 / 'family_ret.parquet'); V.sha_file(V.O5 / 'family_ret.parquet')
    bench = pd.read_parquet(V.O5 / 'bench.parquet'); V.sha_file(V.O5 / 'bench.parquet')
    o5_start = list(fe.index); o5_end = []
    gb = grid['B0050']
    for i, t in enumerate(o5_start):
        if i + 1 < len(o5_start):
            o5_end.append(o5_start[i + 1]); continue
        errs = [(abs((1 + gb[(cal > t) & (cal <= d)]).prod() - 1 - bench['r0050'].iloc[i]), d) for d in cal[cal > t][:40]]
        e_best, d_best = min(errs) if errs else (1.0, pd.NaT)
        o5_end.append(d_best if e_best < 1e-3 else pd.NaT)
    o5_end = pd.DatetimeIndex(o5_end)
    f13 = [f for f in names if fam[f] == {'F13_MULTIFACTOR'} and f not in V.MONTHLY_EXCESS]
    return dict(grid=grid, gcols=gcols, levels=levels, cal=cal, daily=daily, mexcess=mexcess, names=names, cls11=cls11,
                fe=fe, fr=fr, o5_start=o5_start, o5_end=o5_end, used=used, excluded=excluded, o5_ids=o5_ids, f13=f13,
                nonret=nonret, last_obs=last_obs)


# ------------------------------------------------------------ 快速日頻引擎（累積和）
def daily_engine(Rdf, grid, gcols, levels, lens):
    """Rdf：網格日曆 × K（NaN＝無觀測）。回傳 {L: dict(n, okstd, sr{meas}, hash)}，各為 (P×K)；SR 已年化（×√252）。"""
    cal = grid.index; Tg = len(cal)
    R = Rdf.to_numpy(float); K = R.shape[1]
    m = np.isfinite(R).astype(float); R0 = np.where(m > 0, R, 0.0); LR0 = np.where(m > 0, np.log1p(np.where(m > 0, R, 0.0)), 0.0)
    rf = grid['rf'].to_numpy(); b50 = grid['B0050'].to_numpy(); G = grid[gcols].to_numpy(); LG = np.log1p(G)
    rng = np.random.default_rng(HASH_SEED)
    w = rng.integers(0, np.iinfo(np.uint64).max, size=Tg, dtype=np.uint64, endpoint=True) | np.uint64(1)
    U = np.where(m > 0, R, np.inf).astype(np.float64).view(np.uint64)
    out = {}
    for L in lens:
        P = Tg - L + 1
        out[L] = dict(n=np.zeros((P, K), np.int32), okstd=np.zeros((P, K), bool), hash=np.zeros((P, K), np.uint64),
                      sr={k: np.full((P, K), np.nan) for k in MEAS}, flag={k: np.zeros((P, K), bool) for k in MEAS})
    CH = 600
    z = lambda A: np.vstack([np.zeros((1,) + A.shape[1:], A.dtype), np.cumsum(A, axis=0, dtype=A.dtype)])
    for c0 in range(0, K, CH):
        sl = slice(c0, min(K, c0 + CH))
        mm, r, lr = m[:, sl], R0[:, sl], LR0[:, sl]
        C = dict(n=z(mm), r=z(r), rr=z(r * r), lr=z(lr), lrlr=z(lr * lr), mrf=z(mm * rf[:, None]), mrf2=z(mm * (rf * rf)[:, None]),
                 rrf=z(r * rf[:, None]), mb=z(mm * b50[:, None]), mbb=z(mm * (b50 * b50)[:, None]), rb=z(r * b50[:, None]))
        with np.errstate(over='ignore'):
            CH_ = z(U[:, sl] * w[:, None])
        for L in lens:
            P = Tg - L + 1
            D = {k: v[L:L + P] - v[0:P] for k, v in C.items()}
            n = np.rint(D['n']).astype(np.int64)
            o = out[L]
            o['n'][:, sl] = n
            with np.errstate(over='ignore'):
                o['hash'][:, sl] = CH_[L:L + P] - CH_[0:P]
            with np.errstate(invalid='ignore', divide='ignore'):
                nf = n.astype(float)
                vr = (D['rr'] - D['r'] ** 2 / nf)
                clear = (n >= 2) & (vr > 1e-6 * D['rr'] / nf)
                o['okstd'][:, sl] = clear
                o.setdefault('_unc', []).append((sl, (n >= 2) & ~clear))   # 不確定者交原式（std(ddof=1)>0）逐窗重判

                Ce = {k: C[k][L:L + P] for k in ('rr', 'mrf2', 'mbb')}   # 累積和量級（相消誤差的尺度）
                for ms_, (Sx, Sxx, sc_) in (('V_abs', (D['r'] - D['mrf'], D['rr'] - 2 * D['rrf'] + D['mrf2'], Ce['rr'] + Ce['mrf2'])),
                                            ('V_IR0050', (D['r'] - D['mb'], D['rr'] - 2 * D['rb'] + D['mbb'], Ce['rr'] + Ce['mbb']))):
                    srv, flg = sr_flag(Sx, Sxx, nf, sc_)
                    o['sr'][ms_][:, sl] = srv; o['flag'][ms_][:, sl] = flg
                slr = np.sqrt((D['lrlr'] - D['lr'] ** 2 / nf) / (nf - 1.0))           # 對數報酬標準差（每期）
                sig = slr * math.sqrt(252)
                gi = np.argmin(np.abs(levels[None, None, :] - sig[:, :, None]), axis=2)
            o.setdefault('_gi', {})[c0] = gi
            o.setdefault('_D', {})[c0] = (D, nf, slr, C['rr'][L:L + P], C['mrf2'][L:L + P])
        # B-VOL：逐網格格位
        for j in range(len(gcols)):
            bj, lbj = G[:, j], LG[:, j]
            Cj = dict(mb=z(mm * bj[:, None]), mbb=z(mm * (bj * bj)[:, None]), rb=z(r * bj[:, None]), mlb=z(mm * lbj[:, None]),
                      mlbb=z(mm * (lbj * lbj)[:, None]), mbrf=z(mm * (bj * rf)[:, None]))
            for L in lens:
                P = Tg - L + 1
                o = out[L]; gi = o['_gi'][c0]; D, nf, slr, Crr, Cmrf2 = o['_D'][c0]; Cmbb = Cj['mbb'][L:L + P]
                sel = gi == j
                if not sel.any():
                    continue
                Dj = {k: v[L:L + P] - v[0:P] for k, v in Cj.items()}
                with np.errstate(invalid='ignore', divide='ignore'):
                    srd, fd = sr_flag(D['r'] - Dj['mb'], D['rr'] - 2 * Dj['rb'] + Dj['mbb'], nf, Crr + Cmbb)
                    sb = np.sqrt((Dj['mlbb'] - Dj['mlb'] ** 2 / nf) / (nf - 1.0))
                    h = slr / sb
                    Sx = D['r'] - h * Dj['mb'] - (1 - h) * D['mrf']
                    Sxx = (D['rr'] + h * h * Dj['mbb'] + (1 - h) ** 2 * D['mrf2'] - 2 * h * Dj['rb'] - 2 * (1 - h) * D['rrf']
                           + 2 * h * (1 - h) * Dj['mbrf'])
                    srt, ft = sr_flag(Sx, Sxx, nf, Crr + h * h * Cmbb + (1 - h) ** 2 * Cmrf2)
                    ft = ft | ~np.isfinite(h)
                blk_d = o['sr']['V_IRBVOL_d'][:, sl]; blk_t = o['sr']['V_IRBVOL_dt'][:, sl]
                blk_d[sel] = srd[sel]; blk_t[sel] = srt[sel]
                o['sr']['V_IRBVOL_d'][:, sl] = blk_d; o['sr']['V_IRBVOL_dt'][:, sl] = blk_t
                fb_d = o['flag']['V_IRBVOL_d'][:, sl]; fb_t = o['flag']['V_IRBVOL_dt'][:, sl]
                fb_d[sel] = fd[sel]; fb_t[sel] = ft[sel]
                o['flag']['V_IRBVOL_d'][:, sl] = fb_d; o['flag']['V_IRBVOL_dt'][:, sl] = fb_t
        for L in lens:
            out[L]['_gi'].pop(c0); out[L]['_D'].pop(c0)
    # 數值條件差（相消）者以原公式逐窗直接重算（同 c3_v_calc_v11.sr_vec／irbvol），使結果與原函式一致
    nfix = {}
    for L in lens:
        o = out[L]; o.pop('_gi', None); o.pop('_D', None)
        unc = np.zeros_like(o['okstd'])
        for sl_, u_ in o.pop('_unc', []):
            unc[:, sl_] = u_
        ps, ks = np.nonzero(unc)
        nfix[(L, 'okstd')] = len(ps)
        print(f'[okstd] L{L} {len(ps)}', file=sys.stderr, flush=True)
        for p, k in zip(ps, ks):
            w = R[p:p + L, k]; w = w[np.isfinite(w)]
            o['okstd'][p, k] = bool(len(w) >= 2 and np.std(w, ddof=1) > 0)
        for ms in MEAS:
            o['flag'][ms] |= unc
            ps, ks = np.nonzero(o['flag'][ms] & (o['n'] >= 2))
            nfix[(L, ms)] = len(ps)
            print(f'[exact] L{L} {ms} {len(ps)}', file=sys.stderr, flush=True)
            for p in np.unique(ps):                      # 同一窗位的標記欄一次交原式（逐欄計算，與單欄呼叫相同）
                kk = ks[ps == p]
                o['sr'][ms][p, kk] = exact_sr(R[p:p + L][:, kk], rf[p:p + L], b50[p:p + L], G[p:p + L], levels, ms)
        o.pop('flag')
    return out, nfix


def exact_sr(r, rfw, b50w, Gw, levels, ms):
    """單欄單窗，逐字依 c3_v_calc_v11：sr_vec(x)（nanmean／nanstd ddof 1）；IRBVOL 依 irbvol()。年化 ×√252。"""
    with np.errstate(invalid='ignore', divide='ignore'):
        R1 = r if r.ndim == 2 else r[:, None]
        if ms == 'V_abs':
            v = V.sr_vec(R1 - rfw[:, None])
        elif ms == 'V_IR0050':
            v = V.sr_vec(R1 - b50w[:, None])
        else:
            d1, d2 = V.irbvol(R1, rfw, Gw, levels, 252)
            v = (d1 if ms == 'V_IRBVOL_d' else d2)
        v = np.asarray(v, float)
    return v * math.sqrt(252)


def sr_flag(Sx, Sxx, nf, scale):
    """累積和求每期 SR（年化）；相消嚴重（窗內離差平方和 ≤1e-6×均方和，或 ≤1e-6×累積和量級 scale）或非有限者標記，交 exact_sr 重算。"""
    with np.errstate(invalid='ignore', divide='ignore'):
        css = Sxx - Sx * Sx / nf
        var = css / (nf - 1.0)
        sr = (Sx / nf) / np.sqrt(var) * math.sqrt(252)
        flag = ~(css > 1e-6 * Sxx) | ~(css > 1e-6 * scale) | ~np.isfinite(sr)
    return sr, flag


def daily_stats(E, L, p, cov, strat_mask, dedup):
    """單一窗：回傳 {meas: (n, S, SS)}（年化 SR 的條數、和、平方和；只計有限值）及 {meas: var}。"""
    n = E['n'][p]
    if cov == '完整':
        kd = n == L
    elif cov == '≥98%':
        kd = n >= 0.98 * L
    else:
        kd = n >= 24
    sel = kd & E['okstd'][p]
    if strat_mask is not None:
        sel = sel & strat_mask
    idx = np.flatnonzero(sel)
    if dedup and len(idx):
        _, first = np.unique(E['hash'][p][idx], return_index=True)
        idx = idx[np.sort(first)]
    st = {}
    for ms in MEAS:
        s = E['sr'][ms][p][idx]; s = s[np.isfinite(s)]
        st[ms] = (len(s), float(s.sum()), float((s * s).sum()))
    return st


def var_from(n, S, SS):
    return (SS - S * S / n) / (n - 1) if n >= 2 else float('nan')


# ------------------------------------------------------------ 月頻（逐欄 sha256 去重，同原函式）
def monthly_stats(X, a_, b_, T, strat_keep, cache):
    cal, grid, gcols, levels = X['cal'], X['grid'], X['gcols'], X['levels']
    o5_start, o5_end, fe, fr = X['o5_start'], X['o5_end'], X['fe'], X['fr']
    if 'pre' not in cache:   # 預算：o5 窗（起、迄、起點後第一個交易日）與曆月（首、末交易日）；條件同 c3_v_calc_v11.run_readings
        S_ = np.array([np.datetime64(s) for s in o5_start], 'datetime64[ns]')
        E_ = np.array([np.datetime64('NaT') if pd.isna(e) else np.datetime64(e) for e in o5_end], 'datetime64[ns]')
        NX = np.array([np.datetime64(cal[cal > s][0]) if (cal > s).any() else np.datetime64('NaT') for s in o5_start], 'datetime64[ns]')
        pm = cal.to_period('M'); mlist = pd.PeriodIndex(sorted(set(pm)), freq='M')
        MF = np.array([np.datetime64(cal[pm == mo][0]) for mo in mlist], 'datetime64[ns]')
        ML = np.array([np.datetime64(cal[pm == mo][-1]) for mo in mlist], 'datetime64[ns]')
        cache['pre'] = (S_, E_, NX, mlist, MF, ML)
    S_, E_, NX, mlist, MF, ML = cache['pre']
    a64, b64 = np.datetime64(a_), np.datetime64(b_)
    ok = (~np.isnat(E_)) & (S_ >= a64) & (~np.isnat(NX)) & (NX >= a64) & (E_ <= b64)
    sel = [int(i) for i in np.flatnonzero(ok)]
    months = [mlist[i] for i in np.flatnonzero((MF >= a64) & (ML <= b64))]
    key = (T, tuple(sel), tuple(str(x) for x in months))
    if key in cache:
        return cache[key]
    mdays = {mo: int((cal.to_period('M') == mo).sum()) for mo in months}
    FE = fe.iloc[sel]; FR = fr.iloc[sel]
    ME = pd.DataFrame({k: s.reindex(pd.PeriodIndex(months, freq='M')) for k, s in X['mexcess'].items()})
    rf_m = np.array([(1 + grid['rf'][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod() - 1 for i in sel])
    Gm = np.array([(1 + grid[gcols][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod().to_numpy() - 1 for i in sel]) if sel else np.zeros((0, len(gcols)))
    wd = pd.Series([int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel], index=FE.index, dtype=float)
    fe_days = FE.notna().mul(wd, axis=0).sum(); fr_days = FR.notna().mul(wd, axis=0).sum()
    me_days = ME.notna().mul(pd.Series([mdays[mo] for mo in months], index=ME.index, dtype=float), axis=0).sum()
    res = {}
    for cov in COVS:
        def cov_ok(days, nobs):
            if cov == '完整':
                return days == T
            if cov == '≥98%':
                return days >= 0.98 * T
            return nobs >= 24
        kfe = cov_ok(fe_days, FE.notna().sum()); kfr = cov_ok(fr_days, FR.notna().sum()); kme = cov_ok(me_days, ME.notna().sum())
        for mem in MEMS:
            E = FE.loc[:, kfe[kfe].index]; Rr = FR.loc[:, kfr[kfr].index]; Xm = ME.loc[:, kme[kme].index]
            zr = set(Rr.columns[~(Rr.std(ddof=1) > 0)]); Rr = Rr.loc[:, Rr.std(ddof=1) > 0]
            E = E[[c for c in E.columns if c not in zr]]; Xm = Xm.loc[:, Xm.std(ddof=1) > 0]
            if mem.startswith('(i)'):
                E = V.dedupe(E); Rr = V.dedupe(Rr); Xm = V.dedupe(Xm[[c for c in Xm.columns if c in strat_keep]])
            Rm = Rr.to_numpy(float)
            sr = {}
            sr['V_IR0050'] = np.concatenate([V.sr_vec(E.to_numpy(float)), V.sr_vec(Xm.to_numpy(float))]) if (E.shape[1] + Xm.shape[1]) else np.array([])
            sr['V_abs'] = V.sr_vec(Rm - rf_m[:, None]) if Rm.shape[1] else np.array([])
            if Rm.shape[1]:
                sr['V_IRBVOL_d'], sr['V_IRBVOL_dt'] = V.irbvol(Rm, rf_m, Gm, levels, 12)
            else:
                sr['V_IRBVOL_d'] = sr['V_IRBVOL_dt'] = np.array([])
            for ms in MEAS:
                s = np.asarray(sr[ms], float) * math.sqrt(12); s = s[np.isfinite(s)]
                res[(cov, mem, ms)] = (len(s), float(s.sum()), float((s * s).sum()))
    cache[key] = res
    return res


# ------------------------------------------------------------ 主程式
def main():
    prog_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    X = load_all()
    cal, grid = X['cal'], X['grid']
    Tg = len(cal)
    fix_e = cal.get_loc(pd.Timestamp(FIX_END))
    scopes = {'全帳': dict(files=None, monthly=True), 'F13日頻': dict(files=set(X['f13']), monthly=False)}
    is_bench = lambda f, c: X['cls11'][(f, c)] != 'S'
    keep_all = V.strategy_filter(X['names'], is_bench)
    rows_fixed, roll = [], {}
    NFIX = {}
    checks = []
    for sc, cfg in scopes.items():
        dkeys = [k for k in X['daily'] if cfg['files'] is None or k.split('::', 1)[0] in cfg['files']]
        dsub = {k: X['daily'][k] for k in dkeys}
        names = {f: c for f, c in X['names'].items() if cfg['files'] is None or f in cfg['files']}
        keep = V.strategy_filter(names, is_bench)
        mex = X['mexcess'] if cfg['monthly'] else {}
        Rdf = pd.DataFrame({k: s.reindex(cal) for k, s in dsub.items()})
        smask = np.array([k in keep for k in dkeys])
        E, nfix = daily_engine(Rdf, grid, X['gcols'], X['levels'], LENS)
        NFIX[sc] = nfix
        # ---- 終點固定窗：原函式官方值
        XX = dict(cal=cal, grid=grid, gcols=X['gcols'], levels=X['levels'], o5_start=X['o5_start'], o5_end=X['o5_end'],
                  fe=X['fe'], fr=X['fr'])
        # 原函式日頻部分不讀月頻輸入；F13 日頻範圍仍傳全帳月頻輸入（原函式不接受空月頻），其月／日＋月列下方丟棄不用
        V.WINS = {f'L{L}': (str(cal[fix_e - L + 1].date()), FIX_END) for L in LENS}
        res, lines, _ = V.run_readings(dsub, X['mexcess'], keep, XX)
        for r in res:
            if not cfg['monthly'] and r[3] != '日':
                continue
            rows_fixed.append((sc,) + r)
        # ---- 快速引擎與原函式核對（終點固定窗）
        Xm = dict(XX, mexcess=mex)
        mcache = {}
        for L in LENS:
            p = fix_e - L + 1
            a_, b_ = cal[p], cal[p + L - 1]
            ms = monthly_stats(Xm, a_, b_, L, keep, mcache) if cfg['monthly'] else None
            for cov in COVS:
                for mem in MEMS:
                    dst = daily_stats(E[L], L, p, cov, smask if mem.startswith('(i)') else None, mem.startswith('(i)'))
                    for meas in MEAS:
                        ref = {r[3]: (r[5], r[6]) for r in res if r[0] == f'L{L}' and r[1] == cov and r[2] == mem and r[4] == meas}
                        n, S, SS = dst[meas]
                        fast = {'日': (var_from(n, S, SS), n)}
                        if cfg['monthly']:
                            n2, S2, SS2 = ms[(cov, mem, meas)]
                            fast['月'] = (var_from(n2, S2, SS2), n2)
                            fast['日＋月'] = (var_from(n + n2, S + S2, SS + SS2), n + n2)
                        for fg, (vf, nf_) in fast.items():
                            vr, nr = ref[fg]
                            ok = (nf_ == nr) and ((not np.isfinite(vr) and not np.isfinite(vf)) or abs(vf - vr) <= TOL)
                            checks.append((sc, L, cov, mem, fg, meas, vr, vf, nr, nf_, ok))
        bad = [c for c in checks if c[0] == sc and not c[-1]]
        if bad:
            raise SystemExit(f'拒絕：快速引擎與 c3_v_calc_v11.run_readings 不符 {len(bad)} 讀法，例 {bad[:3]}')
        # ---- 滾動窗：全部位置
        for L in LENS:
            P = Tg - L + 1
            for p in range(P):
                a_, b_ = cal[p], cal[p + L - 1]
                ms = monthly_stats(Xm, a_, b_, L, keep, mcache) if cfg['monthly'] else None
                for cov in COVS:
                    for mem in MEMS:
                        dst = daily_stats(E[L], L, p, cov, smask if mem.startswith('(i)') else None, mem.startswith('(i)'))
                        for meas in MEAS:
                            n, S, SS = dst[meas]
                            vals = {'日': (var_from(n, S, SS), n)}
                            if cfg['monthly']:
                                n2, S2, SS2 = ms[(cov, mem, meas)]
                                vals['月'] = (var_from(n2, S2, SS2), n2)
                                vals['日＋月'] = (var_from(n + n2, S + S2, SS + SS2), n + n2)
                            for fg, (v, nn) in vals.items():
                                k = (sc, L, cov, mem, fg, meas)
                                cur = roll.get(k)
                                if cur is None:
                                    cur = roll[k] = dict(nfin=0, **{t: [float('nan'), None, 0, 0] for t in SENS})
                                if np.isfinite(v):
                                    cur['nfin'] += 1
                                    for t in SENS:
                                        if nn >= t:
                                            ct = cur[t]; ct[2] += 1
                                            if not (ct[0] >= v):
                                                ct[0], ct[1], ct[3] = v, (str(a_.date()), str(b_.date())), nn
        del E
    # ---- 彙總
    def cands_at(t):
        cs = []
        for r in rows_fixed:
            if np.isfinite(r[6]) and r[7] >= t:
                cs.append((r[6], '終點固定', r[0], r[1], r[2], r[3], r[4], r[5], r[7], V.WINS.get(r[1])))
        for k, d in roll.items():
            v, win, npos, nn = d[t]
            if np.isfinite(v):
                cs.append((v, '滾動', k[0], f'L{k[1]}', k[2], k[3], k[4], k[5], nn, win))
        cs.sort(key=lambda c: (-c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]))
        return cs
    sens = {t: cands_at(t) for t in SENS}
    cands = sens[THR]
    top = cands[0]
    VM_a = float(top[0]); VM_d = VM_a / 252
    V_ann = max(V.V_FLOOR_A, V_F_V11, VM_a)
    inputs_list = '\n'.join(f'{h}  {k}' for k, h in sorted(V.INPUTS.items()))
    inputs_sha = hashlib.sha256(inputs_list.encode()).hexdigest()
    fixwins = {f'L{L}': (str(cal[fix_e - L + 1].date()), FIX_END) for L in LENS}

    o = []; O = o.append
    O('MIX-05 治理標準附帶報告 4.4(c)：V_MIX05 v1.1（GOV；T3；D-044、D-045、D-047）')
    O('=' * 100)
    O('依據：agents/mix05/GOV_ADDENDUM_PREREG.txt 4.4(c)；DECISIONS D-044、D-045、D-047；方法 governance/c3_v_calc_v11.py（D-032(4)、D-034）；MULTIPLE_TESTING_SPEC v1.3 2.3。')
    O('本檔由 governance/mix05_v_calc_v11.py 決定性產生（v1.0 governance/mix05_v_calc.py、MIX05_V_VALUES.txt 不改）；未讀 MIX-05 前推序列、live_tracking、禁區、NEW-06／NEW-06-POST／NEW-06R、MIX-07、C3；不產生 p 值。')
    O('')
    O('一、結果')
    O(f'  V_MIX05 v1.1（逐位置條數 ≥{THR} 才可估）年化＝{VM_a!r}　→ 每期（日）＝{VM_d!r}')
    O(f'      最大值來源：{top[1]}／範圍 {top[2]}／窗長 {top[3][1:]} 日（{top[9][0]}～{top[9][1]}）／覆蓋 {top[4]}／成員 {top[5]}／頻率組 {top[6]}／口徑 {top[7]}，{top[8]} 條')
    O(f'  附帶報告 4.4(c)：V_ann＝max(0.25, V_F {V_F_V11!r}, V_MIX05 {VM_a!r})＝{V_ann!r}　→ 每期 {V_ann / 252!r}')
    O(f'  讀法數：終點固定 {len(rows_fixed)}（其中條數 ≥{THR} 合格 {sum(1 for r in rows_fixed if np.isfinite(r[6]) and r[7] >= THR)}；逐列見第三節）；'
      f'滾動 {len(roll)} 組（每組為全部位置，第四節列各組合格位置中的最大值與其位置）；敏感度表見第七節（只報告，不採用）。')
    O(f'  快速引擎核對：終點固定窗 {len(checks)} 讀法與 c3_v_calc_v11.run_readings 逐讀法相符（|Δ|≤{TOL:g}、條數相同）；最大 |Δ| '
      f'{max((abs(c[7] - c[6]) for c in checks if np.isfinite(c[6])), default=0.0):.3e}。')
    O('  快速引擎中數值條件差、改以原公式逐窗直接重算的 (位置, 欄) 數：' + '；'.join(
        f'{sc} ' + '、'.join(f'L{L}/{ms} {n}' for (L, ms), n in sorted(nf.items())) for sc, nf in NFIX.items()))
    O(f'  程式 sha256（governance/mix05_v_calc_v11.py）＝{prog_sha}')
    O(f'  方法程式 sha256（governance/c3_v_calc_v11.py）＝{V11_SHA}')
    O(f'  輸入清單 sha256（第六節各行以 \\n 連接）＝{inputs_sha}')
    O('')
    O('二、口徑')
    O('  範圍：「全帳」＝c3_v_calc_v11 全帳方法（日頻白名單序列＋o5 月頻＋S78／S81／S85 月超額；頻率組 日／月／日＋月）；')
    O(f'        「F13日頻」＝家族 F13_MULTIFACTOR 的日頻序列檔：{"、".join(sorted(X["f13"]))}（含 MIX-05 nav_hist 的 M3、M4，白名單 S 類；頻率組只有 日）。')
    O(f'  窗長 L＝{"／".join(str(x) for x in LENS)} 個網格交易日；終點固定窗：' + '；'.join(f'{k[1:]} 日 {v[0]}～{v[1]}' for k, v in fixwins.items()) + '。')
    O(f'  滾動窗：網格日曆 {cal[0].date()}～{cal[-1].date()}（{Tg} 日）上逐日滾動的全部位置（L＝490／735／980／1,225 各 '
      + '／'.join(str(Tg - L + 1) for L in LENS) + ' 個位置）。')
    O(f'  資料截止：已保存序列最晚觀測 {X["last_obs"].date()}（≤2026-12-31）。帳本只讀前 338 行（c3_v_calc_v11 口徑）。')
    O('  成員 (i) 的窗內逐位元去重：終點固定窗用原函式（逐欄 sha256）；滾動窗日頻用位置加權 64 位元雜湊（種子 20261231，碰撞機率約 2⁻⁶⁴），'
      '月頻用原函式。')
    O('')
    O(f'三、終點固定窗全部讀法（官方值，c3_v_calc_v11.run_readings 原函式；年化；nan＝不可估或 <2 條；合格＝值有限且條數 ≥{THR}）')
    O('  | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | V 年化 | 條數 | 合格 |')
    for r in rows_fixed:
        q = '是' if (np.isfinite(r[6]) and r[7] >= THR) else '否'
        O(f'  | {r[0]} | {r[1][1:]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]!r} | {r[7]} | {q} |')
    O('')
    O(f'四、滾動窗各讀法組：合格位置（值有限且條數 ≥{THR}）中的最大值（年化；合格位置數；值有限位置數＝條數 ≥2 的位置數）')
    O('  | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | 合格最大 V 年化 | 該位置條數 | 位置（起～迄） | 合格位置數 | 值有限位置數 |')
    for k in sorted(roll, key=lambda k: (k[0], k[1], COVS.index(k[2]), k[3], k[4], MEAS.index(k[5]))):
        v, win, npos, nn = roll[k][THR]
        O(f'  | {k[0]} | {k[1]} | {k[2]} | {k[3]} | {k[4]} | {k[5]} | {v!r} | {nn if win else "—"} | {win[0] + "～" + win[1] if win else "—"} | {npos} | {roll[k]["nfin"]} |')
    O('')
    O('五、使用與排除的序列檔')
    O('  使用（題目代號｜檔案｜白名單報酬類欄數｜家族）：')
    for ids, f, n, fm in X['used']:
        O(f'    {ids}｜{f}｜{n}｜{fm}')
    O(f'    {",".join(X["o5_ids"][:3])} 等 {len(X["o5_ids"])} 列｜o_main_spa_breaks/data/family_excess.parquet（{X["fe"].shape[1]} 條）＋family_ret.parquet（{X["fr"].shape[1]} 條）（只入「全帳」）')
    O('  排除：')
    for sq, rid, f, why in X['excluded']:
        O(f'    序 {sq} {rid}｜{f}｜{why}')
    O('  帳本第 339 行以後（序 338 起）新增列的序列（C3-D-CLOSE 的 agents/c3/out_D）不在 c3_v_calc_v11 口徑內（只讀前 338 行、禁讀 C3），未納入。')
    O('')
    O('六、輸入檔 sha256（下列各行）')
    for line in inputs_list.splitlines():
        O('  ' + line)
    O('')
    O('七、敏感度表（D-047：只報告，不採用；採用門檻為 ≥30）：逐位置條數門檻改變時，全部合格讀法（終點固定＋滾動）的最大值')
    O('  | 門檻 | 最大 V 年化 | 每期（日） | 來源 | 範圍 | 窗長 | 覆蓋 | 成員 | 頻率組 | 口徑 | 條數 | 位置（起～迄） | 合格讀法數（終點固定／滾動組） |')
    for t in SENS:
        cs = sens[t]; c = cs[0]
        nf_ = sum(1 for x in cs if x[1] == '終點固定'); nr_ = sum(1 for x in cs if x[1] == '滾動')
        O(f'  | ≥{t}{"（採用）" if t == THR else ""} | {c[0]!r} | {c[0] / 252!r} | {c[1]} | {c[2]} | {c[3][1:]} | {c[4]} | {c[5]} | {c[6]} | {c[7]} | {c[8]} | {c[9][0]}～{c[9][1]} | {nf_}／{nr_} |')
    OUT.write_text('\n'.join(o) + '\n', encoding='utf8')
    for t in SENS:
        c = sens[t][0]; print(f'[敏感度] ≥{t}: {c[0]!r} {c[1:9]} {c[9]}')
    print(f'V_MIX05 v1.1 年化 {VM_a!r}（日 {VM_d!r}）；來源 {top[1:9]} {top[9]}；V_ann {V_ann!r}；程式 {prog_sha}；輸入清單 {inputs_sha}')


if __name__ == '__main__':
    main()
