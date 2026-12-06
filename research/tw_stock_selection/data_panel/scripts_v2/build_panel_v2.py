#!/usr/bin/env python3
"""DATA-07：另存修正版舊 E3 上市面板 data_panel/panel_v2（原檔 data_panel/panel 不動）。

產品擁有者 2026-12-06 決定「另存修正版，原檔保留」。執行：python3 -I -B data_panel/scripts_v2/build_panel_v2.py
只讀本機資料、不上網；只寫 data_panel/panel_v2/ 與 agents/data_monitor/data07/。

做的事（其餘格子一律原樣複製原檔）：
 1. 刪非交易日列：以市場層級日曆（2004～2006 加權指數日期；2007-01～2015-01-02 asoul 上市日 K 全市場日期；
    2015-01-05 起 tsd 上市日 K 全市場有收盤的日期）檢查，原檔只有 2018-01-13（週六，G02）一列不在日曆 → 刪除。
    假列後一個觀測日的報酬改以假列前一觀測日為前收重算（官方漲跌價差核對一致者 flag 0）。
 2. 補 2024-01-02～2024-02-05 共 25 個交易日（G01）：來源 raw/tsd_extra/daily（market=twse，證交所官方日 K）。
    收盤＝close、開盤＝open、最高＝high、成交值＝amount（元，與原檔 src 2 k66 同為官方成交金額，2023-12-28／29 逐格相同已核）。
    src＝5（新代碼：tsd 官方日 K，本機補）。股池：原檔欄位不增不減；只補「缺口兩側有原面板資料」的股票
    （2023-12 或 2024-02-15～03-31 原檔有觀測），當天 volume>0 且有收盤才填（無成交日留空，同原檔）。
 3. 報酬（ret）與 flag，口徑沿用 build_twse_panel.py 的 compute_returns：
    - 新列（官方來源）：參考價＝收盤－漲跌價差，與前收一致 → R＝收盤／前收－1（flag 0）；
      除權息日（TWT49U 有事件）→ R＝收盤／前收×F－1，F＝前收盤／官方參考價（flag 2）；
      減資恢復買賣（twse_reduce）→ 同式，F 用官方恢復買賣參考價（flag 3）；
      其餘漲跌價差非 0 且與前收矛盾 → R＝收盤／參考價－1（flag 3）。
      tsd 在個股前一交易日無成交後一律記漲跌價差 0（上游慣例；官方 STOCK_DAY 為對最後收盤的漲跌），
      無事件時以最後收盤為參考價：R＝收盤／前收－1（flag 0），逐筆列在 build_log.json 的 odd_cases。
      上市前 5 個觀測日只剔除 −70%／+150% 以外；其餘超過「漲跌幅^間隔天數＋1%」→ 缺值（flag 5）。
    - 缺口後第一個原檔觀測（多為 2024-02-15，src 3）：前收改為缺口內最後觀測，R＝收盤／前收×F－1（非官方來源口徑，
      開盤偏離＞漲跌幅＋1.5% 且無除權息 → 收盤／開盤－1，flag 3；誤差界 3%）。
    - 若兩觀測間 tsd 仍有該股成交但面板無列（個股層級資料洞，如 2024-02-15～03-15 Yahoo 缺的股票），
      維持原檔口徑：flag 4，跨洞報酬含 F，只剔除 −70%／+150% 以外。
 4. adj＝(1＋ret.fillna(0)).cumprod().where(收盤非空)，與原檔同式全欄重算。
 5. meta.json 依原式重算並加 "v2" 說明；delisted_unknown.json 原樣複製。寫 panel_v2.sha256。
"""
import json, glob, shutil, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]            # research/tw_stock_selection
V1 = ROOT / 'data_panel' / 'panel'
V2 = ROOT / 'data_panel' / 'panel_v2'
AUD = ROOT / 'agents' / 'data_monitor' / 'data07'
RAW = ROOT / 'raw'
NAMES = ['close_raw', 'open', 'high', 'value', 'adj', 'ret', 'flag', 'src']
GAP_LO, GAP_HI = pd.Timestamp('2024-01-02'), pd.Timestamp('2024-02-05')
SRC_TSD = 5.0
LIM = 0.10                                            # 2015-06 起漲跌幅 10%


def is4(c):
    return isinstance(c, str) and len(c) == 4 and c.isdigit() and c[0] != '0'


def market_calendar():
    """市場層級交易日曆（不用 0050）。"""
    tsd = set()
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        x = pd.read_parquet(f, columns=['date', 'market', 'close'])
        x = x[(x['market'] == 'twse') & x['close'].notna()]
        tsd |= set(pd.to_datetime(x['date'].unique()))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])
    asd = set(pd.to_datetime(a['date'].unique()))
    tx = pd.read_csv(ROOT / 'agents/integrate_o6/data/taiex_twii.csv', usecols=['date'])
    txd = set(pd.to_datetime(tx['date']))
    cal = ({d for d in txd if pd.Timestamp('2004-01-01') <= d < pd.Timestamp('2007-01-01')}
           | {d for d in asd if d < pd.Timestamp('2015-01-05')} | tsd)
    return pd.DatetimeIndex(sorted(cal)).astype('datetime64[us]')


def load_tsd(lo, hi):
    parts = []
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        ym = Path(f).stem
        if not (lo.strftime('%Y-%m') <= ym <= hi.strftime('%Y-%m')):
            continue
        x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'close', 'volume', 'amount', 'change'])
        parts.append(x)
    d = pd.concat(parts, ignore_index=True)
    d['date'] = pd.to_datetime(d['date']).astype('datetime64[us]')
    return d[(d['date'] >= lo) & (d['date'] <= hi)]


def load_events():
    ex = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))])
    ex['date'] = pd.to_datetime(ex['date'])
    ex = ex[ex['code'].map(is4) & (ex['ref_price'] > 0) & (ex['prev_close'] > 0)].copy()
    ex['f'] = ex['prev_close'] / ex['ref_price']
    ex = ex[(ex['f'] >= 1.0) & (ex['f'] < 3.0)]                 # 與原檔 exdiv_5y 篩選同
    ex['kind'] = 'exright'
    rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    rd['date'] = pd.to_datetime(rd['date'])
    rd = rd[rd['code'].map(is4) & (rd['ref_price'] > 0) & (rd['prev_close'] > 0)].copy()
    rd['f'] = rd['prev_close'] / rd['ref_price']
    rd['kind'] = 'reduce'
    cols = ['date', 'code', 'prev_close', 'ref_price', 'f', 'kind']
    ev = pd.concat([ex[cols], rd[cols]], ignore_index=True)
    return {c: g.sort_values('date') for c, g in ev.groupby('code')}


def main():
    V2.mkdir(parents=True, exist_ok=True); AUD.mkdir(parents=True, exist_ok=True)
    M = {n: pd.read_parquet(V1 / f'{n}.parquet') for n in NAMES}
    cols_v1 = M['close_raw'].columns
    idx_v1 = M['close_raw'].index
    cal = market_calendar()
    log = {'calendar': [str(cal[0].date()), str(cal[-1].date()), int(len(cal))]}
    changes = []                                     # (date, code, field, v1, v2, reason)

    # ---------- 1. 非交易日列 ----------
    in_range = cal[(cal >= idx_v1[0]) & (cal <= idx_v1[-1])]
    drop_dates = idx_v1.difference(in_range)
    log['dropped_non_trading_rows'] = [str(d.date()) for d in drop_dates]
    tsd_fix = load_tsd(min(drop_dates) - pd.Timedelta(days=10), max(drop_dates) + pd.Timedelta(days=10)) if len(drop_dates) else None
    C1 = M['close_raw']
    fake_next = []                                   # (code, prev_date, next_date)
    for d in drop_dates:
        codes = C1.columns[C1.loc[d].notna()]
        log.setdefault('dropped_row_codes', {})[str(d.date())] = list(codes)
        for c in codes:
            s = C1[c].dropna(); i = s.index.get_loc(d)
            if 0 < i < len(s) - 1:
                fake_next.append((c, s.index[i - 1], s.index[i + 1]))
    M = {k: v.drop(index=drop_dates) for k, v in M.items()}

    for c, p, n in fake_next:
        cp, cn = M['close_raw'].at[p, c], M['close_raw'].at[n, c]
        row = tsd_fix[(tsd_fix['code'] == c) & (tsd_fix['date'] == n) & (tsd_fix['market'] == 'twse')]
        chg = float(row['change'].iloc[0]) if len(row) else np.nan
        ref = cn - chg
        if np.isfinite(ref) and abs(ref - cp) <= 0.011 + 1e-4 * cp:
            r_new, f_new = cn / cp - 1, 0.0
        else:
            r_new, f_new = M['ret'].at[n, c], M['flag'].at[n, c]
            log.setdefault('fake_next_not_consistent', []).append([c, str(n.date())])
        for fld, v in [('ret', r_new), ('flag', f_new)]:
            old = M[fld].at[n, c]
            if not (old == v or (pd.isna(old) and pd.isna(v))):
                changes.append((str(n.date()), c, fld, old, v, 'G02 假列後一日改以假列前一觀測為前收'))
            M[fld].at[n, c] = v

    # ---------- 2. 補缺口 25 天 ----------
    gap = cal[(cal >= GAP_LO) & (cal <= GAP_HI)]
    assert len(gap) == 25, len(gap)
    C = M['close_raw']
    near = C.loc['2023-12-01':'2023-12-29'].notna().any() | C.loc['2024-02-15':'2024-03-31'].notna().any()
    eligible = [c for c in cols_v1 if near[c]]
    tsd = load_tsd(pd.Timestamp('2023-11-01'), pd.Timestamp('2025-10-31'))
    traded = tsd[tsd['close'].notna() & (tsd['volume'] > 0)]
    tw_gap = traded[(traded['market'] == 'twse') & traded['date'].isin(gap) & traded['code'].isin(cols_v1)]
    skipped = sorted(set(tw_gap['code']) - set(eligible))
    log['gap_dates'] = [str(d.date()) for d in gap]
    log['gap_codes_eligible'] = len(eligible)
    log['gap_codes_skipped_no_adjacent_panel_data'] = skipped
    tw_gap = tw_gap[tw_gap['code'].isin(eligible)]
    new_idx = M['close_raw'].index.union(pd.DatetimeIndex(gap)).astype('datetime64[us]')
    M = {k: v.reindex(new_idx) for k, v in M.items()}
    for fld, col in [('close_raw', 'close'), ('open', 'open'), ('high', 'high'), ('value', 'amount')]:
        w = tw_gap.pivot(index='date', columns='code', values=col).astype(float)
        M[fld].loc[w.index, w.columns] = w.where(w.notna(), M[fld].loc[w.index, w.columns])
    w = tw_gap.pivot(index='date', columns='code', values='close')
    M['src'].loc[w.index, w.columns] = w.notna().astype(float).replace(0.0, np.nan) * SRC_TSD
    log['gap_cells_filled'] = int(len(tw_gap))
    log['gap_cells_by_date'] = {str(k.date()): int(v) for k, v in tw_gap.groupby('date').size().items()}

    # ---------- 3. 報酬 ----------
    ev = load_events()
    chg_map = tw_gap.set_index(['date', 'code'])['change'].astype(float).to_dict()
    tsd_dates_by_code = {c: set(g['date']) for c, g in traded.groupby('code')}
    calpos = {d: i for i, d in enumerate(cal)}
    C, O, S = M['close_raw'], M['open'], M['src']
    ev_used, odd = [], []
    for c in eligible:
        s = C[c].dropna()
        if not len(s):
            continue
        dates = s.index
        tgt = [d for d in dates if GAP_LO <= d <= GAP_HI]
        after = dates[dates > GAP_HI]
        if len(after):
            tgt.append(after[0])
        sset = set(dates)
        for cur in tgt:
            k = dates.get_loc(cur)
            old_r, old_f = M['ret'].at[cur, c], M['flag'].at[cur, c]
            if k == 0:
                r, fl = np.nan, 0.0
            else:
                p = dates[k - 1]; cp = s.iloc[k - 1]; cc = s.iloc[k]
                e = ev.get(c)
                e = e[(e['date'] > p) & (e['date'] <= cur)] if e is not None else e
                F = float(np.prod(e['f'].to_numpy())) if e is not None and len(e) else 1.0
                has_red = e is not None and (e['kind'] == 'reduce').any()
                has_ex = e is not None and (e['kind'] == 'exright').any()
                hole = any((p < x < cur) and x not in sset for x in tsd_dates_by_code.get(c, ()))
                n = calpos[cur] - calpos[p]
                is_new = GAP_LO <= cur <= GAP_HI
                if e is not None and len(e):
                    for _, rr in e.iterrows():
                        ev_used.append([c, str(rr['date'].date()), rr['kind'], rr['prev_close'], rr['ref_price'], str(p.date()), cp, str(cur.date()), cc, bool(hole)])
                if hole:
                    r = cc / cp * F - 1; fl = 4.0
                    if r < -0.7 or r > 1.5:
                        r, fl = np.nan, 5.0
                else:
                    if is_new:
                        approx = False
                        if has_red:
                            r = cc / cp * F - 1; fl = 3.0
                        elif has_ex:
                            r = cc / cp * F - 1; fl = 2.0
                        else:
                            chg = chg_map.get((cur, c), np.nan); ref = cc - chg
                            if np.isfinite(ref) and abs(ref - cp) <= 0.011 + 1e-4 * cp:
                                r = cc / cp - 1; fl = 0.0
                            elif chg == 0 and n > 1:
                                # tsd 在「前一交易日無成交」後一律記漲跌價差 0（上游欄位慣例）；上市無事件時參考價＝最後收盤
                                r = cc / cp - 1; fl = 0.0; odd.append([c, str(cur.date()), 'tsd 無成交後漲跌價差記 0：以最後收盤為參考價（flag 0）', cp, ref])
                            elif np.isfinite(chg) and chg != 0 and ref > 0:
                                r = cc / ref - 1; fl = 3.0; odd.append([c, str(cur.date()), 'caseC 參考價≠前收', cp, ref])
                            else:
                                r = 0.0; fl = 1.0; odd.append([c, str(cur.date()), '漲跌價差 0 且與前收矛盾、無官方事件', cp, ref])
                    else:
                        ps = S.at[p, c]; sc = S.at[cur, c]
                        approx = (sc == 3) or (sc == 4 and ps == 3)
                        r = cc / cp * F - 1; fl = 0.0
                        if F != 1.0:
                            fl = 3.0 if has_red else 2.0
                        elif k >= 5:
                            oo = O.at[cur, c]
                            if np.isfinite(oo) and oo > 0 and abs(oo / cp - 1) > LIM + (0.015 if approx else 0.005):
                                r = cc / oo - 1; fl = 3.0
                    m_err = 0.03 if approx else 0.01
                    up = (1 + LIM) ** n - 1 + m_err; dn = 1 - (1 - LIM) ** n + m_err
                    if k < 5:
                        bad = r > 1.5 or r < -0.7
                    else:
                        bad = r > up or r < -dn
                    if bad:
                        r, fl = np.nan, 5.0
            M['ret'].at[cur, c] = r; M['flag'].at[cur, c] = fl
            if not (GAP_LO <= cur <= GAP_HI):
                for fld, ov, nv in [('ret', old_r, r), ('flag', old_f, fl)]:
                    if not (ov == nv or (pd.isna(ov) and pd.isna(nv))):
                        changes.append((str(cur.date()), c, fld, ov, nv, '缺口後第一個觀測：前收改為缺口內最後觀測'))
    log['odd_cases'] = odd

    # ---------- 4. adj ----------
    R = M['ret']
    M['adj'] = (1 + R.fillna(0)).cumprod().where(M['close_raw'].notna())

    # ---------- 5. 輸出 ----------
    for k in M:
        M[k] = M[k][cols_v1]
        M[k].index = M[k].index.astype('datetime64[us]')
        M[k].to_parquet(V2 / f'{k}.parquet')
    meta = json.loads((V1 / 'meta.json').read_text(encoding='utf-8'))
    Cc, flag = M['close_raw'], M['flag']
    meta.update({'n_codes': int(Cc.shape[1]), 'dates': [str(Cc.index.min().date()), str(Cc.index.max().date())], 'n_dates': int(Cc.shape[0]),
                 'flag_counts_by_year': {str(int(y)): {str(int(f)): int(n) for f, n in g.stack().value_counts().sort_index().items() if f > 0} for y, g in flag.groupby(flag.index.year)},
                 'stocks_with_price_median_by_year': {str(int(y)): int(v) for y, v in Cc.notna().sum(axis=1).groupby(Cc.index.year).median().items()},
                 'src_share_by_year': {str(int(y)): {str(int(s)): round(float(v), 3) for s, v in g.stack().value_counts(normalize=True).sort_index().items()} for y, g in M['src'].groupby(M['src'].index.year)}})
    meta['v2'] = {'built': '2026-12-06', 'task': 'DATA-07', 'base': 'data_panel/panel（原檔不動）',
                  'filled_dates': log['gap_dates'], 'filled_cells': log['gap_cells_filled'], 'dropped_rows': log['dropped_non_trading_rows'],
                  'src_5': 'raw/tsd_extra/daily（market=twse 官方日 K，本機補）', 'program': 'data_panel/scripts_v2/build_panel_v2.py', 'doc': 'data_panel/panel_v2/BUILD_v2.txt'}
    (V2 / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    shutil.copyfile(V1 / 'delisted_unknown.json', V2 / 'delisted_unknown.json')

    pd.DataFrame(changes, columns=['date', 'code', 'field', 'v1', 'v2', 'reason']).to_csv(AUD / 'v2_changed_cells_outside_gap.csv', index=False)
    pd.DataFrame(ev_used, columns=['code', 'event_date', 'kind', 'off_prev_close', 'off_ref_price', 'prev_obs', 'prev_close_panel', 'cur_obs', 'close', 'hole']).to_csv(AUD / 'v2_events_applied.csv', index=False)
    (AUD / 'build_log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: v for k, v in log.items() if k not in ('dropped_row_codes',)}, ensure_ascii=False, default=str)[:3000])
    print('changed cells outside gap:', len(changes), '| events applied:', len(ev_used), '| odd:', len(odd))


if __name__ == '__main__':
    main()
