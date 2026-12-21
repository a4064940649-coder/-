#!/usr/bin/env python3
"""N06 可行性檢查（只檢查資料能不能用；不算任何報酬、不讀任何價格欄、不印任何指標水位）。
讀：raw/official/taifex/20261221/（PCR_YYYYMM.csv、TXO_daily_YYYYMM.csv.gz、TXO_inst_callsputs_*.csv、SHA256SUMS、_fetch_log.jsonl）；
    agents/integrate_o6/data/taiex_twii.csv 只讀 date 欄（交易日曆）；
    /home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv（S121 所用的第三方 PCR 檔；只比對是否逐日相同，只輸出計數）。
輸出：FEASIBILITY.json（同目錄）。用法：python3 -I -B feasibility.py
"""
import csv, gzip, hashlib, io, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TD = ROOT / 'raw' / 'official' / 'taifex' / '20261221'
TAIEX = ROOT / 'agents' / 'integrate_o6' / 'data' / 'taiex_twii.csv'
S121_PCR = Path('/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv')
out = {}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def nd(s):  # 2015/01/05 -> 2015-01-05
    return s.strip().replace('/', '-')


def num(s):
    s = s.strip().replace(',', '')
    if s in ('', '-'):
        return None
    return float(s)


# ---- F0 檔案完整性 ---------------------------------------------------------
sums = {}
for line in (TD / 'SHA256SUMS').read_text().splitlines():
    h, name, nb = line.split()
    sums[name] = (h, int(nb))
bad = [n for n, (h, nb) in sums.items() if (TD / n).exists() and sha((TD / n).read_bytes()) != h]
missing = [n for n in sums if not (TD / n).exists()]
out['F0_sha256sums'] = {'n_listed': len(sums), 'n_mismatch': len(bad), 'mismatch': bad, 'n_missing': len(missing)}
# fetch log：TXO gz 的 sha 是解壓後原始位元組
log = [json.loads(l) for l in (TD / '_fetch_log.jsonl').read_text().splitlines() if l.strip()]
txo_files = sorted(TD.glob('TXO_daily_*.csv.gz'))
pcr_files = sorted(p for p in TD.glob('PCR_*.csv') if re.fullmatch(r'PCR_\d{6}\.csv', p.name))
loghash = {e['sha256'] for e in log}
out['F0_txo_raw_sha_in_log'] = sum(sha(gzip.open(p).read()) in loghash for p in txo_files)
out['F0_n_txo_files'] = len(txo_files)
out['F0_n_pcr_files'] = len(pcr_files)

# ---- 交易日曆（只讀 TAIEX 檔的 date 欄）-------------------------------------
cal = []
with open(TAIEX, newline='', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        cal.append(r['date'][:10])
cal = sorted(set(cal))
cal_end = cal[-1]
cal15 = [d for d in cal if '2015-01-05' <= d]

# ---- F1 PCR ---------------------------------------------------------------
hdrs = Counter()
pcr = {}
dup = 0
na = Counter()
recalc_bad = Counter()
nonpos = 0
for p in pcr_files:
    txt = p.read_bytes().decode('big5', errors='replace')
    rows = list(csv.reader(io.StringIO(txt)))
    hdrs[tuple(x for x in rows[0] if x)] += 1
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        d = nd(r[0])
        vals = [num(x) for x in r[1:7]]
        for k, v in zip(('put_vol', 'call_vol', 'vol_ratio', 'put_oi', 'call_oi', 'oi_ratio'), vals):
            if v is None:
                na[k] += 1
        if d in pcr:
            dup += 1
        pcr[d] = vals
        pv, cv, vr, po, co, orr = vals
        if None in vals:
            continue
        if min(pv, cv, po, co) <= 0:
            nonpos += 1
            continue
        if abs(round(pv / cv * 100, 2) - vr) > 0.011:
            recalc_bad['vol_ratio'] += 1
        if abs(round(po / co * 100, 2) - orr) > 0.011:
            recalc_bad['oi_ratio'] += 1
pdates = sorted(pcr)
cal_in = [d for d in cal15 if d <= min(cal_end, pdates[-1])]
miss_vs_cal = [d for d in cal_in if d not in pcr]
extra_vs_cal = [d for d in pdates if d <= cal_end and d not in set(cal)]
wk = Counter()
import datetime as _dt
for d in pdates:
    wk[_dt.date.fromisoformat(d).weekday()] += 1
out['F1_pcr'] = {
    'headers': [list(h) for h in hdrs], 'n_rows': len(pcr), 'dup_dates': dup, 'first': pdates[0], 'last': pdates[-1],
    'na_counts': dict(na), 'nonpositive_rows': nonpos, 'ratio_recalc_mismatch(>0.01)': dict(recalc_bad),
    'taiex_calendar_end': cal_end, 'n_calendar_days_2015-01-05..min(end)': len(cal_in),
    'missing_vs_taiex_calendar': miss_vs_cal, 'extra_vs_taiex_calendar(<=taiex_end)': extra_vs_cal,
    'n_saturday_rows': wk[5], 'n_sunday_rows': wk[6],
    'per_year_rows': dict(Counter(d[:4] for d in pdates)),
    'PCR_2015.csv_is_html_error': (TD / 'PCR_2015.csv').read_bytes().lstrip()[:15].upper().startswith(b'<!DOCTYPE'),
}

# ---- F2 與 S121 第三方檔比對（只輸出計數）--------------------------------
if S121_PCR.exists():
    s = {}
    with open(S121_PCR, newline='') as f:
        for r in csv.DictReader(f):
            s[r['date']] = float(r['pcr'])
    common = [d for d in pdates if d in s]
    eq = sum(abs(s[d] - pcr[d][5]) < 0.006 for d in common if pcr[d][5] is not None)
    eqv = sum(abs(s[d] - pcr[d][2]) < 0.006 for d in common if pcr[d][2] is not None)
    out['F2_vs_S121_thirdparty'] = {'sha256': sha(S121_PCR.read_bytes()), 'n_common_dates': len(common),
                                   'n_equal_to_official_oi_ratio': eq, 'n_equal_to_official_vol_ratio': eqv,
                                   'official_only_dates_in_overlap_range': sum(1 for d in pdates if min(s) <= d <= max(s) and d not in s),
                                   'thirdparty_only_dates': sum(1 for d in s if d >= pdates[0] and d not in pcr)}
else:
    out['F2_vs_S121_thirdparty'] = 'file not found'

# ---- F3 TXO 每日行情（結構、時段、到期別、與 PCR 加總核對）-----------------
hdr_variants = Counter()
nrows = 0
dates = set()
sess = Counter()
first_ah = None
exp_kinds = Counter()
exp_kind_first = {}
oi_dash = Counter()
agg = defaultdict(lambda: [0, 0, 0, 0, 0, 0])   # date -> [put_vol_reg, call_vol_reg, put_oi_reg, call_oi_reg, put_vol_ah, call_vol_ah]
n_exp_per_day = defaultdict(set)
bad_lines = 0
cp_vals = Counter()
has_expiry_col_from = None
for p in txo_files:
    txt = gzip.open(p).read().decode('big5', errors='replace')
    rd = csv.reader(io.StringIO(txt))
    h = next(rd)
    hdr_variants[tuple(x for x in h if x)] += 1
    if '契約到期日' in h and has_expiry_col_from is None:
        has_expiry_col_from = p.name
    ix = {k: i for i, k in enumerate(h)}
    for r in rd:
        if len(r) < 18 or not r[0].strip():
            bad_lines += 1 if r and any(x.strip() for x in r) else 0
            continue
        nrows += 1
        d = nd(r[ix['交易日期']])
        dates.add(d)
        se = r[ix['交易時段']].strip()
        sess[se] += 1
        if se == '盤後' and (first_ah is None or d < first_ah):
            first_ah = d
        em = r[ix['到期月份(週別)']].strip()
        kind = 'monthly' if re.fullmatch(r'\d{6}', em) else re.sub(r'\d', '#', em)
        exp_kinds[kind] += 1
        if kind not in exp_kind_first or d < exp_kind_first[kind]:
            exp_kind_first[kind] = d
        cp = r[ix['買賣權']].strip()
        cp_vals[cp] += 1
        v = num(r[ix['成交量']]) or 0
        oi = num(r[ix['未沖銷契約數']])
        if oi is None:
            oi_dash[se] += 1
        a = agg[d]
        isput = (cp == '賣權')
        if se == '一般':
            n_exp_per_day[d].add(em)
            if isput:
                a[0] += v; a[2] += (oi or 0)
            else:
                a[1] += v; a[3] += (oi or 0)
        else:
            if isput:
                a[4] += v
            else:
                a[5] += v
    del txt
tdates = sorted(dates)
m_oi = m_vreg = m_vall = m_vratio_reg = m_vratio_all = m_oiratio = 0
n_cmp = 0
oi_mis_dates = []
for d in tdates:
    if d not in pcr or None in pcr[d]:
        continue
    pv, cv, vr, po, co, orr = pcr[d]
    a = agg[d]
    n_cmp += 1
    if a[2] == po and a[3] == co:
        m_oi += 1
    elif len(oi_mis_dates) < 20:
        oi_mis_dates.append(d)
    if a[0] == pv and a[1] == cv:
        m_vreg += 1
    if a[0] + a[4] == pv and a[1] + a[5] == cv:
        m_vall += 1
nexp = [len(n_exp_per_day[d]) for d in tdates if d in n_exp_per_day]
out['F3_txo'] = {
    'n_rows': nrows, 'n_dates': len(tdates), 'first': tdates[0], 'last': tdates[-1],
    'header_variants': [list(h) for h in hdr_variants], 'expiry_date_column_first_file': has_expiry_col_from,
    'sessions': dict(sess), 'first_after_hours_date': first_ah, 'callput_values': dict(cp_vals),
    'expiry_code_kinds': dict(exp_kinds), 'expiry_kind_first_date': exp_kind_first,
    'oi_dash_by_session': dict(oi_dash), 'nonempty_unparsed_lines': bad_lines,
    'dates_equal_pcr_dates': tdates == pdates,
    'n_days_compared_with_pcr': n_cmp,
    'pcr_oi_equals_sum_regular_session_oi(put&call)': m_oi, 'first_oi_mismatch_dates': oi_mis_dates,
    'pcr_vol_equals_regular_only': m_vreg, 'pcr_vol_equals_regular_plus_afterhours': m_vall,
    'distinct_expiries_per_day_regular(min,median,max)': [min(nexp), sorted(nexp)[len(nexp) // 2], max(nexp)],
    'missing_vs_taiex_calendar': [d for d in cal_in if d not in dates],
}

# ---- F4 三大法人選擇權 --------------------------------------------------------
inst = Counter()
idates = set()
ident = Counter()
for p in sorted(TD.glob('TXO_inst_callsputs_*.csv')):
    txt = p.read_bytes().decode('big5', errors='replace')
    rows = list(csv.reader(io.StringIO(txt)))
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        d = nd(r[0]); idates.add(d); inst[d] += 1; ident[(r[2].strip(), r[3].strip())] += 1
idl = sorted(idates)
out['F4_inst'] = {'n_rows': sum(inst.values()), 'n_dates': len(idl), 'first': idl[0], 'last': idl[-1],
                  'rows_per_date': dict(Counter(inst.values())), 'callput_x_identity': {f'{a}|{b}': n for (a, b), n in ident.items()},
                  'missing_vs_pcr_dates_in_range': [d for d in pdates if idl[0] <= d <= idl[-1] and d not in idates]}

# ---- F5 發布時點證據（抓取時間 vs 檔內最後日期）--------------------------------
def last_date_in(name):
    p = TD / name
    b = gzip.open(p).read() if name.endswith('.gz') else p.read_bytes()
    ds = re.findall(rb'(20\d\d/\d\d/\d\d)', b)
    return max(ds).decode().replace('/', '-') if ds else None
ev = []
for e in log:
    for nm in (e.get('saved_as') or []):
        nm = Path(nm).name
        if nm in ('TXO_daily_202612.csv.gz', 'PCR_202612.csv', 'TXO_inst_callsputs_2026.csv'):
            ev.append({'file': nm, 'fetch_utc': e['utc'], 'last_date_in_file': last_date_in(nm)})
out['F5_publication_evidence'] = ev
(HERE / 'FEASIBILITY.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk not in ('per_year_rows',)}) for k, v in out.items()}, ensure_ascii=False, indent=1)[:9000])
