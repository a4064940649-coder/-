#!/usr/bin/env python3
"""MIX-05 載入層驗收 v7（FWD-06；acceptance_check_v4～v6 原檔不改）。延伸輸入組登錄後、用於 picks_snapshot_v7／forward_eval_v7 之前執行。
PASS 的條件（事前寫死，全部成立；與 v5／v6 相同）：
  A1 nav：END＝2026-10-22 以延伸輸入載入，凍結引擎重算 nav_hist 15 欄，與 agents/mix05/nav_hist.csv.gz 逐位元組相同。
  A2 載入後陣列：逐位元組 sha 與 hist_ref_v3.json 相同。
  A3 原始面板 ≤2026-10-22：O、C、AMT、CHG、MK 與 innov A 逐位元組 sha 與 hist_ref_v3.json 相同。
  A5 前推區段（N4＋D2＋D5）：面板 2026-10-23～面板可用最後一日的 C、O、CHG、H、L、VOL、AMT 與 MK，與該組登錄時存下的 tsd 快照逐值相同（容差 0）。
  A6 含息檔（D1＋D13＋E2＋E3）：輸入組含息檔＝凍結 e50_spliced.csv 原檔逐字＋其後新增列；其後各列日報酬＝快照 0050 收盤比（相對容差 1e-6），
     除權息日依 git HEAD 已 commit 的事件來源精確核對，且事件須與 tsd 相符、息事件須 TWT49U 有該日（E2／F3）。
  A4 輸入檔 manifest：正式模式＝inputs_registry_v6.csv（v6／v7 共用）已 commit 的登錄值（manifest＝實際解析的位元組，D16）。v6 登錄的組可由本程式驗收。
E1＋F1（MON-56／57）：使用快照前先依登錄記錄的 git commit／blob 由已 commit 的 tsd 重建、逐值比對，並以 v7 規則（--full-history、每一個定案版本）重做定案核對；
不符 → rc5（未寫）。定案後修正須依 F2 放行（本次命令列 --accept）；放行內容寫入 JSON 的 releases。
E8：登錄後 tsd 的修正一律對 git HEAD 已 commit 的 tsd 比對、記入 JSON 與 tsd_revisions_v6.csv（不阻擋、不會略過）。
N6：執行前後重算 manifest；執行期間任何輸入檔（或 tsd 快照）被改動 → rc 5 拒絕，不寫 JSON、不寫 ledger，可重跑。
B（診斷，不作門檻）：END＝延伸面板可用最後一日，只比 ≤2026-10-22 的 nav。
正式模式（輸出資料夾＝forward/）：寫 forward/acceptance_v6_<組號>.json（只新建；檔名與 v6 共用）並追加 forward/acceptance_v6_ledger.csv（tool_version＝acceptance_check_v7）；每組只驗收一次。
測試模式：只寫 --out 指定的 JSON（不得在 forward/），A5／A6 對現行 tsd（--tsd-daily 只限測試）；加 --anchor-sim 時照正式流程（快照）寫入測試資料夾。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/v7/acceptance_check_v7.py --panel-cache <延伸面板快取> --e50 <延伸含息檔> [--accept <前 16 碼>] 2>&1 | tee -a forward/acceptance_v7_log.txt
回傳碼：0＝PASS；1＝FAIL（已記錄）；2＝tsd／事件檔未涵蓋（未寫）；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v7_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import hashlib as _hl
from pathlib import Path as _P
_SELF_SHA = _hl.sha256(_P(__file__).read_bytes()).hexdigest()   # D16：主程式啟動時讀到的位元組
import builtins as _bi
import io, gzip, json, time, argparse, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')   # 寫死正式路徑（輸出資料夾）
V7 = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward/v7')   # 寫死正式路徑（v7 程式所在）


def _lib():
    """D16：fwdv7lib 讀一次位元組，先與 CODE_v7 登記 sha 比對（有登記時），再以同一份位元組編譯執行。"""
    p = V7 / 'fwdv7lib.py'
    m = sys.modules.get('fwdv7lib')
    if m is None:
        b = p.read_bytes(); h = _hl.sha256(b).hexdigest()
        cf = V7.parent / 'CODE_v7.sha256'
        if cf.exists():
            reg = {x.split()[1]: x.split()[0] for x in cf.read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#') and len(x.split()) >= 2}
            if reg.get('forward/v7/fwdv7lib.py') not in (None, h):
                print(f'拒絕：fwdv7lib.py sha {h[:16]}… 與 CODE_v7 登記不符（D14／D16）'); sys.exit(5)
        m = type(sys)('fwdv7lib'); m.__file__ = str(p); m.__builtins__ = _bi
        sys.modules['fwdv7lib'] = m
        exec(compile(b, str(p), 'exec', dont_inherit=True), m.__dict__)
        m._LOADED_SHA['fwdv7lib'] = h
    if Path(m.__file__).resolve() != p:
        print(f'拒絕：fwdv7lib 載入自 {m.__file__}，不是正式路徑'); sys.exit(5)
    return m


F = _lib()
try:
    F.import_guard()
except F.Refused as _e:
    print(f'拒絕：{_e}'); sys.exit(5)
LD = F.load_module('loader_v7')
M = LD.M; L = LD.L; MX = LD.MX

LEDGER = 'acceptance_v6_ledger.csv'
LEDGER_COLS = ['run_utc', 'set_id', 'json_file', 'json_sha256', 'status', 'manifest_sha256', 'n_files', 'nav_hist_sha256', 'hist_ref_sha256',
               'script_sha256', 'code_v6_sha256', 'A_nav', 'A_D', 'A_panel', 'A_fwdseg', 'A_e50', 'tsd_snapshot_sha256', 'n_tsd_revisions',
               'B_needs_disclosure', 'tool_version']


def nav_frame(D):
    """與 run.py 產生 nav_hist.csv.gz 的程式逐行相同（同 v2 acceptance_check.nav_frame）。"""
    IDX = D['IDX']
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    g = L.regime_daily(D['E50C'])
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    me = M.complete_month_end_pos(IDX, 0)
    h = M.held_regime(g, me)
    e50 = pd.Series(D['E50C'], index=IDX)
    e50nav = e50.iloc[t0:] / e50.iloc[t0] * L.CAPITAL
    spec = [('M3', M.CELLS['M3'], 'me', 1.0), ('M4', M.CELLS['M4'], 'me', 1.0), ('C_SEL', M.C_SEL, 'me', 1.0),
            ('B3_daily', L.CELLS['B3'], 'daily', 1.0), ('B4_daily', L.CELLS['B4'], 'daily', 1.0),
            ('M3__x2', M.CELLS['M3'], 'me', 2.0), ('M4__x2', M.CELLS['M4'], 'me', 2.0), ('C_SEL__x2', M.C_SEL, 'me', 2.0)]
    runs = {}
    for nm, W, dk, ck in spec:
        runs[nm] = L.simulate(D, P, SC, W, g if dk == 'daily' else h, cost_k=ck)
    navs = {n: r['nav'] for n, r in runs.items()}
    navs['E50'] = e50nav
    nd = pd.DataFrame({n: navs[n] for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50', 'M3__x2', 'M4__x2', 'C_SEL__x2')})
    for n in ('M3', 'M4'):
        nd[f'{n}__stockfrac'] = runs[n]['frac']; nd[f'{n}__e50frac'] = runs[n]['frac_e']
    nd['regime_daily_close'] = pd.Series(g, index=IDX).reindex(nd.index)
    nd['regime_monthend_held'] = pd.Series(h, index=IDX).reindex(nd.index)
    nd.index.name = 'date'
    return nd.round(4)


def compare(nd, ref_text, upto=None):
    ref = pd.read_csv(io.StringIO(ref_text), index_col='date', parse_dates=['date'])
    if upto is not None:
        nd = nd[nd.index <= upto]
    buf = io.StringIO(); nd.to_csv(buf)
    new_text = buf.getvalue()
    new = pd.read_csv(io.StringIO(new_text), index_col='date', parse_dates=['date'])
    out = dict(bytes_identical=bool(new_text == ref_text), n_ref=int(len(ref)), n_new=int(len(new)),
               cols_equal=bool(list(new.columns) == list(ref.columns)), dates_equal=bool(new.index.equals(ref.index)))
    if out['cols_equal'] and out['dates_equal']:
        d = (new - ref).abs()
        out['max_abs_diff'] = {c: float(d[c].max()) for c in ref.columns}
        nz = d.max(axis=1)
        out['n_days_diff'] = int((nz > 0).sum())
        out['first_diff_date'] = str(nz[nz > 0].index[0].date()) if (nz > 0).any() else ''
        out['max_abs_diff_all'] = float(d.to_numpy().max())
    else:
        out['date_only_in_ref'] = [str(x.date()) for x in ref.index.difference(new.index)][:10]
        out['date_only_in_new'] = [str(x.date()) for x in new.index.difference(ref.index)][:10]
    out['zero'] = bool(out['bytes_identical'] or (out.get('max_abs_diff_all', 1) == 0 and out['dates_equal'] and out['cols_equal']))
    return out


def run(panel_cache, e50, out_dir=None, out=None, skip_b=False, code_file=None, anchor_sim=None, tsd_daily=None, _hook=None, e50_ref=None,
        tsd_sim=None, tsd_git_repo=None, events=None, twt_dir=None, accept=()):
    """_hook：只限測試（在 A1～A3、A5、A6 算完、最終 manifest 重算前呼叫，用來模擬執行中改檔）；正式資料夾一律拒絕。
    tsd_daily：只限測試（測試模式 A5／A6 的現行 tsd；登錄流程中＝模擬 tsd 工作目錄）。e50_ref、tsd_sim、tsd_git_repo、events：只限測試。"""
    t_start = time.time()
    F.set_operator(accept)
    out_dir = Path(out_dir) if out_dir else (Path(out).parent if out else F.FWD)
    official = F.is_official_dir(out_dir)
    if out is not None and F.is_official_dir(Path(out).parent) and not official:
        official = True
    registered = official or anchor_sim is not None
    try:
        if official and (code_file is not None or anchor_sim is not None or out is not None or tsd_daily is not None or _hook is not None
                         or e50_ref is not None or tsd_sim is not None or tsd_git_repo is not None or events is not None or twt_dir is not None):
            raise F.Refused('正式資料夾 forward/ 只接受預設 CODE_v7、預設 tsd、不接受 --anchor-sim、輸出檔名由程式決定')
        anchor = F.make_anchor(out_dir, anchor_sim, official) if registered else None
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor, script_sha=_SELF_SHA)
        ref = F.load_hist_ref()
        reg = None
        if registered:
            F.check_records(out_dir, anchor)
            regs = F.committed_rows(out_dir, anchor, LD.REG)
            if not regs:
                raise F.Refused(f'{LD.REG} 沒有已 commit 的輸入組登錄；先以 register_inputs_v7.py 登錄並 commit')
            done = {r['set_id'] for r in F.ever_rows(anchor, LEDGER)}
            LD._version_order(regs, 'tool_version', 'register_inputs_v6', 'register_inputs_v7', LD.REG)
            LD._version_order(F.committed_rows(out_dir, anchor, LEDGER), 'tool_version', 'acceptance_check_v6', 'acceptance_check_v7', LEDGER)
        files = LD.input_files(panel_cache, e50)
        for k, v in files.items():
            if not v.exists():
                raise F.Refused(f'輸入檔 {v} 不存在')
        if not registered:
            fn_test = Path(out) if out else Path(out_dir) / f"acceptance_v6_test_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
            if F.is_official_dir(fn_test.parent):
                raise F.Refused('測試模式不得寫入 forward/')
            if fn_test.exists() or F.is_symlink(fn_test):
                raise F.Refused(f'{fn_test} 已存在（只新建，不覆寫）')
        info = LD.panel_info(panel_cache)
        last = LD.usable_last(panel_cache)
        if last < F.HIST_END:
            raise F.Refused(f'面板可用最後一日 {last.date()} 早於 {F.HIST_END.date()}')
    except (F.Refused, F.DataError) as e:
        print(f'拒絕：{e}'); return 5
    ref_text = gzip.open(F.NAV_HIST, 'rt', encoding='utf-8', newline='').read()
    try:
        D, meta = LD.load(panel_cache, e50, F.HIST_END)
    except F.Refused as e:
        print(f'拒絕：{e}'); return 5
    man = meta.pop('manifest')
    src = None
    if registered:
        hit = [r for r in regs if r['manifest_sha256'] == man['manifest_sha256']]
        if not hit:
            print(f'拒絕：本次實際讀到的輸入檔 manifest {man["manifest_sha256"][:16]}…（{man["n_files"]} 檔）不在已 commit 的 {LD.REG}；'
                  '須先登錄（register_inputs_v7.py）並 commit'); return 5
        reg = hit[0]
        if reg['set_id'] in done:
            print(f'拒絕：輸入組 #{reg["set_id"]} 已有驗收紀錄（每組只驗收一次；換資料須登錄新組）'); return 5
        try:
            tg = F.make_tsd_git(anchor, official, tsd_sim, tsd_daily, tsd_git_repo)
            src, _ = LD.set_snapshot(out_dir, anchor, reg, None, tg)            # D5＋E1：只對登錄快照比對；快照先由 git 重建核對
        except F.NotReady as e:
            print(f'未寫（資料不足）：{e}'); return 2
        except F.Refused as e:
            print(f'拒絕：{e}'); return 5
    else:
        src = F.live_tsd(tsd_daily)
    R = dict(run_utc=F.utc_now(), tool='acceptance_check_v7', official=bool(official), registered_flow=bool(registered),
             set_id=reg['set_id'] if reg else '', panel_cache=str(Path(panel_cache)), e50=str(Path(e50)),
             panel_last_date=str(info['panel_last'].date()), innov_last_date=str(info['innov_last'].date()),
             manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], manifest=man['files'], manifest_post_hashed=man.get('post_hashed', []),
             nav_hist_sha256=F.sha(F.NAV_HIST), hist_ref_sha256=F.sha(F.HIST_REF), code=shas,
             tsd_snapshot_sha256=reg.get('tsd_snapshot_sha256', '') if reg else '', tsd_source=src.desc,
             tsd_git_check=(src.snap or {}).get('git_check', '') if src.snap is not None else '',
             rule='PASS＝A1 nav 15 欄逐位元組同 且 A2 載入後陣列摘要同 且 A3 原始面板摘要同 且 A5 前推區段（七欄＋MK）＝登錄 tsd 快照（E1：由 git 重建核對） 且 '
                  'A6 含息檔＝凍結檔逐字＋其後日報酬＝快照 0050 收盤比（相對 1e-6；除權息日依事件檔，E2） 且 A4 manifest＝登錄值；執行中輸入檔被改 → rc5 不記錄；B 為診斷')
    R['A_meta'] = meta
    R['A'] = compare(nav_frame(D), ref_text)
    dd, notes = F.d_digest(D, ref['ref_cols'])
    del D
    R['A_D'] = dict(F.compare_digest(dd, ref['d_digest']), notes=notes)
    R['A_panel'] = F.compare_digest(F.panel_digest(panel_cache, ref['ref_cols']), ref['panel_digest'])
    print(f"A1 nav（END＝{F.HIST_END.date()}）：逐位元組相同 {R['A']['bytes_identical']}；最大差 {R['A'].get('max_abs_diff_all')}；差異日數 {R['A'].get('n_days_diff')}")
    print(f"A2 載入後陣列：相同 {R['A_D']['equal']}；差異 {R['A_D']['diff_keys'][:10]}")
    print(f"A3 原始面板 ≤{F.HIST_END.date()}：相同 {R['A_panel']['equal']}；差異 {R['A_panel']['diff_keys'][:10]}")
    print(f"A4 輸入檔 {man['n_files']} 檔，manifest {man['manifest_sha256'][:16]}…" + (f"（登錄組 #{reg['set_id']}）" if reg else ''), flush=True)
    try:
        seg = F.segment_compare(panel_cache, last, src)
        a6 = LD.a6_check(e50, src, anchor, e50_ref, events, twt_dir)
    except F.NotReady as e:
        print(f'未寫（資料不足）：{e}'); return 2
    except F.Refused as e:
        print(f'拒絕：{e}'); return 5
    R['A5'] = seg
    R['A6'] = a6
    print(f"A5 前推區段 {seg['start']}～{seg['end']}（{seg['n_days']} 日；{'／'.join(seg['fields'])}）對 {src.desc}：相同 {seg['ok']}；不符 {seg['n_mismatch']} 筆 {seg['mismatch'][:3]}", flush=True)
    print(f"A6 含息檔：{'相同' if a6['ok'] else '不符'}；{a6['msg'][:300]}", flush=True)
    if not skip_b and last > F.HIST_END:
        try:
            D, mb = LD.load(panel_cache, e50, last)
            mb.pop('manifest')
            R['B_meta'] = mb
            R['B'] = compare(nav_frame(D), ref_text, upto=F.HIST_END)
            del D
            print(f"B（END＝{last.date()}，只比 ≤{F.HIST_END.date()}）：最大差 {R['B'].get('max_abs_diff_all')}；差異日數 {R['B'].get('n_days_diff')}；第一個差異日 {R['B'].get('first_diff_date')}")
        except Exception as e:             # 診斷：記錄、不中斷
            R['B'] = dict(error=f'{type(e).__name__}: {e}', zero=False)
            print(f"B 載入／計算失敗：{R['B']['error']}")
    else:
        R['B'] = dict(skipped=True, reason='--skip-b' if skip_b else f'面板可用最後一日＝{last.date()}，B 與 A 相同')
    revs, rmsg = ([], '測試模式（未登錄）：A5／A6 直接對現行 tsd，無快照可比')
    if registered and src.snap is not None and reg.get('tsd_snapshot_file'):
        try:
            revs, rmsg = F.committed_revisions(tg, src.snap, LD.panel_cols(panel_cache))   # D5＋E8：登錄後修正（對已 commit 的 tsd）只記錄
        except F.Refused as e:
            print(f'拒絕：{e}'); return 5
    R['tsd_revisions'] = dict(msg=rmsg, n=None if revs is None else len(revs), rows=(revs or [])[:50])
    R['releases'] = list(F.RELEASES_USED)                                  # F2：本次用到的放行（ERRATA 行、引入 commit、命令列確認）
    print(f'D5 事後修正比對：{rmsg}', flush=True)
    if _hook is not None:
        _hook()
    # N6：執行期間輸入檔（含快照）被改動 → 拒絕（rc5），不寫 JSON／ledger；可重跑
    man2 = F.manifest_of(list(man['files']))
    snap_changed = [src.snap['file']] if (src.snap is not None and reg and reg.get('tsd_snapshot_file') and F.sha(src.snap['file']) != src.snap['sha256']) else []
    tsd_changed = src.changed_files() if src.snap is None else []
    if man2['manifest_sha256'] != man['manifest_sha256'] or snap_changed or tsd_changed:
        ch = [p for p in man['files'] if man2['files'].get(p) != man['files'][p]]
        print(f'拒絕（N6／D15）：驗收執行期間輸入檔被改動 {(ch + snap_changed + tsd_changed)[:5]}；不寫 JSON、不寫 ledger。'
              + ('（測試模式的現行 tsd 在比對期間被更新：待 tsd 更新完成〔檔案 sha 連續兩次相同〕後重跑同一指令）' if tsd_changed else '')
              + ('待資料組確認檔案不再變動後重跑（若檔已還原為登錄值即可重跑；若未還原須登錄新組）' if registered else '')); return 5
    if reg and man['manifest_sha256'] != reg['manifest_sha256']:
        print('拒絕：manifest 與登錄值不同'); return 5
    fail = []
    if not R['A']['zero']:
        fail.append('A1 nav 不同')
    if not R['A_D']['equal']:
        fail.append('A2 載入後陣列不同')
    if not R['A_panel']['equal']:
        fail.append('A3 原始面板不同')
    if not seg['ok']:
        fail.append('A5 前推區段與 tsd 快照不同')
    if not a6['ok']:
        fail.append('A6 含息檔與凍結檔／tsd 快照 0050 不符')
    R['status'] = 'PASS' if not fail else 'FAIL'
    R['fail_reasons'] = fail
    R['B_needs_disclosure'] = bool(not R['B'].get('skipped') and not R['B'].get('zero'))
    R['runtime_sec'] = round(time.time() - t_start, 1)
    fn = Path(out_dir) / f"acceptance_v6_{reg['set_id']}.json" if registered else fn_test
    if fn.exists() or F.is_symlink(fn):
        print(f'拒絕：{fn} 已存在（只新建，不覆寫）'); return 5
    fn.parent.mkdir(parents=True, exist_ok=True)
    js = F.write_json_new(fn, R)
    nrev = 0
    if registered:
        F.append_row(Path(out_dir) / LEDGER, LEDGER_COLS, dict(run_utc=R['run_utc'], set_id=reg['set_id'], json_file=fn.name, json_sha256=js, status=R['status'],
                                                              manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], nav_hist_sha256=R['nav_hist_sha256'],
                                                              hist_ref_sha256=R['hist_ref_sha256'], script_sha256=shas['script_sha256'],
                                                              code_v6_sha256=shas['code_v6_sha256'], A_nav=R['A']['zero'], A_D=R['A_D']['equal'],
                                                              A_panel=R['A_panel']['equal'], A_fwdseg=seg['ok'], A_e50=a6['ok'],
                                                              tsd_snapshot_sha256=R['tsd_snapshot_sha256'], n_tsd_revisions=R['tsd_revisions']['n'],
                                                              B_needs_disclosure=R['B_needs_disclosure'], tool_version='acceptance_check_v7'))
        if revs:
            nrev = F.record_revisions(out_dir, anchor, revs, reg['set_id'], src.snap, 'acceptance_check_v7', R['run_utc'], tg.head)
    print(f"驗收 {R['status']}{('（' + '；'.join(fail) + '）') if fail else ''}（B 須揭露 {R['B_needs_disclosure']}）→ {fn}（sha256 {js}）"
          + (f'；tsd 事後修正新記 {nrev} 列（tsd_revisions_v6.csv）' if nrev else '')
          + ('；請總監 commit 驗收 JSON、acceptance_v6_ledger.csv（及 tsd_revisions_v6.csv）' if official else ''))
    return 0 if R['status'] == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--panel-cache', required=True)
    ap.add_argument('--e50', required=True)
    ap.add_argument('--out-dir', default=None, help='預設 forward/（正式）')
    ap.add_argument('--out', default=None, help='只限測試模式：輸出 JSON 路徑')
    ap.add_argument('--skip-b', action='store_true')
    ap.add_argument('--code-file', default=None, help='只限測試')
    ap.add_argument('--anchor-sim', default=None, help='只限測試：以快照資料夾模擬 git 提交歷史')
    ap.add_argument('--tsd-daily', default=None, help='只限測試：替代現行 tsd 上市日 K 資料夾（測試模式 A5／A6；登錄流程為事後修正比對）')
    ap.add_argument('--e50-ref', default=None, help='只限測試：替代凍結含息參考檔（A6）')
    ap.add_argument('--tsd-sim', default=None, help='只限測試：模擬 tsd 提交歷史資料夾')
    ap.add_argument('--tsd-git-repo', default=None, help='只限測試：另一個暫存 git repo（tsd 資料夾＝--tsd-daily）')
    ap.add_argument('--events', default=None, help='只限測試：替代 0050 除權息事件檔（E2；格式同 raw/e50_tr_official/etf_0050_events.csv）')
    ap.add_argument('--twt-dir', default=None, help='只限測試：替代 TWT49U 封存資料夾（F3；預設＝git HEAD 的 raw/twt49u/twse-exright）')
    ap.add_argument('--accept', action='append', default=[], help='F2：確認放行（ERRATA 已有的 FWD7-ACCEPT 記號 id 前綴；可多次）')
    a = ap.parse_args()
    sys.exit(run(a.panel_cache, a.e50, a.out_dir, a.out, a.skip_b, a.code_file, a.anchor_sim, a.tsd_daily, e50_ref=a.e50_ref, tsd_sim=a.tsd_sim,
                 tsd_git_repo=a.tsd_git_repo, events=a.events, twt_dir=a.twt_dir, accept=a.accept))


if __name__ == '__main__':
    main()
