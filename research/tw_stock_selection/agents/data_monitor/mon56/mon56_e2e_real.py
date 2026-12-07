#!/usr/bin/env python3
"""MON-56 任務 4：monthly_check_v5 端到端 dry 演練。
A 部：真實資料到 2026-12-04（真實 tsd、真實主／交叉日曆、HEAD 凍結參考；延伸含息檔＝凍結 e50_spliced.csv 逐字＋官方 0050 含息序列 11-23 起；OHLC＝tsd 0050）。
      測試 tracker 在 scratchpad；另跑一次正式模式 --dry（不寫任何檔；前後 forward/ 快照比對）。
B 部：12-31 實況模擬＝真實 tsd 2025～2026-12-04 複製到 scratchpad，再以合成列延伸到 2026-12-31 與 2027-01-04（每日沿用 12-04 全市場列、0050 隨機漫步，change＝close−前收），
      交叉日曆＝真實 trading_days.txt＋合成日；檢查 12-31 晚的時序（rc2→rc0）、01-04 執行列、v4 寫入的 12-31 列由 v5 接手、D12。
python3 -I -B -W ignore mon56_e2e_real.py → e2e_real_results.csv（stdout 另存 e2e_real_stdout.txt）。"""
import sys, csv, os, shutil, glob, hashlib, subprocess, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon56/e2e')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
T0 = time.time()


def rec(i, what, expect, got, defect, detail):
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


# ================================================================ A：真實資料到 12-04
E_REAL = we50(SCR / 'e50_real_1204.csv', ext)
t_real = tsd0050(F_ROOT := RS / 'raw/tsd_extra/daily')
O_REAL = wohlc(SCR / 'ohlc_real_1204.csv', t_real[t_real.index >= '2026-10-23'])
TRK = SCR / 'trk_real.csv'
base = PY + ['forward/v5/monthly_check_v5.py', '--e50', E_REAL, '--ohlc', O_REAL]
rc, o, dt = run(base + ['--month', '2026-11', '--tracker', TRK, '--dry'])
rec('A1', '真實資料（到 12-04）測試模式 --month 2026-11 --dry', 'rc0；decision 11-30；D1／D11／D13 訊息通過', f'rc{rc}；{dt}s；tracker 存在 {TRK.exists()}',
    not (rc == 0 and not TRK.exists()), f"{line(o, 'N2/D13')}｜{line(o, '判斷日')}｜{line(o, '執行日')}")
rc, o, dt = run(base + ['--month', '2026-11', '--tracker', TRK])
rr = rows(TRK)
rec('A2', '同上正式寫入測試 tracker', 'rc0；decision＋execution（12-01）', f"rc{rc}；列 {[r['row_type'] for r in rr]}；{dt}s",
    not (rc == 0 and [r['row_type'] for r in rr] == ['decision', 'execution']),
    f"decision {rr[0]['decision_date'] if rr else ''} {rr[0]['regime'] if rr else ''} counted {rr[0]['counted'] if rr else ''}｜exec {rr[1]['exec_date'] if len(rr) > 1 else ''}"
    f"｜e50_tr_close {rr[0]['e50_tr_close'] if rr else ''} ma200 {rr[0]['ma200'] if rr else ''} ret60 {rr[0]['ret60'] if rr else ''}")
rc, o, dt = run(base + ['--month', '2026-11', '--tracker', TRK])
rec('A3', '同 tracker 重跑', 'rc0、不重寫', f"rc{rc}；列數 {len(rows(TRK))}", not (rc == 0 and len(rows(TRK)) == 2), line(o, '一致'))
rc, o, dt = run(base + ['--month', '2026-12', '--tracker', SCR / 'trk_real_dec.csv'])
rec('A4', '真實資料 --month 2026-12（12 月未結束）', 'rc2、不寫', f'rc{rc}', not (rc == 2 and not (SCR / 'trk_real_dec.csv').exists()), line(o, '資料不足'))
s0 = snap()
rc, o, dt = run(PY + ['forward/v5/monthly_check_v5.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--dry'])
s1 = snap()
rec('A5', '正式模式 --dry（正式 tracker、真實 git／CODE_v5／-I；--dry 不寫）', 'rc0；forward/ 前後完全相同', f'rc{rc}；{dt}s；forward/ 不變 {s0 == s1}',
    not (rc == 0 and s0 == s1), f"{line(o, 'N2/D13')}｜{line(o, '判斷日')}｜{o.splitlines()[-1][:200] if o else ''}")
# A6：正式模式（不加 --dry）理論上要寫，故不跑；改以「正式 tracker 不存在」確認 --dry 不建檔
rec('A6', '正式模式 --dry 後 forward/forward_tracker.csv 未被建立', '不存在', str((FWD / 'forward_tracker.csv').exists()), (FWD / 'forward_tracker.csv').exists(), '')

# ================================================================ B：12-31 實況模擬（真實 tsd＋合成延伸）
TS = SCR / 'tsd_sim'
for y in ('2025', '2026'):
    shutil.copytree(F_ROOT / y, TS / y, ignore=shutil.ignore_patterns('*.tsv', 'SHA256SUMS'))
(TS / '2027').mkdir()
x12 = pd.read_parquet(TS / '2026' / '2026-12.parquet')
tmpl = x12[x12['date'].astype(str).str[:10] == '2026-12-04'].copy()
syn = list(pd.bdate_range('2026-12-07', '2026-12-31'))
rng = np.random.default_rng(56)
c_prev = float(t_real['close'].iloc[-1])
e50_after = ext.copy()
addrows, cl = [], {}
for d in syn + [pd.Timestamp('2027-01-04')]:
    y = tmpl.copy(); y['date'] = d.date()
    c = round(c_prev * (1 + rng.normal(0.002, 0.012)), 2); o_ = round(c_prev * (1 + rng.normal(0, 0.004)), 2)
    m = y['code'].astype(str) == '0050'
    y.loc[m, ['open', 'high', 'low', 'close', 'change']] = [o_, max(o_, c), min(o_, c), c, round(c - c_prev, 2)]
    cl[d] = c
    e50_after.loc[d] = float(e50_after.iloc[-1]) * c / c_prev
    c_prev = c
    addrows.append(y)
dec_rows = pd.concat([x12] + [a for a in addrows if a['date'].iloc[0].year == 2026], ignore_index=True)
jan_rows = pd.concat([a for a in addrows if a['date'].iloc[0].year == 2027], ignore_index=True)
for c in ('volume',):
    dec_rows[c] = pd.to_numeric(dec_rows[c], errors='coerce'); jan_rows[c] = pd.to_numeric(jan_rows[c], errors='coerce')


def write_tsd(upto):
    """tsd_sim 的 2026-12／2027-01 檔只保留到 upto（模擬 tsd 每晚原地更新）。"""
    u = pd.Timestamp(upto)
    dec_rows[pd.to_datetime(dec_rows['date'].astype(str).str[:10]) <= u].to_parquet(TS / '2026' / '2026-12.parquet', index=False)
    j = jan_rows[pd.to_datetime(jan_rows['date'].astype(str).str[:10]) <= u]
    p = TS / '2027' / '2027-01.parquet'
    if len(j):
        j.to_parquet(p, index=False)
    elif p.exists():
        p.unlink()


real_td = [l.strip() for l in open(RS / 'raw/ext_ownership/trading_days.txt') if l.strip()]
allsyn = ['2026-12-04'] + [d.strftime('%Y-%m-%d') for d in syn] + ['2027-01-04']


def wcross(name, upto):
    p = SCR / name
    p.write_text(''.join(f'{d}\n' for d in sorted(set(real_td) | {x for x in allsyn if x <= upto})))
    return p


E1231 = we50(SCR / 'e50_1231.csv', e50_after[e50_after.index <= '2026-12-31'])
E0104 = we50(SCR / 'e50_0104.csv', e50_after)
TRKB = SCR / 'trk_1231.csv'


def mc(e50p, tsd_upto, cross_upto, tracker, month='2026-12', ohlc=None, now='2026-12-31T13:00:00Z', dry=False):
    write_tsd(tsd_upto)
    a = PY + ['forward/v5/monthly_check_v5.py', '--month', month, '--e50', e50p, '--tracker', tracker, '--calendar', TS,
              '--cross-calendar', wcross(f'cross_{cross_upto}.txt', cross_upto), '--tsd-daily', TS, '--now-utc', now]
    if ohlc:
        a += ['--ohlc', ohlc]
    if dry:
        a += ['--dry']
    return run(a)


rc, o, dt = mc(E1231, '2026-12-30', '2026-12-30', SCR / 'trk_b1.csv', now='2026-12-31T08:00:00Z')
rec('B1', '12-31 16:00：含息檔已到 12-31，tsd 與 trading_days 仍到 12-30', 'rc2、不寫', f'rc{rc}', not (rc == 2 and not (SCR / 'trk_b1.csv').exists()), line(o, '資料不足'))
rc, o, dt = mc(E1231, '2026-12-31', '2026-12-30', SCR / 'trk_b2.csv', now='2026-12-31T11:00:00Z')
rec('B2', '12-31 19:00：tsd 到 12-31，trading_days 未更新（目前實況：trading_days.txt 比 tsd 落後 1 個交易日）', 'rc2、不寫', f'rc{rc}',
    not (rc == 2 and not (SCR / 'trk_b2.csv').exists()), line(o, '資料不足'))
rc0, o0, _ = mc(E1231, '2026-12-31', '2026-12-31', TRKB, now='2026-12-31T13:00:00Z', dry=True)
rc, o, dt = mc(E1231, '2026-12-31', '2026-12-31', TRKB, now='2026-12-31T13:05:00Z')
rr = rows(TRKB); d0 = rr[0] if rr else {}
rec('B3', '12-31 21:00：三者齊（含息檔、tsd、trading_days 都到 12-31）→ --dry 再寫入', 'rc0／rc0；decision 12-31、calendar_last_calendar_day、counted True',
    f"dry rc{rc0}；寫 rc{rc}；{d0.get('decision_date')} {d0.get('regime')} {d0.get('confirm')} counted {d0.get('counted')}；{dt}s",
    not (rc0 == 0 and rc == 0 and d0.get('decision_date') == '2026-12-31' and d0.get('counted') == 'True'),
    f"{line(o, 'N2/D13')}｜{line(o, '判斷日')}")
write_tsd('2027-01-04'); O0104 = wohlc(SCR / 'ohlc_0104.csv', tsd0050(TS, '2026-10-23'))
rc, o, dt = mc(E0104, '2027-01-04', '2027-01-03', TRKB, ohlc=O0104, now='2027-01-04T10:00:00Z')
rec('B4', '01-04 晚：含息檔、OHLC、tsd 到 01-04，trading_days 尚未含 01-04', 'rc2（D12）、不寫 execution', f"rc{rc}；列 {[r['row_type'] for r in rows(TRKB)]}",
    not (rc == 2 and [r['row_type'] for r in rows(TRKB)] == ['decision']), line(o, 'D12'))
rc, o, dt = mc(E0104, '2027-01-04', '2027-01-04', TRKB, ohlc=SCR / 'ohlc_0104.csv', now='2027-01-04T12:00:00Z')
rr = rows(TRKB)
rec('B5', '01-04 晚：四者齊 → --ohlc 重跑', 'rc0；decision 一致不重寫；execution 01-04', f"rc{rc}；列 {[r['row_type'] for r in rr]}",
    not (rc == 0 and [r['row_type'] for r in rr] == ['decision', 'execution'] and rr[1]['exec_date'] == '2027-01-04'),
    f"{line(o, '執行日')}｜{line(o, 'D11')}")
# B6：12-31 以 v4 寫入（v5 未生效時的正式程序），01-04 改用 v5 接手
TRK4 = SCR / 'trk_v4.csv'
write_tsd('2026-12-31')
rc4, o4, _ = run(PY + ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E1231, '--tracker', TRK4, '--calendar', TS,
                       '--cross-calendar', wcross('cross_2026-12-31.txt', '2026-12-31'), '--tsd-daily', TS, '--now-utc', '2026-12-31T13:00:00Z'])
rc, o, dt = mc(E0104, '2027-01-04', '2027-01-04', TRK4, ohlc=SCR / 'ohlc_0104.csv', now='2027-01-04T12:00:00Z')
rr = rows(TRK4)
rec('B6', '12-31 由 monthly_check_v4 寫 decision；01-04 由 v5 接手寫 execution', 'v4 rc0；v5 rc0、v4 列一致不重寫、execution 由 v5 寫',
    f"v4 rc{rc4}；v5 rc{rc}；列 {[(r['row_type'], r['tool_version']) for r in rr]}",
    not (rc4 == 0 and rc == 0 and [r['row_type'] for r in rr] == ['decision', 'execution']), f"{line(o4, '判斷日')}｜{line(o, '一致')}")
# B7：v4 與 v5 對同一份 12-31 資料的判斷是否完全相同（KEYS）
d4 = rows(TRK4)[0]; d5 = rows(TRKB)[0]
keys = ['decision_date', 'regime', 'M3_ws', 'M3_we', 'M4_ws', 'M4_we', 'e50_tr_close', 'ma200', 'ret60', 'prev_regime', 'counted']
rec('B7', 'v4 與 v5 對同一份 12-31 資料的 decision 欄位', '完全相同', 'same' if all(d4[k] == d5[k] for k in keys) else 'diff',
    not all(d4[k] == d5[k] for k in keys), {k: (d4[k], d5[k]) for k in keys})
# B8：01-04 tsd 先被上游事後修正 12-31 收盤（+0.05）→ 含息檔（依舊收盤）D1 不符 → rc4 而非 rc3
dec_bak = dec_rows.copy()
m = (dec_rows['code'].astype(str) == '0050') & (dec_rows['date'].astype(str).str[:10] == '2026-12-31')
dec_rows.loc[m, 'close'] = dec_rows.loc[m, 'close'] + 0.05; dec_rows.loc[m, 'change'] = dec_rows.loc[m, 'change'] + 0.05
jan_bak = jan_rows.copy(); mj = jan_rows['code'].astype(str) == '0050'; jan_rows.loc[mj, 'change'] = jan_rows.loc[mj, 'change'] - 0.05
TRK8 = SCR / 'trk_b8.csv'; shutil.copy2(TRKB, TRK8)
rc, o, dt = mc(E0104, '2027-01-04', '2027-01-04', TRK8, ohlc=SCR / 'ohlc_0104.csv', now='2027-01-04T12:00:00Z')
rec('B8', '12-31 decision 已寫；01-04 前 tsd 上游事後修正 0050 12-31 收盤 +0.05（_revisions.tsv 已有前例），資料組含息檔未跟著改', 'rc4（D1，退回資料組）；不得寫 execution',
    f"rc{rc}；列 {[r['row_type'] for r in rows(TRK8)]}", not (rc == 4 and [r['row_type'] for r in rows(TRK8)] == ['decision', 'execution']), line(o, 'D1'))
dec_rows = dec_bak; jan_rows = jan_bak
with open(OUT / 'e2e_real_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}；{time.time() - T0:.0f}s')
