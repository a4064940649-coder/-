#!/usr/bin/env python3
"""R2008-FULL 全期容量檢核（PREREG 3.6；只出比例、不輸出任何報酬、代號、名單）。只跑一次；CAPCHECK_FULL.json 已存在就拒跑。
  python3 -I -B capcheck_full.py         正式跑：36 格 × 20 條，全期 2008-01-02～2026-10-22 所有換股執行日
  python3 -I -B capcheck_full.py --dry   乾跑：同一引擎只跑 2 格 × 2 條，輸出到 scratchpad/r2008_full/dry，結構檢查後刪除
判定項（R2008 四之二處置規則；判定路徑 12 條逐條）：
  #3 整張可建比例：每個執行日 Σ實買 ÷ Σ目標（只含有名額、有開盤價、非開盤漲停的候選；r2008lib.cap_category），中位數 ≥ 60% 且 ≥ 60% 的日子占比 ≥ 2/3；
  #4 兩口徑（D-338）：r2008lib.held_ratios＋hold_pass，(A)、(B) 中位數都 ≥ 80%；
  #9（只 D1）：換股日底倉 B ≥ 一張 0050（原始收盤 × 1,000）的占比 ≥ 2/3。**只算 2020-10-26 以前（整股時代）的換股日**；之後可買零股，#9 不適用（PREREG 3.6）。
  #3 另分 2020-10-26 前後兩段報（只報告）。
寫法出處：agents/r2008_redo/capcheck.py（sha256 c148dd2af07f0f28deac3920e86fa56571866c00e01169659cdfe56207434ed0）的 one() 與 0050 原始收盤組法；
  本檔只保留判定三項與 #4b 的月數，不算 #1、#2、#5～#8、#11（R2008 已在開發窗報過；全期版只要 Q5 的判定比例）。"""
import sys, json, time, resource, gc, shutil
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import fulllib as F                                     # noqa: E402
R = F.R

DRY = '--dry' in sys.argv
OUTDIR = F.dry_dir('capcheck_full') if DRY else H
OUT = OUTDIR / ('CAPCHECK_FULL_dry.json' if DRY else 'CAPCHECK_FULL.json')
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
ODD = pd.Timestamp('2020-10-26')

if not DRY:
    F.gates()
    F.refuse_if_exists(OUT)
else:
    F.check_r2008_lock()
R.set_div('U1')
T = R.engine()
F.check_deps()
if not DRY:
    F.run_log_start('capcheck_full')
P, U = T.panel()
assert P.IDX[P.t0] == F.START and P.IDX[-1] == F.END
Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
IDX = P.IDX

e50 = pd.read_csv(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')['close']
early = []
for f in sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d['code'].astype(str) == '0050']
    if len(d):
        early.append(d)
e50e = pd.concat(early).assign(date=lambda x: pd.to_datetime(x['date'])).set_index('date')['close'].astype(float).sort_index()
E50RAW = pd.concat([e50e[e50e.index < pd.Timestamp('2015-01-05')], e50[e50.index >= pd.Timestamp('2015-01-05')]]).sort_index()
E50RAW = E50RAW[~E50RAW.index.duplicated(keep='last')].reindex(IDX).ffill()


def one(cell, cap, shift):
    d = cell.split('-')[3]
    rec = []

    def size(ctx):
        if R.cap_category(P, int(ctx.t), int(ctx.j), ctx.free) is None:
            rec.append((int(ctx.t), int(ctx.j), float(ctx.u)))
        return ctx.u
    r = R.run_cell(T, P, U, Z, cell, cap, shift, hooks=dict(size=size))
    lg = r.lg
    bought = {}
    for et, j, cst in zip(lg['ent_t'], lg['j'], lg['cost']):
        bought[(int(et), int(j))] = bought.get((int(et), int(j)), 0.0) + float(cst)
    su, sb, n_fail = {}, {}, {}
    for t, j, u in rec:
        su[t] = su.get(t, 0.0) + u; b = bought.get((t, j), 0.0); sb[t] = sb.get(t, 0.0) + b
        if b == 0:
            n_fail[t] = n_fail.get(t, 0) + 1
    ratio = np.array([sb[t] / su[t] for t in su if su[t] > 0])
    ratio_pre = np.array([sb[t] / su[t] for t in su if su[t] > 0 and IDX[t] < ODD]); ratio_post = np.array([sb[t] / su[t] for t in su if su[t] > 0 and IDX[t] >= ODD])
    hr = R.held_ratios(P, lg, r.S2['info'], n_fail)
    hp = R.hold_pass([a for a, _ in hr.values()], [b for _, b in hr.values()])
    out = {'#3_fill_ratio': dict(median=float(np.median(ratio)) if len(ratio) else None, share_ge60=float((ratio >= 0.6).mean()) if len(ratio) else None, n_days=int(len(ratio))),
           '#3_pass': bool(len(ratio) and np.median(ratio) >= 0.6 and (ratio >= 0.6).mean() >= 2 / 3),
           '#3_by_oddlot_era': {k: dict(median=float(np.median(v)) if len(v) else None, n_days=int(len(v))) for k, v in (('pre_2020_10_26', ratio_pre), ('from_2020_10_26', ratio_post))},
           '#4_held_over_nominal': dict(median=hp['median_A'], min=hp['min_A'], n=hp['n_A']),
           '#4b_in_list': dict(median=hp['median_B'], min=hp['min_B'], n=hp['n_B'], n_months_offlist_full_not_counted=hp['n_B_nan']),
           '#4a_pass': hp['pass_A'], '#4b_pass': hp['pass_B'], '#4_pass': hp['pass']}
    if d == 'D1':
        Bs = r.st['B'].reindex(IDX)
        ex = sorted(int(x['k']) + 1 for x in r.S2['info'] if int(x['k']) + 1 < P.T and IDX[int(x['k']) + 1] < ODD)
        okd = [float(Bs.iloc[t]) >= float(E50RAW.iloc[t]) * 1000 for t in ex if np.isfinite(E50RAW.iloc[t])]
        out['#9_e50_lot_share'] = float(np.mean(okd)) if okd else None
        out['#9_n_days_pre_oddlot'] = len(okd)
        out['#9_pass'] = bool(okd and np.mean(okd) >= 2 / 3)
    else:
        out['#9_pass'] = True
    del r; gc.collect()
    return out


cells = R.CELLS if not DRY else ['A1-B1-C3-D1', 'A3-B2-C1-D2']
paths = R.PATHS if not DRY else [(2e6, 0), (1e6, 1)]
res = dict(PREREG_sha256=F.PREREG_SHA, dry=DRY, div='DIV-U1', window=[str(F.START.date()), str(F.END.date())], definitions=__doc__,
           provenance={k: v for k, v in F.provenance().items()}, e50raw_sha256=F.sha(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv'), cells={})
jpk = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
for cell in cells:
    pv = {R.pkey(c, s): one(cell, c, s) for (c, s) in paths}
    jp = [k for k in jpk if k in pv]
    fail = [k for k in jp if not (pv[k]['#3_pass'] and pv[k]['#4_pass'] and pv[k]['#9_pass'])]
    res['cells'][cell] = dict(gid=R.GID[cell], paths=pv, capacity_unexecutable=bool(fail), failed_judge_paths=fail,
                              failed_by={k: [p for p in jp if not pv[p][f'{k}_pass']] for k in ('#3', '#4a', '#4b', '#9')},
                              note_100w_fail=[k for k in pv if k.startswith('100萬') and not (pv[k]['#3_pass'] and pv[k]['#4_pass'] and pv[k]['#9_pass'])])
    print(cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
flag = [c for c in res['cells'] if res['cells'][c]['capacity_unexecutable']]
res['summary'] = dict(n_flagged=len(flag), flagged=flag, flagged_by={k: [c for c in res['cells'] if res['cells'][c]['failed_by'][k]] for k in ('#3', '#4a', '#4b', '#9')},
                      flagged_D1=sum(c.endswith('D1') for c in flag), flagged_D2=sum(c.endswith('D2') for c in flag), all_36_flagged=(len(flag) == 36 and not DRY))
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUTDIR.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
if not DRY:
    F.run_log_end('capcheck_full', [OUT])
    print('wrote', OUT, res['summary'])
else:
    x = json.loads(OUT.read_text())
    assert set(x['cells']) == set(cells) and all(len(v['paths']) == len(paths) for v in x['cells'].values())
    assert '"nav' not in OUT.read_text() and '"cagr' not in OUT.read_text()
    print('summary', x['summary'])
    shutil.rmtree(OUTDIR, ignore_errors=True)
    print('dry ok (output removed)')
