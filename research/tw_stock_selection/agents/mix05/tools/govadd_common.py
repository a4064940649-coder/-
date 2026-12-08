#!/usr/bin/env python3
"""MIX-05 治理標準附帶報告工具共用層（T1、T2、T4 共用）。
規格：agents/mix05/GOV_ADDENDUM_PREREG.txt v2.2（定版 sha256 8a3b32d361e77841b8237d6d7b51ced46e2a82cf495063acff89795e085ea67b，D-050）；
S6 口徑依 DECISIONS D-051（以「口徑 B」N＝14 為準，N＝2 只報告，「口徑 A」全帳並列揭露）。
本檔只定義常數、檢查與寫檔防護；不讀任何前推序列、不連網、不呼叫 git 寫入指令。一律 python3 -I -B 執行。

MON-A2 三點提醒（D-050）在本層的落點：
  N2-1 real_gate 組號核對      → check_gate_set()（T1 呼叫；不符＝未完成（序列不一致））
  N2-2 舊版 benchlib 報錯       → load_benchlib()／check_judge_versions()（sha 不是第 1.4 節所列 v1.5 與 v1.4／v1.3／v1.2 底線即 BenchVersionError）
  N2-3 BenchInputError 優先順序 → classify_bench_error()（8.1(b) 特定訊息優先＝樣本不足；其餘 BenchInputError＝未完成（輸入不符））
"""
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import pkgutil
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# ================================================================ 路徑（寫死；正式輸出資料夾只有一個）
REPO = Path('/home/user/-')
RS = REPO / 'research' / 'tw_stock_selection'
MIX5 = RS / 'agents' / 'mix05'
FWD = MIX5 / 'forward'
GOVADD = MIX5 / 'gov_addendum'          # 0.2(1)：本報告與其工具只寫此資料夾
NAV_HIST = MIX5 / 'nav_hist.csv.gz'      # 5.3 D-020 配套欄（只在 2027-12-31 報告讀）
BENCH_DIR = RS / 'benchmark'
GOV_DIR = RS / 'governance'
TOOLS = Path(__file__).resolve().parent

ADDENDUM = MIX5 / 'GOV_ADDENDUM_PREREG.txt'
ADDENDUM_SHA = '8a3b32d361e77841b8237d6d7b51ced46e2a82cf495063acff89795e085ea67b'

# ================================================================ 第三～六節寫死的參數
EVAL_DATES = ('2027-12-31', '2028-12-31', '2029-12-31', '2030-12-31')      # 6.1
INTERIM_DATE = '2027-12-31'
CELLS = ('M3', 'M4')                                                         # 3.1
DECLS = ('TRAIN', 'PRE')                                                     # 4.1
SIGMA_STAR = {                                                               # 4.1（float64 repr，逐字）
    ('M3', 'TRAIN'): 0.15859703531989602, ('M3', 'PRE'): 0.1673450263083397,
    ('M4', 'TRAIN'): 0.24121800427210255, ('M4', 'PRE'): 0.22426143186981407,
}
TRAIN_START = '2007-12-31'                                                   # 4.2
TRAIN_END = {'TRAIN': '2016-12-30', 'PRE': '2026-10-22'}                     # 4.2 TE_k
STRATEGY_CODE = {'M3': 'MIX05-M3', 'M4': 'MIX05-M4'}                         # 4.2
BENCH_KEYS = ('BVOL', 'B0050', 'BVOL_REF')
BENCH_FILE_CODE = {'BVOL': 'BVOL', 'B0050': 'B0050', 'BVOL_REF': 'BVOLREF'}  # 5.1(c) 檔名代號
V_ANN = 3.48997654194804                                                     # 4.4(c)
V_PER = 0.013849113261698572                                                 # 4.4(c) 每期＝V_ann／252
ANN = 252
N_B, N_B_SENS = 14, 2                                                        # 4.4(b)；D-051 以 N＝14 為準
N_HIST, N_PREREG = 4766, 4759                                                # 4.4(a) 只報告
N_FAMILY = 2                                                                 # 5.1(e) N_missing＝max(N−2, N_upper−2)
DSR_THRESHOLD = 0.95                                                         # 4.4(d)
ALPHA = 0.05
SPA_B, SPA_SEED, SPA_MULTS = 10000, 20261231, (0.5, 1.0, 2.0)                # 4.5
SPA_T_CONSERVATIVE = 1000                                                    # 4.5：T＜1,000 取 max(p_c, p_u)
S_TH = dict(S1=0.06, S2=-0.20, S3_WORST=-0.10, S4=0.80, S5=0.8)              # 4.6
E1_MIN_DAYS = 400                                                            # 8.1(a)
S4_MIN_WINDOWS = 12                                                          # 5.2 S4
SAMPLE_ERR_MSG = '評估窗內策略資料過少'                                      # 8.1(b)：benchlib.judge 的特定訊息
EXT_ORIG_END = '2026-11-20'                                                  # 7.2：延伸交易日須與引擎 IDX 在 (2026-11-20, oos_end] 逐日相同
MANIFEST_DEADLINE_TD = 10                                                    # T4：評估日後 10 個交易日內交付
REPORT_DEADLINE_TD = 20                                                      # 6.2

SUMMARY_HEADER = '治理標準附帶報告（只報告，不構成 MIX-05 判定；MIX-05 判定以 PREREG 第七節為準）'
S6_RULING = 'S6 以口徑 B（D-020 替代口徑，N＝14）為準（D-051 產品擁有者裁決）；N＝2 只報告；口徑 A（全帳 N 與 N_upper）並列揭露'

# 5.5 狀態值封閉清單
ST_PASS = '達標'
ST_FAIL = '未達標'
ST_PROV = '暫定'
ST_INTERIM = '中期只描述'
ST_SAMPLE = '無法評估（樣本不足）'
ST_NUMERIC = '無法評估（數值）'
ST_INC_INPUT = '未完成（輸入不符）'
ST_INC_SERIES = '未完成（序列不一致）'
ST_UNVERIFIED = '未能驗證'
STATUSES = (ST_PASS, ST_FAIL, ST_PROV, ST_INTERIM, ST_SAMPLE, ST_NUMERIC, ST_INC_INPUT, ST_INC_SERIES, ST_UNVERIFIED)

# ================================================================ 第一節逐字引用的凍結檔（0.2(1)：執行前後逐一相同）
LOCKS = {
    # 1.1
    'agents/mix05/PREREG.txt': '57ded5cacd560ca64f2fdbd6712470f5fdf1c894c43a1625407a6fa5b615a5e4',
    'agents/mix05/PREREG.sha256': 'ff57d84715287994acf72a3d3d700a7ddc039467b2a55efd39eb5475ff3fa3b6',
    'agents/mix05/PREREG_N.json': '7cdb6bb462b73b3fea3de4fba2899ecd25ad60639336c5e8e9fb8dc442f2618f',
    # 1.2
    'agents/mix05/CODE.sha256': '6c1cb6ee783377d8f4d67e50c63cc98c66798e7dc5f643f7df00f62a5a7bfd0f',
    'agents/mix05/mix04lib_copy.py': 'fa53e800b3971240a0da7803974b0cdc743e8228eeb8f9c46a4bdcbe5f83bb8e',
    'agents/mix05/mix02_mixlib_copy.py': 'e6b3687d87494eae2d1c2c57f82fefbaf9cea12daf078b0ab142df16b11c7e6d',
    'agents/mix05/mix05lib.py': '211eabf5ae269e50edcd562c3e5794311b246f5c3fa14147c24cd87a5234fa16',
    'agents/mix05/run.py': '91685e546c9e690fccd3f4ece652b0c808f953a24ce9b6f352a3963c2efd40b7',
    'agents/mix05/dryrun_checks.py': 'b3247788e7ad39565840c10cfe101917835af29721b272b61cdf521ce35983d9',
    'agents/mix05/monthly_check.py': '2efd4715dd67785d5bf0aeefc8a20c13281525c1137ed95e68a41607cb7410d0',
    'agents/mix05/forward_eval.py': '7ef5f0b0a3c6cb43baf0443447445e97a5e3acbfcb3c62cbd52637ec8bb799c5',
    # 1.3
    'agents/mix05/forward/FORWARD_SPEC_v5.txt': 'a29a2646b7b874da2def3be6e10b91e3ce50504be07491d5704d2da922b31980',
    'agents/mix05/forward/FORWARD_SPEC_v6.txt': 'dc6765ec9acd353254df7113cd13a58e8133e4f5243e5aec9c62ada8225f5d57',
    'agents/mix05/forward/FORWARD_SPEC_v7.txt': 'c3a378eeabf763cc82f08b8ac2d23b2095892214a91d6fdc89f6ee0067c860ef',
    'agents/mix05/forward/CODE_v5.sha256': '9eed143091fe6388ff5abf62fcc431bcc2cf4b85decf8ec9ae23a842e4b18837',
    'agents/mix05/forward/CODE_v6.sha256': 'da1fda0565c6bdcac6d658db085299c1f35d1340240402fc51ce952799176518',
    'agents/mix05/forward/CODE_v7.sha256': 'dbec619b4443393ca69cd644f32677bb4d930961dfd9c145ee22760111da6f4f',
    'agents/mix05/forward/v7/forward_eval_v7.py': '03e5bfcefa2186012dede1994966fc4be6fc66f5444c9355bb8e7740f1e7c3c1',
    'agents/mix05/forward/v7/loader_v7.py': '273551a82bf04af247be3f68482d4ad92489d989d67b9e22ac7ab012cd44c890',
    'agents/mix05/forward/v7/fwdv7lib.py': '7092212573dbb8be29dd86521a8f4c21408c127010c4b11e457cd448ffb88b3c',
    # 1.4
    'benchmark/BENCHMARK_SPEC.txt': '1ae448eb36980b949d59460f3651dbbd9b9aae46bd92ecae83b6566a8c67c200',
    'benchmark/benchlib.py': '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9',
    'benchmark/benchlib_v14.py': '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900',
    'benchmark/benchlib_v13.py': '2ec9a540648ac4fa8c2e93b5a304cb8b4d9032c77a7fe8697ec9a234e020a62c',
    'benchmark/benchlib_v12.py': '83a95957ea1e83c7c0aeaef8e667a6295af49b076995ec9fdf0519ba0a85fd2e',
    'benchmark/COST_RULES.txt': 'ad927a3bb9f4e27e2c088d002c424a2a33f523e23c94bfc0cc1d0a9b3d6249f3',
    'governance/MULTIPLE_TESTING_SPEC.txt': '9f89103e5531762f438e8052472796a74994d5741213f3e86e429da8e69fbb9b',
    'governance/mtlib.py': '6ff9d4ad8a7a866eed33e19120e42cd69d152ed348b9cc97a6a24a5bb889514b',
    'agents/mix07/SUCCESS_CRITERIA.md': 'af6c42a6e977de9a39b93b4fc425ffd350cc829ec36bf10357b1f01d65f406f5',   # 只核 sha，不讀內容
    'governance/C3_V_VALUES_v11.txt': '8c58cedd076b4998b838d86d9b42bf0f0bbecf83991396c15ae258dae7f80634',
    'governance/MIX05_V_VALUES.txt': '39d951af6923c6a48dd5eba4267d6b6701db400e14143999da72fe663fe9cc32',
    'governance/mix05_v_calc.py': '4fbd5d6f17847d407e92ad8602ca5b499a17cb0723c85339a56a523e734e6144',
    'governance/MIX05_V_VALUES_v11.txt': '1a23a29d06cc190d5eb6880ebca8cd88e1c591e9398068ccfb88165cf77ef209',
    'governance/mix05_v_calc_v11.py': '2bc223f6bf2430786d2968dba5dec9ea287d800a8a711df20fd99514f947a0df',
    'governance/c3_v_calc_v11.py': 'd0acab841a61137f0201a0a01a157f476f399e5e2d5cf372732357915a780ef9',
    'agents/mix05/nav_hist.csv.gz': '33370507efaebca1fac4ebcf09e02857683f1fe345cbcadc6a3623362a5dc7e3',
    # 定版本身（D-050）
    'agents/mix05/GOV_ADDENDUM_PREREG.txt': ADDENDUM_SHA,
}
BENCHLIB_LOCK = {k.split('/')[-1]: v for k, v in LOCKS.items() if k.startswith('benchmark/benchlib')}
MTLIB_LOCK = LOCKS['governance/mtlib.py']


def ledger_paths(eval_date):
    """0.2(1)：執行前後須逐位元相同的帳本與 forward 紀錄（不存在者記 None，前後都須不存在）。"""
    return [FWD / f'forward_eval_v7_{eval_date}.json', FWD / 'forward_eval_v7_ledger.csv', FWD / 'forward_tracker.csv',
            FWD / 'inputs_registry_v6.csv', FWD / 'acceptance_v6_ledger.csv', FWD / 'picks_ledger.csv',
            GOV_DIR / 'trial_registry.csv', GOV_DIR / 'registry_chain.txt']


# ================================================================ 例外與狀態
class GovAddError(Exception):
    """所有附帶報告工具的錯誤基底。status＝5.5 封閉清單中的狀態值。"""
    status = ST_INC_INPUT


class Refused(GovAddError):
    """6.3／0.2 拒跑：不寫任何報告檔（與「未完成」不同：拒跑代表條件未到，不是報告結果）。"""
    status = None


class IncompleteInput(GovAddError):
    """8.4 未完成（輸入不符）。"""
    status = ST_INC_INPUT


class IncompleteSeries(GovAddError):
    """8.4 未完成（序列不一致）。"""
    status = ST_INC_SERIES


class BenchVersionError(IncompleteInput):
    """MON-A2 N2-2：benchlib（或其底線、mtlib）不是第 1.4 節鎖定的版本。視同「未完成（輸入不符）」，不得以舊版產生任何數字。"""


def classify_bench_error(exc):
    """MON-A2 N2-3：benchlib 例外 → (狀態, 訊息)。
    8.1(b) 的特定訊息（judge 因「評估窗內策略資料過少」報錯）優先 → 無法評估（樣本不足）；
    其他任何 BenchInputError（日期不一致、延伸資料檢查失敗、停牌未列、rf 缺值等）→ 未完成（輸入不符）（8.4）；
    非 BenchInputError 的例外（含 AssertionError，例如基期不是交易日）同樣 fail-closed → 未完成（輸入不符），並保留型別與訊息。
    比對只認完全相同的訊息，或 v1.5 judge 把 v1.4 底線同一訊息包裝後的固定格式；不以子字串模糊比對（避免其他錯誤夾帶此字樣而改判樣本不足）。"""
    msg = str(exc)
    name = type(exc).__name__
    if name == 'BenchInputError':
        if msg == SAMPLE_ERR_MSG or msg == f'v1.4 底線無法執行（BenchInputError: {SAMPLE_ERR_MSG}）':
            return ST_SAMPLE, msg
        return ST_INC_INPUT, f'BenchInputError：{msg}'
    if isinstance(exc, BenchVersionError):
        return ST_INC_INPUT, f'BenchVersionError：{msg}'
    return ST_INC_INPUT, f'{name}：{msg}'


# ================================================================ sha 與鎖
def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def check_locks(root=RS, locks=None):
    """回傳不符清單 [(相對路徑, 實測 sha 或 None, 登記 sha)]。"""
    bad = []
    for rel, want in (locks or LOCKS).items():
        p = Path(root) / rel
        got = sha_file(p) if p.is_file() else None
        if got != want:
            bad.append((rel, got, want))
    return bad


def snapshot(paths):
    return {str(p): (sha_file(p) if Path(p).is_file() else None) for p in paths}


def diff_snapshot(a, b):
    return [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def utc_now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


# ================================================================ benchlib／mtlib 載入（版本鎖，MON-A2 N2-2）
def _load_by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    try:
        spec.loader.exec_module(m)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return m


def load_benchlib(bench_dir=BENCH_DIR, lock=None):
    """以明確路徑載入 benchlib（v1.5）。載入前逐檔核 sha：benchlib.py 須＝v1.5（063fab08…），底線 benchlib_v14／v13／v12 須＝第 1.4 節所列；
    任一不符（例如把舊版 v1.4 放成 benchlib.py、或底線被換）→ BenchVersionError，不載入。已載入的同名模組若路徑或 sha 不同也報錯。"""
    lock = dict(lock or BENCHLIB_LOCK)
    d = Path(bench_dir)
    bad = []
    for fn, want in sorted(lock.items()):
        p = d / fn
        got = sha_file(p) if p.is_file() else None
        if got != want:
            bad.append(f'{fn}：實測 {str(got)[:16]}…，鎖定 {want[:16]}…')
    if bad:
        raise BenchVersionError('benchlib 版本不符第 1.4 節版本鎖（v1.5＋v1.4／v1.3／v1.2 底線；舊版或未登記版本一律拒用）：' + '；'.join(bad))
    p = (d / 'benchlib.py').resolve()
    m = sys.modules.get('benchlib')
    if m is not None:
        if Path(getattr(m, '__file__', '') or '').resolve() != p or sha_file(p) != lock['benchlib.py']:
            raise BenchVersionError(f'已載入的 benchlib 來自 {getattr(m, "__file__", None)}，不是鎖定的 {p}')
    else:
        m = _load_by_path('benchlib', p)
    if getattr(m, '_FROZEN', {}) != {'v1.4': 'benchlib_v14.py', 'v1.3': 'benchlib_v13.py', 'v1.2': 'benchlib_v12.py'}:
        raise BenchVersionError('benchlib 的底線對照表不是 v1.5 版（_FROZEN）')
    return m


def check_judge_versions(out, lock=None):
    """judge 輸出層再核一次（防執行中被換檔）：spec_version＝v1.5、sha256 欄的四個 benchlib 檔＝版本鎖、底線 v1.4／v1.3／v1.2 都有輸出。"""
    lock = dict(lock or BENCHLIB_LOCK)
    bad = []
    if out.get('spec_version') != 'v1.5':
        bad.append(f'spec_version＝{out.get("spec_version")!r}（須 v1.5）')
    sh = out.get('sha256') or {}
    for fn, want in lock.items():
        if sh.get(fn) != want:
            bad.append(f'judge 記錄的 {fn} sha {str(sh.get(fn))[:16]}… ≠ 鎖定 {want[:16]}…')
    fl = out.get('floors') or {}
    for tag in ('v1.4', 'v1.3', 'v1.2'):
        if tag not in fl:
            bad.append(f'底線 {tag} 未執行')
    if bad:
        raise BenchVersionError('judge 輸出版本核對不符：' + '；'.join(bad))


def load_mtlib(gov_dir=GOV_DIR, want=MTLIB_LOCK):
    p = (Path(gov_dir) / 'mtlib.py').resolve()
    got = sha_file(p) if p.is_file() else None
    if got != want:
        raise BenchVersionError(f'mtlib.py sha {str(got)[:16]}… ≠ 第 1.4 節鎖定 {want[:16]}…（MT_SPEC v1.3）')
    m = sys.modules.get('mtlib')
    if m is not None:
        if Path(getattr(m, '__file__', '') or '').resolve() != p:
            raise BenchVersionError(f'已載入的 mtlib 來自 {getattr(m, "__file__", None)}')
        return m
    return _load_by_path('mtlib', p)


# ================================================================ 輸入組核對（MON-A2 N2-1）
def check_gate_set(set_row, json_inputs):
    """3.2：G_D＝forward_eval_v7_<E>.json 的 inputs（set_id、manifest_sha256）。real_gate 依登錄順序重新選組；若事後有新組登錄或驗收紀錄改變，
    可能選到別組 → 組號或 manifest sha 不同即「未完成（序列不一致）」（fail-closed），不得改用 real_gate 選到的組。"""
    if not isinstance(json_inputs, dict):
        raise IncompleteSeries('JSON 沒有 inputs（無法確認 G_D）')
    want_id, want_m = str(json_inputs.get('set_id', '')), str(json_inputs.get('manifest_sha256', ''))
    got_id, got_m = str(set_row.get('set_id', '')), str(set_row.get('manifest_sha256', ''))
    if not want_id or not want_m:
        raise IncompleteSeries(f'JSON inputs 缺 set_id 或 manifest_sha256（{json_inputs!r:.200}）')
    if got_id != want_id or got_m != want_m:
        raise IncompleteSeries(f'real_gate 選到輸入組 #{got_id}（manifest {got_m[:16]}…），與 forward_eval_v7 JSON 的 G_D #{want_id}'
                               f'（{want_m[:16]}…）不同；依 3.2 只能用 G_D，不得改組（MON-A2 N2-1）')
    return dict(set_id=got_id, manifest_sha256=got_m)


# ================================================================ 浮點逐值相等（0.2(3)）
def f64_equal(a, b):
    """float64 逐值相等；兩邊都是 NaN 視為相等（JSON 以 NaN 記錄時）。int 與 float 不混用。"""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if math.isnan(fa) and math.isnan(fb):
        return True
    return fa == fb


# ================================================================ 寫檔防護（0.2(1)、A-N4）
_IMPORTABLE = tuple(sorted(set(importlib.machinery.all_suffixes()) | {'.pyc', '.pyo', '.pyw', '.so', '.pyd'}))


def _shadow_names():
    names = set(sys.stdlib_module_names) | set(sys.builtin_module_names)
    names |= {m.name for m in pkgutil.iter_modules([x for x in sys.path if x])}
    names |= {'fwdv7lib', 'loader_v7', 'mix05lib', 'mix04lib_copy', 'mix02_mixlib_copy', 'forward_eval', 'swinglib', 'cslib', 'longlib',
              'benchlib', 'mtlib', 'gov03_registry', 'forward_eval_v7', 'monthly_check_v7', 'picks_snapshot_v7', 'acceptance_check_v7',
              'register_inputs_v7'}
    return names


class OutDir:
    """附帶報告唯一可寫的位置。official＝True 時只接受 agents/mix05/gov_addendum/（正式）；測試用 official＝False 時資料夾名稱也必須是 gov_addendum，
    且不得位於 agents/mix05/ 之下（避免測試檔混入正式資料夾）。只新建、不覆寫；只追加的檔用 append_line。
    A-N4：不得建立 __init__.py、任何可 import 副檔名的檔，或與可 import 模組同名的檔／資料夾（以免觸發 forward/v7 import_guard）。"""

    def __init__(self, root, official):
        self.root = Path(os.path.realpath(root))
        self.official = bool(official)
        if self.root.name != 'gov_addendum':
            raise Refused(f'輸出資料夾名稱必須是 gov_addendum（{self.root}）')
        inside_mix5 = str(self.root).startswith(os.path.realpath(MIX5) + os.sep)
        if self.official and self.root != Path(os.path.realpath(GOVADD)):
            raise Refused(f'正式模式只准寫 {GOVADD}')
        if not self.official and inside_mix5:
            raise Refused('測試／合成模式不得寫到 agents/mix05/ 之下（正式資料夾只供真實報告）')
        self.written = []

    def _path(self, rel):
        rel = Path(rel)
        if rel.is_absolute() or '..' in rel.parts:
            raise Refused(f'只接受 gov_addendum 內的相對路徑：{rel}')
        sn = _shadow_names()
        for part in rel.parts:
            stem = part.split('.')[0]
            if part.startswith('__init__') or part.endswith(_IMPORTABLE) or stem in sn:
                raise Refused(f'A-N4：檔名／資料夾名 {part!r} 可能被 import（或遮蔽可 import 的模組），不得建立')
        p = self.root / rel
        rp = Path(os.path.abspath(p))
        rp.relative_to(Path(os.path.abspath(self.root)))
        return p

    def exists(self, rel):
        return self._path(rel).exists()

    def write_new(self, rel, data):
        p = self._path(rel)
        if p.exists():
            raise Refused(f'{p} 已存在：附帶報告檔只新建、不覆寫')
        p.parent.mkdir(parents=True, exist_ok=True)
        b = data.encode('utf-8') if isinstance(data, str) else bytes(data)
        with open(p, 'xb') as f:
            f.write(b)
        self.written.append(str(p))
        return sha_bytes(b)

    def append_line(self, rel, line, header=None):
        p = self._path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        old = p.read_bytes() if p.exists() else b''
        if old and not old.endswith(b'\n'):
            raise Refused(f'{p} 結尾不是換行（只追加檔被改動？）')
        add = ''
        if not old and header:
            add += header.rstrip('\n') + '\n'
        add += line.rstrip('\n') + '\n'
        with open(p, 'ab') as f:
            f.write(add.encode('utf-8'))
        self.written.append(str(p))
        return sha_file(p)

    def read_text(self, rel):
        p = self._path(rel)
        return p.read_text(encoding='utf-8') if p.exists() else None


def dumps(obj):
    """JSON 輸出（NaN 照記，與 benchlib.judge_json 一致；numpy 型別轉原生）。"""
    def conv(o):
        try:
            import numpy as np
            if isinstance(o, np.bool_):
                return bool(o)
            if isinstance(o, (np.floating, np.integer)):
                return o.item()
            if isinstance(o, np.ndarray):
                return o.tolist()
        except ImportError:
            pass
        if hasattr(o, 'isoformat'):
            return str(o)[:10]
        return str(o)
    return json.dumps(obj, ensure_ascii=False, indent=1, default=conv, allow_nan=True, sort_keys=False)


# ================================================================ FREEZE_GOVADD.txt（3.4，只追加）
FREEZE_NAME = 'FREEZE_GOVADD.txt'
FREEZE_COLS = ['utc', 'eval_date', 'cell', 'strategy_start', 'end', 'n', 'series_sha256', 'set_id', 'manifest_sha256', 'code_sha256']


def parse_freeze(text):
    if not text:
        return []
    rows = list(csv.DictReader(io.StringIO(text), delimiter='\t'))
    for r in rows:
        if list(r.keys()) != FREEZE_COLS:
            raise IncompleteSeries(f'{FREEZE_NAME} 欄名不符：{list(r.keys())}')
    return rows


def freeze_line(row):
    return '\t'.join(str(row[c]) for c in FREEZE_COLS)


# ================================================================ git（唯讀；0.2(2)、6.3）
# D-064：本 repo 的遠端只有這條分支；主線固定為此 ref，不遞補。
MAINLINE_BRANCH = 'claude/trusting-thompson-f9wa47'
MAINLINE_REF = 'refs/remotes/origin/' + MAINLINE_BRANCH
# D-065 阻擋 1 修法 1：真正的遠端（固定常數，隨本檔納入 CODE_GOVADD）。執行前以 git ls-remote 唯讀查詢其研究分支，須＝本機 MAINLINE_REF。
REMOTE_URL = 'https://github.com/a4064940649-coder/-'
ORIGIN_CONFIGURED = object()        # 僅供暫存測試 repo：以該 repo 自己的 remote.origin.url（本機 bare origin）為遠端
_NET_ENV = ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'NO_PROXY', 'no_proxy', 'GIT_SSL_CAINFO', 'SSL_CERT_FILE', 'CURL_CA_BUNDLE')


def _git_env(net=False):
    """git 一律在乾淨環境執行：不讀系統與使用者全域設定（GIT_CONFIG_GLOBAL＝/dev/null，D-065），不帶 GIT_CONFIG_COUNT 等環境設定。
    net＝True（只用於 ls-remote）時另帶代理與 CA 環境變數。"""
    env = dict(PATH='/usr/bin:/bin', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', HOME='/nonexistent', LC_ALL='C',
               GIT_TERMINAL_PROMPT='0')
    if net:
        env.update({k: os.environ[k] for k in _NET_ENV if k in os.environ})
    return env


def default_ls_remote(git_bin, url, ref, timeout=60):
    """唯讀：git ls-remote <url> <ref> → commit；查不到、逾時、無網路 → None。
    D-066：在新建的空暫存目錄執行，GIT_DIR＝/nonexistent、GIT_CEILING_DIRECTORIES＝暫存目錄的上層——不讀任何 repo 的設定
    （執行者 cd 到自建 repo 設 insteadOf 也無效）；全域與系統設定本來就不讀。"""
    tmp = tempfile.mkdtemp(prefix='govadd_lsremote_')
    env = _git_env(net=True)
    env.update(GIT_DIR='/nonexistent', GIT_CEILING_DIRECTORIES=os.path.dirname(tmp))
    try:
        r = subprocess.run([git_bin, 'ls-remote', '--', url, ref], capture_output=True, env=env, timeout=timeout, cwd=tmp)
    except (subprocess.TimeoutExpired, OSError):
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        return None
    hits = [ln.split('\t') for ln in r.stdout.decode('utf-8', 'replace').splitlines() if ln.strip()]
    hits = [h[0] for h in hits if len(h) == 2 and h[1] == ref and re.fullmatch(r'[0-9a-f]{40}', h[0])]
    return hits[0] if len(hits) == 1 else None


def norm_url(u):
    """D-066 重要 2：URL 比對前正規化——去前後空白、結尾的「/」與一個「.git」（https://github.com/x/- 與 …/-.git 視為相同）。"""
    u = (u or '').strip().rstrip('/')
    return u[:-4] if u.endswith('.git') else u


class GitRepo:
    """只用讀取指令（log、show、rev-parse、merge-base、config --get、ls-remote）。路徑一律相對 repo 根。
    D-065：主線 ref 每次被採信前，先以 ls-remote 向真正的遠端查詢研究分支並比對（本機 update-ref 偽造的主線一律拒跑）。
    remote_url：預設對研究 repo（root＝REPO）為常數 REMOTE_URL；ls_remote：可注入的查詢函式（測試用假 ls-remote，不連網）。"""

    GIT = '/usr/bin/git'

    def __init__(self, root=REPO, remote_url=None, ls_remote=None):
        self.root = Path(root)
        if remote_url is None:
            remote_url = REMOTE_URL if os.path.realpath(self.root) == os.path.realpath(REPO) else ORIGIN_CONFIGURED
        self.remote_url = remote_url
        self._ls_remote = ls_remote or (lambda url, ref: default_ls_remote(self.GIT, url, ref))
        self._verified = None
        self.last_remote = None

    def _run(self, *args, check=True):
        r = subprocess.run([self.GIT, '-C', str(self.root), '-c', 'core.quotePath=false', '-c', 'core.fsmonitor=false', *args],
                           capture_output=True, env=_git_env())
        if check and r.returncode != 0:
            raise Refused(f'git {" ".join(args)} 失敗：{r.stderr.decode("utf-8", "replace")[:300]}')
        return r

    def verify_remote_mainline(self):
        """D-065 阻擋 1 修法 1：無 url.*.insteadOf／pushInsteadOf；remote.origin.url＝常數；ls-remote 查得研究分支 → 回傳遠端 commit。否則 Refused。"""
        r = self._run('config', '--get-regexp', r'^url\..*\.(insteadof|pushinsteadof)$', check=False)
        if r.stdout.strip():
            raise Refused('git 設定有 url.*.insteadOf／pushInsteadOf（可把遠端改指他處；D-065），拒跑')
        r = self._run('config', '--name-only', '--get-regexp', r'^(http\..*|core\.gitproxy)$', check=False)
        if r.stdout.strip():
            raise Refused(f'git 設定有 http.*／core.gitProxy（{r.stdout.decode("utf-8", "replace").split()[:5]}；可改導連線；D-066），拒跑')
        url = self._run('config', '--get', 'remote.origin.url', check=False).stdout.decode('utf-8', 'replace').strip()
        want = url if self.remote_url is ORIGIN_CONFIGURED else self.remote_url
        if not url or norm_url(url) != norm_url(want):
            raise Refused(f'remote.origin.url（{url or "未設定"}）與固定遠端 {want} 不同（D-065），拒跑')
        ref = 'refs/heads/' + MAINLINE_BRANCH
        rc = self._ls_remote(want, ref)
        if not rc:
            raise Refused(f'git ls-remote 查不到遠端 {want} 的 {ref}（無網路、無此分支或遠端拒絕；D-065），拒跑')
        self.last_remote = dict(url=want, ref=ref, commit=rc)
        return rc

    def rel(self, p):
        return str(Path(os.path.abspath(p)).relative_to(self.root))

    def head_blob(self, p):
        r = self._run('show', f'HEAD:{self.rel(p)}', check=False)
        return r.stdout if r.returncode == 0 else None

    def commits_touching(self, p):
        """由新到舊：[(commit, 該 commit 的檔案位元組或 None＝刪除)]"""
        r = self._run('log', '--format=%H', '--full-history', '--', self.rel(p))
        out = []
        for c in r.stdout.decode().split():
            b = self._run('show', f'{c}:{self.rel(p)}', check=False)
            out.append((c, b.stdout if b.returncode == 0 else None))
        return out

    def adding_commit(self, p):
        r = self._run('log', '--format=%H', '--diff-filter=A', '--full-history', '--', self.rel(p))
        cs = r.stdout.decode().split()
        return cs[-1] if cs else None

    def remote_contains(self, commit):
        r = self._run('branch', '-r', '--contains', commit, check=False)
        return [x.strip() for x in r.stdout.decode().splitlines() if x.strip()] if r.returncode == 0 else []

    def head_commit(self):
        return self._run('rev-parse', 'HEAD').stdout.decode().strip()

    def ever_added(self, d, all_refs=False):
        """資料夾 d（不遞迴）中，git 歷史上曾經加入過的檔名（含之後被刪除者）。all_refs＝False 只看 HEAD 歷史；
        True＝D-063 阻擋 2：查所有 ref（git log --all，含 refs/remotes/*），本機 reset 藏不住已推送的檔。"""
        rd = self.rel(d)
        r = self._run('log', *(('--all',) if all_refs else ()), '--format=', '--name-only', '--diff-filter=A', '--full-history', '--', rd)
        out = set()
        for ln in r.stdout.decode('utf-8', 'replace').splitlines():
            q = Path(ln.strip())
            if ln.strip() and str(q.parent) == rd:
                out.add(q.name)
        return sorted(out)

    def ever_added_all(self, d):
        return self.ever_added(d, all_refs=True)

    def ever_touched_all(self, p):
        """D-063 阻擋 1：該路徑是否曾出現在任何 ref 的任何 commit（加入、修改或刪除）。"""
        r = self._run('log', '--all', '--format=%H', '--full-history', '-n', '1', '--', self.rel(p))
        return bool(r.stdout.strip())

    def origin_main(self):
        """D-064：origin 主線＝固定設定 MAINLINE_REF（不遞補 main／master／HEAD）；該 ref 不存在 → None（呼叫端拒跑）。
        D-065：採信前以 ls-remote 比對真正的遠端；不同（本機偽造或未 fetch）→ Refused。同一本機值只查一次。"""
        r = self._run('rev-parse', '--verify', '-q', MAINLINE_REF + '^{commit}', check=False)
        if not (r.returncode == 0 and r.stdout.strip()):
            return None
        local = r.stdout.decode().strip()
        if self._verified != local:
            remote = self.verify_remote_mainline()
            if remote != local:
                raise Refused(f'本機 {MAINLINE_REF}＝{local[:12]} 與遠端研究分支 {remote[:12]} 不同（本機偽造或未 git fetch；D-065），拒跑')
            self._verified = local
        return local

    def is_ancestor(self, a, b):
        for x in (a, b):                              # 不存在的 commit（例如被 force-push 抹掉）→ 不是祖先
            if not x or self._run('cat-file', '-e', f'{x}^{{commit}}', check=False).returncode != 0:
                return False
        r = self._run('merge-base', '--is-ancestor', a, b, check=False)
        if r.returncode not in (0, 1):
            raise Refused(f'git merge-base --is-ancestor 失敗：{r.stderr.decode("utf-8", "replace")[:300]}')
        return r.returncode == 0

    def parallel_since(self, start, tip):
        """D-066 阻擋 1 a：tip 上「不是 start 的祖先、也不是 start 的後代」的 commit（與 START 平行的推送）。
        ＝ rev-list tip ^start 減去 rev-list --ancestry-path start..tip。"""
        a = set(self._run('rev-list', tip, '^' + start).stdout.decode().split())
        b = set(self._run('rev-list', '--ancestry-path', f'{start}..{tip}').stdout.decode().split())
        return sorted(a - b)

    def blob_at(self, commit, p):
        r = self._run('show', f'{commit}:{self.rel(p)}', check=False)
        return r.stdout if r.returncode == 0 else None

    def first_parent(self, commit):
        """D-067 b：commit 的第一個 parent（無 → None）。"""
        r = self._run('rev-parse', '--verify', '-q', f'{commit}^1^{{commit}}', check=False)
        return r.stdout.decode().strip() if r.returncode == 0 and r.stdout.strip() else None

    def history_topo(self, p, tip):
        """D-067 a：tip 歷史中動過 p 的 commit，由舊到新（topo 順序：parent 一定在 child 之前，含平行分支上的 commit）。"""
        r = self._run('log', '--topo-order', '--reverse', '--full-history', '--format=%H', tip, '--', self.rel(p))
        return r.stdout.decode().split()

    def ancestry(self, start, end):
        """D-068 3d：start..end 的 ancestry-path（不含 start、含 end），由舊到新。"""
        return self._run('rev-list', '--ancestry-path', '--topo-order', '--reverse', f'{start}..{end}').stdout.decode().split()

    def parents(self, commit):
        r = self._run('rev-list', '--parents', '-n', '1', commit, check=False)
        return r.stdout.decode().split()[1:] if r.returncode == 0 else []

    def changed_paths(self, commit):
        """commit 相對第一個 parent 改動的路徑（root commit＝全部檔案）。"""
        ps = self.parents(commit)
        args = ('diff', '--name-only', '--no-renames', ps[0], commit) if ps else ('ls-tree', '-r', '--name-only', commit)
        return [x for x in self._run(*args).stdout.decode('utf-8', 'replace').splitlines() if x]

    def commit_exists(self, commit):
        return bool(commit) and self._run('cat-file', '-e', f'{commit}^{{commit}}', check=False).returncode == 0

    def commit_time(self, commit):
        """committer 時間（unix 秒）；不存在 → None。"""
        if not self.commit_exists(commit):
            return None
        return int(self._run('show', '-s', '--format=%ct', commit).stdout.decode().strip())

    def mainline_tip_is(self, commit):
        """D-065 重要 1：origin 主線（已與遠端比對）的最新 commit 是否就是 commit。"""
        return self.origin_main() == commit

    def on_origin_main(self, commit):
        """commit 是否已在 origin 主線上（是 origin 主線的祖先或本身）。"""
        om = self.origin_main()
        return bool(om) and self.is_ancestor(commit, om)


class SimGit:
    """測試用：以 dict 模擬 git（{相對路徑: [(commit, bytes)] 由新到舊}、HEAD 內容、已推送的 commit 集合）。"""

    def __init__(self, root, history=None, pushed=(), origin_is_ancestor=True, removed=None, tip=None):
        self.root = Path(root)
        self.history = {k: list(v) for k, v in (history or {}).items()}
        self.pushed = set(pushed)
        self.origin_is_ancestor = origin_is_ancestor      # 模擬「origin 主線是 HEAD 的祖先」與否（D-063 阻擋 2）
        self.removed = {k: list(v) for k, v in (removed or {}).items()}   # 只在其他 ref（如 origin/main）上、HEAD 看不到的歷史
        self.last_remote = None
        self.tip = tip                     # 主線最新 commit（None＝不模擬）

    def mainline_tip_is(self, commit):
        return self.tip is None or self.tip == commit

    def rel(self, p):
        return str(Path(os.path.abspath(p)).relative_to(self.root))

    def head_blob(self, p):
        h = self.history.get(self.rel(p))
        return h[0][1] if h else None

    def commits_touching(self, p):
        return list(self.history.get(self.rel(p), []))

    def adding_commit(self, p):
        h = self.history.get(self.rel(p))
        return h[-1][0] if h else None

    def remote_contains(self, commit):
        return ['origin/sim'] if commit in self.pushed else []

    def head_commit(self):
        return 'simhead'

    def ever_added(self, d):
        rd = self.rel(d)
        return sorted(Path(k).name for k in self.history if str(Path(k).parent) == rd)

    def ever_added_all(self, d):
        rd = self.rel(d)
        return sorted({Path(k).name for k in (*self.history, *self.removed) if str(Path(k).parent) == rd})

    def ever_touched_all(self, p):
        return bool(self.history.get(self.rel(p)) or self.removed.get(self.rel(p)))

    def origin_main(self):
        return self.tip or 'simorigin'

    def parallel_since(self, start, tip):
        p = getattr(self, 'parallel', [])                # dict＝{start: [平行 commit]}（D-067 重跑測試）；list＝一律
        return list(p.get(start, [])) if isinstance(p, dict) else list(p)

    def verify_remote_mainline(self):
        self.last_remote = dict(url='sim', ref='refs/heads/' + MAINLINE_BRANCH, commit='simorigin')
        return 'simorigin'

    def blob_at(self, commit, p):
        """SimRepo 線性歷史：commit 當時的內容（＝不晚於 commit 的最新版本）。"""
        m = re.fullmatch(r'sim(\d+)', str(commit))
        for c, b in self.history.get(self.rel(p), []):
            if c == commit:
                return b
            n = re.fullmatch(r'sim(\d+)', str(c))
            if m and n and int(n.group(1)) < int(m.group(1)):
                return b
        return None

    def ancestry(self, start, end):
        a, b = re.fullmatch(r'sim(\d+)', str(start)), re.fullmatch(r'sim(\d+)', str(end))
        return [f'sim{k:03d}' for k in range(int(a.group(1)) + 1, int(b.group(1)) + 1)] if a and b else []

    def parents(self, commit):
        fp = self.first_parent(commit)
        return [fp] if fp else []

    def changed_paths(self, commit):
        return sorted(k for k, h in self.history.items() if any(c == commit for c, _ in h))

    def commit_exists(self, commit):
        return bool(re.fullmatch(r'sim(\d+)', str(commit))) or commit in getattr(self, 'times', {})

    def commit_time(self, commit):
        m = re.fullmatch(r'sim(\d+)', str(commit))
        return int(m.group(1)) * 1000 if m else getattr(self, 'times', {}).get(commit)

    def first_parent(self, commit):
        m = re.fullmatch(r'sim(\d+)', str(commit))
        return f'sim{int(m.group(1)) - 1:03d}' if m and int(m.group(1)) > 1 else None

    def history_topo(self, p, tip):
        m = re.fullmatch(r'sim(\d+)', str(tip))
        cs = [c for c, _ in reversed(self.history.get(self.rel(p), []))]
        return [c for c in cs if not m or not re.fullmatch(r'sim(\d+)', c) or int(c[3:]) <= int(m.group(1))]

    def is_ancestor(self, a, b):
        if a == b:
            return True
        if b == 'simhead' and a == self.origin_main():
            return bool(self.origin_is_ancestor)
        m, n = re.fullmatch(r'sim(\d+)', str(a)), re.fullmatch(r'sim(\d+)', str(b))
        if m and n:                                   # SimRepo 的線性歷史：編號小者為祖先
            return a in self.pushed and int(m.group(1)) <= int(n.group(1))
        return a in self.pushed

    def on_origin_main(self, commit):
        return commit in self.pushed


def require_committed_and_pushed(git, path, label):
    """0.2(2)／6.3：檔案「已 commit 且 origin 含該 commit」（git branch -r --contains），且工作目錄內容＝HEAD。回傳 (bytes, commit)。"""
    p = Path(path)
    if not p.is_file():
        raise Refused(f'{label} 不存在：{p}')
    w = p.read_bytes()
    h = git.head_blob(p)
    if h is None:
        raise Refused(f'{label} 尚未 commit（git HEAD 沒有 {p.name}），拒跑')
    if h != w:
        raise Refused(f'{label} 工作目錄內容與 git HEAD 不同，拒跑')
    c = git.adding_commit(p)
    if not c:
        raise Refused(f'{label} 找不到加入該檔的 commit，拒跑')
    hist = git.commits_touching(p)
    if any(b != w for _, b in hist):
        raise Refused(f'{label} 在 git 歷史中被改過或刪過（只准新建一次），拒跑')
    if not git.on_origin_main(c):
        raise Refused(f'{label} 的 commit {c[:12]} 尚未在 origin 主線（不是 origin 主線的祖先），拒跑')
    return w, c


def require_append_only(git, path, label, contains=None):
    """D-062 B1（3.4 只追加檔，如 FREEZE_GOVADD.txt）：工作目錄＝HEAD；git 歷史由舊到新每一版都是下一版的位元組前綴（只追加、未刪改）；
    最後一個改動它的 commit 已在 origin；contains(bytes) 為真（本評估日的凍結列）須出現在某個已推送的 commit 版本中。
    回傳 (bytes, 最後 commit, 版本數)；不符 → Refused。"""
    p = Path(path)
    if not p.is_file():
        raise Refused(f'{label} 不存在：{p}')
    w = p.read_bytes()
    h = git.head_blob(p)
    if h is None:
        raise Refused(f'{label} 尚未 commit，拒跑')
    if h != w:
        raise Refused(f'{label} 工作目錄內容與 git HEAD 不同，拒跑')
    hist = git.commits_touching(p)                      # 由新到舊
    if not hist or hist[0][1] != w:
        raise Refused(f'{label} 的 git 歷史與 HEAD 不一致，拒跑')
    seq = list(reversed(hist))
    for (c0, b0), (c1, b1) in zip(seq, seq[1:]):
        if b0 is None or b1 is None or not b1.startswith(b0):
            raise Refused(f'{label} 不是只追加：commit {str(c1)[:12]} 不是以前一版 {str(c0)[:12]} 為前綴（3.4 只追加；刪改一律拒跑）')
    if not git.on_origin_main(hist[0][0]):
        raise Refused(f'{label} 最後一次修改的 commit {str(hist[0][0])[:12]} 尚未在 origin 主線，拒跑')
    if contains is not None and not any(b is not None and contains(b) and git.on_origin_main(c) for c, b in hist):
        raise Refused(f'{label}：本評估日的凍結列不在任何已推送的 commit 中，拒跑')
    return w, hist[0][0], len(hist)


def require_committed_pushed_mutable(git, path, label):
    """可多次修改的檔（DECISIONS.md）：工作目錄＝HEAD，且最後一個改動它的 commit 已在 origin。回傳 (bytes, commit)；不符丟 Refused。"""
    p = Path(path)
    if not p.is_file():
        raise Refused(f'{label} 不存在：{p}')
    w = p.read_bytes()
    h = git.head_blob(p)
    if h is None or h != w:
        raise Refused(f'{label} 未 commit 或工作目錄內容與 git HEAD 不同')
    hist = git.commits_touching(p)
    if not hist or not git.on_origin_main(hist[0][0]):
        raise Refused(f'{label} 最後一次修改的 commit 尚未在 origin 主線')
    return w, hist[0][0]


# ================================================================ MON 收件檔與核對檔（D-061 Q4、Q5；格式見 tools/README.txt）
HEX64 = re.compile(r'[0-9a-f]{64}')
ISO_UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z')
MON_ID = re.compile(r'MON-[A-Z0-9][A-Z0-9-]*')
RECEIPT_TAG = 'MIX05GOVADD_FREEZE_RECEIPT'
MCHECK_TAG = 'MIX05GOVADD_MANIFEST_CHECK'


# D-062 B2：三種交接檔一律帶版本序號 _v<k>（k＝1, 2, …，不補零），每版只新建一次；舊版全部保留。
def receipt_name(E, k=1):
    return f'FREEZE_RECEIPT_{E}_v{int(k)}.txt'


def manifest_check_name(E, k=1):
    return f'MANIFEST_CHECK_{E}_v{int(k)}.txt'


def manifest_version_name(E, k=1):
    return f'MANIFEST_MIX05GOVADD_{E}_v{int(k)}.json'


VERSIONED = {'receipt': (receipt_name, 'FREEZE_RECEIPT_{E}_v', '.txt'),
             'mcheck': (manifest_check_name, 'MANIFEST_CHECK_{E}_v', '.txt'),
             'manifest': (manifest_version_name, 'MANIFEST_MIX05GOVADD_{E}_v', '.json')}


def version_regex(kind, E):
    _, pre, suf = VERSIONED[kind]
    return re.compile(re.escape(pre.format(E=E)) + r'([1-9][0-9]*)' + re.escape(suf))


def require_head_on_origin(git):
    """D-063 阻擋 2／D-064：origin 主線（固定為 MAINLINE_REF）必須存在且是 HEAD 的祖先（git merge-base --is-ancestor），
    否則本機可 reset 回舊 commit 藏起已推送的新版本或 REPORT → Refused。回傳 (origin 主線 commit, HEAD commit)。"""
    om = git.origin_main()
    if not om:
        raise Refused(f'找不到 origin 主線 {MAINLINE_REF}（D-064 固定設定，不遞補）；請先 git fetch origin，拒跑')
    head = git.head_commit()
    if not git.is_ancestor(om, head):
        raise Refused(f'origin 主線 {str(om)[:12]} 不是 HEAD {str(head)[:12]} 的祖先（本機落後或分岔；請先合併 origin 主線），拒跑')
    return om, head


def file_git_state(git, p):
    """只新建檔的 git 狀態：('pushed', bytes, commit) 或 ('not_pushed', 原因)。
    D-063 阻擋 1：只有「從未進過 git」（任何 ref 的任何 commit 都沒碰過、HEAD 沒有、找不到加入 commit）的檔可以是 not_pushed；
    凡曾進過 git 的版本都必須「已 commit、已在 origin 主線、工作目錄＝HEAD、歷史中未改未刪」，否則 Refused（不得略過、退回較小的 k）。"""
    p = Path(p)
    in_git = git.head_blob(p) is not None or bool(git.adding_commit(p)) or bool(git.commits_touching(p)) or git.ever_touched_all(p)
    if not in_git:
        return ('not_pushed', '從未進過 git（未追蹤）')
    try:
        b, c = require_committed_and_pushed(git, p, p.name)
    except Refused as e:
        raise Refused(f'D-063 阻擋 1：{p.name} 曾進過 git，須已推送且工作目錄＝HEAD：{e}') from e
    return ('pushed', b, c)


def list_versions(git, out, kind, E):
    """列出某評估日某種交接檔的全部版本（工作目錄＋git 所有 ref 曾加入者）。規則：
    origin 主線須是 HEAD 的祖先（D-063 阻擋 2）；任何 ref 曾 commit 的版本必須仍在工作目錄（舊版全部保留）；序號須自 1 連續；
    曾進過 git 的版本須已推送且工作目錄＝HEAD（D-063 阻擋 1）。回傳 [dict(k, file, status, sha256, commit, reason)]（依 k 由小到大）。"""
    require_head_on_origin(git)
    rx = version_regex(kind, E)
    names = {n for n in (os.listdir(out.root) if out.root.is_dir() else []) if rx.fullmatch(n)}
    gone = [n for n in git.ever_added_all(out.root) if rx.fullmatch(n) and n not in names]
    if gone:
        raise Refused(f'git（所有 ref）曾有的版本已不在工作目錄：{gone}（D-062：舊版全部保留；D-063 阻擋 2）')
    ks = sorted(int(rx.fullmatch(n).group(1)) for n in names)
    if ks != list(range(1, len(ks) + 1)):
        raise Refused(f'{VERSIONED[kind][1].format(E=E)}<k> 的版本序號須自 1 連續（實有 {ks}）')
    res = []
    for k in ks:
        n = VERSIONED[kind][0](E, k)
        st = file_git_state(git, out.root / n)
        if st[0] == 'pushed':
            res.append(dict(k=k, file=n, status='pushed', sha256=sha_bytes(st[1]), commit=st[2], reason=''))
        else:
            res.append(dict(k=k, file=n, status='not_pushed', sha256=sha_file(out.root / n), commit=None, reason=st[1]))
    return res


def refuse_unpushed_higher(versions, label):
    """D-063 重要 1：有任何 not_pushed（未追蹤）版本的 k 大於已推送的最大 k → Refused（等 MON 推送後再跑，不得搶先用舊版）。"""
    kp = max([v['k'] for v in versions if v['status'] == 'pushed'] or [0])
    hi = [v['file'] for v in versions if v['status'] != 'pushed' and v['k'] > kp]
    if hi:
        raise Refused(f'{label}：有比已推送版本（k＝{kp}）更新但尚未推送的版本 {hi}；等推到 origin 後再跑（D-063 重要 1），拒跑')


def pick_pushed_max(versions, label):
    pushed = [v for v in versions if v['status'] == 'pushed']
    if not pushed:
        raise Refused(f'{label}：尚無已 commit 且已推到 origin 的版本（實有 {[v["file"] for v in versions]}）')
    return pushed[-1]


def parse_tab_file(text, label, first_key, tag, E, multi=(), keys=()):
    """固定格式：UTF-8；每列「鍵<TAB>值[<TAB>值]」；# 開頭為註解、空列略過；第一個資料列必須是「first_key<TAB>tag<TAB>E」；
    鍵只能是 keys；multi 以外的鍵恰好一列。回傳 {鍵: [值列,…]}。不符 → IncompleteInput。"""
    rows = []
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'):
            continue
        parts = ln.split('\t')
        if any((not x) or x != x.strip() for x in parts):
            raise IncompleteInput(f'{label} 第 {i} 列格式不符（欄位空白或前後有空格）')
        rows.append(parts)
    if not rows or rows[0] != [first_key, tag, E]:
        raise IncompleteInput(f'{label} 第一列須為「{first_key}\\t{tag}\\t{E}」')
    d = {}
    for parts in rows[1:]:
        if parts[0] not in keys:
            raise IncompleteInput(f'{label} 有未定義的鍵 {parts[0]!r}')
        d.setdefault(parts[0], []).append(parts[1:])
    for k in keys:
        if k not in multi and len(d.get(k, [])) != 1:
            raise IncompleteInput(f'{label} 鍵 {k} 須恰好一列（實際 {len(d.get(k, []))}）')
    return d


def _one(d, k, n, label, rx=None):
    v = d[k][0]
    if len(v) != n or (rx is not None and not all(rx.fullmatch(x) for x in v[-1:])):
        raise IncompleteInput(f'{label} 鍵 {k} 的值格式不符：{v}')
    return v


def _common_mon(d, label, not_before):
    mon = _one(d, 'mon', 1, label, MON_ID)[0]
    utc = _one(d, 'utc', 1, label, ISO_UTC)[0]
    if not_before and utc < not_before:
        raise IncompleteInput(f'{label} 的 utc {utc} 早於被核對檔的產生時間 {not_before}')
    return mon, utc


def _decode(b, label):
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError as e:
        raise IncompleteInput(f'{label} 不是 UTF-8：{e}')


def check_freeze_receipt(git, out, E, rec, rec_bytes, versions=None):
    """D-061 Q4／D-062 B2（3.4）：MON 收件檔 gov_addendum/FREEZE_RECEIPT_<D>_v<k>.txt。取已 commit 且已推到 origin 的最大 k，
    逐值核對 T1 紀錄 sha、每個報告格的 series_sha256（集合恰為 T1 紀錄的 cells）、每個 SPA 競爭欄格的 series_sha256（集合恰為 spa_only）。
    沒有已推送版本 → Refused；格式不符 → IncompleteInput；sha 不符 → IncompleteSeries。回傳 info（含全部版本）。"""
    vs = versions if versions is not None else list_versions(git, out, 'receipt', E)
    v = pick_pushed_max(vs, f'MON 收件檔 FREEZE_RECEIPT_{E}_v<k>.txt')
    name = v['file']
    info = dict(file=name, k=v['k'], sha256=v['sha256'], commit=v['commit'], versions=vs)
    b = (out.root / name).read_bytes()
    d = parse_tab_file(_decode(b, name), name, 'receipt', RECEIPT_TAG, E, multi=('series', 'spa_only'),
                       keys=('t1_record_sha256', 'series', 'spa_only', 'mon', 'utc'))
    rs = _one(d, 't1_record_sha256', 1, name, HEX64)[0]
    if rs != sha_bytes(rec_bytes):
        raise IncompleteSeries(f'{name}：t1_record_sha256 與 T1 紀錄不同')
    for key, want in (('series', {c: rec['series'][c]['series_sha256'] for c in rec['cells']}),
                      ('spa_only', {c: x['series_sha256'] for c, x in (rec.get('spa_only') or {}).items()})):
        got = {}
        for x in d.get(key, []):
            if len(x) != 2 or x[0] not in CELLS or not HEX64.fullmatch(x[1]) or x[0] in got:
                raise IncompleteInput(f'{name} 鍵 {key} 的值格式不符或重複：{x}')
            got[x[0]] = x[1]
        if got != want:
            raise IncompleteSeries(f'{name}：{key} 列與 T1 紀錄不同（收件 {sorted(got)}、T1 {sorted(want)} 或 sha 不同）')
    info['mon'], info['utc'] = _common_mon(d, name, rec.get('run_utc'))
    return info


def check_freeze_receipt_refusing(git, out, E, rec, rec_bytes):
    """T2 用：收件檔沒有已推送版本、或版本完整性違規 → 立即 Refused（不得計算任何指標）；
    內容不符 → 回傳 (例外, 版本清單)，由 T2 在計算區塊內丟出並寫未完成紀錄。正常 → 回傳 info。"""
    vs = list_versions(git, out, 'receipt', E)
    pick_pushed_max(vs, f'MON 收件檔 FREEZE_RECEIPT_{E}_v<k>.txt')
    try:
        return check_freeze_receipt(git, out, E, rec, rec_bytes, versions=vs)
    except (IncompleteInput, IncompleteSeries) as e:
        e.versions = vs
        return e


def check_manifest_mon(git, out, E):
    """D-061 Q5／D-062 B2（7.2）：MON 核對檔 MANIFEST_CHECK_<D>_v<k>.txt 取已推送的最大 k；須 result＝PASS，
    其 manifest_file 須是 MANIFEST_MIX05GOVADD_<D>_v<j>.json 且該清單版本已 commit 且已推到 origin、sha＝核對檔所列。
    沒有已推送的核對檔 → Refused；其餘不符 → IncompleteInput。回傳 info（含兩種檔的全部版本與採用的清單路徑）。"""
    cvs = list_versions(git, out, 'mcheck', E)
    mvs = list_versions(git, out, 'manifest', E)
    info = dict(check_versions=cvs, manifest_versions=mvs)
    v = pick_pushed_max(cvs, f'MON 核對檔 MANIFEST_CHECK_{E}_v<k>.txt')
    name = v['file']
    info.update(file=name, k=v['k'], sha256=v['sha256'], commit=v['commit'])
    d = parse_tab_file(_decode((out.root / name).read_bytes(), name), name, 'check', MCHECK_TAG, E,
                       keys=('manifest_file', 'manifest_sha256', 'result', 'mon', 'utc'))
    mf = _one(d, 'manifest_file', 1, name)[0]
    m = version_regex('manifest', E).fullmatch(mf)
    if not m:
        raise IncompleteInput(f'{name}：manifest_file {mf!r} 不是 MANIFEST_MIX05GOVADD_{E}_v<k>.json')
    mv = [x for x in mvs if x['file'] == mf]
    if not mv or mv[0]['status'] != 'pushed':
        raise IncompleteInput(f'{name}：所指清單 {mf} 不存在或尚未 commit 並推到 origin')
    if _one(d, 'manifest_sha256', 1, name, HEX64)[0] != mv[0]['sha256']:
        raise IncompleteInput(f'{name}：manifest_sha256 與 {mf} 已 commit 內容不同（7.2、8.4）')
    if _one(d, 'result', 1, name)[0] != 'PASS':
        raise IncompleteInput(f'{name}：result 不是 PASS（MON 未核可 MANIFEST_D）')
    info['mon'], info['utc'] = _common_mon(d, name, None)
    info.update(manifest_file=mf, manifest_k=int(m.group(1)), manifest_sha256=mv[0]['sha256'], manifest_commit=mv[0]['commit'],
                manifest_path=str(out.root / mf))
    return info


# ================================================================ T5 稽核列（D-061 Q17；格式見 tools/README.txt）
DECISIONS_PATH = GOV_DIR / 'DECISIONS.md'
T5_PREFIX = 'T5-AUDIT'
T5_ROW = re.compile(r'T5-AUDIT benchlib\.py=([0-9a-f]{64}) benchlib_v14\.py=([0-9a-f]{64}) benchlib_v13\.py=([0-9a-f]{64}) '
                    r'benchlib_v12\.py=([0-9a-f]{64}) result=(PASS|FAIL) auditor=(MON-[A-Z0-9][A-Z0-9-]*) date=(\d{4}-\d{2}-\d{2})')
T5_FILES = ('benchlib.py', 'benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py')


def t5_audit_status(text, run_date, lock=None):
    """讀 DECISIONS 的 T5 稽核列。只認整列完全符合 T5_ROW 的列（行首 T5-AUDIT、單一空白分隔、無前後空白）。
    規則（取嚴）：以 T5-AUDIT 開頭但格式不符的列存在 → 不承認任何稽核；四個 sha 與第 1.4 節鎖值不同的列略過；
    其餘列中日期 ≤ run_date 的最後一列（檔案順序）為準，result＝PASS 才算已稽核。回傳 dict(audited, row, reason, malformed)。"""
    lock = lock or BENCHLIB_LOCK
    want = tuple(lock[f] for f in T5_FILES)
    rows, bad = [], []
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.lstrip().startswith(T5_PREFIX):
            continue
        m = T5_ROW.fullmatch(ln)
        if not m:
            bad.append(i)
            continue
        rows.append((i, m.groups()))
    if bad:
        return dict(audited=False, row=None, malformed=bad, reason=f'DECISIONS 有格式不符的 T5-AUDIT 列（第 {bad} 列）→ 不承認稽核')
    cand = [(i, g) for i, g in rows if tuple(g[:4]) == want and g[6] <= run_date]
    if not cand:
        return dict(audited=False, row=None, malformed=[], reason='DECISIONS 沒有針對第 1.4 節所鎖 benchlib v1.5／底線 sha 的 T5-AUDIT 列')
    i, g = cand[-1]
    row = dict(line=i, result=g[4], auditor=g[5], date=g[6])
    if g[4] != 'PASS':
        return dict(audited=False, row=row, malformed=[], reason='最後一筆 T5-AUDIT 列 result＝FAIL')
    return dict(audited=True, row=row, malformed=[], reason='')


def t5_audit_from_decisions(git, run_date, path=None):
    """正式模式：DECISIONS.md 須工作目錄＝HEAD 且最後修改已在 origin；否則不承認稽核（B-VOL 相關欄維持「暫定」）。"""
    p = Path(path or DECISIONS_PATH)
    try:
        b, commit = require_committed_pushed_mutable(git, p, 'DECISIONS.md')
    except Refused as e:
        return dict(audited=False, row=None, malformed=[], reason=f'{e} → 不承認稽核', decisions_sha256=None)
    r = t5_audit_status(b.decode('utf-8', 'replace'), run_date)
    r.update(decisions_sha256=sha_bytes(b), decisions_commit=commit)
    return r


def read_decisions(git, path=None):
    """正式模式讀 DECISIONS.md（T5-AUDIT 列與 BENCHLIB-FIX 列的依據）：須工作目錄＝HEAD 且最後修改已推到 origin，否則 Refused。"""
    p = Path(path or DECISIONS_PATH)
    b, commit = require_committed_pushed_mutable(git, p, 'DECISIONS.md')
    return dict(text=b.decode('utf-8', 'replace'), sha256=sha_bytes(b), commit=commit)


# ================================================================ MON 核可列（D-063 次要；格式見 tools/README.txt 第十節）
APPROVE_PREFIX = 'MON-APPROVE'
APPROVE_ROW = re.compile(r'MON-APPROVE file=(\S+) sha256=([0-9a-f]{64}) result=PASS auditor=(MON-[A-Z0-9][A-Z0-9-]*) date=(\d{4}-\d{2}-\d{2})')


def check_mon_approval(text, info, run_date, label):
    """D-063 次要：採用的收件檔／核對檔（info 含 file、sha256、mon、utc）須在 DECISIONS.md 有一列
    「MON-APPROVE file=<檔名> sha256=<該版 sha> result=PASS auditor=<檔內 mon 欄> date=<YYYY-MM-DD>」，
    且 檔內 utc 日期 ≤ date ≤ 執行日。任何以 MON-APPROVE 開頭但格式不符的列 → 不承認任何核可（取嚴）。
    不符 → IncompleteInput（MON 未核可＝未完成，視同未達標）。回傳符合的列。"""
    bad, ok = [], []
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.lstrip().startswith(APPROVE_PREFIX):
            continue
        m = APPROVE_ROW.fullmatch(ln)
        if not m:
            bad.append(i)
            continue
        f, sha, aud, dt = m.groups()
        if f == info['file'] and sha == info['sha256'] and aud == info.get('mon') and str(info.get('utc', ''))[:10] <= dt <= run_date:
            ok.append(ln)
    if bad:
        raise IncompleteInput(f'DECISIONS.md 有格式不符的 MON-APPROVE 列（第 {bad} 列）→ 不承認任何核可（{label}）')
    if not ok:
        raise IncompleteInput(f'{label} {info["file"]}（sha {str(info["sha256"])[:12]}…、{info.get("mon")}）在 DECISIONS.md 沒有對應的 '
                              f'MON-APPROVE 核可列（D-063 次要）')
    return ok[-1]


# ================================================================ T2 只追加執行紀錄（D-063 重要 2 採 (b)；格式見 README 第十一節）
RUNLOG_NAME = 'RUNLOG_T2.txt'
RUNLOG_COLS = ('run_utc', 'eval_date', 'outcome', 'file', 'sha256', 'detail')


def check_runlog(git, out):
    """D-063 重要 2：gov_addendum/RUNLOG_T2.txt 納入只追加核對。工作目錄與 git 所有 ref 都沒有 → 首次執行（回傳 present＝False）；
    否則須通過 require_append_only（工作目錄＝HEAD、歷史逐版為前綴、最後 commit 已在 origin 主線）——
    即上一次執行留下的紀錄列須先 commit 並推送，才可再跑（刪掉未 commit 的 REPORT／INCOMPLETE／REFUSED 也藏不住）。"""
    p = out.root / RUNLOG_NAME
    traced = git.ever_touched_all(p) or git.head_blob(p) is not None
    if not p.exists() and not traced:
        return dict(present=False, rows=[], sha256=None, last_commit=None, n_versions=0)
    if not traced:
        raise Refused(f'{RUNLOG_NAME} 尚未 commit：上一次 T2 執行的紀錄須先 commit 並推到 origin，才可再跑（D-063 重要 2），拒跑')
    b, c, n = require_append_only(git, p, RUNLOG_NAME)
    rows = parse_runlog(b.decode('utf-8'))
    return dict(present=True, rows=rows, sha256=sha_bytes(b), last_commit=c, n_versions=n)


def parse_runlog(text):
    rows = []
    lines = [ln for ln in text.splitlines() if ln]
    if not lines or lines[0].split('\t') != list(RUNLOG_COLS):
        raise Refused(f'{RUNLOG_NAME} 表頭不符')
    for i, ln in enumerate(lines[1:], 2):
        parts = ln.split('\t')
        if len(parts) != len(RUNLOG_COLS):
            raise Refused(f'{RUNLOG_NAME} 第 {i} 列欄數不符')
        rows.append(dict(zip(RUNLOG_COLS, parts)))
    return rows


RESULT_OUTCOMES = ('REPORT', 'INCOMPLETE', 'REFUSED')
START_DETAIL = re.compile(r'decisions_sha256=([0-9a-f]{64}) origin_main=(\S+)')


def runlog_starts(rows, E):
    """D-065 重要 1（兩段式）：本評估日的 START 列。緊接其後的一列若是本評估日的結果列（REPORT／INCOMPLETE／REFUSED）＝已有結果；
    是最後一列＝尚無結果（open，可供本次計算使用）；其他（後面接著別的列）＝被丟棄的執行（計入重跑次數並揭露）。回傳 (open 或 None, [被丟棄的 START])。"""
    open_, discarded = None, []
    for i, r in enumerate(rows):
        if r['eval_date'] != E or r['outcome'] != 'START':
            continue
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is None:
            open_ = r
        elif not (nxt['eval_date'] == E and nxt['outcome'] in RESULT_OUTCOMES):
            discarded.append(r)
    return open_, discarded


def require_open_start(git, runlog, E, dec_sha, run_utc):
    """D-065 重要 1 b：計算前，RUNLOG 最後一列須是本評估日、尚無結果的 START；START 須已 commit 並推送，且其後主線沒有任何其他推送
    （主線最新 commit＝最後修改 RUNLOG 的 commit）；DECISIONS 須與 START 當時相同；執行時間不得早於 START。不符 → Refused。"""
    open_, _ = runlog_starts(runlog['rows'], E)
    if not runlog['present'] or open_ is None or runlog['rows'][-1] is not open_:
        raise Refused(f'{RUNLOG_NAME} 最後一列不是評估日 {E} 尚無結果的 START：須先執行 --start，commit 並推送後再計算（D-065 兩段式），拒跑')
    m = START_DETAIL.fullmatch(open_['detail'])
    if not m:
        raise Refused(f'{RUNLOG_NAME} START 列 detail 格式不符')
    if m.group(1) != dec_sha:
        raise Refused('DECISIONS.md 在 START 之後有變動：請重新 --start（舊 START 計為被丟棄的執行），拒跑')
    if not git.mainline_tip_is(runlog['last_commit']):
        raise Refused('START 之後主線已有其他推送：請重新 --start（舊 START 計為被丟棄的執行），拒跑')
    fp = git.first_parent(runlog['last_commit'])
    if m.group(2) != fp:
        raise Refused(f'START 列的 origin_main（{m.group(2)[:12]}）不是 START commit 的第一個 parent（{str(fp)[:12]}）：START 須直接提交在當時的'
                      f'主線最新 commit 上、單獨推送（D-067 b）；請重新 --start，拒跑')
    if run_utc < open_['run_utc']:
        raise Refused('執行時間早於 START，拒跑')
    return open_


def append_runlog(out, run_utc, E, outcome, file, sha, detail):
    """每次 T2 正式執行（已通過 CODE 核對與評估日核對後）的結果都附加一列；寫不出 → 回傳 None（印出警告，不吞掉原結果）。"""
    det = ' '.join(str(detail).split())[:300] or '-'
    try:
        return out.append_line(RUNLOG_NAME, '\t'.join([run_utc, E, outcome, file or '-', sha or '-', det]), header='\t'.join(RUNLOG_COLS))
    except Exception as e:                            # noqa: BLE001
        print(f'警告：{RUNLOG_NAME} 寫不出：{e}')
        return None


# ================================================================ benchlib 修正版＋舊版附加底線（8.5／A-N8；MON-A2 N2-2；D-062 I2）
FIX_PREFIX = 'BENCHLIB-FIX'
FIX_ROW = re.compile(r'BENCHLIB-FIX file=(benchlib_[A-Za-z0-9_]+\.py) sha256=([0-9a-f]{64}) replaces=([0-9a-f]{64}) '
                     r'decision=(D-[0-9]{3,}) date=(\d{4}-\d{2}-\d{2})')


def benchlib_fix_status(text, run_date, lock=None):
    """讀 DECISIONS 的 BENCHLIB-FIX 列（格式見 README 第六節）。沒有任何此類列 → None（照第 1.4 節只用 v1.5）。
    以 BENCHLIB-FIX 開頭但格式不符、replaces 不是第 1.4 節鎖定的 benchlib.py、或檔名是四個鎖定檔名之一 → IncompleteInput（無法確定版本，fail-closed）。
    date ≤ run_date 的最後一列為準。"""
    lock = lock or BENCHLIB_LOCK
    rows = []
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.lstrip().startswith(FIX_PREFIX):
            continue
        m = FIX_ROW.fullmatch(ln)
        if not m:
            raise IncompleteInput(f'DECISIONS 第 {i} 列 BENCHLIB-FIX 格式不符（8.5 修正版宣告無法判讀）')
        f, sha, repl, dec, date = m.groups()
        if repl != lock['benchlib.py'] or f in lock:
            raise IncompleteInput(f'DECISIONS 第 {i} 列 BENCHLIB-FIX：replaces 須為第 1.4 節的 benchlib.py sha、檔名不得是鎖定檔名')
        if date <= run_date:
            rows.append(dict(line=i, file=f, sha256=sha, replaces=repl, decision=dec, date=date))
    return rows[-1] if rows else None


def effective_lock(fix):
    return dict(BENCHLIB_LOCK) if not fix else dict(BENCHLIB_LOCK, **{'benchlib.py': fix['sha256']})


def load_benchlib_fix(fix, bench_dir=BENCH_DIR):
    """載入 BENCHLIB-FIX 宣告的修正版：檔案 sha＝宣告值、同資料夾的 v1.4／v1.3／v1.2 底線＝第 1.4 節鎖值、_FROZEN＝v1.5 對照表。不符 → BenchVersionError。"""
    d = Path(bench_dir)
    p = d / fix['file']
    got = sha_file(p) if p.is_file() else None
    if got != fix['sha256']:
        raise BenchVersionError(f'benchlib 修正版 {fix["file"]} sha {str(got)[:16]}… ≠ DECISIONS 宣告 {fix["sha256"][:16]}…')
    bad = [fn for fn in ('benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py')
           if (sha_file(d / fn) if (d / fn).is_file() else None) != BENCHLIB_LOCK[fn]]
    if bad:
        raise BenchVersionError(f'benchlib 修正版所在資料夾的底線檔不符第 1.4 節：{bad}')
    name = f'benchlib_fix_{fix["sha256"][:12]}'
    m = sys.modules.get(name) or _load_by_path(name, p.resolve())
    if getattr(m, '_FROZEN', {}) != {'v1.4': 'benchlib_v14.py', 'v1.3': 'benchlib_v13.py', 'v1.2': 'benchlib_v12.py'}:
        raise BenchVersionError('benchlib 修正版的底線對照表不是 v1.5 版（_FROZEN）')
    return m


def check_judge_versions_fix(out, fix):
    """修正版 judge 輸出：spec_version 以 v1.5 開頭；sha256 欄須含修正版 sha，且三個底線檔＝鎖值；三個底線都有輸出。"""
    bad = []
    if not str(out.get('spec_version', '')).startswith('v1.5'):
        bad.append(f'spec_version＝{out.get("spec_version")!r}')
    sh = out.get('sha256') or {}
    if fix['sha256'] not in sh.values():
        bad.append('judge 輸出的 sha256 欄沒有修正版 sha')
    for fn in ('benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py'):
        if sh.get(fn) != BENCHLIB_LOCK[fn]:
            bad.append(f'{fn} sha 不符')
    for tag in ('v1.4', 'v1.3', 'v1.2'):
        if tag not in (out.get('floors') or {}):
            bad.append(f'底線 {tag} 未執行')
    if bad:
        raise BenchVersionError('benchlib 修正版 judge 輸出核對不符：' + '；'.join(bad))


# ================================================================ 0.2(1) 執行前後核對（D-062 I1）
class Guard02:
    """0.2(1)：執行前、計算後、寫檔後各核一次——第一節全部檔案 sha＝鎖值，且帳本與 forward 紀錄位元組不變。不符 → Refused（須由 MON 查明）。"""

    def __init__(self, paths, root=None, locks=None):
        self.root, self.locks, self.paths = (root or RS), (locks or LOCKS), list(paths)
        bad = check_locks(self.root, self.locks)
        if bad:
            raise Refused(f'0.2(1) 執行前：第一節凍結檔 sha 不符：{[b[0] for b in bad][:5]}')
        self.pre = snapshot(self.paths)
        self.log = [dict(stage='執行前', ok=True)]

    def check(self, stage):
        bad = check_locks(self.root, self.locks)
        post = snapshot(self.paths)
        diff = diff_snapshot(self.pre, post)
        ok = not bad and not diff
        self.log.append(dict(stage=stage, ok=ok, locks_bad=[b[0] for b in bad], ledger_diff=diff))
        if not ok:
            raise Refused(f'0.2(1) {stage}：第一節檔案 sha 不符 {[b[0] for b in bad][:5]}、帳本或 forward 紀錄變動 {diff}；須由 MON 查明')
        return post


# ================================================================ 拒跑紀錄（D-062 m2；6.2、8.4 逾期揭露的依據）
def write_refusal(out, tool, E, run_utc, err, extra=None):
    """工具已通過 CODE_GOVADD 核對、評估日合法之後的任何拒跑，都另寫 REFUSED_<工具>_<D>_<utc>.json（只新建）；回傳檔名（寫不出時 None）。"""
    base = f'REFUSED_{tool}_{E}_{run_utc.replace(":", "").replace("-", "")}'
    data = dumps(dict(tool=tool, eval_date=E, run_utc=run_utc, status='拒跑', error=f'{type(err).__name__}：{err}',
                      rule='8.4：拒跑視同未完成（視同未達標）；備妥後重跑，次數與原因全部揭露（6.2）', **(extra or {})))
    for i in range(1, 100):                           # D-065 次要 2：同一 utc 重複拒跑 → 加序號 _2、_3…，不再寫不出
        name = base + ('' if i == 1 else f'_{i}') + '.json'
        try:
            if out.exists(name):
                continue
            out.write_new(name, data)
            return name
        except Exception:                             # noqa: BLE001
            return None
    return None


def count_prior_runs(out, E, git=None, runlog=None, voided=None):
    """8.4 重跑次數揭露：本評估日已有的未完成與拒跑紀錄。D-063 阻擋 2／重要 2：工作目錄 ∪ git 所有 ref 曾加入的檔名 ∪ RUNLOG 所列檔名
    （git、runlog 未給時只看工作目錄）。D-067 重要 1：voided＝經總監授權作廢的前版 REPORT（未完成（平行推送）），一併計入。"""
    names = set(os.listdir(out.root)) if out.root.is_dir() else set()
    if git is not None:
        names |= set(git.ever_added_all(out.root))
    rows = (runlog or {}).get('rows', [])
    for r in rows:
        if r['eval_date'] == E and r['outcome'] in ('INCOMPLETE', 'REFUSED'):
            names.add(r['file'] if r['file'] != '-' else f'(RUNLOG {r["run_utc"]} {r["outcome"]})')
    names = sorted(names)
    inc = [n for n in names if n.startswith(f'REPORT_INCOMPLETE_{E}_')]
    ref = [n for n in names if n.startswith('REFUSED_T2_' + E + '_') or (n.startswith('(RUNLOG') and 'REFUSED' in n)]
    inc += [n for n in names if n.startswith('(RUNLOG') and 'INCOMPLETE' in n]
    disc = [f'(RUNLOG START {r["run_utc"]} 無結果)' for r in runlog_starts(rows, E)[1]]          # D-065 重要 1 c
    vd = sorted(voided or [])
    return dict(incomplete=inc, refused=ref, discarded_starts=disc, voided_reports=vd, n_prior_runs=len(inc) + len(ref) + len(disc) + len(vd),
                sources='工作目錄' + ('＋git 所有 ref' if git is not None else '') + ('＋RUNLOG_T2' if runlog else ''))


# ================================================================ REPORT 版本與總監重跑授權（D-067 重要 1；格式見 README 第十四節）
RERUN_PREFIX = 'DIRECTOR-RERUN'
RERUN_ROW = re.compile(r'DIRECTOR-RERUN eval_date=(\d{4}-\d{2}-\d{2}) void=(REPORT_\d{4}-\d{2}-\d{2}(?:_v[0-9]+)?\.json) sha256=([0-9a-f]{64}) '
                       r'interrupt=([0-9a-f]{40}) reason=PARALLEL-PUSH decision=(D-[0-9]{3,}) date=(\d{4}-\d{2}-\d{2})')
VERIFY_PASS_ROW = re.compile(r'MON-VERIFY report=(\S+) sha256=([0-9a-f]{64}) .*\bresult=PASS\b.*')
VOID_OUTCOME = 'VOID'


def report_name(E, n=1):
    """第 1 版 REPORT_<D>.json；經授權重跑者 REPORT_<D>_v<n>.json（n≥2）。"""
    return f'REPORT_{E}.json' if n == 1 else f'REPORT_{E}_v{n}.json'


def report_version_of(E, name):
    m = re.fullmatch(r'REPORT_' + re.escape(E) + r'(?:_v([0-9]+))?\.json', str(name))
    if not m:
        return None
    n = int(m.group(1)) if m.group(1) else 1
    return n if (n == 1) == (m.group(1) is None) and name == report_name(E, n) else None


def report_versions(git, out, E, rows=()):
    """本評估日全部 REPORT 版本 [(n, 檔名)]（工作目錄 ∪ git 所有 ref ∪ RUNLOG 的 REPORT／VOID 列）。"""
    names = set(os.listdir(out.root)) if out.root.is_dir() else set()
    if git is not None:
        names |= set(git.ever_added_all(out.root))
    names |= {r['file'] for r in rows if r['eval_date'] == E and r['outcome'] in ('REPORT', VOID_OUTCOME)}
    return sorted((report_version_of(E, n), n) for n in names if report_version_of(E, n))


def rerun_authorizations(text, E):
    """DECISIONS 中本評估日的總監重跑授權列 {(作廢檔名, sha256): 列}。任何以 DIRECTOR-RERUN 開頭但格式不符的列 → 不承認任何授權（取嚴）。"""
    bad, ok = [], {}
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.lstrip().startswith(RERUN_PREFIX):
            continue
        m = RERUN_ROW.fullmatch(ln)
        if not m:
            bad.append(i)
        elif m.group(1) == E:
            ok[(m.group(2), m.group(3))] = dict(row=ln, interrupt=m.group(4), decision=m.group(5), date=m.group(6),
                                                decision_listed=decision_listed(text, m.group(5)))
    if bad:
        raise Refused(f'DECISIONS.md 有格式不符的 DIRECTOR-RERUN 列（第 {bad} 列）→ 不承認任何重跑授權（D-067）')
    return ok


def decision_listed(text, d):
    """D-068 (b)：DECISIONS 表格中有該編號的一列（「| <日期> | D-nnn |」）。"""
    return bool(re.search(r'^\|[^|\n]*\|\s*' + re.escape(d) + r'\s*\|', text, re.M))


def verify_passed(text, name, sha):
    """D-068 (a)：DECISIONS 已有該 REPORT（檔名＋sha）的 MON-VERIFY result=PASS 列 → PASS 即終局，不得作廢。"""
    return any((m := VERIFY_PASS_ROW.fullmatch(ln)) and m.group(1) == name and m.group(2) == sha for ln in text.splitlines())


def next_report(git, out, E, rows=(), dec_text=None, run_date=None):
    """D-067 重要 1：決定本次 REPORT 的版本號。沒有任何版本 → 1。已有版本 → 序號須自 1 連續、每一版都仍在工作目錄、已推送，且
    DECISIONS 有對應（檔名＋sha）的 DIRECTOR-RERUN 授權列（日期不晚於 run_date），否則 Refused（已產出過）。回傳 dict(n, file, voided)。"""
    vs = report_versions(git, out, E, rows)
    if not vs:
        return dict(n=1, file=report_name(E, 1), voided=[])
    ks = [k for k, _ in vs]
    for _, n in vs:
        if not (out.root / n).is_file():
            raise Refused(f'{n} 已產出過（同一評估日只寫一次；含 git 所有 ref；工作目錄已無此檔）')
    if ks != list(range(1, len(ks) + 1)):
        raise Refused(f'REPORT_{E} 已產出過，且版本序號不連續（{ks}），拒跑')
    if dec_text is None:
        try:
            dec_text = read_decisions(git)['text']
        except (GovAddError, ValueError, OSError):
            dec_text = ''
    auth = rerun_authorizations(dec_text, E)
    voided = []
    for k, n in vs:
        sha = sha_file(out.root / n)
        a = auth.get((n, sha))
        if verify_passed(dec_text, n, sha):
            raise Refused(f'{n} 已產出過，且 DECISIONS 已有其 MON-VERIFY result=PASS 列：PASS 即終局，不得作廢重跑（D-068 a），拒跑')
        if not a or (run_date and a['date'] > run_date) or not a['decision_listed']:
            raise Refused(f'{n} 已產出過（同一評估日只寫一次）；只有被平行推送打斷、且 DECISIONS 有總監 DIRECTOR-RERUN 授權列（引用已列入的 DECISIONS '
                          f'編號與打斷的 commit）者可重跑（D-067／D-068），拒跑')
        _, c = require_committed_and_pushed(git, out.root / n, n)
        voided.append(dict(k=k, file=n, sha256=sha, commit=c, authorization=a['row']))
    m = len(vs) + 1
    return dict(n=m, file=report_name(E, m), voided=voided)


def json_loads_strict(b, label):
    try:
        return json.loads(b.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as e:
        raise IncompleteInput(f'{label} 不是有效 JSON：{e}')


def code_digest(files):
    """工具程式 sha（3.4「程式 sha」）：各檔「sha  檔名」逐行以 \\n 連接後的 sha256；另回傳逐檔表。"""
    rows = [f'{sha_file(p)}  {Path(p).name}' for p in sorted(files, key=lambda x: Path(x).name)]
    return sha_bytes('\n'.join(rows).encode('utf-8')), rows


def tool_files():
    return [TOOLS / 'govadd_common.py', TOOLS / 'govadd_t1_export.py', TOOLS / 'govadd_t2_calc.py', TOOLS / 'govadd_t4_manifest.py']


def verify_code_govadd(official, code_file=None):
    """MON-B 3：正式模式要求 gov_addendum/CODE_GOVADD.sha256 存在且逐檔相符（由 MON-B 稽核後寫入，本工具不寫）。"""
    files = tool_files()
    dig, rows = code_digest(files)
    if not official:
        return dict(code_sha256=dig, files=rows, registered=False)
    cf = Path(code_file or (GOVADD / 'CODE_GOVADD.sha256'))
    if not cf.is_file():
        raise Refused(f'{cf} 不存在：工具未經 MON-B 稽核登記，不得以正式模式執行（MON-B 3）')
    reg = {}
    try:
        text = cf.read_text(encoding='utf-8')
    except UnicodeDecodeError as e:
        raise Refused(f'{cf.name} 不是 UTF-8：{e}')
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'):
            continue
        m = re.fullmatch(r'([0-9a-f]{64})  (\S+)', ln)
        if not m:
            raise Refused(f'{cf.name} 第 {i} 列格式不符（須為「64 位小寫 sha256、兩個空白、檔名」）')
        if Path(m.group(2)).name in reg:
            raise Refused(f'{cf.name} 第 {i} 列檔名重複')
        reg[Path(m.group(2)).name] = m.group(1)
    bad = [f'{Path(p).name}' for p in files if reg.get(Path(p).name) != sha_file(p)]
    if bad:
        raise Refused(f'工具程式 sha 與 CODE_GOVADD.sha256 不符：{bad}（14.3：修改須重審）')
    return dict(code_sha256=dig, files=rows, registered=True, code_file_sha256=sha_file(cf))
