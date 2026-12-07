#!/usr/bin/env python3
"""MON-59 任務 3：v6→v7 切換接續演練（測試紀錄全在 scratchpad；不寫 forward/；不用 test_v7 腳本）。
R 部：真實 repo（git HEAD d10d4aa9）的 tsd：v7 建快照（10-23～12-02，面板代號＝MON-54 合成快取 cache_A 的 COLS）、驗收重建；v6 建的快照交給 v7 重做定案核對（v6 登錄→v7 使用）。
A 部：真實資料到 2026-12-04：monthly_check_v6／v7 測試模式 --month 2026-11 逐欄比對；v6 寫的 tracker 交給 v7 重跑；v7 正式模式 --dry（forward/ 前後快照）。
B 部：真實 tsd 2025～2026-12-04 複製＋合成延伸到 2027-03-03（2027-01-21 合成除息 1.2、tsd change＝0；推定春節休市 02-03～02-11；03-01 和平紀念日補假）：
      v5 寫 2026-12 decision／execution → v6 寫 2027-01（02-01 晚）→ v7 接手 2027-02（02-26 週五；03-01 休市；03-02 晚寫 decision＋execution）；
      三種接續 tracker 與純 v7 比對、v6 同資料對照、前版列逐位元組不變、v7 之後 v6 回頭寫入。
C 部：v6 登錄＋驗收（測試模式；tsd＝scratchpad 暫存 git repo：真實 2026-10＋由 cache_A 反推的 11-02～2027-01-12 每日 commit，committer 時間＝次日台北 06:54）
      → v7 閘門（loader_v7.real_gate，picks_snapshot_v7／forward_eval_v7 共用）讀 v6 的登錄與驗收、以 v7 規則重做定案核對；版本順序核對。
python3 -I -B -W ignore mon59_e2e.py [R A B C] → e2e_results.csv（stdout 另存 e2e_stdout.txt）。"""
import csv, glob, gzip, hashlib, importlib.util, io, os, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon59_e2e')
CACHE_A = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon54_e2e/cache_A')
GROUPS = set(sys.argv[1:]) or set('RABC')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
_s6 = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F6 = importlib.util.module_from_spec(_s6); _s6.loader.exec_module(F6)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []; T0 = time.time()
GENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
GENV.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='routine', GIT_AUTHOR_EMAIL='r@x', GIT_COMMITTER_NAME='routine', GIT_COMMITTER_EMAIL='r@x')


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=defect if isinstance(defect, str) else ('Y' if defect else ''),
                    detail=str(detail).replace('\n', ' ｜ ')[:1800]))
    print(f"[{'★' + (defect if isinstance(defect, str) else '缺陷') if defect else '通過'}] {i} {what} → {got}；{str(detail)[:500]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args):
    t = time.time()
    p = subprocess.run([str(x) for x in args], cwd=str(MIX5), capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip(), round(time.time() - t, 1)


def snap():
    return {p.relative_to(FWD).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in FWD.rglob('*') if p.is_file()}


def rows(p):
    return list(csv.DictReader(open(p, encoding='utf-8'))) if Path(p).exists() else []


def line(o, key):
    return next((x for x in o.splitlines() if key in x), (o.splitlines() or [''])[-1])[:400]


with np.load(CACHE_A / 'panel_cs.npz', allow_pickle=False) as z:
    COLS = [str(c) for c in z['COLS']]
KEYS = ['decision_date', 'regime', 'regime_engine_basis', 'M3_ws', 'M3_we', 'M3_cash', 'M4_ws', 'M4_we', 'M4_cash', 'e50_tr_close', 'ma200', 'ret60', 'prev_regime',
        'prev_decision_date', 'counted', 'quarter_end']
FZ = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FZ_RAW = FZ.read_bytes()
fz = pd.read_csv(FZ, parse_dates=['date']).set_index('date')['adj']
off = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
ext = off[off.index > fz.index[-1]]
F_ROOT = RS / 'raw/tsd_extra/daily'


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


# ================================================================ R：真實 repo
if 'R' in GROUPS:
    an = F.GitAnchor(F.FWD)
    tg = F.GitTsd(an, F.TSD_DAILY)
    st = subprocess.run(['/usr/bin/git', '--no-optional-locks', '-C', '/home/user/-', 'status', '--porcelain', '--', 'research/tw_stock_selection/raw/tsd_extra/daily'],
                        capture_output=True, text=True).stdout
    F.set_operator()
    t = time.time()
    try:
        raw, meta = F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp('2026-12-02'), COLS); r1 = 'rc0'
    except (F.NotReady, F.Refused) as e:
        raw, meta, r1 = None, str(e), type(e).__name__
    g = meta['tsd_git'] if isinstance(meta, dict) else {}
    rec('R1', f'真實 repo：v7 tsd 快照 10-23～12-02（面板代號 {len(COLS)}＋0050；tsd 工作目錄乾淨＝{not st.strip()}）', 'rc0、late 0、F5 全部通過', r1,
        not (r1 == 'rc0' and g.get('late_n') == 0), f"{time.time() - t:.1f}s；history_commits_all {g.get('history_commits_all')}；full_history {g.get('full_history')}；"
        f"settled_versions_compared {g.get('settled_versions_compared')}；settled_by {g.get('settled_by')}；release {g.get('release')}" if g else meta)
    try:
        F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp('2026-12-03'), COLS); r2 = 'rc0'
    except F.NotReady:
        r2 = 'rc2'
    except F.Refused:
        r2 = 'rc5'
    rec('R2', '真實 repo：終點 12-03（HEAD tsd 只到 12-04）', 'rc2', r2, r2 != 'rc2')
    if raw is not None:
        p = SCR / 'snap_real_v7.parquet'; p.write_bytes(raw)
        s = F.load_snapshot(p, meta['sha256'], meta)
        try:
            m = F.verify_snapshot_git(tg, s, COLS); r3 = 'rc0'
        except F.Refused as e:
            m, r3 = str(e), 'rc5'
        rec('R3', '真實 repo：v7 驗收／閘門重建核對', 'rc0', r3, r3 != 'rc0', m)
    # v6 建快照 → v7 verify（v6 登錄的組由 v7 使用）
    an6 = F6.GitAnchor(F6.FWD); tg6 = F6.GitTsd(an6, F6.TSD_DAILY)
    raw6, meta6 = F6.make_tsd_snapshot(tg6, F6.FWD_SEG_START, pd.Timestamp('2026-12-02'), COLS)
    p6 = SCR / 'snap_real_v6.parquet'; p6.write_bytes(raw6)
    s6 = F.load_snapshot(p6, meta6['sha256'], meta6)
    tg = F.GitTsd(F.GitAnchor(F.FWD), F.TSD_DAILY)      # 新建錨點（演練期間他組 session 持續 commit，HEAD 會前進）
    try:
        m = F.verify_snapshot_git(tg, s6, COLS); r4 = 'rc0'
    except F.Refused as e:
        m, r4 = str(e), 'rc5'
    rec('R4', '真實 repo：v6 make_tsd_snapshot 建的快照（v6 manifest 格式）交給 v7 verify_snapshot_git（F1 全歷史、F5 重做）', 'rc0；快照位元組 v6＝v7',
        f'{r4}；v6 快照 sha＝v7 快照 sha：{meta6["sha256"] == (meta or {}).get("sha256")}', not (r4 == 'rc0'), m)
    # 全市場代號：全部 twse 代號的定案核對（誤擋）
    allc = sorted(set(F._tsd_df(tg.blob(tg.oid(an.head_commit, '2026/2026-11.parquet')))['code'].astype(str)))
    t = time.time()
    try:
        _, mm = F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp('2026-12-02'), allc); r5 = 'rc0'
        mm = mm['tsd_git']
    except (F.NotReady, F.Refused) as e:
        r5, mm = type(e).__name__, str(e)
    rec('R5', f'真實 repo：全部 {len(allc)} 代號（上市＋上櫃）10-23～12-02 定案核對', 'rc0、late 0', r5, not (r5 == 'rc0' and mm.get('late_n') == 0),
        f"{time.time() - t:.1f}s；history_commits_all {mm.get('history_commits_all') if isinstance(mm, dict) else mm}")

# ================================================================ A：真實資料到 12-04
KEYS_E = ['exec_date', 'exec_date_market', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open']
if 'A' in GROUPS:
    E_REAL = we50(SCR / 'e50_real_1204.csv', ext)
    t_real = tsd0050(F_ROOT)
    O_REAL = wohlc(SCR / 'ohlc_real_1204.csv', t_real[t_real.index >= '2026-10-23'])
    out_rows = {}
    for v in ('v6', 'v7'):
        trk = SCR / f'trk_real_{v}.csv'
        rc, o, dt = run(PY + [f'forward/{v}/monthly_check_{v}.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--tracker', trk])
        rr = rows(trk); out_rows[v] = rr
        rec(f'A1-{v}', f'真實資料到 12-04：monthly_check_{v} 測試模式 --month 2026-11', 'rc0；decision 11-30＋execution 12-01', f"rc{rc}；{[r['row_type'] for r in rr]}；{dt}s",
            not (rc == 0 and [r['row_type'] for r in rr] == ['decision', 'execution']), line(o, '判斷日'))
    d6, d7 = (out_rows['v6'] + [{}, {}]), (out_rows['v7'] + [{}, {}])
    same = all(d6[0].get(k) == d7[0].get(k) for k in KEYS) and all(d6[1].get(k) == d7[1].get(k) for k in KEYS_E)
    rec('A2', 'v6／v7 同一份真實資料的 decision＋execution 列', '逐欄相同', 'same' if same else 'diff', not same,
        {k: d7[0].get(k) for k in ('decision_date', 'regime', 'e50_tr_close', 'ma200', 'ret60', 'counted')})
    T6 = SCR / 'trk_real_v6.csv'; b0 = T6.read_bytes()
    rc, o, dt = run(PY + ['forward/v7/monthly_check_v7.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--tracker', T6])
    rec('A3', 'v6 寫的 tracker 交給 v7 重跑同月', 'rc0、v6 列不重寫（檔案逐位元組不變）', f'rc{rc}；不變 {T6.read_bytes() == b0}', not (rc == 0 and T6.read_bytes() == b0), line(o, '一致'))
    s0 = snap()
    rc, o, dt = run(PY + ['forward/v7/monthly_check_v7.py', '--e50', E_REAL, '--ohlc', O_REAL, '--month', '2026-11', '--dry'])
    s1 = snap()
    rec('A4', 'v7 正式模式 --dry（正式 tracker、真實 git、CODE_v7；fsck／config／F5 都跑）', 'rc0；forward/ 前後相同',
        f'rc{rc}；{dt}s；forward/ 不變 {s0 == s1}；forward_tracker.csv 存在 {(FWD / "forward_tracker.csv").exists()}', not (rc == 0 and s0 == s1),
        f"{line(o, '判斷日')}｜{o.splitlines()[-1][:300] if o else ''}")

# ================================================================ B：合成延伸到 2027-03-03，v5→v6→v7 接續
if 'B' in GROUPS:
    TS = SCR / 'tsd_sim'
    for y in ('2025', '2026'):
        shutil.copytree(F_ROOT / y, TS / y, ignore=shutil.ignore_patterns('*.tsv', 'SHA256SUMS'))
    (TS / '2027').mkdir()
    x12 = pd.read_parquet(TS / '2026' / '2026-12.parquet')
    tmpl = x12[x12['date'].astype(str).str[:10] == '2026-12-04'].copy()
    HOL = {'2027-01-01', '2027-02-03', '2027-02-04', '2027-02-05', '2027-02-08', '2027-02-09', '2027-02-10', '2027-02-11', '2027-03-01'}
    syn = [d for d in pd.bdate_range('2026-12-07', '2027-03-03') if str(d.date()) not in HOL]
    EXD, DIV = pd.Timestamp('2027-01-21'), 1.2
    rng = np.random.default_rng(59)
    t_real = tsd0050(F_ROOT)
    c_prev = float(t_real['close'].iloc[-1])
    e50_after = ext.copy()
    add = []
    for d in syn:
        y = tmpl.copy(); y['date'] = d.date()
        base = c_prev - DIV if d == EXD else c_prev
        c = round(base * (1 + rng.normal(0.001, 0.012)), 2); o_ = round(base * (1 + rng.normal(0, 0.004)), 2)
        m = y['code'].astype(str) == '0050'
        y.loc[m, ['open', 'high', 'low', 'close', 'change']] = [o_, max(o_, c), min(o_, c), c, 0.0 if d == EXD else round(c - c_prev, 2)]
        e50_after.loc[d] = float(e50_after.iloc[-1]) * c / base
        c_prev = c
        add.append(y)
    pc_ex = None
    allrows = pd.concat([x12] + add, ignore_index=True)
    allrows['_d'] = pd.to_datetime(allrows['date'].astype(str).str[:10])
    t50 = allrows[allrows['code'].astype(str) == '0050'].set_index('_d').sort_index()
    pc_ex = float(t50[t50.index < EXD]['close'].iloc[-1])

    def write_tsd(upto):
        u = pd.Timestamp(upto)
        x = allrows[allrows['_d'] <= u]
        for m, g_ in x.groupby(x['_d'].dt.strftime('%Y-%m')):
            if m >= '2026-12':
                (TS / m[:4]).mkdir(exist_ok=True)
                g_.drop(columns='_d').reset_index(drop=True).to_parquet(TS / m[:4] / f'{m}.parquet', index=False)
        for f in TS.glob('2027/*.parquet'):
            if f.stem > u.strftime('%Y-%m'):
                f.unlink()

    real_td = [l.strip() for l in open(RS / 'raw/ext_ownership/trading_days.txt') if l.strip()]
    allsyn = [d.strftime('%Y-%m-%d') for d in [pd.Timestamp('2026-12-04')] + syn]

    def wcross(upto):
        p = SCR / f'cross_{upto}.txt'
        p.write_text(''.join(f'{d}\n' for d in sorted(set(real_td) | {x for x in allsyn if x <= upto})))
        return p

    def e50f(upto):
        return we50(SCR / f'e50_{upto}.csv', e50_after[e50_after.index <= upto])

    TW = SCR / 'twt'
    for m in ('2026-11', '2026-12'):
        (TW / '2026').mkdir(parents=True, exist_ok=True)
        shutil.copy(RS / f'raw/twt49u/twse-exright/2026/{m}.csv.gz', TW / '2026' / f'{m}.csv.gz')

    def twt_write(with_jan_event=True, months=('2027-01', '2027-02', '2027-03')):
        for m in months:
            f = TW / m[:4] / f'{m}.csv.gz'; f.parent.mkdir(parents=True, exist_ok=True)
            lines = ['date,code,prev_close,ref_price,value,type', f'{m}-05,1101,24.05,23.25,0.8,息']
            if m == '2027-01' and with_jan_event:
                lines.append(f'2027-01-21,0050,{pc_ex!r},{round(pc_ex - DIV, 2)!r},{DIV},息')
            f.write_bytes(gzip.compress(('\n'.join(lines) + '\n').encode()))
    twt_write()
    EV0 = RS / 'raw/e50_tr_official/etf_0050_events.csv'
    EV1 = SCR / 'events_2027.csv'
    EV1.write_bytes(EV0.read_bytes() + f'2027-01-21,息,{pc_ex!r},{round(pc_ex - DIV, 2)!r},{DIV},{pc_ex / (pc_ex - DIV)!r},兩者相同,1\n'.encode())

    def mc(v, month, upto, tracker, now, ohlc=False, dry=False, cross=None):
        write_tsd(upto)
        a = PY + [f'forward/{v}/monthly_check_{v}.py', '--month', month, '--e50', e50f(upto), '--tracker', tracker, '--calendar', TS,
                  '--cross-calendar', wcross(cross or upto), '--tsd-daily', TS, '--now-utc', now]
        if ohlc:
            a += ['--ohlc', wohlc(SCR / f'ohlc_{upto}.csv', tsd0050(TS, '2026-10-23'))]
        if v == 'v6':
            a += ['--events', EV1]
        if v == 'v7':
            a += ['--twt-dir', TW]
        if dry:
            a += ['--dry']
        return run(a)

    TA, TB, TC = SCR / 'trk_v5v5v6v7.csv', SCR / 'trk_v5v6v6v7.csv', SCR / 'trk_v7only.csv'
    for trk, v in ((TA, 'v5'), (TB, 'v5'), (TC, 'v7')):
        rc, o, dt = mc(v, '2026-12', '2026-12-31', trk, '2026-12-31T13:00:00Z')
        rec(f'B1-{trk.stem}', f'12-31 晚：{v} 寫 2026-12 decision', 'rc0；12-31 counted True', f"rc{rc}；{[(r['row_type'], r['decision_date'], r['counted']) for r in rows(trk)]}",
            not (rc == 0 and rows(trk) and rows(trk)[0]['decision_date'] == '2026-12-31' and rows(trk)[0]['counted'] == 'True'), line(o, '判斷日'))
    for trk, v in ((TA, 'v5'), (TB, 'v6'), (TC, 'v7')):
        rc, o, dt = mc(v, '2026-12', '2027-01-04', trk, '2027-01-04T12:00:00Z', ohlc=True)
        rec(f'B2-{trk.stem}', f'01-04：{v} 寫 2026-12 execution', 'rc0', f"rc{rc}；{[(r['row_type'], r['tool_version']) for r in rows(trk)]}",
            not (rc == 0 and [r['row_type'] for r in rows(trk)] == ['decision', 'execution']), line(o, '執行日'))
    for trk, v in ((TA, 'v6'), (TB, 'v6'), (TC, 'v7')):
        rc, o, dt = mc(v, '2027-01', '2027-02-01', trk, '2027-02-01T12:00:00Z', ohlc=True)
        dd = [r for r in rows(trk) if r['row_type'] == 'decision' and r['decision_date'].startswith('2027-01')]
        rec(f'B3-{trk.stem}', f'02-01 晚：{v} 寫 2027-01 decision（01-29）＋execution（02-01）；01-21 除息（v6 用事件檔、v7 用 TWT49U）', 'rc0；decision 01-29',
            f"rc{rc}；{(dd[0]['decision_date'], dd[0]['regime'], dd[0]['prev_decision_date']) if dd else None}", not (rc == 0 and dd and dd[0]['decision_date'] == '2027-01-29'),
            line(o, 'D1'))
    pre = {t: t.read_bytes() for t in (TA, TB, TC)}
    # 02-26（週五）晚：未見 3 月日期 → rc2；03-01（和平紀念日補假，無交易）晚 → 仍 rc2；03-02 晚 → 寫入
    rc, o, dt = mc('v7', '2027-02', '2027-02-26', SCR / 'trk_tmp1.csv', '2027-02-26T13:00:00Z', dry=True)
    rec('B4a', '02-26（週五）晚 v7：2 月最後交易日尚未確認', 'rc2', f'rc{rc}', rc != 2, line(o, '資料不足'))
    rc, o, dt = mc('v7', '2027-02', '2027-02-26', SCR / 'trk_tmp1.csv', '2027-03-01T13:00:00Z', dry=True)
    rec('B4b', '03-01（補假休市，tsd／日曆無 03-01）晚 v7', 'rc2', f'rc{rc}', rc != 2, line(o, '資料不足'))
    res = {}
    for trk in (TA, TB, TC):
        rc, o, dt = mc('v7', '2027-02', '2027-03-02', trk, '2027-03-02T12:00:00Z', ohlc=True)
        rr = rows(trk)
        dd = [r for r in rr if r['row_type'] == 'decision' and r['decision_date'].startswith('2027-02')]
        ex = [r for r in rr if r['row_type'] == 'execution' and r.get('exec_date', '').startswith('2027-03')]
        res[trk.stem] = (dd[0] if dd else {}, ex[0] if ex else {})
        keep = trk.read_bytes().startswith(pre[trk])
        rec(f'B5-{trk.stem}', f'03-02 晚：v7 接手寫 2027-02 decision（02-26）＋execution（03-02）於 {trk.stem}', 'rc0；前版列逐位元組不變；prev＝01-29',
            f"rc{rc}；{(dd[0]['decision_date'], dd[0]['regime'], dd[0]['prev_decision_date'], dd[0]['tool_version']) if dd else None}；exec {ex[0]['exec_date'] if ex else None}；前版列不變 {keep}",
            not (rc == 0 and dd and dd[0]['decision_date'] == '2027-02-26' and dd[0]['prev_decision_date'] == '2027-01-29' and ex and keep), line(o, 'D1'))
    T6 = SCR / 'trk_v6_feb.csv'
    # v6 對照：以 B3 之後的 TB 內容（v5／v6 列）交給 v6 寫 2027-02
    T6.write_bytes(pre[TB])
    rc, o, dt = mc('v6', '2027-02', '2027-03-02', T6, '2027-03-02T12:00:00Z', ohlc=True)
    d6 = [r for r in rows(T6) if r['row_type'] == 'decision' and r['decision_date'].startswith('2027-02')]
    e6 = [r for r in rows(T6) if r['row_type'] == 'execution' and r.get('exec_date', '').startswith('2027-03')]
    same = d6 and all(res[t.stem][0].get(k) == d6[0].get(k) for t in (TA, TB, TC) for k in KEYS) and e6 and \
        all(res[t.stem][1].get(k) == e6[0].get(k) for t in (TA, TB, TC) for k in KEYS_E)
    rec('B6', '2027-02 decision＋execution：三種接續（v5v5v6→v7、v5v6v6→v7、純 v7）與 v6 同資料計算', '逐欄相同', f"rc{rc}；{'same' if same else 'diff'}", not same,
        {k: (d6[0] if d6 else {}).get(k) for k in ('decision_date', 'regime', 'e50_tr_close', 'ma200', 'ret60', 'counted')})
    b0 = TA.read_bytes()
    rc, o, dt = mc('v7', '2027-02', '2027-03-02', TA, '2027-03-02T12:00:00Z', ohlc=True)
    rec('B7', 'v7 同指令重跑', 'rc0；檔案不變', f'rc{rc}；不變 {TA.read_bytes() == b0}', not (rc == 0 and TA.read_bytes() == b0), line(o, '一致'))
    rc, o, dt = mc('v6', '2027-02', '2027-03-02', TA, '2027-03-02T12:00:00Z', ohlc=True)
    rec('B8', 'v7 寫入之後，再以 v6 對同一 tracker 重跑 2027-02（退回舊版）', 'rc5（期望：v6 不得在 v7 列之後寫）或 rc0 不寫', f'rc{rc}；檔案不變 {TA.read_bytes() == b0}',
        '觀察' if (rc == 0 and TA.read_bytes() == b0) else ('Y' if TA.read_bytes() != b0 else ''), line(o, 'tool_version') if 'tool_version' in o else line(o, '一致'))
    # TWT49U 未 commit 時 v7 等待；事件檔沒有 2027-01-21 不影響 v7
    twt_write(with_jan_event=False)
    rc, o, dt = mc('v7', '2027-02', '2027-03-02', SCR / 'trk_tmp2.csv', '2027-03-02T12:00:00Z', ohlc=True, dry=True)
    rec('B9', 'TWT49U 2027-01 月檔沒有 0050 01-21 除息（已 commit 而無）→ v7 判斷 2027-02（60 日視窗含 01-21）', 'rc2（tsd 顯示除權息、事件來源無）', f'rc{rc}', rc != 2,
        line(o, '除權息'))
    twt_write()

# ================================================================ C：v6 登錄＋驗收 → v7 閘門
if 'C' in GROUPS:
    TR = SCR / 'tsdrepo'; TD = TR / 'tsd'
    TR.mkdir()
    subprocess.run(['/usr/bin/git', 'init', '-q', '-b', 'main', str(TR)], env=GENV, check=True)
    (TR / 'ERRATA.txt').write_text('ERRATA\n', encoding='utf-8')

    def gc(msg, when, files=('tsd', 'ERRATA.txt')):
        env = dict(GENV, GIT_COMMITTER_DATE=f'{int(when.timestamp())} +0000', GIT_AUTHOR_DATE=f'{int(when.timestamp())} +0000')
        subprocess.run(['/usr/bin/git', '-C', str(TR), 'add', '-A', *[f for f in files if (TR / f).exists()]], env=env, check=True)
        subprocess.run(['/usr/bin/git', '-C', str(TR), 'commit', '-q', '--allow-empty', '-m', msg], env=env, check=True)
    with np.load(CACHE_A / 'panel_cs.npz', allow_pickle=False) as z:
        IDX = pd.DatetimeIndex(z['IDX']); cols = np.asarray(z['COLS']).astype(str)
        sel = IDX >= '2026-11-02'
        P = {k: z[k][sel] for k in ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG', 'MK')}
    pdays = IDX[sel]
    eo = pd.read_csv(CACHE_A / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
    real10 = pd.read_parquet(F_ROOT / '2026' / '2026-10.parquet')
    tcols = list(real10.columns)

    def day_rows(i, d):
        mk = P['MK'][i]
        out = []
        for mval, mname in ((1, 'twse'), (2, 'tpex')):
            j = np.where(mk == mval)[0]
            df = pd.DataFrame(dict(date=[d.date()] * len(j), code=cols[j], market=mname, open=P['O'][i][j], high=P['H'][i][j], low=P['L'][i][j], close=P['C'][i][j],
                                   change=P['CHG'][i][j], volume=P['VOL'][i][j], amount=P['AMT'][i][j]))
            out.append(df)
        prevd = eo.index[eo.index < d][-1]
        cx, cp = float(eo.loc[d, 'close']), float(eo.loc[prevd, 'close'])
        out.append(pd.DataFrame(dict(date=[d.date()], code=['0050'], market=['twse'], open=[float(eo.loc[d, 'open'])], high=[float(eo.loc[d, 'high'])],
                                     low=[float(eo.loc[d, 'low'])], close=[cx], change=[cx - cp], volume=[1e7], amount=[1e9])))
        return pd.concat(out, ignore_index=True)
    extra = [pd.Timestamp('2027-01-11'), pd.Timestamp('2027-01-12')]
    alld = list(pdays) + extra
    rowsby = {}
    for i, d in enumerate(pdays):
        rowsby[d] = day_rows(i, d)
    for d in extra:                                                   # 01-08 之後再 2 個市場日（定案用；0050 收盤沿用）
        x = rowsby[pdays[-1]].copy(); x['date'] = d.date(); x.loc[x['code'] == '0050', 'change'] = 0.0
        rowsby[d] = x
    (TD / '2026').mkdir(parents=True); (TD / '2027').mkdir()
    real10.to_parquet(TD / '2026' / '2026-10.parquet', index=False)
    gc('import tsd (real 2026-10)', pd.Timestamp('2026-11-01 22:54', tz='UTC'))
    for k, d in enumerate(alld):
        m = d.strftime('%Y-%m')
        x = pd.concat([rowsby[q] for q in alld[:k + 1] if q.strftime('%Y-%m') == m], ignore_index=True)
        x.to_parquet(TD / m[:4] / f'{m}.parquet', index=False)
        gc(f'daily {d.date()}', d + pd.Timedelta(hours=22, minutes=54))
    nco = subprocess.run(['/usr/bin/git', '-C', str(TR), 'rev-list', '--count', 'HEAD'], capture_output=True, text=True, env=GENV).stdout.strip()
    # 含息檔：凍結檔逐字＋11-23 起依 tsd 0050 收盤比延伸（repr）
    t50 = pd.concat([F._tsd_df((TD / m).read_bytes()) for m in ('2026/2026-11.parquet', '2026/2026-12.parquet', '2027/2027-01.parquet')])
    t50 = t50[t50['code'].astype(str) == '0050'].set_index('date').sort_index()
    s_after, prev, val = {}, fz.index[-1], float(fz.iloc[-1])
    closes = t50['close']
    for d in closes.index[closes.index > fz.index[-1]]:
        if d > pd.Timestamp('2027-01-08'):
            break
        val = val * float(closes[d]) / float(closes[closes.index < d].iloc[-1]); s_after[d] = val
    E50 = we50(SCR / 'e50_C.csv', pd.Series(s_after))
    REC = SCR / 'rec'; SIM = SCR / 'rec_sim'; REC.mkdir()
    F6.sim_commit(REC, SIM)
    args_t = ['--out-dir', REC, '--anchor-sim', SIM, '--tsd-git-repo', TR, '--tsd-daily', TD]
    rc, o, dt = run(PY + ['forward/v6/register_inputs_v6.py', '--panel-cache', CACHE_A, '--e50', E50, '--note', 'MON-59 drill'] + args_t)
    reg = rows(REC / 'inputs_registry_v6.csv')
    rec('C1', f'v6 登錄（測試模式；tsd 暫存 git repo {nco} 個 commit、面板 cache_A 到 2027-01-08）', 'rc0', f"rc{rc}；registry {[(r['set_id'], r['tool_version']) for r in reg]}；{dt}s",
        not (rc == 0 and reg), line(o, '登錄') if rc == 0 else o[-600:])
    if rc == 0:
        F6.sim_commit(REC, SIM)
        rc, o, dt = run(PY + ['forward/v6/acceptance_check_v6.py', '--panel-cache', CACHE_A, '--e50', E50] + args_t)
        acc = rows(REC / 'acceptance_v6_ledger.csv')
        rec('C2', 'v6 驗收（測試模式）', 'rc0 PASS', f"rc{rc}；{[(a['set_id'], a['status'], a['tool_version']) for a in acc]}；{dt}s",
            not (rc == 0 and acc and acc[0]['status'] == 'PASS'), line(o, 'PASS') if rc == 0 else o[-600:])
        F6.sim_commit(REC, SIM)
        runner = SCR / 'gate_runner.py'
        runner.write_text(f'''
import sys, importlib.util, pandas as pd
sys.pycache_prefix = '/nonexistent/x'
p = '{FWD}/v7/fwdv7lib.py'
s = importlib.util.spec_from_file_location('fwdv7lib', p); F = importlib.util.module_from_spec(s); sys.modules['fwdv7lib'] = F; s.loader.exec_module(F)
LD = F.load_module('loader_v7')
an = F.make_anchor('{REC}', '{SIM}', False)
ref = F.load_hist_ref()
F.set_operator()
mode = sys.argv[1]
try:
    if mode == 'gate':
        r, a, J, seg = LD.real_gate('{REC}', an, pd.Timestamp('2026-12-31'), ref, tsd_root='{TD}', tsd_git_repo='{TR}', twt_dir=None)
        print('GATE OK set', r['set_id'], r['tool_version'], a['tool_version'], a['status'], 'git_check', str(seg.get('git_check'))[:200], 'a6', seg['a6'][:120])
    elif mode == 'order':
        rows_ = [dict(tool_version='register_inputs_v7'), dict(tool_version='register_inputs_v6')]
        LD._version_order(rows_, 'tool_version', 'register_inputs_v6', 'register_inputs_v7', 'inputs_registry_v6.csv'); print('ORDER OK (未拒)')
except (F.Refused, F.NotReady, F.DataError) as e:
    print('REFUSED', type(e).__name__, str(e)[:800]); sys.exit(5)
''', encoding='utf-8')
        rc, o, dt = run(PY + [runner, 'gate'])
        rec('C3', 'v7 閘門（loader_v7.real_gate；picks／forward_eval 共用）讀 v6 的登錄＋驗收（2026-12-31），v7 規則重做定案核對（F1 全歷史、F5）', 'rc0；選 #1（register_inputs_v6、acceptance_check_v6）',
            f'rc{rc}；{dt}s', rc != 0, o[-700:])
        rc, o, dt = run(PY + [runner, 'order'])
        rec('C4', '版本順序：registry 中 v6 列出現在 v7 列之後（v7 生效後又用 v6 登錄）', 'rc5', f'rc{rc}', rc != 5, o[-300:])

with open(OUT / f'e2e_results{"_" + "".join(sorted(GROUPS)) if GROUPS != set("RABC") else ""}.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：defect 標記 {sum(1 for r in RES if r["defect"])}／{len(RES)}；{time.time() - T0:.0f}s')
