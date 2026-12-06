import sys, os, json, gzip, io, re, itertools, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
REPO = '/home/user/-/'
TT = REPO + 'research/tw_stock_selection/raw/ext_taifex/tables/'
FX = '/home/user/jonatw/finlab-txd/data/raw/'
S = sys.argv[1]
cands = [l.rstrip('\n') for l in open(sys.argv[2]) if l.strip()]
out = open(sys.argv[3], 'w')

# ---------- references ----------
tx = pd.read_csv(TT + 'fut_daily_TX.csv.gz', dtype={'expiry': str}, parse_dates=['date'], low_memory=False)
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0)].copy()
tx = tx[tx.expiry.str.fullmatch(r'\d{6}')]
for c in ['open', 'high', 'low', 'close', 'settle', 'volume', 'oi']:
    tx[c] = pd.to_numeric(tx[c], errors='coerce')
tx = tx.sort_values(['date', 'expiry'])
near = tx.groupby('date').first()
key = tx.set_index(['date', 'expiry'])
dates = near.index
prev = pd.Series(dates[:-1], index=dates[1:])
def same_contract_prev(col):
    vals = []
    for d, e in zip(near.index, near.expiry):
        p = prev.get(d)
        if p is None:
            vals.append(np.nan); continue
        try:
            vals.append(key.at[(p, e), col])
        except KeyError:
            vals.append(np.nan)
    return pd.Series(vals, index=near.index, dtype=float)
pc = same_contract_prev('close'); ps = same_contract_prev('settle'); po = same_contract_prev('open')
R = {}
R['tx_cc'] = near.close / pc - 1
R['tx_ss'] = near.settle / ps - 1
R['tx_oo'] = near.open / po - 1
R['tx_oc'] = near.close / near.open - 1
R['tx_co'] = near.open / pc - 1
R['tx_so'] = near.open / ps - 1
R['tx_os'] = near.settle / near.open - 1
tw = pd.read_csv(FX + 'taiex_twii.csv', parse_dates=['date']).set_index('date').sort_index()
e5 = pd.read_csv(FX + 'etf_0050.csv', parse_dates=['date']).set_index('date').sort_index()['adj']
ALT = {'twii_cc': tw.close.pct_change(), 'twii_oc': tw.close / tw.open - 1, 'twii_co': tw.open / tw.close.shift() - 1,
       'e50_cc': e5.pct_change()}
LV = {}
for c in ['open', 'high', 'low', 'close', 'settle', 'volume', 'oi']:
    LV['tx_' + c] = near[c]
ds = pd.read_csv(TT + 'daily_summary.csv.gz', parse_dates=['date'], low_memory=False).set_index('date')
for c in ds.columns:
    if c.startswith('tx_near') or c == 'tx_near_month':
        continue
    v = pd.to_numeric(ds[c], errors='coerce')
    if v.notna().sum() > 50 and v.abs().max() > 0:
        LV['ds_' + c] = v
LV['basis_tx_twii'] = (near.close - tw.close).dropna()
LV['basis_settle_twii'] = (near.settle - tw.close).dropna()
for c in ['open', 'close']:
    LV['twii_' + c] = tw[c]  # for distinguishing
pcr2 = pd.read_csv(FX + 'taifex_pcr.csv', parse_dates=['date']).set_index('date')['pcr']
LV['pcr_finlab'] = pcr2
for f, cols in [('fut_daily_TMF.csv.gz', ['close'])]:
    pass

# ---------- date parsing ----------
DRE = re.compile(r'^(19|20)\d\d[-/]?[01]\d[-/]?[0-3]\d([ T].*)?$')
def todate(keys):
    ks = [str(k) for k in keys]
    ok = [bool(DRE.match(k)) for k in ks]
    if len(ks) == 0 or sum(ok) < 0.8 * len(ks):
        return None
    idx = pd.to_datetime([k[:10].replace('/', '-') if ('-' in k[:10] or '/' in k[:10]) else k[:8] for k in ks], errors='coerce',
                         format='mixed')
    return idx

def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

series = []  # (name, pd.Series)
undated = []
def add(name, idx, vals):
    if len(series) >= 300: return
    s = pd.Series(pd.to_numeric(pd.Series(vals), errors='coerce').values, index=idx)
    s = s[~s.index.isna()]
    s = s[~s.index.duplicated()].sort_index().dropna()
    if len(s) >= 20 and s.nunique() > 3:
        series.append((name, s))

def walk(o, path, depth=0):
    if depth > 12:
        return
    if isinstance(o, dict):
        ks = list(o.keys())
        if {'index', 'columns', 'data'} <= set(ks) and isinstance(o['data'], list):
            idx = todate(o['index'])
            if idx is not None:
                arr = o['data']
                for j, c in enumerate(o['columns']):
                    add(f'{path}.{c}', idx, [r[j] if isinstance(r, list) and j < len(r) else None for r in arr])
                return
        if len(ks) >= 20:
            idx = todate(ks)
            if idx is not None:
                vals = list(o.values())
                if sum(isnum(v) for v in vals) > 0.8 * len(vals):
                    add(path, idx, [v if isnum(v) else None for v in vals]); return
                if all(isinstance(v, dict) for v in vals[:50]):
                    sub = set()
                    for v in vals[:50]: sub |= set(v.keys())
                    for sk in sub:
                        add(f'{path}.{sk}', idx, [v.get(sk) if isinstance(v, dict) else None for v in vals])
                    return
                if all(isinstance(v, list) for v in vals[:50]):
                    L = max(len(v) for v in vals[:50])
                    for j in range(min(L, 20)):
                        add(f'{path}[{j}]', idx, [v[j] if isinstance(v, list) and len(v) > j and isnum(v[j]) else None for v in vals])
                    return
        # parallel lists with a date list
        dk = None
        for k in ks:
            v = o[k]
            if isinstance(v, list) and len(v) >= 20 and todate(v[:200]) is not None and all(isinstance(x, str) for x in v[:20]):
                dk = k; break
        if dk is not None:
            idx = todate(o[dk])
            if idx is not None:
                for k in ks:
                    v = o[k]
                    if k != dk and isinstance(v, list) and len(v) == len(idx):
                        add(f'{path}.{k}', idx, [x if isnum(x) else None for x in v])
        for k in ks:
            walk(o[k], f'{path}.{k}', depth + 1)
    elif isinstance(o, list):
        if len(o) >= 20 and all(isinstance(x, dict) for x in o[:20]):
            dk = None
            for k in o[0].keys():
                if str(k).lower() in ('date', 'd', 'dt', '日期', 'trade_date', 'day', 'exec_date', 'signal_date'):
                    dk = k; break
            if dk is not None:
                idx = todate([x.get(dk) for x in o])
                if idx is not None:
                    sub = set()
                    for x in o[:50]: sub |= set(x.keys())
                    for sk in sub:
                        if sk != dk:
                            add(f'{path}[].{sk}', idx, [x.get(sk) if isnum(x.get(sk)) else None for x in o])
                    return
        if len(o) >= 20 and all(isinstance(x, list) and len(x) >= 2 for x in o[:20]):
            idx = todate([x[0] for x in o])
            if idx is not None:
                for j in range(1, min(len(o[0]), 10)):
                    add(f'{path}[][{j}]', idx, [x[j] if len(x) > j and isnum(x[j]) else None for x in o])
                return
        if len(o) >= 100 and sum(isnum(x) for x in o[:200]) > 150:
            undated.append((path, len(o)))
            return
        for i, x in enumerate(o[:200]):
            walk(x, f'{path}[{i}]', depth + 1)

def from_df(df, prefix):
    df = df.copy()
    idx = None
    if not isinstance(df.index, pd.RangeIndex):
        idx = todate(df.index[:500].astype(str))
        if idx is not None:
            idx = todate(df.index.astype(str))
    dcol = None
    if idx is None:
        for c in df.columns:
            if str(c).lower() in ('date', 'd', 'dt', '日期', 'trade_date', 'unnamed: 0', 'index', 'day') or 'date' in str(c).lower():
                t = todate(df[c].astype(str).head(500))
                if t is not None:
                    dcol = c; idx = todate(df[c].astype(str)); break
    if idx is None:
        # numeric undated
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]) and len(df) >= 100:
                undated.append((f'{prefix}{c}', len(df)))
        return
    # long format? (date repeated) -> group by an id column
    if pd.Index(idx).duplicated().mean() > 0.3:
        idcols = [c for c in df.columns if c != dcol and not pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() < 200]
        if idcols:
            g = idcols[0]
            for gv, sub in df.groupby(g):
                si = pd.DatetimeIndex(idx)[df[g].values == gv]
                for c in sub.columns:
                    if c not in (dcol, g) and pd.api.types.is_numeric_dtype(sub[c]):
                        add(f'{prefix}{g}={gv}.{c}', si, sub[c].values)
        return
    for c in df.columns:
        if c == dcol: continue
        v = pd.to_numeric(df[c], errors='coerce')
        if v.notna().sum() >= 20:
            add(f'{prefix}{c}', idx, v.values)

def load(path):
    p = REPO + path
    if path.endswith('.parquet'):
        from_df(pd.read_parquet(p), ''); return
    if path.endswith('.npz') or path.endswith('.npy'):
        z = np.load(p, allow_pickle=False)
        items = z.items() if hasattr(z, 'items') else [('arr', z)]
        items = list(items)
        darr = None
        for k, a in items:
            if a.dtype.kind in 'MU' or (a.dtype.kind in 'iu' and a.ndim == 1 and a.size > 20 and 19000101 < a.min() < 21000101):
                t = todate(a.astype(str)[:200]) if a.dtype.kind != 'M' else 1
                if t is not None:
                    darr = pd.to_datetime(a.astype(str) if a.dtype.kind != 'M' else a, format='mixed', errors='coerce'); break
        for k, a in items:
            if a.dtype.kind not in 'fiu': continue
            if darr is not None and a.ndim >= 1 and a.shape[0] == len(darr):
                if a.ndim == 1: add(k, darr, a)
                elif a.ndim == 2:
                    for j in range(min(a.shape[1], 50)): add(f'{k}[:,{j}]', darr, a[:, j])
            elif darr is not None and a.ndim == 2 and a.shape[1] == len(darr):
                for j in range(min(a.shape[0], 50)): add(f'{k}[{j},:]', darr, a[j])
            else:
                undated.append((f'{k}{a.shape}', a.size))
        return
    op = gzip.open if path.endswith('.gz') else open
    with op(p, 'rb') as fh:
        raw = fh.read()
    base = path[:-3] if path.endswith('.gz') else path
    if base.endswith('.json'):
        try:
            walk(json.loads(raw.decode('utf-8', 'replace').replace('NaN', 'null').replace('-Infinity', 'null').replace('Infinity', 'null')), '$')
        except Exception as e:
            out.write(json.dumps({'file': path, 'error': 'json:' + str(e)[:80]}) + '\n')
    elif base.endswith('.jsonl'):
        rows = []
        for line in raw.decode('utf-8', 'replace').splitlines():
            try: rows.append(json.loads(line))
            except Exception: pass
        walk(rows, '$')
    elif base.endswith('.csv') or base.endswith('.tsv') or base.endswith('.txt'):
        try:
            df = pd.read_csv(io.BytesIO(raw), sep='\t' if base.endswith('.tsv') else ',', low_memory=False)
            from_df(df, '')
        except Exception as e:
            out.write(json.dumps({'file': path, 'error': 'csv:' + str(e)[:80]}) + '\n')


LVF = pd.DataFrame(LV).sort_index()
LVF = LVF[~LVF.index.duplicated()]
LVA = LVF.values; LVI = LVF.index; LVN = list(LVF.columns)
RF = pd.DataFrame(R); AF = pd.DataFrame(ALT)
def _align(s, F):
    s = s[~s.index.duplicated()]
    idx = s.index.intersection(F.index)
    return s.reindex(idx).values, F.reindex(idx).values
def fitmat(r, F):
    a, B = _align(r, F)
    res = {}
    for k in range(B.shape[1]):
        b = B[:, k]
        m = np.isfinite(a) & np.isfinite(b) & (np.abs(a) > 1e-10)
        if m.sum() < 20: continue
        aa, bb = a[m], b[m]
        if bb.std() == 0 or aa.std() == 0: continue
        beta = (aa @ bb) / (bb @ bb)
        rr = np.sqrt(np.mean((aa - beta * bb) ** 2)) / np.sqrt(np.mean(aa ** 2))
        res[F.columns[k]] = dict(n=int(m.sum()), beta=round(float(beta), 4), rel_rmse=round(float(rr), 4), corr=round(float(np.corrcoef(aa, bb)[0, 1]), 4))
    return res
def test_ret(r):
    fr = fitmat(r, RF)
    if not fr: return None
    k = min(fr, key=lambda x: fr[x]['rel_rmse']); best = fr[k]
    bc = max(v['corr'] for v in fr.values())
    if best['rel_rmse'] > 0.35 and bc < 0.85: return None
    fa = fitmat(r, AF)
    return dict(ref=k, **best, best_corr=bc, alt_best=min(v['rel_rmse'] for v in fa.values()) if fa else None,
                alt_corr=max(v['corr'] for v in fa.values()) if fa else None)
def test_level(s):
    a, B = _align(s, LVF)
    if len(a) < 15: return []
    A = a[:, None]
    nz = np.isfinite(B) & (np.abs(B) > 0) & np.isfinite(A)
    with np.errstate(all='ignore'):
        rd = np.abs(A - B) / np.abs(B)
    ok = (rd < 2e-3) & nz
    cnt = nz.sum(0); hit = ok.sum(0)
    out = []
    for k in np.where((cnt >= 15) & (hit > 0.8 * np.maximum(cnt, 1)))[0]:
        out.append((LVN[k], int(cnt[k]), round(float(hit[k] / cnt[k]), 3)))
    return out
def ret_of(s):
    s = s[s.index >= '1998-01-01']
    v = s.values
    if len(v) == 0: return s, 'empty'
    if (np.abs(v) < 0.5).mean() > 0.95 and np.median(np.abs(v)) < 0.05:
        return s, 'ret'
    if (v > 0).all():
        return s.pct_change().dropna(), 'nav'
    return s.diff().dropna(), 'diff'

from collections import OrderedDict
groups = OrderedDict()
for path in cands:
    groups.setdefault(os.path.dirname(path), []).append(path)
for gdir, paths in groups.items():
    allser = []
    rec = {'dir': gdir, 'files': [], 'flags': [], 'errors': []}
    for path in paths:
        series.clear(); undated.clear()
        try:
            load(path)
        except Exception as e:
            rec['errors'].append((path, str(e)[:100])); continue
        fn = os.path.basename(path)
        rec['files'].append((fn, len(series), undated[:6]))
        for name, s in series:
            allser.append((fn + '::' + name, s))
    series_ = allser
    rets = []
    for name, s in series_:
        lv = test_level(s)
        lv = [h for h in lv if not h[0].startswith('twii_')]
        if lv:
            rec['flags'].append(dict(kind='level', series=name, n=len(s), first=str(s.index[0].date()), last=str(s.index[-1].date()), hits=lv[:5]))
        r, how = ret_of(s)
        t = test_ret(r)
        if t and t['rel_rmse'] <= 0.35 and (t['alt_best'] is None or t['rel_rmse'] < 0.7 * t['alt_best']):
            rec['flags'].append(dict(kind='ret', series=name, how=how, nobs=len(s), **t))
        rets.append((name, r))
    fr = [(n, s) for n, s in series_ if re.search(r'frac|hedge|(^|[._|:])w($|[._|])|weight|_w$|pos', n.split('::')[-1], re.I) and s.abs().max() <= 3]
    if len(rets) <= 150 and not os.environ.get("NOPAIRS"):
        for (n1, r1), (n2, r2) in itertools.combinations(rets, 2):
            d = pd.concat([r1, r2], axis=1, join='inner').dropna()
            if len(d) < 20: continue
            dd = d.iloc[:, 0] - d.iloc[:, 1]
            if (dd.abs() > 1e-10).sum() < 20: continue
            t = test_ret(dd)
            if t and (t['best_corr'] >= 0.9 or (t['rel_rmse'] < 0.3 and (t['alt_best'] is None or t['rel_rmse'] < 0.7 * t['alt_best']))):
                rec['flags'].append(dict(kind='pairdiff', series=f'{n1} - {n2}', **t))
            if len(rets) > 60: continue
            for fn_, fs in fr:
                for lag in (0, 1):
                    f2 = fs.shift(lag).reindex(dd.index)
                    x = (dd / f2).where(f2.abs() > 0.02).dropna()
                    if len(x) < 20: continue
                    t = test_ret(x)
                    if t and t['best_corr'] >= 0.9:
                        rec['flags'].append(dict(kind='pairdiff_over_frac', series=f'({n1} - {n2}) / {fn_} lag{lag}', **t))
    else:
        rec['note'] = f'pairs skipped: {len(rets)} series'
    out.write(json.dumps(rec, ensure_ascii=False, default=str) + '\n'); out.flush()
