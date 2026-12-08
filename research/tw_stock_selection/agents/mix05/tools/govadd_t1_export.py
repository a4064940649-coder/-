#!/usr/bin/env python3
"""T1（GOV_ADDENDUM_PREREG v2.2 第十一節）：附帶報告前推序列匯出工具。
依 3.2 在 forward_eval_v7 該評估日使用的已驗收輸入組 G_D 上，經 loader_v7 閘門（載入順序照 forward_eval_v7 第 225～230 行）以凍結引擎重算
M3、M4 嚴成本（cost_k＝1.0）淨值；3.3 相同性核對；3.4 凍結列（FREEZE_GOVADD.txt，只追加）；6.3 拒跑規則。
只 import 凍結模組（經 fwdv7lib.load_frozen，CODE_v7 核 sha）與 forward/v7 載入層，不修改它們；只寫 agents/mix05/gov_addendum/。

用法（在任何目錄；一律 python3 -I -B）：
  正式：python3 -I -B -W ignore agents/mix05/tools/govadd_t1_export.py --real --eval-date 2027-12-31 [--accept <放行 id 前綴> ...]
  合成示範（MON-B 用；只寫 <資料夾>/gov_addendum/，不得在 agents/mix05/ 之下）：
        python3 -I -B -W ignore agents/mix05/tools/govadd_t1_export.py --synthetic-demo <資料夾>
回傳碼：0＝已匯出並凍結；3＝未完成（已寫 T1_INCOMPLETE 紀錄，視同未達標，修正後補跑）；5＝拒跑（未寫任何檔）。

MON-A2 N2-1：real_gate 選到的組號與 manifest sha 必須＝JSON inputs（check_gate_set），不同即「未完成（序列不一致）」。
D-061 Q10（SPA 競爭欄模式）：JSON 中已定案（locked）的格自動另行重算，寫 spa_only_series_<D>_<格>.csv 並記入 T1 紀錄 spa_only；
  只供 T2 層一 SPA 競爭欄計算 p，不報告、不判定、不寫凍結列。核對：截至該格最近一次凍結列末日的前綴 sha 必須相同，否則未完成（序列不一致）。
"""
import sys
sys.pycache_prefix = '/nonexistent/govadd_t1_no_pyc'        # 與 forward_eval_v7 相同：不讀任何舊 .pyc（fwdv7lib.import_guard 會核對此設定）
import argparse
import builtins
import csv
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import govadd_common as C  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

V7 = C.FWD / 'v7'
STRICT_KEYS = ('cagr', 'mdd', 'sharpe', 'n')
INC_PREFIX = 'T1_INCOMPLETE'


# ================================================================ 載入凍結堆疊（與 forward_eval_v7._lib() 同法）
def load_forward_stack():
    """讀一次 fwdv7lib 位元組 → 與 CODE_v7 登記 sha 比對 → 以同一份位元組編譯執行；再跑 import_guard；最後依明確路徑載入 loader_v7 與凍結 forward_eval。"""
    p = V7 / 'fwdv7lib.py'
    m = sys.modules.get('fwdv7lib')
    if m is None:
        b = p.read_bytes()
        h = C.sha_bytes(b)
        cf = C.FWD / 'CODE_v7.sha256'
        reg = {x.split()[1]: x.split()[0] for x in cf.read_text(encoding='utf-8').splitlines()
               if x.strip() and not x.startswith('#') and len(x.split()) >= 2}
        if reg.get('forward/v7/fwdv7lib.py') != h:
            raise C.Refused(f'fwdv7lib.py sha {h[:16]}… 與 CODE_v7 登記不符')
        m = type(sys)('fwdv7lib')
        m.__file__ = str(p)
        m.__builtins__ = builtins
        sys.modules['fwdv7lib'] = m
        exec(compile(b, str(p), 'exec', dont_inherit=True), m.__dict__)
        m._LOADED_SHA['fwdv7lib'] = h
    if Path(m.__file__).resolve() != p.resolve():
        raise C.Refused(f'fwdv7lib 載入自 {m.__file__}，不是正式路徑')
    try:
        m.import_guard()
    except m.Refused as e:
        raise C.Refused(f'forward/v7 import_guard 不符：{e}')
    LD = m.load_module('loader_v7')
    FE0 = m.load_frozen('forward_eval')
    return m, LD, FE0


# ================================================================ 3.2 重算（純函式；真實與合成共用）
def cells_to_export(J):
    """6.1：報告只處理 JSON 中未鎖定的格（2029／2030 只重算前一評估日無法評估的格）。已定案（locked）格不報告、不判定；
    D-061 Q10 准許 T1 另行重算其序列，只供 SPA 競爭欄（見 spa_only_series）。"""
    cells = []
    for c in C.CELLS:
        x = (J.get('cells') or {}).get(c)
        if not isinstance(x, dict):
            raise C.IncompleteSeries(f'JSON 沒有 cells[{c}]')
        if x.get('locked'):
            continue
        cells.append(c)
    if not cells:
        raise C.Refused('JSON 中 M3、M4 都已鎖定（定案），本評估日沒有需要附帶報告的格')
    return cells


def window_of(J):
    w = J.get('window') or {}
    try:
        ws, we, nd = pd.Timestamp(w['start']), pd.Timestamp(w['end']), int(w['n_days'])
    except (KeyError, TypeError, ValueError) as e:
        raise C.IncompleteSeries(f'JSON window 不完整：{e}')
    return ws, we, nd


def rebuild(D, FE0, W_start, W_end, cells):
    """3.2 逐步照凍結 forward_eval.evaluate() 的順序：P→SC→g→me→h→t0／tE→simulate_from(cost_k＝1.0)→切窗。"""
    M, L, MX = FE0.M, FE0.L, FE0.MX
    IDX = D['IDX']
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    g = L.regime_daily(D['E50C'])
    me = M.complete_month_end_pos(IDX, 0)
    h = M.held_regime(g, me)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(W_start))))
    tE = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(W_end)), side='right')) - 1
    if not (0 <= t0 < len(IDX) and IDX[t0] == W_start):
        raise C.IncompleteSeries(f'3.2：IDX[t0]≠W_start（W_start {W_start.date()} 不在引擎日曆）')
    if not (0 <= tE < len(IDX) and IDX[tE] == W_end):
        raise C.IncompleteSeries(f'3.2：IDX[tE]≠W_end（W_end {W_end.date()} 不在引擎日曆）')
    if tE <= t0:
        raise C.IncompleteSeries('3.2：窗內沒有報酬日')
    res = {}
    for c in cells:
        run = M.simulate_from(D, P, SC, M.CELLS[c], h, start=IDX[t0], cost_k=1.0)
        nav = run['nav'].loc[IDX[t0]:IDX[tE]]
        sw = run['swlog']
        nsw = int(((sw['t'] > t0) & (sw['t'] <= tE)).sum()) if len(sw) else 0
        res[c] = dict(nav=nav, n_switch=nsw)
    return res, t0, tE, IDX


def identity_check(FE0, J, rb, t0, tE, IDX):
    """3.3：forward_eval.st(nav_c) 的 cagr、mdd、sharpe、n 與 JSON cells[c].strict float64 逐值相等；n_switch 相等；window.start／end／n_days 相等。
    任一不符 → 未完成（序列不一致）；回傳逐項核對表。"""
    w = J['window']
    rows, bad = [], []
    for k, got in (('window.start', str(IDX[t0].date())), ('window.end', str(IDX[tE].date())), ('window.n_days', int(tE - t0))):
        want = w[k.split('.')[1]]
        ok = (got == want)
        rows.append(dict(item=k, engine=got, json=want, equal=ok))
        if not ok:
            bad.append(k)
    for c, x in rb.items():
        s = FE0.st(x['nav'])
        js = J['cells'][c].get('strict') or {}
        for k in STRICT_KEYS:
            ok = k in js and C.f64_equal(s[k], js[k])
            rows.append(dict(item=f'{c}.strict.{k}', engine=s[k], json=js.get(k), equal=bool(ok)))
            if not ok:
                bad.append(f'{c}.strict.{k}')
        ok = (x['n_switch'] == J['cells'][c].get('n_switch'))
        rows.append(dict(item=f'{c}.n_switch', engine=x['n_switch'], json=J['cells'][c].get('n_switch'), equal=bool(ok)))
        if not ok:
            bad.append(f'{c}.n_switch')
    if bad:
        raise C.IncompleteSeries('3.3 相同性核對不符：' + '、'.join(bad), ) from None
    return rows


def returns_of(nav):
    """3.2：r_c＝nav_c.pct_change() 去掉首列（IDX[t0] 為基期）。"""
    r = nav.pct_change().iloc[1:]
    r.name = None
    return r


def series_csv(nav, r):
    """序列檔（供 T2 與 MON 重算）：date,nav,ret；首列為基期（ret 空白）。浮點以 repr 寫出，可逐位元還原。"""
    out = io.StringIO()
    out.write('date,nav,ret\n')
    out.write(f'{nav.index[0].date()},{float(nav.iloc[0])!r},\n')
    for d, v, x in zip(nav.index[1:], nav.iloc[1:], r):
        out.write(f'{d.date()},{float(v)!r},{float(x)!r}\n')
    return out.getvalue()


def read_series_csv(text):
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or list(rows[0].keys()) != ['date', 'nav', 'ret'] or rows[0]['ret'] != '':
        raise C.IncompleteSeries('序列檔格式不符（date,nav,ret；首列為基期）')
    base = pd.Timestamp(rows[0]['date'])
    idx = pd.DatetimeIndex([pd.Timestamp(r['date']) for r in rows[1:]])
    r = pd.Series([float(x['ret']) for x in rows[1:]], index=idx, dtype=float)
    nav = pd.Series([float(x['nav']) for x in rows], index=pd.DatetimeIndex([base]).append(idx), dtype=float)
    return base, nav, r


def series_name(E, c):
    return f'series_{E}_{c}.csv'


def record_name(E):
    return f'T1_RECORD_{E}.json'


def prev_eval(E):
    i = C.EVAL_DATES.index(E)
    return C.EVAL_DATES[i - 1] if i > 0 else None


def prefix_check(out, B, E, c, r):
    """3.5：截至前一評估日的前綴 sha 須與前一次凍結值相同；不同只揭露（不改前次報告、不阻擋）。"""
    rows = C.parse_freeze(out.read_text(C.FREEZE_NAME))
    pe = prev_eval(E)
    prev = [x for x in rows if x['eval_date'] == pe and x['cell'] == c]
    if pe is None or not prev:
        return dict(prev_eval=pe, status='無前次凍結（不適用）')
    p = prev[-1]
    pr = r[r.index <= pd.Timestamp(p['end'])]
    got = B.series_sha256(pr)
    same = (got == p['series_sha256'] and str(pr.index[0].date()) == p['strategy_start'] if len(pr) else False)
    return dict(prev_eval=pe, prev_series_sha256=p['series_sha256'], prefix_series_sha256=got, prefix_n=int(len(pr)), same=bool(same),
                status='相同' if same else '不同（只揭露差異與原因，不改前次報告）')


SPA_ONLY_USE = '只用於 T2 層一 SPA 競爭欄計算 p（D-061 Q10）；不報告、不判定、不寫凍結列、不產生 judge／excess 檔'


def spa_series_name(E, c):
    return f'spa_only_series_{E}_{c}.csv'


def spa_only_series(out, B, E, rb_locked):
    """D-061 Q10：已定案（locked）格依同一 G_D 重算，只供 SPA 競爭欄。因 JSON 不再有該格 strict 值可做 3.3 核對，
    改以「截至該格最近一次凍結列末日的前綴 sha＝該凍結列 series_sha256」核對（取嚴：找不到前次凍結列或前綴不同 → 未完成（序列不一致），不寫任何檔）。"""
    rows = C.parse_freeze(out.read_text(C.FREEZE_NAME))
    res = {}
    for c, x in rb_locked.items():
        nav = x['nav']
        r = returns_of(nav)
        if not np.isfinite(r.to_numpy(float)).all():
            raise C.IncompleteSeries(f'{c}（SPA 競爭欄）：r_c 含非有限值')
        prev = [p for p in rows if p['cell'] == c and p['eval_date'] < E]
        if not prev:
            raise C.IncompleteSeries(f'{c}（SPA 競爭欄）：找不到該格先前的凍結列，無法核對重算序列')
        p = max(prev, key=lambda z: z['eval_date'])
        pr = r[r.index <= pd.Timestamp(p['end'])]
        got = B.series_sha256(pr)
        if not (len(pr) and got == p['series_sha256'] and str(pr.index[0].date()) == p['strategy_start'] and len(pr) == int(p['n'])):
            raise C.IncompleteSeries(f'{c}（SPA 競爭欄）：重算序列截至 {p["end"]} 的前綴與 {p["eval_date"]} 凍結列不同')
        txt = series_csv(nav, r)
        _, _, r2 = read_series_csv(txt)
        if B.series_sha256(r2) != B.series_sha256(r):
            raise C.IncompleteSeries(f'{c}（SPA 競爭欄）：序列檔寫出後無法逐位元還原')
        res[c] = dict(nav=nav, r=r, sha=B.series_sha256(r), csv=txt,
                      prefix=dict(against_eval_date=p['eval_date'], series_sha256=p['series_sha256'], prefix_n=int(len(pr)), same=True))
    return res


def refuse_if_written(out, E, git=None):
    """6.3：同一評估日只寫一次——工作目錄或 git 歷史中的 FREEZE_GOVADD.txt 已有該評估日的列，或 T1 紀錄檔已存在 → 拒跑。"""
    rows = C.parse_freeze(out.read_text(C.FREEZE_NAME))
    if any(x['eval_date'] == E for x in rows) or out.exists(record_name(E)):
        raise C.Refused(f'評估日 {E} 的序列已凍結過（FREEZE_GOVADD.txt／{record_name(E)}）；同一評估日只寫一次')
    if git is not None:
        C.require_head_on_origin(git)                                          # D-063 阻擋 2
        if record_name(E) in git.ever_added_all(out.root):
            raise C.Refused(f'git（所有 ref）中已有 {record_name(E)}（D-063 阻擋 2）')
        for _, b in git.commits_touching(out.root / C.FREEZE_NAME):
            if b is not None and any(x['eval_date'] == E for x in C.parse_freeze(b.decode('utf-8'))):
                raise C.Refused(f'git 歷史中 FREEZE_GOVADD.txt 曾有評估日 {E} 的列（刪列後重跑一律拒絕）')
        for _, b in git.commits_touching(out.root / record_name(E)):
            if b is not None:
                raise C.Refused(f'git 歷史中已有 {record_name(E)}')


def require_prev_report(out, E, git):
    """6.3：依序——前一評估日的附帶報告（T2 REPORT_<前一日>.json）已 commit 才可跑本日。"""
    pe = prev_eval(E)
    if pe is None:
        return None
    p = out.root / f'REPORT_{pe}.json'
    b = git.head_blob(p) if git is not None else (p.read_bytes() if p.exists() else None)
    if b is None:
        raise C.Refused(f'前一評估日 {pe} 的附帶報告（{p.name}）尚未 commit，依 6.3 須依序執行')
    return C.sha_bytes(b)


# ================================================================ 匯出（3.4）
def export(J, json_sha, D, FE0, B, out, E, set_info, code_info, run_utc, extra=None):
    """重算 → 核對 → 寫序列檔與凍結列。任何核對不符都在寫檔前丟出（不寫任何序列與凍結列）。"""
    if str(J.get('eval_key', E)) != E:
        raise C.IncompleteSeries(f'JSON eval_key {J.get("eval_key")!r} ≠ 評估日 {E}')
    W_start, W_end, _ = window_of(J)
    cells = cells_to_export(J)
    locked = [c for c in C.CELLS if c not in cells]
    rb_all, t0, tE, IDX = rebuild(D, FE0, W_start, W_end, cells + locked)
    rb = {c: rb_all[c] for c in cells}
    checks = identity_check(FE0, J, rb, t0, tE, IDX)
    spa = spa_only_series(out, B, E, {c: rb_all[c] for c in locked})       # D-061 Q10：只為 SPA 競爭欄重算已定案格（寫檔前核對）
    ser = {}
    for c in cells:
        nav = rb[c]['nav']
        r = returns_of(nav)
        if not np.isfinite(r.to_numpy(float)).all():
            raise C.IncompleteSeries(f'{c}：r_c 含非有限值')
        ser[c] = dict(nav=nav, r=r, sha=B.series_sha256(r), csv=series_csv(nav, r))
        _, nav2, r2 = read_series_csv(ser[c]['csv'])
        if B.series_sha256(r2) != ser[c]['sha']:
            raise C.IncompleteSeries(f'{c}：序列檔寫出後無法逐位元還原')
    ext_lo = pd.Timestamp(C.EXT_ORIG_END)
    eng_ext = [str(d.date()) for d in IDX if ext_lo < d <= W_end]
    rec = dict(tool='govadd_t1_export', addendum_sha256=C.ADDENDUM_SHA, eval_date=E, run_utc=run_utc,
               forward_json=dict(file=f'forward_eval_v7_{E}.json', sha256=json_sha, window=J['window'], inputs=J.get('inputs')),
               g_d=set_info, cells=cells, skipped_locked=locked, spa_only={},
               base_date=str(IDX[t0].date()), strategy_start=str(IDX[t0 + 1].date()), oos_end=str(IDX[tE].date()),
               identity_check=checks, engine_idx_ext=dict(rule='(2026-11-20, oos_end]（7.2；T4 核對 MANIFEST_D 延伸交易日用）', dates=eng_ext),
               code=code_info, series={}, prefix_check={})
    rec.update(extra or {})
    # ---- 寫檔：先序列檔，再凍結列（凍結列是 MON 收件的對象）
    for c in cells:
        s = ser[c]
        fsha = out.write_new(series_name(E, c), s['csv'])
        rec['series'][c] = dict(file=series_name(E, c), file_sha256=fsha, series_sha256=s['sha'], n=int(len(s['r'])),
                                strategy_start=str(s['r'].index[0].date()), end=str(s['r'].index[-1].date()))
        rec['prefix_check'][c] = prefix_check(out, B, E, c, s['r'])
    for c, x in spa.items():
        fsha = out.write_new(spa_series_name(E, c), x['csv'])
        rec['spa_only'][c] = dict(file=spa_series_name(E, c), file_sha256=fsha, series_sha256=x['sha'], n=int(len(x['r'])),
                                  strategy_start=str(x['r'].index[0].date()), end=str(x['r'].index[-1].date()), prefix_check=x['prefix'],
                                  use=SPA_ONLY_USE)
    for c in cells:
        s = rec['series'][c]
        row = dict(utc=run_utc, eval_date=E, cell=c, strategy_start=s['strategy_start'], end=s['end'], n=s['n'], series_sha256=s['series_sha256'],
                   set_id=set_info['set_id'], manifest_sha256=set_info['manifest_sha256'], code_sha256=code_info['code_sha256'])
        out.append_line(C.FREEZE_NAME, C.freeze_line(row), header='\t'.join(C.FREEZE_COLS))
    rec['note'] = '序列產生即凍結（3.4）；MON 確認收件後 T2 才可計算任何指標。'
    out.write_new(record_name(E), C.dumps(rec))
    return rec


def write_incomplete(out, E, run_utc, err, cells=C.CELLS, extra=None):
    """8.4：未完成不是終局；寫一筆未完成紀錄（新檔），修正後補跑。"""
    st = err.status if isinstance(err, C.GovAddError) and err.status else C.ST_INC_INPUT
    rec = dict(tool='govadd_t1_export', eval_date=E, run_utc=run_utc, status={c: st for c in cells}, error=f'{type(err).__name__}：{err}',
               rule='8.4：修正前一律視同未達標（fail-closed）；不得以截短、取交集、補值或換輸入組繞過；修正後依 6.2 逾期照跑（late＝true）。')
    rec.update(extra or {})
    name = f'{INC_PREFIX}_{E}_{run_utc.replace(":", "").replace("-", "")}.json'
    out.write_new(name, C.dumps(rec))
    return name, rec


def check_releases(used, recorded):
    """forward_eval_v7 的 F2 放行：本次重跑閘門實際用到的放行（kind, id）須與評估 JSON 的 releases 相同。"""
    a = sorted((r.get('kind'), r.get('id')) for r in (used or []))
    b = sorted((r.get('kind'), r.get('id')) for r in (recorded or []))
    if a != b:
        raise C.IncompleteInput(f'閘門放行與 forward_eval_v7 JSON 記錄不同（本次 {a}、JSON {b}）；須以同一放行重現 G_D 的閘門')


def gate_and_load(F, LD, J, accept=()):
    """3.2 載入順序（重現 forward_eval_v7）：real_gate → 核組號（MON-A2 N2-1，載入前）→ load → verify_loaded_set → verify_hist → 重新 load → verify_loaded_set。
    loader_v7 的拒絕（Refused／DataError／ValueError）→ 未完成（輸入不符）；組號不符 → 未完成（序列不一致）。"""
    try:
        F.set_operator(accept)
        anchor = F.make_anchor(C.FWD, None, official=True)
        ref = F.load_hist_ref()
        tE = pd.Timestamp(J['window']['end'])
        set_row, acc_row, accJ, seg = LD.real_gate(C.FWD, anchor, tE, ref)
        set_info = C.check_gate_set(set_row, J.get('inputs'))
        D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=tE)
        LD.verify_loaded_set(meta, set_row)
        LD.verify_hist(set_row['panel_cache'], set_row['e50'], ref)
        D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=tE)       # verify_hist 改過 END，重新載入窗末版本
        LD.verify_loaded_set(meta, set_row)
        check_releases(F.RELEASES_USED, J.get('releases'))
    except (F.Refused, F.DataError, ValueError) as e:
        raise C.IncompleteInput(f'loader_v7 閘門／載入（3.2）：{e}')
    return set_row, set_info, D, meta, acc_row


# ================================================================ 正式執行
def run_real(E, accept=(), git=None, now_utc=None):
    if E not in C.EVAL_DATES:
        raise C.Refused(f'評估日只能是 {C.EVAL_DATES}（6.1）')
    import os
    os.chdir(C.MIX5)                       # forward_eval_v7 規定在 agents/mix05/ 下執行；登錄列的相對路徑以此為準
    run_utc = now_utc or C.utc_now()
    out = C.OutDir(C.GOVADD, official=True)
    git = git or C.GitRepo()
    code_info = C.verify_code_govadd(official=True)
    try:
        return _run_real_registered(E, accept, out, git, run_utc, code_info)
    except C.Refused as e:
        name = C.write_refusal(out, 'T1', E, run_utc, e)                     # D-062 m2
        print(f'[{E}] 拒跑：{e}（{"已寫 " + name if name else "拒跑紀錄寫不出"}）')
        raise


def _run_real_registered(E, accept, out, git, run_utc, code_info):
    jpath = C.FWD / f'forward_eval_v7_{E}.json'
    jb, jcommit = C.require_committed_and_pushed(git, jpath, f'forward_eval_v7_{E}.json')
    J = C.json_loads_strict(jb, jpath.name)
    jsha = C.sha_bytes(jb)
    if J.get('mode') != 'real' or J.get('eval_key') != E:
        raise C.Refused(f'{jpath.name} 不是真實模式或評估日不符')
    refuse_if_written(out, E, git)
    prev_report_sha = require_prev_report(out, E, git)
    guard = C.Guard02(C.ledger_paths(E))                                     # D-062 I1：執行前
    extra = dict(forward_json_commit=jcommit, prev_report_sha256=prev_report_sha, ledger_sha_pre=guard.pre)
    try:
        B = C.load_benchlib()
        F, LD, FE0 = load_forward_stack()
        set_row, set_info, D, meta, acc_row = gate_and_load(F, LD, J, accept)
        e50p = Path(set_row['e50'])
        e50p = e50p if e50p.is_absolute() else C.MIX5 / e50p
        set_info.update(e50=str(set_row['e50']), e50_sha256=C.sha_file(e50p), panel_cache=str(set_row['panel_cache']),
                        acceptance_json=acc_row.get('json_file', ''), loaded_manifest_sha256=meta['manifest']['manifest_sha256'])
        cal = F.load_calendar(None)
        lag = F.trading_lag(cal, pd.Timestamp(J['window']['end']), run_utc)
        extra.update(lag_trading_days=lag, late=bool(lag > C.REPORT_DEADLINE_TD))
        guard.check('計算後')                                                 # D-062 I1
        extra['guard_0_2_1'] = guard.log
        rec = export(J, jsha, D, FE0, B, out, E, set_info, code_info, run_utc, extra)
    except C.Refused:
        raise
    except (C.IncompleteInput, C.IncompleteSeries) as e:
        name, _ = write_incomplete(out, E, run_utc, e, extra=extra)
        print(f'[{E}] 未完成：{e}（已寫 {name}；視同未達標，修正後補跑）')
        return 3
    except Exception as e:                                                    # noqa: BLE001 — D-062 m3
        err = C.IncompleteInput(f'未預期的例外 {type(e).__name__}：{e}')
        name, _ = write_incomplete(out, E, run_utc, err, extra=extra)
        print(f'[{E}] 未完成：{err}（已寫 {name}）')
        return 3
    guard.check('寫檔後')                                                     # D-062 I1：不符 → Refused（REFUSED 紀錄＋MON 查明）
    for c in rec['cells']:
        s = rec['series'][c]
        print(f'{c}：{s["strategy_start"]}～{s["end"]}，{s["n"]} 筆，series_sha256 {s["series_sha256"]}')
    for c, s in rec['spa_only'].items():
        print(f'{c}（SPA 競爭欄，只用於 p）：{s["n"]} 筆，series_sha256 {s["series_sha256"]}')
    print(f'已寫 {C.FREEZE_NAME} 凍結列與 {record_name(E)}；請 MON 提交 FREEZE_RECEIPT_{E}_v<k>.txt（3.4）後才可執行 T2，並請總監 commit gov_addendum/')
    return 0


# ================================================================ 合成示範（MON-B；不碰真實前推資料）
def synthetic_json(FE0, D, start, end, eval_key, set_id='SYN-1', manifest='0' * 64, interim=False):
    """以凍結 evaluate 在合成資料上產生「仿 forward_eval_v7」JSON（只供測試；經 JSON 往返，模擬讀檔）。"""
    R = FE0.evaluate(D, end, start=start, tracker=None, interim=interim)
    R.update(eval_key=eval_key, mode='synthetic', inputs=dict(set_id=set_id, manifest_sha256=manifest), releases=[],
             window_end_rule='該年證交所最後交易日（市場層級日曆確認＋交叉日曆核對）')
    R['final'] = {c: (dict(status='interim', verdict='中期檢視：只描述，不判定', settled_on='') if interim else
                      dict(status='settled', verdict=R['cells'][c]['verdict'], settled_on=eval_key)) for c in C.CELLS}
    txt = json.dumps(R, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    return json.loads(txt), C.sha_bytes(txt.encode('utf-8'))


def run_synthetic_demo(folder, seed=5, start='2021-12-31', end='2023-12-29', eval_key='2028-12-31'):
    """合成資料（凍結 make_synth）上的完整 T1 流程示範；eval_key 只是標籤，資料日期全為合成。"""
    out = C.OutDir(Path(folder) / 'gov_addendum', official=False)
    B = C.load_benchlib()
    F, LD, FE0 = load_forward_stack()
    MX, L = FE0.MX, FE0.L
    MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
    D0 = L.make_synth(seed=seed)
    D = F.truncate_synth(D0, pd.Timestamp(end))
    MX.END = MX.SL.END = pd.Timestamp(end)
    J, jsha = synthetic_json(FE0, D, start, end, eval_key)
    set_info = C.check_gate_set(dict(set_id='SYN-1', manifest_sha256='0' * 64), J['inputs'])
    set_info.update(e50='synthetic', e50_sha256='synthetic')
    code_info = C.verify_code_govadd(official=False)
    rec = export(J, jsha, D, FE0, B, out, eval_key, set_info, code_info, C.utc_now(), dict(note_synthetic='合成資料，數字與真實市場無關'))
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--real', action='store_true')
    g.add_argument('--synthetic-demo', default=None)
    ap.add_argument('--eval-date', default=None)
    ap.add_argument('--accept', action='append', default=[], help='與 forward_eval_v7 該次執行相同的 F2 放行確認前綴')
    a = ap.parse_args()
    try:
        if a.synthetic_demo:
            rec = run_synthetic_demo(a.synthetic_demo)
            print(json.dumps({c: rec['series'][c] for c in rec['cells']}, ensure_ascii=False, indent=1))
            sys.exit(0)
        if not a.eval_date:
            ap.error('--real 需要 --eval-date')
        sys.exit(run_real(a.eval_date, a.accept))
    except C.Refused as e:
        print(f'拒跑：{e}')
        sys.exit(5)


if __name__ == '__main__':
    main()
