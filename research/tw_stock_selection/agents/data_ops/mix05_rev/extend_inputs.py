#!/usr/bin/env python3
"""MIX-05 前推要用的延伸檔（ERRATA MON-56 C1、MON-57 K1；D-433 ②）。原檔一律不改，另存到倉庫外。不連網、不算報酬、不讀 forward。
  panel     凍結面板快取（panel_cs.npz、innov.npz、e50_ohlc.csv，到 2026-10-30）原值照抄，接上官方日 K 到 --end。代號欄固定用原來的 1,222 檔。
            日 K 取 --tsd 的 data/universe/daily/<日>.csv（和 cslib.build_panel 同欄同規則）；另和 raw/tsd_extra/daily 逐格核對。
            自檢：同一套方法重做 2026-01-02～2026-10-30，要和原面板逐格相同；創新板旗標同樣重做核對。
  e50       0050 含息延伸檔＝e50_spliced.csv 原位元組＋其後每日一列（repr、LF）。值＝原始收盤 × 除權息事件累乘倍數（同 raw/e50_tr_official）。
            事件檔最後一日以後若上游出現 0050 新事件就停，不自行補。
  disposal  處置名單：--reg-commit 那個上游版本還原登記檔（雜湊須 448dd1dd…），再取 HEAD 版；登記版的列（市場、代號、公告、起、迄）須全在新版、且登記版最後公告日以前沒有多出來的列。
用法：python3 -I -B extend_inputs.py {panel|e50|disposal} --tsd <上游倉庫> --end 2026-12-31 --out <資料夾>
結束碼 0＝過；1＝不過（不留下可用的檔，差異印出來）；2＝資料還沒到 --end。"""
import argparse, collections, csv, gzip, hashlib, io, json, re, resource, subprocess, sys
from pathlib import Path
RS = Path(__file__).resolve().parents[3]
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
REG = {'panel_cs.npz': '77a6aeee7c54fcc5ea55667a51416be9a762d7b1336e3f35abdaf4dca0f37a5a', 'innov.npz': '940ce4b1268077ca46acb8ac74ebaf5c8edde77c8050ecf2f623e3aeaa9771e0',
       'e50_ohlc.csv': '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8'}
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'; OFF = RS / 'raw/e50_tr_official'
DISP_REG = '448dd1dda4b7992d25672ed6974138f2bc424240f058cf81bc25067411e93e8d'
COLMAP = dict(O='open', H='high', L='low', C='close', VOL='volume', AMT='amount', CHG='change'); INNOV = re.compile(r'-(KY)?創$')
ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['panel', 'e50', 'disposal']); ap.add_argument('--tsd', required=True); ap.add_argument('--end', default='2026-12-31')
ap.add_argument('--out', required=True); ap.add_argument('--cache', default=str(CACHE)); ap.add_argument('--reg-commit', default='2ac1c432c16412c32fd7da9727d7dfcacfb520a1'); a = ap.parse_args()
OUT = Path(a.out); OUT.mkdir(parents=True, exist_ok=True)
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*x): return subprocess.run(['git', '-c', 'gc.auto=0', '-C', a.tsd, *x], check=True, capture_output=True).stdout
def done(R, bad, rc=1):
    R['結論'] = '不過：' + '；'.join(bad) if bad else '過'; R['記憶體MB'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    print(json.dumps(R, ensure_ascii=False, indent=1)[:6000]); sys.exit(rc if bad else 0)
HEAD = git('rev-parse', 'HEAD').decode().strip()
R = dict(步驟=a.cmd, 上游提交=HEAD, 止日=a.end)
if a.cmd != 'disposal':
    DAYS = sorted(x.rsplit('/', 1)[1][:10] for x in git('ls-tree', '--name-only', 'HEAD', 'data/universe/daily/').decode().split() if re.search(r'/\d{4}-\d\d-\d\d\.csv$', x)); DAYS = [d for d in DAYS if d <= a.end]
    R['日K最後一日'] = DAYS[-1]
    if DAYS[-1] != a.end: done(R, [f'日 K 只到 {DAYS[-1]}'], 2)
day = lambda d: list(csv.DictReader(io.StringIO(git('show', f'HEAD:data/universe/daily/{d}.csv').decode('utf-8-sig'))))
def num(x):
    try: return float(x)
    except (TypeError, ValueError): return float('nan')


if a.cmd == 'disposal':
    K = lambda x: (x['market'], x['stock_id'], x['announce_date'], x['start_date'], x['end_date'])
    old = git('show', f'{a.reg_commit}:data/meta/disposal.csv'); new = git('show', 'HEAD:data/meta/disposal.csv'); zs = subprocess.run(['gzip', '-n'], input=old, capture_output=True).stdout
    if sha(zs) != DISP_REG: done(R, ['還原不出登記檔，雜湊不符'])
    ro, rn = [list(csv.DictReader(io.StringIO(b.decode('utf-8-sig')))) for b in (old, new)]; A, B = collections.Counter(map(K, ro)), collections.Counter(map(K, rn)); last = max(x['announce_date'] for x in ro)
    gone = sorted((A - B).elements()); late = sorted(k for k in (B - A).elements() if k[2] <= last); hist = [x for x in ro if x['announce_date'] <= '2026-10-22']; H = [x for x in rn if x['announce_date'] <= '2026-10-22']
    R.update(登記檔最後公告日=last, 登記列數=len(ro), 新檔列數=len(rn), 新增列=len(rn) - len(ro), 新增上市=sum(k[0] == 'twse' for k in (B - A).elements()), 新檔最後公告日=max(x['announce_date'] for x in rn),
             十月二十二日以前逐欄相同=hist == H, 十月二十二日以前列數=len(hist), 登記有新檔沒有=gone[:20], 登記期內多出=late[:20])
    if gone or late or hist != H: done(R, ['和登記內容不同'])
    z = subprocess.run(['gzip', '-n'], input=new, capture_output=True).stdout
    (OUT / 'disposal_registered.csv.gz').write_bytes(zs); (OUT / 'disposal.csv.gz').write_bytes(z); R['登記檔sha256'] = sha(zs); R['新檔sha256'] = sha(z); done(R, [])

if a.cmd == 'e50':
    raw = E50.read_bytes(); assert raw.endswith(b'\n') and b'\r' not in raw
    ev = list(csv.DictReader(open(OFF / 'etf_0050_events.csv', encoding='utf-8'))); off = {x['date']: x['adj'] for x in csv.DictReader(open(OFF / 'etf_0050_tr.csv', encoding='utf-8'))}
    cum = 1.0
    for x in ev: cum *= float(x['factor'])
    last = raw.decode().rstrip('\n').rsplit('\n', 1)[1][:10]; lastoff = max(off); evlast = ev[-1]['date']; R.update(原檔sha256=sha(raw), 原檔最後一日=last, 官方序列最後一日=lastoff, 最後一次除權息=evlast)
    hits = []                                                                     # 事件檔之後，上游除息與分割目錄有沒有 0050
    for sub in ('exright', 'etfsplit'):
        for p in git('ls-tree', '--name-only', 'HEAD', f'data/universe/{sub}/').decode().split():
            m = re.search(r'/(\d{4}-\d\d-\d\d)\.csv$', p)
            if m and evlast < m.group(1) <= a.end:
                hits += [f'{sub} {m.group(1)}' for x in csv.reader(io.StringIO(git('show', f'HEAD:{p}').decode('utf-8-sig'))) if '0050' in x]
    if hits: done(R, ['0050 有新事件，先更新 raw/e50_tr_official 再跑：' + '、'.join(hits)])
    add, dif, chg, prev = [], [], [], None
    for d in [d for d in DAYS if d > '2026-10-30']:
        x = next((r for r in day(d) if r['stock_id'] == '0050' and r['market'] == 'twse'), None); c = num(x['close']) if x else float('nan')
        if not c > 0: done(R, [f'{d} 沒有 0050 收盤，人工確認是不是停牌'])
        v = c * cum
        if d in off and off[d] != repr(v): dif.append((d, off[d], repr(v)))
        if prev and abs(num(x['change']) - (c - prev)) > 0.0051: chg.append((d, x['change'], c, prev))
        prev = c
        if d > last: add.append(f'{d},{v!r}\n')
    R.update(新增列數=len(add), 和官方序列不同=dif, 漲跌和前收對不上=chg, 接縫=dict(原檔末列=raw.decode().rstrip('\n').rsplit('\n', 1)[1], 官方同日=off.get(last)))
    if dif or chg: done(R, ['核對不符'])
    b = raw + ''.join(add).encode(); assert b[:len(raw)] == raw and sha(E50.read_bytes()) == R['原檔sha256']; f = OUT / f'e50_spliced_ext_{a.end}.csv'; f.write_bytes(b); R.update(輸出=str(f), 輸出sha256=sha(b), 末三列=add[-3:]); done(R, [])

import numpy as np, pandas as pd
C0 = Path(a.cache); src = {f: (C0 / f).read_bytes() for f in REG}
for f in REG:
    if sha(src[f]) != REG[f]: done(R, [f'{f} 和登記雜湊不同'])
z = np.load(C0 / 'panel_cs.npz', allow_pickle=False); zi = np.load(C0 / 'innov.npz', allow_pickle=False); idx = [str(x)[:10] for x in z['IDX']]; cols = z['COLS'].astype(str); ci = {c: j for j, c in enumerate(cols)}
KEYS = ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG'); new = [d for d in DAYS if d > idx[-1]]; chk = [d for d in DAYS if '2026-01-01' <= d <= idx[-1]]; todo = chk + new; N = len(cols)
B = {k: np.full((len(todo), N), np.nan) for k in KEYS}; MK = np.zeros((len(todo), N), np.int8); IN = np.zeros((len(todo), N), bool); names = dict(zip(zi['codes'].tolist(), zi['names'].tolist())); e5 = []; other = {}; tpexbars = collections.Counter()
for i, d in enumerate(todo):
    for r in day(d):
        s = r['stock_id']
        if s == '0050' and r['market'] == 'twse': e5.append((d, *[num(r[k]) for k in ('open', 'high', 'low', 'close')]))
        if not re.fullmatch(r'[1-9]\d{3}', s) or r['market'] not in ('twse', 'tpex'): continue
        if s not in ci:
            if r['market'] == 'twse' and d in new: other.setdefault(s, [r['name'].strip(), d])
            tpexbars[s] += 1; continue
        j = ci[s]
        for k, c in COLMAP.items(): B[k][i, j] = num(r[c])
        MK[i, j] = 1 if r['market'] == 'twse' else 2
        if INNOV.search(r['name'].strip()): IN[i, j] = True; names.setdefault(s, r['name'].strip())
n = len(chk); pos = [idx.index(d) for d in chk]; bad = []; diff = {}
for k in KEYS:
    x, y = z[k][pos], B[k][:n]; m = ~((x == y) | (np.isnan(x) & np.isnan(y))); diff[k] = [(chk[p], cols[q], float(x[p, q]), float(y[p, q])) for p, q in np.argwhere(m)]
m = z['MK'][pos] != MK[:n]; diff['MK'] = [(chk[p], cols[q], int(z['MK'][pos][p, q]), int(MK[p, q])) for p, q in np.argwhere(m)]
ni = zi['A'].shape[0]; keep = [t for t, p in enumerate(pos) if p < ni]; m = zi['A'][[pos[t] for t in keep]] != IN[keep]; diff['創新板'] = [(chk[keep[p]], cols[q]) for p, q in np.argwhere(m)]
R.update(原面板=[idx[0], idx[-1], len(idx), N], 重做核對=[chk[0], chk[-1], n], 重做後不同格數={k: len(v) for k, v in diff.items()}, 不同的格={k: v[:15] for k, v in diff.items() if v})
if any(diff.values()): bad.append('重做的舊日期和原面板不同')
g = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', *COLMAP.values()]) for f in sorted((RS / 'raw/tsd_extra/daily').glob('202[67]/*.parquet')) if f.stem >= '2026-11']); g['date'] = g['date'].astype(str).str[:10]
g = g[g['date'].isin(new) & g['code'].isin(ci) & g['market'].isin(['twse', 'tpex'])]; X = {k: np.full((len(new), N), np.nan) for k in KEYS}; XM = np.zeros((len(new), N), np.int8); di = {d: i for i, d in enumerate(new)}; p = g['date'].map(di).to_numpy(); q = g['code'].map(ci).to_numpy()
for k, c in COLMAP.items(): X[k][p, q] = pd.to_numeric(g[c], errors='coerce').to_numpy(float)
XM[p, q] = np.where(g['market'] == 'twse', 1, 2); par = {k: int((~((X[k] == B[k][n:]) | (np.isnan(X[k]) & np.isnan(B[k][n:])))).sum()) for k in KEYS}; par['MK'] = int((XM != MK[n:]).sum())
miss = sorted(set(new) - set(g['date'])); R.update(新增交易日=[len(new), new[0], new[-1]], 和倉庫月檔不同格數=par, 倉庫月檔缺的日子=miss)
if any(par.values()): bad.append('和 raw/tsd_extra/daily 不同')
R['面板外新上市代號'] = {s: dict(名稱=v[0], 首日=v[1], 今年在上市櫃的天數=tpexbars[s]) for s, v in sorted(other.items())}
lines = src['e50_ohlc.csv'].decode().rstrip('\n').split('\n'); have = {l[:10]: [float(v) for v in l.split(',')[1:]] for l in lines[1:]}; R['0050開高低收舊日期不同'] = [x[0] for x in e5 if x[0] in have and list(x[1:]) != have[x[0]]]
if R['0050開高低收舊日期不同']: bad.append('0050 開高低收舊日期不同')
if bad: done(R, bad)
arr = {k: np.vstack([z[k], B[k][n:]]) for k in KEYS}; F = np.concatenate([z['IDX'], np.array(new, 'datetime64[ns]')]); M2 = np.vstack([z['MK'], MK[n:]])
A2 = np.vstack([zi['A'], IN[[todo.index(d) for d in idx[ni:]] + list(range(n, len(todo)))]]); assert len(F) == len(A2) == len(M2) == len(idx) + len(new)
for k in KEYS: assert np.array_equal(arr[k][:len(idx)], z[k], equal_nan=True)
assert np.array_equal(M2[:len(idx)], z['MK']) and np.array_equal(A2[:ni], zi['A'])
np.savez_compressed(OUT / 'panel_cs.npz', IDX=F, COLS=z['COLS'], MK=M2, **arr); np.savez_compressed(OUT / 'innov.npz', A=A2, IDX=F, COLS=zi['COLS'], codes=np.array(list(names), dtype=str), names=np.array(list(names.values()), dtype=str))
(OUT / 'e50_ohlc.csv').write_bytes(src['e50_ohlc.csv'] + ''.join(f'{x[0]},{x[1]},{x[2]},{x[3]},{x[4]}\n' for x in e5 if x[0] not in have).encode())
w = np.load(OUT / 'panel_cs.npz', allow_pickle=False); assert all(np.array_equal(w[k][:len(idx)], z[k], equal_nan=(k != 'MK')) for k in (*KEYS, 'MK')) and np.array_equal(w['COLS'], z['COLS'])
assert {f: sha((C0 / f).read_bytes()) for f in REG} == REG
R.update(輸出=str(OUT), 輸出sha256={f: sha((OUT / f).read_bytes()) for f in REG}, 讀回核對='2026-10-30 以前每一格相同', 每日上市檔數=[int((M2[-1] == 1).sum()), int((z['MK'][-1] == 1).sum())]); done(R, [])
