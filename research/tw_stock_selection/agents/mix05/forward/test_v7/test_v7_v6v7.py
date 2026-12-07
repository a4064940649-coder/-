#!/usr/bin/env python3
"""FWD-06：v6／v7 判斷一致性與接續（自 test_v6 的 test_v6_v5v6 改寫；v5、v6 檔不改，只執行）。monthly_check_v5／v6／v7 對同一份資料各寫一個測試 tracker，判斷欄逐欄比對。
  S1  真實資料 2026-11（真實 tsd、真實日曆、HEAD 凍結參考、事件檔與 TWT49U；延伸含息檔＝凍結檔原位元組＋官方序列 11-23～12-04 repr）：decision＋execution；v6＝v7（v5 也比）。
  S2  合成 12-31 晚：decision。S3  合成 01-04 晚：execution。
  S4  合成 2027-01：01-22 合成除息（股利 1.0；tsd change＝close−(前收−息)）。v6 以測試事件檔 --events；v7 另以 --twt-dir（真實 TWT49U 複本＋合成 2027-01 月檔，
      F3：息事件必須 TWT49U 有）；01-29 decision、02-01 execution；v6＝v7。
  S4b 除息日 ×1.05 → v6、v7 皆 rc4。S4c（F3）v7 只給事件檔、TWT49U 無 2027-01 → rc2（v6 rc0：v6 只靠單一來源；預期差異，僅此一項，屬 F3 修正）。
  S5  接續：v5 寫 2026-12 decision → v6 寫 01-04 execution → v7 寫 2027-01 decision／execution；前面版本的列原樣保留，判斷欄與純 v7 tracker 逐欄相同。
  S5b v6 已寫的 tracker，v7 以不同資料重跑 → 不寫、不改既有列。
  R1  登錄接續：register_inputs_v6 登錄＋acceptance_check_v6 驗收（模擬提交）→ v7 閘門（loader_v7.real_gate）選定該組（v6 驗收 JSON 的程式 sha 依 CODE_v6 核對）。
  R2  register_inputs_v6 登錄 → acceptance_check_v7 驗收 PASS → v7 閘門選定（ledger：v6 列在前、v7 列在後）。
  R3  版本順序（函式層 _version_order）：v7 列之後又出現 v6 列 → 拒；未知 tool_version → 拒；v6→v7 → 通過。
判斷欄＝decision_date、confirm、e50_tr_close、ma200、ret60、regime、prev_*、M3_*／M4_*、quarter_end、counted、exec_date、e50_*、decision_month、regime_engine_basis、
exec_date_market、e50_sha256、e50_last_date、calendar_*、ohlc_sha256、prereg_sha256。其餘欄（run_utc、script_sha256、tool_version、note 等程序欄）只列出差異。
python3 -I -B -W ignore test_v7_v6v7.py > test_v7_v6v7_stdout.txt（結果 test_v7_v6v7_results.csv）"""
import sys, csv, glob, shutil, hashlib, subprocess, time, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd06_v6v7_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T6 = FWD / 'test_v7'
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SCR = SP / 'fwd06_v6v7'
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
exec(compile((T6 / 'v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
PY = ['python3', '-I', '-B', '-W', 'ignore']
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FZ_RAW = E50.read_bytes()
FZS = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
RES = []
T0 = time.time()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FWD0 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
JUDGE = ['row_type', 'decision_date', 'confirm', 'e50_tr_close', 'ma200', 'ret60', 'regime', 'prev_decision_date', 'prev_regime', 'M3_ws', 'M3_we', 'M3_cash', 'M3_switch',
         'M4_ws', 'M4_we', 'M4_cash', 'M4_switch', 'quarter_end', 'counted', 'exec_date', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open', 'decision_month',
         'regime_engine_basis', 'exec_date_market', 'e50_sha256', 'e50_last_date', 'calendar_sha256', 'calendar_last_date', 'ohlc_sha256', 'prereg_sha256']


def rec(tid, what, expect, ok, detail):
    RES.append(dict(id=tid, test=what, expect=expect, passed=bool(ok), detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'PASS' if ok else '★FAIL'}] {tid} {what} → {str(detail)[:400]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args):
    p = subprocess.run([str(a) for a in args], cwd=str(MIX5), capture_output=True, text=True, timeout=1800)
    return p.returncode, (p.stdout + p.stderr).strip()


def mc(ver, month, e50p, tracker, extra=()):
    ex = list(extra)
    drop = {'v5': ('--events', '--twt-dir'), 'v6': ('--twt-dir',)}.get(ver, ())   # v5 沒有 --events；v6 沒有 --twt-dir（v7 新增）
    for opt in drop:
        if opt in ex:
            i = ex.index(opt); del ex[i:i + 2]
    return run(PY + [f'forward/{ver}/monthly_check_{ver}.py', '--month', month, '--e50', e50p, '--tracker', tracker, *ex])


def cmp_rows(a, b):
    """回傳 (判斷欄是否全同, 判斷欄差異, 程序欄差異欄名)。"""
    if len(a) != len(b):
        return False, [f'列數 {len(a)} vs {len(b)}'], []
    jd, od = [], set()
    for i, (x, y) in enumerate(zip(a, b)):
        for c in JUDGE:
            if x.get(c) != y.get(c):
                jd.append(f'列{i} {c}: {x.get(c)!r} vs {y.get(c)!r}')
        for c in set(x) | set(y):
            if c not in JUDGE and x.get(c) != y.get(c):
                od.add(c)
    return not jd, jd, sorted(od)


def summary(rows):
    return [(r['row_type'], r['decision_date'], r['regime'], r['e50_tr_close'][:10], r.get('exec_date', '')) for r in rows]


# ---------------------------------------------------------------- S1：真實資料 2026-11
OFF = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', dtype={'adj': str})
OFF['date'] = pd.to_datetime(OFF['date'])
offp = OFF[OFF['date'] > FZS.index[-1]].set_index('date')['adj'].astype(float)
E_REAL = SCR / 'e50_real.csv'
E_REAL.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in offp.items()).encode())
t = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2026/2026-1[012].parquet'))):
    x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close'])
    t.append(x[(x['code'] == '0050') & (x['market'] == 'twse')])
t = pd.concat(t); t['date'] = pd.to_datetime(t['date'].astype(str)); t = t.drop_duplicates('date').set_index('date').sort_index()
O_REAL = SCR / 'ohlc_real.csv'
_o = t[t.index >= pd.Timestamp('2026-11-02')]
O_REAL.write_text('date,open,high,low,close\n' + ''.join(f'{d.date()},{float(r.open)!r},{float(r.high)!r},{float(r.low)!r},{float(r.close)!r}\n' for d, r in _o.iterrows()))
S1R = {}
for ver in ('v5', 'v6', 'v7'):
    rc, o = mc(ver, '2026-11', E_REAL, SCR / f's1_{ver}.csv', ('--ohlc', O_REAL))
    print(f'  S1 {ver} rc{rc}：{[x for x in o.splitlines() if "判斷日" in x][:1]}', flush=True)
    if rc != 0:
        print(o[-600:])
    S1R[ver] = F.read_rows(SCR / f's1_{ver}.csv') if (SCR / f's1_{ver}.csv').exists() else []
ok, jd, od = cmp_rows(S1R['v6'], S1R['v7'])
ok5, jd5, _ = cmp_rows(S1R['v5'], S1R['v7'])
rec('S1', '真實資料 2026-11（含 --ohlc）：v5、v6、v7 各寫一個測試 tracker', 'decision＋execution 兩列；v6＝v7 判斷欄逐欄相同（v5＝v7 亦同）', ok and ok5 and len(S1R['v7']) == 2,
    f"{summary(S1R['v7'])}；v6/v7 判斷差異 {jd[:3]}；v5/v7 {jd5[:3]}；程序欄差異 {od}")

# ---------------------------------------------------------------- 合成 12-31～2027-02-01（同 mon54_mc_attacks 夾具；另加 01-22 合成除息）
cal_real = F.load_calendar_primary()['dates']
syn = list(pd.bdate_range('2026-12-07', '2026-12-31')) + list(pd.bdate_range('2027-01-04', '2027-02-05'))
CAL = sorted(set(cal_real[cal_real <= '2026-12-04']) | set(syn))
e = FZS.copy()
for d in t.index[t.index > e.index[-1]]:
    prev = t.index[t.index < d][-1]
    e.loc[d] = e.iloc[-1] * t.loc[d, 'close'] / t.loc[prev, 'close']
rng = np.random.default_rng(56)
ohlc = t[['open', 'high', 'low', 'close']].copy()
EXD, DIV = pd.Timestamp('2027-01-22'), 1.0
for d in syn:
    p = ohlc['close'].iloc[-1]
    base = p - DIV if d == EXD else p
    r = rng.normal(0.002, 0.012)
    c = base * (1 + r); o = base * (1 + rng.normal(0, 0.004))
    ohlc.loc[d] = [o, max(o, c) * 1.003, min(o, c) * 0.997, c]
    e.loc[d] = e.iloc[-1] * c / base
e = e.sort_index()
_TD = [d for d in CAL if d >= pd.Timestamp('2026-10-01')]
TSD = write_syn_tsd(SCR / 'tsd', _TD, ohlc)
_f = TSD / '2027' / '2027-01.parquet'
_x = pd.read_parquet(_f)
_m = (_x['code'] == '0050') & (_x['date'] == EXD.strftime('%Y-%m-%d'))
_pc = float(ohlc['close'][ohlc.index < EXD].iloc[-1])
_x.loc[_m, 'change'] = float(ohlc.loc[EXD, 'close']) - (_pc - DIV)           # 除息日漲跌以參考價（前收−息）計
_x.to_parquet(_f, index=False)
EVT = SCR / 'events_test.csv'
EVT.write_bytes((RS / 'raw/e50_tr_official/etf_0050_events.csv').read_bytes() +
                f'{EXD.date()},息,{_pc!r},{_pc - DIV!r},{DIV},{_pc / (_pc - DIV)!r},測試合成,1\n'.encode())
import gzip
TWD = SCR / 'twt'
shutil.copytree(RS / 'raw/twt49u/twse-exright', TWD)
(TWD / '2027').mkdir(exist_ok=True)
_hdr = gzip.decompress((TWD / '2026' / '2026-07.csv.gz').read_bytes()).decode('utf-8').splitlines()[0]
(TWD / '2027' / '2027-01.csv.gz').write_bytes(gzip.compress((_hdr + '\n' + f'{EXD.date()},0050,{_pc!r},{_pc - DIV!r},{DIV},息\n').encode('utf-8')))


def wcal(name, dates):
    p = SCR / name; p.write_text(''.join(f'{pd.Timestamp(d).date()}\n' for d in sorted(dates))); return p


def we50(name, ser):
    p = SCR / name; p.write_bytes(FZ_RAW + ''.join(f'{d.date()},{float(v)!r}\n' for d, v in ser[ser.index > FZS.index[-1]].items()).encode()); return p


def wohlc(name, df):
    p = SCR / name
    p.write_text('date,open,high,low,close\n' + ''.join(f'{d.date()},{float(r.open)!r},{float(r.high)!r},{float(r.low)!r},{float(r.close)!r}\n' for d, r in df.iterrows()))
    return p


C1231 = wcal('cal_1231.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-31')])
C0104 = wcal('cal_0104.txt', [d for d in CAL if d <= pd.Timestamp('2027-01-04')])
C0201 = wcal('cal_0201.txt', [d for d in CAL if d <= pd.Timestamp('2027-02-01')])
E1231, E0104, E0201 = we50('e1231.csv', e[e.index <= '2026-12-31']), we50('e0104.csv', e[e.index <= '2027-01-04']), we50('e0201.csv', e[e.index <= '2027-02-01'])
O0104, O0201 = wohlc('o0104.csv', ohlc[(ohlc.index >= '2026-11-02') & (ohlc.index <= '2027-01-04')]), wohlc('o0201.csv', ohlc[(ohlc.index >= '2026-11-02') & (ohlc.index <= '2027-02-01')])


def common(cal, now):
    return ('--calendar', cal, '--cross-calendar', cal, '--now-utc', now, '--tsd-daily', TSD, '--events', EVT, '--twt-dir', TWD)


STEPS = [('2026-12', E1231, common(C1231, '2026-12-31T10:00:00Z')),
         ('2026-12', E0104, common(C0104, '2027-01-04T10:00:00Z') + ('--ohlc', O0104)),
         ('2027-01', E0201, common(C0201, '2027-01-29T10:00:00Z')),
         ('2027-01', E0201, common(C0201, '2027-02-01T10:00:00Z') + ('--ohlc', O0201))]
out = {}
for ver in ('v5', 'v6', 'v7'):
    trk = SCR / f'syn_{ver}.csv'
    rcs = []
    for k, (month, ep, ex) in enumerate(STEPS):
        rc, o = mc(ver, month, ep, trk, ex)
        rcs.append(rc)
        if rc != 0:
            print(f'  {ver} 步驟 {k} rc{rc}：{o[-500:]}', flush=True)
        if k == 2 and ver == 'v7':
            print(f'  v7 2027-01：{[x for x in o.splitlines() if "D1" in x][:1]}'[:600], flush=True)
    out[ver] = (rcs, F.read_rows(trk) if trk.exists() else [])
a, a5, b = out['v6'][1], out['v5'][1], out['v7'][1]
for tid, lab, sel in (('S2', '合成 12-31 晚：2026-12 decision', lambda r: r['row_type'] == 'decision' and r['decision_date'] == '2026-12-31'),
                      ('S3', '合成 01-04 晚：2026-12 execution（--ohlc）', lambda r: r['row_type'] == 'execution' and r['decision_date'] == '2026-12-31'),
                      ('S4', '合成 2027-01（01-22 除息：v6 依事件檔、v7 依事件檔＋TWT49U 並核 tsd；v5 寬鬆界限）：decision 01-29＋execution 02-01',
                       lambda r: r['decision_date'] == '2027-01-29')):
    aa, bb, cc = [r for r in a if sel(r)], [r for r in b if sel(r)], [r for r in a5 if sel(r)]
    ok, jd, od = cmp_rows(aa, bb)
    ok5, jd5, _ = cmp_rows(cc, bb)
    rec(tid, lab, '三版皆 rc0；v6＝v7 判斷欄逐欄相同（v5 亦同）', ok and ok5 and len(bb) >= 1 and all(out[v][0] == [0, 0, 0, 0] for v in ('v5', 'v6', 'v7')),
        f"rc v5 {out['v5'][0]} v6 {out['v6'][0]} v7 {out['v7'][0]}；{summary(bb)}；v6/v7 判斷差異 {jd[:3]}；v5/v7 {jd5[:3]}；程序欄差異 {od}")
# 除息日 ×1.05：v6、v7 皆擋
e_bad = e.copy(); e_bad[e_bad.index >= EXD] *= 1.05
EB = we50('e0201_bad.csv', e_bad[e_bad.index <= '2027-02-01'])
r6 = mc('v6', '2027-01', EB, SCR / 'bad_v6.csv', common(C0201, '2027-01-29T10:00:00Z'))
r7 = mc('v7', '2027-01', EB, SCR / 'bad_v7.csv', common(C0201, '2027-01-29T10:00:00Z'))
rec('S4b', '同 S4，但 01-22 除息日含息報酬 ×1.05（MON-56 E2 情境）', 'v6 rc4、v7 rc4，皆不寫', r6[0] == 4 and r7[0] == 4 and not (SCR / 'bad_v6.csv').exists()
    and not (SCR / 'bad_v7.csv').exists(), f'v6 rc{r6[0]}；v7 rc{r7[0]}：{r7[1].splitlines()[-1][:200] if r7[1] else ""}')
_ex = list(common(C0201, '2027-01-29T10:00:00Z')); _i = _ex.index('--twt-dir'); del _ex[_i:_i + 2]
r7c = mc('v7', '2027-01', E0201, SCR / 'one_src_v7.csv', _ex)
rec('S4c', 'F3：v7 只有事件檔有 01-22 息、TWT49U（git HEAD）無 2027-01 月檔', 'v7 rc2、不寫（v6 同資料 rc0：單一來源即放行，屬 F3 修正的預期差異）',
    r7c[0] == 2 and not (SCR / 'one_src_v7.csv').exists(), f'rc{r7c[0]}：{r7c[1].splitlines()[-1][:200] if r7c[1] else ""}')

# ---------------------------------------------------------------- S5：v5 寫 2026-12 decision → v6 寫 01-04 execution → v7 接續 2027-01
trk = SCR / 'cont.csv'
rc0, o0 = mc('v5', *STEPS[0][:2], trk, STEPS[0][2])
rc1, o1 = mc('v6', *STEPS[1][:2], trk, STEPS[1][2])
prev_rows = F.read_rows(trk) if trk.exists() else []
rcs = []
for month, ep, ex in STEPS[2:]:
    rc, o = mc('v7', month, ep, trk, ex); rcs.append(rc)
    if rc != 0:
        print(f'  S5 v7 rc{rc}：{o[-400:]}')
cont = F.read_rows(trk) if trk.exists() else []
ok, jd, od = cmp_rows(cont, b)
kept = len(prev_rows) == 2 and cont[:2] == prev_rows and [r.get('tool_version') for r in prev_rows] == ['monthly_check_v5', 'monthly_check_v6']
rec('S5', 'v5 寫 2026-12 decision、v6 寫 01-04 execution，再由 v7 以同一 tracker 接續 2027-01 decision／execution',
    'v5、v6 rc0、v7 兩步皆 rc0；前版列原樣保留；判斷欄與純 v7 tracker 逐欄相同', rc0 == 0 and rc1 == 0 and rcs == [0, 0] and kept and ok,
    f'v5 rc{rc0}、v6 rc{rc1}、v7 {rcs}；保留 {kept}；tool_version {[r.get("tool_version") for r in cont]}；判斷差異 {jd[:3]}；程序欄差異 {od}')
# S5b：v6 已寫的 tracker，v7 以不同資料（12-31 起 ×1.001）重跑 2026-12 → 不寫、不改既有列
trk2 = SCR / 'cont2.csv'; shutil.copy2(SCR / 'syn_v6.csv', trk2)
rows2 = F.read_rows(trk2)
e_alt = e.copy(); e_alt[e_alt.index >= pd.Timestamp('2026-12-31')] *= 1.0 + 1e-3
rc, o = mc('v7', '2026-12', we50('e0104_alt.csv', e_alt[e_alt.index <= '2027-01-04']), trk2, STEPS[1][2])
rec('S5b', 'v6 已寫 2026-12 列後，v7 以 12-31 收盤不同（×1.001；tsd 同步不變 → 實際上 D1 會先擋）的含息檔重跑', 'v7 不寫：rc4（D1）或 rc3（mismatch）；v6 列不被改',
    rc in (3, 4) and F.read_rows(trk2) == rows2, f'rc{rc}：{o.splitlines()[-1][:200] if o else ""}')

# ---------------------------------------------------------------- R：登錄／驗收紀錄接續（v6 寫 → v7 讀）
del e, ohlc
LD = F.load_module('loader_v7')
CA = SP / 'mon54_e2e' / 'cache_A'
eo = pd.read_csv(CA / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
with np.load(CA / 'panel_cs.npz', allow_pickle=False) as z:
    P0 = {k: z[k].copy() for k in ('IDX', 'COLS', 'O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG', 'MK')}
with np.load(CA / 'innov.npz', allow_pickle=False) as z:
    I_IDX = pd.DatetimeIndex(z['IDX'])
PIDX = pd.DatetimeIndex(P0['IDX']); PCOLS = np.asarray(P0['COLS']).astype(str)
ul = min(PIDX[-1], I_IDX[-1])
post = eo.index[(eo.index > FZS.index[-1]) & (eo.index <= ul)]
_e = [float(FZS.iloc[-1])]
for i, d in enumerate(post):
    prev = FZS.index[-1] if i == 0 else post[i - 1]
    _e.append(_e[-1] * float(eo.loc[d, 'close']) / float(eo.loc[prev, 'close']))
E50A = SCR / 'e50_A.csv'
E50A.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in zip(post, _e[1:])).encode())
TSDA = SCR / 'tsd_A'; (TSDA / '2026').mkdir(parents=True); (TSDA / '2027').mkdir()
shutil.copy2(RS / 'raw/tsd_extra/daily/2026/2026-10.parquet', TSDA / '2026' / '2026-10.parquet')
parts = {}
for d in [d for d in PIDX if d > pd.Timestamp('2026-10-30')]:
    ti = PIDX.get_loc(d); okc = np.isfinite(P0['C'][ti])
    df = pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'), code=PCOLS[okc], market=np.where(P0['MK'][ti, okc] == 2, 'tpex', 'twse'), open=P0['O'][ti, okc],
                           high=P0['H'][ti, okc], low=P0['L'][ti, okc], close=P0['C'][ti, okc], volume=P0['VOL'][ti, okc], amount=P0['AMT'][ti, okc], change=P0['CHG'][ti, okc]))
    pc = float(eo['close'][eo.index < d].iloc[-1])
    df = pd.concat([df, pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code='0050', market='twse', open=float(eo.loc[d, 'open']), high=float(eo.loc[d, 'high']),
                                           low=float(eo.loc[d, 'low']), close=float(eo.loc[d, 'close']), volume=1e7, amount=1e9, change=float(eo.loc[d, 'close']) - pc)])],
                   ignore_index=True)
    parts.setdefault((d.year, d.month), []).append(df)
for (yy, mm), ps in parts.items():
    pd.concat(ps, ignore_index=True).to_parquet(TSDA / f'{yy}' / f'{yy}-{mm:02d}.parquet', index=False)
del P0, parts
pad_settle(TSDA)


def regv(ver, out, sim, note):
    return run(PY + [f'forward/{ver}/register_inputs_{ver}.py', '--panel-cache', CA, '--e50', E50A, '--out-dir', out, '--anchor-sim', sim, '--note', note, '--tsd-daily', TSDA])


def accv(ver, out, sim):
    return run(PY + [f'forward/{ver}/acceptance_check_{ver}.py', '--panel-cache', CA, '--e50', E50A, '--out-dir', out, '--anchor-sim', sim, '--tsd-daily', TSDA, '--skip-b'])


def gate7(out, sim):
    try:
        with __import__('contextlib').redirect_stdout(__import__('io').StringIO()):
            r_, a_, J_, sg = LD.real_gate(Path(out), F.SimAnchor(Path(sim), Path(out)), '2026-12-31', F.load_hist_ref(), tsd_root=TSDA)
        return 'SELECTED', r_, a_, J_
    except F.Refused as ex:
        return 'REFUSED', str(ex), None, None


for tid, accver in (('R1', 'v6'), ('R2', 'v7')):
    O_, S_ = SCR / f'reg_{tid}', SCR / f'sim_{tid}'; O_.mkdir()
    rc1, o1 = regv('v6', O_, S_, f'{tid} v6 登錄'); F.sim_commit(O_, S_)
    rc2, o2 = accv(accver, O_, S_); F.sim_commit(O_, S_)
    gg = gate7(O_, S_)
    led = [r_.get('tool_version') for r_ in F.read_rows(O_ / 'acceptance_v6_ledger.csv')] if (O_ / 'acceptance_v6_ledger.csv').exists() else []
    regt = [r_.get('tool_version') for r_ in F.read_rows(O_ / 'inputs_registry_v6.csv')] if (O_ / 'inputs_registry_v6.csv').exists() else []
    rec(tid, f'register_inputs_v6 登錄＋acceptance_check_{accver} 驗收（模擬提交）→ v7 閘門（loader_v7.real_gate）',
        f'登錄 rc0、驗收 rc0 PASS、v7 閘門選定 #1（registry {regt}、ledger {led}）', rc1 == 0 and rc2 == 0 and gg[0] == 'SELECTED' and gg[1].get('set_id') == '1',
        f"登錄 rc{rc1}；驗收 rc{rc2}；閘門 {gg[0]} {(gg[3] or {}).get('tool', '') if gg[0] == 'SELECTED' else gg[1][:250]}；registry {regt}；ledger {led}")
st_ = []
for rows in ([{'tool_version': 'acceptance_check_v6'}, {'tool_version': 'acceptance_check_v7'}],
             [{'tool_version': 'acceptance_check_v7'}, {'tool_version': 'acceptance_check_v6'}],
             [{'tool_version': 'acceptance_check_v5'}]):
    try:
        LD._version_order(rows, 'tool_version', 'acceptance_check_v6', 'acceptance_check_v7', '測試 ledger'); st_.append('pass')
    except F.Refused:
        st_.append('rc5')
rec('R3', '版本順序（_version_order）：v6→v7、v7 之後又有 v6、未知版本 v5', 'pass／rc5／rc5', st_ == ['pass', 'rc5', 'rc5'], st_)

FWD1 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', not chg, f'{len(FWD1)} 檔；改動 {chg}')
shutil.rmtree(SCR)
with open(T6 / 'test_v7_v6v7_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f"\n合計 {sum(r['passed'] for r in RES)}/{len(RES)} 通過；{time.time() - T0:.0f}s")
