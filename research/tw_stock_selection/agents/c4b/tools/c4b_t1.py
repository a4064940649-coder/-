#!/usr/bin/env python3
"""C4-B T1 引擎：把訊號轉成持倉目標，經所鎖 benchlib_v14.simulate 產生 nav，並依 7.1 切出 r。

依據：agents/c4b/PREREG_v1.2.txt（定版 sha256 34ecae74…e18f）4.2、7.1、R-08～R-14、13.3；DECISIONS D-070、D-071。
核准（B1；D-072）：每次 run_t1() 先呼叫 c4b_signal.verify_approval()，路徑寫死 agents/c4b/CODE_C4B.sha256、核對核准檔 sha、
  pin（純文字）、DECISIONS 最後一個核定列與兩支程式 sha；沒有任何依資料型別的豁免。測試只能用系統暫存目錄內自產的核准檔，且此時：
  approval_mode＝test；D 不得是 benchlib.Data／benchlib_v14.Data、不得帶 ext（MANIFEST）；訊號帳、vintage 表、EF15 檔都須在暫存目錄、不在 repo 內。
  正式模式（production）只收 approval_mode＝production 的訊號帳列；測試模式只收 test 列。sim.attrs 與 export_series 都輸出 approval_mode。
訊號（I4）：引擎不接受呼叫端給的訊號紀錄。
  F 段：讀訊號帳（含 sha 鏈核對）→ 每個執行月取最後一列 → 以 vintage 表與帳上記載的 MON 認定、as_of 依 R-01～R-07 重算，
        KEY_FIELDS 逐月相符才產生 targets；不符 →「未完成（輸入不符）」拒跑（12.3）。
  H 段：由 EF15M01（R-14）直接計算。
引擎（4.2，參數寫死）：
  nav＝benchlib_v14.simulate(D.IDX, D.C, D.TRADED, D.rf, targets, lag＝1, t0＝D.t0, capital＝1e7, cost_mult＝1.0)['nav']
  targets＝{pos(x)−1: w(x)}；R-06 事件月不放鍵；任一「未完成」→ 拒跑。停牌順延（R-12）由 simulate 的 TRADED 處理，鍵不改。
本檔不讀任何價格檔、不建立 benchlib.Data；D 由呼叫端提供。
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'benchmark'))
import c4b_signal as S          # noqa: E402

LOCKED = {      # PREREG 1.1（引擎與 series_sha256 所用檔）
    'benchmark/benchlib_v14.py': '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900',
    'benchmark/benchlib.py': '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9',
}


class RefuseRun(RuntimeError):
    pass


def verify_locks():
    for rel, sha in LOCKED.items():
        got = S.sha256_file(os.path.join(ROOT, rel))
        if got != sha:
            raise RefuseRun('%s sha256 %s ≠ 所鎖 %s（PREREG 1.1(d)：不符即停止）' % (rel, got, sha))


verify_locks()
import benchlib_v14 as B14      # noqa: E402  （所鎖引擎）
import benchlib as B15          # noqa: E402  （series_sha256，7.1）

SEG = {   # 第六節
    'F': dict(base='2026-12-31', strategy_start='2027-01-04', first_exec_month=S.F_FIRST_EXEC_MONTH),
    'H': dict(base='2004-06-30', strategy_start=None, first_exec_month=S.H_FIRST_EXEC_MONTH, last_exec_month=S.H_LAST_EXEC_MONTH,
              oos_end='2007-11-30', n=849),
}
CAPITAL, LAG = 1e7, 1
COST_MULTS = (1.0, 2.0)          # 1.0＝判定；2.0＝R-10「另報成本×2，只報告不判定」


def code_sha():
    return {os.path.basename(p): S.sha256_file(p) for p in (os.path.abspath(__file__), os.path.abspath(S.__file__))}


def _authorize(D, approval_path, approval_sha, data_paths):
    """B1：一律核准；測試核准時禁止真實 Data。回核准檔 sha。"""
    try:
        appr = S.verify_approval(approval_path, approval_sha, data_paths=data_paths)
    except S.Refuse as e:
        raise RefuseRun(str(e))
    mode = S.MODE_TEST if approval_path is not None else S.MODE_PROD
    if mode == S.MODE_TEST and (isinstance(D, (B15.Data, B14.Data)) or getattr(D, 'ext', None) is not None):
        raise RefuseRun('測試核准不得用於 benchlib.Data 或帶 MANIFEST 的資料（真實資料），拒跑')
    return appr, mode


def exec_dates_from_index(IDX, first_month, last_month):
    """R-08：以市場日曆（D.IDX）取各月第 2 個市場交易日。"""
    cal = [d.strftime('%Y-%m-%d') for d in pd.DatetimeIndex(IDX)]
    return [S.exec_date(cal, ym) for ym in S.ym_range(first_month, last_month)]


def build_targets(IDX, t0, recs):
    """訊號紀錄 → simulate targets＝{pos(x)−1: w(x)}。"""
    IDX = pd.DatetimeIndex(IDX)
    cal = [d.strftime('%Y-%m-%d') for d in IDX]
    targets, seen = {}, set()
    for r in recs:
        x = r['x']
        if x[:7] in seen:
            raise RefuseRun('執行月 %s 重複' % x[:7])
        seen.add(x[:7])
        if x not in cal:
            raise RefuseRun('未完成（序列不一致）：執行日 %s 不在 D.IDX' % x)
        if S.exec_date(cal, x[:7]) != x:
            raise RefuseRun('未完成（序列不一致）：%s 不是該月第 2 個市場交易日（R-08）' % x)
        st = r['status']
        if st == S.ST_R06:
            continue                                   # 4.2：R-06 事件月不放鍵
        if st != S.ST_DONE:
            raise RefuseRun('%s 訊號狀態「%s」：未完成不得產生序列（12.3）' % (x, st))
        w = float(r['target_weight'])
        exp = S.target_from_margin(S.Decimal(r['margin'])) if r.get('margin') else None
        if w not in (0.0, 1.0) or S.WEIGHT[r['target_state']] != w or exp != r['target_state']:
            raise RefuseRun('%s 目標 %r／%r 與 margin %r 不合 R-04' % (x, r['target_state'], w, r.get('margin')))
        pos = cal.index(x)
        if pos - 1 < t0:
            raise RefuseRun('%s 的鍵 pos(x)−1＝%d 早於基期 t0＝%d（R-09）' % (x, pos - 1, t0))
        targets[pos - 1] = w
    return targets


def f_records(IDX, ledger_path, vintage_path, through_month, mode):
    """I4：F 段訊號——讀訊號帳、依 vintage 表重算核對。回 (recs, ledger_sha, vintage_sha)。"""
    try:
        L = S.latest_by_month(S.read_ledger(ledger_path))
        rows, vsha = S.load_vintage(vintage_path)
    except (S.Refuse, S.FormatError) as e:
        raise RefuseRun('未完成（輸入不符）：%s' % e)
    lsha = S.sha256_file(ledger_path)
    months = S.ym_range(S.F_FIRST_EXEC_MONTH, through_month)
    have = [r['exec_month'] for r in L if r['exec_month'] <= through_month]
    if have != months:
        raise RefuseRun('未完成（輸入不符）：訊號帳缺月或多月（需 %s～%s，帳有 %s；12.3）' % (months[0], months[-1], have))
    L = [r for r in L if r['exec_month'] <= through_month]
    bad = [r['exec_month'] for r in L if r['approval_mode'] != mode]
    if bad:
        raise RefuseRun('訊號帳列 approval_mode 不是 %s：%s（D-072 N1；正式判定只收 production）' % (mode, bad))
    cal = [d.strftime('%Y-%m-%d') for d in pd.DatetimeIndex(IDX)]
    xs = [S.exec_date(cal, ym) for ym in months]
    for r, x in zip(L, xs):
        if r['x'] != x:
            raise RefuseRun('未完成（序列不一致）：%s 帳上 x＝%s，D.IDX 的第 2 個交易日＝%s' % (r['exec_month'], r['x'], x))
    attest, aob, t3 = {}, {}, True
    for r in L:
        aob[r['exec_month']] = r['as_of'] or None
        for it in r['attest'].split():
            try:
                attest.update(S.parse_attest([it], r['as_of']))
            except S.FormatError as e:
                raise RefuseRun('未完成（輸入不符）：帳上認定無法解析 %s' % e)
    first = L[0]
    if 'D-055' in first['reason'] and first['status'] == S.ST_INCOMPLETE:
        t3 = False
    rec = S.run_sequence(xs, rows, attest=attest, t3_fixed=t3, as_of_by_month=aob)
    diffs = []
    for a, b in zip(L, rec):
        d = {k: (a.get(k, ''), b.get(k, '')) for k in S.KEY_FIELDS if str(a.get(k, '')) != str(b.get(k, ''))}
        if d:
            diffs.append((a['exec_month'], d))
    if diffs or len(rec) != len(L):
        raise RefuseRun('未完成（輸入不符）：訊號帳與依 vintage 表重算不符 %s（12.3）' % diffs)
    return L, lsha, vsha


def run_t1(D, segment, *, ledger_path=S.DEFAULT_LEDGER, vintage_path=S.DEFAULT_VINTAGE, ef15_path=S.DEFAULT_EF15,
           ef15_sha=None, through_month=None, cost_mult=1.0, manifest_sha256=None, approval_path=None, approval_sha=None):
    """回 benchlib_v14.simulate 的 DataFrame（nav、x、cost…），attrs 含凍結所需 sha。D 須有 IDX、C、TRADED、rf、t0（ext 選填）。"""
    verify_locks()
    if segment not in SEG:
        raise RefuseRun('segment 須為 F 或 H')
    dp = [ledger_path, vintage_path] if segment == 'F' else [ef15_path]
    appr, mode = _authorize(D, approval_path, approval_sha, dp)
    if cost_mult not in COST_MULTS:
        raise RefuseRun('cost_mult 只限 1.0（判定）或 2.0（只報告）')
    IDX = pd.DatetimeIndex(D.IDX)
    if IDX[D.t0] != pd.Timestamp(SEG[segment]['base']):
        raise RefuseRun('未完成（序列不一致）：基期 %s ≠ PREREG %s' % (IDX[D.t0].date(), SEG[segment]['base']))
    ext = getattr(D, 'ext', None)
    msha = S.sha256_file(ext) if ext else None
    if msha != manifest_sha256:
        raise RefuseRun('MANIFEST sha 不符：D.ext %s，呼叫端 %s（I4）' % (msha, manifest_sha256))
    if segment == 'F':
        if not through_month:
            raise RefuseRun('F 段須給 through_month（評估窗最後一個執行月）')
        recs, lsha, vsha = f_records(IDX, ledger_path, vintage_path, through_month, mode)
        sig = dict(signal_ledger_sha256=lsha, vintage_sha256=vsha)
    else:
        if ef15_sha is not None and not (approval_path is not None and S.in_tmp(ef15_path)):
            raise RefuseRun('ef15_sha 只限測試（暫存目錄）')
        try:
            ef = S.ef15_revised(ef15_path, ef15_sha or S.EF15M01_SHA256)
        except S.Refuse as e:
            raise RefuseRun(str(e))
        cal = [d.strftime('%Y-%m-%d') for d in IDX]
        recs = S.h_sequence(ef, cal)
        sig = dict(ef15_sha256=S.sha256_file(ef15_path))
    targets = build_targets(IDX, D.t0, recs)
    sim = B14.simulate(IDX, np.asarray(D.C, float), np.asarray(D.TRADED, bool), np.asarray(D.rf, float), targets,
                       lag=LAG, t0=D.t0, capital=CAPITAL, cost_mult=cost_mult)
    sim.attrs.update(exec_dates=sorted(r['x'] for r in recs), segment=segment, cost_mult=cost_mult, manifest_sha256=msha,
                     approval_sha256=appr, approval_mode=mode, code_sha256=code_sha(), pandas_version=pd.__version__, numpy_version=np.__version__, **sig)
    return sim


def export_series(sim, D, eval_date, segment):
    """7.1：r＝nav.loc[IDX[t0]:IDX[tE]].pct_change() 去首列；strategy_start＝IDX[t0+1]。回 dict（含 7.1 凍結欄位，不寫檔）。"""
    if sim.attrs.get('segment') != segment:
        raise RefuseRun('sim 不是本段 run_t1 的輸出')
    IDX = pd.DatetimeIndex(D.IDX)
    if segment == 'H':
        if pd.Timestamp(eval_date) != pd.Timestamp(SEG['H']['oos_end']) or pd.Timestamp(eval_date) not in IDX:
            raise RefuseRun('未完成（序列不一致）：H 段 oos_end 須為 2007-11-30 且為 D.IDX 成員')
    tE = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(eval_date)), side='right')) - 1
    if tE <= D.t0 + 1:
        raise RefuseRun('評估日早於 strategy_start')
    cal = [d.strftime('%Y-%m-%d') for d in IDX]
    oe = IDX[tE].strftime('%Y-%m-%d')
    need = [x for x in (S.exec_date(cal, ym) if sum(1 for d in cal if d[:7] == ym) >= 2 else None
                        for ym in S.ym_range(SEG[segment]['first_exec_month'], oe[:7])) if x and x <= oe]
    have = sim.attrs.get('exec_dates')
    if have is None or [x for x in need if x not in have]:
        raise RefuseRun('未完成（輸入不符）：窗內執行日缺訊號紀錄 %s（12.3）' % [x for x in need if x not in (have or [])])
    r = sim['nav'].loc[IDX[D.t0]:IDX[tE]].pct_change().iloc[1:]
    ss = IDX[D.t0 + 1]
    exp = SEG[segment]['strategy_start']
    if exp and ss != pd.Timestamp(exp):
        raise RefuseRun('未完成（序列不一致）：strategy_start %s ≠ %s' % (ss.date(), exp))
    if r.isna().any() or len(r) != tE - D.t0 or r.index[0] != ss:
        raise RefuseRun('未完成（序列不一致）：r 有缺值或長度／首日不符')
    if segment == 'H' and len(r) != SEG['H']['n']:          # m7：H 窗日數 849（第六節）
        raise RefuseRun('未完成（序列不一致）：H 段 r 筆數 %d ≠ 849' % len(r))
    a = sim.attrs
    return dict(r=r, segment=segment, eval_date=str(eval_date), cell='GAPUP', strategy_start=ss, oos_end=IDX[tE], n=len(r),
                series_sha256=B15.series_sha256(r), manifest_sha256=a.get('manifest_sha256'),
                signal_ledger_sha256=a.get('signal_ledger_sha256'), vintage_sha256=a.get('vintage_sha256'),
                ef15_sha256=a.get('ef15_sha256'), code_sha256=a.get('code_sha256'), approval_sha256=a.get('approval_sha256'),
                approval_mode=a.get('approval_mode'),
                cost_mult=a.get('cost_mult'), pandas_version=a.get('pandas_version'), numpy_version=a.get('numpy_version'))
