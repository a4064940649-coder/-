#!/usr/bin/env python3
"""FWD-05：v5／v7 判斷一致性與接續。monthly_check_v5（v5 檔不改，只執行）與 monthly_check_v7 對同一份資料各寫一個測試 tracker，判斷欄逐欄比對。
  S1  真實資料 2026-11（真實 tsd、真實主日曆與 trading_days.txt、HEAD 凍結參考與事件檔；延伸含息檔＝凍結檔原位元組＋官方序列 11-23～12-04 repr）：decision＋execution。
  S2  合成 12-31 晚（真實 tsd 0050 到 12-04＋之後合成；主＝交叉日曆到 12-31）：decision。
  S3  合成 01-04 晚（同 tracker 加 --ohlc）：execution。
  S4  合成 2027-01：01-22 有一次合成除息（股利 1.0；tsd change＝close−(前收−息)；v7 以測試事件檔 --events 精確核對，v5 走寬鬆界限），01-29 decision、02-01 execution。
  S5  接續：v5 寫 2026-12 decision 後，v7 以同一 tracker 寫 01-04 execution、2027-01 decision／execution → v5 列不重寫，結果與純 v7 tracker 逐欄相同。
判斷欄＝decision_date、confirm、e50_tr_close、ma200、ret60、regime、prev_decision_date、prev_regime、M3_*／M4_*、quarter_end、counted、exec_date、e50_open_raw、
e50_close_raw、e50_tr_open、decision_month、regime_engine_basis、exec_date_market、e50_sha256、e50_last_date、calendar_sha256、calendar_last_date、ohlc_sha256、prereg_sha256。
其餘欄（run_utc、script_sha256、code_v2_sha256、tool_version、檔名路徑、note 等程序欄）只列出差異、不判失敗。
python3 -I -B -W ignore test_v7_v5v7.py > test_v7_v5v7_stdout.txt（結果 test_v7_v5v7_results.csv）"""
import sys, csv, glob, shutil, hashlib, subprocess, time, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd06_v5v7_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T6 = FWD / 'test_v7'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd06_v5v7')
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
    if ver == 'v5':                                           # v5 沒有 --events（E2 為 v7 新增）
        if '--events' in ex:
            i = ex.index('--events'); del ex[i:i + 2]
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
for ver in ('v5', 'v7'):
    rc, o = mc(ver, '2026-11', E_REAL, SCR / f's1_{ver}.csv', ('--ohlc', O_REAL))
    print(f'  S1 {ver} rc{rc}：{[x for x in o.splitlines() if "判斷日" in x][:1]}', flush=True)
    if rc != 0:
        print(o[-600:])
a, b = F.read_rows(SCR / 's1_v5.csv') if (SCR / 's1_v5.csv').exists() else [], F.read_rows(SCR / 's1_v7.csv') if (SCR / 's1_v7.csv').exists() else []
ok, jd, od = cmp_rows(a, b)
rec('S1', '真實資料 2026-11（含 --ohlc）：v5 與 v7 各寫一個測試 tracker', 'decision＋execution 兩列；判斷欄逐欄相同', ok and len(a) == 2,
    f'{summary(b)}；判斷差異 {jd[:3]}；程序欄差異 {od}')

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
    return ('--calendar', cal, '--cross-calendar', cal, '--now-utc', now, '--tsd-daily', TSD, '--events', EVT)


STEPS = [('2026-12', E1231, common(C1231, '2026-12-31T10:00:00Z')),
         ('2026-12', E0104, common(C0104, '2027-01-04T10:00:00Z') + ('--ohlc', O0104)),
         ('2027-01', E0201, common(C0201, '2027-01-29T10:00:00Z')),
         ('2027-01', E0201, common(C0201, '2027-02-01T10:00:00Z') + ('--ohlc', O0201))]
out = {}
for ver in ('v5', 'v7'):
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
a, b = out['v5'][1], out['v7'][1]
for tid, lab, sel in (('S2', '合成 12-31 晚：2026-12 decision', lambda r: r['row_type'] == 'decision' and r['decision_date'] == '2026-12-31'),
                      ('S3', '合成 01-04 晚：2026-12 execution（--ohlc）', lambda r: r['row_type'] == 'execution' and r['decision_date'] == '2026-12-31'),
                      ('S4', '合成 2027-01（01-22 除息：v7 依測試事件檔精確核對、v5 寬鬆界限）：decision 01-29＋execution 02-01', lambda r: r['decision_date'] == '2027-01-29')):
    aa, bb = [r for r in a if sel(r)], [r for r in b if sel(r)]
    ok, jd, od = cmp_rows(aa, bb)
    rec(tid, lab, '兩版皆 rc0；判斷欄逐欄相同', ok and len(bb) >= 1 and out['v5'][0] == [0, 0, 0, 0] and out['v7'][0] == [0, 0, 0, 0],
        f"rc v5 {out['v5'][0]} v7 {out['v7'][0]}；{summary(bb)}；判斷差異 {jd[:3]}；程序欄差異 {od}")
# 除息日 ×1.05：v7 擋、v5 放行（v5 的 E2 缺陷；兩版判斷不同的唯一來源是 v7 拒寫）
e_bad = e.copy(); e_bad[e_bad.index >= EXD] *= 1.05
EB = we50('e0201_bad.csv', e_bad[e_bad.index <= '2027-02-01'])
r5 = mc('v5', '2027-01', EB, SCR / 'bad_v5.csv', common(C0201, '2027-01-29T10:00:00Z'))
r6 = mc('v7', '2027-01', EB, SCR / 'bad_v7.csv', common(C0201, '2027-01-29T10:00:00Z'))
rec('S4b', '同 S4，但 01-22 除息日含息報酬 ×1.05（MON-56 E2 情境）', 'v5 rc0（寬鬆界限放行：E2 缺陷）；v7 rc4、不寫', r5[0] == 0 and r6[0] == 4 and not (SCR / 'bad_v7.csv').exists(),
    f'v5 rc{r5[0]}；v7 rc{r6[0]}：{r6[1].splitlines()[-1][:200] if r6[1] else ""}')

# ---------------------------------------------------------------- S5：v5 寫 2026-12 decision → v7 接續
trk = SCR / 'cont.csv'
rc0, o0 = mc('v5', *STEPS[0][:2], trk, STEPS[0][2])
v5rows = F.read_rows(trk) if trk.exists() else []
rcs = []
for month, ep, ex in STEPS[1:]:
    rc, o = mc('v7', month, ep, trk, ex); rcs.append(rc)
    if rc != 0:
        print(f'  S5 v7 rc{rc}：{o[-400:]}')
cont = F.read_rows(trk) if trk.exists() else []
ok, jd, od = cmp_rows(cont, b)
kept = len(v5rows) == 1 and cont[:1] == v5rows and v5rows[0].get('tool_version') == 'monthly_check_v5'
rec('S5', 'v5 寫 2026-12 decision 後由 v7 以同一 tracker 接續（01-04 execution、2027-01 decision／execution）',
    'v5 rc0、v7 三步皆 rc0；v5 列原樣保留（不重寫）；判斷欄與純 v7 tracker 逐欄相同', rc0 == 0 and rcs == [0, 0, 0] and kept and ok,
    f'v5 rc{rc0}、v7 {rcs}；保留 v5 列 {kept}；tool_version {[r.get("tool_version") for r in cont]}；判斷差異 {jd[:3]}；程序欄差異 {od}')
# S5b：v5 decision 被改（e50_tr_close 不同的資料）→ v7 rc3 mismatch（KEYS 比對沿用；v7 讀得懂 v5 列）
trk2 = SCR / 'cont2.csv'; shutil.copy2(SCR / 'syn_v5.csv', trk2)
rows2 = F.read_rows(trk2)
e_alt = e.copy(); e_alt[e_alt.index >= pd.Timestamp('2026-12-31')] *= 1.0 + 1e-3
rc, o = mc('v7', '2026-12', we50('e0104_alt.csv', e_alt[e_alt.index <= '2027-01-04']), trk2, STEPS[1][2])
rec('S5b', 'v5 已寫 2026-12 列後，v7 以 12-31 收盤不同（×1.001；tsd 同步不變 → 實際上 D1 會先擋）的含息檔重跑', 'v7 不寫：rc4（D1）或 rc3（mismatch）；v5 列不被改',
    rc in (3, 4) and F.read_rows(trk2) == rows2, f'rc{rc}：{o.splitlines()[-1][:200] if o else ""}')

FWD1 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', not chg, f'{len(FWD1)} 檔；改動 {chg}')
shutil.rmtree(SCR)
with open(T6 / 'test_v7_v5v7_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f"\n合計 {sum(r['passed'] for r in RES)}/{len(RES)} 通過；{time.time() - T0:.0f}s")
