#!/usr/bin/env python3
"""FWD-05：FWD-03 的 test_v4_nfix.py（MON-54 N1～N15 修正證明）移植到 v6，確認 v4 的修正在 v6 仍成立（test_v4 原檔不改）。v6 刻意的預期改變：
  N1a／N1b 訊息文字改為「tsd 無 0050 有成交列」（D7）；N2c 只改 10-30：v6 的 N2 延到凍結檔最後一日 11-20 → rc4（D1，v4 為 rc0）；N2d load_e50_ref 回傳 3 項；
  N3c 延伸含息檔改為「凍結檔位元組＋追加列」（D13）；N11a 改測 D14 的遮蔽規則（未登錄但不遮蔽模組的 .py 不擋；遮蔽 numpy／pandas／登錄模組名稱的檔、套件資料夾、符號連結擋）；
  N15 條文改查 FORWARD_SPEC_v6 三-5。
以下為 FWD-03 原說明：
FWD-03：MON-54 N1～N9、N11～N15 的逐項「修正證明」（N10 依指示不修，只列殘餘）。
本檔直接證明的項目（子程序呼叫 v4 程式；函式層以 importlib 依明確路徑載入 fwdv6lib）：
  N1  真實 0050 停牌 2025-06-11～17（5 日）通過；漏列而 tsd／OHLC 有 0050 列 → rc4；tsd 尚未涵蓋缺列日 → rc2；連續停牌 6 日 > HALT_CAP 5 → rc4。
  N2  ≤2026-10-22 含息值差 1 ulp／少一列 → rc4；只改 10-22 之後 → N2 通過；參考讀自 git HEAD（非工作目錄）且 sha＝CODE_v4 登記。
  N3  月中漏列（前推區段 11-18；上月 2026-09-15）→ rc4。
  N4  forward_segment_check：凍結快取 10-23～10-30 對真實 tsd 相同；改一檔一值 → 不符；tsd 少 10-30 → NotReady；空區段 → ok。
  N5  可重現性：偽造「FAIL」（JSON、sha、ledger 自洽並 commit，但 FAIL 項目重算不出）→ 閘門拒，不改選後登錄的 PASS 組。
  N9  repo 根寫死；輸出資料夾不在根下 → 拒。
  N11 import_guard：未登錄 .py、含 __init__ 的套件資料夾、符號連結 → 拒；load_module 遇不同路徑的同名模組 → 拒。
  N12 KEYS 含 e50_tr_close／ma200／ret60。
  N13 append_row 對符號連結 → 拒；monthly tracker 為符號連結 → rc5。
  N14 測試 tracker 在 forward/（非 --dry）→ rc5、不建檔。
  N15 SPEC_v4 三-5 機械程序存在；月檢 12-31 休市情境的 N15 註記（mon54_mc_attacks_v4 M09）。
其餘項目引用其他測試檔的結果列（N6 e2e S3、N7 git G03／G03fix、N8 git G04／G05／G16／G17／G18、N9 git G06／G20、N11 git V1／V2fix 與 adv MC18、
N12 mc M04b、N13 git G11／G12、N14 mc M19、N1／N3 mc M02／M03／M05、N2 mc M06、N4 e2e S1／E3、N5 e2e S2 與 fix X4h），彙總到 test_v6_nfix_results.csv。
python3 -I -B -W ignore test_v6_nfix.py > test_v6_nfix_stdout.txt"""
import os, sys, csv, json, shutil, hashlib, subprocess, fnmatch
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd05_nfix_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T4 = FWD / 'test_v6'
OUT = T4 / 'nfix'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd05_nfix')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
CACHE0 = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
TSD = RS / 'raw/tsd_extra/daily'
for d in (OUT, SCR):
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv6lib'] = F; _s.loader.exec_module(F)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FWD0 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
REC_PATS = ('forward_tracker.csv', 'forward_eval_v6_ledger.csv', 'forward_eval_v6_*.json', 'acceptance_v6_ledger.csv', 'acceptance_v6_*.json',
            'inputs_registry_v6.csv', 'inputs_manifest_v6_*.json', 'picks_ledger.csv', 'picks_*.csv', 'tsd_snapshot_v6_*.parquet', 'tsd_revisions_v6.csv')


def rec(n, tid, what, expect, ok, detail, src='本檔'):
    RES.append(dict(item=n, id=tid, source=src, test=what, expect=expect, passed=bool(ok), detail=str(detail).replace('\n', ' ｜ ')[:700]))
    print(f"[{'PASS' if ok else '★FAIL'}] {n} {tid} {what} → {str(detail)[:300]}", flush=True)


def run(args):
    p = subprocess.run([str(a) for a in args], cwd=MIX5, capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip()


def last(o):
    ls = [x for x in o.splitlines() if x.strip()]
    return ls[-1] if ls else ''


def mc(month, e50, *extra, tracker=None):
    tr = tracker or (OUT / 'trk.csv')
    return run(PY + ['forward/v6/monthly_check_v6.py', '--month', month, '--e50', e50, '--tracker', tr, *extra])


e = pd.read_csv(E50, dtype={'date': str, 'adj': str})


def ecopy(name, drop=(), mod=None):
    x = e[~e['date'].isin(drop)].copy()
    if mod:
        x = mod(x)
    p = SCR / name
    x.to_csv(p, index=False)
    return p


def tsd_copy(name, months, drop_rows=None):
    """真實 tsd 指定月份的複本（drop_rows(df) → 要刪的布林遮罩）。"""
    root = SCR / name
    for ym in months:
        y = ym[:4]; (root / y).mkdir(parents=True, exist_ok=True)
        df = pd.read_parquet(TSD / y / f'{ym}.parquet')
        if drop_rows is not None:
            df = df[~drop_rows(df)]
        df.to_parquet(root / y / f'{ym}.parquet', index=False)
    return root


# ================================================================ N1
for m in ('2025-06', '2025-07'):
    rc, o = mc(m, E50, '--dry')
    rec('N1', f'N1a-{m}', f'真實含息檔（HEAD 凍結檔）＋真實 tsd：{m}（視窗含真實停牌 2025-06-11～17）', 'rc0；停牌 5 日 ≤ 上限 5',
        rc == 0 and '停牌（tsd 無 0050 有成交列、OHLC 也無）5 日' in o and '最長連續 5 日' in o, [x for x in o.splitlines() if 'N1/N3' in x][:1] or last(o))
p = ecopy('e_drop_0620.csv', drop=['2025-06-20'])
rc, o = mc('2025-06', p, '--e50-ref', p, '--dry')
rec('N1', 'N1b', '含息檔漏 2025-06-20（tsd 有 0050 當日列）；--e50-ref 指向同檔以隔離 N2', 'rc4（缺漏、不是停牌）', rc == 4 and 'OHLC 檔有 0050 當日列' in o and '不是停牌' in o, last(o))
oh = pd.read_csv(CACHE0 / 'e50_ohlc.csv', dtype=str)
oh = pd.concat([oh, pd.DataFrame([dict(date='2025-06-11', open='184.0', high='185.0', low='183.0', close='184.5')])]).sort_values('date')
OH = SCR / 'ohlc_with_0611.csv'; oh.to_csv(OH, index=False)
rc, o = mc('2025-06', E50, '--ohlc', OH, '--dry')
rec('N1', 'N1c', 'OHLC 檔有 2025-06-11（真實停牌日）列，含息檔無', 'rc4（OHLC 顯示有成交 → 缺漏）', rc == 4 and 'OHLC 檔有 0050 當日列' in o, last(o))
T_NO0618 = tsd_copy('tsd_no0050_0618', ['2025-05', '2025-06', '2025-07'], lambda df: (df['code'].astype(str) == '0050') & (df['date'].astype(str).str[:10] == '2025-06-18'))
p = ecopy('e_drop_0618.csv', drop=['2025-06-18'])
rc, o = mc('2025-06', p, '--e50-ref', p, '--tsd-daily', T_NO0618, '--dry')
rc_c, o_c = mc('2025-06', E50, '--tsd-daily', T_NO0618, '--dry')
rec('N1', 'N1d', 'HALT_CAP：合成 tsd 拿掉 0050 於 06-18 的列、含息檔也漏 06-18 → 連續 6 日無列；對照：含息檔完整（5 日）', 'rc4（6 日 > 上限 5）；對照 rc0',
    rc == 4 and '超過停牌上限 5 日' in o and rc_c == 0, f'{last(o)[:200]}｜對照 rc{rc_c}')
T_NODAY = tsd_copy('tsd_no_0620', ['2025-05', '2025-06', '2025-07'], lambda df: df['date'].astype(str).str[:10] == '2025-06-20')
p = ecopy('e_drop_0620b.csv', drop=['2025-06-20'])
rc, o = mc('2025-06', p, '--e50-ref', p, '--tsd-daily', T_NODAY, '--dry')
rec('N1', 'N1e', 'tsd 尚未涵蓋缺列日（合成 tsd 整天 2025-06-20 無資料）、含息檔漏 06-20', 'rc2（無法確認停牌，等 tsd；不得當停牌）',
    rc == 2 and '無法確認 0050 停牌' in o, last(o))

# ================================================================ N2
def bump(x):
    i = x.index[x['date'] == '2016-03-15'][0]
    v = float(x.loc[i, 'adj']); x.loc[i, 'adj'] = repr(float(np.nextafter(v, np.inf))); return x


p = ecopy('e_ulp_20160315.csv', mod=bump)
rc, o = mc('2026-10', p, '--dry')
rec('N2', 'N2a', '含息檔 2016-03-15 值 +1 ulp（預設參考＝git HEAD 的 e50_spliced.csv）', 'rc4（N2 數值不同）', rc == 4 and 'N2' in o and '數值與凍結' in o, last(o))
p = ecopy('e_drop_20100505.csv', drop=['2010-05-05'])
rc, o = mc('2026-10', p, '--dry')
rec('N2', 'N2b', '含息檔少 2010-05-05 一列', 'rc4（N2 日期不同）', rc == 4 and '日期與凍結' in o, last(o))


def after(x):
    i = x.index[x['date'] == '2026-10-30'][0]; x.loc[i, 'adj'] = repr(float(x.loc[i, 'adj']) * 1.001); return x


p = ecopy('e_mod_1030.csv', mod=after)
rc, o = mc('2026-10', p, '--dry')
rec('N2', 'N2c', '只改 10-22 之後（10-30 ×1.001）', 'v6：rc4（N2 終點延到凍結檔最後一日 2026-11-20，D1）', rc == 4 and '≤2026-11-20' in o and '2026-10-30' in o, last(o)[:200])
ref, _ref_raw, src = F.load_e50_ref()
exp = F.read_code().get('../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv')
an = F.GitAnchor(F.FWD)
rec('N2', 'N2d', 'load_e50_ref 讀 git HEAD 版本（非工作目錄），sha＝CODE_v4 登記', 'HEAD blob sha＝CODE_v4；列數＝5735+ 到 2026-11-20',
    hashlib.sha256(an.head_path(E50)).hexdigest() == exp and str(ref.index[-1].date()) == '2026-11-20', f'{src}；{len(ref)} 列')

# ================================================================ N3
p = ecopy('e_drop_20260915.csv', drop=['2026-09-15'])
rc, o = mc('2026-10', p, '--e50-ref', p, '--dry')
rec('N3', 'N3a', '上月月中漏 2026-09-15（--e50-ref 同檔以隔離 N2）', 'rc4', rc == 4 and '2026-09-15' in o, last(o))
p = ecopy('e_drop_20251210.csv', drop=['2025-12-10'])
rc, o = mc('2026-10', p, '--e50-ref', p, '--dry')
rec('N3', 'N3b', '判斷日前約 200 個交易日漏 2025-12-10（視窗 261 日內）', 'rc4', rc == 4 and '2025-12-10' in o, last(o))
rows = []
for ym in ('2026-11', '2026-12'):
    x = pd.read_parquet(TSD / '2026' / f'{ym}.parquet', columns=['date', 'code', 'close'])
    rows.append(x[x['code'].astype(str) == '0050'])
t = pd.concat(rows); t['date'] = pd.to_datetime(t['date'].astype(str).str[:10]); t = t.set_index('date').sort_index()
ee = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
for d in t.index[t.index > ee.index[-1]]:
    prev = t.index[t.index < d][-1]; ee.loc[d] = ee.iloc[-1] * t.loc[d, 'close'] / t.loc[prev, 'close']
_fz = E50.read_bytes(); _fl = pd.read_csv(E50, parse_dates=['date'])['date'].iloc[-1]
_tail = ''.join(f'{d.date()},{float(v)!r}\n' for d, v in ee.items() if d > _fl).encode()      # v6（D13）：凍結檔位元組＋追加列
(SCR / 'e_ext_1204.csv').write_bytes(_fz + _tail)
(SCR / 'e_ext_1204_no1118.csv').write_bytes(b'\n'.join(l for l in _fz.split(b'\n') if not l.startswith(b'2026-11-18,')) + _tail)
rc0, o0 = mc('2026-11', SCR / 'e_ext_1204.csv', '--dry')
rc, o = mc('2026-11', SCR / 'e_ext_1204_no1118.csv', '--dry')
rec('N3', 'N3c', '前推區段月中漏 2026-11-18（含息檔以 tsd 0050 收盤比延伸到 12-04；預設 N2 參考）；對照：不漏', 'rc4；對照 rc0',
    rc == 4 and '2026-11-18' in o and rc0 == 0, f'{last(o)[:200]}｜對照 rc{rc0}')

# ================================================================ N4
seg = F.forward_segment_check(CACHE0, '2026-10-30')
rec('N4', 'N4a', '凍結快取 10-23～10-30 對真實 tsd 上市日 K', 'ok、4 日、0 不符', seg['ok'] and seg['n_days'] == 4 and seg['n_mismatch'] == 0,
    f"n_days {seg['n_days']}、n_cmp {seg['n_cmp']}、tsd 檔 {[Path(f).name for f, _ in seg['tsd_files']]}")
pc = SCR / 'panel_pert'; pc.mkdir()
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    a = {k: z[k].copy() for k in z.files}
IDX = pd.DatetimeIndex(a['IDX']); j = list(np.asarray(a['COLS']).astype(str)).index('2330')
a['C'][IDX == pd.Timestamp('2026-10-28'), j] *= 1.0001
np.savez(pc / 'panel_cs.npz', **a)
seg = F.forward_segment_check(pc, '2026-10-30')
rec('N4', 'N4b', '面板 2330 於 2026-10-28 收盤 ×1.0001', 'ok False、指出 2330／10-28', (not seg['ok']) and any(m.get('code') == '2330' and m.get('date') == '2026-10-28' for m in seg['mismatch']),
    seg['mismatch'][:2])
T_NO1030 = tsd_copy('tsd_no1030', ['2026-10'], lambda df: df['date'].astype(str).str[:10] == '2026-10-30')
try:
    F.forward_segment_check(CACHE0, '2026-10-30', root=T_NO1030); r_ = 'NO_RAISE'
except F.NotReady as ex:
    r_ = 'NotReady ' + str(ex)[:120]
rec('N4', 'N4c', 'tsd 尚無 10-30', 'NotReady（rc2，等 tsd）', r_.startswith('NotReady'), r_)
seg = F.forward_segment_check(CACHE0, '2026-10-22')
rec('N4', 'N4d', '區段為空（END＝10-22）', 'ok、0 日、不讀 tsd', seg['ok'] and seg['n_days'] == 0 and not seg['tsd_files'], seg)

# ================================================================ N5：偽造「FAIL」（自洽並 commit）但重算不出 → 拒
INN = dict(np.load(CACHE0 / 'innov.npz', allow_pickle=False))
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    PIDX = z['IDX']
extra = len(PIDX) - INN['A'].shape[0]
np.savez_compressed(SCR / 'innov_pad.npz', A=np.vstack([INN['A'], np.zeros((extra, INN['A'].shape[1]), INN['A'].dtype)]), IDX=PIDX, COLS=INN['COLS'],
                    codes=INN['codes'], names=INN['names'])
CP = SCR / 'c_pad'; CP.mkdir()
(CP / 'panel_cs.npz').symlink_to(CACHE0 / 'panel_cs.npz'); (CP / 'e50_ohlc.csv').symlink_to(CACHE0 / 'e50_ohlc.csv'); (CP / 'innov.npz').symlink_to(SCR / 'innov_pad.npz')
E1 = SCR / 'e50_set1.csv'; shutil.copy2(E50, E1)
E2 = SCR / 'e50_set2.csv'; shutil.copy2(E50, E2)
G, S = OUT / 'n5', OUT / 'n5_sim'


def commit():
    S.mkdir(parents=True, exist_ok=True)
    d = S / f'c{len([p for p in S.iterdir() if p.is_dir()]) + 1:04d}'; d.mkdir()
    for p in G.iterdir():
        if p.is_file() and any(fnmatch.fnmatchcase(p.name, x) for x in REC_PATS):
            shutil.copy2(p, d / p.name)


rc1, o1 = run(PY + ['forward/v6/register_inputs_v6.py', '--panel-cache', CP, '--e50', E1, '--out-dir', G, '--anchor-sim', S, '--note', '組1']); commit()
rc2, o2 = run(PY + ['forward/v6/acceptance_check_v6.py', '--panel-cache', CP, '--e50', E1, '--out-dir', G, '--anchor-sim', S, '--skip-b'])
J = json.load(open(G / 'acceptance_v6_1.json', encoding='utf-8'))
st0 = J['status']
J['status'] = 'FAIL'; J['fail_reasons'] = ['A2 載入後陣列不同']; J['A_D']['equal'] = False
(G / 'acceptance_v6_1.json').write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding='utf-8')
L = (G / 'acceptance_v6_ledger.csv').read_text(encoding='utf-8').splitlines()
row = next(csv.DictReader(L)); cols = L[0].split(',')
row.update(status='FAIL', json_sha256=sha(G / 'acceptance_v6_1.json'))
with open(G / 'acceptance_v6_ledger.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerow(row)
commit()
rc3, o3 = run(PY + ['forward/v6/register_inputs_v6.py', '--panel-cache', CP, '--e50', E2, '--out-dir', G, '--anchor-sim', S, '--note', '組2']); commit()
rc4, o4 = run(PY + ['forward/v6/acceptance_check_v6.py', '--panel-cache', CP, '--e50', E2, '--out-dir', G, '--anchor-sim', S, '--skip-b']); commit()
LD = F.load_module('loader_v6')
try:
    r, a_, _, _ = LD.real_gate(G, F.SimAnchor(S, G), pd.Timestamp('2026-10-30'), F.load_hist_ref())
    g = f"SELECTED #{r['set_id']}"
except F.Refused as ex:
    g = 'REFUSED ' + str(ex)
rec('N5', 'N5a', '組 #1 真實驗收 PASS 後，把 JSON 改成 FAIL（A2）、ledger 狀態與 sha 同步改並 commit；組 #2（同資料）驗收 PASS',
    '閘門重算 #1 的 A2 → 相同（重現不了 FAIL）→ 拒，不改選 #2', (rc1, rc2, rc3, rc4) == (0, 0, 0, 0) and st0 == 'PASS' and g.startswith('REFUSED') and '無法重現' in g,
    f'rc {(rc1, rc2, rc3, rc4)}；原狀態 {st0}；{g[:220]}')

# ================================================================ N9
try:
    F.GitAnchor(SCR); r_ = 'NO_RAISE'
except F.Refused as ex:
    r_ = 'REFUSED ' + str(ex)[:150]
rec('N9', 'N9a', 'GitAnchor：輸出資料夾不在寫死的 repo 根 /home/user/- 之下', '拒', F.REPO_ROOT == Path('/home/user/-') and r_.startswith('REFUSED'), r_)

# ================================================================ N11
GD = SCR / 'guard'; GD.mkdir()
(GD / 'x_unreg.py').write_text('x = 1\n')                                   # 不遮蔽任何模組 → v6 不擋（D14）
(GD / 'numpy.py').write_text('x = 1\n')                                     # 遮蔽 numpy → 擋
(GD / 'pandas').mkdir(); (GD / 'pandas' / '__init__.py').write_text('')        # 套件資料夾遮蔽 pandas → 擋
(GD / 'mix05lib.py').symlink_to(FWD / 'v6' / 'fwdv6lib.py')                  # 符號連結、遮蔽登錄模組 → 擋
out11 = []
_gd = F.GUARD_DIRS
try:
    F.GUARD_DIRS = (GD,)
    try:
        F.import_guard(); out11.append('PASS')
    except F.Refused as ex:
        out11.append(str(ex))
finally:
    F.GUARD_DIRS = _gd
msg = out11[0]
rec('N11', 'N11a', 'import_guard（函式層，GUARD_DIRS 指向示範資料夾）：x_unreg.py（不遮蔽）、numpy.py、套件資料夾 pandas/、符號連結 mix05lib.py', 'v6（D14）：拒，列出後三者、不列 x_unreg.py',
    'numpy.py' in msg and '套件資料夾 pandas/' in msg and 'mix05lib.py' in msg and 'x_unreg' not in msg, msg[:400])
fake = SCR / 'fake_loader'; fake.mkdir(); (fake / 'loader_v4.py').write_text('X = 1\n')
code = (f"import sys, importlib.util; sys.pycache_prefix='/nonexistent/x'\n"
        f"s = importlib.util.spec_from_file_location('loader_v6', '{fake / 'loader_v4.py'}'); m = importlib.util.module_from_spec(s); sys.modules['loader_v6'] = m; s.loader.exec_module(m)\n"
        f"s2 = importlib.util.spec_from_file_location('fwdv6lib', '{FWD / 'v6' / 'fwdv6lib.py'}'); F = importlib.util.module_from_spec(s2); sys.modules['fwdv6lib'] = F; s2.loader.exec_module(F)\n"
        "try:\n    F.load_module('loader_v6'); print('LOADED')\nexcept F.Refused as e:\n    print('REFUSED', e)\n")
rc, o = run(PY + ['-c', code])
rec('N11', 'N11b', 'sys.modules 先放同名假 loader_v4 → load_module', '拒（路徑不是登錄路徑）', 'REFUSED' in o and 'LOADED' not in o, last(o)[:200])
rc, o = run(PY + [FWD / 'v6' / 'monthly_check_v6.py', '--help'])
rec('N11', 'N11c', '-I 模式下直接執行 v4 程式（腳本資料夾不在 sys.path）', 'rc0（全部以明確路徑載入）', rc == 0, (o.splitlines() or [''])[0][:120])

# ================================================================ N12／N13／N14／N15
mcsrc = (FWD / 'v6' / 'monthly_check_v6.py').read_text(encoding='utf-8')
rec('N12', 'N12a', 'monthly_check_v4 KEYS', "含 'e50_tr_close', 'ma200', 'ret60'", "'e50_tr_close', 'ma200', 'ret60'" in mcsrc.split('KEYS = ')[1].split('\n')[0],
    mcsrc.split('KEYS = ')[1].split('\n')[0][:160])
tgt = SCR / 'real.csv'; tgt.write_text('a,b\n1,2\n'); ln = SCR / 'link.csv'; ln.symlink_to(tgt)
try:
    F.append_row(ln, ['a', 'b'], dict(a=3, b=4)); r_ = 'APPENDED'
except F.Refused as ex:
    r_ = 'REFUSED ' + str(ex)[:120]
rc, o = mc('2026-10', E50, '--dry', tracker=ln)
rec('N13', 'N13a', 'append_row 對符號連結；monthly tracker 為符號連結', '拒；rc5；目標檔不變', r_.startswith('REFUSED') and rc == 5 and tgt.read_text() == 'a,b\n1,2\n',
    f'{r_}｜monthly rc{rc}：{last(o)[:100]}')
probe = FWD / 'fwd05_n14_probe.csv'
rc, o = mc('2026-10', E50, tracker=probe)
rec('N14', 'N14a', '測試 tracker 放 forward/ 頂層（非 --dry、真實資料可寫）', 'rc5、不建檔', rc == 5 and not probe.exists(), last(o)[:160])
spec = FWD / 'FORWARD_SPEC_v6.txt'
txt = spec.read_text(encoding='utf-8') if spec.exists() else ''
rec('N15', 'N15a', 'FORWARD_SPEC_v6 三-5（12-31 為市場休市日時的機械程序）', '條文存在、含「不得以其他日期替代」「counted」「ERRATA」「PREREG 增補」',
    '三-5' in txt and '不得以其他日期替代' in txt and 'counted' in txt and 'ERRATA' in txt and 'PREREG 增補' in txt, f'SPEC 存在 {spec.exists()}；長 {len(txt)}')

# ================================================================ 引用其他測試檔結果
def load(p, key, okcol, okval=True):
    p = T4 / p
    if not p.exists():
        return {}
    out = {}
    for r in csv.DictReader(open(p, encoding='utf-8')):
        v = r[okcol]
        out[r[key]] = (v == 'True') if okval is True else (v == 'False')
    return out


GIT = load('mon54_v6/git_results_v6.csv', 'id', 'defect', okval=False)
MC = load('mon54_v6/mc_results_v6.csv', 'id', 'defect', okval=False)
E2E = load('mon54_v6/e2e_results_v6.csv', 'id', 'defect', okval=False)
FIX = load('test_v6_fix_results.csv', 'id', 'passed')
ADV = load('test_v6_adv_results.csv', 'id', 'defended')
REFS = [('N1', MC, 'mc', ['M02', 'M03']), ('N1', E2E, 'e2e', ['E1']), ('N2', MC, 'mc', ['M06']), ('N3', MC, 'mc', ['M05']),
        ('N4', E2E, 'e2e', ['S1', 'E3']), ('N5', E2E, 'e2e', ['S2']), ('N5', FIX, 'fix', ['X4h', 'X4l']), ('N6', E2E, 'e2e', ['S3']),
        ('N7', GIT, 'git', ['G03', 'G03fix']), ('N8', GIT, 'git', ['G04', 'G05', 'G16', 'G16b', 'G17', 'G18']), ('N9', GIT, 'git', ['G06', 'G14', 'G20']),
        ('N11', GIT, 'git', ['V1:monthly_check_v6.py', 'V1:picks_snapshot_v6.py', 'V1:forward_eval_v6.py', 'V1:acceptance_check_v6.py', 'V1:register_inputs_v6.py', 'V2fix']),
        ('N11', ADV, 'adv', ['MC08', 'MC08b', 'MC18']), ('N12', MC, 'mc', ['M04b']), ('N13', GIT, 'git', ['G11', 'G12']), ('N14', MC, 'mc', ['M19']),
        ('N15', MC, 'mc', ['M09'])]
for n, dct, nm, ids in REFS:
    for i in ids:
        rec(n, i, f'引用 {nm} 測試 {i}', '已防住／通過', dct.get(i) is True, f'{nm}:{i}={dct.get(i)}', src=nm)

FWD1 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', 'Z', 'forward/ 頂層檔測前後 sha＋mtime', '無新增／改動', not chg, f'{len(FWD1)} 檔；改動 {chg}')
with open(T4 / 'test_v6_nfix_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
shutil.rmtree(SCR)
n = sum(r['passed'] for r in RES)
print(f'\n合計 {n}/{len(RES)} 通過 → {T4 / "test_v6_nfix_results.csv"}')
