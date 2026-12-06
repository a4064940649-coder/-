#!/usr/bin/env python3
"""MIX-05 前推載入層 v3（FWD-02；loader_v2.py 原檔不改）。不改任何凍結程式。
v2 只換了三個模組常數（swinglib.CACHE、swinglib.E50_SPLICED、END），但凍結的 swinglib.load_prices 只把 panel_cs 截到 END，
不截 innov.npz（assert 兩者同形狀）→ 延伸面板（innov 與 panel 同長、超過 END）一接上就 AssertionError（MON-53 勘誤 1，阻斷）。
v3 的修正（只在載入層）：
  [1] 載入期間把 numpy.load 包一層：讀到「本次面板快取資料夾下的 innov.npz」時，回傳截到 END 的檢視（A、IDX 取前 k 列；k＝panel_cs 日期軸 ≤ END 的列數），
      其餘檔原樣；載入結束立即還原。先核對 innov 的日期軸 ≤ END 部分與 panel_cs 的前 k 個日期逐日相同、代號相同，不同 → 結構錯誤、拒絕。
      （不寫任何暫存檔、不改 swinglib；凍結 assert 仍照常執行。）
  [5] 載入期間以 fwdv3lib.InputRecorder 記錄實際讀到的每一個輸入檔，回傳 manifest（路徑＋sha）。
  real_gate()：picks_snapshot_v3／forward_eval_v3 真實模式共用閘門（輸入組選擇規則、驗收紀錄、已 commit、歷史摘要重算），見函式說明。
一律 python3 -I -B；本檔不寫任何檔。"""
import sys, io, json
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
MIX5 = FWD.parent
sys.path.insert(0, str(MIX5))
import mix05lib as M  # noqa: E402
import fwdv3lib as F  # noqa: E402
L = M.L
MX = M.MX
SL = MX.SL

PANEL_FILES = ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv')


def input_files(panel_cache, e50):
    pc = Path(panel_cache)
    return {**{f: pc / f for f in PANEL_FILES}, 'e50_spliced': Path(e50)}


def panel_info(panel_cache):
    """回傳 dict(panel_last, innov_last, panel_idx, innov_idx)。innov 日期軸必須是 panel_cs 日期軸的前綴（或相同）。"""
    pc = Path(panel_cache)
    with np.load(pc / 'panel_cs.npz', allow_pickle=False) as z:
        idx = pd.DatetimeIndex(z['IDX']); cols = np.asarray(z['COLS']).astype(str)
    with np.load(pc / 'innov.npz', allow_pickle=False) as z:
        iidx = pd.DatetimeIndex(z['IDX']); icols = np.asarray(z['COLS']).astype(str)
    if not idx[:len(iidx)].equals(iidx):
        raise F.Refused('innov.npz 日期軸不是 panel_cs.npz 日期軸的前綴（面板結構不符）')
    if not np.array_equal(cols, icols):
        raise F.Refused('innov.npz 與 panel_cs.npz 代號不同（面板結構不符）')
    return dict(panel_last=idx[-1], innov_last=iidx[-1], panel_idx=idx, innov_idx=iidx)


def usable_last(panel_cache):
    """可用的最後一日＝min(panel 最後一日, innov 最後一日)（innov 必須涵蓋 END；截斷由 v3 處理）。"""
    i = panel_info(panel_cache)
    return min(i['panel_last'], i['innov_last'])


class _TruncNpz:
    """innov.npz 的截斷檢視：A、IDX 取前 k 列，其餘鍵原樣。"""

    def __init__(self, z, k):
        self._z, self._k = z, k
        self.files = z.files

    def __getitem__(self, key):
        v = self._z[key]
        return v[:self._k] if key in ('A', 'IDX') else v

    def close(self):
        self._z.close()


def configure(panel_cache, e50, end):
    old = dict(CACHE=SL.CACHE, E50=SL.E50_SPLICED, SL_END=SL.END, MX_END=MX.END)
    SL.CACHE = Path(panel_cache)
    SL.E50_SPLICED = Path(e50)
    SL.END = MX.END = pd.Timestamp(end)
    return old


def restore(old):
    SL.CACHE, SL.E50_SPLICED, SL.END, MX.END = old['CACHE'], old['E50'], old['SL_END'], old['MX_END']


def load(panel_cache, e50, end):
    """以延伸版路徑呼叫凍結 load_real()（END＝end），innov 依 END 截斷。回傳 (D, meta)；meta 含 manifest（實際讀到的輸入檔＋sha）。
    呼叫後 SL.CACHE／E50_SPLICED／END 維持設定值（同一程序內後續計算要用）。"""
    end = pd.Timestamp(end)
    info = panel_info(panel_cache)
    k = int((info['panel_idx'] <= end).sum())
    if k == 0:
        raise F.Refused(f'面板沒有 ≤ {end.date()} 的日期')
    if len(info['innov_idx']) < k:
        raise F.Refused(f'innov.npz 只到 {info["innov_last"].date()}，未涵蓋 END {end.date()} 內的面板最後一日 {info["panel_idx"][k - 1].date()}')
    innov_path = (Path(panel_cache) / 'innov.npz').resolve()
    orig = np.load

    def _load(file, *a, **kw):
        z = orig(file, *a, **kw)
        try:
            if isinstance(file, (str, Path)) and Path(file).resolve() == innov_path:
                return _TruncNpz(z, k)
        except OSError:
            pass
        return z
    configure(panel_cache, e50, end)
    np.load = _load
    try:
        with F.InputRecorder() as rec:
            D = L.load_real()
    finally:
        np.load = orig
    if len(D['IDX']) != k:
        raise F.Refused(f'載入後日期數 {len(D["IDX"])} ≠ 面板 ≤END 日期數 {k}')
    man = F.manifest_of(rec.files)
    meta = dict(panel_cache=str(SL.CACHE), e50=str(SL.E50_SPLICED), end=str(end.date()), idx_first=str(D['IDX'][0].date()),
                idx_last=str(D['IDX'][-1].date()), n_days=int(len(D['IDX'])), panel_last=str(info['panel_last'].date()),
                innov_last=str(info['innov_last'].date()), innov_truncated_rows=int(len(info['innov_idx']) - k), manifest=man)
    return D, meta


def hist_digests(panel_cache, e50, ref):
    """END＝2026-10-22 載入 → (d_digest, panel_digest, manifest)。"""
    D, meta = load(panel_cache, e50, F.HIST_END)
    dd, notes = F.d_digest(D, ref['ref_cols'])
    del D
    pdg = F.panel_digest(panel_cache, ref['ref_cols'])
    return dd, pdg, meta, notes


def real_gate(out, anchor, need_end, ref, now_utc=None):
    """真實模式閘門（picks_snapshot_v3、forward_eval_v3 共用；勘誤 2、3、4、5）。回傳 (選定輸入組 row, 驗收 row, 驗收 JSON)。不符 → Refused。
      (a) 正式紀錄全部與 git HEAD 相同、歷史只追加（check_records）。
      (b) 輸入組選擇（FORWARD_SPEC_v3 三-1，寫死）：依 inputs_registry.csv（已 commit）登錄順序，第一個「涵蓋 need_end（面板、innov、含息檔最後一日都 ≥ need_end）」
          的輸入組：若尚未驗收 → 拒（不得跳過先登錄者）；驗收 FAIL → 跳過看下一組；驗收 PASS → 選定。之後登錄的組一律不得取代。
      (c) 驗收紀錄：acceptance_v3_ledger.csv（已 commit）中該組的列（每組只驗收一次），JSON 檔在 forward/ 且 sha＝ledger 登記＝HEAD 版本；
          JSON 內 status PASS、manifest_sha256＝登錄值、nav_hist_sha256＝現檔＝CODE_v3 登記、acceptance_check_v3.py sha＝CODE_v3 登記、hist_ref sha＝CODE_v3 登記。
      （manifest 與現檔是否相同、≤2026-10-22 歷史摘要是否仍等於參考值，由呼叫端在載入後核對，見 verify_loaded_set／verify_hist。）"""
    F.check_records(out, anchor)
    reg = F.committed_rows(out, anchor, 'inputs_registry.csv')
    if not reg:
        raise F.Refused('inputs_registry.csv 沒有已 commit 的輸入組登錄（資料組交付後先以 register_inputs_v3.py 登錄並由總監 commit）')
    acc = F.committed_rows(out, anchor, 'acceptance_v3_ledger.csv')
    need = pd.Timestamp(need_end)
    chosen = None
    for r in reg:
        last = min(pd.Timestamp(r['panel_last_date']), pd.Timestamp(r['innov_last_date']), pd.Timestamp(r['e50_last_date']))
        if last < need:
            continue
        ar = [a for a in acc if a['set_id'] == r['set_id']]
        if not ar:
            raise F.Refused(f'輸入組 #{r["set_id"]}（第一個涵蓋 {need.date()} 的登錄組）尚未有已 commit 的驗收紀錄；依規則不得跳過，須先驗收')
        if ar[0]['status'] != 'PASS':
            continue
        chosen = (r, ar[0])
        break
    if chosen is None:
        raise F.Refused(f'沒有涵蓋 {need.date()} 且驗收 PASS 的已 commit 輸入組')
    r, a = chosen
    exp = F.read_code()
    jp = Path(out) / a['json_file']
    if Path(a['json_file']).name != a['json_file'] or not jp.exists():
        raise F.Refused(f'驗收 JSON {a["json_file"]} 不在 forward/')
    js = F.sha(jp)
    if js != a['json_sha256']:
        raise F.Refused(f'驗收 JSON sha {js[:16]}… 與 ledger 登記 {a["json_sha256"][:16]}… 不符')
    J = json.load(open(jp, encoding='utf-8'))
    probs = []
    want_official = anchor.kind == 'git'     # git 錨點（正式）→ 必須是正式驗收；模擬提交（只限測試、正式路徑禁用）→ 測試登錄流程的驗收
    if J.get('status') != 'PASS' or J.get('official') is not want_official or J.get('registered_flow') is not True:
        probs.append(f'JSON status {J.get("status")}／official {J.get("official")}／registered_flow {J.get("registered_flow")}')
    if J.get('set_id') != r['set_id'] or J.get('manifest_sha256') != r['manifest_sha256']:
        probs.append('JSON 的輸入組或 manifest 與登錄不符')
    if J.get('nav_hist_sha256') != F.sha(F.NAV_HIST) or J.get('nav_hist_sha256') != exp.get('nav_hist.csv.gz'):
        probs.append('JSON 的 nav_hist sha 與現檔／CODE_v3 不符')
    if J.get('code', {}).get('script_sha256') != exp.get('forward/acceptance_check_v3.py'):
        probs.append('JSON 的 acceptance_check_v3 sha 與 CODE_v3 不符')
    if J.get('hist_ref_sha256') != exp.get('forward/hist_ref_v3.json'):
        probs.append('JSON 的 hist_ref sha 與 CODE_v3 不符')
    for k in ('manifest_sha256', 'nav_hist_sha256', 'status'):
        if a.get(k) != str(J.get(k)):
            probs.append(f'ledger 與 JSON 的 {k} 不同')
    if probs:
        raise F.Refused('驗收紀錄核對不符：' + '；'.join(probs))
    return r, a, J


def verify_loaded_set(meta, set_row):
    m = meta['manifest']
    if m['manifest_sha256'] != set_row['manifest_sha256']:
        raise F.Refused(f'本次實際讀到的輸入檔（{m["n_files"]} 檔，manifest {m["manifest_sha256"][:16]}…）與選定輸入組 #{set_row["set_id"]}'
                        f'（{set_row["n_files"]} 檔，{set_row["manifest_sha256"][:16]}…）不同：輸入檔已被原地更新或換版。'
                        '依 FORWARD_SPEC_v3 三-1 不得改用其他組；此產出無法以選定組重現，須揭露')


def verify_hist(panel_cache, e50, ref):
    """閘門內重算 ≤2026-10-22 歷史摘要（不信任驗收 JSON 的自述）：任一不符 → Refused。"""
    dd, pdg, meta, notes = hist_digests(panel_cache, e50, ref)
    c1 = F.compare_digest(dd, ref['d_digest']); c2 = F.compare_digest(pdg, ref['panel_digest'])
    if not (c1['equal'] and c2['equal']):
        raise F.Refused(f'≤2026-10-22 歷史資料與參考摘要不同（載入後陣列差異 {c1["diff_keys"][:8]}；原始面板差異 {c2["diff_keys"][:8]}）')
    return meta
