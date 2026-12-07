#!/usr/bin/env python3
"""DATA-09: parse TPEx official 開（休）市日期表 JSON (raw, untrusted) into tidy CSVs and
cross-check against existing repository calendars (read-only).
Usage: python3 -I -B build_tpex_holidays.py <raw_dir_with_tpex_tradingDate_YYYY.json> <repo_root_tw_stock_selection> <out_dir>
Outputs (in out_dir):
  tpex_holiday_rows_2008_2027.csv   one row per (date, table row): year,date,weekday_official,weekday_calc,name,description,row_kind
  tpex_closed_weekdays_2008_2027.csv weekday dates on which the stock market does not trade per the official table
  calendar_crosscheck_detail.csv    every disagreement between the official table and existing calendars
"""
import sys, os, re, json, glob, html, csv, datetime, gzip, collections

raw_dir, repo, out_dir = sys.argv[1:4]
os.makedirs(out_dir, exist_ok=True)
WD = '一二三四五六日'

def cells_of(row):
    return [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', c))).strip()
            for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, re.S)]

DATECELL = re.compile(r'^(\d{1,2}月\d{1,2}日\s*)+$')
def expand_md(text, year):
    """'2月7日 2月8日' / '2月4、5日' / '2月11日、2月12日及2月13日' -> list of dates"""
    out = []
    for m in re.finditer(r'(\d{1,2})月(\d{1,2}日?(?:\s*[、及和]\s*\d{1,2}(?!\d|\s*月)日?)*)', text):
        mo = int(m.group(1))
        for dd in re.findall(r'\d{1,2}', m.group(2)):
            try:
                out.append(datetime.date(year, mo, int(dd)))
            except ValueError:
                pass
    return out

CELLDATE = re.compile(r'(?:(\d{2,3})年)?(\d{1,2})月(\d{1,2})日(?:\s*[（(](\d{2,3})年[）)])?')
def cell_dates(text, year):
    out = []
    for m in CELLDATE.finditer(text):
        roc = m.group(1) or m.group(4)
        y = int(roc) + 1911 if roc else year
        out.append(datetime.date(y, int(m.group(2)), int(m.group(3))))
    return out

MAKEUP = re.compile(r'(?:(\d{2,3})\s*年)?\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*[（(]\s*星期六\s*[）)]\s*補行(交易|上班)([^。]*)')
makeup = {}

rows_out = []
for f in sorted(glob.glob(os.path.join(raw_dir, 'tpex_tradingDate_*.json'))):
    year = int(re.search(r'(\d{4})\.json$', f).group(1))
    d = json.load(open(f, encoding='utf-8'))
    h = d['data']['html']
    title = re.sub(r'<[^>]+>', '', h.split('</table>')[0]).strip()
    roc = int(re.search(r'民國(\d+)年', title).group(1))
    assert roc + 1911 == year, (f, title)
    last_name = None
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', h, re.S):
        c = cells_of(r)
        if not c or c[0] in ('紀念節日名稱',) or '開（休）市日期表' in c[0]:
            continue
        if DATECELL.match(c[0]):          # rowspan continuation row
            name, rest = last_name, c
        else:
            name, rest = c[0], c[1:]
            last_name = name
        if not rest:                        # name-only row (dates share previous row's cells)
            rows_out.append(dict(year=year, date='', weekday_official='', weekday_calc='', name=name,
                                 description='', row_kind='name_only_rowspan'))
            continue
        dates = cell_dates(rest[0], year)
        for m in MAKEUP.finditer(desc_all := ' '.join(rest[2:])):
            y = int(m.group(1)) + 1911 if m.group(1) else year
            dt0 = datetime.date(y, int(m.group(2)), int(m.group(3)))
            flag = 'yes' if m.group(4) == '交易' else ('no' if '不交易' in m.group(5) else 'unspecified')
            makeup[dt0] = dict(date=dt0.isoformat(), weekday=WD[dt0.weekday()], table_year=year, trading=flag, text=m.group(0))
        wds = rest[1].split() if len(rest) > 1 else []
        desc = rest[2] if len(rest) > 2 else ''
        if '開始交易' in name or '最後交易' in name:
            kind = 'trading_day_marker'
        else:
            kind = 'holiday'
        for i, dt in enumerate(dates):
            rows_out.append(dict(year=year, date=dt.isoformat(), weekday_official=(wds[i] if i < len(wds) else ''),
                                 weekday_calc=WD[dt.weekday()], name=name, description=desc, row_kind=kind))
        # settlement-only (no trading) days named inside the stock last-trading-day row
        if kind == 'trading_day_marker' and '最後交易' in name and '股票' in name and ('無交易' in desc or '給付結算' in desc):
            for dt in expand_md(desc, year):
                rows_out.append(dict(year=year, date=dt.isoformat(), weekday_official='', weekday_calc=WD[dt.weekday()],
                                     name=name, description=desc, row_kind='settlement_only_no_trading'))

with open(os.path.join(out_dir, 'tpex_holiday_rows_2008_2027.csv'), 'w', newline='', encoding='utf-8') as fo:
    w = csv.DictWriter(fo, fieldnames=list(rows_out[0].keys())); w.writeheader(); w.writerows(rows_out)

closed = {}
for r in rows_out:
    if r['date'] and r['row_kind'] in ('holiday', 'settlement_only_no_trading'):
        dt = datetime.date.fromisoformat(r['date'])
        if dt.weekday() < 5:
            closed.setdefault(dt, []).append(r['name'] + ('' if r['row_kind'] == 'holiday' else '（僅給付結算）'))
markers = {datetime.date.fromisoformat(r['date']) for r in rows_out if r['row_kind'] == 'trading_day_marker' and r['date']}
wd_mismatch = [r for r in rows_out if r['date'] and r['weekday_official'] and r['weekday_official'] != r['weekday_calc']]
with open(os.path.join(out_dir, 'tpex_closed_weekdays_2008_2027.csv'), 'w', newline='', encoding='utf-8') as fo:
    w = csv.writer(fo); w.writerow(['date', 'weekday', 'reason'])
    for dt in sorted(closed):
        w.writerow([dt.isoformat(), WD[dt.weekday()], '；'.join(dict.fromkeys(closed[dt]))])

with open(os.path.join(out_dir, 'tpex_makeup_saturdays_2008_2027.csv'), 'w', newline='', encoding='utf-8') as fo:
    w = csv.DictWriter(fo, fieldnames=['date', 'weekday', 'table_year', 'trading', 'text']); w.writeheader()
    for k in sorted(makeup): w.writerow(makeup[k])

def official_open(dt):
    if dt in makeup:
        return makeup[dt]['trading']   # 'yes' / 'no' / 'unspecified'
    return dt.weekday() < 5 and dt not in closed

# ---------- existing calendars (read-only) ----------
cals = {}
p = os.path.join(repo, 'raw/ext_ownership/trading_days.txt')
cals['trading_days.txt'] = {datetime.date.fromisoformat(x.strip()) for x in open(p) if x.strip()}
import pandas as pd
s = set()
for f in sorted(glob.glob(os.path.join(repo, 'raw/tsd_extra/daily/*/*.parquet'))):
    df = pd.read_parquet(f, columns=['date', 'market'])
    s |= {datetime.date.fromisoformat(str(x)[:10]) for x in df['date'].unique()}
cals['tsd_extra/daily'] = s
s = set()
for f in sorted(glob.glob(os.path.join(repo, 'raw/ext_cb/cb_daily/cb_daily_*.csv.gz'))):
    with gzip.open(f, 'rt', encoding='utf-8') as fi:
        for r in csv.DictReader(fi):
            s.add(datetime.date.fromisoformat(r['date']))
cals['ext_cb/cb_daily(TPEx CB 行情檔日)'] = s
p = os.path.join(repo, 'agents/data02_collect/trading_days_twse_2004_2026.txt')
if os.path.exists(p):
    cals['data02 trading_days_twse_2004_2026.txt'] = {datetime.date.fromisoformat(x.strip()) for x in open(p) if x.strip()}

detail = []
summary = []
for name, days in cals.items():
    lo, hi = max(min(days), datetime.date(2008, 1, 1)), max(days)
    n = 0; extra = []; missing = []; unspec_in = []; unspec_out = []
    dt = lo
    while dt <= hi:
        o = official_open(dt); e = dt in days
        if o == 'unspecified':
            if e: unspec_in.append(dt)
            else: unspec_out.append(dt)
        else:
            o = (o is True) or (o == 'yes')
            if e and not o:
                extra.append(dt)
            elif o and not e:
                missing.append(dt)
        dt += datetime.timedelta(days=1)
    summary.append((name, lo, hi, len([d for d in days if lo <= d <= hi]), len(extra), len(missing), len(unspec_in), len(unspec_out)))
    for d_ in unspec_in:
        detail.append([name, d_.isoformat(), WD[d_.weekday()], 'makeup_saturday_trading_unspecified_present_in_existing', makeup[d_]['text']])
    for d_ in unspec_out:
        detail.append([name, d_.isoformat(), WD[d_.weekday()], 'makeup_saturday_trading_unspecified_absent_in_existing', makeup[d_]['text']])
    for d_ in extra:
        detail.append([name, d_.isoformat(), WD[d_.weekday()], 'in_existing_not_open_per_official', '；'.join(closed.get(d_, [('補行上班不交易：' + makeup[d_]['text']) if d_ in makeup else '週末']))])
    for d_ in missing:
        detail.append([name, d_.isoformat(), WD[d_.weekday()], 'open_per_official_but_missing_in_existing', ''])
with open(os.path.join(out_dir, 'calendar_crosscheck_detail.csv'), 'w', newline='', encoding='utf-8') as fo:
    w = csv.writer(fo); w.writerow(['existing_calendar', 'date', 'weekday', 'difference', 'official_reason']); w.writerows(detail)

print('makeup saturdays', len(makeup), collections.Counter(v['trading'] for v in makeup.values()))
print('rows', len(rows_out), 'closed weekdays', len(closed), 'weekday label mismatches', len(wd_mismatch))
for r in wd_mismatch: print('  WD-MISMATCH', r)
print('name_only rows:', [(r['year'], r['name']) for r in rows_out if r['row_kind'] == 'name_only_rowspan'])
print('closed weekdays per year:', dict(collections.Counter(d.year for d in closed)))
for s_ in summary: print('SUMMARY', *s_)
for d_ in detail: print('DIFF', *d_)

# scheduled-open calendar implied by the official tables only (does NOT include unscheduled closures such as typhoon days)
with open(os.path.join(out_dir, 'tpex_scheduled_calendar_2008_2027.csv'), 'w', newline='', encoding='utf-8') as fo:
    w = csv.writer(fo); w.writerow(['date', 'weekday', 'scheduled_status', 'note'])
    dt = datetime.date(2008, 1, 1)
    while dt <= datetime.date(2027, 12, 31):
        o = official_open(dt)
        if dt in makeup:
            st = {'yes': 'open_makeup_saturday', 'no': 'closed_makeup_saturday_no_trading', 'unspecified': 'makeup_saturday_trading_not_stated'}[o]
            w.writerow([dt.isoformat(), WD[dt.weekday()], st, makeup[dt]['text']])
        elif dt.weekday() < 5:
            w.writerow([dt.isoformat(), WD[dt.weekday()], 'open' if o else 'closed', '；'.join(dict.fromkeys(closed.get(dt, [])))])
        dt += datetime.timedelta(days=1)
