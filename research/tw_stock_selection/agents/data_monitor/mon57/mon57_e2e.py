#!/usr/bin/env python3
"""MON-57 任務 3／4：v6 端到端演練（測試 tracker 全在 scratchpad；不寫 forward/）。不用 test_v6 腳本。
R 部：真實 repo 的 E1（git HEAD 已 commit 的 tsd，10-23～12-02/12-03；面板代號取 MON-54 合成快取 cache_A 的 COLS）＋真實歷史對「全部定案版本一致」的誤擋率。
A 部：真實資料到 2026-12-04：monthly_check_v6／v5 --month 2026-11 測試模式，同資料判斷逐欄比對；v6 正式模式 --dry（forward/ 前後快照）。
B 部：真實 tsd 2025～2026-12-04 複製到 scratchpad，合成延伸到 2027-02-01（0050 隨機漫步；2027-01-21 合成除息 1.2，tsd change＝0 照真實慣例）：
      12-31 v5 寫 decision → 01-04 v6（或 v5）寫 execution → 2027-01-29 v6 判斷（事件檔未更新 rc2／更新 rc0）→ 02-01 execution；三種 tracker 接續比對。
python3 -I -B -W ignore mon57_e2e.py → e2e_results.csv（stdout 另存 e2e_stdout.txt）。"""
import csv, glob, hashlib, importlib.util, io, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon57_e2e')
CACHE_A = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon54_e2e/cache_A')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []; T0 = time.time()


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1800]))
    print(f"[{'★缺陷' if defect else '通過'}] {i} {what} → {got}；{str(detail)[:500]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args):
    t = time.time()
    p = subprocess.run([str(x) for x in args], cwd=str(MIX5), capture_output=True, text=True, timeout=1800)
    return p.returncode, (p.stdout + p.stderr).strip(), round(time.time() - t, 1)


def snap():
    return {p.relative_to(FWD).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in FWD.rglob('*') if p.is_file()}


def rows(p):
    return list(csv.DictReader(open(p, encoding='utf-8'))) if Path(p).exists() else []


def line(o, key):
    return next((x for x in o.splitlines() if key in x), (o.splitlines() or [''])[-1])[:400]


# ================================================================ R：真實 repo E1
with np.load(CACHE_A / 'panel_cs.npz', allow_pickle=False) as z:
    COLS = [str(c) for c in z['COLS']]
an = F.GitAnchor(F.FWD)
tg = F.GitTsd(an, F.TSD_DAILY)
st = subprocess.run(['/usr/bin/git', '--no-optional-locks', '-C', '/home/user/-', 'status', '--porcelain', '--', 'research/tw_stock_selection/raw/tsd_extra/daily'],
                    capture_output=True, text=True).stdout
t = time.time()
try:
    raw, meta = F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp('2026-12-02'), COLS); r1 = 'rc0'
except (F.NotReady, F.Refused) as e:
    raw, meta, r1 = None, str(e), type(e).__name__
g = meta['tsd_git'] if isinstance(meta, dict) else {}
rec('R1', f'真實 repo：tsd 快照 10-23～12-02（面板代號 {len(COLS)}＋0050；git status tsd 乾淨＝{not st.strip()}；淺層邊界 6c0c633f）', 'rc0、定案後修正 0',
    r1, not (r1 == 'rc0' and g.get('late_n') == 0), f"{time.time() - t:.1f}s；history_commits {g.get('history_commits')}；first_settled {[c[:8] for c in g.get('first_settled_commits', [])]}；"
    f"settled_by {g.get('settled_by')}；late_n {g.get('late_n')}；n_rows {meta.get('n_rows') if isinstance(meta, dict) else ''}")
try:
    F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp('2026-12-03'), COLS); r2 = 'rc0'
except F.NotReady as e:
    r2 = 'rc2'
except F.Refused as e:
    r2 = 'rc5'
rec('R2', '真實 repo：終點 12-03（HEAD tsd 只到 12-04，其後 1 個市場日）', 'rc2', r2, r2 != 'rc2')
if raw is not None:
    p = SCR / 'snap_real.parquet'; p.write_bytes(raw)
    s = F.load_snapshot(p, meta['sha256'], meta)
    try:
        m = F.verify_snapshot_git(tg, s, COLS); r3 = 'rc0'
    except F.Refused as e:
        m, r3 = str(e), 'rc5'
    rec('R3', '真實 repo：驗收／閘門重建核對（verify_snapshot_git）', 'rc0', r3, r3 != 'rc0', m)
    revs, rm = F.committed_revisions(tg, s, COLS)
    rec('R4', '真實 repo：登錄後修正（HEAD tsd 對快照）', '0 筆', len(revs), len(revs) != 0, rm)
# R5：建議修法（--full-history，全部定案版本必須一致）在真實歷史上的誤擋：全部 twse 代號
t = time.time()
keys = F.tsd_keys('2026-10-23', '2026-12-04', 1)
cs = subprocess.run(['/usr/bin/git', '--no-optional-locks', '-C', '/home/user/-', 'rev-list', '--full-history', 'HEAD', '--', *[tg.rel(k) for k in keys]],
                    capture_output=True, text=True).stdout.split()
headv = {k: tg.oid(an.head_commit, k) for k in keys}
H = pd.concat([F._tsd_df(tg.blob(o)) for o in headv.values() if o]); H = F._norm_frame(H[H['market'] == 'twse'])
bad, ndays = [], set()
for c in cs:
    vers = {k: tg.oid(c, k) for k in keys}
    parts = [F._tsd_df(tg.blob(o)) for o in vers.values() if o]
    if not parts:
        continue
    X = pd.concat(parts); md = F.tsd_market_days(X)
    settled = [d for d in md if d >= F.FWD_SEG_START and (md > d).sum() >= 2]
    if not settled:
        continue
    ndays |= set(settled)
    a = F._norm_frame(X[(X['market'] == 'twse') & X['date'].isin(settled)])
    b = H[H['date'].isin(settled)]
    dd = F._diff_rows(a, b, limit=50)
    if dd:
        bad.append((c[:8], len(dd), dd[:2]))
rec('R5', f'真實 tsd 歷史（--full-history {len(cs)} 個 commit，全部 twse 代號）：每個 commit 中已定案的日子是否都＝HEAD（建議修法的誤擋率）', '0 個 commit 有差異',
    f'{len(bad)} 個 commit 有差異；定案日 {len(ndays)} 日；{time.time() - t:.0f}s', bool(bad), bad[:3])

# ================================================================ A：真實資料到 12-04
FZ = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FZ_RAW = FZ.read_bytes()
fz = pd.read_csv(FZ, parse_dates=['date']).set_index('date')['adj']
off = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
ext = off[off.index > fz.index[-1]]


def we50(path, s_after):
    Path(path).write_bytes(FZ_RAW + ''.join(f'{d.date()},{float(v)!r}\n' for d, v in s_after.items()).encode()); return path


def tsd0050(root, a='2026-10-01'):
    ps = []
    for f in sorted(glob.glob(str(Path(root) / '*' / '*.parquet'))):
        x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'change', 'volume'])
        ps.append(x[(x['code'].astype(str) == '0050') & (x['market'] == 'twse')])
    t = pd.concat(ps); t['date'] = pd.to_datetime(t['date'].astype(str).str[:10]); t = t[t['date'] >= a].set_index('date').sort_index()
    return t


def wohlc(path, t):
    with open(path, 'w') as f:
        f.write('date,open,high,low,close\n')
        for d, r in t.iterrows():
            f.write(f"{d.date()},{float(r['open'])!r},{float(r['high'])!r},{float(r['low'])!r},{float(r['close'])!r}\n")
    return path


F_ROOT = RS / 'raw/tsd_extra/daily'
E_REAL = we50(SCR / 'e50_real_1204.csv', ext)
t_real = tsd0050(F_ROOT)
O_REAL = wohlc(SCR / 'ohlc_real_1204.csv', t_real[t_real.index >= '2026-10-23'])
KEYS = ['decision_date', 'regime', 'regime_engine_basis', 'M3_ws', 'M3_we', 'M3_cash', 'M4_ws', 'M4_we', 'M4_cash', 'e50_tr_close', 'ma200', 'ret60', 'prev_regime',
        'prev_decision_date', 'counted', 'quarter_end']
out_rows = {}
for v in ('v6', 'v5'):
    trk = SCR / f'trk_real_{v}.csv'
    rc, o, dt = run(PY + [f'forward/{v}/monthly_check_{v}.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--tracker', trk])
    rr = rows(trk); out_rows[v] = rr
    rec(f'A1-{v}', f'真實資料到 12-04：monthly_check_{v} 測試模式 --month 2026-11 寫入', 'rc0；decision 11-30＋execution 12-01', f"rc{rc}；{[r['row_type'] for r in rr]}；{dt}s",
        not (rc == 0 and [r['row_type'] for r in rr] == ['decision', 'execution']), f"{line(o, 'N2/D13')}｜{line(o, '判斷日')}")
d5, d6 = (out_rows['v5'] or [{}])[0], (out_rows['v6'] or [{}])[0]
rec('A2', 'v5／v6 同一份真實資料的 decision 欄位（KEYS＋數值）', '逐欄相同', 'same' if all(d5.get(k) == d6.get(k) for k in KEYS) else 'diff',
    not all(d5.get(k) == d6.get(k) for k in KEYS), {k: d6.get(k) for k in ('decision_date', 'regime', 'e50_tr_close', 'ma200', 'ret60', 'counted')})
e5, e6 = (out_rows['v5'] + [{}, {}])[1], (out_rows['v6'] + [{}, {}])[1]
ek = ['exec_date', 'exec_date_market', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open']
rec('A3', 'v5／v6 execution 列', '逐欄相同', 'same' if all(e5.get(k) == e6.get(k) for k in ek) else 'diff', not all(e5.get(k) == e6.get(k) for k in ek), {k: e6.get(k) for k in ek})
TRK = SCR / 'trk_real_v6.csv'
rc, o, dt = run(PY + ['forward/v6/monthly_check_v6.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--tracker', TRK])
rec('A4', '同 tracker 重跑（v6）', 'rc0、不重寫', f'rc{rc}；列數 {len(rows(TRK))}', not (rc == 0 and len(rows(TRK)) == 2), line(o, '一致'))
TRK5 = SCR / 'trk_real_v5.csv'
rc, o, dt = run(PY + ['forward/v6/monthly_check_v6.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--tracker', TRK5])
rec('A5', 'v5 寫的 tracker 交給 v6 重跑同月', 'rc0、v5 列一致不重寫', f"rc{rc}；{[(r['row_type'], r['tool_version']) for r in rows(TRK5)]}",
    not (rc == 0 and len(rows(TRK5)) == 2), line(o, '一致'))
s0 = snap()
rc, o, dt = run(PY + ['forward/v6/monthly_check_v6.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--dry'])
s1 = snap()
rec('A6', 'v6 正式模式 --dry（正式 tracker、真實 git／CODE_v6／-I；E5／E6 fsck、E7 config 檢查都會跑）', 'rc0；forward/ 前後完全相同',
    f'rc{rc}；{dt}s；forward/ 不變 {s0 == s1}；forward_tracker.csv 存在 {(FWD / "forward_tracker.csv").exists()}', not (rc == 0 and s0 == s1), f"{line(o, '判斷日')}｜{o.splitlines()[-1][:300] if o else ''}")

# ================================================================ B：合成延伸到 2027-02-01
TS = SCR / 'tsd_sim'
for y in ('2025', '2026'):
    shutil.copytree(F_ROOT / y, TS / y, ignore=shutil.ignore_patterns('*.tsv', 'SHA256SUMS'))
(TS / '2027').mkdir()
x12 = pd.read_parquet(TS / '2026' / '2026-12.parquet')
tmpl = x12[x12['date'].astype(str).str[:10] == '2026-12-04'].copy()
dec_syn = list(pd.bdate_range('2026-12-07', '2026-12-31'))
jan_syn = [d for d in pd.bdate_range('2027-01-04', '2027-02-01')]
EXD, DIV = pd.Timestamp('2027-01-21'), 1.2
rng = np.random.default_rng(57)
c_prev = float(t_real['close'].iloc[-1])
e50_after = ext.copy()
add = []
for d in dec_syn + jan_syn:
    y = tmpl.copy(); y['date'] = d.date()
    base = c_prev - DIV if d == EXD else c_prev
    c = round(base * (1 + rng.normal(0.002, 0.012)), 2); o_ = round(base * (1 + rng.normal(0, 0.004)), 2)
    m = y['code'].astype(str) == '0050'
    y.loc[m, ['open', 'high', 'low', 'close', 'change']] = [o_, max(o_, c), min(o_, c), c, 0.0 if d == EXD else round(c - c_prev, 2)]
    e50_after.loc[d] = float(e50_after.iloc[-1]) * c / base
    c_prev = c
    add.append(y)
dec_rows = pd.concat([x12] + [a for a in add if a['date'].iloc[0].year == 2026], ignore_index=True)
jan_rows = pd.concat([a for a in add if a['date'].iloc[0].year == 2027], ignore_index=True)


def write_tsd(upto):
    u = pd.Timestamp(upto)
    dec_rows[pd.to_datetime(dec_rows['date'].astype(str).str[:10]) <= u].to_parquet(TS / '2026' / '2026-12.parquet', index=False)
    j = jan_rows[pd.to_datetime(jan_rows['date'].astype(str).str[:10]) <= u]
    p = TS / '2027' / '2027-01.parquet'
    if len(j):
        j.to_parquet(p, index=False)
    elif p.exists():
        p.unlink()


real_td = [l.strip() for l in open(RS / 'raw/ext_ownership/trading_days.txt') if l.strip()]
allsyn = [d.strftime('%Y-%m-%d') for d in [pd.Timestamp('2026-12-04')] + dec_syn + jan_syn]


def wcross(upto):
    p = SCR / f'cross_{upto}.txt'
    p.write_text(''.join(f'{d}\n' for d in sorted(set(real_td) | {x for x in allsyn if x <= upto})))
    return p


def e50f(upto):
    return we50(SCR / f'e50_{upto}.csv', e50_after[e50_after.index <= upto])


EV0 = RS / 'raw/e50_tr_official/etf_0050_events.csv'
EV1 = SCR / 'events_2027.csv'


def mc(v, month, upto, cross, tracker, now, ohlc=False, events=None, dry=False):
    write_tsd(upto)
    a = PY + [f'forward/{v}/monthly_check_{v}.py', '--month', month, '--e50', e50f(upto), '--tracker', tracker, '--calendar', TS,
              '--cross-calendar', wcross(cross), '--tsd-daily', TS, '--now-utc', now]
    if ohlc:
        a += ['--ohlc', wohlc(SCR / f'ohlc_{upto}.csv', tsd0050(TS, '2026-10-23'))]
    if events and v == 'v6':
        a += ['--events', events]
    if dry:
        a += ['--dry']
    return run(a)


TA, TB, TC = SCR / 'trk_v5v5v6.csv', SCR / 'trk_v5v6v6.csv', SCR / 'trk_v6only.csv'
# 12-31：v5 寫 decision（TA、TB）；v6 寫 decision（TC）
for trk, v in ((TA, 'v5'), (TB, 'v5'), (TC, 'v6')):
    rc, o, dt = mc(v, '2026-12', '2026-12-31', '2026-12-31', trk, '2026-12-31T13:00:00Z')
    rec(f'B1-{trk.stem}', f'12-31 晚三者齊：{v} 寫 2026-12 decision', 'rc0；decision 12-31 counted True', f"rc{rc}；{[(r['row_type'], r['decision_date'], r['counted']) for r in rows(trk)]}",
        not (rc == 0 and rows(trk) and rows(trk)[0]['decision_date'] == '2026-12-31' and rows(trk)[0]['counted'] == 'True'), line(o, '判斷日'))
a5, c6 = rows(TA)[0], rows(TC)[0]
rec('B2', 'v5／v6 對同一份 12-31 合成資料的 decision', '逐欄相同', 'same' if all(a5[k] == c6[k] for k in KEYS) else 'diff', not all(a5[k] == c6[k] for k in KEYS),
    {k: c6[k] for k in ('regime', 'e50_tr_close', 'ma200', 'ret60')})
# 01-04：TA 由 v5、TB／TC 由 v6 寫 execution
for trk, v in ((TA, 'v5'), (TB, 'v6'), (TC, 'v6')):
    rc, o, dt = mc(v, '2026-12', '2027-01-04', '2027-01-04', trk, '2027-01-04T12:00:00Z', ohlc=True)
    rec(f'B3-{trk.stem}', f'01-04 四者齊：{v} 寫 2026-12 execution（{trk.stem}）', 'rc0；decision 不重寫、execution 01-04',
        f"rc{rc}；{[(r['row_type'], r['tool_version']) for r in rows(trk)]}",
        not (rc == 0 and [r['row_type'] for r in rows(trk)] == ['decision', 'execution'] and rows(trk)[1]['exec_date'] == '2027-01-04'), line(o, '執行日'))
# 2027-01-29：事件檔未更新 → v6 rc2；v5 寬鬆界限 → rc0（對照）
rc, o, dt = mc('v6', '2027-01', '2027-01-29', '2027-01-29', TC, '2027-01-29T13:00:00Z', events=EV0, dry=True)
rec('B4', '2027-01-29：1-21 合成除息（tsd change＝0），事件檔／TWT49U 尚未有該事件 → v6', 'rc2（待事件 commit）', f'rc{rc}', rc != 2, line(o, '除權息'))
# 事件前收＝tsd 1-20 收盤
jt = jan_rows[jan_rows['code'].astype(str) == '0050'].copy(); jt['d'] = pd.to_datetime(jt['date'].astype(str).str[:10])
pc = float(jt[jt['d'] < EXD]['close'].iloc[-1])
EV1.write_bytes(EV0.read_bytes() + f'2027-01-21,息,{pc!r},{pc - DIV!r},{DIV},{pc / (pc - DIV)!r},兩者相同,1\n'.encode())
rc, o, dt = mc('v6', '2027-01', '2027-01-29', '2027-01-29', SCR / 'trk_0129.csv', '2027-01-29T13:00:00Z', events=EV1)
rec('B4b', '2027-01-29 晚（週五）事件檔已更新：v6 不加 --assume-last', 'rc2（凍結規則：見到 2 月日期才確認 1 月最後交易日；v4／v5 相同）', f'rc{rc}', rc != 2, line(o, '資料不足'))
res27 = {}
for trk, v in ((TA, 'v6'), (TB, 'v6'), (TC, 'v6')):
    rc, o, dt = mc(v, '2027-01', '2027-02-01', '2027-02-01', trk, '2027-02-01T12:00:00Z', ohlc=True, events=EV1)
    dd = [r for r in rows(trk) if r['row_type'] == 'decision' and r['decision_date'].startswith('2027-01')]
    res27[trk.stem] = dd[0] if dd else {}
    rec(f'B5-{trk.stem}', f'02-01 晚（tsd／日曆含 02-01；2027-01-29 為週五，凍結規則須見到下月日期才確認月底）事件檔已含 1-21 息 {DIV}：v6 寫 2027-01 decision＋execution（{trk.stem}）', 'rc0；decision 01-29；prev 12-31',
        f"rc{rc}；{(dd[0]['decision_date'], dd[0]['regime'], dd[0]['prev_decision_date'], dd[0]['counted']) if dd else None}",
        not (rc == 0 and dd and dd[0]['decision_date'] == '2027-01-29' and dd[0]['prev_decision_date'] == '2026-12-31'), line(o, 'D1'))
rc, o, dt = mc('v5', '2027-01', '2027-02-01', '2027-02-01', SCR / 'trk_v5_only_jan.csv', '2027-02-01T12:00:00Z')
v5j = [r for r in rows(SCR / 'trk_v5_only_jan.csv') if r['decision_date'].startswith('2027-01')]
same = all(res27['trk_v5v5v6'].get(k) == res27['trk_v6only'].get(k) == res27['trk_v5v6v6'].get(k) for k in KEYS) and v5j and all(v5j[0].get(k) == res27['trk_v6only'].get(k) for k in KEYS if k not in ('prev_regime', 'prev_decision_date'))
rec('B6', '2027-01 decision：三種接續 tracker（v5v5→v6、v5v6→v6、純 v6）與 v5 單獨計算', '逐欄相同', 'same' if same else 'diff', not same,
    {k: res27['trk_v6only'].get(k) for k in ('regime', 'e50_tr_close', 'ma200', 'ret60')})
# 02-01 execution
rc, o, dt = mc('v6', '2027-01', '2027-02-01', '2027-02-01', TC, '2027-02-01T12:00:00Z', ohlc=True, events=EV1)
rec('B7', '02-01：v6 同指令重跑（純 v6 tracker）', 'rc0；不重寫；最後一列 execution 02-01', f"rc{rc}；{[(r['row_type'], r.get('exec_date')) for r in rows(TC)][-2:]}",
    not (rc == 0 and rows(TC)[-1]['row_type'] == 'execution' and rows(TC)[-1]['exec_date'] == '2027-02-01'), line(o, '執行日'))
# B8：除息日含息報酬錯 ×1.002（事件檔正確）→ rc4
e_bad = e50_after.copy(); e_bad.loc[e_bad.index >= EXD] *= 1.002
pbad = we50(SCR / 'e50_bad.csv', e_bad[e_bad.index <= '2027-01-29'])
write_tsd('2027-01-29')
rc, o, dt = run(PY + ['forward/v6/monthly_check_v6.py', '--month', '2027-01', '--e50', pbad, '--tracker', SCR / 'trk_bad.csv', '--calendar', TS,
                      '--cross-calendar', wcross('2027-01-29'), '--tsd-daily', TS, '--now-utc', '2027-01-29T13:00:00Z', '--events', EV1])
rec('B8', '同上但含息檔在除息日少算 0.2%（事件檔正確）', 'rc4', f'rc{rc}', rc != 4, line(o, 'D1'))
with open(OUT / 'e2e_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}；{time.time() - T0:.0f}s')
