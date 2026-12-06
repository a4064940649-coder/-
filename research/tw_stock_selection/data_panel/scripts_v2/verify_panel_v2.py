#!/usr/bin/env python3
"""DATA-07 驗證：data_panel/panel_v2 對原檔 data_panel/panel、tsd 上市日 K、s75/cache_cont panel_cs、官方參考價、市場層級日曆。

執行：python3 -I -B data_panel/scripts_v2/verify_panel_v2.py
輸出：agents/data_monitor/data07/verify_results.json、verify_*.csv（只讀資料，不改任何既有檔）。
"""
import json, glob, sys
from pathlib import Path
import numpy as np, pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / 'data_panel' / 'panel'
V2 = ROOT / 'data_panel' / 'panel_v2'
AUD = ROOT / 'agents' / 'data_monitor' / 'data07'
RAW = ROOT / 'raw'
PCS = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
NAMES = ['close_raw', 'open', 'high', 'value', 'adj', 'ret', 'flag', 'src']
GAP_LO, GAP_HI = pd.Timestamp('2024-01-02'), pd.Timestamp('2024-02-05')
FAKE = pd.Timestamp('2018-01-13')
sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I 下手動加入本資料夾（僅本資料夾自己的程式）
from build_panel_v2 import market_calendar, load_tsd, load_events  # noqa: E402

res = {}


def eq_mask(a, b):
    a = a.to_numpy(); b = b.to_numpy()
    return (a == b) | (np.isnan(a) & np.isnan(b))


def main():
    A = {n: pd.read_parquet(V1 / f'{n}.parquet') for n in NAMES}
    B = {n: pd.read_parquet(V2 / f'{n}.parquet') for n in NAMES}
    gap = B['close_raw'].index[(B['close_raw'].index >= GAP_LO) & (B['close_raw'].index <= GAP_HI)]

    # ---- 0. 結構 ----
    st = {}
    for n in NAMES:
        fa, fb = pq.ParquetFile(V1 / f'{n}.parquet'), pq.ParquetFile(V2 / f'{n}.parquet')
        st[n] = {'columns_same_order': bool(list(A[n].columns) == list(B[n].columns)), 'dtypes_all_float64': bool((B[n].dtypes == 'float64').all()),
                 'index_dtype': str(B[n].index.dtype), 'index_dtype_v1': str(A[n].index.dtype),
                 'arrow_schema_types_equal': bool([f.type for f in fa.schema_arrow] == [f.type for f in fb.schema_arrow]),
                 'rows_v1': int(A[n].shape[0]), 'rows_v2': int(B[n].shape[0])}
    res['structure'] = st

    # ---- 1. 逐格比對（除 25 天與假列） ----
    common = A['close_raw'].index.drop(FAKE)
    assert common.isin(B['close_raw'].index).all()
    cmp, diff_rows = {}, []
    for n in NAMES:
        a, b = A[n].loc[common], B[n].loc[common]
        m = eq_mask(a, b)
        nd = int((~m).sum())
        cmp[n] = {'cells_compared': int(m.size), 'cells_identical': int(m.sum()), 'cells_different': nd}
        if n != 'adj' and nd:
            r, c = np.where(~m)
            for i, j in zip(r, c):
                diff_rows.append([str(common[i].date()), a.columns[j], n, a.iat[i, j], b.iat[i, j]])
    dr = pd.DataFrame(diff_rows, columns=['date', 'code', 'field', 'v1', 'v2'])
    dr.to_csv(AUD / 'verify_nonadj_diffs.csv', index=False)
    cmp['nonadj_diff_dates'] = {k: int(v) for k, v in dr.groupby('date').size().items()}
    cmp['nonadj_diff_fields'] = {k: int(v) for k, v in dr.groupby('field').size().items()}
    # 預期會變的格子：每檔缺口後第一個觀測、假列後一個觀測
    exp = set()
    C2 = B['close_raw']
    for c in C2.columns:
        s = C2[c].dropna()
        aft = s.index[s.index > GAP_HI]
        if len(aft) and (s.index <= GAP_HI).any():     # 缺口後第一個觀測（前收可能改變）
            exp.add((str(aft[0].date()), c))
        s1 = A['close_raw'][c].dropna()
        if FAKE in s1.index:
            k = s1.index.get_loc(FAKE)
            if k + 1 < len(s1):
                exp.add((str(s1.index[k + 1].date()), c))
    unexpected = dr[[(d, c) not in exp for d, c in zip(dr['date'], dr['code'])]]
    cmp['nonadj_diffs_outside_expected_cells'] = int(len(unexpected))
    cmp['close_open_high_value_src_diffs'] = int(dr['field'].isin(['close_raw', 'open', 'high', 'value', 'src']).sum())
    # adj：變動點之後每檔 v2/v1 為常數（只因前段報酬更正而整段等比例平移）
    ratio = (B['adj'].loc[common] / A['adj'].loc[common])
    pre = common < FAKE
    adj_pre_ident = int(eq_mask(A['adj'].loc[common[pre]], B['adj'].loc[common[pre]]).sum())
    seg = {}
    for lo, hi, nm in [(FAKE, GAP_LO, '2018-01-15～2023-12-29'), (GAP_HI, pd.Timestamp('2100-01-01'), '2024-02-15～')]:
        rr = ratio.loc[(ratio.index > lo) & (ratio.index < hi)]
        # 去掉每檔在該段內 ret 有更正的那一格（之後才是常數）
        disp = []
        for c in rr.columns:
            x = rr[c].dropna()
            ch = dr[(dr['code'] == c) & (dr['field'] == 'ret')]['date']
            if len(ch):
                last = pd.Timestamp(max(ch))
                x = x[x.index >= last]
            if len(x) > 1:
                disp.append([c, float(x.min()), float(x.max()), float(x.max() / x.min() - 1)])
        d = pd.DataFrame(disp, columns=['code', 'ratio_min', 'ratio_max', 'rel_spread'])
        d['changed'] = (d['ratio_min'] - 1).abs().gt(1e-12) | (d['ratio_max'] - 1).abs().gt(1e-12)
        seg[nm] = {'codes': int(len(d)), 'codes_ratio_not_1_beyond_1e-12': int(d['changed'].sum()), 'max_rel_spread_within_code': float(d['rel_spread'].max()),
                   'codes_ratio_off_by_more_than_1e-9': int(((d['ratio_min'] - 1).abs().gt(1e-9) | (d['ratio_max'] - 1).abs().gt(1e-9)).sum())}
        d.to_csv(AUD / f"verify_adj_ratio_{'2018' if lo == FAKE else '2024'}.csv", index=False)
    ra = (B['adj'].loc[common] / A['adj'].loc[common] - 1).abs()
    big = ra > 1e-12
    cmp['adj_material_codes'] = sorted(big.columns[big.any()].tolist())
    cmp['adj'] = {'cells_before_2018-01-13_identical': adj_pre_ident, 'cells_before_2018-01-13': int(pre.sum() * A['adj'].shape[1]),'segments': seg}
    res['v1_vs_v2'] = cmp

    # ---- 2. 25 天對 tsd、panel_cs ----
    tsd = load_tsd(pd.Timestamp('2024-01-01'), pd.Timestamp('2024-02-29'))
    tw = tsd[(tsd['market'] == 'twse') & tsd['date'].isin(gap)].set_index(['date', 'code'])
    out = {}
    for n, col in [('close_raw', 'close'), ('open', 'open'), ('high', 'high'), ('value', 'amount')]:
        s = B[n].loc[gap].stack().dropna().rename('v2')
        s.index.names = ['date', 'code']
        j = s.to_frame().join(tw[col].astype(float).rename('tsd'), how='left')
        dd = (j['v2'] - j['tsd']).abs()
        out[n] = {'cells': int(len(j)), 'missing_in_tsd': int(j['tsd'].isna().sum()), 'exact': int((dd == 0).sum()), 'max_abs_diff': float(dd.max())}
    # tsd 有成交但 v2 沒填的上市四碼股
    trd = tw[tw['close'].notna() & (tw['volume'] > 0)].reset_index()
    trd = trd[trd['code'].isin(B['close_raw'].columns)]
    filled = B['close_raw'].loc[gap].stack().dropna()
    filled.index.names = ['date', 'code']
    miss = trd[[ (d, c) not in filled.index for d, c in zip(trd['date'], trd['code'])]]
    out['tsd_traded_panel_codes_not_filled'] = {'cells': int(len(miss)), 'codes': sorted(miss['code'].unique().tolist())}
    pcs = {}
    if PCS.exists():
        z = np.load(PCS, allow_pickle=False)
        idx = pd.DatetimeIndex(z['IDX']); cols = [str(c) for c in z['COLS']]
        rows = idx.get_indexer(gap)
        pcs['gap_dates_in_panel_cs'] = int((rows >= 0).sum())
        for n, key in [('close_raw', 'C'), ('open', 'O'), ('high', 'H'), ('value', 'AMT')]:
            P = pd.DataFrame(z[key][rows], index=gap, columns=cols)
            cc = [c for c in B[n].columns if c in P.columns]
            v = B[n].loc[gap, cc].stack(); p = P[cc].stack()
            j = pd.concat([v.rename('v2'), p.rename('pcs')], axis=1)
            both = j.dropna()
            dd = (both['v2'] - both['pcs']).abs()
            pcs[n] = {'cells_both': int(len(both)), 'exact': int((dd == 0).sum()), 'max_abs_diff': float(dd.max()) if len(dd) else None,
                      'within_1e-6_rel': int(((dd / both['pcs'].abs().replace(0, np.nan)).fillna(0) <= 1e-6).sum()),
                      'v2_only': int((j['v2'].notna() & j['pcs'].isna()).sum()), 'pcs_only': int((j['v2'].isna() & j['pcs'].notna()).sum())}
        # 日報酬：非事件格 v2 ret 對 panel_cs 收盤比
        Pc = pd.DataFrame(z['C'], index=idx, columns=cols)
        pcs['note'] = 'panel_cs 為 cache_cont 建置當日快照；欄為 s75 股池（1222 檔）'
    else:
        pcs['note'] = 'panel_cs 不存在（暫存區已清），略過'
    res['gap_vs_tsd'] = out
    res['gap_vs_panel_cs'] = pcs

    # ---- 3. 事件股逐檔核對報酬（官方參考價） ----
    ev = load_events()
    rows = []
    for c, g in ev.items():
        g = g[(g['date'] >= GAP_LO) & (g['date'] <= pd.Timestamp('2024-02-15'))]
        if c not in B['close_raw'].columns:
            continue
        for _, e in g.iterrows():
            s = B['close_raw'][c].dropna()
            if e['date'] not in s.index:
                rows.append([c, str(e['date'].date()), e['kind'], e['prev_close'], e['ref_price'], None, None, None, None, None, '事件日無成交'])
                continue
            k = s.index.get_loc(e['date']); p = s.index[k - 1]
            r_off = s.iloc[k] / e['ref_price'] - 1
            r2 = B['ret'].at[e['date'], c]; f2 = B['flag'].at[e['date'], c]
            rows.append([c, str(e['date'].date()), e['kind'], e['prev_close'], e['ref_price'], str(p.date()), s.iloc[k - 1], s.iloc[k], r2, f2,
                         f'v2-官方={r2 - r_off:.2e}；前收對官方前收差={s.iloc[k - 1] - e["prev_close"]:.4f}'])
    evd = pd.DataFrame(rows, columns=['code', 'date', 'kind', 'off_prev_close', 'off_ref', 'prev_obs', 'prev_close_panel', 'close', 'ret_v2', 'flag_v2', 'check'])
    evd['ret_official'] = evd['close'] / evd['off_ref'] - 1
    evd['abs_diff'] = (evd['ret_v2'] - evd['ret_official']).abs()
    evd.to_csv(AUD / 'verify_event_returns.csv', index=False)
    res['event_returns'] = {'events': int(len(evd)), 'max_abs_diff_vs_close_over_official_ref': float(evd['abs_diff'].max()),
                            'rows': evd[['code', 'date', 'kind', 'off_ref', 'close', 'ret_v2', 'ret_official', 'flag_v2']].round(6).to_dict('records')}
    # 2024-02-15
    r15a, r15b = A['ret'].loc['2024-02-15'], B['ret'].loc['2024-02-15']
    f15 = B['flag'].loc['2024-02-15']
    t15 = tsd[(tsd['market'] == 'twse') & (tsd['date'] == pd.Timestamp('2024-02-15'))].set_index('code')['close']
    t05 = tsd[(tsd['market'] == 'twse') & (tsd['date'] == pd.Timestamp('2024-02-05'))].set_index('code')['close']
    off = (t15 / t05 - 1).reindex(r15b.index)
    ok = r15b.notna() & off.notna() & (f15 == 0)
    res['ret_2024_02_15'] = {'v1_max_abs': float(r15a.abs().max()), 'v2_max_abs': float(r15b.abs().max()), 'v2_n': int(r15b.notna().sum()),
                             'v2_flag_counts': {str(int(k)): int(v) for k, v in f15.value_counts().items()},
                             'v1_flag_counts': {str(int(k)): int(v) for k, v in A['flag'].loc['2024-02-15'].value_counts().items()},
                             'flag0_vs_official_tsd_close_ratio_median_abs_diff': float((r15b[ok] - off[ok]).abs().median()),
                             'flag0_vs_official_share_within_0.5pct': float(((r15b[ok] - off[ok]).abs() <= 0.005).mean()),
                             'flag0_vs_official_max_abs_diff': float((r15b[ok] - off[ok]).abs().max()),
                             'note': '2024-02-15 收盤為原檔 src 3（Yahoo 13:20 近似收盤，非官方），前收為 2024-02-05 官方收盤，與官方報酬差為來源 3 的近似誤差'}
    # 25 天內新列報酬檢查：flag 分布、|ret| 上限
    rg, fg = B['ret'].loc[gap], B['flag'].loc[gap]
    res['gap_returns'] = {'flag_counts': {str(int(k)): int(v) for k, v in fg.stack().value_counts().items()}, 'max_abs_ret': float(rg.abs().max().max()),
                          'n_ret': int(rg.notna().sum().sum()), 'n_nan_ret_with_close': int((rg.isna() & B['close_raw'].loc[gap].notna()).sum().sum())}
    # 非事件新列：ret ＝ 收盤／前收－1（逐格重算）
    bad = 0; tot = 0
    for c in B['close_raw'].columns:
        s = B['close_raw'][c].dropna()
        for d in s.index[(s.index >= GAP_LO) & (s.index <= GAP_HI)]:
            k = s.index.get_loc(d)
            if k == 0 or B['flag'].at[d, c] != 0:
                continue
            tot += 1
            if B['ret'].at[d, c] != s.iloc[k] / s.iloc[k - 1] - 1:
                bad += 1
    res['gap_returns']['flag0_cells_equal_close_over_prev'] = {'cells': tot, 'mismatch': bad}

    # ---- 4. 日曆 ----
    cal = market_calendar()
    idx = B['close_raw'].index
    calr = cal[(cal >= idx[0]) & (cal <= idx[-1])]
    mm = pd.read_parquet(sorted(glob.glob(str(RAW / 'tsd_extra/marginmkt_twse_market_early/*/*.parquet')))[0]) if glob.glob(str(RAW / 'tsd_extra/marginmkt_twse_market_early/*/*.parquet')) else None
    res['calendar'] = {'v2_first': str(idx[0].date()), 'v2_last': str(idx[-1].date()), 'v2_rows': int(len(idx)), 'market_calendar_days_in_range': int(len(calr)),
                       'missing_vs_market_calendar': [str(d.date()) for d in calr.difference(idx)], 'extra_non_trading_rows': [str(d.date()) for d in idx.difference(calr)],
                       'duplicates': int(idx.duplicated().sum()), 'monotonic_increasing': bool(idx.is_monotonic_increasing),
                       'weekend_rows': [str(d.date()) for d in idx[idx.dayofweek >= 5]],
                       'all_rows_have_some_close': bool(B['close_raw'].notna().any(axis=1).all()),
                       'calendar_source': '2004～2006 加權指數日期；2007-01～2015-01-02 asoul 上市日 K；2015-01-05 起 tsd 上市日 K 全市場（不用 0050）'}
    # 2004～2006 第二來源：融資融券全市場 early
    mfiles = sorted(glob.glob(str(RAW / 'tsd_extra/marginmkt_twse_market_early/**/*.parquet'), recursive=True))
    if mfiles:
        md = set()
        for f in mfiles:
            x = pd.read_parquet(f)
            dc = 'date' if 'date' in x.columns else x.columns[0]
            md |= set(pd.to_datetime(x[dc]).dt.normalize())
        md = pd.DatetimeIndex(sorted(md))
        w = idx[(idx >= md.min()) & (idx < pd.Timestamp('2007-01-01'))]
        res['calendar']['2004_2006_vs_marginmkt_early'] = {'range': [str(md.min().date()), '2006-12-29'], 'panel_not_in_marginmkt': [str(d.date()) for d in w.difference(md)],
                                                          'marginmkt_not_in_panel': [str(d.date()) for d in md[(md >= w.min()) & (md < pd.Timestamp('2007-01-01'))].difference(idx)]}

    (AUD / 'verify_results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: v for k, v in res.items() if k != 'event_returns'}, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(res['event_returns']['rows'], ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
