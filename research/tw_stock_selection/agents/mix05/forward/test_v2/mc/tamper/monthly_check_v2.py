#!/usr/bin/env python3
"""MIX-05 前推每月檢查 v2（FWD-01；取代 monthly_check.py 用於前推；原檔不改）。規則（環境公式、格權重、判斷時點）完全不變，只補程序：
  1. 以「月份」去重：同一月份只會有一列 decision；之後同月份任何不同結果（含不同判斷日）→ mismatch 列（不覆寫）。
  2. 證交所市場層級交易日曆核對（fwdv2lib：tsd 上市日 K 日期，交叉核對 ext_ownership/trading_days.txt）：
     判斷日＝日曆上該月最後交易日；0050 含息檔必須含該日，缺 → 拒寫（rc 2）。不再用 0050 檔自身日期判斷月底。
  3. 輸入檔空白值、同日重複列、無法解析、落在非交易日的列 → 直接報錯（rc 4），不寫任何列。
  4. mismatch 不重複追加：同月份、同內容的 mismatch 已記過就不再寫（仍回 rc 3）。
  5. 寫入前核對本程式與所有依賴檔（fwdv2lib、mix05lib、mix04lib_copy、mix02_mixlib_copy、PREREG.txt）sha 與 forward/CODE_v2.sha256，
     不符 → 拒寫（rc 5）；另核對 PREREG.txt＝PREREG.sha256。（0050 含息檔、OHLC、日曆為每月更新的資料，sha 記在列內、不在 CODE_v2。）
  6. execution 列只在 OHLC 有執行日開盤價時才寫（不寫無價格的佔位列）；同月已有 → 比對，不同 → mismatch（去重）。
  7. manual_assume_last 的月份，日後日曆出現下月日期時自動複核：判斷日相同 → 追加一列 confirm；不同 → mismatch。

--assume-last 使用限制（程式強制＋操作規範）：
  (a) 只在交易日曆「已含」該日、但還沒有下月日期、且該日不是該月最後一個日曆日時才需要（12-31 這類月底當天日曆已更新者不需要）；
  (b) 該日之後到月底只剩週六、週日（有任何平日就拒絕，等日曆更新；週六補班日請先查證交所公告，有補班就不得使用）；
  (c) 執行時間必須在該日台北 13:30 收盤後（UTC 05:30 後）；
  (d) 操作者須先查證交所當年度休市日公告，並在 FORWARD_SPEC_v2 規定的紀錄寫明；正式 tracker 不接受 --now-utc。
  (e) 下月第一個交易日資料到時必須再跑一次（補 execution 列，同時自動複核 → confirm 或 mismatch）。

用法（在 agents/mix05/ 下）：
  python3 -I -B forward/monthly_check_v2.py --month 2026-12 --e50 <0050 含息檔 date,adj> [--ohlc <0050 OHLC date,open,high,low,close>]
         [--tracker forward/forward_tracker.csv] [--calendar <日曆>] [--assume-last] [--dry]
  正式 tracker（forward/forward_tracker.csv）只接受預設日曆、不接受 --now-utc。
回傳碼：0＝已寫或已存在且一致；2＝資料不足（未寫）；3＝與既有紀錄不一致（mismatch 已記）；4＝輸入資料錯誤（未寫）；5＝程式 sha 不符／程序拒絕（未寫）。"""
import sys, json, argparse
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path(__file__).resolve().parent if Path(__file__).resolve().parent.name == 'forward' else Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
sys.path.insert(0, str(FWD))
sys.path.insert(0, str(FWD.parent))
import fwdv2lib as F  # noqa: E402
import mix05lib as M  # noqa: E402

RN = ('bull', 'range', 'bear')
COLS_V1 = ['run_utc', 'row_type', 'decision_date', 'e50_file', 'e50_sha256', 'e50_last_date', 'confirm', 'e50_tr_close', 'ma200', 'ret60', 'regime',
           'prev_decision_date', 'prev_regime', 'M3_ws', 'M3_we', 'M3_cash', 'M3_switch', 'M4_ws', 'M4_we', 'M4_cash', 'M4_switch', 'quarter_end', 'counted',
           'exec_date', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open', 'script_sha256', 'prereg_sha256', 'note']
COLS = COLS_V1 + ['decision_month', 'regime_engine_basis', 'exec_date_market', 'calendar_src', 'calendar_sha256', 'calendar_last_date',
                  'calendar_check', 'ohlc_file', 'ohlc_sha256', 'code_v2_sha256', 'tool_version']
KEYS = ['decision_date', 'regime', 'M3_ws', 'M3_we', 'M4_ws', 'M4_we']
EXKEYS = ['exec_date', 'e50_open_raw', 'e50_close_raw']
FWD0 = M.FWD_START
DEPS = ['forward/fwdv2lib.py', 'mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'PREREG.txt']


def norm(v):
    try:
        return f'{float(v):.6f}'
    except (TypeError, ValueError):
        return str(v)


def decide(e50, cal, per, assume_last, now_utc):
    """回傳 (dict, '') 或 (None, 原因)。只用 ≤ 判斷日的 0050 含息檔列（PREREG 三-2：前推以 0050 含息檔本身的列計算）。"""
    d, confirm, why = F.month_last_trading_day(cal, per, assume_last, now_utc)
    if d is None:
        return None, why
    if d not in e50.index:
        return None, f'0050 含息檔沒有 {per} 最後交易日 {d.date()} 的資料（資料未更新或 0050 停牌）；檔案最後一日 {e50.index[-1].date()}'
    s = e50['adj']
    x = s[s.index <= d]
    if len(x) < 261:
        return None, f'資料只有 {len(x)} 列，不足 200 日均線＋60 日報酬'
    g, m, r = M.regime_on_rows(x.to_numpy())
    out = dict(decision_date=str(d.date()), decision_month=str(per), confirm=confirm, e50_tr_close=float(x.iloc[-1]), ma200=float(m[-1]),
               ret60=float(r[-1]), regime=RN[int(g[-1])], g=int(g[-1]), cal_note=why)
    # 引擎口徑（含息收盤向前帶到市場日曆；D8 對照）：只用日曆 ≤ d
    cd = cal['dates'][cal['dates'] <= d]
    xe = s.reindex(cd.union(s.index[s.index <= d])).ffill().reindex(cd).dropna()
    out['regime_engine_basis'] = RN[int(M.L.regime_daily(xe.to_numpy())[-1])] if len(xe) >= 261 else ''
    # 上一個月：日曆上的上月最後交易日（日曆一定已涵蓋）
    pd_, _, _ = F.month_last_trading_day(cal, per - 1, False)
    if pd_ is not None and (s.index <= pd_).sum() >= 261:
        gp, _, _ = M.regime_on_rows(s[s.index <= pd_].to_numpy())
        out.update(prev_decision_date=str(pd_.date()), prev_regime=RN[int(gp[-1])], gp=int(gp[-1]))
        if pd_ not in s.index:
            out['cal_note'] = (out['cal_note'] + '；' if out['cal_note'] else '') + f'上月最後交易日 {pd_.date()} 0050 無列（以 ≤ 該日的列計算）'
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
    """執行日＝判斷日後第一個 0050 有列的日期（PREREG 八-2）；另記市場日曆上的次一交易日。只有 OHLC 有該日開盤價才回傳價格列。"""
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


def run(month, e50_path, ohlc_path, tracker, calendar=None, assume_last=False, dry=False, now_utc=None, code_file=None):
    per = pd.Period(month, 'M')
    official = F.same_path(tracker, F.OFFICIAL_TRACKER)
    if official and (calendar is not None or now_utc is not None or code_file is not None):
        print('[拒絕] 正式 tracker 只接受預設交易日曆、不接受 --now-utc／替代 CODE 檔'); return 5
    if not str(tracker).endswith('.csv'):
        print('[拒絕] tracker 必須是 .csv'); return 5
    try:
        shas = F.verify_code(__file__, DEPS, code_file or F.CODE_V2)
    except F.Refused as e:
        print(f'[{month}] 拒寫：{e}'); return 5
    try:
        e50 = F.read_strict(e50_path, ['adj'])
        ohlc = F.read_strict(ohlc_path, ['open', 'close']) if ohlc_path and Path(ohlc_path).exists() else None
        cal = F.load_calendar(calendar)
        bad = F.rows_not_in_calendar(e50.index, cal)
        if bad:
            raise F.DataError(f'0050 含息檔有 {len(bad)} 列落在非交易日（日曆 {cal["first"]}～{cal["last"]}）：{bad[:5]}')
        if ohlc is not None:
            bad = F.rows_not_in_calendar(ohlc.index, cal)
            if bad:
                raise F.DataError(f'OHLC 檔有 {len(bad)} 列落在非交易日：{bad[:5]}')
        sec = F.secondary_check(cal, per) if calendar is None else '測試／替代日曆（未做交叉核對）'
    except F.DataError as e:
        print(f'[{month}] 輸入資料錯誤，未寫任何列：{e}'); return 4
    base = dict(run_utc=now_utc or F.utc_now(), e50_file=str(e50_path), e50_sha256=F.sha(e50_path), e50_last_date=str(e50.index[-1].date()),
                script_sha256=shas['script_sha256'], prereg_sha256=shas['prereg_sha256'], code_v2_sha256=shas['code_v2_sha256'],
                calendar_src=cal['src'], calendar_sha256=cal['sha'], calendar_last_date=cal['last'], calendar_check=sec,
                ohlc_file=str(ohlc_path or ''), ohlc_sha256=F.sha(ohlc_path) if ohlc is not None else '', tool_version='monthly_check_v2')
    dec, why = decide(e50, cal, per, assume_last, now_utc)
    if dec is None:
        print(f'[{month}] 資料不足，未寫列：{why}'); return 2
    try:
        return write_rows(month, per, dec, base, sec, e50, ohlc, cal, tracker, dry)
    except F.Refused as e:
        print(f'[{month}] 拒寫：{e}'); return 5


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
            seen = [r for r in month_rows(rows, per, ('mismatch',)) if r['note'].endswith(payload)]
            print(f'  ⚠ 與既有 {per} decision 列不一致：{diff}')
            if seen:
                print('  同內容 mismatch 已記過，不重複追加')
            elif not dry:
                F.append_row(tracker, COLS, dict(row, row_type='mismatch', note=f'與既有 {per} decision 列不一致：{payload}')); rows = F.read_rows(tracker)
                print('  已寫 mismatch 列（原列不動）')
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
            print(f'  ⚠ 與既有 execution 列不一致：{diff}')
            if not any(r['note'].endswith(payload) for r in month_rows(rows, per, ('mismatch_exec',))) and not dry:
                F.append_row(tracker, COLS, dict(erow, row_type='mismatch_exec', note=f'與既有 {per} execution 列不一致：{payload}'))
                print('  已寫 mismatch_exec 列')
            else:
                print('  同內容 mismatch_exec 已記過，不重複追加')
            rc = 3
    elif not dry:
        F.append_row(tracker, COLS, erow)
        print('  已寫 execution 列')
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--month', required=True)
    ap.add_argument('--e50', required=True, help='0050 含息收盤檔（date, adj）；必填，不再預設舊檔')
    ap.add_argument('--ohlc', default=None)
    ap.add_argument('--tracker', default=str(F.OFFICIAL_TRACKER))
    ap.add_argument('--calendar', default=None, help='替代交易日曆（只限測試；正式 tracker 不接受）')
    ap.add_argument('--assume-last', action='store_true')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--now-utc', default=None, help='只限測試（正式 tracker 不接受）')
    ap.add_argument('--code-file', default=None, help='只限測試（正式 tracker 不接受）')
    a = ap.parse_args()
    sys.exit(run(a.month, a.e50, a.ohlc, a.tracker, a.calendar, a.assume_last, a.dry, a.now_utc, a.code_file))


if __name__ == '__main__':
    main()

# tampered
