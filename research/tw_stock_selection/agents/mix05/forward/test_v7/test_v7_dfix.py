#!/usr/bin/env python3
"""FWD-05：MON-55 D1～D16、R13 的逐項「修正證明」（自 test_v6 移植到 v7；FWD-06 預期改變：D5f／D5g 改用 v7 F2 放行（--explain 取完整摘要、FWD7 章節、--accept）；
D1c5 事件表以 EventTable.derive 保留 TWT49U 月份資訊；D14c CODE_v7 19 列（加 CODE_v6.sha256）；D15 的 settled_history 改名 settled_check）。
本檔直接證明（函式層以 importlib 依明確路徑載入 forward/v7/fwdv7lib.py；子程序呼叫 v7 程式；真實資料只讀）：
  D1  （v7：E2／E3）真實凍結含息檔 2025-01～2026-11-20 對真實 tsd 0050＋git HEAD 事件檔：非除權息日日報酬＝收盤比（相對容差 1e-6），除權息日依事件檔股利精確核對 → 通過；
      1e-8 擾動 → 通過（E3 預期改變）、2e-6 → rc4；除息日 ×1.2、×1.05、×1.002、漏算股利 → DataError；事件檔缺該日 → NotReady；含息檔有 tsd 尚無的日期 → NotReady；子程序 rc4。
  D2  segment_compare：凍結快取 10-23～10-30 對真實 tsd，C／O／CHG／H／L／VOL／AMT／MK 全部相同；改一檔 AMT／MK → 不符。
  D5  （v7：E1）SimTsd 模擬 tsd 提交歷史：make_tsd_snapshot（git HEAD）→ load_snapshot → verify_snapshot_git；工作目錄修正 → 差異 0、建快照 rc5；
      commit 後 committed_revisions 1 筆、record_revisions 去重；定案後修正 → Refused，ERRATA 記號放行；未定案 → NotReady；tsd 未涵蓋 → NotReady。
  D7  traded_mask：close NaN／volume 0 的列不算成交。
  D13 e50_ref_check：凍結檔＋追加列 → 通過；CRLF 重寫、少最後換行後接列 → DataError。
  D14 import_guard 在真實登錄目錄通過（forward/ 頂層 v1～v4 程式不遮蔽任何模組，不擋）；shadow_names 含 numpy／pandas／登錄模組。
  D15 （v7：E1）建立快照期間工作目錄 tsd 被改 → 快照仍＝git blob（逐位元組相同），下一次登錄 rc5；測試模式驗收執行中現行 tsd 被改 → rc5、訊息含「待 tsd 更新完成」。
  D16 載入期間含息檔／panel_cs.npz 在讀取後被換 → manifest 記的是實際解析的位元組 sha；同檔兩次讀到不同內容 → 拒；
      主程式 sha 以啟動時讀到的位元組為準（script_sha 不符 → 拒）；模組以核過 sha 的同一份位元組執行（不符 → 拒）。
  D11 ohlc_check：17 位有效數字的 OHLC 檔＝tsd → 通過（正確捨入解析）；差 1 ulp → DataError。
  R13 真實 repo（淺層 clone、含錨點）GitAnchor 可用；不含錨點的淺層 clone 見 mon55_git_env_v7 G11。
其餘項目引用其他測試檔結果列（mon55_data_e2e_v7：D1 P01～P03／U02、D2 A01／A02、D3 A05、D4 A08、D5 A04／A09、D6 H02、D7 H04、D11 P06、D12 E06、D13 P04／P05、D14 U04、D9 U03；
mon55_git_env_v7：D8 G02／G08／G10／G13、D9 G03／G12、D10 G01／G09、R13 G04／G11），彙總到 test_v7_dfix_results.csv。
python3 -I -B -W ignore test_v7_dfix.py > test_v7_dfix_stdout.txt"""
import os, sys, csv, json, shutil, hashlib, subprocess
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd06_dfix_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T5 = FWD / 'test_v7'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd06_dfix')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
CACHE0 = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
TSD = RS / 'raw/tsd_extra/daily'
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
LD = F.load_module('loader_v7')
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FWD0 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}


def rec(n, tid, what, expect, ok, detail, src='本檔'):
    RES.append(dict(item=n, id=tid, source=src, test=what, expect=expect, passed=bool(ok), detail=str(detail).replace('\n', ' ｜ ')[:700]))
    print(f"[{'PASS' if ok else '★FAIL'}] {n} {tid} {what} → {str(detail)[:300]}", flush=True)


def run(args, env=None):
    p = subprocess.run([str(a) for a in args], cwd=MIX5, capture_output=True, text=True, timeout=3600, env=env)
    return p.returncode, (p.stdout + p.stderr).strip()


def last(o):
    ls = [x for x in o.splitlines() if x.strip()]
    return ls[-1] if ls else ''


def catch(fn):
    try:
        return 'OK', fn()
    except F.NotReady as e:
        return 'NOTREADY', str(e)
    except F.DataError as e:
        return 'DATAERROR', str(e)
    except F.Refused as e:
        return 'REFUSED', str(e)


FZ_RAW = E50.read_bytes()
FZ = F.read_strict(E50, ['adj'], data=FZ_RAW)
SRC = F.live_tsd()

# ================================================================ D1（v7：E2 事件檔精確核對＋E3 相對容差 1e-6）
REF_LAST = pd.Timestamp('2024-12-31')
AN = F.GitAnchor(F.FWD)
EVS, EVMSG = F.load_e50_events(AN, start=REF_LAST + pd.Timedelta(days=1), end=FZ.index[-1])
e_hist = FZ.copy()
st, msg = catch(lambda: F.e50_fwd_check(e_hist, REF_LAST, SRC, EVS))
exd = sorted(str(d.date()) for d in EVS)
rec('D1', 'D1a', f'真實凍結含息檔 2025-01-02～2026-11-20 對真實 tsd 0050（以 2024-12-31 為假想的凍結檔最後一日）；事件檔（git HEAD）{len(EVS)} 筆 {exd}',
    '通過；除權息日依事件檔精確核對（E2）', st == 'OK' and len(EVS) >= 4 and '精確核對' in msg, f'{st}；{msg[:300]}')
rows_25 = FZ.index[(FZ.index > REF_LAST)]
nonex = [d for d in rows_25 if str(d.date()) not in exd and d != rows_25[0]]
d_b = nonex[40]
e_b = FZ.copy(); e_b.loc[e_b.index >= d_b, 'adj'] *= (1 + 1e-8)
st, msg = catch(lambda: F.e50_fwd_check(e_b, REF_LAST, SRC, EVS))
rec('D1', 'D1b', f'非除權息日 {d_b.date()} 起含息值 ×(1＋1e-8)（只有該日報酬偏 1e-8）', 'v7（E3）：通過（相對容差 1e-6，低於交付 7 位小數的捨入量級；v5 為 rc4）',
    st == 'OK', msg[:300])
e_b2 = FZ.copy(); e_b2.loc[e_b2.index >= d_b, 'adj'] *= (1 + 2e-6)
st, msg = catch(lambda: F.e50_fwd_check(e_b2, REF_LAST, SRC, EVS))
rec('D1', 'D1b2', f'非除權息日 {d_b.date()} 起含息值 ×(1＋2e-6)', 'DataError（rc4；超過相對容差 1e-6）', st == 'DATAERROR' and str(d_b.date()) in msg, msg[:300])
dvs = [d for d in EVS if EVS[d]['kind'] == '息']
d_c = dvs[0]
e_c = FZ.copy(); e_c.loc[e_c.index >= d_c, 'adj'] *= 1.2
st, msg = catch(lambda: F.e50_fwd_check(e_c, REF_LAST, SRC, EVS))
rec('D1', 'D1c', f'除息日 {d_c.date()} 起含息值 ×1.2（日報酬偏 20%）', 'DataError', st == 'DATAERROR' and str(d_c.date()) in msg, msg[:300])
for k_, f_ in (('D1c2', 1.05), ('D1c3', 1.002)):
    e_c2 = FZ.copy(); e_c2.loc[e_c2.index >= d_c, 'adj'] *= f_
    st, msg = catch(lambda: F.e50_fwd_check(e_c2, REF_LAST, SRC, EVS))
    rec('D1', k_, f'除息日 {d_c.date()} 起含息值 ×{f_}（v5 寬鬆界限 10% 會放行；MON-56 S08b）', 'DataError（E2：事件檔股利精確核對）', st == 'DATAERROR' and str(d_c.date()) in msg, msg[:300])
_t = F._e50_tsd(SRC, d_c - pd.Timedelta(days=10), d_c)
_pp = _t.index[_t.index < d_c][-1]
e_c4 = FZ.copy()
_ratio_nodiv = float(_t.loc[d_c, 'close']) / float(_t.loc[_pp, 'close'])
_fac = _ratio_nodiv / (float(FZ.loc[d_c, 'adj']) / float(FZ.loc[_pp, 'adj']))
e_c4.loc[e_c4.index >= d_c, 'adj'] *= _fac
st, msg = catch(lambda: F.e50_fwd_check(e_c4, REF_LAST, SRC, EVS))
rec('D1', 'D1c4', f'除息日 {d_c.date()} 漏算整筆股利（含息日報酬＝價格報酬 {_ratio_nodiv:.6f}；MON-56 S09）', 'DataError（E2）', st == 'DATAERROR' and str(d_c.date()) in msg, msg[:300])
EV_MISS = EVS.derive({d: v for d, v in EVS.items() if d != d_c})
st, msg = catch(lambda: F.e50_fwd_check(e_hist, REF_LAST, SRC, EV_MISS))
rec('D1', 'D1c5', f'事件檔缺 {d_c.date()} 那一筆（tsd 顯示當日除權息）', 'NotReady（rc2，待事件檔更新並 commit）', st == 'NOTREADY' and str(d_c.date()) in msg, msg[:300])
st, msg = catch(lambda: F.e50_fwd_check(e_hist, REF_LAST, SRC, None))
rec('D1', 'D1c6', '呼叫端未提供事件（程式錯誤）', 'Refused', st == 'REFUSED', msg[:200])
t0050 = F.tsd_rows(pd.Timestamp('2026-11-20'), pd.Timestamp('2026-12-31'), TSD, codes=['0050'])[0]
t0050 = t0050[t0050['market'] == 'twse'].drop_duplicates('date').set_index('date').sort_index()
post = t0050.index[t0050.index > FZ.index[-1]]
ext_vals = {d: float(FZ['adj'].iloc[-1]) * float(t0050.loc[d, 'close']) / float(t0050.loc[FZ.index[-1], 'close']) for d in post}
EXT = SCR / 'e50_ext_real.csv'
EXT.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in ext_vals.items()).encode())
e_ext = F.read_strict(EXT, ['adj'])
EV2, _ = F.load_e50_events(AN, start=FZ.index[-1] + pd.Timedelta(days=1), end=post[-1])
st, msg = catch(lambda: F.e50_fwd_check(e_ext, FZ.index[-1], SRC, EV2))
rec('D1', 'D1d', f'延伸含息檔＝凍結檔逐字＋tsd 0050 收盤比延伸 {post[0].date()}～{post[-1].date()}（{len(post)} 列；事件 {len(EV2)} 筆）', '通過', st == 'OK', msg[:200])
bad = dict(ext_vals); kb = list(bad)[len(bad) // 2]
for d in list(bad)[len(bad) // 2:]:
    bad[d] *= 0.999
EXTB = SCR / 'e50_ext_bad.csv'
EXTB.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in bad.items()).encode())
rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', EXTB, '--tracker', SCR / 'trk_d1.csv', '--dry'])
rec('D1', 'D1e', f'monthly_check_v7（真實日曆／tsd、HEAD 凍結參考與事件檔）：延伸列 {kb.date()} 起 ×0.999', 'rc4（D1）、不寫', rc == 4 and 'D1' in o and not (SCR / 'trk_d1.csv').exists(), last(o)[:250])
EXTF = SCR / 'e50_ext_future.csv'
fut = pd.bdate_range(post[-1] + pd.Timedelta(days=1), periods=2)
EXTF.write_bytes(EXT.read_bytes() + ''.join(f'{d.date()},{list(ext_vals.values())[-1]!r}\n' for d in fut).encode())
st, msg = catch(lambda: F.e50_fwd_check(F.read_strict(EXTF, ['adj']), FZ.index[-1], SRC, EV2))
rec('D1', 'D1f', f'含息檔有 tsd 尚無的日期 {[str(d.date()) for d in fut]}', 'NotReady（rc2，等 tsd）', st == 'NOTREADY', msg[:200])

# ================================================================ D2
seg = F.segment_compare(CACHE0, pd.Timestamp('2026-10-30'), SRC)
rec('D2', 'D2a', '凍結快取 10-23～10-30 對真實 tsd（C、O、CHG、H、L、VOL、AMT、MK）', '全部相同', seg['ok'] and seg['fields'] == ['C', 'O', 'CHG', 'H', 'L', 'VOL', 'AMT', 'MK'],
    f"{seg['n_days']} 日 {seg['n_cmp']} 值；不符 {seg['n_mismatch']}；欄 {seg['fields']}")
raw = CACHE0.joinpath('panel_cs.npz').read_bytes()
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    P = {k: z[k].copy() for k in z.files}
IDX = pd.DatetimeIndex(P['IDX']); ti = IDX.get_loc(pd.Timestamp('2026-10-28')); j = int(np.where(np.isfinite(P['AMT'][ti]))[0][3])
for fld, mod in (('AMT', lambda a: a.__setitem__((ti, j), 1.0)), ('MK', lambda a: a.__setitem__((ti, j), 2 if a[ti, j] == 1 else 1))):
    Q = dict(P); Q[fld] = P[fld].copy(); mod(Q[fld])           # 只複製被改的陣列（記憶體）
    d = SCR / f'pc_{fld}'; d.mkdir()
    np.savez(d / 'panel_cs.npz', **Q)
    sg = F.segment_compare(d, pd.Timestamp('2026-10-30'), SRC)
    rec('D2', f'D2b-{fld}', f'面板 10-28 一檔（{P["COLS"][j]}）的 {fld} 被改', 'A5 不符 1 筆', (not sg['ok']) and sg['n_mismatch'] == 1 and sg['mismatch'][0]['kind'] == fld,
        f"不符 {sg['n_mismatch']}：{sg['mismatch'][:1]}")
    shutil.rmtree(d)
del P, Q

# ================================================================ D5（v7：E1 快照＝git HEAD 已 commit 的 tsd；以模擬 tsd 提交歷史 SimTsd 測函式層，暫存真 git repo 見 test_v7_efix）
TC = SCR / 'tsd_copy'
for ym in ('2026-10', '2026-11'):
    (TC / '2026').mkdir(parents=True, exist_ok=True); shutil.copy2(TSD / '2026' / f'{ym}.parquet', TC / '2026' / f'{ym}.parquet')
HIST = SCR / 'tsd_hist'
F.sim_tsd_commit(TC, HIST)
codes = ['2330', '2317', '1101']
tg = F.SimTsd(HIST, worktree=TC)
snap_raw, meta = F.make_tsd_snapshot(tg, '2026-10-23', '2026-11-20', codes)
sf = SCR / 'tsd_snapshot_v6_1.parquet'; F.write_bytes_new(sf, snap_raw)
snap = F.load_snapshot(sf, meta['sha256'], meta)
src_s = F.TsdSource(snapshot=snap)
vg = catch(lambda: F.verify_snapshot_git(tg, snap, codes))
revs0, m0 = F.committed_revisions(tg, snap, codes)
x = pd.read_parquet(TC / '2026' / '2026-11.parquet')
mm = (x['code'].astype(str) == '2330') & (x['date'].astype(str).str[:10] == '2026-11-16')
if not mm.any():
    mm = (x['code'].astype(str) == '2330') & (x['date'].astype(str).str[:10] == '2026-11-17')
x.loc[mm, 'close'] = x.loc[mm, 'close'] + 0.5; x.to_parquet(TC / '2026' / '2026-11.parquet', index=False)
revs_wt, m_wt = F.committed_revisions(F.SimTsd(HIST, worktree=TC), snap, codes)
st_wt, msg_wt = catch(lambda: F.make_tsd_snapshot(F.SimTsd(HIST, worktree=TC), '2026-10-23', '2026-11-20', codes))
F.sim_tsd_commit(TC, HIST)
tg2 = F.SimTsd(HIST, worktree=TC)
revs1, m1 = F.committed_revisions(tg2, snap, codes)
RO = SCR / 'rev_out'; RO.mkdir()
n1 = F.record_revisions(RO, None, revs1, '1', snap, 'test', F.utc_now(), tg2.head)
n2 = F.record_revisions(RO, None, revs1, '1', snap, 'test', F.utc_now(), tg2.head)
st, msg = catch(lambda: F.make_tsd_snapshot(tg2, '2026-10-23', '2026-12-31', codes))
ncal = len([d for d in F.load_calendar_primary()['dates'] if pd.Timestamp('2026-10-23') <= d <= pd.Timestamp('2026-11-20')])
rec('D5', 'D5a', 'make_tsd_snapshot（SimTsd：HEAD＝c0001；10-23～11-20、3 檔＋0050）→ load_snapshot 核 sha → verify_snapshot_git 由 commit／blob 重建核對',
    '市場日數＝真實主日曆同區間、含 3 檔＋0050；快照涵蓋 11-20、不涵蓋 11-23；meta 記 head_commit 與月檔 blob；重建核對通過',
    len(snap['market_days']) == ncal and set(snap['df']['code']) >= set(codes) | {'0050'} and src_s.covers('2026-11-20') and not src_s.covers('2026-11-23')
    and meta['tsd_git']['head_commit'] == 'c0001' and set(meta['tsd_git']['files']) == {'2026/2026-10.parquet', '2026/2026-11.parquet'} and vg[0] == 'OK',
    f"{meta['n_rows']} 列、市場日 {len(snap['market_days'])}、sha {meta['sha256'][:12]}；tsd_git {meta['tsd_git']['head_commit']} {list(meta['tsd_git']['files'])}；{vg[1][:120]}")
rec('D5', 'D5b', '登錄後 tsd 事後修正 2330 一日收盤 +0.5：只改工作目錄 → committed_revisions 0 筆（E8：比 HEAD）；commit（c0002）後 1 筆；record_revisions 只追加、去重、記 current_commit',
    '修正前 0；未 commit 0；commit 後 1 筆（close）；寫 1 列、再記 0 列',
    revs0 == [] and revs_wt == [] and len(revs1) == 1 and revs1[0]['field'] == 'close' and n1 == 1 and n2 == 0
    and [r['current_commit'] for r in F.read_rows(RO / 'tsd_revisions_v6.csv')] == ['c0002'],
    f'{m0}｜{m_wt}｜{m1}｜{revs1[:1]}｜新增 {n1}/{n2}')
rec('D5', 'D5e', 'E1(a)：工作目錄的 tsd 月檔與 HEAD 不同（未 commit 的修改）時建立快照', 'Refused（rc5），未建快照', st_wt == 'REFUSED' and 'E1' in msg_wt and '未 commit' in msg_wt, msg_wt[:250])
rec('D5', 'D5c', '快照終點超過 tsd 涵蓋（tsd 只到 11 月）', 'NotReady（登錄 rc2）', st == 'NOTREADY', msg[:200])
st, msg = catch(lambda: F.make_tsd_snapshot(tg2, '2026-10-23', '2026-11-20', codes))
late_m = __import__('re').search(r'差異摘要前 16 碼 ([0-9a-f]{16})', msg)
rec('D5', 'D5f', 'E1(c)：HEAD（c0002）的 11-16 已在 c0001 定案（其後已有 ≥2 市場日），c0002 改了它 → 以 c0002 建快照', 'Refused（定案後修正；FWD-06 F2：訊息只附摘要前 16 碼）',
    st == 'REFUSED' and late_m is not None and not __import__('re').search(r'FWD[67]-ACCEPT-\S+ [0-9a-f]{40}', msg), msg[:250])
F.set_operator(explain=True)
_cap = __import__('io').StringIO(); _so = sys.stdout; sys.stdout = _cap
catch(lambda: F.make_tsd_snapshot(F.SimTsd(HIST, worktree=TC), '2026-10-23', '2026-11-20', codes))
sys.stdout = _so
F.set_operator()
_full = __import__('re').search(r'完整摘要 ([0-9a-f]{64})', _cap.getvalue())
_dg = _full.group(1) if _full else 'x'
tg3 = F.SimTsd(HIST, worktree=TC, errata=f'{F.REL_SECTION}\nFWD7-ACCEPT-TSD-LATE {_dg} 2026-12-07 理由：上游合法修正（模擬） 核准：總監\n')
st_n, _ = catch(lambda: F.make_tsd_snapshot(tg3, '2026-10-23', '2026-11-20', codes))
F.set_operator(accept=[_dg[:16]])
st, out3 = catch(lambda: F.make_tsd_snapshot(tg3, '2026-10-23', '2026-11-20', codes))
F.set_operator()
rec('D5', 'D5g', '同 D5f，ERRATA（HEAD）「FWD7 放行」章節已寫入該差異摘要的放行行（--explain 取完整摘要）；先不帶、再帶 --accept',
    '不帶 → Refused；帶 → 通過；meta 記 late_n＝1、late_accepted＝True',
    st_n == 'REFUSED' and st == 'OK' and out3[1]['tsd_git']['late_n'] == 1 and out3[1]['tsd_git']['late_accepted'], (str(out3[1]['tsd_git']['late'][:1]) if st == 'OK' else out3)[:250])
TU = SCR / 'tsd_unsettled'; (TU / '2026').mkdir(parents=True)
shutil.copy2(TSD / '2026' / '2026-10.parquet', TU / '2026' / '2026-10.parquet')
_x = pd.read_parquet(TSD / '2026' / '2026-11.parquet'); _x[_x['date'].astype(str).str[:10] <= '2026-11-23'].to_parquet(TU / '2026' / '2026-11.parquet', index=False)
HU = SCR / 'tsd_hist_u'; F.sim_tsd_commit(TU, HU)
st, msg = catch(lambda: F.make_tsd_snapshot(F.SimTsd(HU, worktree=TU), '2026-10-23', '2026-11-20', codes))
rec('D5', 'D5h', 'E1(b)：HEAD 的 tsd 在終點 11-20 之後只有 1 個市場日（11-23）', 'NotReady（rc2，未定案）', st == 'NOTREADY' and '定案' in msg, msg[:200])
bad_snap = SCR / 'tsd_snapshot_bad.parquet'; bad_snap.write_bytes(snap_raw + b'x')
st, msg = catch(lambda: F.load_snapshot(bad_snap, meta['sha256'], meta))
rec('D5', 'D5d', '快照檔被改（sha 不符）', 'Refused', st == 'REFUSED', msg[:200])

# ================================================================ D7
tm = F.traded_mask(pd.DataFrame(dict(close=[10.0, np.nan, 10.0, 0.0], volume=[100.0, 0.0, 0.0, 100.0])))
rec('D7', 'D7a', 'traded_mask：(close 10, vol 100)／(NaN, 0)／(10, 0)／(0, 100)', '只有第一列算成交', list(tm) == [True, False, False, False], list(tm))
t10 = F.tsd_rows(pd.Timestamp('2026-10-01'), pd.Timestamp('2026-10-31'), TSD)[0]
nn = int(((t10['market'] == 'twse') & ~F.traded_mask(t10)).sum())
rec('D7', 'D7b', '真實 tsd 2026-10 twse 的無成交列數（MON-55：234）', '>0 且全部被判為無成交', nn > 0, f'{nn} 列')

# ================================================================ D13
st, msg = catch(lambda: F.e50_ref_check(e_ext, FZ, EXT.read_bytes(), FZ_RAW))
rec('D13', 'D13a', '凍結檔逐字＋追加列', '通過（位元組前綴）', st == 'OK', msg[:200])
crlf = FZ_RAW.replace(b'\n', b'\r\n') + b''.join(f'{d.date()},{v!r}\r\n'.encode() for d, v in ext_vals.items())
p = SCR / 'e50_crlf.csv'; p.write_bytes(crlf)
st, msg = catch(lambda: F.e50_ref_check(F.read_strict(p, ['adj']), FZ, crlf, FZ_RAW))
rec('D13', 'D13b', '同內容但改成 CRLF 換行', 'DataError（D13：數值相同但格式不同也不接受）', st == 'DATAERROR' and 'D13' in msg, msg[:200])
ins = FZ_RAW.replace(b'date,adj\n', b'date,adj\n', 1)
lines = FZ_RAW.split(b'\n'); lines.insert(100, lines[100])
p2 = SCR / 'e50_dup.csv'; p2.write_bytes(b'\n'.join(lines))
st, msg = catch(lambda: F.e50_ref_check(F.read_strict(p2, ['adj']), FZ, p2.read_bytes(), FZ_RAW))
rec('D13', 'D13c', '凍結段中重複一列', 'DataError（read_strict 或 N2／D13）', st == 'DATAERROR', msg[:200])

# ================================================================ D14
try:
    n = F.import_guard(); st = f'OK {n}'
except F.Refused as e:
    st = f'REFUSED {e}'
sn = F.shadow_names()
top_py = sorted(p.name for p in FWD.glob('*.py'))
rec('D14', 'D14a', f'真實登錄目錄 import_guard（forward/ 頂層既有 {len(top_py)} 支 v1～v4 程式不屬 v7、不遮蔽模組）', 'OK', st.startswith('OK'), st[:300])
rec('D14', 'D14b', 'shadow_names 含 numpy、pandas、mix05lib、fwdv7lib、os；不含 run、monthly_check_v4', '是',
    {'numpy', 'pandas', 'mix05lib', 'fwdv7lib', 'os'} <= sn and not ({'run', 'monthly_check_v4'} & sn), f'{len(sn)} 名')
code_txt = (FWD / 'CODE_v7.sha256').read_text(encoding='utf-8')
listed = [l.split()[1] for l in code_txt.splitlines() if l.strip() and not l.startswith('#')]
rec('D14', 'D14c', 'CODE_v7 只登記 v7 執行鏈 7 檔＋5 個資料依賴（FWD-06 加 CODE_v6.sha256）＋7 個凍結模組（不再登記他組 run.py 等非執行鏈檔）', '19 列', len(listed) == 19 and not any('run.py' in x or 'dryrun' in x or 'build_base' in x for x in listed),
    f'{len(listed)} 列')

# ================================================================ D15
TC2 = SCR / 'tsd_copy2'
for ym in ('2026-10', '2026-11'):
    (TC2 / '2026').mkdir(parents=True, exist_ok=True); shutil.copy2(TSD / '2026' / f'{ym}.parquet', TC2 / '2026' / f'{ym}.parquet')
H2 = SCR / 'tsd_hist2'; F.sim_tsd_commit(TC2, H2)
ref_raw, _ = F.make_tsd_snapshot(F.SimTsd(H2, worktree=TC2), '2026-10-23', '2026-11-20', codes)
orig_sh = F.settled_check


def sh_then_edit(*a, **k):                                   # 工作目錄 tsd 在 HEAD 核對通過之後、快照完成之前被改內容（模擬每晚更新）
    f = TC2 / '2026' / '2026-11.parquet'
    y = pd.read_parquet(f); y.loc[y.index[:50], 'close'] = y.loc[y.index[:50], 'close'] + 1.0; y.to_parquet(f, index=False)
    return orig_sh(*a, **k)
F.settled_check = sh_then_edit
try:
    st, out15 = catch(lambda: F.make_tsd_snapshot(F.SimTsd(H2, worktree=TC2), '2026-10-23', '2026-11-20', codes))
finally:
    F.settled_check = orig_sh
st2, msg2 = catch(lambda: F.make_tsd_snapshot(F.SimTsd(H2, worktree=TC2), '2026-10-23', '2026-11-20', codes))
rec('D15', 'D15a', '建立 tsd 快照期間（HEAD 核對之後）工作目錄 tsd 月檔被改內容；之後再登錄一次',
    'v7（E1）：快照內容取自 git blob，與未改時逐位元組相同；工作目錄≠HEAD 的下一次登錄 → Refused（rc5）',
    st == 'OK' and out15[0] == ref_raw and st2 == 'REFUSED' and 'E1' in msg2, f'{st} 相同 {st == "OK" and out15[0] == ref_raw}｜{msg2[:200]}')
AC = F.load_module('acceptance_check_v7')
TC3 = SCR / 'tsd_copy3'; shutil.copytree(TC, TC3)
for f in TC3.rglob('*.parquet'):
    pass
shutil.copy2(TSD / '2026' / '2026-11.parquet', TC3 / '2026' / '2026-11.parquet')


def hook():
    f = TC3 / '2026' / '2026-10.parquet'; h0 = sha(f)
    y = pd.read_parquet(f)
    for comp in ('gzip', 'snappy', 'zstd', None):           # 原地重寫（內容同、位元組不同；同一 writer 同壓縮可能產生相同位元組）
        y.to_parquet(f, index=False, compression=comp)
        if sha(f) != h0:
            break
# 面板可用最後一日須 ≥10-23 才會讀 tsd：innov 以 False 補到面板最後一日（10-30；同 mon54_e2e 夾具）
C15 = SCR / 'c15'; C15.mkdir()
for fn_ in ('panel_cs.npz', 'e50_ohlc.csv'):
    shutil.copy2(CACHE0 / fn_, C15 / fn_)
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    _pidx = z['IDX'].copy()
with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
    _I = {k: z[k].copy() for k in z.files}
np.savez_compressed(C15 / 'innov.npz', A=np.vstack([_I['A'], np.zeros((len(_pidx) - _I['A'].shape[0], _I['A'].shape[1]), bool)]), IDX=_pidx, COLS=_I['COLS'],
                    codes=_I['codes'], names=_I['names'])
del _I
import io, contextlib  # noqa: E402
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = AC.run(C15, E50, out=str(SCR / 'acc_d15.json'), skip_b=True, tsd_daily=str(TC3), _hook=hook)
o = buf.getvalue()
rec('D15', 'D15b', '測試模式驗收執行中（A5／A6 算完後）現行 tsd 月檔被原地重寫', 'rc5、不寫 JSON，訊息含「待 tsd 更新完成…重跑」', rc == 5 and '待 tsd 更新完成' in o and not (SCR / 'acc_d15.json').exists(),
    last(o)[:250])

# ================================================================ D16
E16 = SCR / 'e50_d16.csv'; shutil.copy2(E50, E16)
C16 = SCR / 'c16'; C16.mkdir()
for fn_ in ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv'):
    shutil.copy2(CACHE0 / fn_, C16 / fn_)
orig_ro = F.read_once


def load_swap(targets):
    sw = {}

    def ro_swap(p):
        b, h = orig_ro(p)
        rp = os.path.realpath(os.fspath(p))
        if rp in targets and rp not in sw:
            sw[rp] = h
            if rp.endswith('.csv'):
                Path(rp).write_bytes(b.replace(b'2016-03-15,', b'2016-03-15,9', 1))
            else:
                Path(rp).write_bytes(b + b'\0')                       # 讀完後換檔（模擬另一程序）
        return b, h
    F.read_once = ro_swap
    try:
        D, meta = LD.load(C16, E16, '2026-10-22')
        del D
        return 'OK', meta, sw
    except F.Refused as e:
        return 'REFUSED', str(e), sw
    finally:
        F.read_once = orig_ro


kp, ke = str((C16 / 'panel_cs.npz').resolve()), str(E16.resolve())
st, meta, sw = load_swap({kp})
man = meta['manifest']['files'] if st == 'OK' else {}
rec('D16', 'D16a', '載入期間 panel_cs.npz 在被讀取後立刻被換掉', 'manifest 記實際解析的位元組 sha（＝換檔前），不是現檔 sha',
    st == 'OK' and man.get(kp) == sw.get(kp) != sha(C16 / 'panel_cs.npz'),
    f"{st}；panel manifest {str(man.get(kp))[:12]}＝讀到 {str(sw.get(kp))[:12]}，現檔 {sha(C16 / 'panel_cs.npz')[:12]}" if st == 'OK' else meta[:200])
shutil.copy2(E50, E16)
st, meta, sw = load_swap({ke})
okA = (st == 'REFUSED' and 'D16' in meta) or (st == 'OK' and meta['manifest']['files'].get(ke) == sw.get(ke) != sha(E16))
rec('D16', 'D16a2', '載入期間含息檔在被讀取後立刻被換掉（含息檔在載入中被讀兩次）', 'Refused（D16：同一檔兩次讀到不同內容）或 manifest＝實際解析的位元組',
    okA, (meta[:200] if st == 'REFUSED' else f"OK manifest {meta['manifest']['files'].get(ke, '')[:12]}"))
r2 = F.InputRecorder()
X2 = SCR / 'twice.csv'; X2.write_text('a\n1\n')
with r2:
    pd.read_csv(X2); X2.write_text('a\n2\n'); pd.read_csv(X2)
st, msg = catch(lambda: r2.manifest())
rec('D16', 'D16b', '同一輸入檔在載入期間兩次讀到不同內容', 'Refused', st == 'REFUSED' and 'D16' in msg, msg[:200])
st, msg = catch(lambda: F.verify_code(str(FWD / 'v7' / 'monthly_check_v7.py'), script_sha='0' * 64))
rec('D16', 'D16c', 'verify_code：主程式啟動時讀到的位元組 sha（script_sha）與 CODE_v7 不符', 'Refused', st == 'REFUSED' and 'forward/v7/monthly_check_v7.py' in msg, msg[:200])
st, msg = catch(lambda: F.exec_module_bytes('d16_probe', FWD / 'v7' / 'loader_v7.py', expect_sha='0' * 64))
rec('D16', 'D16d', 'exec_module_bytes：模組位元組 sha 與登記不符', 'Refused、不執行', st == 'REFUSED' and 'd16_probe' not in sys.modules, msg[:200])

# ================================================================ R13（真實 repo）
an = F.GitAnchor(F.FWD)
rec('R13', 'R13a', '真實 repo（淺層 clone、含錨點 b3f82215）GitAnchor', '可用（不誤擋）', an.shallow and an.head_commit, f'shallow {an.shallow}；HEAD {an.head_commit[:12]}；{an.desc()[:120]}')

# ================================================================ D11（OHLC 對 tsd，容差 0）
exec(compile((T5 / 'v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
_rng = np.random.default_rng(11)
_dd = pd.bdate_range('2026-11-02', '2026-12-11')
_c = 100 * np.cumprod(1 + _rng.normal(0, 0.01, len(_dd))); _o = _c * (1 + _rng.normal(0, 0.003, len(_dd)))
_oh = pd.DataFrame(dict(open=_o, high=np.maximum(_o, _c) * 1.002, low=np.minimum(_o, _c) * 0.998, close=_c), index=_dd)   # 17 位有效數字
_ts = write_syn_tsd(SCR / 'tsd_d11', _dd, _oh)
_src = F.live_tsd(_ts)
_raw = ('date,open,high,low,close\n' + ''.join(f'{d.date()},{float(r.open)!r},{float(r.high)!r},{float(r.low)!r},{float(r.close)!r}\n' for d, r in _oh.iterrows())).encode()
st, msg = catch(lambda: F.ohlc_check(_raw, _src))
rec('D11', 'D11a', f'OHLC 檔 {len(_dd)} 列（17 位有效數字、repr 輸出）＝合成 tsd 0050', '通過（以 Python float 正確捨入解析；pd.to_numeric 約 16% 會差 1 ulp）',
    st == 'OK' and len(msg[1]) == len(_dd), (msg[0] if st == 'OK' else msg)[:200])
_bad = _oh.copy(); _bad.iloc[10, 0] = np.nextafter(_bad.iloc[10, 0], np.inf)
_rawb = ('date,open,high,low,close\n' + ''.join(f'{d.date()},{float(r.open)!r},{float(r.high)!r},{float(r.low)!r},{float(r.close)!r}\n' for d, r in _bad.iterrows())).encode()
st, msg = catch(lambda: F.ohlc_check(_rawb, _src))
rec('D11', 'D11b', f'同上但 {_dd[10].date()} open 差 1 ulp', 'DataError（容差 0）', st == 'DATAERROR' and str(_dd[10].date()) in msg, msg[:200])

# ================================================================ 引用其他測試檔
REFS = {'mon55_v7/data_e2e_results_v7.csv': [('D1', 'P01'), ('D1', 'P02'), ('D1', 'P03'), ('D1', 'U02'), ('D2', 'A01'), ('D2', 'A02'), ('D3', 'A05'), ('D3', 'A06'),
                                             ('D4', 'A07'), ('D4', 'A08'), ('D5', 'A04'), ('D5', 'A09'), ('D5', 'E07'), ('D6', 'H02'), ('D6', 'H03'), ('D7', 'H04'),
                                             ('D11', 'P06'), ('D12', 'E06'), ('D12', 'E05'), ('D13', 'P04'), ('D13', 'P05'), ('D14', 'U04'), ('D9', 'U03'), ('D7', 'U01_2025-06')],
        'mon55_v7/git_env_results_v7.csv': [('D8', 'G02'), ('D8', 'G08'), ('D8', 'G10'), ('D8', 'G13'), ('D9', 'G03'), ('D9', 'G12'), ('D10', 'G01'), ('D10', 'G09'),
                                            ('R13', 'G04'), ('R13', 'G04b'), ('R13', 'G11')]}
for f, items in REFS.items():
    p = T5 / f
    rows = {r['id']: r for r in csv.DictReader(open(p, encoding='utf-8'))} if p.exists() else {}
    for n, i in items:
        r = rows.get(i)
        rec(n, i, r['attack'][:120] if r else '（找不到結果列）', r['expect_v7'] if r else '', r is not None and r['defect'] == 'False', (r or {}).get('observed', '')[:200], src=f)

FWD1 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', 'Z', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', not chg, f'{len(FWD1)} 檔；改動 {chg}')
shutil.rmtree(SCR)
with open(T5 / 'test_v7_dfix_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
items = sorted({r['item'] for r in RES})
print(f"\n合計 {sum(r['passed'] for r in RES)}/{len(RES)} 通過；項目 {items}")
for it in items:
    rr = [r for r in RES if r['item'] == it]
    print(f"  {it}: {sum(r['passed'] for r in rr)}/{len(rr)}")
