#!/usr/bin/env python3
"""R2008-FULL 全期容量檢核（PREREG v3 3.6；只出比例、次數、金額分布；**不輸出任何報酬、淨值、代號、名單**）。只跑一次；CAPCHECK_FULL.json 已存在就拒跑。
  python3 -I -B capcheck_full.py         正式跑：36 格 × 20 條，全期 2008-01-02～2026-10-22 所有換股執行日
                                         → CAPCHECK_FULL.json、CAPCHECK_FULL.sha256、series/capcheck_full_e50raw.csv（三檔都記入 RUN_LOG；MON C1）
  python3 -I -B capcheck_full.py --dry   乾跑：同一引擎只跑 2 格 × 2 條，輸出到 scratchpad/r2008_full/dry，結構檢查後刪除
寫法出處：agents/r2008_redo/capcheck.py（sha256 c148dd2af07f0f28deac3920e86fa56571866c00e01169659cdfe56207434ed0）的 one()；各項定義照該檔檔頭 #1～#11，只改期間與分段。
分段（D-379）：
  era＝整股時代 pre_2020_10_26（執行日 < 2020-10-26）、零股時代 from_2020_10_26；邊界與引擎相同（fulllib.ODD；cslib.ODD_DATE，執行時核對）。
  seg3＝y2008_2012、y2013_2018、y2019_2026（曆年；只報告）。
判定項（R2008 四之二處置規則；判定路徑 12 條逐條；**判定一律用全期合併**）：
  #3 整張可建比例：每個執行日 Σ實買 ÷ Σ目標（只含有名額、有開盤價、非開盤漲停的候選；r2008lib.cap_category）；過關＝全期中位數 ≥ 60% 且 ≥60% 的日數占比 ≥ 2/3。
     全期、era 兩段、seg3 三段各報中位數、最小值、≥60% 日數占比、日數（D-379 (三)(四)）。
  #4 兩口徑（D-338）：r2008lib.held_ratios＋hold_pass，(A)、(B) 全期中位數都 ≥ 80%。全期、era 兩段（D-379 (一)）、seg3 三段各報兩口徑中位數、最小值、月數。
  #9（只 D1）：換股執行日底倉 B ≥ 一張 0050（原始收盤 × 1,000）的占比 ≥ 2/3。**只算 2020-10-26 以前的換股日**（總監裁定（甲））；之後可買零股，不適用；
     沒有任何可算的換股日 → 不過。0050 原始收盤 2015-01-05 前用 raw/tsd_extra_new/7e6e6ed4/daily_early（D-330 ③，D-379 (五) 沿用），之後用 e50_ohlc.csv。
  加註（MON F3）：判定路徑中，整股時代那一段單獨看 #3（中位數 ≥ 60% 且占比 ≥ 2/3）或 #4（兩口徑中位數 ≥ 80%）不過、但全期合併過關者，
     列於 note_pre_era_alone_fail；零股時代那一段單獨看不過、但全期過關者列於 note_post_era_alone_fail（MON CAP-FULL 第四節 1：零股時代仍有 5% 成交值上限，兩個方向都揭露）。只揭露，不改旗標。
只報告（D-379 (二)；全期，另依 seg3、era 分段者如下）：
  #1 每檔目標金額（全期）；#2 一張的金額（全期）；#5 成交值 < 1,000 萬的名額占比（全期、seg3、era）；
  #6 參與率：實買金額超過當日成交值 1%、0.34% 的金額占比（全期、seg3、era；**含 2019 年以後**）；
  #7 開盤漲停不買、跌停順延（全期；2008 年第四季另列）；#8 處置股命中次數；#11 最低手續費筆數。
  #E50≈0（D-384 ①；定義照 MON CAP-FULL_mon.md 第五節）：換股執行日收盤，0050 市值低於淨值 1% 的日數 ÷ 執行日數；判定路徑逐條報（定義對象為 D2 格，D1 格同欄照列）。
     0050 市值取 account 掛勾在次一交易日開盤拿到的「前一天收盤 v50」（掛勾只記錄、回傳 None，不改行為）；淨值取引擎淨值當日收盤。全期、era、seg3 分段。
  註（D-384 ③）：引擎的 0050 在任何時期都是連續金額，沒有整張限制；#9 是另外的檢查，不影響淨值。零股時代引擎仍有單筆 ≤ 當日成交值 5% 的上限，不是一定買得滿。
處置：任一判定路徑 #3、#4、#9 不過 → 該格標「容量不可執行」（Q5 不過）；100 萬不過只加註；150 萬只報告。
  **36 格全部被標時不停止**（總監裁定（乙））：照常輸出 36 格，summary.all_36_flagged 只記錄；full.py 照算照列，TOP 記「無」。
0050 早期日 K 的核對（MON C3、D-379 (五)）：檔案清單雜湊須＝R2008 記錄值 847b6811…；組出序列截至 2018-12-28、照 R2008 格式輸出的雜湊須＝dcf0722d…；不符即拒跑。"""
import sys, json, time, resource, gc, shutil, io, hashlib
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import fulllib as F                                     # noqa: E402
R = F.R

DRY = '--dry' in sys.argv
OUTDIR = F.dry_dir('capcheck_full') if DRY else H
OUT = OUTDIR / ('CAPCHECK_FULL_dry.json' if DRY else 'CAPCHECK_FULL.json')
OUTS = OUTDIR / ('CAPCHECK_FULL_dry.sha256' if DRY else 'CAPCHECK_FULL.sha256')
SER = OUTDIR / 'series'
E50F = SER / 'capcheck_full_e50raw.csv'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
ODD = F.ODD

if not DRY:
    F.gates()
    F.refuse_if_exists(OUT, OUTS, E50F)
else:
    F.check_r2008_lock()
R.set_div('U1')
T = R.engine()
ODD_ENGINE = F.check_odd_engine()
DEPS_SHA = F.check_deps()
P, U = T.panel()
assert P.IDX[P.t0] == F.START and P.IDX[-1] == F.END
IDX = P.IDX

# 0050 原始收盤（#9）與核對（C3）——在任何引擎迴圈之前
E50_OHLC = R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv'
EARLY_FILES = sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet'))
early_list_sha = hashlib.sha256('\n'.join(f'{F.sha(f)}  {f.relative_to(R.RS)}' for f in EARLY_FILES).encode()).hexdigest()
if early_list_sha != F.R2008_EARLY_LIST_SHA:
    raise F.Refuse(f'0050 早期日 K 檔案清單雜湊 {early_list_sha[:12]}… 與 R2008 記錄值 847b68112caf… 不符')
e50 = pd.read_csv(E50_OHLC, parse_dates=['date']).set_index('date')['close']
early = []
for f in EARLY_FILES:
    d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d['code'].astype(str) == '0050']
    if len(d):
        early.append(d)
e50e = pd.concat(early).assign(date=lambda x: pd.to_datetime(x['date'])).set_index('date')['close'].astype(float).sort_index()
E50RAW = pd.concat([e50e[e50e.index < pd.Timestamp('2015-01-05')], e50[e50.index >= pd.Timestamp('2015-01-05')]]).sort_index()
E50RAW = E50RAW[~E50RAW.index.duplicated(keep='last')].reindex(IDX).ffill()
_b = io.StringIO(); pd.DataFrame({'close': E50RAW.loc[:pd.Timestamp('2018-12-28')]}).to_csv(_b, float_format='%.4f')
e50_dev_sha = hashlib.sha256(_b.getvalue().encode()).hexdigest()
if e50_dev_sha != F.R2008_E50RAW_SHA:
    raise F.Refuse(f'0050 原始收盤截至 2018-12-28 的序列雜湊 {e50_dev_sha[:12]}… 與 R2008 記錄值 dcf0722dbb57… 不符')
OUTDIR.mkdir(parents=True, exist_ok=True); SER.mkdir(parents=True, exist_ok=True)
pd.DataFrame({'close': E50RAW}).to_csv(E50F, float_format='%.4f')
HASHES = dict(e50raw_series_file='series/capcheck_full_e50raw.csv', e50raw_series_sha256=F.sha(E50F), e50raw_to_2018_12_28_sha256=e50_dev_sha,
              early_daily_files_sha256_of_list=early_list_sha, n_early_files=len(EARLY_FILES), e50_ohlc_sha256=F.sha(E50_OHLC),
              disposal_sha256=F.sha(R.AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv'), R2008_DEPS_sha256=DEPS_SHA)
if not DRY:
    F.run_log_start('capcheck_full')

Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
disp = pd.read_csv(R.AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv', dtype={'code': str}, parse_dates=['start', 'end'])
DISP = {}
for c, a, b in zip(disp['code'], disp['start'], disp['end']):
    DISP.setdefault(c, []).append((a, b))


def in_disp(code, d):
    return any(a <= d <= b for a, b in DISP.get(code, ()))


def seg_of_dates(dates):
    """回傳 {段名: 布林遮罩}：all、era 兩段、seg3 三段。"""
    d = pd.DatetimeIndex(dates)
    m = {'all': np.ones(len(d), bool), 'pre_2020_10_26': np.asarray(d < ODD), 'from_2020_10_26': np.asarray(d >= ODD)}
    for k, a, b in F.CAP_SEGS3:
        m[k] = np.asarray((d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b)))
    return m


def r3_stats(s):
    s = np.asarray(s, float)
    return dict(median=float(np.median(s)) if len(s) else None, min=float(s.min()) if len(s) else None,
                share_ge60=float((s >= 0.6).mean()) if len(s) else None, n_days=int(len(s)))


def r3_pass(x):
    return bool(x['n_days'] and x['median'] >= 0.6 and x['share_ge60'] >= 2 / 3)


def one(cell, cap, shift):
    d = cell.split('-')[3]
    sw = R.D_SATW[d]
    rec = []
    skip = dict(noslot=0, noopen=0, limup=0)
    flag_first, flag_days = {}, {}
    v50c = {}                                           # t → 第 t 日收盤 0050 市值（#E50≈0）

    def size(ctx):
        t, j = int(ctx.t), int(ctx.j)
        cat = R.cap_category(P, t, j, ctx.free)
        if cat is not None:
            skip[cat] += 1; return ctx.u
        rec.append((t, j, float(ctx.u)))
        return ctx.u

    def account(ctx):
        v50c[int(ctx.t) - 1] = float(ctx.v50)
        for j, p in ctx.pos.items():
            if p['flag']:
                key = (int(j), int(p['e']))
                flag_first.setdefault(key, int(ctx.t)); flag_days[key] = flag_days.get(key, 0) + 1
        return None

    r = R.run_cell(T, P, U, Z, cell, cap, shift, hooks=dict(size=size, account=account))
    lg = r.lg
    bought = {}
    for et, j, cst in zip(lg['ent_t'], lg['j'], lg['cost']):
        bought[(int(et), int(j))] = bought.get((int(et), int(j)), 0.0) + float(cst)
    n_tgt = {int(x['k']) + 1: int(x['n_tgt']) for x in r.S2['info']}
    Bs = r.st['B']
    Bser = (Bs if isinstance(Bs, pd.Series) else pd.Series(np.asarray(Bs, float)[-len(IDX):], index=IDX[-len(np.asarray(Bs)):])).reindex(IDX)
    rows = pd.DataFrame(rec, columns=['t', 'j', 'u'])
    rows = rows[rows['t'] <= P.T - 1]
    if not len(rows):
        del r; gc.collect()
        return {'#3_pass': False, '#4_pass': False, '#4a_pass': False, '#4b_pass': False, '#9_pass': d != 'D1', 'n_buy_attempts': 0, 'excluded_from_3': dict(skip)}
    rows['bought'] = [bought.get((t, j), 0.0) for t, j in zip(rows['t'], rows['j'])]
    rows['date'] = IDX[rows['t'].to_numpy()]
    rows['code'] = [str(P.COLS[j]) for j in rows['j']]
    rows['C'] = P.C[rows['t'].to_numpy(), rows['j'].to_numpy()]
    rows['O'] = P.O[rows['t'].to_numpy(), rows['j'].to_numpy()]
    rows['AMT'] = P.AMT[rows['t'].to_numpy(), rows['j'].to_numpy()]
    g = rows.groupby('t')
    day = pd.DataFrame(dict(u=g['u'].mean(), su=g['u'].sum(), sb=g['bought'].sum()))
    day = day[day['su'] > 0]
    day['ratio'] = day['sb'] / day['su']
    day['date'] = IDX[day.index.to_numpy()]
    bc = cap * sw / 10.0
    lot = rows['O'] * 1000.0
    nl = np.floor(bc / lot); capl = np.floor(0.05 * rows['AMT'] / lot)
    nl = np.minimum(nl, np.where(np.isfinite(capl), capl, 0)); nl = np.where(np.isfinite(nl), nl, 0)
    rows['c_ratio'] = nl * lot / bc
    cday = rows.groupby('t')['c_ratio'].mean()
    dm = seg_of_dates(day['date'])
    r3 = {k: r3_stats(day['ratio'].to_numpy()[m]) for k, m in dm.items()}
    n_fail = rows[rows['bought'] == 0].groupby('t').size().to_dict()
    hr = R.held_ratios(P, lg, r.S2['info'], n_fail)
    ht = sorted(hr)
    hm = seg_of_dates(IDX[np.asarray(ht, int)]) if ht else {k: np.zeros(0, bool) for k in dm}
    r4 = {}
    for k, m in hm.items():
        sel = [t for t, z in zip(ht, m) if z]
        hp_k = R.hold_pass([hr[t][0] for t in sel], [hr[t][1] for t in sel])
        r4[k] = dict(A=dict(median=hp_k['median_A'], min=hp_k['min_A'], n=hp_k['n_A']), B=dict(median=hp_k['median_B'], min=hp_k['min_B'], n=hp_k['n_B'], n_nan=hp_k['n_B_nan']),
                     pass_A=hp_k['pass_A'], pass_B=hp_k['pass_B'])
    hp = R.hold_pass([hr[t][0] for t in ht], [hr[t][1] for t in ht])
    b_amt = rows.loc[rows['bought'] > 0]
    bm = seg_of_dates(b_amt['date'])
    rm = seg_of_dates(rows['date'])

    def part(x):
        tot = float(x['bought'].sum())
        return dict(share_amt_over_1pct=float(x.loc[x['bought'] > 0.01 * x['AMT'], 'bought'].sum() / tot) if tot > 0 else None,
                    share_amt_over_0_34pct=float(x.loc[x['bought'] > 0.0034 * x['AMT'], 'bought'].sum() / tot) if tot > 0 else None, n_buys=int(len(x)))
    e5 = (rows['AMT'] < 1e7).to_numpy()
    q4_08 = lambda k: pd.Timestamp('2008-10-01') <= IDX[flag_first[k]] <= pd.Timestamp('2008-12-31')
    out = {
        '#1_target_per_stock': dict(min=float(day['u'].min()), median=float(day['u'].median()), c_account_ratio_median=float(cday.median()), c_account_ratio_min=float(cday.min())),
        '#2_lot_value': dict(median=float((rows['C'] * 1000).median()), p75=float((rows['C'] * 1000).quantile(0.75)), p90=float((rows['C'] * 1000).quantile(0.90))),
        '#3_fill_ratio': r3['all'],
        '#3_by_segment': {k: v for k, v in r3.items() if k != 'all'},
        '#3_pass': r3_pass(r3['all']),
        '#4_held_over_nominal': dict(median=hp['median_A'], min=hp['min_A'], n=hp['n_A']),
        '#4b_in_list': dict(median=hp['median_B'], min=hp['min_B'], n=hp['n_B'], n_months_offlist_full_not_counted=hp['n_B_nan']),
        '#4_by_segment': {k: v for k, v in r4.items() if k != 'all'},
        '#4a_pass': hp['pass_A'], '#4b_pass': hp['pass_B'], '#4_pass': hp['pass'],
        '#5_amt_lt_10m_share': {k: (float(e5[m].mean()) if m.any() else None) for k, m in rm.items()},
        '#6_participation': {k: part(b_amt[m]) for k, m in bm.items()},
        '#7_limits': dict(blk_limup=int(r.st.get('blk_limup', 0)), sell_defer_limdn=int(r.st.get('sell_defer_limdn', 0)), sell_defer_noopen=int(r.st.get('sell_defer_noopen', 0)),
                          max_defer_days=int(max([v - 1 for v in flag_days.values()], default=0)),
                          q4_2008_deferred_sells=int(sum(1 for k, v in flag_days.items() if v > 1 and q4_08(k))),
                          q4_2008_max_defer_days=int(max([v - 1 for k, v in flag_days.items() if q4_08(k)], default=0))),
        '#8_disposal_hits': int(sum(in_disp(c_, d_) for c_, d_ in zip(rows['code'], rows['date']))),
        '#8_full_delivery': '未排除（倉庫無歷史名單）',
        '#11_min_fee': dict(n_lt_50125=int((b_amt['bought'] < 50125).sum()), n_lt_23392=int((b_amt['bought'] < 23392).sum()),
                            fee_share_28=float(20 * (b_amt['bought'] < 50125).sum() / rows['u'].sum()), fee_share_60=float(20 * (b_amt['bought'] < 23392).sum() / rows['u'].sum())),
        'n_buy_attempts': int(len(rows)), 'n_exec_days': int(len(day)), 'excluded_from_3': dict(skip),
        'pre_era_alone': dict(**{'#3_pass': r3_pass(r3['pre_2020_10_26'])}, **{'#4_pass': bool(r4['pre_2020_10_26']['pass_A'] and r4['pre_2020_10_26']['pass_B'])}),
        'post_era_alone': dict(**{'#3_pass': r3_pass(r3['from_2020_10_26'])}, **{'#4_pass': bool(r4['from_2020_10_26']['pass_A'] and r4['from_2020_10_26']['pass_B'])}),
    }
    if d == 'D1':
        ex = sorted(t for t in n_tgt if t <= P.T - 1 and IDX[t] < ODD)
        okd = [float(Bser.iloc[t]) >= float(E50RAW.iloc[t]) * 1000 for t in ex if np.isfinite(E50RAW.iloc[t])]
        out['#9_e50_lot_share'] = float(np.mean(okd)) if okd else None
        out['#9_n_days_pre_oddlot'] = len(okd)
        out['#9_pass'] = bool(okd and np.mean(okd) >= 2 / 3)
    else:
        out['#9_pass'] = True
    navs = pd.Series(r.nav, dtype=float).reindex(IDX)
    ex_all = sorted(t for t in n_tgt if t <= P.T - 1 and t in v50c and np.isfinite(navs.iloc[t]) and navs.iloc[t] > 0)
    low = np.array([v50c[t] < 0.01 * float(navs.iloc[t]) for t in ex_all], bool)
    em = seg_of_dates(IDX[np.asarray(ex_all, int)]) if ex_all else {k: np.zeros(0, bool) for k in dm}
    out['#E50_near0_share'] = {k: dict(share=(float(low[m].mean()) if m.any() else None), n_days=int(m.sum())) for k, m in em.items()}
    del r, rows; gc.collect()
    return out


def ok(v):
    return bool(v['#3_pass'] and v['#4_pass'] and v['#9_pass'])


def summarize(res):
    for cell, cv in res['cells'].items():
        pv = cv['paths']
        jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS if R.pkey(c, s) in pv]
        fail = [k for k in jp if not ok(pv[k])]
        cv.update(capacity_unexecutable=bool(fail), failed_judge_paths=fail,
                  failed_by={k: [p for p in jp if not pv[p][f'{k}_pass']] for k in ('#3', '#4a', '#4b', '#9')},
                  note_100w_fail=[k for k in pv if k.startswith('100萬') and not ok(pv[k])],
                  note_pre_era_alone_fail=[p for p in jp if ok(pv[p]) and 'pre_era_alone' in pv[p]
                                           and not (pv[p]['pre_era_alone']['#3_pass'] and pv[p]['pre_era_alone']['#4_pass'])],
                  note_post_era_alone_fail=[p for p in jp if ok(pv[p]) and 'post_era_alone' in pv[p]
                                            and not (pv[p]['post_era_alone']['#3_pass'] and pv[p]['post_era_alone']['#4_pass'])])
    flag = [c for c in res['cells'] if res['cells'][c]['capacity_unexecutable']]
    nd1, nd2 = sum(c.endswith('D1') for c in flag), sum(c.endswith('D2') for c in flag)
    res['summary'] = dict(n_flagged=len(flag), flagged=flag, flagged_by={k: [c for c in res['cells'] if res['cells'][c]['failed_by'][k]] for k in ('#3', '#4a', '#4b', '#9')},
                          flagged_D1=nd1, flagged_D2=nd2, D2_2_a_condition=(nd1 - nd2) >= 3,
                          n_cells_with_pre_era_alone_fail=sum(bool(res['cells'][c]['note_pre_era_alone_fail']) for c in res['cells']),
                          n_cells_with_post_era_alone_fail=sum(bool(res['cells'][c]['note_post_era_alone_fail']) for c in res['cells']),
                          all_36_flagged=(len(flag) == 36 and not DRY),
                          all_36_flagged_rule='36 格全被標時不停止：照算照列，full.py 的 TOP 記「無」（總監裁定（乙））')
    return res


if __name__ == '__main__':
    cells = R.CELLS if not DRY else ['A1-B1-C3-D1', 'A3-B2-C1-D2']
    paths = R.PATHS if not DRY else [(2e6, 0), (1e6, 1)]
    res = dict(PREREG_sha256=F.PREREG_SHA, dry=DRY, div='DIV-U1', window=[str(F.START.date()), str(F.END.date())], definitions=__doc__,
               odd_lot=dict(boundary=str(ODD.date()), engine_cslib_ODD_DATE=ODD_ENGINE, rule='執行日 < 2020-10-26 只能整張（s10lib：t < odd_t）', cost=dict(T.COSTS['strict'])),
               e50raw_pre2015_source='raw/tsd_extra_new/7e6e6ed4/daily_early（D-330 ③；D-379 (五) 沿用）', n_e50raw_pre2015=int(len(e50e)),
               hashes=HASHES, provenance={k: v for k, v in F.provenance().items()},
               note_1='#1 隨帳戶大小變動；簽核意見不得評論 #1 的格間大小（MON 二之 4）', cells={})
    for cell in cells:
        res['cells'][cell] = dict(gid=R.GID[cell], paths={R.pkey(c, s): one(cell, c, s) for (c, s) in paths})
        print(cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
    summarize(res)
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    OUTS.write_text(f'{F.sha(OUT)}  {OUT.name}\n')
    for f in (OUT, OUTS, E50F):
        assert f.stat().st_size <= 5 * 2 ** 20, f.name
    if not DRY:
        F.run_log_end('capcheck_full', [OUT, OUTS, E50F])
        print('wrote', OUT, res['summary'])
    else:
        x = json.loads(OUT.read_text())
        assert set(x['cells']) == set(cells) and all(len(v['paths']) == len(paths) for v in x['cells'].values())
        txt = OUT.read_text()
        assert '"nav' not in txt and '"cagr' not in txt
        for v in x['cells'].values():
            for p in v['paths'].values():
                assert set(p['#3_by_segment']) == {'pre_2020_10_26', 'from_2020_10_26', 'y2008_2012', 'y2013_2018', 'y2019_2026'}
                assert p['#3_by_segment']['pre_2020_10_26']['n_days'] + p['#3_by_segment']['from_2020_10_26']['n_days'] == p['#3_fill_ratio']['n_days']
                assert sum(p['#3_by_segment'][k]['n_days'] for k in ('y2008_2012', 'y2013_2018', 'y2019_2026')) == p['#3_fill_ratio']['n_days']
                assert set(p['#4_by_segment']) == set(p['#3_by_segment']) and 'y2019_2026' in p['#6_participation']
                e0 = p['#E50_near0_share']['all']
                assert e0['n_days'] > 0 and 0 <= e0['share'] <= 1, e0
        assert OUTS.read_text().split()[0] == F.sha(OUT)
        print('summary', x['summary'])
        shutil.rmtree(OUTDIR, ignore_errors=True)
        print('dry ok (output removed)')
