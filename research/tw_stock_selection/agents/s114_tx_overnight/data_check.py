#!/usr/bin/env python3
"""S114 資料檢查 → data_check.json。只用本機既有資料。"""
import json
from pathlib import Path
import numpy as np, pandas as pd
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import s114lib as L

HERE = Path(__file__).resolve().parent


def main():
    m = L.load()
    out = {'files': {str(p): L.sha(p) for p in [L.TXDIR / 'input/prices.csv', L.TXDIR / 'input/all_contracts.csv', L.TAIEX, L.SURGE]}}
    out['session_note'] = '期貨資料取自期交所每日行情「交易時段＝一般」（日盤 08:45–13:45）；2016 年原始檔沒有交易時段欄（當年尚無夜盤）。'
    off = pd.read_csv(L.TXDIR / 'source_audits/official_TX_day_original_rows.csv', encoding='utf-8-sig', low_memory=False, dtype=str)
    out['official_session_values'] = {str(k): int(v) for k, v in off['交易時段'].fillna('NA').value_counts().items()}
    out['rows'] = int(len(m)); out['start'] = str(m.index.min().date()); out['end'] = str(m.index.max().date())
    out['nights_ok'] = int(m['ok'].sum()); out['nights_bad'] = m.index[~m['ok']].strftime('%Y-%m-%d').tolist()
    out['rolls'] = int(m['roll'].sum())
    out['train_nights'] = int(m.loc[L.TRAIN[0]:L.TRAIN[1], 'ok'].sum()); out['valid_nights'] = int(m.loc[L.VALID[0]:L.VALID[1], 'ok'].sum())
    out['gap_calendar_days'] = {str(k): int(v) for k, v in m['gap_days'].value_counts().sort_index().items()}
    on = m['on'][m['ok']]
    out['overnight_extremes'] = {d.strftime('%Y-%m-%d'): round(float(v), 4) for d, v in pd.concat([on.nsmallest(5), on.nlargest(5)]).items()}
    out['taiex_above20_missing'] = int(m['taiex_above20_prev'].isna().sum())
    # 兩個加權指數來源核對
    tw = pd.read_csv(L.TAIEX, parse_dates=['date']).set_index('date')['close']
    tw2 = pd.read_csv(L.TXDIR / 'input/taiex.csv', parse_dates=['date']).set_index('date')['close']
    j = pd.concat([tw, tw2], axis=1, keys=['finlab', 'twse']).dropna()
    rel = (j['finlab'] / j['twse'] - 1).abs()
    out['taiex_crosscheck'] = {'overlap_days': int(len(j)), 'max_abs_rel_diff': float(rel.max()), 'days_diff_gt_1e-4': int((rel > 1e-4).sum())}
    # 收盤成交價與「最後一分鐘」的差距：日盤收盤價 vs 結算價（收盤前一分鐘成交量加權均價）、收盤最後最佳買賣價
    off = off[off['交易時段'].fillna('一般') == '一般'].copy()
    off['odate'] = pd.to_datetime(off['交易日期'].str.strip(), format='%Y/%m/%d')
    off['contract'] = 'TX' + off['到期月份(週別)'].str.strip()
    for c in ['收盤價', '結算價', '最後最佳買價', '最後最佳賣價', '開盤價', '成交量']:
        off[c] = pd.to_numeric(off[c].str.strip().replace({'-': np.nan}), errors='coerce')
    near = m[['contract']].reset_index()
    # 我們在 t−1 收盤買的契約＝t 日近月；所以用（t−1 日, t 日近月契約）配對
    near['entry_date'] = m['mkt_prev_date'].values
    x = near.merge(off, left_on=['entry_date', 'contract'], right_on=['odate', 'contract'], how='inner')
    x['spread'] = x['最後最佳賣價'] - x['最後最佳買價']
    x['close_minus_settle'] = x['收盤價'] - x['結算價']
    x['ask_minus_close'] = x['最後最佳賣價'] - x['收盤價']
    q = lambda s: {k: round(float(v), 2) for k, v in s.describe(percentiles=[.5, .9, .99]).items()}
    out['close_execution'] = {
        'matched_entry_rows': int(len(x)),
        'last_best_spread_pts': q(x['spread'].dropna()),
        'ask_minus_close_pts(買在收盤時最後最佳賣價比收盤價貴多少)': q(x['ask_minus_close'].dropna()),
        'abs_close_minus_settle_pts(收盤價與收盤前一分鐘均價差)': q(x['close_minus_settle'].abs().dropna()),
        'entry_volume': q(x['成交量'].dropna()),
        'by_period_median_abs_close_minus_settle': {str(k): float(v) for k, v in x.groupby(x['odate'].dt.year)['close_minus_settle'].apply(lambda s: s.abs().median()).items()},
        'by_period_mean_spread': {str(k): round(float(v), 2) for k, v in x.groupby(x['odate'].dt.year)['spread'].mean().items()},
    }
    # O4 用收盤價判斷「當天下跌」：若改用結算價（收盤前一分鐘已知）判斷，訊號會翻轉幾次
    xi = x.set_index('odate')
    po = m['prev_open']; pc_settle = xi['結算價'].reindex(m['mkt_prev_date'].values).values
    s_close = (m['prev_day_ret'] < 0); s_settle = pd.Series(pc_settle, index=m.index) < po
    valid = pd.Series(pc_settle, index=m.index).notna() & po.notna()
    out['O4_signal_flip_close_vs_settle'] = {'n': int(valid.sum()), 'flips': int((s_close != s_settle)[valid].sum())}
    # 夜盤上線前後（期交所 2017-05-15 開辦夜盤，屬外部常識，本機資料無法驗證）
    pre = on.loc[:'2017-05-12']; post = on.loc['2017-05-15':]
    out['overnight_pre_post_night_session'] = {'pre_n': int(len(pre)), 'pre_mean_bps': round(float(pre.mean() * 1e4), 2), 'pre_t': round(L.tstat(pre), 2),
                                               'post_n': int(len(post)), 'post_mean_bps': round(float(post.mean() * 1e4), 2), 'post_t': round(L.tstat(post), 2),
                                               'note': '夜盤開辦日 2017-05-15 是外部常識，非本機資料；前段樣本只有約 7 個月'}
    sr = L.surge_returns()
    out['surge_nav'] = {'col': L.SURGE_COL, 'start': str(sr.index.min().date()), 'end': str(sr.index.max().date()), 'n': int(len(sr))}
    out['index_level'] = {'first_close': float(m['prev_close'].iloc[0]), 'last_close': float(m['close'].iloc[-1])}
    (HERE / 'data_check.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
