#!/usr/bin/env python3
"""MIX-05 前推載入層 v5（FWD-04；loader_v4.py 原檔不改）。不改任何凍結程式。由 fwdv5lib.load_module('loader_v5') 依明確路徑載入（N11／D16）。
configure、restore、load、panel_info、usable_last、hist_digests、verify_hist、verify_loaded_set 與 v4 逐 AST 相同（test_v5/test_v5_rules_ast.py）；
load() 的 manifest 由 fwdv5lib.InputRecorder 以「實際解析的位元組」計算（D16）。
v5 修正（MON-55）：
  D2  A5／N4 比對七欄＋MK（fwdv5lib.segment_compare）。
  D3  FAIL 重現的 A5 終點一律＝該組面板可用最後一日（usable_last），且 JSON 的 A5.end 必須等於它，否則拒（疑似偽造）。
  D4  FAIL JSON 的逐檔 manifest 必須：重算的 manifest_sha256＝登錄值＝JSON 值，且與已 commit 的 inputs_manifest_v5_<組號>.json 逐檔相同。
  D5  A5／A6／N4 一律對登錄時存下的 tsd 快照（tsd_snapshot_v5_<組號>.parquet，sha＝登錄值）比對；現行 tsd 的事後修正只記錄、不阻擋。
  D1  A6（新增）：輸入組含息檔＝凍結檔逐字＋其後新增列（D13），其後各列日報酬＝快照 0050 收盤比（同 monthly_check_v5）。
一律 python3 -I -B；本檔不寫任何檔（事後修正紀錄由呼叫端寫）。"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

F = sys.modules.get('fwdv5lib')
if F is None or Path(F.__file__).resolve() != Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward/v5/fwdv5lib.py'):
    raise ImportError('loader_v5 必須在 fwdv5lib（正式路徑）載入後，以 fwdv5lib.load_module 載入')
M = F.load_frozen('mix05lib')
L = M.L
MX = M.MX
SL = MX.SL
FWD = F.FWD
MIX5 = F.MIX5

PANEL_FILES = ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv')
REG = 'inputs_registry_v5.csv'
ACC_LEDGER = 'acceptance_v5_ledger.csv'
FAIL_KINDS = ('A1', 'A2', 'A3', 'A5', 'A6')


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


def panel_cols(panel_cache):
    with np.load(Path(panel_cache) / 'panel_cs.npz', allow_pickle=False) as z:
        return [str(c) for c in np.asarray(z['COLS']).astype(str)]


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


# ---------------------------------------------------------------- D5／D1 共用：登錄快照與 A6
def registered_manifest(out, anchor, r):
    """已 commit 的 inputs_manifest_v5_<組號>.json（HEAD 版本；sha＝登錄列 manifest_file_sha256）。"""
    name = r.get('manifest_file') or ''
    if Path(name).name != name or not name.startswith('inputs_manifest_v5_'):
        raise F.Refused(f'組 #{r["set_id"]} 登錄列的 manifest_file {name!r} 不合規')
    hb = anchor.head(name)
    if hb is None or F.sha_bytes(hb) != r.get('manifest_file_sha256'):
        raise F.Refused(f'組 #{r["set_id"]} 的 {name} 未 commit 或 sha 與登錄列不符')
    Jm = json.loads(hb.decode('utf-8'))
    if Jm.get('set_id') != r['set_id'] or Jm.get('manifest_sha256') != r['manifest_sha256'] or \
            F.manifest_sha_of(Jm.get('files') or {}) != r['manifest_sha256']:
        raise F.Refused(f'組 #{r["set_id"]} 的 {name} 內容（組號／manifest）與登錄列不符')
    return Jm


def set_snapshot(out, anchor, r, Jm=None):
    """D5：該組的 tsd 快照（forward/ 中已 commit 的記錄檔；sha＝登錄值）→ TsdSource。"""
    Jm = Jm if Jm is not None else registered_manifest(out, anchor, r)
    meta = Jm.get('tsd_snapshot') or {}
    fn = r.get('tsd_snapshot_file') or ''
    if not fn:
        return F.TsdSource(snapshot=dict(df=pd.DataFrame(columns=list(F.TSD_COLS)), market_days=pd.DatetimeIndex([]), start=F.FWD_SEG_START,
                                         end=F.FWD_SEG_START - pd.Timedelta(days=1), file='(無：前推區段為空)', sha256='')), Jm
    if Path(fn).name != fn or meta.get('sha256') != r.get('tsd_snapshot_sha256'):
        raise F.Refused(f'組 #{r["set_id"]} 的 tsd 快照登錄（{fn}）與 manifest JSON 不一致（D5）')
    snap = F.load_snapshot(Path(out) / fn, r['tsd_snapshot_sha256'], meta)
    return F.TsdSource(snapshot=snap), Jm


def a6_check(e50_path, src, anchor=None, e50_ref=None):
    """A6（D1＋D13）：輸入組含息檔＝凍結檔逐字＋其後新增列，凍結檔最後一日之後各列日報酬＝tsd（快照）0050 收盤比。回傳 dict(ok, msg)。"""
    ref, ref_raw, ref_src = F.load_e50_ref(anchor if (anchor is not None and anchor.kind == 'git') else None, e50_ref)
    raw, h = F.read_once(e50_path)
    try:
        e50 = F.read_strict(e50_path, ['adj'], data=raw)
        m1 = F.e50_ref_check(e50, ref, raw, ref_raw)
        m2 = F.e50_fwd_check(e50, ref.index[-1], src)
        return dict(ok=True, msg=f'{m1}；{m2}', e50_sha256=h, ref=ref_src)
    except F.DataError as e:
        return dict(ok=False, msg=str(e), e50_sha256=h, ref=ref_src)


def _check_acc_json(out, anchor, r, a, want_status, exp):
    """驗收 ledger 列 a（組 r）對應的 JSON：存在於 out、sha＝ledger＝HEAD、內容與登錄／CODE_v5 相符。回傳 JSON。"""
    jp = Path(out) / a['json_file']
    if Path(a['json_file']).name != a['json_file'] or not jp.exists() or F.is_symlink(jp):
        raise F.Refused(f'驗收 JSON {a["json_file"]}（組 #{r["set_id"]}，{a["status"]}）不在 forward/（或為符號連結）')
    jb, js = F.read_once(jp)
    hb = anchor.head(a['json_file'])
    if js != a['json_sha256'] or hb is None or F.sha_bytes(hb) != js:
        raise F.Refused(f'驗收 JSON {a["json_file"]} sha {js[:16]}… 與 ledger 登記 {a["json_sha256"][:16]}…／HEAD 不符')
    J = json.loads(jb.decode('utf-8'))
    probs = []
    want_official = anchor.kind == 'git'
    if J.get('status') != want_status or J.get('official') is not want_official or J.get('registered_flow') is not True:
        probs.append(f'JSON status {J.get("status")}／official {J.get("official")}／registered_flow {J.get("registered_flow")}（應為 {want_status}／{want_official}／True）')
    if J.get('set_id') != r['set_id'] or J.get('manifest_sha256') != r['manifest_sha256']:
        probs.append('JSON 的輸入組或 manifest 與登錄不符')
    if J.get('nav_hist_sha256') != F.sha(F.NAV_HIST) or J.get('nav_hist_sha256') != exp.get('nav_hist.csv.gz'):
        probs.append('JSON 的 nav_hist sha 與現檔／CODE_v5 不符')
    if J.get('code', {}).get('script_sha256') != exp.get('forward/v5/acceptance_check_v5.py'):
        probs.append('JSON 的 acceptance_check_v5 sha 與 CODE_v5 不符')
    if J.get('hist_ref_sha256') != exp.get('forward/hist_ref_v3.json'):
        probs.append('JSON 的 hist_ref sha 與 CODE_v5 不符')
    if J.get('tsd_snapshot_sha256', '') != r.get('tsd_snapshot_sha256', ''):
        probs.append('JSON 的 tsd 快照 sha 與登錄不符（D5）')
    for k in ('manifest_sha256', 'nav_hist_sha256', 'status'):
        if a.get(k) != str(J.get(k)):
            probs.append(f'ledger 與 JSON 的 {k} 不同')
    if probs:
        raise F.Refused(f'組 #{r["set_id"]} 驗收紀錄（{want_status}）核對不符：' + '；'.join(probs))
    return J


def reproduce_fail(r, J, ref, out=None, anchor=None, Jm=None, src=None, e50_ref=None):
    """N5＋D3＋D4：重算 FAIL JSON 所列的項目（A1／A2／A3／A5／A6）。回傳 (重現的項目清單, 說明)。
    D4：JSON 逐檔 manifest 重算 sha 必須＝登錄 manifest_sha256＝JSON 值，且＝已 commit 的 inputs_manifest_v5_<組號>.json 逐檔；輸入檔現檔 sha 必須仍＝登錄值。
    D3：A5 一律以該組面板可用最後一日為終點；JSON 的 A5.end 不等於它 → 拒。"""
    kinds = []
    for x in J.get('fail_reasons') or []:
        k = str(x)[:2]
        if k not in FAIL_KINDS:
            raise F.Refused(f'組 #{r["set_id"]} 的 FAIL 原因「{x}」不是 A1／A2／A3／A5／A6（v5 不會產生其他 FAIL 原因），拒跑；須總監查明')
        kinds.append(k)
    if not kinds:
        raise F.Refused(f'組 #{r["set_id"]} 的 FAIL JSON 沒有 fail_reasons，拒跑')
    man = J.get('manifest') or {}
    if F.manifest_sha_of(man) != r['manifest_sha256'] or J.get('manifest_sha256') != r['manifest_sha256']:
        raise F.Refused(f'D4：組 #{r["set_id"]} 的 FAIL JSON 逐檔 manifest 重算的 sha {F.manifest_sha_of(man)[:16]}… 與登錄 manifest_sha256 '
                        f'{r["manifest_sha256"][:16]}… 不符（JSON 內容與登錄不一致：疑似偽造），拒跑；須總監查明')
    if Jm is not None and dict(Jm.get('files') or {}) != dict(man):
        raise F.Refused(f'D4：組 #{r["set_id"]} 的 FAIL JSON 逐檔 manifest 與已 commit 的 {r.get("manifest_file")} 不同，拒跑；須總監查明')
    for key, p in input_files(r['panel_cache'], r['e50']).items():
        rp = str(Path(p).resolve())
        if rp not in man or not Path(rp).exists() or F.sha(rp) != man[rp]:
            raise F.Refused(f'組 #{r["set_id"]}（驗收 FAIL）的輸入檔 {rp} 已不等於登錄 manifest，無法重現 FAIL；依 FORWARD_SPEC_v5 三-1 (f) 資料組須保留每一登錄組的'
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
            AC = F.load_module('acceptance_check_v5')
            import gzip
            D, _ = load(r['panel_cache'], r['e50'], F.HIST_END)
            cmp_ = AC.compare(AC.nav_frame(D), gzip.open(F.NAV_HIST, 'rt', encoding='utf-8', newline='').read())
            del D
            if not cmp_['zero']:
                got.append('A1'); why.append(f'A1 差異日數 {cmp_.get("n_days_diff")}')
    if 'A5' in kinds and 'A5' not in got:
        ul = usable_last(r['panel_cache'])
        if str((J.get('A5') or {}).get('end')) != str(ul.date()):
            raise F.Refused(f'D3：組 #{r["set_id"]} 的 FAIL JSON A5.end＝{(J.get("A5") or {}).get("end")!r} 不是該組面板可用最後一日 {ul.date()}'
                            '（acceptance_check_v5 一律以此為終點；JSON 疑似偽造），拒跑；須總監查明')
        seg = F.segment_compare(r['panel_cache'], ul, src)
        if not seg['ok']:
            got.append('A5'); why.append(f'A5 不符 {seg["n_mismatch"]} 筆（終點 {ul.date()}，{src.desc}）')
    if 'A6' in kinds and 'A6' not in got:
        a6 = a6_check(r['e50'], src, anchor, e50_ref)
        if not a6['ok']:
            got.append('A6'); why.append(f'A6 不符：{a6["msg"][:120]}')
    return got, '；'.join(why)


def real_gate(out, anchor, need_end, ref, now_utc=None, tsd_root=None, e50_ref=None):
    """真實模式閘門（picks_snapshot_v5、forward_eval_v5 共用）。回傳 (選定輸入組 row, 驗收 row, 驗收 JSON, 前推區段核對 dict)。不符 → Refused。
      (a) 正式紀錄全部與 git HEAD 相同（check_records；含 D8／D10）。
      (b) 選組（FORWARD_SPEC_v5 三-1，寫死）：依 inputs_registry_v5.csv（已 commit）登錄順序，第一個涵蓋 need_end 的組：尚未驗收 → 拒；
          驗收 FAIL → 核對 FAIL 紀錄（D4）並重算 FAIL 項目（N5、D3），重現 → 跳過，重現不了 → 拒；驗收 PASS → 選定。
      (c) 選定組的 PASS 紀錄核對。
      (d) N4＋D2＋D5：面板 2026-10-23～need_end 與該組 tsd 快照逐值相同（七欄＋MK），A6 含息檔核對成立，否則拒。
      (e) D5：現行 tsd 與快照的差異（事後修正）放在 seg['revisions']，由呼叫端記錄；不阻擋。tsd_root 只限測試（現行 tsd 資料夾）。"""
    F.check_records(out, anchor)
    reg = F.committed_rows(out, anchor, REG)
    if not reg:
        raise F.Refused(f'{REG} 沒有已 commit 的輸入組登錄（資料組交付後先以 register_inputs_v5.py 登錄並由總監 commit）')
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
            Jm = registered_manifest(out, anchor, r)
            src, _ = set_snapshot(out, anchor, r, Jm)
            got, why = reproduce_fail(r, J, ref, out, anchor, Jm, src, e50_ref)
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
    src, Jm = set_snapshot(out, anchor, r)
    seg = F.segment_compare(r['panel_cache'], need, src)
    if not seg['ok']:
        raise F.Refused(f'N4：選定輸入組 #{r["set_id"]} 的面板 {seg["start"]}～{seg["end"]} 與該組 tsd 快照不符 {seg["n_mismatch"]} 筆'
                        f'（例 {seg["mismatch"][:3]}）；面板在驗收後被改動，拒跑，退回資料組並由總監查明')
    a6 = a6_check(r['e50'], src, anchor, e50_ref)
    if not a6['ok']:
        raise F.Refused(f'A6：選定輸入組 #{r["set_id"]} 的含息檔核對不符（{a6["msg"][:300]}）；拒跑，退回資料組並由總監查明')
    seg['a6'] = a6['msg']
    seg['skipped'] = skipped
    seg['snapshot'] = src.snap
    seg['revisions'] = F.tsd_revisions(src.snap, tsd_root or F.TSD_DAILY) if r.get('tsd_snapshot_file') else ([], '前推區段為空，無快照')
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
