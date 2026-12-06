#!/usr/bin/env python3
"""MIX-05 前推載入層 v4（FWD-03；loader_v3.py 原檔不改）。不改任何凍結程式。載入：由 fwdv4lib.load_module('loader_v4') 依明確路徑載入（N11）。
與 v3 相同：載入期間把 numpy.load 包一層，讀本次面板快取的 innov.npz 時回傳截到 END 的檢視；InputRecorder 記錄實際讀到的輸入檔（manifest）。
v4 修正（MON-54）：
  N4  real_gate 選定輸入組後，以 fwdv4lib.forward_segment_check 比對面板 2026-10-23～需要日的 C、O、CHG 與 tsd 上市日 K（容差 0）；不符 → 拒；
      tsd 尚未涵蓋需要日 → NotReady。
  N5  real_gate 對「驗收 FAIL」列不再直接跳過：JSON 必須存在、sha＝ledger＝HEAD、status FAIL、official、registered_flow、組號／manifest＝登錄值、
      acceptance_check_v4 sha＝CODE_v4、hist_ref／nav_hist sha 相符、fail_reasons 只含 A1／A2／A3／A5；並重算 JSON 所列的 FAIL 項目
      （該組面板三檔與含息檔 sha 須仍等於登錄 manifest，否則無法重現 → 拒）；所列項目一個都重現不了 → 拒（由總監查明）。
  紀錄檔名改為 v4：inputs_registry_v4.csv、acceptance_v4_ledger.csv、acceptance_v4_<組號>.json。
一律 python3 -I -B；本檔不寫任何檔。"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

F = sys.modules.get('fwdv4lib')
if F is None or Path(F.__file__).resolve() != Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward/fwdv4lib.py'):
    raise ImportError('loader_v4 必須在 fwdv4lib（正式路徑）載入後，以 fwdv4lib.load_module 載入')
M = F.load_frozen('mix05lib')
L = M.L
MX = M.MX
SL = MX.SL
FWD = F.FWD
MIX5 = F.MIX5

PANEL_FILES = ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv')
REG = 'inputs_registry_v4.csv'
ACC_LEDGER = 'acceptance_v4_ledger.csv'
FAIL_KINDS = ('A1', 'A2', 'A3', 'A5')


def input_files(panel_cache, e50):
    pc = Path(panel_cache)
    return {**{f: pc / f for f in PANEL_FILES}, 'e50_spliced': Path(e50)}


def panel_info(panel_cache):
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
    i = panel_info(panel_cache)
    return min(i['panel_last'], i['innov_last'])


class _TruncNpz:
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
    D, meta = load(panel_cache, e50, F.HIST_END)
    dd, notes = F.d_digest(D, ref['ref_cols'])
    del D
    pdg = F.panel_digest(panel_cache, ref['ref_cols'])
    return dd, pdg, meta, notes


def _check_acc_json(out, anchor, r, a, want_status, exp):
    """驗收 ledger 列 a（組 r）對應的 JSON：存在於 out、sha＝ledger＝HEAD、內容與登錄／CODE_v4 相符。回傳 JSON。"""
    jp = Path(out) / a['json_file']
    if Path(a['json_file']).name != a['json_file'] or not jp.exists() or F.is_symlink(jp):
        raise F.Refused(f'驗收 JSON {a["json_file"]}（組 #{r["set_id"]}，{a["status"]}）不在 forward/（或為符號連結）')
    js = F.sha(jp)
    hb = anchor.head(a['json_file'])
    if js != a['json_sha256'] or hb is None or F.sha_bytes(hb) != js:
        raise F.Refused(f'驗收 JSON {a["json_file"]} sha {js[:16]}… 與 ledger 登記 {a["json_sha256"][:16]}…／HEAD 不符')
    J = json.load(open(jp, encoding='utf-8'))
    probs = []
    want_official = anchor.kind == 'git'
    if J.get('status') != want_status or J.get('official') is not want_official or J.get('registered_flow') is not True:
        probs.append(f'JSON status {J.get("status")}／official {J.get("official")}／registered_flow {J.get("registered_flow")}（應為 {want_status}／{want_official}／True）')
    if J.get('set_id') != r['set_id'] or J.get('manifest_sha256') != r['manifest_sha256']:
        probs.append('JSON 的輸入組或 manifest 與登錄不符')
    if J.get('nav_hist_sha256') != F.sha(F.NAV_HIST) or J.get('nav_hist_sha256') != exp.get('nav_hist.csv.gz'):
        probs.append('JSON 的 nav_hist sha 與現檔／CODE_v4 不符')
    if J.get('code', {}).get('script_sha256') != exp.get('forward/acceptance_check_v4.py'):
        probs.append('JSON 的 acceptance_check_v4 sha 與 CODE_v4 不符')
    if J.get('hist_ref_sha256') != exp.get('forward/hist_ref_v3.json'):
        probs.append('JSON 的 hist_ref sha 與 CODE_v4 不符')
    for k in ('manifest_sha256', 'nav_hist_sha256', 'status'):
        if a.get(k) != str(J.get(k)):
            probs.append(f'ledger 與 JSON 的 {k} 不同')
    if probs:
        raise F.Refused(f'組 #{r["set_id"]} 驗收紀錄（{want_status}）核對不符：' + '；'.join(probs))
    return J


def reproduce_fail(r, J, ref, tsd_root=None):
    """N5：重算 FAIL JSON 所列的項目（A1／A2／A3／A5）。回傳 (重現的項目清單, 說明)。輸入檔已變 → Refused（無法重現）。"""
    kinds = []
    for x in J.get('fail_reasons') or []:
        k = str(x)[:2]
        if k not in FAIL_KINDS:
            raise F.Refused(f'組 #{r["set_id"]} 的 FAIL 原因「{x}」不是 A1／A2／A3／A5（v4 不會產生其他 FAIL 原因），拒跑；須總監查明')
        kinds.append(k)
    if not kinds:
        raise F.Refused(f'組 #{r["set_id"]} 的 FAIL JSON 沒有 fail_reasons，拒跑')
    man = J.get('manifest') or {}
    for key, p in input_files(r['panel_cache'], r['e50']).items():
        rp = str(Path(p).resolve())
        if rp not in man or not Path(rp).exists() or F.sha(rp) != man[rp]:
            raise F.Refused(f'組 #{r["set_id"]}（驗收 FAIL）的輸入檔 {rp} 已不等於登錄 manifest，無法重現 FAIL；依 FORWARD_SPEC_v4 三-1 (f) 資料組須保留每一登錄組的'
                            '面板與含息檔，拒跑（總監查明）')
    got, why = [], []
    if 'A2' in kinds or 'A3' in kinds or 'A1' in kinds:
        dd, pdg, _, _ = hist_digests(r['panel_cache'], r['e50'], ref)
        c2 = F.compare_digest(dd, ref['d_digest']); c3 = F.compare_digest(pdg, ref['panel_digest'])
        if 'A2' in kinds and not c2['equal']:
            got.append('A2'); why.append(f'A2 差 {c2["diff_keys"][:5]}')
        if 'A3' in kinds and not c3['equal']:
            got.append('A3'); why.append(f'A3 差 {c3["diff_keys"][:5]}')
        if 'A1' in kinds and not got:
            AC = F.load_module('acceptance_check_v4')
            import gzip
            D, _ = load(r['panel_cache'], r['e50'], F.HIST_END)
            cmp_ = AC.compare(AC.nav_frame(D), gzip.open(F.NAV_HIST, 'rt', encoding='utf-8', newline='').read())
            del D
            if not cmp_['zero']:
                got.append('A1'); why.append(f'A1 差異日數 {cmp_.get("n_days_diff")}')
    if 'A5' in kinds and 'A5' not in got:
        seg_end = pd.Timestamp(J.get('A5', {}).get('end') or usable_last(r['panel_cache']))
        seg = F.forward_segment_check(r['panel_cache'], seg_end, **({'root': tsd_root} if tsd_root else {}))
        if not seg['ok']:
            got.append('A5'); why.append(f'A5 不符 {seg["n_mismatch"]} 筆')
    return got, '；'.join(why)


def real_gate(out, anchor, need_end, ref, now_utc=None, tsd_root=None):
    """真實模式閘門（picks_snapshot_v4、forward_eval_v4 共用）。回傳 (選定輸入組 row, 驗收 row, 驗收 JSON, 前推區段核對 dict)。不符 → Refused。
      (a) 正式紀錄全部與 git HEAD 相同（check_records）。
      (b) 選組（FORWARD_SPEC_v4 三-1，寫死）：依 inputs_registry_v4.csv（已 commit）登錄順序，第一個涵蓋 need_end 的組：尚未驗收 → 拒；
          驗收 FAIL → 核對 FAIL 紀錄並重算 FAIL 項目（N5），重現 → 跳過，重現不了 → 拒；驗收 PASS → 選定。
      (c) 選定組的 PASS 紀錄核對（同 v3）。
      (d) N4：面板 2026-10-23～need_end 與 tsd 上市日 K 逐值相同，否則拒。"""
    F.check_records(out, anchor)
    reg = F.committed_rows(out, anchor, REG)
    if not reg:
        raise F.Refused(f'{REG} 沒有已 commit 的輸入組登錄（資料組交付後先以 register_inputs_v4.py 登錄並由總監 commit）')
    acc = F.committed_rows(out, anchor, ACC_LEDGER)
    exp = F.read_code()
    need = pd.Timestamp(need_end)
    chosen, skipped = None, []
    for r in reg:
        last = min(pd.Timestamp(r['panel_last_date']), pd.Timestamp(r['innov_last_date']), pd.Timestamp(r['e50_last_date']))
        if last < need:
            continue
        ar = [a for a in acc if a['set_id'] == r['set_id']]
        if not ar:
            raise F.Refused(f'輸入組 #{r["set_id"]}（第一個涵蓋 {need.date()} 的登錄組）尚未有已 commit 的驗收紀錄；依規則不得跳過，須先驗收')
        if len(ar) > 1:
            raise F.Refused(f'輸入組 #{r["set_id"]} 有 {len(ar)} 列驗收紀錄（每組只驗收一次），拒跑；須總監查明')
        if ar[0]['status'] == 'FAIL':
            J = _check_acc_json(out, anchor, r, ar[0], 'FAIL', exp)
            got, why = reproduce_fail(r, J, ref, tsd_root)
            if not got:
                raise F.Refused(f'輸入組 #{r["set_id"]} 驗收紀錄為 FAIL（{J.get("fail_reasons")}），但閘門重算後一項都無法重現（N5：疑似偽造或執行中被干擾），'
                                '拒跑；須總監查明，不得改選後登錄的組')
            skipped.append(f'#{r["set_id"]} FAIL（重現 {got}：{why}）')
            continue
        if ar[0]['status'] != 'PASS':
            raise F.Refused(f'輸入組 #{r["set_id"]} 驗收狀態 {ar[0]["status"]!r} 不是 PASS／FAIL，拒跑')
        chosen = (r, ar[0])
        break
    if chosen is None:
        raise F.Refused(f'沒有涵蓋 {need.date()} 且驗收 PASS 的已 commit 輸入組（跳過：{skipped}）')
    r, a = chosen
    J = _check_acc_json(out, anchor, r, a, 'PASS', exp)
    seg = F.forward_segment_check(r['panel_cache'], need, **({'root': tsd_root} if tsd_root else {}))
    if not seg['ok']:
        raise F.Refused(f'N4：選定輸入組 #{r["set_id"]} 的面板 {seg["start"]}～{seg["end"]} 與 tsd 上市日 K 不符 {seg["n_mismatch"]} 筆'
                        f'（例 {seg["mismatch"][:3]}）；拒跑，退回資料組並由總監查明')
    seg['skipped'] = skipped
    return r, a, J, seg


def verify_loaded_set(meta, set_row):
    m = meta['manifest']
    if m['manifest_sha256'] != set_row['manifest_sha256']:
        raise F.Refused(f'本次實際讀到的輸入檔（{m["n_files"]} 檔，manifest {m["manifest_sha256"][:16]}…）與選定輸入組 #{set_row["set_id"]}'
                        f'（{set_row["n_files"]} 檔，{set_row["manifest_sha256"][:16]}…）不同：輸入檔已被原地更新或換版。'
                        '依 FORWARD_SPEC_v4 三-1 不得改用其他組；此產出無法以選定組重現，須揭露')


def verify_hist(panel_cache, e50, ref):
    dd, pdg, meta, notes = hist_digests(panel_cache, e50, ref)
    c1 = F.compare_digest(dd, ref['d_digest']); c2 = F.compare_digest(pdg, ref['panel_digest'])
    if not (c1['equal'] and c2['equal']):
        raise F.Refused(f'≤2026-10-22 歷史資料與參考摘要不同（載入後陣列差異 {c1["diff_keys"][:8]}；原始面板差異 {c2["diff_keys"][:8]}）')
    return meta
