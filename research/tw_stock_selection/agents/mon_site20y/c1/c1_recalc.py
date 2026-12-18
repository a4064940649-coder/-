#!/usr/bin/env python3
# MON-SITE-20Y C1 後半　步驟 1：只讀嚴格版逐日淨值檔，獨立重算。
# 不 import replib、不讀 rep_s154c 的 verify 程式、yearly_strict.csv、out_strict.json。只用標準函式庫。
# 執行：python3 -I -B c1_recalc.py
import csv, gzip, json, hashlib, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent
RS = HERE.parents[2]
NAV = RS / 'agents/rep_s154c/nav_strict_2006_10_20.csv.gz'
REP = RS / 'agents/rep_s154/nav_rep_2006_2026.csv.gz'
CAL = RS / 'data_official/calendar/tpex_scheduled_calendar_2008_2027.csv'
out = {}
def D(s): return dt.date.fromisoformat(s)

rows = list(csv.DictReader(gzip.open(NAV, 'rt')))
out['nav_sha256'] = hashlib.sha256(NAV.read_bytes()).hexdigest()
dates = [D(r['date']) for r in rows]
nav = [float(r['strict_nav']) for r in rows]
e50i = [float(r['e50_tr_index']) for r in rows]
e50m = [float(r['e50_per_1m']) for r in rows]

# ---------- 合理性：日期
chk = {}
chk['列數'] = len(rows)
chk['首日'] = str(dates[0]); chk['末日'] = str(dates[-1])
chk['首日淨值'] = nav[0]; chk['首日0050每百萬'] = e50m[0]
chk['日期嚴格遞增'] = all(a < b for a, b in zip(dates, dates[1:]))
chk['重複日期數'] = len(dates) - len(set(dates))
chk['週日列數'] = sum(d.weekday() == 6 for d in dates)
chk['週六列'] = [str(d) for d in dates if d.weekday() == 5]
chk['淨值非正或非有限'] = sum(not (v > 0) for v in nav)
gaps = [(str(a), str(b), (b - a).days) for a, b in zip(dates, dates[1:]) if (b - a).days > 5]
chk['間隔超過5日曆天'] = gaps
# e50_per_1m 與 e50_tr_index 是否同一條
chk['e50_per_1m對index最大相對差'] = max(abs(m / 1e6 - i / e50i[0]) / (i / e50i[0]) for m, i in zip(e50m, e50i))
# 0050 當日報酬為 0 的日子（可能是補值或真的平盤）
z = [str(dates[k]) for k in range(1, len(rows)) if e50i[k] == e50i[k - 1]]
chk['0050指數與前一日完全相同的日數'] = len(z); chk['其中前10'] = z[:10]
chk['2006年列數(含首日)'] = sum(d.year == 2006 for d in dates)
chk['2006年報酬日數(首日之後)'] = sum(d.year == 2006 for d in dates) - 1
# 對照 rep_s154 既有淨值檔的交易日與 0050 欄
rep = list(csv.DictReader(gzip.open(REP, 'rt')))
rd = {D(r['date']): r for r in rep}
rep_dates = sorted(d for d in rd if d >= dates[0])
chk['rep_s154同窗列數'] = len(rep_dates)
chk['只在嚴格版的日期'] = [str(d) for d in sorted(set(dates) - set(rep_dates))]
chk['只在rep_s154的日期'] = [str(d) for d in sorted(set(rep_dates) - set(dates))]
base = float(rd[dates[0]]['0050'])
dev = []
for d, m in zip(dates, e50m):
    if d in rd:
        a = float(rd[d]['0050']) / base; b = m / 1e6
        dev.append((abs(a / b - 1), str(d)))
chk['0050與rep_s154同窗正規化後最大相對差'] = max(dev)
chk['rep_s154的0050欄四捨五入到分→理論相對誤差上限約'] = 0.005 / base * 2
# 對照官方行事曆（櫃買公告排定開休市，2008 起；不含颱風臨時停市）
cal = {D(r['date']): r['scheduled_status'] for r in csv.DictReader(open(CAL, encoding='utf-8-sig'))}
sched_open = {d for d, s in cal.items() if s == 'open' and dates[0] <= d <= dates[-1]}
ds = {d for d in dates if d in cal}
chk['官方行事曆狀態種類'] = sorted(set(cal.values()))
chk['淨值檔有、行事曆排定休市'] = [str(d) for d in sorted(d for d in ds if cal[d] != 'open')]
chk['行事曆排定開市、淨值檔沒有(多為颱風停市)'] = [str(d) for d in sorted(sched_open - set(dates))]
# 2006-2007 無官方行事曆：只檢查平日缺口
wk = []
d = dates[0]
while d <= dt.date(2007, 12, 31):
    if d.weekday() < 5 and d not in set(dates): wk.append(str(d))
    d += dt.timedelta(days=1)
chk['2006-10-20～2007年底平日但無列(應為國定假日)'] = wk
out['合理性'] = chk

# ---------- 主數字
days = (dates[-1] - dates[0]).days
def cagr(a, b): return (b / a) ** (365.25 / days) - 1
def cagr365(a, b): return (b / a) ** (365.0 / days) - 1
def maxdd(v):
    pk = v[0]; pki = 0; best = (0.0, 0, 0)
    for i, x in enumerate(v):
        if x > pk: pk, pki = x, i
        dd = x / pk - 1
        if dd < best[0]: best = (dd, pki, i)
    dd, p, t = best
    rec = next((i for i in range(t, len(v)) if v[i] >= v[p]), None)
    return dict(maxdd=dd, peak=str(dates[p]), trough=str(dates[t]), recovered=(str(dates[rec]) if rec is not None else None))
main = dict(start=str(dates[0]), end=str(dates[-1]), 日曆天=days, 年數_365_25=days / 365.25,
            策略年化_365_25=cagr(nav[0], nav[-1]), 策略年化_365=cagr365(nav[0], nav[-1]),
            策略年化_252交易日=(nav[-1] / nav[0]) ** (252 / (len(nav) - 1)) - 1,
            策略期末=nav[-1], 策略回撤=maxdd(nav),
            e50年化_365_25=cagr(e50m[0], e50m[-1]), e50期末每百萬=e50m[-1], e50回撤=maxdd(e50m))
# 前五大回撤（各自獨立的高點區段），防止只對到一個
def episodes(v):
    eps = []; pk = v[0]; pki = 0; lo = v[0]; loi = 0
    for i, x in enumerate(v):
        if x >= pk:
            if lo < pk: eps.append((lo / pk - 1, str(dates[pki]), str(dates[loi]), str(dates[i])))
            pk, pki, lo, loi = x, i, x, i
        elif x < lo: lo, loi = x, i
    if lo < pk: eps.append((lo / pk - 1, str(dates[pki]), str(dates[loi]), None))
    return sorted(eps)[:5]
main['策略前五大回撤'] = episodes(nav); main['e50前五大回撤'] = episodes(e50m)
out['主數字'] = main

# ---------- 逐年：每年最後一個交易日收盤對上一年最後一個交易日收盤；2006 由首日（開張日）起算
yr = []
years = sorted(set(d.year for d in dates))
prev = 0
for y in years:
    idx = [i for i, d in enumerate(dates) if d.year == y]
    last = idx[-1]
    s = nav[last] / nav[prev] - 1; b = e50m[last] / e50m[prev] - 1; bi = e50i[last] / e50i[prev] - 1
    yr.append(dict(year=y, first_day=str(dates[idx[0]]), last_day=str(dates[last]), 報酬日數=last - prev,
                   strict=s, e0050=b, e0050_by_index=bi, diff=s - b, win=bool(s > b), nav_end=nav[last]))
    prev = last
out['逐年'] = yr
out['贏的年數'] = sum(r['win'] for r in yr); out['年數'] = len(yr)
out['輸的年度'] = [r['year'] for r in yr if not r['win']]
# 連乘回推檢查
p = 1.0
for r in yr: p *= 1 + r['strict']
out['逐年連乘對期末相對差'] = p * nav[0] / nav[-1] - 1

json.dump(out, open(HERE / 'c1_recalc_result.json', 'w'), ensure_ascii=False, indent=1)
with open(HERE / 'c1_yearly_mon.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['year', 'first_day', 'last_day', 'ret_days', 'strict', 'e0050', 'diff', 'win', 'nav_end'])
    for r in yr: w.writerow([r['year'], r['first_day'], r['last_day'], r['報酬日數'], repr(r['strict']), repr(r['e0050']), repr(r['diff']), r['win'], repr(r['nav_end'])])
print(json.dumps(out, ensure_ascii=False, indent=1))
