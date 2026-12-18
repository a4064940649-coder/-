#!/usr/bin/env python3
# MON C1 步驟 2：重算結果（c1_recalc_result.json）與 REP-S154C 三個檔逐格比對 → c1_diff_table.tsv。python3 -I -B c1_compare.py
import csv, json, ast
from pathlib import Path
HERE = Path(__file__).resolve().parent; S = HERE.parents[1] / 'rep_s154c'
M = json.load(open(HERE / 'c1_recalc_result.json')); my = {r['year']: r for r in M['逐年']}; mm = M['主數字']
rows = []
def add(src, item, theirs, mine, tol=0.0, note=''):
    if isinstance(theirs, (int, float)) and isinstance(mine, (int, float)) and not isinstance(theirs, bool):
        d = abs(theirs - mine); ok = d <= tol
    else:
        d = ''; ok = theirs == mine
    verdict = '注意（非差異）' if note == '注意' else ('相符' if ok else '不符')
    rows.append([src, item, repr(theirs), repr(mine), d if d == '' else '%.3g' % d, tol, verdict, note])
# --- yearly_strict.csv（原值，容許 1e-12）
Y = list(csv.DictReader(open(S / 'yearly_strict.csv')))
add('yearly_strict.csv', '列數', len(Y), len(my))
for r in Y:
    y = int(r['year']); m = my[y]
    add('yearly_strict.csv', '%d first_day' % y, r['first_day'], m['first_day'])
    add('yearly_strict.csv', '%d last_day' % y, r['last_day'], m['last_day'])
    add('yearly_strict.csv', '%d nav_end' % y, float(r['nav_end']), m['nav_end'], 1e-6)
    add('yearly_strict.csv', '%d strict' % y, float(r['strict']), m['strict'], 1e-12)
    add('yearly_strict.csv', '%d e0050' % y, float(r['e0050']), m['e0050'], 1e-12)
    add('yearly_strict.csv', '%d strict_minus_0050' % y, float(r['strict_minus_0050']), m['diff'], 1e-12)
    add('yearly_strict.csv', '%d strict_win' % y, r['strict_win'] == 'True', m['win'])
# --- out_strict.json
O = json.load(open(S / 'out_strict.json')); st = O['strict']
if isinstance(st, str): st = ast.literal_eval(st)
add('out_strict.json', 'strict.start', st['start'], mm['start']); add('out_strict.json', 'strict.end', st['end'], mm['end'])
add('out_strict.json', 'strict.days', st['days'], mm['日曆天']); add('out_strict.json', 'strict.n_rows', st['n_rows'], M['合理性']['列數'])
add('out_strict.json', 'strict.cagr', st['cagr'], mm['策略年化_365_25'], 1e-12)
add('out_strict.json', 'strict.dd.maxdd', st['dd']['maxdd'], mm['策略回撤']['maxdd'], 1e-12)
for k in ('peak', 'trough', 'recovered'): add('out_strict.json', 'strict.dd.' + k, st['dd'][k], mm['策略回撤'][k])
add('out_strict.json', 'strict.final', st['final'], mm['策略期末'], 1e-6)
add('out_strict.json', 'strict.years', st['years'], M['年數']); add('out_strict.json', 'strict.years_win', st['years_win'], M['贏的年數'])
add('out_strict.json', 'strict.years_lost', list(st['years_lost']), M['輸的年度'])
for r in st.get('yearly', []):
    y = int(r['year']); m = my[y]
    for k, mk in (('strat', 'strict'), ('strict', 'strict'), ('e0050', 'e0050')):
        if k in r: add('out_strict.json', 'strict.yearly %d %s' % (y, k), r[k], m[mk], 1e-12)
    if 'win' in r: add('out_strict.json', 'strict.yearly %d win' % y, r['win'], m['win'])
out_other = {'strict.counts': st.get('counts'), '頂層 acct2006_01_window／state_at_start': '另一版帳戶，不在嚴格版淨值檔內，未比（非本補件標的）'}
for k in st:
    if '0050' in k or 'e50' in k:
        v = st[k]
        if k.endswith('cagr') or k == 'cagr_0050': add('out_strict.json', 'strict.' + k, v, mm['e50年化_365_25'], 1e-12)
        elif isinstance(v, dict) and 'maxdd' in v:
            add('out_strict.json', 'strict.%s.maxdd' % k, v['maxdd'], mm['e50回撤']['maxdd'], 1e-12)
            for kk in ('peak', 'trough', 'recovered'): add('out_strict.json', 'strict.%s.%s' % (k, kk), v[kk], mm['e50回撤'][kk])
        elif isinstance(v, (int, float)) and v > 1e6: add('out_strict.json', 'strict.' + k, v, mm['e50期末每百萬'], 1e-6)
# --- 草稿 JSON（四捨五入到 2 位；Python round 對 100×原值）
Dj = json.load(open(S / 'longrun_yearly_strict_draft.json')); su = Dj['彙總']
def p2(x): return round(x * 100, 2)
add('draft.json 彙總', '年化%', su['年化%'], p2(mm['策略年化_365_25'])); add('draft.json 彙總', '最大回撤%', su['最大回撤%'], p2(mm['策略回撤']['maxdd']))
add('draft.json 彙總', '贏0050', su['贏0050'], '%d／%d' % (M['贏的年數'], M['年數'])); add('draft.json 彙總', '輸的年度', su['輸的年度'], M['輸的年度'])
add('draft.json 彙總', '期末值', su['期末值'], round(mm['策略期末'], 2)); add('draft.json 彙總', '0050年化%', su['0050年化%'], p2(mm['e50年化_365_25']))
add('draft.json 彙總', '0050最大回撤%', su['0050最大回撤%'], p2(mm['e50回撤']['maxdd']))
add('draft.json rows', '列數', len(Dj['rows']), 21)
for r in Dj['rows']:
    y = int(r['項目']); m = my[y]
    add('draft.json rows', '%d 現行策略' % y, r['現行策略'], p2(m['strict'])); add('draft.json rows', '%d 0050' % y, r['0050'], p2(m['e0050']))
    add('draft.json rows', '%d 贏0050' % y, r['贏0050'], '是' if m['win'] else '否'); add('draft.json rows', '%d 凍結規則版' % y, r['凍結規則版'], None)
    add('draft.json rows', '%d 區塊/單位' % y, (r['區塊'], r['單位']), ('逐年', '%'))
    exp = '2006-10-20 起' if y == 2006 else ('到 2026-10-22' if y == 2026 else '全年'); add('draft.json rows', '%d 期間' % y, r['期間'], exp)
    # 四捨五入邊界風險：原值距 .xx5 多近
    for nm, v in (('strict', m['strict']), ('e0050', m['e0050'])):
        frac = abs((v * 1e4) % 1 - 0.5)
        if frac < 0.02: add('四捨五入邊界', '%d %s 原值×100=%.6f' % (y, nm, v * 100), '距邊界', '%.4f' % frac, note='注意')
with open(HERE / 'c1_diff_table.tsv', 'w', newline='') as f:
    w = csv.writer(f, delimiter='\t'); w.writerow(['來源檔', '項目', 'REP-S154C 值', 'MON 重算值', '絕對差', '容許', '判定', '備註']); w.writerows(rows)
n = len(rows); bad = [r for r in rows if r[6] == '不符']
maxd = max((float(r[4]) for r in rows if r[4] != ''), default=0)
att = [r for r in rows if r[6].startswith('注意')]
summ = dict(比對格數=n - len(att), 相符=n - len(bad) - len(att), 不符=len(bad), 四捨五入邊界提醒=att, 最大數值差=maxd, 不符明細=bad, out_strict其他未比欄=out_other,
            各來源格數={s: sum(r[0] == s for r in rows) for s in sorted(set(r[0] for r in rows))})
json.dump(summ, open(HERE / 'c1_diff_summary.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(summ, ensure_ascii=False, indent=1))
