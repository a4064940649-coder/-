# 比對：央行初值（cbc_m1b_m2_vintage.csv）vs 本機 2026-12-05 修正值（EF17M01 日平均）；
# NEW-06 GAPUP 各執行日訊號（gap(L)−gap(L−3)>0 → 在場）在初值下是否翻轉。只比訊號，不算任何報酬。
# 用法：python3 -I -B scripts/compare_vintage.py <倉庫 research/tw_stock_selection 路徑>
import sys, os, csv, gzip, statistics as st, json
R = sys.argv[1]
V = os.path.join(R, 'raw/ext_macro_vintage')
def rev(fn):
    d = {}
    with gzip.open(os.path.join(R, 'raw/ext_macro/cbc/6024_貨幣總計數', fn), 'rt', encoding='utf-8-sig') as f:
        rd = csv.reader(f); h = next(rd)
        i1 = h.index('貨幣總計數-Ｍ１Ｂ-年增率'); i2 = h.index('貨幣總計數-Ｍ２-年增率')
        for r in rd:
            try: d['%s-%s' % (r[0][:4], r[0][5:])] = (float(r[i1]), float(r[i2]))
            except ValueError: pass
    return d
REV = rev('EF17M01.csv.gz')
INIT = {}
for r in csv.DictReader(open(os.path.join(V, 'cbc_m1b_m2_vintage.csv'), encoding='utf-8')):
    if r['口徑'] == '日平均' and r['m1b_yoy'] and r['m2_yoy']:
        INIT[r['data_month']] = (float(r['m1b_yoy']), float(r['m2_yoy']), r['release_date'])
def q(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p; lo = int(k); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)
def desc(xs):
    a = [abs(x) for x in xs]
    return dict(n=len(xs), mean=round(st.mean(xs), 4), sd=round(st.pstdev(xs), 4), min=round(min(xs), 4), p05=round(q(xs, .05), 4),
                median=round(q(xs, .5), 4), p95=round(q(xs, .95), 4), max=round(max(xs), 4),
                abs_mean=round(st.mean(a), 4), abs_p90=round(q(a, .9), 4), abs_max=round(max(a), 4),
                n_abs_gt_0_01=sum(x > 0.0101 for x in a), n_abs_gt_0_05=sum(x > 0.05 for x in a), n_abs_gt_0_1=sum(x > 0.1 for x in a),
                n_abs_gt_0_2=sum(x > 0.2 for x in a), n_abs_gt_0_5=sum(x > 0.5 for x in a))
rows = []
for dm in sorted(INIT):
    if dm not in REV: continue
    a1, a2, rd = INIT[dm]; b1, b2 = REV[dm]
    rows.append(dict(data_month=dm, release_date=rd, m1b_init=a1, m1b_rev=b1, d_m1b=round(a1 - b1, 5), m2_init=a2, m2_rev=b2, d_m2=round(a2 - b2, 5),
                     gap_init=round(a1 - a2, 5), gap_rev=round(b1 - b2, 5), d_gap=round((a1 - a2) - (b1 - b2), 5)))
with open(os.path.join(V, 'cbc_init_vs_revised.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
S = {k: desc([r[k] for r in rows]) for k in ('d_m1b', 'd_m2', 'd_gap')}
# 年度別 d_gap
byy = {}
for r in rows: byy.setdefault(r['data_month'][:4], []).append(r['d_gap'])
S['d_gap_by_year'] = {y: dict(n=len(v), mean=round(st.mean(v), 3), abs_max=round(max(abs(x) for x in v), 3)) for y, v in sorted(byy.items())}
# 執行日
ex = list(csv.DictReader(open(os.path.join(R, 'agents/data_monitor/mon41/gapup_margins.csv'), encoding='utf-8')))
def mm(dm, k):
    y, m = int(dm[:4]), int(dm[5:]); m -= k
    while m <= 0: m += 12; y -= 1
    return '%04d-%02d' % (y, m)
out = []
for e in ex:
    L = e['data_month']; L3 = mm(L, 3)
    m_rev = float(e['margin']); s_rev = int(e['signal'])
    gi = lambda d: INIT[d][0] - INIT[d][1] if d in INIT else None
    gr = lambda d: REV[d][0] - REV[d][1] if d in REV else None
    a, b = gi(L), gi(L3)
    mA = None if a is None or b is None else round(a - b, 4)
    mB = None if a is None or gr(L3) is None else round(a - gr(L3), 4)
    rel = INIT[L][2] if L in INIT else ''
    out.append(dict(exec_date=e['exec_date'], period=e['period'], data_month=L, release_date_L=rel,
                    released_before_exec=('' if not rel else int(rel < e['exec_date'])),
                    margin_rev=m_rev, signal_rev=s_rev,
                    margin_init_both=mA, signal_init_both=(None if mA is None else int(mA > 0)),
                    margin_init_L_rev_L3=mB, signal_init_L_rev_L3=(None if mB is None else int(mB > 0))))
for o in out:
    o['flip_init_both'] = '' if o['signal_init_both'] is None else int(o['signal_init_both'] != o['signal_rev'])
    o['flip_init_L_rev_L3'] = '' if o['signal_init_L_rev_L3'] is None else int(o['signal_init_L_rev_L3'] != o['signal_rev'])
with open(os.path.join(V, 'gapup_signal_init_vs_revised.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
S['exec'] = dict(n=len(out), n_cov_both=sum(o['signal_init_both'] is not None for o in out),
                 n_flip_both=sum(o['flip_init_both'] == 1 for o in out), n_flip_LrevL3=sum(o['flip_init_L_rev_L3'] == 1 for o in out),
                 n_not_released_before_exec=sum(o['released_before_exec'] == 0 for o in out),
                 flips_both=[(o['exec_date'], o['data_month'], o['margin_rev'], o['margin_init_both'], o['signal_rev'], o['signal_init_both']) for o in out if o['flip_init_both'] == 1],
                 flips_LrevL3=[(o['exec_date'], o['data_month'], o['margin_rev'], o['margin_init_L_rev_L3']) for o in out if o['flip_init_L_rev_L3'] == 1],
                 dmargin=desc([o['margin_init_both'] - o['margin_rev'] for o in out if o['margin_init_both'] is not None]))
json.dump(S, open(os.path.join(V, 'compare_vintage_out.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(S, ensure_ascii=False, indent=1))
