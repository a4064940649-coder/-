#!/usr/bin/env python3
"""MIX-05 載入層驗收（FWD-01；MON-51 建議 E5，事前寫死）。延伸面板／延伸 0050 含息檔接上後、用於任何前推計算（picks_snapshot、forward_eval_v2）之前，
先以 loader_v2（只換路徑）載入，用凍結引擎重跑歷史 2007-12-31～2026-10-22，與 agents/mix05/nav_hist.csv.gz 逐日比對：
  A（門檻）：END＝2026-10-22（截到歷史面板最後一日）：nav_hist.csv.gz 全部 15 欄（M3、M4、C_SEL、B3／B4 日判、0050、三個成本×2、
             四個比例欄、兩個環境欄）4,619 日，四捨五入 4 位後 CSV 內容須逐位元組相同（＝逐日差 0）→ status PASS；否則 FAIL（不可用）。
  B（診斷，不作門檻）：END＝延伸面板最後一日，只比 ≤2026-10-22 的列。差異可能來自歷史資料被修正，或舊面板截在 10-22 造成的期末效應
             （停牌股在舊面板被當成下市結清）；有差異時列出各欄最大差與第一個差異日，須由總監在 ERRATA 揭露原因。
每次換輸入檔（任何一檔 sha 改變）都要重跑；forward_eval_v2／picks_snapshot 只接受 inputs_sha256 完全相同的 PASS 紀錄。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/acceptance_check.py --panel-cache <延伸面板快取資料夾> --e50 <延伸含息檔> [--out forward/acceptance_<日期>.json] [--skip-b]
不寫 nav_hist、不寫 tracker；只寫一個 JSON（已存在即拒寫）。回傳碼：0＝PASS；1＝FAIL；5＝拒絕（sha 不符等）。"""
import sys, io, gzip, json, time, argparse
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path(__file__).resolve().parent if Path(__file__).resolve().parent.name == 'forward' else Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
sys.path.insert(0, str(FWD))
sys.path.insert(0, str(FWD.parent))
import fwdv2lib as F  # noqa: E402
import loader_v2 as LD  # noqa: E402
M = LD.M; L = LD.L; MX = LD.MX

NAV_HIST = F.MIX5 / 'nav_hist.csv.gz'
HIST_END = pd.Timestamp('2026-10-22')


def nav_frame(D):
    """與 run.py 產生 nav_hist.csv.gz 的程式逐行相同（只保留 nav_hist 需要的模擬）。"""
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
        out['cols_ref'] = list(ref.columns); out['cols_new'] = list(new.columns)
    out['zero'] = bool(out['bytes_identical'] or (out.get('max_abs_diff_all', 1) == 0 and out['dates_equal'] and out['cols_equal']))
    return out


def run(panel_cache, e50, out, skip_b=False, code_file=None):
    t_start = time.time()
    try:
        shas = F.verify_code(__file__, F.DEPS_ENGINE, code_file or F.CODE_V2)
    except F.Refused as e:
        print(f'拒絕：{e}'); return 5
    out = Path(out)
    if out.exists():
        print(f'拒絕：{out} 已存在（只新建，不覆寫）'); return 5
    files = LD.input_files(panel_cache, e50)
    inputs = {k: F.sha(v) for k, v in files.items()}
    ref_text = gzip.open(NAV_HIST, 'rt', encoding='utf-8', newline='').read()
    last, _ = LD.panel_last_date(panel_cache)
    if last < HIST_END:
        print(f'拒絕：面板最後一日 {last.date()} 早於 {HIST_END.date()}'); return 5
    R = dict(run_utc=F.utc_now(), tool='acceptance_check', panel_cache=str(files['panel_cs.npz'].parent), e50=str(files['e50_spliced']),
             inputs_sha256=inputs, nav_hist_sha256=F.sha(NAV_HIST), panel_last_date=str(last.date()), code=shas,
             rule='A（END＝2026-10-22）nav_hist 15 欄逐日差 0（CSV 逐位元組相同）＝PASS；B 為診斷')
    D, meta = LD.load(panel_cache, e50, end=HIST_END)
    R['A_meta'] = meta
    R['A'] = compare(nav_frame(D), ref_text)
    del D
    print(f"A（END＝{HIST_END.date()}）：逐位元組相同 {R['A']['bytes_identical']}；最大差 {R['A'].get('max_abs_diff_all')}；差異日數 {R['A'].get('n_days_diff')}")
    if not skip_b and last > HIST_END:
        try:
            D, meta = LD.load(panel_cache, e50, end=last)
            R['B_meta'] = meta
            R['B'] = compare(nav_frame(D), ref_text, upto=HIST_END)
            del D
            print(f"B（END＝{last.date()}，只比 ≤{HIST_END.date()}）：最大差 {R['B'].get('max_abs_diff_all')}；差異日數 {R['B'].get('n_days_diff')}；第一個差異日 {R['B'].get('first_diff_date')}")
        except Exception as e:             # 結構錯誤：記錄、不中斷（A 為門檻）
            R['B'] = dict(error=f'{type(e).__name__}: {e}', zero=False)
            print(f"B 載入／計算失敗：{R['B']['error']}")
    else:
        R['B'] = dict(skipped=True, reason='--skip-b' if skip_b else f'面板最後一日＝{last.date()}，B 與 A 相同')
    R['status'] = 'PASS' if R['A']['zero'] else 'FAIL'
    R['B_needs_disclosure'] = bool(not R['B'].get('skipped') and not R['B'].get('zero'))
    R['runtime_sec'] = round(time.time() - t_start, 1)
    for k, v in files.items():               # 執行期間輸入檔不得改變
        if F.sha(v) != inputs[k]:
            R['status'] = 'FAIL'; R['fail_reason'] = f'執行期間 {k} 被改動'
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'x', encoding='utf-8') as f:
        json.dump(R, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    print(f"驗收 {R['status']}（B 須揭露 {R['B_needs_disclosure']}）→ {out}（sha256 {F.sha(out)}）")
    return 0 if R['status'] == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--panel-cache', required=True)
    ap.add_argument('--e50', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--skip-b', action='store_true')
    ap.add_argument('--code-file', default=None)
    a = ap.parse_args()
    out = a.out or str(F.FWD / f"acceptance_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json")
    sys.exit(run(a.panel_cache, a.e50, out, a.skip_b, a.code_file))


if __name__ == '__main__':
    main()
