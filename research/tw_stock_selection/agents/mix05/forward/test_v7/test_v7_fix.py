#!/usr/bin/env python3
"""FWD-05：FWD-03 的 test_v4_fix.py 移植到 v7 工具（test_v4 原檔不改；情境沿用）。v7 介面調整與刻意的預期改變：
  (v7-a) 程式在 forward/v7/、紀錄檔名改 v7；模擬提交另含 tsd_snapshot_v6_*.parquet、tsd_revisions_v6.csv（登錄時建立 tsd 快照，D5）。
  (v7-b) X3a（含息檔 10-23 以後 ×0.90）：v7 的 A6（N2 延到凍結檔最後一日 11-20＋D13 位元組前綴＋D1）→ FAIL（v4 為 PASS，屬刻意改變：D1）。
  (v7-c) X4h：組 #3（同一 ×0.90 含息檔）驗收改為 FAIL（A6），仍選 #1；X4j：選定組含息檔 11-20 被原地改 → 閘門的 A6（D13 前綴）先拒（v4 由 verify_loaded_set 拒；兩者都拒）。
以下為 FWD-03 原說明：
FWD-03：test_v3_fix.py（FWD-02）移植到 v4 工具（test_v3 原檔不改；情境與預期逐項沿用）。v4 介面調整：
  (v4-a) 程式／紀錄檔名／CODE 改 v4；函式層以 importlib 依明確路徑載入 fwdv7lib、loader_v4（N11）。
  (v4-b) loader_v4.real_gate 回傳 4 項（多 N4 前推區段核對結果）；X4h 的 FAIL 組 #2 依 N5 重算後確認 FAIL 才跳過。
以下為 FWD-02 原說明：
FWD-02：MON-53 勘誤 1、3、4、5、2 的「修正證明」測試（對抗 40 項見 test_v3_adv.py、回歸 43 項見 test_v3_regression.py）。
v2／v3 程式一律以子程序呼叫（python3 -I -B -W ignore，工作目錄 agents/mix05/）；閘門（loader_v4.real_gate）與 git 錨點以子程序 -c 做函式層呼叫。
  X1【阻斷】innov 以 False 補到 10-30 的延伸快取（panel_cs、e50_ohlc 以符號連結指向凍結快取）：v2 acceptance_check → AssertionError、無 JSON（重現 MON-53）；
     v3 acceptance_check_v4 → PASS 且 B（END＝10-30）可算；loader_v4.load 在 END＝10-22／10-30／11-01 都可載入；innov 不涵蓋 END → 拒（不靜默）。
  X2 1216 2026-10-01～10-22 O／H／L／C ×1.20、CHG＝NaN（同 MON-53 AC1）：v2（innov 未補的同款快取）→ PASS（重現漏洞）；v3 → FAIL（A2、A3），A1 nav 仍逐位元組相同。
  X3 MON-53 AC2／AC3／AC4 以 v3 重跑。
  X4 輸入組選擇規則與閘門（模擬提交 --anchor-sim）：未驗收不得跳過、FAIL 跳過、先 PASS 者勝且後登錄者不得取代、未 commit 拒、偽造 PASS 驗收被重算摘要擋下、
     輸入檔原地改動被 manifest 擋下、ledger 歷史竄改（連 commit）被擋下、同組不得驗收兩次、同 manifest 不得登錄兩次。
  X5 真實 git 錨點（唯讀）：forward/ 核對、未追蹤紀錄 → 拒、GIT_DIR 環境變數無效、寫入型子指令 assert、未 commit 的 v3 正式執行 → 拒；.git/index 不被改。
  X6 manifest 涵蓋的輸入檔類別（勘誤 5）。
輸出：forward/test_v7/fix/（json／csv）；大型 npz 快取在 scratchpad/fwd06_fix/。test_v7_fix_results.csv、test_v7_fix_stdout.txt（tee）。"""
import os, sys, csv, json, shutil, hashlib, subprocess, fnmatch
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
T3 = FWD / 'test_v7'
FX = T3 / 'fix'; IN = FX / 'in'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd06_fix')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
for d in (FX, SCR):
    if d.exists():
        shutil.rmtree(d)
IN.mkdir(parents=True); SCR.mkdir(parents=True)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
fwd_before = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
GIT_INDEX = Path('/home/user/-/.git/index')
idx_before = (sha(GIT_INDEX), GIT_INDEX.stat().st_mtime_ns)
REC_PATS = ('forward_tracker.csv', 'forward_eval_v7_ledger.csv', 'forward_eval_v7_*.json', 'acceptance_v6_ledger.csv', 'acceptance_v6_*.json',
            'inputs_registry_v6.csv', 'inputs_manifest_v6_*.json', 'picks_ledger.csv', 'picks_*.csv', 'tsd_snapshot_v6_*.parquet', 'tsd_revisions_v6.csv')
PRE = ("import sys; sys.pycache_prefix='/nonexistent/fwd_v7_no_pyc'\n"
       "import importlib.util\n"
       f"_s = importlib.util.spec_from_file_location('fwdv7lib', '{FWD / 'v7' / 'fwdv7lib.py'}'); F = importlib.util.module_from_spec(_s); sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)\n"
       "from pathlib import Path\nimport pandas as pd\nLD = F.load_module('loader_v7')\n")


def run(args, env=None):
    e = dict(os.environ); e.update(env or {})
    p = subprocess.run([str(a) for a in args], cwd=MIX5, env=e, capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip()


def fn(code, env=None):
    return run(PY + ['-c', PRE + code], env)


def rec(tid, group, what, expect, ok, rc, detail):
    RES.append(dict(id=tid, group=group, test=what, expect=expect, passed=bool(ok), rc=rc, detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'PASS' if ok else '★FAIL'}] {tid} {what} → rc {rc}；{str(detail)[:400]}", flush=True)


def tail(o, n=3):
    ls = [x for x in o.splitlines() if x.strip()]
    return ' ｜ '.join(ls[-n:])


def commit(out, sim):
    """模擬總監 commit（獨立實作）：out 頂層正式紀錄 → sim 新快照。"""
    sim = Path(sim); sim.mkdir(parents=True, exist_ok=True)
    d = sim / f'c{len([p for p in sim.iterdir() if p.is_dir()]) + 1:04d}'; d.mkdir()
    for p in Path(out).iterdir() if Path(out).exists() else []:
        if p.is_file() and any(fnmatch.fnmatchcase(p.name, x) for x in REC_PATS):
            shutil.copy2(p, d / p.name)


def acc3(cache, e50, *extra):
    return run(PY + ['forward/v7/acceptance_check_v7.py', '--panel-cache', cache, '--e50', e50, *extra])


def jload(p):
    return json.load(open(p, encoding='utf-8')) if Path(p).exists() else {}


# ============================================================ 快取
sys.path.insert(0, str(MIX5))
CACHE0 = Path(subprocess.run(PY + ['-c', f"import sys; sys.path.insert(0,'{MIX5}'); import mix05lib as M; print(M.MX.SL.CACHE)"],
                             cwd=MIX5, capture_output=True, text=True).stdout.strip())
print(f'凍結面板快取 {CACHE0}；0050 含息檔 {E50}')
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    PIDX = pd.DatetimeIndex(z['IDX']); PCOLS = list(np.asarray(z['COLS']).astype(str))
with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
    INN = {k: z[k] for k in z.files}
extra = len(PIDX) - INN['A'].shape[0]
print(f'panel_cs {len(PIDX)} 日到 {PIDX[-1].date()}；innov {INN["A"].shape[0]} 日到 {pd.Timestamp(INN["IDX"][-1]).date()}；補 {extra} 日')


def mkcache(name, panel=None, innov='pad'):
    d = SCR / name; d.mkdir()
    if panel is None:
        (d / 'panel_cs.npz').symlink_to(CACHE0 / 'panel_cs.npz')
    else:
        (d / 'panel_cs.npz').symlink_to(panel)
    (d / 'e50_ohlc.csv').symlink_to(CACHE0 / 'e50_ohlc.csv')
    (d / 'innov.npz').symlink_to(SCR / 'innov_pad.npz' if innov == 'pad' else CACHE0 / 'innov.npz')
    return d


np.savez_compressed(SCR / 'innov_pad.npz', A=np.vstack([INN['A'], np.zeros((extra, INN['A'].shape[1]), INN['A'].dtype)]),
                    IDX=np.asarray(PIDX.values), COLS=INN['COLS'], codes=INN['codes'], names=INN['names'])


def mod_panel(fname, f):
    with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
        a = {k: z[k].copy() for k in z.files}
    f(a)
    np.savez_compressed(SCR / fname, **a)
    return SCR / fname


def m1216(a):
    k = (PIDX >= '2026-10-01') & (PIDX <= '2026-10-22'); j = PCOLS.index('1216')
    for f in ('O', 'H', 'L', 'C'):
        a[f][k, j] *= 1.20
    a['CHG'][k, j] = np.nan


def m3055(a):
    a['C'][PIDX == pd.Timestamp('2016-06-15'), PCOLS.index('3055')] *= 1.0001


C_PAD = mkcache('c_pad')
P1216 = mod_panel('panel_1216.npz', m1216)
C_1216 = mkcache('c_1216', P1216)
C_1216U = mkcache('c_1216_innov_orig', P1216, innov='orig')
C_3055 = mkcache('c_3055', mod_panel('panel_3055.npz', m3055))
e = pd.read_csv(E50)
E_BASE = IN / 'e50_base.csv'; shutil.copy2(E50, E_BASE)
e2 = e.copy(); e2.loc[e2['date'] > '2026-10-22', 'adj'] *= 0.90; E_X090 = IN / 'e50_fwd_x090.csv'; e2.to_csv(E_X090, index=False)
e4 = e.copy(); e4.loc[e4['date'] == '2005-03-01', 'adj'] *= 1.5; E_2005 = IN / 'e50_2005_x150.csv'; e4.to_csv(E_2005, index=False)
print(f'快取：{C_PAD}、{C_1216}、{C_1216U}、{C_3055}；含息檔變體 {E_X090.name}（改 {(e["date"] > "2026-10-22").sum()} 列）、{E_2005.name}')

# ============================================================ X1【阻斷】
out = SCR / 'v2_pad.json'
rc, o = run(PY + ['forward/acceptance_check.py', '--panel-cache', C_PAD, '--e50', E50, '--out', out, '--skip-b'])
rec('X1a', '1 阻斷', 'v2 acceptance_check：innov 補到 10-30 的延伸快取（重現 MON-53）', 'rc≠0、AssertionError、無 JSON',
    rc != 0 and 'AssertionError' in o and not out.exists(), rc, tail(o, 2))
j = FX / 'acc_pad.json'
rc, o = acc3(C_PAD, E50, '--out', j)
R = jload(j)
ok = rc == 0 and R.get('status') == 'PASS' and R.get('A_meta', {}).get('innov_truncated_rows') == extra and R.get('B_meta', {}).get('end') == '2026-10-30' \
    and R['B'].get('zero') is True
rec('X1b', '1 阻斷', 'v3 acceptance_check_v4：同一延伸快取（B 不跳過）', 'rc0 PASS；A 載入時 innov 截掉 4 列；B 在 END＝10-30 算得、≤10-22 差 0',
    ok, rc, f"status {R.get('status')}；A_meta {R.get('A_meta')}；B_meta end {R.get('B_meta', {}).get('end')}、n_days {R.get('B_meta', {}).get('n_days')}；B zero {R.get('B', {}).get('zero')}；"
    f"manifest {R.get('n_files')} 檔 {str(R.get('manifest_sha256'))[:16]}…｜{tail(o, 1)}")
MAN_BASE = R.get('manifest_sha256')
rc, o = fn(f"""
for end in ('2026-10-22', '2026-10-30', '2026-11-01'):
    D, m = LD.load(Path('{C_PAD}'), Path('{E50}'), end)
    print('LOAD', end, m['n_days'], m['idx_last'], m['innov_truncated_rows'], D['IDX'][-1].date())
    del D
try:
    LD.load(Path('{CACHE0}'), Path('{E50}'), '2026-10-30'); print('NO_REFUSE')
except F.Refused as e:
    print('REFUSED', e)
""")
lines = [x for x in o.splitlines() if x.startswith(('LOAD', 'REFUSED', 'NO_'))]
ok = rc == 0 and any('2026-10-22 4865 2026-10-22 4' in x for x in lines) and any('2026-10-30 4869 2026-10-30 0' in x for x in lines) \
    and any('2026-11-01 4869 2026-10-30 0' in x for x in lines) and any(x.startswith('REFUSED') and 'innov.npz 只到 2026-10-22' in x for x in lines)
rec('X1c', '1 阻斷', 'loader_v4.load：延伸快取 END＝10-22／10-30／11-01；凍結快取（innov 只到 10-22）END＝10-30', '三者可載入且日數正確；innov 不涵蓋 END → 拒',
    ok, rc, ' ｜ '.join(lines) or tail(o))

# ============================================================ X2（勘誤 5）1216 ×1.2
out = SCR / 'v2_1216.json'
rc, o = run(PY + ['forward/acceptance_check.py', '--panel-cache', C_1216U, '--e50', E50, '--out', out, '--skip-b'])
R2 = jload(out)
rec('X2a', '5 驗收涵蓋', 'v2 acceptance_check：1216 十月 ×1.2（innov 未補的同款快取；重現 MON-53 AC1）', 'v2 PASS（漏洞重現）',
    rc == 0 and R2.get('status') == 'PASS', rc, f"v2 status {R2.get('status')}｜{tail(o, 1)}")
j = FX / 'acc_1216.json'
rc, o = acc3(C_1216, E50, '--out', j)
R = jload(j)
fr = R.get('fail_reasons', [])
ok = rc == 1 and R.get('status') == 'FAIL' and R['A']['bytes_identical'] is True and 'A2 載入後陣列不同' in fr and 'A3 原始面板不同' in fr
rec('X2b', '5 驗收涵蓋', 'v3 acceptance_check_v4：1216 十月 ×1.2（innov 補到 10-30）', 'rc1 FAIL（A2、A3），A1 nav 逐位元組仍相同',
    ok, rc, f"status {R.get('status')}；fail {fr}；A1 bytes_identical {R.get('A', {}).get('bytes_identical')}；A2 差異 {R.get('A_D', {}).get('diff_keys', [])[:8]}；"
    f"A3 差異 {R.get('A_panel', {}).get('diff_keys', [])[:8]}；B zero {R.get('B', {}).get('zero')}")
j = FX / 'acc_1216_innov_orig.json'
rc, o = acc3(C_1216U, E50, '--out', j, '--skip-b')
R = jload(j)
rec('X2c', '5 驗收涵蓋', 'v3：1216 十月 ×1.2（innov 未補，與 MON-53 AC1 完全同一快取）', 'rc1 FAIL（A2、A3）',
    rc == 1 and R.get('status') == 'FAIL' and 'A3 原始面板不同' in R.get('fail_reasons', []), rc, f"fail {R.get('fail_reasons')}")

# ============================================================ X3 MON-53 AC2／AC3／AC4
j = FX / 'acc_e50_x090.json'
rc, o = acc3(C_PAD, E_X090, '--out', j, '--skip-b')
R = jload(j)
rec('X3a', '5 驗收涵蓋', 'AC2 0050 含息檔 10-23 以後 ×0.90（前推區段）', 'v7：rc1 FAIL（A6：≤11-20 與凍結檔不同＋非位元組前綴；D1），A1～A3 仍同；manifest 與原組不同',
    rc == 1 and R.get('status') == 'FAIL' and R.get('fail_reasons') == ['A6 含息檔與凍結檔／tsd 快照 0050 不符'] and R.get('manifest_sha256') != MAN_BASE, rc, f"status {R.get('status')}；manifest {str(R.get('manifest_sha256'))[:16]}… vs 原 {str(MAN_BASE)[:16]}…")
j = FX / 'acc_3055.json'
rc, o = acc3(C_3055, E50, '--out', j, '--skip-b')
R = jload(j)
rec('X3b', '5 驗收涵蓋', 'AC3 3055 2016-06-15 收盤 ×1.0001', 'FAIL（A1、A2、A3）',
    rc == 1 and R.get('status') == 'FAIL' and len(R.get('fail_reasons', [])) >= 3, rc, f"fail {R.get('fail_reasons')}；A1 差異日數 {R.get('A', {}).get('n_days_diff')}")
j = FX / 'acc_e50_2005.json'
rc, o = acc3(C_PAD, E_2005, '--out', j, '--skip-b')
R = jload(j)
rec('X3c', '5 驗收涵蓋', 'AC4 0050 含息檔 2005-03-01 ×1.5（T0 前、均線窗外）', '記錄結果；manifest 必與原組不同（被登錄與閘門辨識為不同輸入組）',
    rc in (0, 1) and R.get('manifest_sha256') != MAN_BASE, rc, f"status {R.get('status')}；fail {R.get('fail_reasons')}；A2 差異 {R.get('A_D', {}).get('diff_keys', [])[:6]}")

# ============================================================ X4 閘門（模擬提交）
G1 = FX / 'g1'; S1 = FX / 'g1_sim'
GATE = """
out = Path('{out}'); an = F.SimAnchor(Path('{sim}'), out); ref = F.load_hist_ref()
try:
    r, a, J, seg = LD.real_gate(out, an, pd.Timestamp('{need}'), ref)
    print('SELECTED', r['set_id'], a['status'])
    print('SEG', seg.get('n_days'), seg.get('n_cmp'), seg.get('ok'))
    if {full}:
        LD.verify_hist(r['panel_cache'], r['e50'], ref); print('HIST_OK')
        D, meta = LD.load(r['panel_cache'], r['e50'], '{need}'); LD.verify_loaded_set(meta, r); print('SET_OK', meta['n_days'])
except F.Refused as e:
    print('REFUSED', e)
"""


def gate(out, sim, need='2026-10-30', full=False):
    rc, o = fn(GATE.format(out=out, sim=sim, need=need, full=full))
    ls = [x for x in o.splitlines() if x.startswith(('SELECTED', 'HIST_OK', 'SET_OK', 'REFUSED'))]
    ls_seg = [x for x in o.splitlines() if x.startswith('SEG')]
    if ls_seg:
        print('   ', ls_seg[0])
    return rc, ls, ' ｜ '.join(ls)[:600] or tail(o)


def reg(cache, e50, out, sim, note=''):
    return run(PY + ['forward/v7/register_inputs_v7.py', '--panel-cache', cache, '--e50', e50, '--out-dir', out, '--anchor-sim', sim, '--note', note])


def accr(cache, e50, out, sim):
    return run(PY + ['forward/v7/acceptance_check_v7.py', '--panel-cache', cache, '--e50', e50, '--out-dir', out, '--anchor-sim', sim, '--skip-b'])


rc, o = reg(C_PAD, E_BASE, G1, S1, '組1：延伸快取＋含息檔複本')
rec('X4a', '3／4 登錄', '登錄輸入組 #1（測試資料夾＋模擬提交）', 'rc0；inputs_registry.csv 一列＋inputs_manifest_1.json', rc == 0 and (G1 / 'inputs_manifest_v6_1.json').exists(), rc, tail(o, 1))
commit(G1, S1)
rc, o = reg(C_PAD, E_BASE, G1, S1, '重複')
rec('X4b', '4 登錄', '同一 manifest 再登錄一次', 'rc5（不重複登錄）', rc == 5, rc, tail(o, 1))
rc, ls, d = gate(G1, S1)
rec('X4c', '三-1 選擇規則', '閘門：第一個涵蓋 10-30 的組 #1 尚未驗收', '拒（不得跳過先登錄者）', any(x.startswith('REFUSED') and '尚未有已 commit 的驗收紀錄' in x for x in ls), rc, d)
rc, o = accr(C_PAD, E_BASE, G1, S1)
rec('X4d', '3 驗收登錄', '驗收組 #1（--anchor-sim）', 'rc0 PASS；acceptance_v6_1.json＋acceptance_v6_ledger.csv', rc == 0 and (G1 / 'acceptance_v6_1.json').exists(), rc, tail(o, 1))
rc, ls, d = gate(G1, S1)
rec('X4e', '2 已 commit', '閘門：驗收紀錄尚未 commit', '拒（工作目錄與 HEAD 不同）', any(x.startswith('REFUSED') and '未 commit' in x for x in ls), rc, d)
commit(G1, S1)
rc, ls, d = gate(G1, S1, full=True)
rec('X4f', '三-1／5', '閘門：commit 後選組（含重算 ≤10-22 摘要與 manifest 核對）', 'SELECTED 1、HIST_OK、SET_OK 4869',
    ls[:1] == ['SELECTED 1 PASS'] and 'HIST_OK' in ls and 'SET_OK 4869' in ls, rc, d)
rc, o = accr(C_PAD, E_BASE, G1, S1)
rec('X4g', '3 驗收登錄', '組 #1 再驗收一次', 'rc5（每組只驗收一次）', rc == 5, rc, tail(o, 1))
# 後登錄的組：#2＝1216 竄改（驗收 FAIL）、#3＝含息檔前推區段 ×0.9（驗收 PASS）→ 仍選 #1
rc2, o2 = reg(C_1216, E_BASE, G1, S1, '組2：1216 竄改'); commit(G1, S1)
rc3, o3 = accr(C_1216, E_BASE, G1, S1); commit(G1, S1)
rc4, o4 = reg(C_PAD, E_X090, G1, S1, '組3：含息檔前推區段 ×0.9'); commit(G1, S1)
rc5, o5 = accr(C_PAD, E_X090, G1, S1); commit(G1, S1)
rc, ls, d = gate(G1, S1)
led = list(csv.DictReader(open(G1 / 'acceptance_v6_ledger.csv', encoding='utf-8')))
rec('X4h', '三-1 選擇規則', '後登錄組 #2（驗收 FAIL）、#3（驗收 PASS）存在時的選組', '登錄 rc0／驗收 #2 rc1 FAIL、#3 rc1 FAIL（v7：A6）；仍選 #1（先 PASS 者勝、不得被取代）；N4 前推區段 10-23～10-30 與快照一致',
    (rc2, rc3, rc4, rc5) == (0, 1, 0, 1) and ls[:1] == ['SELECTED 1 PASS'], rc,
    f"rc {(rc2, rc3, rc4, rc5)}；ledger {[(r['set_id'], r['status']) for r in led]}；{d}")
rc, ls, d = gate(G1, S1, need='2026-11-02')
rec('X4i', '三-1 選擇規則', '需要 11-02 而所有組只到 10-30', '拒（沒有涵蓋的組）', any(x.startswith('REFUSED') and '沒有涵蓋' in x for x in ls), rc, d)
# 選定後含息檔被原地改動（manifest 不符）
txt = E_BASE.read_text(encoding='utf-8').splitlines()
last = txt[-1].split(','); last[1] = repr(float(last[1]) * 1.01); txt[-1] = ','.join(last)
E_BASE.write_text('\n'.join(txt) + '\n', encoding='utf-8')
rc, ls, d = gate(G1, S1, full=True)
rec('X4j', '5 manifest', '選定組 #1 的含息檔在登錄後被原地改（11-20 ×1.01）', 'v7：閘門 A6（N2 到 11-20／D13 前綴）拒；不得產出',
    'HIST_OK' not in ls and any(x.startswith('REFUSED') and 'A6' in x for x in ls), rc, d)
# ledger 歷史竄改並 commit
lt = (G1 / 'acceptance_v6_ledger.csv').read_text(encoding='utf-8')
lines = lt.splitlines(True)
lines[2] = lines[2].replace(',FAIL,', ',PASS,')
(G1 / 'acceptance_v6_ledger.csv').write_text(''.join(lines), encoding='utf-8')
commit(G1, S1)
rc, ls, d = gate(G1, S1)
rec('X4k', '2 歷史', '把 ledger 中組 #2 的 FAIL 改成 PASS 並 commit', '拒（CSV 不是只追加）', any(x.startswith('REFUSED') and '不是只追加' in x for x in ls), rc, d)
# 偽造 PASS 驗收（另一乾淨資料夾）：組 #1＝1216 竄改快取；手寫 PASS JSON（複製正當 JSON、改 set／manifest）＋ledger，連同 commit
G2 = FX / 'g2'; S2 = FX / 'g2_sim'
rc, o = reg(C_1216, E50, G2, S2, '組1：1216 竄改'); commit(G2, S2)
regrow = list(csv.DictReader(open(G2 / 'inputs_registry_v6.csv', encoding='utf-8')))[0]
J = jload(G1 / 'acceptance_v6_1.json'); J['set_id'] = '1'; J['manifest_sha256'] = regrow['manifest_sha256']; J['panel_cache'] = regrow['panel_cache']
jp = G2 / 'acceptance_v6_1.json'
jp.write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding='utf-8')
L1 = list(csv.DictReader(open(G1 / 'acceptance_v6_ledger.csv', encoding='utf-8')))
row = dict(L1[0]); row.update(set_id='1', json_file=jp.name, json_sha256=sha(jp), manifest_sha256=regrow['manifest_sha256'], status='PASS')
with open(G2 / 'acceptance_v6_ledger.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(L1[0].keys())); w.writeheader(); w.writerow(row)
commit(G2, S2)
rc, ls, d = gate(G2, S2, full=True)
rec('X4l', '3／5 偽造', '偽造組 #1（1216 竄改）的 PASS 驗收 JSON＋ledger（sha 自洽、已 commit）', 'real_gate 通過紀錄核對（SELECTED 1），但閘門重算 ≤10-22 摘要 → 拒',
    rc == 0 and ls[:1] == ['SELECTED 1 PASS'] and 'HIST_OK' not in ls and any(x.startswith('REFUSED') and '歷史資料與參考摘要不同' in x for x in ls), rc, d)

# ============================================================ X5 真實 git 錨點（唯讀）
G5 = FX / 'git_u'; G5.mkdir()
(G5 / 'inputs_registry_v6.csv').write_text('set_id\n1\n', encoding='utf-8')
code = f"""
import subprocess
an = F.GitAnchor(F.FWD)
print('HEAD', an.head_commit[:12], an.prefix)
print('FWD_RECORDS_OK', len(F.check_records(F.FWD, an)))
print('HIST_SPEC_V2', len(an.history('FORWARD_SPEC_v2.txt')))
try:
    an._git('commit', '-m', 'x'); print('WRITE_ALLOWED')
except AssertionError as e:
    print('WRITE_ASSERT', e)
try:
    F.check_records(Path('{G5}'), F.GitAnchor(Path('{G5}'))); print('UNTRACKED_OK')
except F.Refused as e:
    print('UNTRACKED_REFUSED', str(e)[:160])
real = subprocess.run(['git', '-C', '/home/user/-', 'log', '-1', '--format=%H'], capture_output=True, text=True, env={{'PATH': '/usr/bin:/bin'}}).stdout.strip()
print('HEAD_MATCH', an.head_commit == real)
"""
rc, o = fn(code, env={'GIT_DIR': '/nonexistent/fake.git', 'GIT_WORK_TREE': '/tmp', 'GIT_INDEX_FILE': '/tmp/fake_index'})
ls = [x for x in o.splitlines() if x.split(' ')[0] in ('HEAD', 'FWD_RECORDS_OK', 'HIST_SPEC_V2', 'WRITE_ASSERT', 'WRITE_ALLOWED', 'UNTRACKED_OK', 'UNTRACKED_REFUSED', 'HEAD_MATCH')]
d = ' ｜ '.join(ls) or tail(o)
rec('X5a', '2 git', 'GitAnchor(forward/)：核對正式紀錄（GIT_DIR／GIT_WORK_TREE／GIT_INDEX_FILE 設成假值）', '可用、HEAD 為真 repo、forward/ 紀錄核對通過',
    any(x.startswith('FWD_RECORDS_OK') for x in ls) and 'HEAD_MATCH True' in ls, rc, d)
rec('X5b', '2 git', 'GitAnchor 寫入型子指令（commit）', 'AssertionError（只准 show／ls-files／log／diff／status）', any(x.startswith('WRITE_ASSERT') for x in ls), rc, d)
rec('X5c', '2 git', '測試資料夾有未追蹤的 inputs_registry.csv', '拒（未 commit）', any(x.startswith('UNTRACKED_REFUSED') for x in ls), rc, d)
rec('X5d', '2 git', 'history() 讀已 commit 檔（FORWARD_SPEC_v2.txt）', '≥1 版', any(x.startswith('HIST_SPEC_V2') and int(x.split()[1]) >= 1 for x in ls), rc, d)
rc, o = run(PY + ['forward/v7/acceptance_check_v7.py', '--panel-cache', C_PAD, '--e50', E50])
rec('X5e', '2 git', '正式模式驗收（forward/）：v4 程式尚未 commit，或（總監已做進行中快照 commit 時）forward/ 沒有已 commit 的 v4 輸入組登錄',
    'rc5、拒（未 commit／無已 commit 登錄）、forward/ 無新檔', rc == 5 and ('未 commit' in o or '沒有已 commit 的輸入組登錄' in o)
    and not any((FWD / n).exists() for n in ('acceptance_v6_ledger.csv', 'inputs_registry_v6.csv')), rc, tail(o, 1)[:400])
idx_after = (sha(GIT_INDEX), GIT_INDEX.stat().st_mtime_ns)
rec('X5f', '2 git', '.git/index 測前後', 'sha 與 mtime 不變（只讀 git）', idx_after == idx_before, '', f'{idx_before[0][:16]}…／{idx_after[0][:16]}…')

# ============================================================ X6 manifest 類別
R = jload(FX / 'acc_pad.json')
CATS = (('面板 panel_cs', 'panel_cs.npz'), ('面板 innov（實際讀到的檔；本例為補齊副本）', 'innov'), ('面板 e50_ohlc', 'e50_ohlc.csv'), ('0050 含息檔', 'e50_spliced'),
        ('本益比／淨值比／殖利率 per_twse', '/per_twse/'), ('同 per_twse_early', '/per_twse_early/'), ('TWT49U 除權息', '/twt49u/'), ('全額交割 fulldelivery', '/fulldelivery_twse/'),
        ('財報公告日 filing_dates', '/filing_dates/'), ('減資表 twse_reduce', '/twse_reduce/'), ('定存利率 cbc', '/cbc/'), ('財報 fin_long', 'fin_long'),
        ('處置 disposal', 'disposal'), ('月營收 tw_revenue', 'revenue'), ('upstream meta', '/meta/'))
cats = {}
for p in R.get('manifest', {}):
    k = next((nm for nm, pat in CATS if pat in p), '其他：' + Path(p).name)
    cats[k] = cats.get(k, 0) + 1
need = [nm for nm, _ in CATS if nm != 'upstream meta']
rec('X6', '5 manifest', 'acceptance_check_v4 manifest 涵蓋的輸入檔類別', '面板三檔＋含息檔＋本益比／淨值比／殖利率、處置、全額交割、月營收、財報、filing_dates、利率、TWT49U、減資表',
    all(k in cats for k in need) and not any(k.startswith('其他') for k in cats) and len(R.get('manifest', {})) >= 300, '', f"{len(R.get('manifest', {}))} 檔：{cats}")

# ============================================================ 結束核對
fwd_after = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(fwd_before) | set(fwd_after) if fwd_before.get(k) != fwd_after.get(k))
rec('Z', '結束', 'forward/ 頂層檔測前後', '除本程式結束後重產的 CODE_v7.sha256 外，無新增／改動', not chg, '', f'{len(fwd_after)} 檔；改動 {chg}')
shutil.rmtree(SCR)
with open(T3 / 'test_v7_fix_results.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
n = sum(r['passed'] for r in RES)
print(f'\n合計 {n}/{len(RES)} 通過 → {T3 / "test_v7_fix_results.csv"}')
