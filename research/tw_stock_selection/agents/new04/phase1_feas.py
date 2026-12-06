#!/usr/bin/env python3
"""NEW-04 第一階段（二）：可交易事件逐年計數、停止交易期與減資參考價資料齊全度。不算任何持有報酬。
讀 events_cash.csv（phase1_events.py 產出）→ phase1_feas.json、phase1_year_table.csv。
參考價來源（只用來修正恢復買賣日的價格不連續）：
  (a) 官方：raw/twse_reduce（上市 2015-08-24 起）＋ build_info.json tail_only_dropped（2015-01-23 3040 一筆）；
  (b) 重建：恢復日前最後一份與恢復日（含）後第一份外資持股月快照的發行股數 → 減資比例 r＝1−S後÷S前；
      現金退還每一舊股退 10×r 元（面額 10 元；面額變更 2019 起才有，2019 前全部 10 元），參考價＝(停止前收盤 − 10r)÷(1 − r)。
  重建檢查只輸出「通過／不通過」個數（恢復日收盤÷參考價是否落在漲跌幅＋0.5% 內），不輸出任何報酬值。"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
TRAIN_END = pd.Timestamp('2019-03-31')


def main():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array(z['COLS']).astype(str); ci = {c: j for j, c in enumerate(COLS)}
    C, AMT, MK = z['C'], z['AMT'], z['MK']
    has = np.isfinite(C) & (C > 0)
    A0 = np.where(has & np.isfinite(AMT), AMT, 0.0)
    amt60 = pd.DataFrame(A0).rolling(60, min_periods=60).mean().to_numpy()
    fs = sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))
    S = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs])
    S = S[S['market'] == 'twse']; S['date'] = pd.to_datetime(S['date'])
    E = pd.read_csv(HERE / 'events_cash.csv', dtype={'stock_id': str})
    rows = []
    for _, r in E.iterrows():
        code = r['stock_id']
        if code not in ci:
            continue
        j = ci[code]
        e = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(r['date'])), 'right'))
        if e >= len(IDX):
            continue
        ent = IDX[e]
        if not (pd.Timestamp('2008-01-02') <= ent <= pd.Timestamp('2026-10-22')) or MK[e - 1, j] != 1:
            continue
        o = dict(code=code, date=r['date'], entry=str(ent.date()), year=ent.year, seg='train' if ent <= TRAIN_END else 'valid',
                 amt60=float(amt60[e - 1, j]) if np.isfinite(amt60[e - 1, j]) else 0.0, gap=isinstance(r['gap_end'], str),
                 gap_len=int(r['gap_len']), src='none', rec_ok=None)
        if o['gap']:
            ge = pd.Timestamp(r['gap_end']); gs = pd.Timestamp(r['gap_start'])
            o['days_to_halt'] = int(np.searchsorted(IDX.values, np.datetime64(gs)) - e)
            if isinstance(r['twse_res_date'], str) and r['twse_res_date'] == r['gap_end']:
                o['src'] = 'official'
            elif code == '3040' and r['gap_end'] == '2015-01-23':
                o['src'] = 'official_tail'
            else:
                s = S[S['stock_id'] == code].sort_values('date')
                b = s[s['date'] < gs]; a = s[s['date'] >= ge]
                if len(b) and len(a):
                    rr = 1 - a['issued_shares'].iloc[0] / b['issued_shares'].iloc[-1]
                    t = IDX.get_loc(ge); t0 = IDX.get_loc(gs)
                    prev = C[t0 - 1, j]; ref = (prev - 10 * rr) / (1 - rr) if rr < 1 else np.nan
                    lim = 0.07 if ge < pd.Timestamp('2015-06-01') else 0.10
                    ok = bool(rr >= 0.01 and np.isfinite(ref) and ref > 0 and abs(C[t, j] / ref - 1) <= lim + 0.005)
                    o['src'] = 'rebuilt'; o['rec_ok'] = ok; o['r'] = float(rr)
                else:
                    o['src'] = 'rebuilt_noshares'
        rows.append(o)
    X = pd.DataFrame(rows)
    X.to_csv(HERE / 'phase1_tradable_events.csv', index=False)
    X['liq5'] = X['amt60'] >= 5e6; X['liq30'] = X['amt60'] >= 3e7
    Y = X[X['liq5']]
    tab = Y.groupby('year').agg(events=('code', 'size'), halt_found=('gap', 'sum'),
                                ref_official=('src', lambda s: int(s.isin(['official', 'official_tail']).sum())),
                                ref_rebuilt_ok=('rec_ok', lambda s: int((s == True).sum())),
                                ref_rebuilt_fail=('rec_ok', lambda s: int((s == False).sum())),
                                no_halt_in_window=('gap', lambda s: int((~s).sum())))
    tab.to_csv(HERE / 'phase1_year_table.csv')
    out = dict(listed_all=X.groupby('seg').size().to_dict(), listed_liq5=Y.groupby('seg').size().to_dict(),
               listed_liq30=X[X['liq30']].groupby('seg').size().to_dict(),
               halt_len=Y.loc[Y['gap'], 'gap_len'].describe().to_dict(),
               days_board_to_halt=Y.loc[Y['gap'], 'days_to_halt'].describe().to_dict(),
               share_halt_within_20=float((Y.loc[Y['gap'], 'days_to_halt'] < 20).mean()),
               share_halt_within_60=float((Y.loc[Y['gap'], 'days_to_halt'] < 60).mean()),
               share_halt_within_120=float((Y.loc[Y['gap'], 'days_to_halt'] < 120).mean()),
               src=Y['src'].value_counts().to_dict(), rebuilt_ok=Y['rec_ok'].value_counts(dropna=False).astype(int).to_dict() if len(Y) else {},
               month_of_announcement=pd.to_datetime(Y['date']).dt.month.value_counts().sort_index().to_dict())
    out = json.loads(json.dumps(out, default=lambda v: int(v) if isinstance(v, (np.integer,)) else str(v)))
    (HERE / 'phase1_feas.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False)); print(tab.to_string())


if __name__ == '__main__':
    main()
