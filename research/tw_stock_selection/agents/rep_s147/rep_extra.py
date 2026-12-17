# REP-S147 補充檢查：(1) B4 對 S147 中間檔 trade_paths.npz 的依賴度——改用「持有期間線性攤提損益」（完全不用該檔）重算；
# (2) trades_E0.csv 對網站 trades.json 的筆數／損益核對。
import gzip, csv, json, os, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(os.path.join(HERE, '..', '..'))
nv = list(csv.DictReader(gzip.open('/home/user/-/xq_scripts/site/navs_official.csv.gz', 'rt')))
dates = [r['date'] for r in nv]; D = [dt.date.fromisoformat(d) for d in dates]; di = {d: i for i, d in enumerate(dates)}
N = np.array([float(r['E0|W10_70']) for r in nv]); E = np.array([float(r['0050']) for r in nv]); r = N[1:] / N[:-1] - 1; T = len(N)
i18 = max(i for i, d in enumerate(D) if d.year == 2018); y19 = (D[-1] - D[i18]).days / 365.25
TR = [t for t in csv.DictReader(open(os.path.join(R, 'agents/official_nav/out/trades_E0.csv'))) if t['why'] != 'open_end']
A = np.zeros((len(TR), T - 1))
for j, t in enumerate(TR):
    a, b = di[t['ent_date']], di[t['exit_date']]; cost = float(t['cost']); pnl = float(t['pnl'])
    A[j, a:b] = (pnl / (b - a)) / N[a:b] - np.diff(cost * (E[a:b + 1] / E[a] - 1)) / N[a:b]
def s19(rr):
    nav = np.concatenate([np.ones((rr.shape[0], 1)), np.cumprod(1 + rr, axis=1)], axis=1)
    return (nav[:, -1] / nav[:, i18]) ** (1 / y19) - 1, (nav / np.maximum.accumulate(nav, axis=1) - 1).min(axis=1)
base = s19(r[None, :])[0][0]; rng = np.random.default_rng(914720); res = []; dd = []
for c0 in range(0, 10000, 500):
    M = np.zeros((500, len(TR)))
    for i in range(500): M[i, rng.choice(len(TR), 38, replace=False)] = 1
    a, b = s19(r[None, :] - M @ A); res.append(a); dd.append(b)
res = np.concatenate(res); dd = np.concatenate(dd)
out = dict(linear_path_B4=dict(since2019_p5_50_95=[float(x) for x in np.percentile(res, [5, 50, 95])], d_median_pp=float((np.median(res) - base) * 100),
                               mdd_median=float(np.median(dd)), mdd_deep_p95=float(np.percentile(dd, 5)),
                               drop_all=float(s19((r - A.sum(0))[None, :])[0][0])))
try:
    tj = json.load(open('/home/user/-/xq_scripts/site/data/trades.json'))
    def walk(o, p=''):
        if isinstance(o, list) and o and isinstance(o[0], dict): yield p, o
        elif isinstance(o, dict):
            for k, v in o.items(): yield from walk(v, p + '/' + str(k))
    out['trades_json'] = {p: dict(n=len(l), keys=sorted(l[0].keys())[:20]) for p, l in walk(tj)}
    out['trades_json_top'] = {k: (v if not isinstance(v, (list, dict)) else type(v).__name__) for k, v in tj.items()} if isinstance(tj, dict) else 'list'
except Exception as e: out['trades_json'] = repr(e)
json.dump(out, open(os.path.join(HERE, 'rep_extra_results.json'), 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1)[:3000])
