#!/usr/bin/env python3
"""MIX-05 季選股名單當期留存 v7（FWD-06；picks_snapshot_v4～v6 原檔不改）。規則不變：名單＝凍結分數 mix04lib_copy.sel_scores(MX.prepare(D))
在季底訊號日的前 10 名（compute_picks、check_signal、write_snapshot 與 v4／v5／v6 逐 AST 相同，見 test_v7/test_v7_rules_ast.py）。v6 程序全部保留，另修 MON-57：
  F1／F5  閘門（loader_v7.real_gate）重建選定組（及 FAIL 重現組）的 tsd 快照時，以 --full-history 檢查每一個定案版本並核對 tsd commit 時間；
  F2      放行須 ERRATA 固定章節＋單獨 commit＋本次命令列 --accept；F3 A6 含息檔除權息事件須與 tsd 相符、息事件須 TWT49U 有該日。
  輸入組登錄／驗收沿用 v6 檔名（v6 寫的列照讀，以 v7 規則重做核對）；tsd 事後修正追加到 tsd_revisions_v6.csv（v6／v7 共用）。
名單檔 picks_<訊號日>.csv 與 picks_ledger.csv 與 v4～v6 共用（欄名不變；code_v2_sha256 欄記 CODE_v7 sha，tool_version＝picks_snapshot_v7）。
期限（FORWARD_SPEC_v7 三-2）：訊號日後第 15 個交易日內產生；逾期照樣產生，列內 late＝True、lag_trading_days，須揭露。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/v7/picks_snapshot_v7.py --real --signal-date 2027-03-31 [--accept <id 前綴>] 2>&1 | tee -a forward/picks_v7_log.txt
回傳碼：0＝已寫或已存在且相同；3＝與既有版本不同（已追加新版本）；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v7_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import hashlib as _hl
from pathlib import Path as _P
_SELF_SHA = _hl.sha256(_P(__file__).read_bytes()).hexdigest()   # D16：主程式啟動時讀到的位元組
import builtins as _bi
import json, argparse, importlib.util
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

COLS = ['version', 'generated_utc', 'signal_date', 'rank', 'code', 'score', 'n_scored', 'data_last_date', 'lag_days', 'inputs_sha256',
        'calendar_sha256', 'code_v2_sha256', 'script_sha256', 'mode', 'note', 'lag_trading_days', 'late', 'set_id', 'cross_calendar_sha256', 'tool_version']
LEDGER_COLS = ['run_utc', 'signal_date', 'mode', 'status', 'version', 'reason', 'file', 'file_sha256_after', 'inputs_sha256', 'anchor', 'tool_version']
N_PICK = 10
DEADLINE_TD = 15


def compute_picks(D, s):
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    IDX = D['IDX']
    ks = [k for k, t in enumerate(P['S']) if IDX[t] == s]
    if not ks:
        raise F.Refused(f'{s.date()} 不在凍結訊號日序列（面板月份未完整或 END 設定錯）')
    sc = SC[ks[0]]; ok = np.isfinite(sc)
    order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')][:N_PICK]
    return [dict(rank=i + 1, code=str(D['COLS'][j]), score=float(sc[j])) for i, j in enumerate(order)], int(ok.sum())


def check_signal(cal, s, D=None, cal2=None):
    per = s.to_period('M')
    if per.month not in (3, 6, 9, 12):
        raise F.Refused(f'{s.date()} 不是季底月份')
    d, conf, why = F.month_last_trading_day(cal, per, assume_last=False)
    if d is None or d != s:
        raise F.Refused(f'{s.date()} 不是市場日曆確認的 {per} 最後交易日（{why or d.date()}）')
    sec = F.cross_check(cal, cal2, per.start_time, s, per.end_time.normalize(), per=per) if cal2 is not None else ''
    if D is not None:
        IDX = D['IDX']
        if s not in IDX:
            raise F.Refused(f'面板不含訊號日 {s.date()}（面板最後一日 {IDX[-1].date()}）')
        c = cal['dates'][cal['dates'] <= s][-300:]
        a = IDX[(IDX >= c[0]) & (IDX <= s)]
        if not a.equals(c):
            raise F.Refused(f'面板日期與市場日曆在訊號日前 300 日不同：面板缺 {[str(x.date()) for x in c.difference(a)][:5]}、多 {[str(x.date()) for x in a.difference(c)][:5]}')
    return conf, sec


def write_snapshot(picks, n_scored, s, out, meta, mode):
    p = Path(out) / f'picks_{s.date()}.csv'
    rows = F.read_rows(p)
    now = meta['run_utc']
    if rows:
        vmax = max(int(r['version']) for r in rows)
        last = [(int(r['rank']), r['code'], f"{float(r['score']):.10g}") for r in rows if int(r['version']) == vmax]
        new = [(x['rank'], x['code'], f"{x['score']:.10g}") for x in picks]
        if last == new:
            return 0, vmax, f'與既有第 {vmax} 版相同，不寫'
        ver, rc, note = vmax + 1, 3, f'與第 {vmax} 版不同（資料修正或面板改版）；舊版不動'
    else:
        ver, rc, note = 1, 0, '當期第一版'
    lag = (pd.Timestamp(now.replace('Z', '')).normalize() - s).days
    for x in picks:
        F.append_row(p, COLS, dict(version=ver, generated_utc=now, signal_date=str(s.date()), rank=x['rank'], code=x['code'], score=repr(x['score']),
                                   n_scored=n_scored, data_last_date=meta['data_last_date'], lag_days=lag, inputs_sha256=meta['inputs_sha256'],
                                   calendar_sha256=meta['calendar_sha256'], code_v2_sha256=meta['code_v6_sha256'], script_sha256=meta['script_sha256'],
                                   mode=mode, note=note + ('；逾期產生，須揭露' if meta['late'] else ''), lag_trading_days=meta['lag_td'], late=meta['late'],
                                   set_id=meta['set_id'], cross_calendar_sha256=meta['cross_sha'], tool_version='picks_snapshot_v7'))
    return rc, ver, note


def run(mode, signal_date, out, calendar=None, code_file=None, D=None, now_utc=None, anchor_sim=None, cross_calendar=None, accept=()):
    F.set_operator(accept)
    s = pd.Timestamp(signal_date)
    out = Path(out)
    official = F.is_official_dir(out)
    led = dict(run_utc=now_utc or F.utc_now(), signal_date=str(s.date()), mode=mode, tool_version='picks_snapshot_v7')
    if mode == 'real' and not official:
        print(f'[{s.date()}] 拒絕：真實模式只准輸出到正式資料夾 forward/（不得在其他資料夾預覽名單；MON-53 勘誤 4）')
        return 5
    if official and (mode != 'real' or calendar is not None or cross_calendar is not None or code_file is not None or D is not None
                     or now_utc is not None or anchor_sim is not None):
        print(f'[{s.date()}] 拒絕：正式輸出資料夾 forward/ 只接受 --real、預設日曆、預設 CODE_v7（未寫任何檔）')
        return 5
    can_log = False
    set_row = None
    seg = None
    try:
        anchor = F.make_anchor(out, anchor_sim, official)
        led['anchor'] = anchor.desc()
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor, script_sha=_SELF_SHA)
        F.check_records(out, anchor)
        can_log = not official
        if mode == 'real' and s < M.FWD_START:
            raise F.Refused(f'訊號日 {s.date()} 早於前推起點 {M.FWD_START.date()}')
        end = s.to_period('M').end_time.normalize() + pd.Timedelta(days=1)
        if mode == 'synthetic':
            cal = F.load_calendar(calendar) if calendar else F.synth_calendar()
            cal2 = F.load_calendar_file(cross_calendar) if cross_calendar else F.synth_calendar()
            _, sec = check_signal(cal, s, cal2=cal2)
            if D is None:
                MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
                D = L.make_synth()
            D = F.truncate_synth(D, end)
            MX.END = MX.SL.END = end
            inputs = {'synthetic': 'make_synth'}
        else:
            cal = F.load_calendar(None)
            cal2 = F.load_calendar_file(F.SECONDARY_CAL)
            _, sec = check_signal(cal, s, cal2=cal2)
            ref = F.load_hist_ref()
            set_row, acc_row, _, seg = LD.real_gate(out, anchor, s, ref)
            LD.verify_hist(set_row['panel_cache'], set_row['e50'], ref)
            last = LD.usable_last(set_row['panel_cache'])
            D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=min(end, last))
            LD.verify_loaded_set(meta, set_row)
            MX.END = MX.SL.END = end
            inputs = dict(set_id=set_row['set_id'], manifest_sha256=set_row['manifest_sha256'], acceptance_json_sha256=acc_row['json_sha256'],
                          fwdseg=dict(end=seg['end'], n_days=seg['n_days'], n_cmp=seg['n_cmp'], skipped=seg['skipped'],
                                     tsd_snapshot_sha256=set_row.get('tsd_snapshot_sha256', ''), a6=seg['a6'][:200]))
            if F.RELEASES_USED:                                         # F2：用到放行時記入（ledger 的 inputs_sha256 欄）
                inputs['releases'] = [dict(kind=x['kind'], id=x['id'], commit=x['commit'], ack=x['ack']) for x in F.RELEASES_USED]
        led['inputs_sha256'] = json.dumps(inputs, sort_keys=True)
        check_signal(cal, s, D)
        picks, n_scored = compute_picks(D, s)
        if len(picks) < N_PICK:
            raise F.Refused(f'有分數的股票只有 {n_scored} 檔，不足 {N_PICK}')
    except (F.Refused, F.DataError) as e:
        print(f'[{s.date()}] 拒絕：{e}')
        if can_log:
            F.append_row(out / 'picks_ledger.csv', LEDGER_COLS, dict(led, status='refused', reason=str(e)))
        return 5
    lag_td = F.trading_lag(cal, s, led['run_utc'])
    late = bool(mode == 'real' and lag_td > DEADLINE_TD)
    meta = dict(run_utc=led['run_utc'], data_last_date=str(D['IDX'][-1].date()), inputs_sha256=led['inputs_sha256'], calendar_sha256=cal['sha'],
                code_v6_sha256=shas['code_v6_sha256'], script_sha256=shas['script_sha256'], lag_td=lag_td, late=late,
                set_id=set_row['set_id'] if set_row else '', cross_sha=cal2['sha'])
    rc, ver, note = write_snapshot(picks, n_scored, s, out, meta, mode)
    p = out / f'picks_{s.date()}.csv'
    nrev, rmsg = 0, ''
    if seg is not None:                                               # D5：tsd 事後修正只記錄、不阻擋
        revs, rmsg = seg['revisions']
        if revs:
            nrev = F.record_revisions(out, anchor, revs, set_row['set_id'], seg['snapshot'], 'picks_snapshot_v7', led['run_utc'], seg.get('tg_head', ''))
        print(f'[{s.date()}] D5 事後修正比對：{rmsg}' + (f'；新記 {nrev} 列（tsd_revisions_v6.csv）' if nrev else ''))
    F.append_row(out / 'picks_ledger.csv', LEDGER_COLS, dict(led, status={0: 'written_or_same', 3: 'new_version'}[rc], version=ver, reason=note,
                                                            file=p.name, file_sha256_after=F.sha(p)))
    print(f"[{s.date()}] 名單（第 {ver} 版；{note}；訊號日後第 {lag_td} 個交易日{'，逾期須揭露' if late else ''}）：" +
          '、'.join(f"{x['rank']}.{x['code']}" for x in picks) + ('；請總監 commit picks 檔與 picks_ledger.csv' + ('、tsd_revisions_v6.csv' if nrev else '') if official else ''))
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--real', action='store_true')
    g.add_argument('--synthetic', action='store_true')
    ap.add_argument('--signal-date', required=True)
    ap.add_argument('--out-dir', default=str(F.FWD))
    ap.add_argument('--calendar', default=None, help='只限合成測試')
    ap.add_argument('--cross-calendar', default=None, help='只限合成測試')
    ap.add_argument('--code-file', default=None, help='只限測試')
    ap.add_argument('--anchor-sim', default=None, help='只限測試')
    ap.add_argument('--accept', action='append', default=[], help='F2：確認放行（ERRATA 已有的 FWD7-ACCEPT 記號 id 前綴；可多次）')
    a = ap.parse_args()
    sys.exit(run('real' if a.real else 'synthetic', a.signal_date, a.out_dir, a.calendar, a.code_file, anchor_sim=a.anchor_sim, cross_calendar=a.cross_calendar,
                 accept=a.accept))


if __name__ == '__main__':
    main()
