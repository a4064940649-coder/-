#!/usr/bin/env python3
"""FWD-05：FWD-03 的 mon54_e2e_v4.py 移植到 v7（原檔不改）。v7 夾具改變：合成 tsd 加 high／low／volume／amount、market 依面板 MK（D2 比七欄＋MK）、
0050 列 change＝close−前一日 close（D1）；含息檔＝凍結檔原位元組＋其後追加列（D13）；月檢、登錄都以 --tsd-daily 指向合成 tsd（D1／D5／D11）。
以下為 FWD-03 說明：
FWD-03：MON-54 的 mon54_e2e.py 複製到 test_v7/ 並改對 v4 程式（原檔不改）。合成延伸輸入與 E1～E4、S1～S3、D1～D2 原樣保留，只做：
  (v4-a) 程式、紀錄檔名改 v4；fwdv7lib／loader_v4／picks_snapshot_v4／acceptance_check_v4 以 importlib 依明確路徑載入（N11）。
  (v4-b) N4 需要 tsd 上市日 K 涵蓋前推區段：建合成 tsd 資料夾（2026-10＝真實 tsd 檔原樣複製；10-31 起＝由組 A 延伸面板產生的列，模擬「第二來源」）；
         acceptance_check_v4 以 --tsd-daily、real_gate 以 tsd_root 指向它（只限測試；正式程式一律用真實 tsd）。月檢仍用真實 tsd（0050 到 12-04）。
  (v4-c) picks_real 依 picks_snapshot_v4 真實分支（real_gate 回傳 4 項）；寫出 meta 鍵 code_v6_sha256。
  (v4-d) S2 預期 v4 Refused（N5）；S3 預期 v4 rc5、不寫 JSON／ledger（N6），還原後重新驗收 → PASS、選組 #1。
(v7-E1) 合成 tsd 在 2027-01-08 之後以 pad_settle 補 2 個只有填充股的市場日，使登錄快照終點已定案（SETTLE_MD＝2）；其餘預期同 v5。
輸出：test_v7/mon54_v7/e2e_results_v7.csv、e2e_picks_v7.csv。defect＝True 表示 v4 仍未防住。
以下為 MON-54 原說明：
MON-54 任務 3＋2（選組／驗收涵蓋）：12-31 首判全流程（合成延伸、測試資料夾＋模擬提交）與輸入組選擇規則攻擊。
延伸面板＝凍結快取（scratchpad/s75/cache_cont，到 10-30）＋10-31～2027-01-08 合成隨機漫步（種子 54；日期＝真實主日曆到 12-04＋之後平日）；
innov 以 False 補齊；e50_ohlc 與含息檔同 mon54_mc_attacks 的延伸法（tsd 0050 收盤比到 12-04，之後合成）。其他固定路徑輸入（本益比、月營收…）原樣真實。
流程：monthly_check_v3（12-31、01-04）→ register_inputs_v3 → acceptance_check_v3 → 名單（picks_snapshot_v3 真實分支的同一組函式：
check_signal、real_gate、verify_hist、load、verify_loaded_set、compute_picks、write_snapshot；正式資料夾以外不能跑 --real，故以函式層呼叫）。
攻擊：S1 前推區段資料改動（驗收 PASS、名單改變）；S2 偽造 FAIL 驗收列跳過先登錄組；S3 驗收期間改輸入檔製造 A4 FAIL（之後還原）；D 期限計算。
所有輸出在 scratchpad/mon54_e2e（大型快取）；結果 e2e_results.csv、e2e_picks.csv。python3 -I -B mon54_e2e.py"""
import os, sys, csv, glob, json, time, shutil, hashlib, fnmatch, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = FWD / 'test_v7' / 'mon54_v7'
OUT.mkdir(parents=True, exist_ok=True)
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd06_mon54_e2e')
CACHE0 = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
PY = ['python3', '-I', '-B', '-W', 'ignore']
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.pycache_prefix = '/nonexistent/fwd06_mon54_no_pyc'
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
LD = F.load_module('loader_v7')
PS = F.load_module('picks_snapshot_v7')
AC = F.load_module('acceptance_check_v7')
MX = LD.MX; L = LD.L

RES = []; PICKS = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
snap = lambda: {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FWD0 = snap()
REC_PATS = ('forward_tracker.csv', 'forward_eval_v7_ledger.csv', 'forward_eval_v7_*.json', 'acceptance_v6_ledger.csv', 'acceptance_v6_*.json',
            'inputs_registry_v6.csv', 'inputs_manifest_v6_*.json', 'picks_ledger.csv', 'picks_*.csv', 'tsd_snapshot_v6_*.parquet', 'tsd_revisions_v6.csv')


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_safe=expect, observed=got, defect=defect, detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'★缺陷' if defect else '防住／通過'}] {i} {what} → {got}；{str(detail)[:300]}", flush=True)


def run(args, bg=False):
    if bg:
        return subprocess.Popen([str(a) for a in args], cwd=MIX5, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    p = subprocess.run([str(a) for a in args], cwd=MIX5, capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip()


def commit(out, sim):
    sim = Path(sim); sim.mkdir(parents=True, exist_ok=True)
    d = sim / f'c{len([p for p in sim.iterdir() if p.is_dir()]) + 1:04d}'; d.mkdir()
    for p in Path(out).iterdir() if Path(out).exists() else []:
        if p.is_file() and any(fnmatch.fnmatchcase(p.name, x) for x in REC_PATS):
            shutil.copy2(p, d / p.name)


def tail(o, n=2):
    return ' ｜ '.join([x for x in o.splitlines() if x.strip()][-n:])


# ================================================================ 合成延伸輸入
t0 = time.time()
cal_real = F.load_calendar_primary()['dates']
syn = list(pd.bdate_range('2026-12-07', '2026-12-31')) + list(pd.bdate_range('2027-01-04', '2027-01-08'))
CAL = sorted(set(cal_real[cal_real <= '2026-12-04']) | set(syn))
(SCR / 'cal_full.txt').write_text(''.join(f'{d.date()}\n' for d in CAL))
CALD = F.load_calendar_file(SCR / 'cal_full.txt')

rows = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2026/2026-1[12].parquet'))):
    x = pd.read_parquet(f, columns=['date', 'code', 'open', 'high', 'low', 'close'])
    rows.append(x[x['code'] == '0050'])
t = pd.concat(rows); t['date'] = pd.to_datetime(t['date'].astype(str)); t = t.set_index('date').sort_index()
e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
for d in t.index[t.index > e.index[-1]]:
    prev = t.index[t.index < d][-1]
    e.loc[d] = e.iloc[-1] * t.loc[d, 'close'] / t.loc[prev, 'close']
rng = np.random.default_rng(54)
eo = pd.read_csv(CACHE0 / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
for d in t.index[t.index > eo.index[-1]]:
    eo.loc[d] = t.loc[d, ['open', 'high', 'low', 'close']].to_numpy(float)
for d in syn:
    r = rng.normal(0.004, 0.012)
    c = eo['close'].iloc[-1] * (1 + r); o = eo['close'].iloc[-1] * (1 + rng.normal(0, 0.004))
    eo.loc[d] = [o, max(o, c) * 1.003, min(o, c) * 0.997, c]
    e.loc[d] = e.iloc[-1] * (1 + r)
e = e.sort_index(); eo = eo.sort_index()


_FZ = E50.read_bytes(); _FZS = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']


def we50(path, ser):
    h = ser[ser.index <= _FZS.index[-1]]          # FWD-05（D13）：凍結檔原位元組＋其後追加列
    if h.index.equals(_FZS.index) and (h.values == _FZS.values).all():
        Path(path).write_bytes(_FZ + ''.join(f'{d.date()},{float(v)!r}\n' for d, v in ser[ser.index > _FZS.index[-1]].items()).encode()); return path
    ser.rename('adj').rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(path, index=False)
    return path


with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    P0 = {k: z[k].copy() for k in z.files}
with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
    I0 = {k: z[k].copy() for k in z.files}
PIDX = pd.DatetimeIndex(P0['IDX']); PCOLS = list(P0['COLS'].astype(str))
newd = [d for d in CAL if d > PIDX[-1]]
T0n, N = len(PIDX), len(PCOLS)
r2 = np.random.default_rng(540)
ext = {k: np.vstack([P0[k], np.full((len(newd), N), np.nan if P0[k].dtype.kind == 'f' else 0, P0[k].dtype)]) for k in ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG', 'MK')}
lastC = pd.DataFrame(P0['C']).ffill().to_numpy()[-1]
alive = np.isfinite(P0['C'][-20:]).any(axis=0) & np.isfinite(lastC)
lastAMT = np.nan_to_num(pd.DataFrame(P0['AMT']).ffill().to_numpy()[-1], nan=0.0)
lastVOL = np.nan_to_num(pd.DataFrame(P0['VOL']).ffill().to_numpy()[-1], nan=0.0)
prevC = lastC.copy()
for i in range(len(newd)):
    ti = T0n + i
    ret = np.clip(r2.normal(0.0005, 0.02, N), -0.095, 0.095)
    C = np.round(prevC * (1 + ret), 2); O = np.round(prevC * (1 + np.clip(r2.normal(0, 0.006, N), -0.09, 0.09)), 2)
    m = alive
    ext['C'][ti, m] = C[m]; ext['O'][ti, m] = O[m]; ext['H'][ti, m] = np.maximum(O, C)[m]; ext['L'][ti, m] = np.minimum(O, C)[m]
    ext['VOL'][ti, m] = lastVOL[m]; ext['AMT'][ti, m] = lastAMT[m]; ext['CHG'][ti, m] = (C - prevC)[m]; ext['MK'][ti] = P0['MK'][-1]
    prevC = np.where(m, C, prevC)
NIDX = np.asarray(list(PIDX.values) + [np.datetime64(d, 'ns') for d in newd])


def mkcache(name, mod=None):
    d = SCR / name; d.mkdir()
    a = {k: v.copy() for k, v in ext.items()}
    if mod:
        mod(a)
    np.savez_compressed(d / 'panel_cs.npz', IDX=NIDX, COLS=P0['COLS'], **a)
    np.savez_compressed(d / 'innov.npz', A=np.vstack([I0['A'], np.zeros((len(NIDX) - I0['A'].shape[0], N), bool)]), IDX=NIDX, COLS=I0['COLS'],
                        codes=I0['codes'], names=I0['names'])
    eo.rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(d / 'e50_ohlc.csv', index=False)
    return d


CA = mkcache('cache_A')
# ---- v4（N4）：合成 tsd（第二來源）＝2026-10 真實檔原樣＋10-31 起由組 A 延伸面板產生的列
TSD = SCR / 'tsd'
(TSD / '2026').mkdir(parents=True); (TSD / '2027').mkdir()
shutil.copy2(RS / 'raw/tsd_extra/daily/2026/2026-10.parquet', TSD / '2026' / '2026-10.parquet')
_parts = {}
for i, d in enumerate(newd):
    ti = T0n + i
    ok_ = np.isfinite(ext['C'][ti])
    df = pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'), code=np.asarray(PCOLS)[ok_], market=np.where(ext['MK'][ti, ok_] == 2, 'tpex', 'twse'),
                           open=ext['O'][ti, ok_], high=ext['H'][ti, ok_], low=ext['L'][ti, ok_], close=ext['C'][ti, ok_],
                           volume=ext['VOL'][ti, ok_], amount=ext['AMT'][ti, ok_], change=ext['CHG'][ti, ok_]))
    if '0050' not in PCOLS:
        _pc = float(eo['close'][eo.index < d].iloc[-1])
        df = pd.concat([df, pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code='0050', market='twse', open=float(eo.loc[d, 'open']), high=float(eo.loc[d, 'high']),
                                               low=float(eo.loc[d, 'low']), close=float(eo.loc[d, 'close']), volume=1e7, amount=1e9,
                                               change=float(eo.loc[d, 'close']) - _pc)])], ignore_index=True)
    _parts.setdefault((d.year, d.month), []).append(df)
for (yy, mm), ps in _parts.items():
    pd.concat(ps, ignore_index=True).to_parquet(TSD / f'{yy}' / f'{yy}-{mm:02d}.parquet', index=False)
exec(compile((FWD / 'test_v7' / 'v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
_pad = pad_settle(TSD)  # FWD-05（E1）：登錄快照終點須已定案（tsd 其後已有 2 個市場日）
print(f'E1 定案補日：{[str(d.date()) for d in _pad]}', flush=True)
print(f'合成 tsd：{sorted(str(p.relative_to(TSD)) for p in TSD.rglob("*.parquet"))}', flush=True)
print(f'延伸快取 A：{len(NIDX)} 日到 {pd.Timestamp(NIDX[-1]).date()}（新 {len(newd)} 日）；{time.time() - t0:.0f}s', flush=True)


def picks_real(out, sim, s='2026-12-31', write=False, full=False):
    """picks_snapshot_v3.run 真實分支的同一組函式（測試資料夾＋模擬提交；日曆＝合成）。"""
    s = pd.Timestamp(s)
    an = F.SimAnchor(Path(sim), Path(out))
    F.check_records(out, an)
    PS.check_signal(CALD, s, cal2=CALD)
    ref = F.load_hist_ref()
    set_row, acc_row, _, seg = LD.real_gate(out, an, s, ref, tsd_root=TSD)
    LD.verify_hist(set_row['panel_cache'], set_row['e50'], ref)
    last = LD.usable_last(set_row['panel_cache'])
    end = s.to_period('M').end_time.normalize() + pd.Timedelta(days=1)
    D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=min(end, last))
    LD.verify_loaded_set(meta, set_row)
    MX.END = MX.SL.END = end
    PS.check_signal(CALD, s, D)
    picks, n = PS.compute_picks(D, s)
    extra = None
    if full:
        P = MX.prepare(D); SC = L.sel_scores(P)
        k = [k for k, tt in enumerate(P['S']) if D['IDX'][tt] == s][0]
        sc = SC[k]; ok = np.isfinite(sc)
        order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')][:20]
        extra = [(i + 1, str(D['COLS'][j]), float(sc[j])) for i, j in enumerate(order)]
    if write:
        run_utc = '2027-01-12T10:00:00Z'
        lag = F.trading_lag(CALD, s, run_utc)
        m = dict(run_utc=run_utc, data_last_date=str(D['IDX'][-1].date()), inputs_sha256=json.dumps(dict(set_id=set_row['set_id'])), calendar_sha256=CALD['sha'],
                 code_v6_sha256='test', script_sha256='test', lag_td=lag, late=lag > PS.DEADLINE_TD, set_id=set_row['set_id'], cross_sha=CALD['sha'])
        PS.write_snapshot(picks, n, s, out, m, 'real')
    del D
    return set_row['set_id'], picks, n, meta, extra


def reg(cache, e50p, out, sim, note=''):
    return run(PY + ['forward/v7/register_inputs_v7.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim, '--note', note,
                     '--tsd-daily', TSD])


def acc(cache, e50p, out, sim, bg=False):
    args = PY + (['-u'] if bg else []) + ['forward/v7/acceptance_check_v7.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim,
                                          '--tsd-daily', TSD]
    return run(args, bg=bg)


def gate_try(out, sim, s='2026-12-31'):
    try:
        r, a, _, _ = LD.real_gate(Path(out), F.SimAnchor(Path(sim), Path(out)), pd.Timestamp(s), F.load_hist_ref(), tsd_root=TSD)
        return f"SELECTED #{r['set_id']}（{a['status']}）"
    except F.Refused as ex:
        return f'REFUSED {ex}'


# ================================================================ E1 月檢（12-31 晚、01-04 晚）
EA = we50(SCR / 'e50_A.csv', e)
E1231 = we50(SCR / 'e50_1231.csv', e[e.index <= '2026-12-31']); E0104 = we50(SCR / 'e50_0104.csv', e[e.index <= '2027-01-04'])
OH = SCR / 'ohlc_0104.csv'; eo[eo.index <= '2027-01-04'].rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(OH, index=False)
(SCR / 'cal_1231.txt').write_text(''.join(f'{d.date()}\n' for d in CAL if d <= pd.Timestamp('2026-12-31')))
TRK = SCR / 'mc_tracker.csv'
rc1, o1 = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-12', '--e50', E1231, '--tracker', TRK, '--calendar', SCR / 'cal_1231.txt',
                    '--cross-calendar', SCR / 'cal_1231.txt', '--now-utc', '2026-12-31T09:00:00Z', '--tsd-daily', TSD])
rc2, o2 = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-12', '--e50', E0104, '--ohlc', OH, '--tracker', TRK, '--calendar', SCR / 'cal_full.txt',
                    '--cross-calendar', SCR / 'cal_full.txt', '--now-utc', '2027-01-04T09:00:00Z', '--tsd-daily', TSD])
tr = F.read_rows(TRK)
rec('E1', '首判流程', 'monthly_check_v4：12-31 晚 decision、01-04 晚 execution（測試 tracker、合成日曆）', 'rc0／rc0；decision＋execution 各 1 列',
    f"rc{rc1}/rc{rc2}；{[(r['row_type'], r['decision_date'], r['regime'], r.get('exec_date')) for r in tr]}",
    not (rc1 == 0 and rc2 == 0 and [r['row_type'] for r in tr] == ['decision', 'execution']), (o1.splitlines() or [''])[0][:300])

# ================================================================ E2～E4 登錄 → 驗收 → 名單（組 A）
GA, SA = SCR / 'gA', SCR / 'gA_sim'
rc, o = reg(CA, EA, GA, SA, '組 A'); commit(GA, SA)
rec('E2', '首判流程', 'register_inputs_v4（延伸到 2027-01-08 的組 A）', 'rc0、組 #1', f'rc{rc}', rc != 0, tail(o, 1))
g0 = gate_try(GA, SA)
rec('E2b', '選組規則', '登錄後、驗收前選組', '拒（第一個涵蓋組尚未驗收）', g0[:60], not g0.startswith('REFUSED'), g0)
rc, o = acc(CA, EA, GA, SA); commit(GA, SA)
J = json.load(open(GA / 'acceptance_v6_1.json', encoding='utf-8')) if (GA / 'acceptance_v6_1.json').exists() else {}
rec('E3', '首判流程', 'acceptance_check_v4（組 #1；含 B 診斷 END＝01-08）', 'rc0 PASS', f"rc{rc} {J.get('status')} B_zero {J.get('B', {}).get('zero')}", rc != 0, tail(o, 3))
try:
    sid, pA, nA, metaA, topA = picks_real(GA, SA, write=True, full=True)
    rows = F.read_rows(GA / 'picks_2026-12-31.csv')
    rec('E4', '首判流程', '名單（picks 真實分支函式；END＝2027-01-01；閘門重算歷史摘要；manifest＝登錄值）', '10 檔、picks_2026-12-31.csv 第 1 版',
        f"組 #{sid}；{nA} 檔有分數；{[x['code'] for x in pA]}", not (len(pA) == 10 and len(rows) == 10), f"lag {rows[0]['lag_trading_days'] if rows else ''} late {rows[0]['late'] if rows else ''}；manifest {metaA['manifest']['n_files']} 檔")
    for x in pA:
        PICKS.append(dict(case='A', rank=x['rank'], code=x['code'], score=x['score']))
except Exception as ex:
    pA, topA = [], None
    rec('E4', '首判流程', '名單（picks 真實分支函式）', '10 檔', f'例外 {type(ex).__name__}', True, str(ex)[:500])

# ================================================================ S1 前推區段（10-23～12-31）資料改動：驗收 PASS、名單改變
if topA:
    tgt = [c for _, c, _ in topA[10:20]][0]
    j = PCOLS.index(tgt)

    def boost(a):
        k = np.arange(len(NIDX)) >= T0n
        f = np.linspace(1.0, 1.35, k.sum())
        for key in ('O', 'H', 'L', 'C'):
            a[key][k, j] = a[key][k, j] * f
        a['CHG'][k, j] = np.diff(np.r_[a['C'][T0n - 1, j], a['C'][k, j]])
    CB = mkcache('cache_B', boost)
    GB, SB = SCR / 'gB', SCR / 'gB_sim'
    rc, o = reg(CB, EA, GB, SB, '組 B：前推區段一檔 ×1.35'); commit(GB, SB)
    rc, o = acc(CB, EA, GB, SB); commit(GB, SB)
    JB = json.load(open(GB / 'acceptance_v6_1.json', encoding='utf-8')) if (GB / 'acceptance_v6_1.json').exists() else {}
    try:
        sid, pB, nB, _, _ = picks_real(GB, SB)
    except F.Refused as ex:
        pB = []; print('  組 B 名單被拒：', str(ex)[:200])
    for x in pB:
        PICKS.append(dict(case='B（%s 11-02～01-08 漸增 ×1.35）' % tgt, rank=x['rank'], code=x['code'], score=x['score']))
    diff = sorted(set(x['code'] for x in pB) ^ set(x['code'] for x in pA))
    rec('S1', '驗收涵蓋（A2～A4）', f'延伸面板中 {tgt}（組 A 第 {[r for r, c, _ in topA if c == tgt][0]} 名）10-31 之後價格漸增到 ×1.35（模擬資料組錯誤）',
        '驗收應能發現前推區段資料異常（至少對照第二來源）', f"驗收 {JB.get('status')} {JB.get('fail_reasons')}；名單差 {diff}", JB.get('status') != 'FAIL',
        f"A2 {JB.get('A_D', {}).get('equal')} A3 {JB.get('A_panel', {}).get('equal')}；A5 不符 {JB.get('A5', {}).get('n_mismatch')} 筆 例 {JB.get('A5', {}).get('mismatch', [])[:2]}；組 B 名單 {[x['code'] for x in pB]}（v4：組 B 驗收 FAIL → 無 PASS 組可選）")

# ================================================================ S2 偽造 FAIL：手寫一列 FAIL（無 JSON）跳過先登錄的組
    GF, SF = SCR / 'gF', SCR / 'gF_sim'
    rc1, _ = reg(CA, EA, GF, SF, '組 #1＝A'); commit(GF, SF)
    with open(GF / 'acceptance_v6_ledger.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=AC.LEDGER_COLS); w.writeheader()
        w.writerow(dict(run_utc='2027-01-12T00:00:00Z', set_id='1', json_file='acceptance_v6_1.json', json_sha256='0' * 64, status='FAIL'))
    commit(GF, SF)
    rc2, _ = reg(CB, EA, GF, SF, '組 #2＝B'); commit(GF, SF)
    rc3, o3 = acc(CB, EA, GF, SF); commit(GF, SF)
    g = gate_try(GF, SF)
    try:
        sid, pF, _, _, _ = picks_real(GF, SF)
    except F.Refused as ex:
        pF = []
    rec('S2', '選組規則', '對先登錄的組 #1（資料正常）手寫一列 status＝FAIL 的驗收 ledger（驗收 JSON 不存在、sha 全 0），commit；再登錄並驗收組 #2',
        'Refused（FAIL 列也應核對 JSON 存在、sha、重算結果）', g[:40], not g.startswith('REFUSED'),
        f"選組 {g[:300]}；名單 {[x['code'] for x in pF]}；#1 的 acceptance_v6_1.json 存在 {(GF / 'acceptance_v6_1.json').exists()}")

# ================================================================ S3 驗收執行中改輸入檔（A4 FAIL），之後還原 → 組永久作廢
GR, SR = SCR / 'gR', SCR / 'gR_sim'
ER = we50(SCR / 'e50_R.csv', e)
rc, _ = reg(CA, ER, GR, SR, '組 #1'); commit(GR, SR)
orig = ER.read_bytes()
p = acc(CA, ER, GR, SR, bg=True)
seen = ''
for line in p.stdout:
    seen += line
    if line.startswith('A4 輸入檔'):
        ER.write_bytes(orig + b'\n')            # 只多一個換行（數值不變）
        break
rest = p.stdout.read(); p.wait(); seen += rest
ER.write_bytes(orig)                             # 還原
commit(GR, SR)
JR = json.load(open(GR / 'acceptance_v6_1.json', encoding='utf-8')) if (GR / 'acceptance_v6_1.json').exists() else {}
g = gate_try(GR, SR)
same = sha(ER) == JR.get('manifest', {}).get(str(ER.resolve()))
led_R = F.read_rows(GR / 'acceptance_v6_ledger.csv')
rc_r, o_r = acc(CA, ER, GR, SR); commit(GR, SR)
JR2 = json.load(open(GR / 'acceptance_v6_1.json', encoding='utf-8')) if (GR / 'acceptance_v6_1.json').exists() else {}
g2 = gate_try(GR, SR)
rec('S3', '選組規則（N6）', '組 #1 驗收執行中（A1～A4 算完後）對含息檔多寫一個換行，結束後還原', '不應讓「資料正常」的組被永久判 FAIL（v4：rc5、不寫 JSON／ledger；還原後重新驗收 PASS、選組 #1）',
    f"rc{p.returncode} JSON {bool(JR)} ledger {len(led_R)} 列；還原後重驗 rc{rc_r} {JR2.get('status')}；選組 {g2[:40]}",
    not (p.returncode == 5 and not JR and not led_R and rc_r == 0 and JR2.get('status') == 'PASS' and g2.startswith('SELECTED #1')),
    f'中途：{tail(seen, 1)[:200]}｜之後選組（重驗前）：{g[:120]}')

# ================================================================ D 期限（三-2：訊號日後第 15 個交易日內）
outs = []
for now in ('2027-01-21T10:00:00Z', '2027-01-22T10:00:00Z', '2027-01-25T10:00:00Z', '2027-01-29T10:00:00Z'):
    lag = F.trading_lag(CALD, pd.Timestamp('2026-12-31'), now)
    outs.append(f'{now[:10]}：lag {lag} late {lag > PS.DEADLINE_TD}')
rec('D1', '期限', '名單期限（日曆到 2027-01-08，之後以平日估計）', '第 15 個交易日當天 late＝False、次日 True', '；'.join(outs), False, '1 月無平日休市，估計＝實際')
lag = F.trading_lag(CALD, pd.Timestamp('2026-12-31'), '2027-01-12T10:00:00Z')
rec('D2', '期限', '寫出的 picks 列 late／lag 欄位', 'lag 6、late False', f"{F.read_rows(GA / 'picks_2026-12-31.csv')[0]['lag_trading_days'] if (GA / 'picks_2026-12-31.csv').exists() else ''}／{lag}", False, '')

FWD1 = snap()
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', '稽核紀律', 'forward/ 頂層檔測前後 sha＋mtime', '無新增／改動', f'{len(FWD1)} 檔；改動 {chg}', bool(chg), f'總時間 {time.time() - t0:.0f}s')
with open(OUT / 'e2e_results_v7.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
if PICKS:
    with open(OUT / 'e2e_picks_v7.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(PICKS[0].keys())); w.writeheader(); w.writerows(PICKS)
print(f'缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
