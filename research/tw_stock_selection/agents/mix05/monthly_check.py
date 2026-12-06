#!/usr/bin/env python3
"""MIX-05 前推每月檢查（PREREG 第八節）。只讀本機資料；不連網、不下單；只追加寫 forward_tracker.csv（不覆寫、不刪列）。
用法：python3 -I -B monthly_check.py --month 2026-12 [--e50 含息檔.csv] [--ohlc 0050_OHLC.csv] [--tracker forward/forward_tracker.csv] [--assume-last] [--dry]
  --month      判斷月份（該月最後一個交易日收盤判斷）。
  --e50        0050 含息收盤檔（欄位 date, adj）。預設＝MIX-04／本題歷史用的 e50_spliced（v2_2026-11-21）；資料組更新後請傳新版路徑。
  --ohlc       0050 官方 OHLC（date, open, high, low, close），用來記執行日開盤價；預設＝歷史快取 e50_ohlc.csv（若存在）。
  --assume-last 檔內還沒有下個月日期時，由操作者確認「檔案最後一列就是該月最後交易日」（例如 12-31 收盤後當晚）。
  --dry        只印不寫。
回傳碼：0＝已寫或已存在且一致；2＝資料不足（未寫）；3＝與既有紀錄不一致（已寫 mismatch 列）。"""
import sys, csv, json, time, hashlib, argparse
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix05lib as M  # noqa: E402

RN = ('bull', 'range', 'bear')
COLS = ['run_utc', 'row_type', 'decision_date', 'e50_file', 'e50_sha256', 'e50_last_date', 'confirm', 'e50_tr_close', 'ma200', 'ret60', 'regime',
        'prev_decision_date', 'prev_regime', 'M3_ws', 'M3_we', 'M3_cash', 'M3_switch', 'M4_ws', 'M4_we', 'M4_cash', 'M4_switch', 'quarter_end', 'counted',
        'exec_date', 'e50_open_raw', 'e50_close_raw', 'e50_tr_open', 'script_sha256', 'prereg_sha256', 'note']
FWD0 = pd.Timestamp('2026-12-31')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_e50(path):
    s = pd.read_csv(path, parse_dates=['date']).sort_values('date')
    s = s.dropna(subset=['adj']).drop_duplicates('date', keep='last').set_index('date')['adj'].astype(float)
    return s


def month_last_row(s, per):
    x = s[s.index.to_period('M') == per]
    return x.index[-1] if len(x) else None


def decide(s, per, assume_last=False):
    """回傳 dict（判斷結果）或 (None, 原因)。只用 ≤ 判斷日的列。"""
    d = month_last_row(s, per)
    if d is None:
        return None, f'檔內沒有 {per} 的資料'
    has_next = bool((s.index.to_period('M') > per).any())
    if has_next:
        confirm = 'file_has_next_month'
    elif assume_last:
        confirm = 'manual_assume_last'
    else:
        return None, f'檔案最後一日 {s.index[-1].date()} 之後沒有下個月資料，無法確認是 {per} 最後交易日；確認後加 --assume-last'
    x = s[s.index <= d]
    if len(x) < 261:
        return None, f'資料只有 {len(x)} 列，不足 200 日均線＋60 日報酬'
    g, m, r = M.regime_on_rows(x.to_numpy())
    out = dict(decision_date=str(d.date()), confirm=confirm, e50_tr_close=float(x.iloc[-1]), ma200=float(m[-1]), ret60=float(r[-1]), regime=RN[int(g[-1])], g=int(g[-1]))
    # 上一個月底（同一檔、同一公式；只用 ≤ 該日的列）
    pd_ = month_last_row(s, per - 1)
    if pd_ is not None and (s.index <= pd_).sum() >= 261:
        gp, _, _ = M.regime_on_rows(s[s.index <= pd_].to_numpy())
        out.update(prev_decision_date=str(pd_.date()), prev_regime=RN[int(gp[-1])], gp=int(gp[-1]))
    else:
        out.update(prev_decision_date='', prev_regime='', gp=None)
    for c in ('M3', 'M4'):
        ws, we, cash = M.target(c, out['g'])
        out.update({f'{c}_ws': ws, f'{c}_we': we, f'{c}_cash': cash})
        if out['gp'] is None:
            out[f'{c}_switch'] = ''
        else:
            out[f'{c}_switch'] = bool(M.CELLS[c][out['g']] != M.CELLS[c][out['gp']])
    out['quarter_end'] = per.month in (3, 6, 9, 12)
    out['counted'] = pd.Timestamp(out['decision_date']) >= FWD0
    return out, ''


def execution(s, ohlc_path, ddate):
    """判斷日後第一個 0050 有列的日期＝執行日；有 OHLC 時記官方開盤與含息開盤指數。"""
    after = s[s.index > pd.Timestamp(ddate)]
    if not len(after):
        return None
    ed = after.index[0]
    row = dict(exec_date=str(ed.date()), e50_open_raw='', e50_close_raw='', e50_tr_open='', note='')
    if ohlc_path and Path(ohlc_path).exists():
        o = pd.read_csv(ohlc_path, parse_dates=['date']).set_index('date')
        if ed in o.index and np.isfinite(o.loc[ed, 'open']) and o.loc[ed, 'close'] > 0:
            row.update(e50_open_raw=float(o.loc[ed, 'open']), e50_close_raw=float(o.loc[ed, 'close']),
                       e50_tr_open=float(o.loc[ed, 'open'] / o.loc[ed, 'close'] * after.iloc[0]))
        else:
            row['note'] = f'OHLC 檔沒有 {ed.date()}（開盤價待補；只記執行日）'
    else:
        row['note'] = '未提供 OHLC 檔（開盤價待補；只記執行日）'
    return row


def read_tracker(path):
    if not Path(path).exists():
        return []
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def append(path, row):
    new = not Path(path).exists()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if new:
            w.writeheader()
        w.writerow({c: row.get(c, '') for c in COLS})


KEYS = ['decision_date', 'regime', 'M3_ws', 'M3_we', 'M4_ws', 'M4_we']


def norm(v):
    try:
        return f'{float(v):.6f}'
    except (TypeError, ValueError):
        return str(v)


def run(month, e50, ohlc, tracker, assume_last=False, dry=False, now_utc=None):
    per = pd.Period(month, 'M')
    s = read_e50(e50)
    base = dict(run_utc=now_utc or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), e50_file=str(e50), e50_sha256=sha(e50),
                e50_last_date=str(s.index[-1].date()), script_sha256=sha(__file__),
                prereg_sha256=sha(HERE / 'PREREG.txt') if (HERE / 'PREREG.txt').exists() else '')
    dec, why = decide(s, per, assume_last)
    if dec is None:
        print(f'[{month}] 資料不足，未寫列：{why}')
        return 2
    row = dict(base, row_type='decision', **{k: v for k, v in dec.items() if k not in ('g', 'gp')})
    if not dec['counted']:
        row['note'] = '定版前月份（不計入前推，僅自測／參考）'
    print(f"[{month}] 判斷日 {dec['decision_date']}（{dec['confirm']}）：0050 含息 {dec['e50_tr_close']:.4f}、200 日均 {dec['ma200']:.4f}、60 日報酬 {dec['ret60']*100:+.2f}% → {dec['regime']}"
          f"（上月 {dec['prev_decision_date']} {dec['prev_regime']}）；M3 選股/0050/定存＝{dec['M3_ws']}/{dec['M3_we']}/{dec['M3_cash']} 切換 {dec['M3_switch']}；"
          f"M4＝{dec['M4_ws']}/{dec['M4_we']}/{dec['M4_cash']} 切換 {dec['M4_switch']}；季底 {dec['quarter_end']}；計入前推 {dec['counted']}")
    rc = 0
    old = [r for r in read_tracker(tracker) if r['row_type'] == 'decision' and r['decision_date'] == dec['decision_date']]
    if old:
        same = all(norm(old[0][k]) == norm(row[k]) for k in KEYS)
        if same:
            print('  既有 decision 列一致，不重寫')
        else:
            diff = {k: (old[0][k], row[k]) for k in KEYS if norm(old[0][k]) != norm(row[k])}
            print(f'  ⚠ 與既有 decision 列不一致：{diff}（寫 mismatch 列，不覆寫）')
            if not dry:
                append(tracker, dict(row, row_type='mismatch', note=f'與既有 decision 列不一致：{json.dumps(diff, ensure_ascii=False)}'))
            rc = 3
    elif not dry:
        append(tracker, row)
        print(f'  已寫 decision 列 → {tracker}')
    ex = execution(s, ohlc, dec['decision_date'])
    if ex is None:
        print('  執行日資料尚未到（下個月第一個交易日開盤後再跑一次即可補記執行價）')
        return rc
    print(f"  執行日 {ex['exec_date']}：0050 官方開盤 {ex['e50_open_raw']}、含息開盤指數 {ex['e50_tr_open']} {ex['note']}")
    olde = [r for r in read_tracker(tracker) if r['row_type'] == 'execution' and r['decision_date'] == dec['decision_date']]
    have_px = [r for r in olde if r['e50_open_raw'] not in ('', None)]
    if (have_px or (olde and ex['e50_open_raw'] == '')):
        print('  既有 execution 列，不重寫')
    elif not dry:
        append(tracker, dict(base, row_type='execution', decision_date=dec['decision_date'], regime=dec['regime'], counted=dec['counted'],
                             **{k: dec[k] for k in ('M3_ws', 'M3_we', 'M3_cash', 'M4_ws', 'M4_we', 'M4_cash', 'quarter_end')}, **ex))
        print('  已寫 execution 列')
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--month', required=True)
    ap.add_argument('--e50', default=str(M.L.SL.E50_SPLICED))
    ap.add_argument('--ohlc', default=str(M.L.SL.CACHE / 'e50_ohlc.csv'))
    ap.add_argument('--tracker', default=str(HERE / 'forward' / 'forward_tracker.csv'))
    ap.add_argument('--assume-last', action='store_true')
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    assert a.tracker.endswith('.csv')
    sys.exit(run(a.month, a.e50, a.ohlc, a.tracker, a.assume_last, a.dry))


if __name__ == '__main__':
    main()
