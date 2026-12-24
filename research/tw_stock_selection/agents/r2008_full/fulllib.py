#!/usr/bin/env python3
"""R2008-FULL 共用程式庫（agents/r2008_full/PREREG.txt；D-375）。一律 python3 -I -B、nice 19。本檔不寫任何檔、不連網、不呼叫 git 寫入。

與 R2008 的關係：**唯讀 import agents/r2008_redo/r2008lib.py**，並把 agents/r2008_redo/CODE.sha256 與 DEPS.sha256 鎖為依賴。
  做法二選一，選 import 的理由：
  (1) 格表、鄰格、計分 s、選格 select、選股器、引擎包裝（run_cell）、B-VOL（bvol_dev）、標準誤、容量兩口徑（held_ratios、hold_pass、cap_category），
      在 R2008 經 MON 五輪審查與 K1～K3、k3wf 驗收（CODE 9685ff718c2f…）；複製會產生第二份、日後可能分歧。import 保證兩題用的是逐位相同的函式。
  (2) 鎖定方式：啟動時核 agents/r2008_redo/CODE.sha256 的雜湊＝9685ff718c2f…、r2008lib.check_code()（10 檔逐檔相符）、r2008lib.check_deps()，任一不符即拒跑。
  **不使用** r2008lib 中會寫入 agents/r2008_redo 的函式（run_log_*、log_event、dry_dir、refuse_if_exists 以外的寫檔）與 R2008 的期間檔讀法；
  本題的 RUN_LOG、乾跑目錄、結果檔全部在 agents/r2008_full 與 scratchpad/r2008_full。
"""
import sys, json, hashlib, math, os
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent                 # agents/r2008_full
AG = H.parent
RS = AG.parent
R2D = AG / 'r2008_redo'
sys.path.insert(0, str(R2D))
import r2008lib as R                                # noqa: E402  （唯讀 import；不修改）

SCR = R.SCR
WORK = SCR / 'r2008_full'
sha = R.sha
Refuse = R.Refuse

R2008_CODE_SHA = '9685ff718c2facb2eea3736656e2224ee44f742e1bfa1b3de665def0c9d36a28'    # agents/r2008_redo/CODE.sha256 的雜湊（D-361 版，K1～K3、k3wf 已過）
R2008_DEPS_SHA = '831daf6a33eaf7da43491628c5965016c049eca742d557c321a3dfe9b481133b'
R2008_PREREG_SHA = 'efcd68e6081903222317eae00493e538d20e82bca97b3b37bb27a3d640ff4872'
PREREG_SHA = None                                   # 定版後寫入（v1 待審；None → 正式步驟一律拒跑）

START, END = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
Q4_PLANS = {                                        # PREREG 第五節：D-376 ④ 裁定採「乙」；「甲」只留在單元測試，不計算、不報告
    '甲': [('2008-01-02', '2012-12-28', True), ('2013-01-02', '2018-12-28', False), ('2019-01-02', '2026-10-22', False)],
    '乙': 'half',
}
Q4_PLAN = '乙'                                       # D-376 ④：前一半、後一半各自 > 0（沿用滾動推進寫法）


def check_r2008_lock():
    """R2008 依賴鎖：CODE.sha256 檔雜湊、10 檔逐檔、DEPS。"""
    if sha(R2D / 'CODE.sha256') != R2008_CODE_SHA:
        raise Refuse('agents/r2008_redo/CODE.sha256 與鎖定值 9685ff718c2f… 不符')
    if sha(R2D / 'DEPS.sha256') != R2008_DEPS_SHA:
        raise Refuse('agents/r2008_redo/DEPS.sha256 與鎖定值 831daf6a33ea… 不符')
    R.check_code()
    return True


def check_prereg():
    if PREREG_SHA is None:
        raise Refuse('R2008-FULL PREREG 尚未定版（v1 待審）：正式步驟拒跑')
    if sha(H / 'PREREG.txt') != PREREG_SHA or (H / 'PREREG.sha256').read_text().split()[0] != PREREG_SHA:
        raise Refuse('PREREG.txt 與定版雜湊不符')


def check_code():
    f = H / 'CODE.sha256'
    if not f.exists():
        raise Refuse('agents/r2008_full/CODE.sha256 不存在')
    for ln in f.read_text().splitlines():
        if ln.strip():
            h, p = ln.split()[:2]
            if sha(H / p) != h:
                raise Refuse(f'{p} 與 CODE.sha256 不符')


def gates(prereg=True):
    """正式步驟的門禁：R2008 依賴鎖、本題 PREREG 與 CODE、資料版本雜湊（沿用 R2008 的 DATA_FILES 與 DIV 逐檔核對）、DEPS（R2008 的清單）。"""
    check_r2008_lock()
    if prereg:
        check_prereg()
    check_code()
    R.check_data()
    hits = R.grep_forbidden([H / f for f in ('fulllib.py', 'full.py', 'capcheck_full.py')])
    if hits:
        raise Refuse(f'K6：程式含禁讀路徑字串 {hits}')


def committed(path):
    return R.committed(path)


def check_deps():
    """R2008 的 DEPS.sha256 逐檔相符（R.check_deps，不做模組清單檢查），再做本題的模組清單檢查：
       已載入的倉庫內模組須列在 R2008 DEPS，或位於 agents/r2008_redo（由其 CODE.sha256 鎖）或 agents/r2008_full（由本題 CODE.sha256 鎖）。"""
    R.check_deps(strict_modules=False)
    listed = {ln.split(None, 1)[1].strip() for ln in (R2D / 'DEPS.sha256').read_text(encoding='utf-8').splitlines() if ln.strip()}
    miss = [m for m in R.dep_modules() if m not in listed and not m.startswith(('agents/r2008_redo/', 'agents/r2008_full/'))]
    if miss:
        raise Refuse(f'已載入的模組不在 R2008 DEPS.sha256：{miss}')
    return sha(R2D / 'DEPS.sha256')


# ---------------------------------------------------------------- RUN_LOG 與結果檔（本題自己的；不寫 agents/r2008_redo）
RUN_LOG = H / 'RUN_LOG.jsonl'


def provenance():
    return dict(CODE_sha256=sha(H / 'CODE.sha256') if (H / 'CODE.sha256').exists() else None, PREREG_sha256=PREREG_SHA,
                R2008_CODE_sha256=R2008_CODE_SHA, R2008_DEPS_sha256=R2008_DEPS_SHA, div=R._LOADED.get('div'), exright_info=R._LOADED.get('exright_info'))


def _rows(log=None):
    log = Path(log or RUN_LOG)
    return [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines() if x.strip()] if log.exists() else []


def run_log_start(step, log=None):
    import datetime
    st = [r for r in _rows(log) if r['step'] == step]
    if any(r['event'] == 'end' for r in st):
        raise Refuse(f'{step} 已執行完成（RUN_LOG）：只跑一次')
    if any(r['event'] == 'start' for r in st):
        raise Refuse(f'{step} 有開始沒有結束（RUN_LOG）：要總監決定才可重跑')
    with open(Path(log or RUN_LOG), 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(step=step, event='start', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', **provenance()), ensure_ascii=False, default=str) + '\n')


def run_log_end(step, files, log=None):
    import datetime
    with open(Path(log or RUN_LOG), 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(step=step, event='end', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', outputs={Path(p).name: sha(p) for p in files}), ensure_ascii=False) + '\n')


def run_log_end_of(step, log=None):
    e = [r for r in _rows(log) if r['step'] == step and r['event'] == 'end']
    if len(e) != 1:
        raise Refuse(f'RUN_LOG 沒有唯一的 {step} 結束列')
    return e[0]['outputs']


def refuse_if_exists(*files):
    for f in files:
        if Path(f).exists():
            raise Refuse(f'{Path(f).name} 已存在：只跑一次')


def step_gate(step, *files):
    """前一步結果已 commit、雜湊等於 RUN_LOG 結束列、且由現行 CODE 產生（比照 S-SURV A13／R6）。"""
    rec = run_log_end_of(step)
    code = sha(H / 'CODE.sha256')
    for f in files:
        f = Path(f)
        if not f.exists() or not committed(f) or rec.get(f.name) != sha(f):
            raise Refuse(f'{f.name} 未 commit 或與 RUN_LOG（{step}）所記不同')
        if f.suffix == '.json':
            x = json.loads(f.read_text())
            if (x.get('provenance') or {}).get('CODE_sha256') != code:
                raise Refuse(f'{f.name} 由不同版本的程式產生')


def dry_dir(prog):
    d = WORK / 'dry' / f'{prog}_{os.getpid()}'
    d.mkdir(parents=True, exist_ok=True)
    return d


def dry_seed(*parts):
    return np.random.default_rng([2008, 2026] + [int(x) for x in parts])


# ---------------------------------------------------------------- 分段 s（Q4 兩案；純函式）
def seg_masks(idx, plan):
    """報酬日索引 idx 的分段遮罩。甲＝三段（第一段左開右閉，同 R2008 dev.seg_mask）；乙＝前一半、後一半（同 R2008 wf 寫法 h＝len//2）。"""
    idx = pd.DatetimeIndex(idx)
    if plan == '甲':
        out = []
        for a, b, first in Q4_PLANS['甲']:
            a, b = pd.Timestamp(a), pd.Timestamp(b)
            out.append(((idx > a) & (idx <= b)) if first else ((idx >= a) & (idx <= b)))
        return out
    if plan == '乙':
        h = len(idx) // 2
        m1 = np.zeros(len(idx), bool); m1[:h] = True
        return [m1, ~m1]
    raise ValueError(plan)


def seg_s(r, rb, plan):
    """各段 s（R.s_stat；同一條 B-VOL）。"""
    return [R.s_stat(r[m], rb[m]) for m in seg_masks(r.index, plan)]


def q4_pass(seg_medians):
    return bool(all(v > 0 for v in seg_medians))


def yearly(nav):
    """逐曆年報酬（年末 ÷ 前一年末 − 1；首年自序列起點）。"""
    n = pd.Series(nav, dtype=float)
    y = n.groupby(n.index.year).last()
    y = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), y]).pct_change().dropna()
    return {int(k): float(v) for k, v in y.items()}


def cagr_cal(nav):
    n = pd.Series(nav, dtype=float)
    return float((n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1)
