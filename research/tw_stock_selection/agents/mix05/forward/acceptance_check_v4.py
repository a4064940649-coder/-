#!/usr/bin/env python3
"""MIX-05 載入層驗收 v4（FWD-03；acceptance_check_v3.py 原檔不改）。延伸輸入組登錄後、用於 picks_snapshot_v4／forward_eval_v4 之前執行。
PASS 的條件（事前寫死，全部成立）：
  A1 nav：END＝2026-10-22 以延伸輸入載入，凍結引擎重算 nav_hist 15 欄，與 agents/mix05/nav_hist.csv.gz 逐位元組相同（同 v3）。
  A2 載入後陣列：逐位元組 sha 與 hist_ref_v3.json 相同（同 v3）。
  A3 原始面板 ≤2026-10-22：O、C、AMT、CHG、MK 與 innov A 逐位元組 sha 與 hist_ref_v3.json 相同（同 v3）。
  A5 前推區段（N4，v4 新增）：面板 2026-10-23～面板可用最後一日的 C、O、CHG 與 tsd 上市日 K 逐值相同（容差 0；fwdv4lib.forward_segment_check）。
  A4 輸入檔 manifest：正式模式＝inputs_registry_v4.csv 已 commit 的登錄值。
N6（v4）：執行前後重算 manifest；執行期間任何輸入檔被改動（或 tsd 檔在 A5 期間被改）→ rc 5 拒絕，不寫 JSON、不寫 ledger，可重跑（不再記成 FAIL）。
tsd 尚未涵蓋面板可用最後一日 → rc 2（等 tsd 更新），不寫。
B（診斷，不作門檻）：END＝延伸面板可用最後一日，只比 ≤2026-10-22 的 nav。
正式模式（輸出資料夾＝forward/）：寫 forward/acceptance_v4_<組號>.json（只新建）並追加 forward/acceptance_v4_ledger.csv；每組只驗收一次。
測試模式：只寫 --out 指定的 JSON（不得在 forward/）；加 --anchor-sim 時照正式流程寫入測試資料夾；--tsd-daily 只限測試。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/acceptance_check_v4.py --panel-cache <延伸面板快取> --e50 <延伸含息檔> 2>&1 | tee -a forward/acceptance_v4_log.txt
回傳碼：0＝PASS；1＝FAIL（已記錄）；2＝tsd 未涵蓋（未寫）；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v4_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import io, gzip, json, time, argparse, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')   # 寫死正式路徑


def _lib():
    p = FWD / 'fwdv4lib.py'
    m = sys.modules.get('fwdv4lib')
    if m is None:
        s = importlib.util.spec_from_file_location('fwdv4lib', str(p))
        m = importlib.util.module_from_spec(s); sys.modules['fwdv4lib'] = m; s.loader.exec_module(m)
    if Path(m.__file__).resolve() != p:
        print(f'拒絕：fwdv4lib 載入自 {m.__file__}，不是正式路徑'); sys.exit(5)
    return m


F = _lib()
try:
    F.import_guard()
except F.Refused as _e:
    print(f'拒絕：{_e}'); sys.exit(5)
LD = F.load_module('loader_v4')
M = LD.M; L = LD.L; MX = LD.MX

LEDGER = 'acceptance_v4_ledger.csv'
LEDGER_COLS = ['run_utc', 'set_id', 'json_file', 'json_sha256', 'status', 'manifest_sha256', 'n_files', 'nav_hist_sha256', 'hist_ref_sha256',
               'script_sha256', 'code_v4_sha256', 'A_nav', 'A_D', 'A_panel', 'A_fwdseg', 'B_needs_disclosure', 'tool_version']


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


def run(panel_cache, e50, out_dir=None, out=None, skip_b=False, code_file=None, anchor_sim=None, tsd_daily=None, _hook=None):
    """_hook：只限測試（在 A1～A3、A5 算完、最終 manifest 重算前呼叫，用來模擬執行中改檔）；正式資料夾一律拒絕。"""
    t_start = time.time()
    out_dir = Path(out_dir) if out_dir else (Path(out).parent if out else F.FWD)
    official = F.is_official_dir(out_dir)
    if out is not None and F.is_official_dir(Path(out).parent) and not official:
        official = True
    registered = official or anchor_sim is not None
    try:
        if official and (code_file is not None or anchor_sim is not None or out is not None or tsd_daily is not None or _hook is not None):
            raise F.Refused('正式資料夾 forward/ 只接受預設 CODE_v4、預設 tsd、不接受 --anchor-sim、輸出檔名由程式決定')
        anchor = F.make_anchor(out_dir, anchor_sim, official) if registered else None
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor)
        ref = F.load_hist_ref()
        reg = None
        if registered:
            F.check_records(out_dir, anchor)
            regs = F.committed_rows(out_dir, anchor, LD.REG)
            if not regs:
                raise F.Refused(f'{LD.REG} 沒有已 commit 的輸入組登錄；先以 register_inputs_v4.py 登錄並 commit')
            done = {r['set_id'] for r in F.ever_rows(anchor, LEDGER)}
        files = LD.input_files(panel_cache, e50)
        for k, v in files.items():
            if not v.exists():
                raise F.Refused(f'輸入檔 {v} 不存在')
        if not registered:
            fn_test = Path(out) if out else Path(out_dir) / f"acceptance_v4_test_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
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
    D, meta = LD.load(panel_cache, e50, F.HIST_END)
    man = meta.pop('manifest')
    if registered:
        hit = [r for r in regs if r['manifest_sha256'] == man['manifest_sha256']]
        if not hit:
            print(f'拒絕：本次實際讀到的輸入檔 manifest {man["manifest_sha256"][:16]}…（{man["n_files"]} 檔）不在已 commit 的 {LD.REG}；'
                  '須先登錄（register_inputs_v4.py）並 commit'); return 5
        reg = hit[0]
        if reg['set_id'] in done:
            print(f'拒絕：輸入組 #{reg["set_id"]} 已有驗收紀錄（每組只驗收一次；換資料須登錄新組）'); return 5
    R = dict(run_utc=F.utc_now(), tool='acceptance_check_v4', official=bool(official), registered_flow=bool(registered),
             set_id=reg['set_id'] if reg else '', panel_cache=str(Path(panel_cache)), e50=str(Path(e50)),
             panel_last_date=str(info['panel_last'].date()), innov_last_date=str(info['innov_last'].date()),
             manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], manifest=man['files'],
             nav_hist_sha256=F.sha(F.NAV_HIST), hist_ref_sha256=F.sha(F.HIST_REF), code=shas,
             rule='PASS＝A1 nav 15 欄逐位元組同 且 A2 載入後陣列摘要同 且 A3 原始面板摘要同 且 A5 前推區段＝tsd 上市日 K 且 A4 manifest＝登錄值；'
                  '執行中輸入檔被改 → rc5 不記錄；B 為診斷')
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
        seg = F.forward_segment_check(panel_cache, last, **({'root': tsd_daily} if tsd_daily else {}))
    except F.NotReady as e:
        print(f'未寫（資料不足）：{e}'); return 2
    R['A5'] = seg
    print(f"A5 前推區段 {seg['start']}～{seg['end']}（{seg['n_days']} 日）對 tsd 上市日 K：相同 {seg['ok']}；不符 {seg['n_mismatch']} 筆 {seg['mismatch'][:3]}", flush=True)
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
    if _hook is not None:
        _hook()
    # N6：執行期間輸入檔（含 A5 讀的 tsd 檔）被改動 → 拒絕（rc5），不寫 JSON／ledger；可重跑
    man2 = F.manifest_of(list(man['files']))
    tsd_changed = [f for f, h in seg['tsd_files'] if not Path(f).exists() or F.sha(f) != h]
    if man2['manifest_sha256'] != man['manifest_sha256'] or tsd_changed:
        ch = [p for p in man['files'] if man2['files'].get(p) != man['files'][p]]
        print(f'拒絕（N6）：驗收執行期間輸入檔被改動 {(ch + tsd_changed)[:5]}；不寫 JSON、不寫 ledger。待資料組確認檔案不再變動後重跑'
              + ('（若檔已還原為登錄值即可重跑；若未還原須登錄新組）' if registered else '')); return 5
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
        fail.append('A5 前推區段與 tsd 上市日 K 不同')
    R['status'] = 'PASS' if not fail else 'FAIL'
    R['fail_reasons'] = fail
    R['B_needs_disclosure'] = bool(not R['B'].get('skipped') and not R['B'].get('zero'))
    R['runtime_sec'] = round(time.time() - t_start, 1)
    fn = Path(out_dir) / f"acceptance_v4_{reg['set_id']}.json" if registered else fn_test
    if fn.exists() or F.is_symlink(fn):
        print(f'拒絕：{fn} 已存在（只新建，不覆寫）'); return 5
    fn.parent.mkdir(parents=True, exist_ok=True)
    js = F.write_json_new(fn, R)
    if registered:
        F.append_row(Path(out_dir) / LEDGER, LEDGER_COLS, dict(run_utc=R['run_utc'], set_id=reg['set_id'], json_file=fn.name, json_sha256=js, status=R['status'],
                                                              manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], nav_hist_sha256=R['nav_hist_sha256'],
                                                              hist_ref_sha256=R['hist_ref_sha256'], script_sha256=shas['script_sha256'],
                                                              code_v4_sha256=shas['code_v4_sha256'], A_nav=R['A']['zero'], A_D=R['A_D']['equal'],
                                                              A_panel=R['A_panel']['equal'], A_fwdseg=seg['ok'], B_needs_disclosure=R['B_needs_disclosure'],
                                                              tool_version='acceptance_check_v4'))
    print(f"驗收 {R['status']}{('（' + '；'.join(fail) + '）') if fail else ''}（B 須揭露 {R['B_needs_disclosure']}）→ {fn}（sha256 {js}）"
          + ('；請總監 commit 驗收 JSON 與 acceptance_v4_ledger.csv' if official else ''))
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
    ap.add_argument('--tsd-daily', default=None, help='只限測試：替代 tsd 上市日 K 資料夾（A5）')
    a = ap.parse_args()
    sys.exit(run(a.panel_cache, a.e50, a.out_dir, a.out, a.skip_b, a.code_file, a.anchor_sim, a.tsd_daily))


if __name__ == '__main__':
    main()
