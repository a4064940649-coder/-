#!/usr/bin/env python3
"""MIX-05 前推每月檢查 v7（FWD-06；monthly_check_v4～v6 原檔不改）。規則（環境公式、格權重、判斷時點）完全不變：
decide、execution、norm、month_rows、write_rows、_mis_key 與 v4／v5／v6 逐 AST 相同（test_v7/test_v7_rules_ast.py）；同一份資料寫出的判斷與 v6 逐欄相同（test_v7_v6v7.py）。
2026-12-31 首判與 2027-01-04 執行以 monthly_check_v5、2027-01 起以 monthly_check_v6（MON-57）；v7 生效後（總監 commit＋MON-58＋ERRATA）自下一個月份起接手。
v6 的程序全部保留（N1～N15、D1、D6、D7、D11、D12、D13、D16、D8～D10、R13、E2～E8），另修 MON-57：
  F3  除權息事件須與 tsd 相符（tsd 顯示一般交易日 → rc 4）、參考價＝前收−息、息事件須在已 commit 的 TWT49U 月檔有該日（月檔未 commit → rc 2；無該日 → rc 4）；
      單一來源偽造事件不再能在一般交易日放入假股利。
  F2  D10／E6 的倒帶解除須 ERRATA 固定章節＋單獨 commit＋本次命令列 --accept（見 fwdv7lib）。F4、F5 見 fwdv7lib。
  既有列 tool_version 接受 monthly_check_v7、monthly_check_v6、monthly_check_v5、monthly_check_v4（v7 照常比對、不重寫），及 counted≠True 的 monthly_check_v3 列。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/v7/monthly_check_v7.py --month 2027-02 --e50 <0050 含息檔 date,adj> [--ohlc <0050 OHLC date,open,high,low,close>] [--assume-last]
      [--accept <id 前綴>] 2>&1 | tee -a forward/monthly_check_v7_log.txt
  測試：另加 --tracker <測試 tracker（不得在 forward/）> 與 --calendar／--cross-calendar／--now-utc／--code-file／--tsd-daily／--e50-ref／--events／--twt-dir（正式 tracker 一律不接受）。
回傳碼：0＝已寫或已存在且一致；2＝資料不足（未寫）；3＝與既有紀錄不一致（mismatch 已記）；4＝輸入資料錯誤（未寫）；5＝程式 sha 不符／程序拒絕（未寫）。"""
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
M = F.load_frozen('mix05lib')

RN = ('bull', 'range', 'bear')
COLS_V1 = ['run_utc', 'row_type', 'decision_date', 'e50_file', 'e50_sha256', 'e50_last_date', 'confirm', 'e50_tr_close', 'ma200', 'ret60', 'regime',
           'prev_decision_date', 'prev_regime', 'M3_ws', 'M3_we', 'M3_cash', 'M3_switch', 'M4_ws', 'M4_we', 'M4_cash', 'M4_switch', 'quarter_end', 'counted',
           'exec_date', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open', 'script_sha256', 'prereg_sha256', 'note']
COLS = COLS_V1 + ['decision_month', 'regime_engine_basis', 'exec_date_market', 'calendar_src', 'calendar_sha256', 'calendar_last_date',
                  'calendar_check', 'ohlc_file', 'ohlc_sha256', 'code_v2_sha256', 'tool_version']       # 欄位與 v2～v4 相同（code_v2_sha256 欄寫 CODE_v7 的 sha）
KEYS = ['decision_date', 'regime', 'M3_ws', 'M3_we', 'M4_ws', 'M4_we', 'e50_tr_close', 'ma200', 'ret60']     # N12：加入收盤、均線、60 日報酬
EXKEYS = ['exec_date', 'e50_open_raw', 'e50_close_raw']
FWD0 = M.FWD_START
TOOL_VERSION = 'monthly_check_v7'
PREV_OK = ('monthly_check_v6', 'monthly_check_v5', 'monthly_check_v4')   # v6（2027-01 起）、v5（12-31 首判）、v4 寫的列全部接受（判斷逐欄相同，test_v7_v6v7）
OLD_OK = 'monthly_check_v3'                 # 只接受 counted≠True 的 v3 列（定版前月份）
N15_DATE = pd.Timestamp('2026-12-31')


def norm(v):
    try:
        return f'{float(v):.6f}'
    except (TypeError, ValueError):
        return str(v)


def decide(e50, cal, per, assume_last, now_utc):
    """同 v2：回傳 (dict, '') 或 (None, 原因)。"""
    d, confirm, why = F.month_last_trading_day(cal, per, assume_last, now_utc)
    if d is None:
        return None, why
    s = e50['adj']
    halted = d not in e50.index
    if halted and not (e50.index > d).any():
        return None, (f'0050 含息檔沒有 {per} 最後交易日 {d.date()} 的資料；檔案最後一日 {e50.index[-1].date()}（資料未更新 → 等資料；'
                      f'若 0050 該日停牌：含息檔有 {d.date()} 之後的列時重跑，依 FORWARD_SPEC_v3 三-4 自動以向前帶計算，不需任何人決定）')
    if halted:
        # FORWARD_SPEC_v3 三-4（機械規則）：含息檔有 d 之後的列、卻沒有 d → 視為 0050 於 d 停牌；
        # 以 ≤ d 最後一筆含息收盤向前帶到市場日曆（＝凍結引擎 swinglib.load_e50 的作法），環境即引擎口徑。
        cdh = cal['dates'][cal['dates'] <= d]
        x = s.reindex(cdh.union(s.index[s.index <= d])).ffill().reindex(cdh).dropna()
    else:
        x = s[s.index <= d]
    if len(x) < 261:
        return None, f'資料只有 {len(x)} 列，不足 200 日均線＋60 日報酬'
    g, m, r = M.regime_on_rows(x.to_numpy())
    out = dict(decision_date=str(d.date()), decision_month=str(per), confirm=confirm, e50_tr_close=float(x.iloc[-1]), ma200=float(m[-1]),
               ret60=float(r[-1]), regime=RN[int(g[-1])], g=int(g[-1]), cal_note=why)
    if halted:
        out['cal_note'] = (why + '；' if why else '') + (f'halted_ffill：0050 於 {d.date()} 無列而含息檔有其後的列（停牌），依 FORWARD_SPEC_v3 三-4 '
                                                        f'以 {s.index[s.index < d][-1].date()} 含息收盤向前帶到市場日曆計算（＝引擎口徑）')
    cd = cal['dates'][cal['dates'] <= d]
    xe = s.reindex(cd.union(s.index[s.index <= d])).ffill().reindex(cd).dropna()
    out['regime_engine_basis'] = RN[int(M.L.regime_daily(xe.to_numpy())[-1])] if len(xe) >= 261 else ''
    pd_, _, _ = F.month_last_trading_day(cal, per - 1, False)
    if pd_ is not None and (s.index <= pd_).sum() >= 261:
        if pd_ in s.index:
            gp, _, _ = M.regime_on_rows(s[s.index <= pd_].to_numpy())
        else:                                   # 上月最後交易日 0050 停牌：同三-4，向前帶到市場日曆（與該月 decision 列的算法一致）
            cdp = cal['dates'][cal['dates'] <= pd_]
            gp, _, _ = M.regime_on_rows(s.reindex(cdp.union(s.index[s.index <= pd_])).ffill().reindex(cdp).dropna().to_numpy())
            out['cal_note'] = (out['cal_note'] + '；' if out['cal_note'] else '') + f'上月最後交易日 {pd_.date()} 0050 無列（三-4：向前帶計算）'
        out.update(prev_decision_date=str(pd_.date()), prev_regime=RN[int(gp[-1])], gp=int(gp[-1]))
    else:
        out.update(prev_decision_date='', prev_regime='', gp=None)
    for c in ('M3', 'M4'):
        ws, we, cash = M.target(c, out['g'])
        out.update({f'{c}_ws': ws, f'{c}_we': we, f'{c}_cash': cash})
        out[f'{c}_switch'] = '' if out['gp'] is None else bool(M.CELLS[c][out['g']] != M.CELLS[c][out['gp']])
    out['quarter_end'] = per.month in (3, 6, 9, 12)
    out['counted'] = pd.Timestamp(out['decision_date']) >= FWD0
    return out, ''


def execution(e50, ohlc, cal, ddate):
    """同 v2。"""
    d = pd.Timestamp(ddate)
    after = e50[e50.index > d]
    nxt = cal['dates'][cal['dates'] > d]
    exm = str(nxt[0].date()) if len(nxt) else ''
    if not len(after):
        return None, '執行日 0050 含息資料尚未到'
    ed = after.index[0]
    note = '' if (exm and str(ed.date()) == exm) else f'0050 執行日 {ed.date()} ≠ 市場次一交易日 {exm or "（日曆未到）"}（停牌順延或日曆未更新）'
    if ohlc is None:
        return None, '未提供 OHLC 檔（開盤價待補，下次再跑）'
    if ed not in ohlc.index:
        return None, f'OHLC 檔沒有 {ed.date()}（開盤價待補，下次再跑）'
    o, c = float(ohlc.loc[ed, 'open']), float(ohlc.loc[ed, 'close'])
    return dict(exec_date=str(ed.date()), exec_date_market=exm, e50_open_raw=o, e50_close_raw=c,
                e50_tr_open=o / c * float(after['adj'].iloc[0]), note=note), ''


def month_rows(rows, per, types):
    return [r for r in rows if r['row_type'] in types and (r.get('decision_month') or r['decision_date'][:7]) == str(per)]


def run(month, e50_path, ohlc_path, tracker, calendar=None, assume_last=False, dry=False, now_utc=None, code_file=None, cross_calendar=None,
        tsd_daily=None, e50_ref=None, events=None, twt_dir=None, accept=()):
    F.set_operator(accept)
    per = pd.Period(month, 'M')
    official = F.is_official_tracker(tracker)
    if official and (calendar is not None or now_utc is not None or code_file is not None or cross_calendar is not None
                     or tsd_daily is not None or e50_ref is not None or events is not None or twt_dir is not None):
        print('[拒絕] 正式 tracker 只接受預設交易日曆、交叉日曆、tsd、凍結含息參考、事件檔、TWT49U，不接受 --now-utc／替代 CODE 檔'); return 5
    if not str(tracker).endswith('.csv'):
        print('[拒絕] tracker 必須是 .csv'); return 5
    if not official and Path(tracker).name == F.OFFICIAL_TRACKER.name:
        print('[拒絕] 檔名 forward_tracker.csv 保留給正式 tracker（forward/）；測試 tracker 請用其他檔名'); return 5
    if not official and F.is_same_file(Path(tracker).parent if str(Path(tracker).parent) else '.', F.FWD):
        print('[拒絕] 測試模式不得寫入 forward/ 頂層（N14；只有正式 tracker forward/forward_tracker.csv 可在此）'); return 5
    if F.is_symlink(tracker):
        print(f'[拒絕] tracker {tracker} 是符號連結（N13），拒寫'); return 5
    if Path(tracker).exists() and F.nlink(tracker) > 1:
        print(f'[拒絕] tracker {tracker} 有硬連結（st_nlink={F.nlink(tracker)}），拒寫'); return 5
    try:
        anchor = F.GitAnchor(F.FWD) if official else None
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor, script_sha=_SELF_SHA)
        if official:
            F.check_records(F.FWD, anchor)
            bad_v = sorted({r.get('tool_version', '') for r in F.read_rows(tracker)
                            if not (r.get('tool_version') in (TOOL_VERSION,) + PREV_OK or (r.get('tool_version') == OLD_OK and r.get('counted') != 'True'))})
            if bad_v:
                raise F.Refused(f'正式 tracker 有非 {TOOL_VERSION}／{"／".join(PREV_OK)} 寫入的列（{bad_v}；v3 只接受 counted≠True 的定版前列）；須總監查明')
        ref, ref_raw, ref_src = F.load_e50_ref(anchor, e50_ref)
    except F.Refused as e:
        print(f'[{month}] 拒寫：{e}'); return 5
    except F.DataError as e:
        print(f'[{month}] 凍結含息參考檔格式錯誤，未寫任何列：{e}'); return 4
    try:
        emsg = ''
        e50_raw, e50_sha = F.read_once(e50_path)                            # D16：讀一次、算一次
        e50 = F.read_strict(e50_path, ['adj'], data=e50_raw)
        ohlc_raw, ohlc_sha, ohlc = None, '', None
        if ohlc_path and Path(ohlc_path).exists():
            ohlc_raw, ohlc_sha = F.read_once(ohlc_path)
            ohlc = F.read_strict(ohlc_path, ['open', 'close'], data=ohlc_raw)
        cal = F.load_calendar(calendar)
        cal2 = F.load_calendar_file(cross_calendar or F.SECONDARY_CAL)
        bad = F.rows_not_in_calendar(e50.index, cal)
        if bad:
            raise F.DataError(f'0050 含息檔有 {len(bad)} 列落在非交易日（日曆 {cal["first"]}～{cal["last"]}）：{bad[:5]}')
        if ohlc is not None:
            bad = F.rows_not_in_calendar(ohlc.index, cal)
            if bad:
                raise F.DataError(f'OHLC 檔有 {len(bad)} 列落在非交易日：{bad[:5]}')
        src = F.live_tsd(tsd_daily)
        hist = F.e50_ref_check(e50, ref, e50_raw, ref_raw)                  # N2＋D13
        evs, emsg = ({}, '') if e50.index[-1] <= ref.index[-1] else \
            F.load_e50_events(anchor, events, twt_dir, ref.index[-1] + pd.Timedelta(days=1), e50.index[-1])     # E2／F3：已 commit 的事件檔＋TWT49U
        fwdc = F.e50_fwd_check(e50, ref.index[-1], src, evs, raw=e50_raw)   # D1＋E2＋E3
        dec, why = decide(e50, cal, per, assume_last, now_utc)
        if dec is None:
            print(f'[{month}] 資料不足，未寫列：{why}'); return 2
        d = pd.Timestamp(dec['decision_date'])
        pdd = pd.Timestamp(dec['prev_decision_date']) if dec['prev_decision_date'] else None
        rows_chk = F.e50_rows_check(e50, cal, d, pdd, ohlc, **({'root': tsd_daily} if tsd_daily else {}))     # N1＋N3＋D6＋D7
        ohlc_msg, ohlc_ok = F.ohlc_check(ohlc_raw, src) if ohlc is not None else ('未提供 OHLC 檔', set())    # D11
        sec = F.cross_check(cal, cal2, (per - 1).start_time, d, per.end_time.normalize(), per=per,
                            assume_last=(dec['confirm'] == 'manual_assume_last'), now_utc=now_utc)
    except F.NotReady as e:
        print(f'[{month}] 資料不足，未寫列：{e}'); return 2
    except F.DataError as e:
        print(f'[{month}] 輸入資料錯誤，未寫任何列：{e}'); return 4
    except F.Refused as e:
        print(f'[{month}] 拒寫：{e}'); return 5
    print(f'[{month}] N2/D13 {hist}（{ref_src}）；D1 {fwdc}' + (f'（E2 {emsg}）' if emsg else '') + f'；N1/N3/D6 {rows_chk}；D11 {ohlc_msg}')
    if per == N15_DATE.to_period('M') and d != N15_DATE:
        dec['cal_note'] = (dec['cal_note'] + '；' if dec['cal_note'] else '') + (f'N15：2026-12 市場最後交易日為 {d.date()}（不是 PREREG 的前推起點 2026-12-31）；'
                                                                                 '依 FORWARD_SPEC_v7 三-5 處理，本列 counted 依凍結規則計算')
    # D12：執行日必須已在主、交叉日曆中，且 OHLC 當日列已經 tsd 核對，才寫 execution 列
    ohlc_w, d12 = ohlc, ''
    ex_pre, _ = execution(e50, ohlc, cal, dec['decision_date'])
    if ex_pre is not None:
        ed = pd.Timestamp(ex_pre['exec_date'])
        if not ex_pre['exec_date_market'] or ed not in cal['dates'] or ed not in cal2['dates'] or ed not in ohlc_ok:
            d12 = (f'D12：執行日 {ed.date()} 尚未經主日曆（最後一日 {cal["last"]}）與交叉日曆（最後一日 {cal2["last"]}）確認為交易日、或 OHLC 當日列尚未經 tsd 核對'
                   ' → 本次不寫 execution 列；待 tsd 與 trading_days.txt 更新到執行日後，以同一指令重跑')
            ohlc_w = None
            print(f'  {d12}')
    had_dec = bool(month_rows(F.read_rows(tracker), per, ('decision',)))
    base = dict(run_utc=now_utc or F.utc_now(), e50_file=str(e50_path), e50_sha256=e50_sha, e50_last_date=str(e50.index[-1].date()),
                script_sha256=shas['script_sha256'], prereg_sha256=shas['prereg_sha256'], code_v2_sha256=shas['code_v6_sha256'],
                calendar_src=cal['src'], calendar_sha256=cal['sha'], calendar_last_date=cal['last'], calendar_check=sec,
                ohlc_file=str(ohlc_path or ''), ohlc_sha256=ohlc_sha if ohlc is not None else '', tool_version=TOOL_VERSION)
    try:
        rc = write_rows(month, per, dec, base, sec, e50, ohlc_w, cal, tracker, dry)
    except F.Refused as e:
        print(f'[{month}] 拒寫：{e}'); return 5
    if d12 and rc == 0 and had_dec:
        print(f'[{month}] 資料不足（D12，execution 列待日曆更新），本次未寫列'); rc = 2
    if official and not dry:
        print('  正式 tracker 若有更動：請總監立即 commit forward/forward_tracker.csv 與 log（下次執行前必須已 commit，否則拒跑）')
    return rc


def _mis_key(payload, *shas):
    return payload + ' |src ' + '|'.join(shas)


def write_rows(month, per, dec, base, sec, e50, ohlc, cal, tracker, dry):
    row = dict(base, row_type='decision', **{k: v for k, v in dec.items() if k not in ('g', 'gp', 'cal_note')})
    row['note'] = '；'.join(x for x in (dec['cal_note'], '' if dec['counted'] else '定版前月份（不計入前推，僅自測／參考）',
                                       '' if dec['regime_engine_basis'] in ('', dec['regime']) else f'D8 差異：引擎口徑 {dec["regime_engine_basis"]}（以 forward_eval 為準）') if x)
    print(f"[{month}] 判斷日 {dec['decision_date']}（{dec['confirm']}；{sec}）：0050 含息 {dec['e50_tr_close']:.4f}、200 日均 {dec['ma200']:.4f}、"
          f"60 日報酬 {dec['ret60']*100:+.2f}% → {dec['regime']}（引擎口徑 {dec['regime_engine_basis']}；上月 {dec['prev_decision_date']} {dec['prev_regime']}）；"
          f"M3＝{dec['M3_ws']}/{dec['M3_we']}/{dec['M3_cash']} 切換 {dec['M3_switch']}；M4＝{dec['M4_ws']}/{dec['M4_we']}/{dec['M4_cash']} 切換 {dec['M4_switch']}；"
          f"季底 {dec['quarter_end']}；計入前推 {dec['counted']}")
    rows = F.read_rows(tracker)
    rc = 0
    olds = month_rows(rows, per, ('decision',))
    if len(olds) > 1:
        print(f'  ⚠ tracker 已有 {len(olds)} 列 {per} decision（舊版殘留）；以第一列為準比對')
    if olds:
        old = olds[0]
        diff = {k: (old[k], row[k]) for k in KEYS if norm(old[k]) != norm(row[k])}
        if diff:
            payload = json.dumps(diff, ensure_ascii=False, sort_keys=True)
            key = _mis_key(payload, row['e50_sha256'])
            seen = [r for r in month_rows(rows, per, ('mismatch',)) if r['note'].endswith(key)]
            print(f'  ⚠ 與既有 {per} decision 列不一致：{diff}（0050 檔 sha {row["e50_sha256"][:12]}）')
            if seen:
                print('  同內容、同來源檔的 mismatch 已記過，不重複追加')
            elif not dry:
                F.append_row(tracker, COLS, dict(row, row_type='mismatch', note=f'與既有 {per} decision 列不一致：{key}')); rows = F.read_rows(tracker)
                print('  已寫 mismatch 列（原列不動；去重鍵含 0050 檔 sha）')
            rc = 3
        else:
            print('  既有 decision 列一致，不重寫')
            if old['confirm'] == 'manual_assume_last' and dec['confirm'] != 'manual_assume_last' and not month_rows(rows, per, ('confirm',)) and not dry:
                F.append_row(tracker, COLS, dict(row, row_type='confirm', note=f'人工 --assume-last 經日曆複核（{dec["confirm"]}）：判斷日與環境相同'))
                rows = F.read_rows(tracker)
                print('  已寫 confirm 列（--assume-last 經日曆複核）')
    elif not dry:
        F.append_row(tracker, COLS, row); rows = F.read_rows(tracker)
        print(f'  已寫 decision 列 → {tracker}')
    ex, why = execution(e50, ohlc, cal, dec['decision_date'])
    if ex is None:
        print(f'  execution 列未寫：{why}')
        return rc
    erow = dict(base, row_type='execution', decision_date=dec['decision_date'], decision_month=str(per), regime=dec['regime'], counted=dec['counted'],
                **{k: dec[k] for k in ('M3_ws', 'M3_we', 'M3_cash', 'M4_ws', 'M4_we', 'M4_cash', 'quarter_end')}, **ex)
    print(f"  執行日 {ex['exec_date']}（市場次一交易日 {ex['exec_date_market']}）：0050 官方開盤 {ex['e50_open_raw']}、收盤 {ex['e50_close_raw']}、含息開盤指數 {ex['e50_tr_open']:.4f} {ex['note']}")
    olde = month_rows(rows, per, ('execution',))
    if olde:
        diff = {k: (olde[0][k], erow[k]) for k in EXKEYS if norm(olde[0][k]) != norm(erow[k])}
        if not diff:
            print('  既有 execution 列一致，不重寫')
        else:
            payload = json.dumps(diff, ensure_ascii=False, sort_keys=True)
            key = _mis_key(payload, erow['e50_sha256'], erow['ohlc_sha256'])
            print(f'  ⚠ 與既有 execution 列不一致：{diff}')
            if not any(r['note'].endswith(key) for r in month_rows(rows, per, ('mismatch_exec',))) and not dry:
                F.append_row(tracker, COLS, dict(erow, row_type='mismatch_exec', note=f'與既有 {per} execution 列不一致：{key}'))
                print('  已寫 mismatch_exec 列')
            else:
                print('  同內容、同來源檔的 mismatch_exec 已記過，不重複追加')
            rc = 3
    elif not dry:
        F.append_row(tracker, COLS, erow)
        print('  已寫 execution 列')
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--month', required=True)
    ap.add_argument('--e50', required=True, help='0050 含息收盤檔（date, adj）；必填')
    ap.add_argument('--ohlc', default=None)
    ap.add_argument('--tracker', default=str(F.OFFICIAL_TRACKER))
    ap.add_argument('--calendar', default=None, help='替代主日曆（只限測試；正式 tracker 不接受）')
    ap.add_argument('--cross-calendar', default=None, help='替代交叉日曆（只限測試；正式 tracker 不接受）')
    ap.add_argument('--assume-last', action='store_true')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--now-utc', default=None, help='只限測試（正式 tracker 不接受）')
    ap.add_argument('--code-file', default=None, help='只限測試（正式 tracker 不接受）')
    ap.add_argument('--tsd-daily', default=None, help='只限測試：替代 tsd 上市日 K 資料夾（N1／D1／D11）')
    ap.add_argument('--e50-ref', default=None, help='只限測試：替代凍結含息參考檔（N2／D1／D13；預設＝git HEAD 的 e50_spliced.csv）')
    ap.add_argument('--events', default=None, help='只限測試：替代 0050 除權息事件檔（E2；預設＝git HEAD 的 raw/e50_tr_official/etf_0050_events.csv）')
    ap.add_argument('--twt-dir', default=None, help='只限測試：替代 TWT49U 封存資料夾（F3；預設＝git HEAD 的 raw/twt49u/twse-exright）')
    ap.add_argument('--accept', action='append', default=[], help='F2：確認放行（ERRATA 已有的 FWD7-ACCEPT-REFLOG 記號 commit id 前 12 碼以上；可多次）')
    a = ap.parse_args()
    sys.exit(run(a.month, a.e50, a.ohlc, a.tracker, a.calendar, a.assume_last, a.dry, a.now_utc, a.code_file, a.cross_calendar, a.tsd_daily, a.e50_ref, a.events,
                 a.twt_dir, a.accept))


if __name__ == '__main__':
    main()

# tampered
