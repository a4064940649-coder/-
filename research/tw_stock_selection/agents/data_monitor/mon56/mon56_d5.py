#!/usr/bin/env python3
"""MON-56：D5 tsd 快照「只記不擋」的漏擋（登錄當下 tsd 被暫時改動 → 快照永久釘住偽造值）＋D16 manifest post_hashed 檢查。
輸入：MON-54 留在 scratchpad 的合成延伸面板 mon54_e2e/cache_A（≤10-22 為真實面板；唯讀複製）。全程測試資料夾＋--anchor-sim，不碰 forward/ 正式紀錄。
python3 -I -B -W ignore mon56_d5.py → d5_results.csv（stdout 另存 d5_stdout.txt）。"""
import sys, csv, os, shutil, subprocess, time, json, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/mon56_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SCR = SP / 'mon56' / 'd5'
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
PY = ['python3', '-I', '-B', '-W', 'ignore']
_s = importlib.util.spec_from_file_location('fwdv5lib', str(FWD / 'v5' / 'fwdv5lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv5lib'] = F; _s.loader.exec_module(F)
LD = F.load_module('loader_v5')
RES = []
T0 = time.time()


def rec(i, what, expect, got, defect, detail):
    RES.append(dict(id=i, attack=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1800]))
    print(f"[{'★缺陷' if defect else '通過／防住'}] {i} {what} → {got}；{str(detail)[:500]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args):
    p = subprocess.run([str(x) for x in args], cwd=str(MIX5), capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip()


def tail(o, n=3):
    return ' ｜ '.join([x for x in o.splitlines() if x.strip()][-n:])


# ---------------------------------------------------------------- 輸入：cache_A（真實面板＋合成延伸）、含息檔、合成 tsd（誠實版）
CA = SCR / 'cache_A'
shutil.copytree(SP / 'mon54_e2e' / 'cache_A', CA)
eo = pd.read_csv(CA / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
FZP = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FZ_RAW = FZP.read_bytes()
FZ = pd.read_csv(FZP, parse_dates=['date']).set_index('date')['adj']
with np.load(CA / 'panel_cs.npz', allow_pickle=False) as z:
    P0 = {k: z[k].copy() for k in z.files}
with np.load(CA / 'innov.npz', allow_pickle=False) as z:
    I0 = {k: z[k].copy() for k in z.files}
PIDX = pd.DatetimeIndex(P0['IDX']); PCOLS = np.asarray(P0['COLS']).astype(str)
ul = min(PIDX[-1], pd.DatetimeIndex(I0['IDX'])[-1])
post = eo.index[(eo.index > FZ.index[-1]) & (eo.index <= ul)]
e = [float(FZ.iloc[-1])]
for i, d in enumerate(post):
    prev = FZ.index[-1] if i == 0 else post[i - 1]
    e.append(e[-1] * float(eo.loc[d, 'close']) / float(eo.loc[prev, 'close']))
E50 = SCR / 'e50_A.csv'
E50.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in zip(post, e[1:])).encode())
newd = [d for d in PIDX if d > pd.Timestamp('2026-10-30')]


def build_tsd(root, P):
    (root / '2026').mkdir(parents=True); (root / '2027').mkdir()
    shutil.copy2(RS / 'raw/tsd_extra/daily/2026/2026-10.parquet', root / '2026' / '2026-10.parquet')
    parts = {}
    for d in newd:
        ti = PIDX.get_loc(d)
        ok = np.isfinite(P['C'][ti])
        df = pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'), code=PCOLS[ok], market=np.where(P['MK'][ti, ok] == 2, 'tpex', 'twse'), open=P['O'][ti, ok], high=P['H'][ti, ok],
                               low=P['L'][ti, ok], close=P['C'][ti, ok], volume=P['VOL'][ti, ok], amount=P['AMT'][ti, ok], change=P['CHG'][ti, ok]))
        pc = float(eo['close'][eo.index < d].iloc[-1])
        df = pd.concat([df, pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code='0050', market='twse', open=float(eo.loc[d, 'open']), high=float(eo.loc[d, 'high']),
                                               low=float(eo.loc[d, 'low']), close=float(eo.loc[d, 'close']), volume=1e7, amount=1e9, change=float(eo.loc[d, 'close']) - pc)])],
                       ignore_index=True)
        parts.setdefault((d.year, d.month), []).append(df)
    for (yy, mm), ps in parts.items():
        pd.concat(ps, ignore_index=True).to_parquet(root / f'{yy}' / f'{yy}-{mm:02d}.parquet', index=False)
    return root


TSD_H = build_tsd(SCR / 'tsd_honest', P0)
# 偽造：組 A 的第 1 名（MON-55 A01：2352）10-23 起 AMT 改成 1（低於流動性門檻 → 名單換人）；面板與「登錄當下的 tsd」同步改
CODE = '2352'
j = int(np.where(PCOLS == CODE)[0][0])
fw = PIDX >= F.FWD_SEG_START
PX = {k: v.copy() for k, v in P0.items()}
PX['AMT'][fw, j] = np.where(np.isfinite(PX['AMT'][fw, j]), 1.0, PX['AMT'][fw, j])
CX = SCR / 'cache_X'; CX.mkdir()
np.savez_compressed(CX / 'panel_cs.npz', **PX)
shutil.copy2(CA / 'innov.npz', CX / 'innov.npz'); shutil.copy2(CA / 'e50_ohlc.csv', CX / 'e50_ohlc.csv')
# 10 月的真實 tsd 檔：10-23～10-30 也要同步改（快照範圍從 10-23 開始）
TSD_X = SCR / 'tsd_forged'
shutil.copytree(TSD_H, TSD_X)
for f in sorted(TSD_X.rglob('*.parquet')):
    x = pd.read_parquet(f)
    m = (x['code'].astype(str) == CODE) & (pd.to_datetime(x['date'].astype(str).str[:10]) >= F.FWD_SEG_START) & pd.to_numeric(x['amount'], errors='coerce').notna()
    if m.any():
        x.loc[m, 'amount'] = 1.0; x.to_parquet(f, index=False)
print(f'輸入就緒：cache_A／cache_X（{CODE} AMT→1，{int(fw.sum())} 日）、e50 到 {post[-1].date()}、tsd_honest／tsd_forged；{time.time() - T0:.0f}s', flush=True)

# 先確認：v4 式比對（面板對現行誠實 tsd）會抓到
seg_h = F.segment_compare(CX, ul, F.live_tsd(TSD_H))
rec('P0', '對照：cache_X 對「現行（誠實）tsd」比對（＝v4 的 A5／N4 作法）', '不符（偽造被抓）', f"ok={seg_h['ok']}；不符 {seg_h['n_mismatch']} 筆", seg_h['ok'], seg_h['mismatch'][:2])

OUTD, SIM = SCR / 'out', SCR / 'sim'
OUTD.mkdir()
rc, o = run(PY + ['forward/v5/register_inputs_v5.py', '--panel-cache', CX, '--e50', E50, '--out-dir', OUTD, '--anchor-sim', SIM, '--note', '組 #1', '--tsd-daily', TSD_X])
F.sim_commit(OUTD, SIM)
rec('P1', '登錄當下 tsd 被暫時改成與偽造面板一致（register --tsd-daily＝tsd_forged；之後 tsd 還原）', 'rc0（登錄本身無法分辨）', f'rc{rc}', rc != 0, tail(o, 1))
rc, o = run(PY + ['forward/v5/acceptance_check_v5.py', '--panel-cache', CX, '--e50', E50, '--out-dir', OUTD, '--anchor-sim', SIM, '--tsd-daily', TSD_H, '--skip-b'])
F.sim_commit(OUTD, SIM)
J = json.loads((OUTD / 'acceptance_v5_1.json').read_text()) if (OUTD / 'acceptance_v5_1.json').exists() else {}
revs = F.read_rows(OUTD / 'tsd_revisions_v5.csv')
rec('P2', '驗收（tsd 已還原為誠實版）', '理想：FAIL 或拒（偽造的前推區段）', f"rc{rc}；status {J.get('status')}；A5 ok {(J.get('A5') or {}).get('ok')}；tsd_revisions 新增 {len(revs)} 列",
    J.get('status') == 'PASS', f"{tail(o, 2)}｜revisions 例 {[(r['date'], r['code'], r['field'], r['snapshot'], r['current']) for r in revs[:3]]}")
post_h = J.get('manifest_post_hashed')
rec('P3', 'D16：驗收 JSON 的 manifest_post_hashed（以其他方式開啟、事後才補算 sha 的輸入檔）', '空', f'{len(post_h or [])} 檔', bool(post_h), post_h)
try:
    r_, a_, _, sg = LD.real_gate(OUTD, F.SimAnchor(SIM, OUTD), '2026-12-31', F.load_hist_ref(), tsd_root=TSD_H)
    rec('P4', '名單閘門（訊號日 12-31；現行 tsd＝誠實版）', '理想：拒', f"選定組 #{r_['set_id']}；N4 ok {sg['ok']}；事後修正 {sg['revisions'][1]}", True,
        '偽造只留在 tsd_revisions_v5.csv；SPEC_v5 十只要求「記入 ERRATA」，名單照常產生')
except F.Refused as ex:
    rec('P4', '名單閘門', '理想：拒', 'rc5', False, str(ex)[:300])
# 對照：誠實流程（cache_A＋誠實 tsd）應 PASS（確認攻擊結果不是夾具問題）
OUT2, SIM2 = SCR / 'out2', SCR / 'sim2'
OUT2.mkdir()
rc1, o1 = run(PY + ['forward/v5/register_inputs_v5.py', '--panel-cache', CA, '--e50', E50, '--out-dir', OUT2, '--anchor-sim', SIM2, '--note', '誠實組', '--tsd-daily', TSD_H])
F.sim_commit(OUT2, SIM2)
rc2, o2 = run(PY + ['forward/v5/acceptance_check_v5.py', '--panel-cache', CA, '--e50', E50, '--out-dir', OUT2, '--anchor-sim', SIM2, '--tsd-daily', TSD_H, '--skip-b'])
rec('P5', '對照：誠實組 cache_A 以誠實 tsd 登錄＋驗收', 'rc0／PASS', f'登錄 rc{rc1}；驗收 rc{rc2}', not (rc1 == 0 and rc2 == 0), tail(o2, 2))
# 快照內容與登錄 tsd 檔的 git 綁定：快照 meta 的 src_files 是否記 git blob／是否與 HEAD 比對（程式審閱＋實測欄位）
Jm = json.loads((OUTD / 'inputs_manifest_v5_1.json').read_text())
sf = (Jm.get('tsd_snapshot') or {}).get('src_files', {})
rec('P6', '快照 meta 是否把來源 tsd 檔綁到 git 已 commit 版本（raw/tsd_extra/daily 為 git 追蹤檔）', '應綁（否則 P1 的暫時改檔無痕）',
    f'src_files 只記 sha256（{len(sf)} 檔），無 git blob／HEAD 比對', True, list(sf.items())[:2])
with open(OUT / 'd5_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}；{time.time() - T0:.0f}s')
