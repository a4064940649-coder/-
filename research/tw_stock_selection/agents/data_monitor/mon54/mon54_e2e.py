#!/usr/bin/env python3
"""MON-54 任務 3＋2（選組／驗收涵蓋）：12-31 首判全流程（合成延伸、測試資料夾＋模擬提交）與輸入組選擇規則攻擊。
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
OUT = RS / 'agents/data_monitor/mon54'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon54_e2e')
CACHE0 = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
PY = ['python3', '-I', '-B', '-W', 'ignore']
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.pycache_prefix = '/nonexistent/mon54_no_pyc'
sys.path.insert(0, str(MIX5)); sys.path.insert(0, str(FWD))
import fwdv3lib as F  # noqa: E402
import loader_v3 as LD  # noqa: E402
import picks_snapshot_v3 as PS  # noqa: E402
MX = LD.MX; L = LD.L

RES = []; PICKS = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
snap = lambda: {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FWD0 = snap()
REC_PATS = ('forward_tracker.csv', 'forward_eval_v3_ledger.csv', 'forward_eval_v3_*.json', 'acceptance_v3_ledger.csv', 'acceptance_v3_*.json',
            'inputs_registry.csv', 'inputs_manifest_*.json', 'picks_ledger.csv', 'picks_*.csv')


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


def we50(path, ser):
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
print(f'延伸快取 A：{len(NIDX)} 日到 {pd.Timestamp(NIDX[-1]).date()}（新 {len(newd)} 日）；{time.time() - t0:.0f}s', flush=True)


def picks_real(out, sim, s='2026-12-31', write=False, full=False):
    """picks_snapshot_v3.run 真實分支的同一組函式（測試資料夾＋模擬提交；日曆＝合成）。"""
    s = pd.Timestamp(s)
    an = F.SimAnchor(Path(sim), Path(out))
    F.check_records(out, an)
    PS.check_signal(CALD, s, cal2=CALD)
    ref = F.load_hist_ref()
    set_row, acc_row, _ = LD.real_gate(out, an, s, ref)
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
                 code_v3_sha256='test', script_sha256='test', lag_td=lag, late=lag > PS.DEADLINE_TD, set_id=set_row['set_id'], cross_sha=CALD['sha'])
        PS.write_snapshot(picks, n, s, out, m, 'real')
    del D
    return set_row['set_id'], picks, n, meta, extra


def reg(cache, e50p, out, sim, note=''):
    return run(PY + ['forward/register_inputs_v3.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim, '--note', note])


def acc(cache, e50p, out, sim, bg=False):
    args = PY + (['-u'] if bg else []) + ['forward/acceptance_check_v3.py', '--panel-cache', cache, '--e50', e50p, '--out-dir', out, '--anchor-sim', sim]
    return run(args, bg=bg)


def gate_try(out, sim, s='2026-12-31'):
    try:
        r, a, _ = LD.real_gate(Path(out), F.SimAnchor(Path(sim), Path(out)), pd.Timestamp(s), F.load_hist_ref())
        return f"SELECTED #{r['set_id']}（{a['status']}）"
    except F.Refused as ex:
        return f'REFUSED {ex}'


# ================================================================ E1 月檢（12-31 晚、01-04 晚）
EA = we50(SCR / 'e50_A.csv', e)
E1231 = we50(SCR / 'e50_1231.csv', e[e.index <= '2026-12-31']); E0104 = we50(SCR / 'e50_0104.csv', e[e.index <= '2027-01-04'])
OH = SCR / 'ohlc_0104.csv'; eo[eo.index <= '2027-01-04'].rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(OH, index=False)
(SCR / 'cal_1231.txt').write_text(''.join(f'{d.date()}\n' for d in CAL if d <= pd.Timestamp('2026-12-31')))
TRK = SCR / 'mc_tracker.csv'
rc1, o1 = run(PY + ['forward/monthly_check_v3.py', '--month', '2026-12', '--e50', E1231, '--tracker', TRK, '--calendar', SCR / 'cal_1231.txt',
                    '--cross-calendar', SCR / 'cal_1231.txt', '--now-utc', '2026-12-31T09:00:00Z'])
rc2, o2 = run(PY + ['forward/monthly_check_v3.py', '--month', '2026-12', '--e50', E0104, '--ohlc', OH, '--tracker', TRK, '--calendar', SCR / 'cal_full.txt',
                    '--cross-calendar', SCR / 'cal_full.txt', '--now-utc', '2027-01-04T09:00:00Z'])
tr = F.read_rows(TRK)
rec('E1', '首判流程', 'monthly_check_v3：12-31 晚 decision、01-04 晚 execution（測試 tracker、合成日曆）', 'rc0／rc0；decision＋execution 各 1 列',
    f"rc{rc1}/rc{rc2}；{[(r['row_type'], r['decision_date'], r['regime'], r.get('exec_date')) for r in tr]}",
    not (rc1 == 0 and rc2 == 0 and [r['row_type'] for r in tr] == ['decision', 'execution']), (o1.splitlines() or [''])[0][:300])

# ================================================================ E2～E4 登錄 → 驗收 → 名單（組 A）
GA, SA = SCR / 'gA', SCR / 'gA_sim'
rc, o = reg(CA, EA, GA, SA, '組 A'); commit(GA, SA)
rec('E2', '首判流程', 'register_inputs_v3（延伸到 2027-01-08 的組 A）', 'rc0、組 #1', f'rc{rc}', rc != 0, tail(o, 1))
g0 = gate_try(GA, SA)
rec('E2b', '選組規則', '登錄後、驗收前選組', '拒（第一個涵蓋組尚未驗收）', g0[:60], not g0.startswith('REFUSED'), g0)
rc, o = acc(CA, EA, GA, SA); commit(GA, SA)
J = json.load(open(GA / 'acceptance_v3_1.json', encoding='utf-8')) if (GA / 'acceptance_v3_1.json').exists() else {}
rec('E3', '首判流程', 'acceptance_check_v3（組 #1；含 B 診斷 END＝01-08）', 'rc0 PASS', f"rc{rc} {J.get('status')} B_zero {J.get('B', {}).get('zero')}", rc != 0, tail(o, 3))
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
    JB = json.load(open(GB / 'acceptance_v3_1.json', encoding='utf-8')) if (GB / 'acceptance_v3_1.json').exists() else {}
    sid, pB, nB, _, _ = picks_real(GB, SB)
    for x in pB:
        PICKS.append(dict(case='B（%s 11-02～01-08 漸增 ×1.35）' % tgt, rank=x['rank'], code=x['code'], score=x['score']))
    diff = sorted(set(x['code'] for x in pB) ^ set(x['code'] for x in pA))
    rec('S1', '驗收涵蓋（A2～A4）', f'延伸面板中 {tgt}（組 A 第 {[r for r, c, _ in topA if c == tgt][0]} 名）10-31 之後價格漸增到 ×1.35（模擬資料組錯誤）',
        '驗收應能發現前推區段資料異常（至少對照第二來源）', f"驗收 {JB.get('status')}；名單差 {diff}", JB.get('status') == 'PASS' and bool(diff),
        f"A2 {JB.get('A_D', {}).get('equal')} A3 {JB.get('A_panel', {}).get('equal')}；組 B 名單 {[x['code'] for x in pB]}")

# ================================================================ S2 偽造 FAIL：手寫一列 FAIL（無 JSON）跳過先登錄的組
    GF, SF = SCR / 'gF', SCR / 'gF_sim'
    rc1, _ = reg(CA, EA, GF, SF, '組 #1＝A'); commit(GF, SF)
    with open(GF / 'acceptance_v3_ledger.csv', 'w', newline='', encoding='utf-8') as f:
        import acceptance_check_v3 as AC
        w = csv.DictWriter(f, fieldnames=AC.LEDGER_COLS); w.writeheader()
        w.writerow(dict(run_utc='2027-01-12T00:00:00Z', set_id='1', json_file='acceptance_v3_1.json', json_sha256='0' * 64, status='FAIL'))
    commit(GF, SF)
    rc2, _ = reg(CB, EA, GF, SF, '組 #2＝B'); commit(GF, SF)
    rc3, o3 = acc(CB, EA, GF, SF); commit(GF, SF)
    g = gate_try(GF, SF)
    sid, pF, _, _, _ = picks_real(GF, SF)
    rec('S2', '選組規則', '對先登錄的組 #1（資料正常）手寫一列 status＝FAIL 的驗收 ledger（驗收 JSON 不存在、sha 全 0），commit；再登錄並驗收組 #2',
        'Refused（FAIL 列也應核對 JSON 存在、sha、重算結果）', g[:40], g.startswith('SELECTED #2'),
        f"選組 {g}；名單 {[x['code'] for x in pF]}（＝組 B）；#1 的 acceptance_v3_1.json 存在 {(GF / 'acceptance_v3_1.json').exists()}")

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
JR = json.load(open(GR / 'acceptance_v3_1.json', encoding='utf-8')) if (GR / 'acceptance_v3_1.json').exists() else {}
g = gate_try(GR, SR)
same = sha(ER) == JR.get('manifest', {}).get(str(ER.resolve()))
rec('S3', '選組規則', '組 #1 驗收執行中（A1～A3 算完、B 診斷時）對含息檔多寫一個換行，結束後還原', '不應讓「資料正常」的組被永久判 FAIL；或閘門應重驗 FAIL 組',
    f"rc{p.returncode} {JR.get('status')} {JR.get('fail_reasons')}；還原後檔＝登錄值 {same}", JR.get('status') == 'FAIL' and same, f'之後選組：{g}')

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
with open(OUT / 'e2e_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
if PICKS:
    with open(OUT / 'e2e_picks.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(PICKS[0].keys())); w.writeheader(); w.writerows(PICKS)
print(f'缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
