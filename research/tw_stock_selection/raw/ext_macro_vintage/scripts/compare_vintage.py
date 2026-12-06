# 比對：央行新聞稿初值（cbc_m1b_m2_vintage.csv，日平均）vs 本機 2026-12-05 修正值。
#   ※ 官方資料集 6024 說明：EF15M01＝日平均數、EF17M01＝月底數（與新聞稿最新月逐位相符可佐證）。
#     NEW-06 mlib／PREREG 把 EF17M01 標為「日平均」，實際是月底數（期底）。
# NEW-06 GAPUP 訊號：gap(L)−gap(L−3)>0 → 在場（L＝執行月−2）。只比訊號，不算任何報酬。
# 用法：python3 -I -B scripts/compare_vintage.py <research/tw_stock_selection 路徑>
import sys, os, csv, gzip, statistics as st, json
R = sys.argv[1]
V = os.path.join(R, 'raw/ext_macro_vintage')
def rev(fn):
    d = {}
    with gzip.open(os.path.join(R, 'raw/ext_macro/cbc/6024_貨幣總計數', fn), 'rt', encoding='utf-8-sig') as f:
        rd = csv.reader(f); h = [c.replace(' ', '') for c in next(rd)]
        i1 = h.index('貨幣總計數-Ｍ１Ｂ-年增率'); i2 = h.index('貨幣總計數-Ｍ２-年增率')
        for r in rd:
            try: d['%s-%s' % (r[0][:4], r[0][5:])] = (float(r[i1]), float(r[i2]))
            except ValueError: pass
    return d
AVG = rev('EF15M01.csv.gz')   # 日平均（修正值）
EOP = rev('EF17M01.csv.gz')   # 月底（修正值；NEW-06 實際使用）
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
                abs_mean=round(st.mean(a), 4), abs_median=round(q(a, .5), 4), abs_p90=round(q(a, .9), 4), abs_max=round(max(a), 4),
                n_abs_le_0_005=sum(x <= 0.0051 for x in a), n_abs_gt_0_05=sum(x > 0.05 for x in a), n_abs_gt_0_1=sum(x > 0.1 for x in a),
                n_abs_gt_0_2=sum(x > 0.2 for x in a), n_abs_gt_0_5=sum(x > 0.5 for x in a), n_abs_gt_1=sum(x > 1 for x in a))
g = lambda D, d: (D[d][0] - D[d][1]) if d in D else None
rows = []
for dm in sorted(INIT):
    if dm not in AVG: continue
    a1, a2, rd = INIT[dm]; b1, b2 = AVG[dm]; c1, c2 = EOP[dm]
    rows.append(dict(data_month=dm, release_date=rd, m1b_init=a1, m2_init=a2, gap_init=round(a1 - a2, 4),
                     m1b_rev_avg=b1, m2_rev_avg=b2, gap_rev_avg=round(b1 - b2, 5),
                     d_m1b=round(a1 - b1, 5), d_m2=round(a2 - b2, 5), d_gap=round((a1 - a2) - (b1 - b2), 5),
                     m1b_rev_eop=c1, m2_rev_eop=c2, gap_rev_eop=round(c1 - c2, 5), d_gap_vs_eop=round((a1 - a2) - (c1 - c2), 5)))
with open(os.path.join(V, 'cbc_init_vs_revised.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
S = {'說明': '初值＝央行金融情況新聞稿（日平均，2 位小數）；修正值＝本機 2026-12-05 抓的 EF15M01（日平均）與 EF17M01（月底）。d_*＝初值−修正值（日平均對日平均）。'}
S.update({k: desc([r[k] for r in rows]) for k in ('d_m1b', 'd_m2', 'd_gap', 'd_gap_vs_eop')})
byy = {}
for r in rows: byy.setdefault(r['data_month'][:4], []).append(r['d_gap'])
S['d_gap_by_year'] = {y: dict(n=len(v), mean=round(st.mean(v), 3), sd=round(st.pstdev(v), 3), abs_max=round(max(abs(x) for x in v), 3)) for y, v in sorted(byy.items())}
ex = list(csv.DictReader(open(os.path.join(R, 'agents/data_monitor/mon41/gapup_margins.csv'), encoding='utf-8')))
def mm(dm, k):
    y, m = int(dm[:4]), int(dm[5:]); m -= k
    while m <= 0: m += 12; y -= 1
    return '%04d-%02d' % (y, m)
out = []
sig = lambda x: None if x is None else int(x > 0)
for e in ex:
    L = e['data_month']; L3 = mm(L, 3)
    m_asrun = float(e['margin'])
    m_eop_chk = round(g(EOP, L) - g(EOP, L3), 4)
    m_avg = round(g(AVG, L) - g(AVG, L3), 4)
    a, b = g(INIT, L), g(INIT, L3)
    mA = None if a is None or b is None else round(a - b, 4)
    mB = None if a is None else round(a - g(AVG, L3), 4)
    rel = INIT[L][2] if L in INIT else ''
    o = dict(exec_date=e['exec_date'], period=e['period'], data_month=L, release_date_L=rel,
             released_before_exec=('' if not rel else int(rel < e['exec_date'])),
             margin_asrun_eop_rev=m_asrun, signal_asrun=int(e['signal']), margin_eop_recalc=m_eop_chk,
             margin_avg_rev=m_avg, signal_avg_rev=sig(m_avg),
             margin_init=mA, signal_init=sig(mA), margin_init_L_avgrev_L3=mB, signal_init_L_avgrev_L3=sig(mB))
    o['flip_init_vs_asrun'] = int(o['signal_init'] != o['signal_asrun'])
    o['flip_init_vs_avg_rev'] = int(o['signal_init'] != o['signal_avg_rev'])
    o['flip_avg_rev_vs_asrun'] = int(o['signal_avg_rev'] != o['signal_asrun'])
    o['flip_initL_vs_avg_rev'] = int(o['signal_init_L_avgrev_L3'] != o['signal_avg_rev'])
    out.append(o)
with open(os.path.join(V, 'gapup_signal_init_vs_revised.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
def flips(key, per=None):
    return [(o['exec_date'], o['period'], o['data_month'], o['margin_asrun_eop_rev'], o['margin_avg_rev'], o['margin_init'], o['signal_asrun'], o['signal_avg_rev'], o['signal_init'])
            for o in out if o[key] == 1 and (per is None or o['period'] == per)]
S['exec'] = dict(n=len(out), eop_recalc_maxdiff=max(abs(o['margin_eop_recalc'] - o['margin_asrun_eop_rev']) for o in out),
                 n_not_released_before_exec=sum(o['released_before_exec'] == 0 for o in out),
                 n_flip_init_vs_asrun=sum(o['flip_init_vs_asrun'] for o in out),
                 n_flip_init_vs_avg_rev=sum(o['flip_init_vs_avg_rev'] for o in out),
                 n_flip_avg_rev_vs_asrun=sum(o['flip_avg_rev_vs_asrun'] for o in out),
                 n_flip_initL_vs_avg_rev=sum(o['flip_initL_vs_avg_rev'] for o in out),
                 by_period={p: dict(n=sum(o['period'] == p for o in out), init_vs_asrun=sum(o['flip_init_vs_asrun'] for o in out if o['period'] == p),
                                    init_vs_avg_rev=sum(o['flip_init_vs_avg_rev'] for o in out if o['period'] == p),
                                    avg_rev_vs_asrun=sum(o['flip_avg_rev_vs_asrun'] for o in out if o['period'] == p)) for p in ('t0', 'train', 'valid')},
                 switches=dict(asrun=sum(1 for i in range(1, len(out)) if out[i]['signal_asrun'] != out[i - 1]['signal_asrun']),
                               avg_rev=sum(1 for i in range(1, len(out)) if out[i]['signal_avg_rev'] != out[i - 1]['signal_avg_rev']),
                               init=sum(1 for i in range(1, len(out)) if out[i]['signal_init'] != out[i - 1]['signal_init'])),
                 dmargin_init_minus_avg_rev=desc([o['margin_init'] - o['margin_avg_rev'] for o in out]),
                 dmargin_init_minus_asrun=desc([o['margin_init'] - o['margin_asrun_eop_rev'] for o in out]),
                 flips_init_vs_asrun=flips('flip_init_vs_asrun'), flips_init_vs_avg_rev=flips('flip_init_vs_avg_rev'),
                 flips_avg_rev_vs_asrun=flips('flip_avg_rev_vs_asrun'))
json.dump(S, open(os.path.join(V, 'compare_vintage_out.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in S.items() if k != 'exec'}, ensure_ascii=False))
print(json.dumps({k: v for k, v in S['exec'].items() if not k.startswith('flips')}, ensure_ascii=False))
for k in ('flips_init_vs_asrun', 'flips_init_vs_avg_rev', 'flips_avg_rev_vs_asrun'):
    print(k, len(S['exec'][k]))
    for x in S['exec'][k]: print('  ', x)
