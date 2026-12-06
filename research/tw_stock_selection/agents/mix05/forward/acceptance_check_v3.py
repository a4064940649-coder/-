#!/usr/bin/env python3
"""MIX-05 載入層驗收 v3（FWD-02；acceptance_check.py 原檔不改）。延伸輸入組接上後、用於 picks_snapshot_v3／forward_eval_v3 之前執行。
以 loader_v3（只換路徑；innov 依 END 截斷）在 END＝2026-10-22 載入，PASS 的條件（事前寫死，全部成立）：
  A1 nav：凍結引擎重跑 nav_hist 15 欄 4,619 日，四捨五入 4 位的 CSV 與 agents/mix05/nav_hist.csv.gz 逐位元組相同（同 v2）。
  A2 載入後陣列：凍結 load_real() 的 D 每個陣列（依參考代號對齊；REV 只比 ≤2026-09 月份；FIN 依代號排序）逐位元組 sha 與 hist_ref_v3.json 相同（勘誤 5b）。
  A3 原始面板：panel_cs 的 O、C、AMT、CHG、MK 與 innov A ≤2026-10-22 列逐位元組 sha 與 hist_ref_v3.json 相同（勘誤 5b；MON-53 AC1 1216×1.2 會在此 FAIL）。
  A4 輸入檔：載入期間實際讀到的每一個輸入檔（面板快取三檔、含息檔、本益比、處置／全額交割、月營收、財報＋filing_dates、利率、TWT49U、減資表…）
     的 sha 全部記入 manifest；執行前後 manifest 相同；正式模式下 manifest 必須等於 inputs_registry.csv 已 commit 的登錄值（勘誤 5a）。
B（診斷，不作門檻）：END＝延伸面板可用最後一日，只比 ≤2026-10-22 的 nav（同 v2）。
正式模式（輸出資料夾＝forward/，以 inode 辨識）：
  - 程式與依賴須與 CODE_v3 相符且已 commit；正式紀錄須與 git HEAD 相同（勘誤 2）；輸入組須已登錄且已 commit；每組只驗收一次（已有紀錄 → 拒）。
  - 寫 forward/acceptance_v3_<組號>.json（只新建）並追加 forward/acceptance_v3_ledger.csv（勘誤 3：JSON sha、狀態、manifest、nav_hist、程式 sha 入 ledger）。
    跑完由總監 commit 兩檔；下游閘門只認已 commit 的 ledger 列。
測試模式（其他資料夾）：只寫 --out 指定的 JSON（registered_flow false），下游閘門一律不認；加 --anchor-sim（測試）時照正式流程寫入測試資料夾。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/acceptance_check_v3.py --panel-cache <延伸面板快取> --e50 <延伸含息檔>      （正式；輸出 forward/）
回傳碼：0＝PASS；1＝FAIL；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v3_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import io, gzip, json, time, argparse
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')   # 寫死正式路徑（不依執行檔位置推導；MON-53 MC18）
sys.path.insert(0, str(FWD.parent))
sys.path.insert(0, str(FWD))
import fwdv3lib as F  # noqa: E402
if Path(F.__file__).resolve() != FWD / 'fwdv3lib.py':
    print(f'拒絕：fwdv3lib 載入自 {F.__file__}，不是正式路徑'); sys.exit(5)
import loader_v3 as LD  # noqa: E402
M = LD.M; L = LD.L; MX = LD.MX

LEDGER = 'acceptance_v3_ledger.csv'
LEDGER_COLS = ['run_utc', 'set_id', 'json_file', 'json_sha256', 'status', 'manifest_sha256', 'n_files', 'nav_hist_sha256', 'hist_ref_sha256',
               'script_sha256', 'code_v3_sha256', 'A_nav', 'A_D', 'A_panel', 'B_needs_disclosure']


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


def run(panel_cache, e50, out_dir=None, out=None, skip_b=False, code_file=None, anchor_sim=None):
    t_start = time.time()
    out_dir = Path(out_dir) if out_dir else (Path(out).parent if out else F.FWD)
    official = F.is_official_dir(out_dir)
    if out is not None and F.is_official_dir(Path(out).parent) and not official:
        official = True
    registered = official or anchor_sim is not None
    try:
        if official and (code_file is not None or anchor_sim is not None or out is not None):
            raise F.Refused('正式資料夾 forward/ 只接受預設 CODE_v3、不接受 --anchor-sim、輸出檔名由程式決定')
        anchor = F.make_anchor(out_dir, anchor_sim, official) if registered else None
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor)
        ref = F.load_hist_ref()
        exp = F.read_code(code_file or F.CODE_V3)
        reg = None
        if registered:
            F.check_records(out_dir, anchor)
            regs = F.committed_rows(out_dir, anchor, 'inputs_registry.csv')
            if not regs:
                raise F.Refused('inputs_registry.csv 沒有已 commit 的輸入組登錄；先以 register_inputs_v3.py 登錄並 commit')
            done = {r['set_id'] for r in F.ever_rows(anchor, LEDGER)}
        files = LD.input_files(panel_cache, e50)
        for k, v in files.items():
            if not v.exists():
                raise F.Refused(f'輸入檔 {v} 不存在')
        if not registered:
            fn_test = Path(out) if out else Path(out_dir) / f"acceptance_v3_test_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
            if F.is_official_dir(fn_test.parent):
                raise F.Refused('測試模式不得寫入 forward/')
            if fn_test.exists():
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
            print(f'拒絕：本次實際讀到的輸入檔 manifest {man["manifest_sha256"][:16]}…（{man["n_files"]} 檔）不在已 commit 的 inputs_registry.csv；'
                  '須先登錄（register_inputs_v3.py）並 commit'); return 5
        reg = hit[0]
        if reg['set_id'] in done:
            print(f'拒絕：輸入組 #{reg["set_id"]} 已有驗收紀錄（每組只驗收一次；換資料須登錄新組）'); return 5
    R = dict(run_utc=F.utc_now(), tool='acceptance_check_v3', official=bool(official), registered_flow=bool(registered),
             set_id=reg['set_id'] if reg else '', panel_cache=str(Path(panel_cache)), e50=str(Path(e50)),
             panel_last_date=str(info['panel_last'].date()), innov_last_date=str(info['innov_last'].date()),
             manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], manifest=man['files'],
             nav_hist_sha256=F.sha(F.NAV_HIST), hist_ref_sha256=F.sha(F.HIST_REF), code=shas,
             rule='PASS＝A1 nav 15 欄逐位元組同 且 A2 載入後陣列摘要同 且 A3 原始面板摘要同 且 A4 執行前後輸入檔 manifest 不變（正式：＝登錄值）；B 為診斷')
    R['A_meta'] = meta
    R['A'] = compare(nav_frame(D), ref_text)
    dd, notes = F.d_digest(D, ref['ref_cols'])
    del D
    R['A_D'] = dict(F.compare_digest(dd, ref['d_digest']), notes=notes)
    R['A_panel'] = F.compare_digest(F.panel_digest(panel_cache, ref['ref_cols']), ref['panel_digest'])
    print(f"A1 nav（END＝{F.HIST_END.date()}）：逐位元組相同 {R['A']['bytes_identical']}；最大差 {R['A'].get('max_abs_diff_all')}；差異日數 {R['A'].get('n_days_diff')}")
    print(f"A2 載入後陣列：相同 {R['A_D']['equal']}；差異 {R['A_D']['diff_keys'][:10]}")
    print(f"A3 原始面板 ≤{F.HIST_END.date()}：相同 {R['A_panel']['equal']}；差異 {R['A_panel']['diff_keys'][:10]}")
    print(f"A4 輸入檔 {man['n_files']} 檔，manifest {man['manifest_sha256'][:16]}…" + (f"（登錄組 #{reg['set_id']}）" if reg else ''))
    if not skip_b and last > F.HIST_END:
        try:
            D, mb = LD.load(panel_cache, e50, last)
            mb.pop('manifest')
            R['B_meta'] = mb
            R['B'] = compare(nav_frame(D), ref_text, upto=F.HIST_END)
            del D
            print(f"B（END＝{last.date()}，只比 ≤{F.HIST_END.date()}）：最大差 {R['B'].get('max_abs_diff_all')}；差異日數 {R['B'].get('n_days_diff')}；第一個差異日 {R['B'].get('first_diff_date')}")
        except Exception as e:             # 診斷：記錄、不中斷（A 為門檻）
            R['B'] = dict(error=f'{type(e).__name__}: {e}', zero=False)
            print(f"B 載入／計算失敗：{R['B']['error']}")
    else:
        R['B'] = dict(skipped=True, reason='--skip-b' if skip_b else f'面板可用最後一日＝{last.date()}，B 與 A 相同')
    man2 = F.manifest_of(list(man['files']))
    fail = []
    if not R['A']['zero']:
        fail.append('A1 nav 不同')
    if not R['A_D']['equal']:
        fail.append('A2 載入後陣列不同')
    if not R['A_panel']['equal']:
        fail.append('A3 原始面板不同')
    if man2['manifest_sha256'] != man['manifest_sha256']:
        fail.append('A4 執行期間輸入檔被改動')
    if reg and man['manifest_sha256'] != reg['manifest_sha256']:
        fail.append('A4 manifest 與登錄值不同')
    R['status'] = 'PASS' if not fail else 'FAIL'
    R['fail_reasons'] = fail
    R['B_needs_disclosure'] = bool(not R['B'].get('skipped') and not R['B'].get('zero'))
    R['runtime_sec'] = round(time.time() - t_start, 1)
    if registered:
        fn = Path(out_dir) / f"acceptance_v3_{reg['set_id']}.json"
    else:
        fn = fn_test
    if fn.exists():
        print(f'拒絕：{fn} 已存在（只新建，不覆寫）'); return 5
    fn.parent.mkdir(parents=True, exist_ok=True)
    js = F.write_json_new(fn, R)
    if registered:
        F.append_row(Path(out_dir) / LEDGER, LEDGER_COLS, dict(run_utc=R['run_utc'], set_id=reg['set_id'], json_file=fn.name, json_sha256=js, status=R['status'],
                                                              manifest_sha256=man['manifest_sha256'], n_files=man['n_files'], nav_hist_sha256=R['nav_hist_sha256'],
                                                              hist_ref_sha256=R['hist_ref_sha256'], script_sha256=shas['script_sha256'],
                                                              code_v3_sha256=shas['code_v3_sha256'], A_nav=R['A']['zero'], A_D=R['A_D']['equal'],
                                                              A_panel=R['A_panel']['equal'], B_needs_disclosure=R['B_needs_disclosure']))
    print(f"驗收 {R['status']}{('（' + '；'.join(fail) + '）') if fail else ''}（B 須揭露 {R['B_needs_disclosure']}）→ {fn}（sha256 {js}）"
          + ('；請總監 commit 驗收 JSON 與 acceptance_v3_ledger.csv' if official else ''))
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
    a = ap.parse_args()
    sys.exit(run(a.panel_cache, a.e50, a.out_dir, a.out, a.skip_b, a.code_file, a.anchor_sim))


if __name__ == '__main__':
    main()
