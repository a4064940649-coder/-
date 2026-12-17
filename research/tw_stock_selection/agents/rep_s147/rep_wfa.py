# REP-S147 獨立重現：滾動推進（WFA／WFE）。依 S147 SPEC.txt A 節自行重寫，未讀 S147 程式碼。
import gzip, csv, json, os, datetime as dt
import numpy as np
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
rows = list(csv.reader(gzip.open(os.path.join(R, 'agents/s147_wfa_mc/out/cell_navs.csv.gz'), 'rt')))
cells = rows[0][1:]
dates = [r[0] for r in rows[1:]]
NAV = np.array([[float(x) for x in r[1:]] for r in rows[1:]])
D = [dt.date.fromisoformat(d) for d in dates]
def key(c):
    g, L, d = c.split('_'); return (int(g[1:]), int(L[1:]), int(d[1:]))
order = sorted(range(len(cells)), key=lambda i: key(cells[i]))   # 同分取 (g,L,D) 最小
CUR = cells.index('g10_L20_D10')
yend = {}
for i, d in enumerate(D): yend[d.year] = i          # 各年最後交易日
def cagr(v0, v1, i0, i1): return (v1 / v0) ** (365.25 / (D[i1] - D[i0]).days) - 1
def mdd(nav):
    nav = np.asarray(nav); return float((nav / np.maximum.accumulate(nav) - 1).min())

out = {}
# ---- 驗收：cell_navs 對 S46 results.json 的 main（45 格全查）----
s46 = json.load(open(os.path.join(R, 'agents/s46_momentum_gate_family/results.json')))['cells']
i18 = yend[2018]; iN = len(D) - 1
chk = []
for j, c in enumerate(cells):
    m = s46[c]['main']
    a = cagr(NAV[i18, j], NAV[iN, j], i18, iN); f = cagr(NAV[0, j], NAV[iN, j], 0, iN); dd = mdd(NAV[:, j])
    chk.append((c, a - m['since2019'], f - m['full'], dd - m['maxdd_full']))
out['s46_check_max_abs_diff_pp'] = {k: float(max(abs(x[i]) for x in chk) * 100) for i, k in [(1, 'since2019'), (2, 'full'), (3, 'maxdd_full')]}
out['s46_check_n_cells'] = len(chk)

# ---- 0050（同期對照、超額版）----
nv = list(csv.DictReader(gzip.open('/home/user/-/xq_scripts/site/navs_official.csv.gz', 'rt')))
assert [r['date'] for r in nv] == dates
E50 = np.array([float(r['0050']) for r in nv]); OFF = np.array([float(r['E0|W10_70']) for r in nv])

def run(name, windows):
    """windows: list of (train_first_year, train_last_year, test_year)"""
    oos_ret = []; sel = []; is_c = []; per = []; e50_is = []
    cur_ret = []; med_ret = []
    for (a, b, y) in windows:
        i0, i1 = yend[a - 1], yend[b]
        tr = np.array([cagr(NAV[i0, j], NAV[i1, j], i0, i1) for j in range(len(cells))])
        best = max(tr)
        j = [k for k in order if tr[k] == best][0]
        t0, t1 = yend[y - 1], yend[y]
        yr = NAV[t1] / NAV[t0] - 1
        rank = int((yr > yr[j]).sum()) + 1
        oos_ret.append(NAV[t0 + 1:t1 + 1, j] / NAV[t0:t1, j])
        cur_ret.append(NAV[t0 + 1:t1 + 1, CUR] / NAV[t0:t1, CUR])
        jm = int(np.argsort(yr, kind='stable')[len(cells) // 2])       # 該年報酬中位數那一格
        med_ret.append(NAV[t0 + 1:t1 + 1, jm] / NAV[t0:t1, jm])
        sel.append(cells[j]); is_c.append(float(tr[j])); e50_is.append(cagr(E50[i0], E50[i1], i0, i1))
        per.append(dict(test=y, train='%d-%d' % (a, b), cell=cells[j], is_cagr=float(tr[j]), oos_year=float(yr[j]),
                        cur_year=float(yr[CUR]), median_year=float(np.median(yr)), rank=rank,
                        cur_train_rank=int((tr > tr[CUR]).sum()) + 1, cur_train_cagr=float(tr[CUR]),
                        train_spread_top1_top5_pp=float((best - np.sort(tr)[-5]) * 100)))
    s0, s1 = yend[windows[0][2] - 1], yend[windows[-1][2]]
    def stat(rs):
        nav = np.concatenate([[1.0], np.cumprod(np.concatenate(rs))])
        return cagr(1.0, nav[-1], s0, s1), mdd(nav)
    oc, od = stat(oos_ret); cc, cd = stat(cur_ret); mc_, md_ = stat(med_ret)
    e50 = cagr(E50[s0], E50[s1], s0, s1); offc = cagr(OFF[s0], OFF[s1], s0, s1)
    ism = float(np.mean(is_c))
    res = dict(oos_cagr=oc, oos_mdd=od, is_mean=ism, wfe=oc / ism, n_windows=len(windows), n_distinct=len(set(sel)),
               n_current=sel.count('g10_L20_D10'), same_as_prev=sum(1 for k in range(1, len(sel)) if sel[k] == sel[k - 1]),
               mean_rank=float(np.mean([p['rank'] for p in per])), selected=sel, per_window=per,
               fixed_current=dict(cagr=cc, mdd=cd), median_cell=dict(cagr=mc_, mdd=md_),
               e0050=dict(cagr=e50, mdd=mdd(E50[s0:s1 + 1]), is_mean=float(np.mean(e50_is))),
               official=dict(cagr=offc, mdd=mdd(OFF[s0:s1 + 1])),
               excess_wfe=(oc - e50) / (ism - float(np.mean(e50_is))),
               # 複核者補充：不選格（固定現行格）的「WFE」— 顯示 WFE 有多少來自大盤而非選格
               wfe_fixed_current=cc / float(np.mean([p['cur_train_cagr'] for p in per])),
               wfe_0050=e50 / float(np.mean(e50_is)))
    out[name] = res

run('W3', [(y - 3, y - 1, y) for y in range(2019, 2027)])
run('W5', [(y - 5, y - 1, y) for y in range(2021, 2027)])
run('WX', [(2016, y - 1, y) for y in range(2019, 2027)])
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rep_wfa_results.json'), 'w'), ensure_ascii=False, indent=1)
print(out['s46_check_max_abs_diff_pp'])
for k in ['W3', 'W5', 'WX']:
    r = out[k]
    print(k, 'OOS %.4f%% MDD %.4f%% IS %.4f%% WFE %.4f | distinct %d/%d cur %d sameprev %d rank %.2f | xWFE %.3f | fixedcur %.2f%%/%.2f%% WFE %.3f | med %.2f%%/%.2f%% | 0050 %.2f%% WFE %.3f' % (
        r['oos_cagr'] * 100, r['oos_mdd'] * 100, r['is_mean'] * 100, r['wfe'], r['n_distinct'], r['n_windows'], r['n_current'], r['same_as_prev'],
        r['mean_rank'], r['excess_wfe'], r['fixed_current']['cagr'] * 100, r['fixed_current']['mdd'] * 100, r['wfe_fixed_current'],
        r['median_cell']['cagr'] * 100, r['median_cell']['mdd'] * 100, r['e0050']['cagr'] * 100, r['wfe_0050']))
    for p in r['per_window']: print('  ', p['test'], p['train'], p['cell'], '%.2f %.2f rank %d curtrainrank %d top1-top5 %.2fpp' % (p['is_cagr'] * 100, p['oos_year'] * 100, p['rank'], p['cur_train_rank'], p['train_spread_top1_top5_pp']))
