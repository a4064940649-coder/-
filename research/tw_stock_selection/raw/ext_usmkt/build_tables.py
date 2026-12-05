#!/usr/bin/env python3
"""把 raw_dl/ 的原始回應整理成統一格式、做兩來源核對、建立台股交易日對齊表。
執行：python3 -I -B build_tables.py
輸出：
  tables/by_source/<序列>__<來源>.csv.gz   date,open,high,low,close,volume（來源沒有的欄留空；不補值、不還原）
  tables/best/<序列>.csv.gz                依 PRIORITY 逐日取第一個有收盤的來源，多一欄 source（方便取用；嚴謹研究請直接用 by_source）
  tables/tw_us_alignment.csv.gz            每個台股交易日 → 開盤前已知的最後一個美股收盤日（含夏令／冬令、兩地假日）
  coverage.json                            起訖、筆數、缺值、兩來源核對、對齊抽查（COVERAGE.txt 的數字來源）
只讀本機檔案，不連網。
"""
import glob, gzip, json, re
from datetime import datetime, timezone, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
DL = HERE / 'raw_dl'
TB = HERE / 'tables'
REPO_RAW = HERE.parent
TAIEX_LOCAL = HERE.parents[1] / 'agents/integrate_o6/data/taiex_twii.csv'
COLS = ['open', 'high', 'low', 'close', 'volume']


def frame(rows):
    d = pd.DataFrame(rows, columns=['date'] + COLS)
    d['date'] = pd.to_datetime(d['date'])
    for c in COLS:
        d[c] = pd.to_numeric(d[c], errors='coerce')
    d = d.dropna(subset=['close'])
    d = d[d['close'] > 0].drop_duplicates('date', keep='last').sort_values('date').reset_index(drop=True)
    return d


def fred(sid):
    d = pd.read_csv(DL / f'fred/{sid}.csv')
    d.columns = ['date', 'close']
    n_blank = int(pd.to_numeric(d['close'], errors='coerce').isna().sum())
    for c in ['open', 'high', 'low', 'volume']:
        d[c] = np.nan
    f = frame(d[['date'] + COLS].values.tolist())
    f.attrs['blank_rows_in_raw'] = n_blank
    return f


def cboe():
    d = pd.read_csv(DL / 'cboe/VIX_History.csv')
    d['date'] = pd.to_datetime(d['DATE'], format='%m/%d/%Y')
    d['volume'] = np.nan
    return frame(d[['date', 'OPEN', 'HIGH', 'LOW', 'CLOSE', 'volume']].values.tolist())


def treasury(col):
    parts = []
    for f in sorted(glob.glob(str(DL / 'ustreasury/par_yield_*.csv'))):
        d = pd.read_csv(f)
        if col not in d.columns or len(d) == 0:
            continue
        d['date'] = pd.to_datetime(d['Date'], format='%m/%d/%Y')
        parts.append(d[['date', col]])
    d = pd.concat(parts)
    return frame([[a, None, None, None, b, None] for a, b in d.values.tolist()])


def nikkei():
    d = pd.read_csv(DL / 'nikkei/nikkei_stock_average_daily_en.csv', encoding='latin-1')
    d = d[d.iloc[:, 0].astype(str).str.match(r'^\d{4}/\d{2}/\d{2}$')]
    d['date'] = pd.to_datetime(d.iloc[:, 0], format='%Y/%m/%d')
    d['volume'] = np.nan
    return frame(d[['date', 'Open', 'High', 'Low', 'Close', 'volume']].values.tolist())


def _sina_json(path):
    s = Path(path).read_text(encoding='utf-8', errors='replace')
    m = re.search(r'=\((.*)\);?\s*$', s, re.S)
    body = m.group(1) if m else s
    return json.loads(body)


def sina_us(nm):
    j = _sina_json(DL / f'sina/us_{nm}.txt')
    return frame([[r['d'], r['o'], r['h'], r['l'], r['c'], r['v']] for r in j])


def sina_gi(nm):
    j = _sina_json(DL / f'sina/gi_{nm}.txt')
    if not j:
        return frame([])
    return frame([[r['d'], r['o'], r['h'], r['l'], r['c'], r['v']] for r in j])


def sina_fut(nm):
    j = _sina_json(DL / f'sina/fut_{nm}.txt')
    return frame([[r['date'], r['open'], r['high'], r['low'], r['close'], r['volume']] for r in j])


def sina_cn():
    j = json.loads((DL / 'sina/cn_sh000001.json').read_text())
    return frame([[r['day'], r['open'], r['high'], r['low'], r['close'], r['volume']] for r in j])


def sina_fx(nm):
    s = _sina_json(DL / f'sina/fx_{nm}.txt')          # "日期,開,低,高,收,|…"
    rows = []
    for part in s.split('|'):
        p = part.strip(',').split(',')
        if len(p) >= 5:
            rows.append([p[0], p[1], p[3], p[2], p[4], None])
    return frame(rows)


def tencent(sym):
    rows = []
    for f in sorted(glob.glob(str(DL / f'tencent/{sym}_*.json'))):
        for r in json.loads(Path(f).read_text())['data'][sym].get('day', []):
            rows.append([r[0], r[1], r[3], r[4], r[2], r[5] if len(r) > 5 else None])   # 騰訊順序：日期,開,收,高,低,量
    return frame(rows)


def cnyes(nm):
    rows = []
    for f in sorted(glob.glob(str(DL / f'cnyes/{nm}_p*.json'))):
        x = json.loads(Path(f).read_text()).get('data') or {}
        if not isinstance(x, dict) or not x.get('t'):
            continue
        for t, o, h, l, c, v in zip(x['t'], x['o'], x['h'], x['l'], x['c'], x.get('v') or [None] * len(x['t'])):
            rows.append([datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d'), o, h, l, c, v])
    return frame(rows)


def finmind(nm):
    f = DL / f'finmind/USStockPrice_{nm}.json'
    if not f.exists():
        return frame([])
    j = json.loads(f.read_text()).get('data', [])
    return frame([[r['date'], r['Open'], r['High'], r['Low'], r['Close'], r['Volume']] for r in j])


_TW = {}


def local_tw(code):
    if code in _TW:
        return _TW[code].copy()
    parts = []
    for f in sorted(glob.glob(str(REPO_RAW / 'tsd_extra/daily/*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'volume'])
        parts.append(d[(d.code == code) & (d.market == 'twse')])
    d = pd.concat(parts)
    _TW[code] = frame(d[['date'] + COLS].values.tolist())
    return _TW[code].copy()


def local_taiex():
    d = pd.read_csv(TAIEX_LOCAL)
    d['volume'] = np.nan
    f = frame(d[['date'] + COLS].values.tolist())
    return f[f['date'].dt.dayofweek != 6].reset_index(drop=True)      # 2026-09-20（週日）是已知壞列


# 序列 → {來源: 讀法}；PRIORITY 是 tables/best 的取用順序
SERIES = {
    'SOX':    {'sina': lambda: sina_us('SOX'), 'cnyes': lambda: cnyes('SOX'), 'finmind': lambda: finmind('SOX')},
    'NDX':    {'sina': lambda: sina_us('NDX'), 'cnyes': lambda: cnyes('NDX'), 'fred': lambda: fred('NASDAQ100'), 'finmind': lambda: finmind('NDX')},
    'IXIC':   {'sina': lambda: sina_us('IXIC'), 'cnyes': lambda: cnyes('IXIC'), 'fred': lambda: fred('NASDAQCOM'), 'finmind': lambda: finmind('IXIC')},
    'SPX':    {'sina': lambda: sina_us('SPX'), 'cnyes': lambda: cnyes('SPX'), 'fred': lambda: fred('SP500'), 'finmind': lambda: finmind('SPX')},
    'DJI':    {'sina': lambda: sina_us('DJI'), 'cnyes': lambda: cnyes('DJI'), 'fred': lambda: fred('DJIA'), 'finmind': lambda: finmind('DJI')},
    'TSM':    {'sina': lambda: sina_us('TSM'), 'tencent': lambda: tencent('usTSM.N'), 'cnyes': lambda: cnyes('TSM'), 'finmind': lambda: finmind('TSM')},
    'USDTWD': {'cnyes': lambda: cnyes('USDTWD'), 'sina': lambda: sina_fx('USDTWD'), 'fred': lambda: fred('DEXTAUS')},
    'VIX':    {'cboe': cboe, 'fred': lambda: fred('VIXCLS'), 'finmind': lambda: finmind('VIX')},
    'US10Y':  {'fred': lambda: fred('DGS10'), 'ustreasury': lambda: treasury('10 Yr')},
    'US2Y':   {'fred': lambda: fred('DGS2'), 'ustreasury': lambda: treasury('2 Yr')},
    'DXY':    {'sina': lambda: sina_fx('DXY'), 'cnyes': lambda: cnyes('DXY')},
    'USD_BROAD_FED': {'fred': lambda: fred('DTWEXBGS')},
    'WTI_FUT': {'sina': lambda: sina_fut('CL')},
    'WTI_SPOT': {'fred': lambda: fred('DCOILWTICO')},
    'BRENT_FUT': {'sina': lambda: sina_fut('OIL')},
    'BRENT_SPOT': {'fred': lambda: fred('DCOILBRENTEU')},
    'GOLD_FUT': {'cnyes': lambda: cnyes('GOLD'), 'sina': lambda: sina_fut('GC')},
    'N225':   {'nikkei': nikkei, 'fred': lambda: fred('NIKKEI225'), 'sina': lambda: sina_gi('NKY'), 'cnyes': lambda: cnyes('N225')},
    'KOSPI':  {'sina': lambda: sina_gi('KOSPI'), 'cnyes': lambda: cnyes('KOSPI')},
    'SSEC':   {'sina': sina_cn, 'cnyes': lambda: cnyes('SSEC')},
    'HSI':    {'tencent': lambda: tencent('hkHSI'), 'cnyes': lambda: cnyes('HSI'), 'sina': lambda: sina_gi('HSI')},
    # 台灣端只為了核對外部來源的日期對位與價位（正式台股資料仍以本機官方日 K 為準）
    'TAIEX':  {'local': local_taiex, 'cnyes': lambda: cnyes('TAIEX')},
    'TW2330': {'local': lambda: local_tw('2330'), 'cnyes': lambda: cnyes('TW2330')},
    'TW0050': {'local': lambda: local_tw('0050'), 'cnyes': lambda: cnyes('TW0050')},
}
# 不同口徑、只做方向性比對的組合（不算「兩來源核對通過」）
LOOSE = {('USDTWD', 'fred'): '聯準會 H.10 紐約中午買入匯率，與台北收盤不同時點',
         }
# tables/best 不採用的來源（核對後判定該來源此序列不可靠；by_source 仍保留原樣）
BEST_EXCLUDE = {('N225', 'cnyes'): '近年收盤與日經官方差 0.1～3.4%（2026 年 31 天）', ('N225', 'sina'): '只有近 1000 筆，官方檔已涵蓋',
                ('SSEC', 'cnyes'): '2005～2006 年有整段日期錯位一天'}
US_SESSION_SERIES = ['SOX', 'NDX', 'IXIC', 'SPX', 'DJI', 'TSM']      # best 只留美股交易日（剔除來源自己多出的假日列）
CROSS_SERIES = [('WTI_FUT', 'sina', 'WTI_SPOT', 'fred', '期貨近月 對 現貨（不同商品口徑）'),
                ('BRENT_FUT', 'sina', 'BRENT_SPOT', 'fred', '期貨近月 對 現貨（不同商品口徑）'),
                ('DXY', 'sina', 'USD_BROAD_FED', 'fred', 'ICE 美元指數 對 聯準會廣義美元指數（不同指數，只比日漲跌相關）')]
TOL = 0.001     # 收盤相對差 <= 0.1% 視為相符


def compare(a, b, sample_seed=129):
    j = a[['date', 'close']].merge(b[['date', 'close']], on='date', suffixes=('_a', '_b'))
    if len(j) == 0:
        return {'overlap': 0}
    rel = (j['close_a'] / j['close_b'] - 1).abs()
    lo, hi = j['date'].min(), j['date'].max()
    ina = a[(a.date >= lo) & (a.date <= hi)]; inb = b[(b.date >= lo) & (b.date <= hi)]
    ra = j['close_a'].pct_change(); rb = j['close_b'].pct_change()
    bad = j[rel > TOL]
    out = {'overlap': int(len(j)), 'overlap_from': str(lo.date()), 'overlap_to': str(hi.date()),
           'match_within_0.1pct': int((rel <= TOL).sum()), 'match_share': round(float((rel <= TOL).mean()), 5),
           'exact_within_0.01pct': round(float((rel <= 1e-4).mean()), 5),
           'median_abs_rel_diff_pct': round(float(rel.median() * 100), 5), 'max_abs_rel_diff_pct': round(float(rel.max() * 100), 3),
           'max_diff_date': str(j.loc[rel.idxmax(), 'date'].date()),
           'daily_return_corr': round(float(ra.corr(rb)), 5),
           'dates_only_in_a_within_overlap': int((~ina.date.isin(inb.date)).sum()),
           'dates_only_in_b_within_overlap': int((~inb.date.isin(ina.date)).sum()),
           'mismatch_by_year': {str(k): int(v) for k, v in bad.groupby(bad['date'].dt.year).size().items()}}
    smp = j.sample(min(8, len(j)), random_state=sample_seed).sort_values('date')
    out['spot_check'] = [{'date': str(r.date.date()), 'a': float(r.close_a), 'b': float(r.close_b)} for r in smp.itertuples()]
    return out


def series_cov(d):
    if len(d) == 0:
        return {'rows': 0}
    days = pd.bdate_range(d['date'].min(), d['date'].max())
    gaps = d['date'].diff().dt.days
    g = d.loc[gaps.idxmax()] if len(d) > 1 else None
    out = {'rows': int(len(d)), 'first': str(d['date'].min().date()), 'last': str(d['date'].max().date()),
           'weekdays_in_span': int(len(days)), 'weekdays_without_row': int((~days.isin(d['date'])).sum()),
           'weekend_rows': int((d['date'].dt.dayofweek >= 5).sum()),
           'has_open': int(d['open'].notna().sum()), 'has_high_low': int((d['high'].notna() & d['low'].notna()).sum()),
           'has_volume_gt0': int((d['volume'] > 0).sum()),
           'ohlc_inconsistent_rows': int(((d['high'] < d[['open', 'close']].max(axis=1) - 1e-9) | (d['low'] > d[['open', 'close']].min(axis=1) + 1e-9)).sum()),
           'abs_daily_change_gt_20pct': int((d['close'].pct_change().abs() > 0.2).sum()),
           'longest_gap_calendar_days': int(gaps.max()) if len(d) > 1 else 0,
           'longest_gap_ends': str(g['date'].date()) if g is not None else None}
    if 'blank_rows_in_raw' in d.attrs:
        out['blank_rows_in_raw'] = d.attrs['blank_rows_in_raw']
    return out


def write(d, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(path, 'wb', mtime=0) as g:
        g.write(d.to_csv(index=False, date_format='%Y-%m-%d', float_format='%.10g').encode())


def alignment(tw_dates, us_dates, asia):
    """規則：台股交易日 D 開盤（台北 09:00；期貨 08:45）前已知的最後一個美股收盤＝美股交易日期「嚴格小於 D」的最大者。
    理由：美股日期 T 的 16:00（紐約）＝台北 T+1 日 04:00（夏令）或 05:00（冬令），一定晚於台北 T 日收盤、早於台北 T+1 日開盤。
    亞洲其他市場（日、韓、陸、港）收盤都晚於或等於台股收盤時段，所以 D 日開盤前可用的同樣是「日期 < D」的最後一筆。"""
    ny, tp = ZoneInfo('America/New_York'), ZoneInfo('Asia/Taipei')
    us = np.array(sorted(us_dates), dtype='datetime64[ns]')
    tw = pd.DatetimeIndex(sorted(tw_dates))
    rows = []
    prev_idx = None
    asia = {nm: np.array(sorted(pd.DatetimeIndex(ds)), dtype='datetime64[ns]') for nm, ds in asia.items()}
    for i, d in enumerate(tw):
        k = np.searchsorted(us, np.datetime64(d), side='left') - 1          # 最後一個 < D
        if k < 0:
            continue
        u = pd.Timestamp(us[k])
        close_tp = datetime.combine(u.date(), dtime(16, 0), ny).astimezone(tp)
        dst = bool(datetime.combine(u.date(), dtime(16, 0), ny).dst())
        new = [] if prev_idx is None else [pd.Timestamp(x) for x in us[prev_idx + 1:k + 1]]
        n_new = len(new) if prev_idx is not None else np.nan
        row = {'tw_date': d.date(), 'tw_weekday': d.dayofweek + 1, 'us_close_date': u.date(),
               'us_close_taipei_time': close_tp.strftime('%Y-%m-%d %H:%M'), 'us_dst': int(dst),
               'calendar_days_us_to_tw': (d - u).days,
               'n_new_us_sessions': n_new,
               'new_us_sessions': ';'.join(str(x.date()) for x in new),
               'us_prev_close_date_for_return': (pd.Timestamp(us[prev_idx]).date() if prev_idx is not None else None)}
        for nm, a in asia.items():
            m = np.searchsorted(a, np.datetime64(d), side='left') - 1
            row[f'{nm}_last_date_before_tw_open'] = pd.Timestamp(a[m]).date() if m >= 0 else None
        rows.append(row)
        prev_idx = k
    return pd.DataFrame(rows)


def us_calendar(f, c, s):
    """美股交易日＝FRED NASDAQCOM 有值的日子；1986-12-10 之後另要求鉅亨或新浪的那斯達克指數至少一個也有這天
    （FRED 會在少數休市日沿用前值，例如 2019-04-19 耶穌受難日）。"""
    other = set(c['date']) | set(s['date'])
    lo = c['date'].min()
    keep = [d for d in f['date'] if d < lo or d in other]
    drop = [str(d.date()) for d in f['date'] if d >= lo and d not in other]
    return set(keep), drop


def main():
    us_ok = None
    cov = {'built_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'tolerance_rel': TOL, 'series': {}, 'cross_series': []}
    data = {}
    for s, srcs in SERIES.items():
        data[s] = {}
        ent = {'sources': {}, 'pairs': {}}
        for src, fn in srcs.items():
            d = fn()
            if len(d) == 0:
                ent['sources'][src] = {'rows': 0, 'note': '來源沒有回資料'}
                continue
            data[s][src] = d
            write(d, TB / f'by_source/{s}__{src}.csv.gz')
            ent['sources'][src] = series_cov(d)
        ks = list(data[s])
        for i in range(len(ks)):
            for k2 in ks[i + 1:]:
                c = compare(data[s][ks[i]], data[s][k2])
                for key in [(s, ks[i]), (s, k2)]:
                    if key in LOOSE:
                        c['loose_note'] = LOOSE[key]
                ent['pairs'][f'{ks[i]}~{k2}'] = c
        # best：逐日依來源順序取第一個有收盤的
        if not s.startswith('TW') and s != 'TAIEX' and ks:
            parts = []
            for src in ks:
                if (s, src) in BEST_EXCLUDE:
                    continue
                x = data[s][src].copy(); x['source'] = src; parts.append(x)
            b = pd.concat(parts).drop_duplicates('date', keep='first').sort_values('date')
            if s in US_SESSION_SERIES:
                if us_ok is None:
                    us_ok = us_calendar(fred('NASDAQCOM'), cnyes('IXIC'), sina_us('IXIC'))[0]
                n0 = len(b); b = b[b['date'].isin(us_ok)]
                ent['best_rows_dropped_not_us_session'] = int(n0 - len(b))
            write(b, TB / f'best/{s}.csv.gz')
            ent['best'] = {'rows': int(len(b)), 'first': str(b.date.min().date()), 'last': str(b.date.max().date()),
                           'rows_by_source': {k: int(v) for k, v in b['source'].value_counts().items()}}
        cov['series'][s] = ent
        print(s, {k: (v.get('rows'), v.get('first'), v.get('last')) for k, v in ent['sources'].items()}, flush=True)
    for a, sa, b, sb, note in CROSS_SERIES:
        c = compare(data[a][sa], data[b][sb]); c.update(a=f'{a}__{sa}', b=f'{b}__{sb}', note=note)
        cov['cross_series'].append(c)

    # ---- 日曆與對齊表
    tw_local = local_taiex()
    tw_off = local_tw('0050')
    tw_2330 = local_tw('2330')
    cy = data['TAIEX']['cnyes']
    cy_add = cy[(cy.date >= '1999-01-05') & (cy.date < '2015-01-01') & (cy.date.dt.dayofweek != 6) & ~cy.date.isin(tw_local.date)]
    src_map = {d: 'taiex_file' for d in tw_local.loc[tw_local.date < '2015-01-01', 'date']}
    src_map.update({d: 'cnyes_taiex_only' for d in cy_add['date']})
    src_map.update({d: 'official_daily_2330' for d in tw_2330['date']})
    cal_tw = sorted(src_map)
    us_cal, us_dropped = us_calendar(data['IXIC']['fred'], data['IXIC']['cnyes'], data['IXIC']['sina'])
    us_cal_b = set(data['VIX']['cboe']['date'])
    us_cal_c = set(data['SPX']['sina']['date'])
    lo = pd.Timestamp('1999-01-01')
    asia = {'jp': data['N225']['fred']['date'], 'kr': pd.concat([data['KOSPI']['cnyes']['date'], data['KOSPI']['sina']['date']]).drop_duplicates(), 'cn': data['SSEC']['sina']['date'], 'hk': data['HSI']['tencent']['date']}
    al = alignment([d for d in cal_tw if d >= lo], us_cal, asia)
    al.insert(2, 'tw_cal_source', [src_map[pd.Timestamp(d)] for d in al['tw_date']])
    write(al, TB / 'tw_us_alignment.csv.gz')
    a2 = al.copy(); a2['tw_date'] = pd.to_datetime(a2['tw_date']); a2['us_close_date'] = pd.to_datetime(a2['us_close_date'])
    chk = {'rule': '台股交易日 D → 美股交易日期嚴格小於 D 的最大者（美股 T 日收盤＝台北 T+1 日 04:00 夏令／05:00 冬令）',
           'tw_calendar': '1999～2014：加權指數檔 integrate_o6/data/taiex_twii.csv，再補上只有鉅亨加權指數有的日子（本機檔缺 2000 年 7 月整個月）；2015 起：官方日 K（raw/tsd_extra/daily）2330 有成交的日子',
           'tw_calendar_rows_by_source': {k: int(v) for k, v in al['tw_cal_source'].value_counts().items()},
           'tw_dates_added_from_cnyes': [str(d.date()) for d in cy_add['date']],
           'us_calendar': 'FRED NASDAQCOM 有值、且（1986-12-10 起）鉅亨或新浪那斯達克指數至少一個也有的日子',
           'us_calendar_fred_dates_dropped': us_dropped,
           'rows': int(len(al)), 'first_tw': str(a2.tw_date.min().date()), 'last_tw': str(a2.tw_date.max().date()),
           'violations_us_close_not_before_tw_open': int((pd.to_datetime(a2['us_close_taipei_time']) >= a2['tw_date'] + pd.Timedelta(hours=8, minutes=45)).sum()),
           'n_new_us_sessions_distribution': {str(int(k)): int(v) for k, v in a2['n_new_us_sessions'].dropna().value_counts().sort_index().items()},
           'calendar_days_us_to_tw_distribution': {str(int(k)): int(v) for k, v in a2['calendar_days_us_to_tw'].value_counts().sort_index().items()},
           'us_dst_days': int(a2['us_dst'].sum()), 'tw_saturday_sessions': int((a2['tw_weekday'] == 6).sum()),
           'us_calendar_check': {
               'fred_NASDAQCOM_vs_cboe_VIX_1999_on': {'only_fred': sorted(str(x.date()) for x in us_cal - us_cal_b if x >= lo)[:30],
                                                     'only_cboe': sorted(str(x.date()) for x in us_cal_b - us_cal if x >= lo)[:30]},
               'fred_NASDAQCOM_vs_sina_SPX_2004_on': {'only_fred': sorted(str(x.date()) for x in us_cal - us_cal_c if x >= pd.Timestamp('2004-01-02'))[:30],
                                                     'only_sina': sorted(str(x.date()) for x in us_cal_c - us_cal if x >= pd.Timestamp('2004-01-02'))[:30]}},
           'tw_calendar_check_2015_on': {
               'taiex_file_vs_2330_daily': {
                   'only_taiex_file': sorted(str(x.date()) for x in set(tw_local.loc[(tw_local.date >= '2015-01-01'), 'date']) - set(tw_2330['date']))[:30],
                   'only_2330_daily_within_taiex_span': sorted(str(x.date()) for x in set(tw_2330.loc[tw_2330.date <= tw_local.date.max(), 'date']) - set(tw_local['date']))[:30]},
               'days_0050_no_trade_but_2330_traded': sorted(str(x.date()) for x in set(tw_2330['date']) - set(tw_off['date']))[:30]}}
    want = ['2000-07-03', '2000-08-01', '2001-09-12', '2001-09-18', '2012-10-30', '2012-10-31', '2016-02-15', '2020-01-30', '2024-02-15', '2025-02-03',   # 911、珊迪颶風、春節後開紅盤
            '2024-03-11', '2024-03-12', '2024-11-04', '2024-11-05',            # 夏令／冬令切換後第一、二個交易日
            '2024-07-05', '2024-11-29', '2024-12-26', '2025-01-02',            # 美國國慶、感恩節、聖誕、元旦後
            '2024-07-25', '2024-07-26', '2025-04-07', '2026-10-05']            # 颱風假後、關稅日、TX 資料最後一天
    chk['spot_checks'] = json.loads(a2[a2.tw_date.isin(pd.to_datetime(want))].assign(
        tw_date=lambda x: x.tw_date.dt.strftime('%Y-%m-%d'), us_close_date=lambda x: x.us_close_date.dt.strftime('%Y-%m-%d'))[
        ['tw_date', 'tw_weekday', 'tw_cal_source', 'us_close_date', 'us_close_taipei_time', 'us_dst', 'calendar_days_us_to_tw', 'n_new_us_sessions', 'new_us_sessions']].to_json(orient='records'))
    cov['alignment'] = chk
    (HERE / 'coverage.json').write_text(json.dumps(cov, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: v for k, v in chk.items() if k != 'spot_checks'}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
