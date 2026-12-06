#!/usr/bin/env python3
"""MON-24 獨立重算 LONG-TIMING（不 import run_long_timing.py）。
只用：taiex_twii.csv、long_base_v3 基底檔、longtool.T.run（引擎，產生 20 條路徑基底）、long_s54 淨值檔。
自寫：訊號 S1～S5、疊加帳戶（CASH／E50／SAT）、分段年化（245 日）／MDD（含段前一天）／Calmar、七段空頭、配對標籤、2008 集中度、S54 配對。
輸出：scratchpad/mon24/m3_out.json 與印出對照表（研究員 results.json 的值並列）。
用法：python3 -I -B m3_recompute.py [--src cnyes]   （--src cnyes：訊號改用 TAIEX__cnyes 收盤，看資料來源敏感度）"""
import sys, json, math, gc
import numpy as np, pandas as pd

R = '/home/user/-/research/tw_stock_selection/'
AG = R + 'agents/'
OUT = '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon24/'
SRC = 'cnyes' if '--src' in sys.argv and sys.argv[sys.argv.index('--src') + 1] == 'cnyes' else 'twii'

# ---------------- 基底
bv3 = pd.read_csv(AG + 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
BIDX = bv3.index

# ---------------- 加權指數
tw = pd.read_csv(AG + 'integrate_o6/data/taiex_twii.csv', parse_dates=['date']).set_index('date')['close'].sort_index()
if SRC == 'cnyes':
    cn = pd.read_csv(R + 'raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz', parse_dates=['date']).set_index('date')['close'].sort_index()
    cn = cn[(cn.index >= tw.index[0]) & (cn.index <= tw.index[-1])]
    tw = cn
bad = tw.index[(tw.index >= BIDX[0]) & ~tw.index.isin(BIDX)]
print('來源', SRC, '2008 起不在基底日曆而刪除：', [str(d.date()) for d in bad])
tx = tw.drop(bad)
assert BIDX.isin(tx.index).all()
D = tx.index; c = tx.to_numpy(float); n = len(c)
ma = lambda k: tx.rolling(k).mean().to_numpy(float)
m200, m120 = ma(200), ma(120)


def sig_all():
    s = {}
    s['S2'] = np.where(np.isnan(m200), True, c >= m200)
    s['S5'] = np.where(np.isnan(m120), True, c >= m120)
    # S1：每月第一個 day>=11 的交易日
    ym = D.year * 100 + D.month
    s1 = np.ones(n, bool); cur = True; done = set()
    for i in range(n):
        if D[i].day >= 11 and ym[i] not in done:
            done.add(ym[i])
            if not np.isnan(m200[i]):
                cur = c[i] >= m200[i]
        s1[i] = cur
    s['S1'] = s1
    # S3
    s3 = np.ones(n, bool); cur = None
    for i in range(n):
        if np.isnan(m200[i]):
            continue
        if cur is None:
            cur = c[i] >= m200[i]
        elif cur and c[i] < 0.98 * m200[i]:
            cur = False
        elif not cur and c[i] > 1.02 * m200[i]:
            cur = True
        s3[i] = cur
    s['S3'] = s3
    # S4：月底 vs 最近 10 個月底平均
    last = np.r_[ym[1:] != ym[:-1], True]
    mei = np.flatnonzero(last); mec = c[mei]
    s4 = np.ones(n, bool); cur = True; k = 0
    for i in range(n):
        if last[i]:
            if k >= 9:
                cur = c[i] >= mec[k - 9:k + 1].mean()
            k += 1
        s4[i] = cur
    s['S4'] = s4
    return s


SIG = sig_all()
# 基底第 i 天收盤成交的目標＝最後一個「嚴格早於第 i 天」的 TAIEX 日狀態
pos_main = np.searchsorted(D.values, BIDX.values, side='left') - 1
pos_ideal = np.searchsorted(D.values, BIDX.values, side='right') - 1
TG = {k: v[pos_main] for k, v in SIG.items()}
TGI = {k: v[pos_ideal] for k, v in SIG.items()}

FEE, TAX, TAXE = 0.000399, 0.003, 0.001
SS, SB = FEE + TAX + 0.004, FEE + 0.004
ES, EB = FEE + TAXE + 0.0005, FEE + 0.0005


def acct(b, tg, kind, cm=1.0):
    """自寫疊加：回傳 (nav ndarray, 切換次數)。"""
    nv = b['navC'].to_numpy(float); e = b['e50C'].to_numpy(float); sf = np.nan_to_num(b['stockfrac'].to_numpy(float))
    m = len(nv); out = np.empty(m); st = bool(tg[0]); V = nv[0]; out[0] = V; nsw = 0
    pc, pe = V * sf[0], V * (1 - sf[0])
    for i in range(1, m):
        if st:
            V = V * nv[i] / nv[i - 1]
        elif kind == 'E50':
            V = V * e[i] / e[i - 1]
        elif kind == 'SAT':
            pe = pe * e[i] / e[i - 1]; V = pc + pe
        if tg[i] != st:
            s = sf[i]; nsw += 1
            if st:   # 出場
                cst = {'CASH': s * SS + (1 - s) * ES, 'E50': s * (SS + EB), 'SAT': s * SS}[kind] * cm
                V *= 1 - cst
                if kind == 'SAT':
                    pc, pe = V * s, V * (1 - s)
            else:
                if kind == 'CASH':
                    cst = s * SB + (1 - s) * EB
                elif kind == 'E50':
                    cst = s * (ES + SB)
                else:
                    cst = s * SB + abs(pe / V - (1 - s)) * (ES + EB) / 2
                V *= 1 - cst * cm
            st = not st
        out[i] = V
    return out, nsw


# ---------------- 指標（自寫）
def win(nav, a, b):
    idx = nav.index
    lo = pd.Period(a, 'M').to_timestamp(); hi = pd.Period(b, 'M').to_timestamp(how='end')
    w = np.flatnonzero((idx >= lo) & (idx <= hi)); i0 = max(w[0] - 1, 0); i1 = w[-1]
    s = nav.to_numpy(float)[i0:i1 + 1]; nd = len(s) - 1
    cagr = (s[-1] / s[0]) ** (245 / nd) - 1
    mdd = float((s / np.maximum.accumulate(s) - 1).min())
    return dict(CAGR=cagr, maxDD=mdd, calmar=cagr / abs(mdd))


BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def bears(nav):
    o = {}
    for k, (a, b) in BEARS.items():
        s = nav.loc[a:b].to_numpy(float); o[k] = float((s / np.maximum.accumulate(s) - 1).min())
    return o


SEG = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'), 'full_ex2008': ('2009-01', '2026-10'),
       'train_ex2008': ('2009-01', '2018-12'), 'p1': ('2008-01', '2015-06'), 'p2': ('2015-07', '2018-12')}

# ---------------- 20 條路徑基底（引擎，無掛勾）
sys.path.insert(0, AG + 'long_tool')
import longtool as T                                           # noqa: E402
CAPS, SHIFTS = (6e5, 8e5, 1e6, 1.5e6, 2e6), (0, 1, 2, 3)
lab = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
LABS = [lab(cp, s) for s in SHIFTS for cp in CAPS]
s54p = pd.read_csv(AG + 'long_s54/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
rp = pd.read_csv(AG + 'long_timing/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
BP = {}; k2 = {}
for s in SHIFTS:
    for cp in CAPS:
        r = T.run(capital=cp, shift=s)
        d = r.daily[['navC', 'stockfrac', 'e50C']].copy(); d.index = pd.DatetimeIndex(d.index); d = d.loc[BIDX[0]:]
        assert d.index.equals(BIDX)
        L_ = lab(cp, s); BP[L_] = d; del r; gc.collect()
        k2[L_] = dict(vs_S54_NONE_cents=int((np.round(d.navC.values, 2) != np.round(s54p[f'NONE|{L_}'].reindex(BIDX).values, 2)).sum()),
                      vs_researcher_BASE_maxabs=float(np.abs(d.navC.values - rp[f'BASE|{L_}'].reindex(BIDX).values).max()))
main_lab = lab(1e6, 0)
print('K2 自查：20 條無掛勾基底 vs S54 NONE 到分不同日數合計', sum(v['vs_S54_NONE_cents'] for v in k2.values()),
      '；vs 研究員 BASE 欄最大絕對差', max(v['vs_researcher_BASE_maxabs'] for v in k2.values()))
print('  主跑基底＝base_daily_v3：', int((np.round(BP[main_lab].navC.values, 2) != np.round(bv3.navC.values, 2)).sum()), '天不同')

CELLS = {'M_MA200': ('S1', 'CASH'), 'D_MA200': ('S2', 'CASH'), 'D_MA200B': ('S3', 'CASH'), 'M_F10': ('S4', 'CASH'), 'D_MA120': ('S5', 'CASH'),
         'M_MA200_E50': ('S1', 'E50'), 'M_MA200_SAT': ('S1', 'SAT')}
SEL = ['M_MA200', 'D_MA200', 'D_MA200B', 'M_F10', 'D_MA120']

# 主跑（用 base_daily_v3 檔）
res = dict(src=SRC, k2=k2, main={}, paths={}, labels={}, conc={}, s54={})
MAIN = {}
base_main = pd.Series(bv3.navC.values, index=BIDX)
res['main']['BASE'] = {k: win(base_main, *v) for k, v in SEG.items()}; res['main']['BASE']['bears'] = bears(base_main)
for cname, (sg, kind) in CELLS.items():
    nv, nsw = acct(bv3, TG[sg], kind); s_ = pd.Series(nv, index=BIDX); MAIN[cname] = s_
    zc, _ = acct(bv3, TG[sg], kind, cm=0.0)
    trn = int(np.sum(TG[sg][1:][BIDX[1:] <= '2018-12-31'] != TG[sg][:-1][BIDX[1:] <= '2018-12-31']))
    res['main'][cname] = {k: win(s_, *v) for k, v in SEG.items()}
    res['main'][cname].update(bears=bears(s_), n_switch=nsw, n_switch_train=trn, off_frac=float(1 - np.mean(TG[sg])),
                              drag_full_pp=(win(pd.Series(zc, index=BIDX), *SEG['full'])['CAGR'] - res['main'][cname]['full']['CAGR']) * 100)
# 研究員主跑淨值逐日比對
rm = pd.read_csv(AG + 'long_timing/nav_main.csv.gz', parse_dates=['date']).set_index('date')
res['main_navdiff_rel'] = {cn: float(np.abs(MAIN[cn].values / rm[cn].reindex(BIDX).values - 1).max()) for cn in CELLS}

# 20 條
PS = {}
for L_ in LABS:
    b = BP[L_]; bn = pd.Series(b.navC.values, index=BIDX)
    PS[('BASE', L_)] = dict({k: win(bn, *v) for k, v in SEG.items()}, bears=bears(bn), nav=bn)
    for cname, (sg, kind) in CELLS.items():
        nv, nsw = acct(b, TG[sg], kind); s_ = pd.Series(nv, index=BIDX)
        PS[(cname, L_)] = dict({k: win(s_, *v) for k, v in SEG.items()}, bears=bears(s_), nsw=nsw, nav=s_)
        res['paths_navdiff_rel'] = max(res.get('paths_navdiff_rel', 0.0), float(np.abs(nv / rp[f'{cname}|{L_}'].reindex(BIDX).values - 1).max()))
med = lambda xs: float(np.median(xs))
res['selection'] = {cn: med([PS[(cn, L_)]['train']['calmar'] for L_ in LABS]) for cn in SEL}
res['selected'] = max(SEL, key=lambda cn: (res['selection'][cn], med([PS[(cn, L_)]['train']['CAGR'] for L_ in LABS])))
REPB = {'train': '2008', 'valid': '2024-07～2025-04'}
for cn in CELLS:
    res['labels'][cn] = {}
    for seg in ('train', 'valid', 'full', 'full_ex2008', 'train_ex2008'):
        dC = np.array([PS[(cn, L_)][seg]['calmar'] - PS[('BASE', L_)][seg]['calmar'] for L_ in LABS])
        dG = np.array([(PS[(cn, L_)][seg]['CAGR'] - PS[('BASE', L_)][seg]['CAGR']) * 100 for L_ in LABS])
        npos = int((dC > 0).sum()); m_ = med(dC)
        labl = '較好' if (m_ >= 0.10 and npos >= 15) else ('較差' if (m_ <= -0.10 and npos <= 5) else '差不多')
        d = dict(label=labl, dC_med=m_, dC_pos=npos, dCAGR_med_pp=med(dG), dCAGR_pos=int((dG > 0).sum()),
                 cagr_med=med([PS[(cn, L_)][seg]['CAGR'] for L_ in LABS]), mdd_med=med([PS[(cn, L_)][seg]['maxDD'] for L_ in LABS]),
                 calmar_med=med([PS[(cn, L_)][seg]['calmar'] for L_ in LABS]))
        if seg in REPB:
            sh = int(sum(PS[(cn, L_)]['bears'][REPB[seg]] > PS[('BASE', L_)]['bears'][REPB[seg]] for L_ in LABS))
            d.update(rep_bear_shallower=sh, clearly_better=bool(labl == '較好' and d['dCAGR_med_pp'] >= -3 and sh >= 15))
        res['labels'][cn][seg] = d
    lc = lambda nav, a, b: math.log(nav.loc[b] / nav.loc[a]) if False else None
    full = res['labels'][cn]['full']['dC_med']; ex = res['labels'][cn]['full_ex2008']['dC_med']
    m_, b_ = MAIN[cn], base_main
    ld_tot = math.log(m_.iloc[-1] / m_.iloc[0]) - math.log(b_.iloc[-1] / b_.iloc[0])
    e08 = m_.index[m_.index <= '2008-12-31'][-1]
    ld08 = math.log(m_[e08] / m_.iloc[0]) - math.log(b_[e08] / b_.iloc[0])
    res['conc'][cn] = dict(full_dC=full, ex2008_dC=ex, concentrated=bool(full > 0 and ex <= 0), logdiff_total=ld_tot, logdiff_2008=ld08)
sel = res['selected']; v = res['labels'][sel]['valid']
res['verdict'] = ('長期通過' if v['clearly_better'] else ('不通過；風險偏好選項' if v['label'] == '較好' else '不通過'))
res['base_paths'] = {seg: dict(cagr_med=med([PS[('BASE', L_)][seg]['CAGR'] for L_ in LABS]), mdd_med=med([PS[('BASE', L_)][seg]['maxDD'] for L_ in LABS]),
                               calmar_med=med([PS[('BASE', L_)][seg]['calmar'] for L_ in LABS])) for seg in ('train', 'valid', 'full')}
res['bears_med'] = {cn: {bk: med([PS[(cn, L_)]['bears'][bk] for L_ in LABS]) for bk in BEARS} for cn in ['BASE', 'D_MA200B']}

# S54 配對
s54m = pd.read_csv(AG + 'long_s54/nav_main.csv.gz', parse_dates=['date']).set_index('date')
for s54 in ('MA120_CASH', 'MA200_CASH'):
    sm = s54m[f'{s54}|v3_strict_B2'].reindex(BIDX)
    res['s54'][s54 + '_main'] = dict({k: win(sm, *SEG[k]) for k in ('train', 'valid', 'full')}, bears=bears(sm))
    W = {L_: {seg: win(s54p[f'{s54}|{L_}'].reindex(BIDX), *SEG[seg]) for seg in ('train', 'valid', 'full')} for L_ in LABS}
    WB = {L_: bears(s54p[f'{s54}|{L_}'].reindex(BIDX)) for L_ in LABS}
    res['s54'][s54 + '_med'] = {seg: dict(cagr=med([W[L_][seg]['CAGR'] for L_ in LABS]), mdd=med([W[L_][seg]['maxDD'] for L_ in LABS]),
                                          calmar=med([W[L_][seg]['calmar'] for L_ in LABS])) for seg in ('train', 'valid', 'full')}
    for cn in ('D_MA200B', 'M_MA200', 'M_MA200_SAT'):
        o = {}
        for seg in ('train', 'valid'):
            dg = np.array([(PS[(cn, L_)][seg]['CAGR'] - W[L_][seg]['CAGR']) * 100 for L_ in LABS])
            dc = np.array([PS[(cn, L_)][seg]['calmar'] - W[L_][seg]['calmar'] for L_ in LABS])
            o[seg] = dict(dCAGR_med_pp=med(dg), dCAGR_pos=int((dg > 0).sum()), dC_med=med(dc), dC_pos=int((dc > 0).sum()))
        o['bear_shallower'] = {bk: int(sum(PS[(cn, L_)]['bears'][bk] > WB[L_][bk] for L_ in LABS)) for bk in BEARS}
        res['s54'][f'{cn}-{s54}'] = o

json.dump(res, open(OUT + f'm3_out_{SRC}.json', 'w'), ensure_ascii=False, indent=1, default=float)

# ---------------- 與研究員 results.json 對照
rr = json.load(open(AG + 'long_timing/results.json'))
TK, VK = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'
print('\n== 切換次數（主跑）／off 比例 ==')
for cn in CELLS:
    print(f'  {cn:12s} 我 {res["main"][cn]["n_switch"]:4d}（訓練 {res["main"][cn]["n_switch_train"]}） off {res["main"][cn]["off_frac"]:.3f} 拖累 {res["main"][cn]["drag_full_pp"]:.2f}pp'
          f' | 研究員 {len(rr["main"][cn]["events"]) if "events" in rr["main"][cn] else "?"}')
print('== 主跑淨值逐日最大相對差（我 vs 研究員 nav_main）：', {k: f'{v:.1e}' for k, v in res['main_navdiff_rel'].items()})
print('== 20 條路徑淨值最大相對差（我 vs 研究員 nav_paths）：', f"{res['paths_navdiff_rel']:.1e}")
print('== 選格（訓練 Calmar 中位數）：我', {k: round(v, 4) for k, v in res['selection'].items()}, '→', res['selected'],
      '| 研究員', {k: round(v, 4) for k, v in rr['selection']['train_calmar_med'].items()}, '→', rr['selection']['selected'])
print('== 判定：我', res['verdict'], '| 研究員', rr['verdict'])
for cn in ['BASE'] + list(CELLS):
    m = res['main'][cn]
    rep = rr['reports'][cn] if cn in rr['reports'] else None
    line = f'  {cn:12s} 訓練 {m["train"]["CAGR"]*100:6.2f}/{m["train"]["maxDD"]*100:7.2f}  驗證 {m["valid"]["CAGR"]*100:6.2f}/{m["valid"]["maxDD"]*100:7.2f}  全期 {m["full"]["CAGR"]*100:6.2f}/{m["full"]["maxDD"]*100:7.2f}'
    if rep is not None:
        try:
            tv = rep['train_valid']; sg = rep['seg']
            line += f' | 研 {tv[TK]["CAGR"]*100:6.2f}/{tv[TK]["maxDD"]*100:7.2f}  {tv[VK]["CAGR"]*100:6.2f}/{tv[VK]["maxDD"]*100:7.2f}  {sg["全期"]["CAGR"]*100:6.2f}/{sg["全期"]["maxDD"]*100:7.2f}'
        except Exception as ex:                                   # noqa: BLE001
            line += f' | 研究員鍵 {list(rep)[:6]}'
    print(line)
print('== 七段空頭（主跑）==')
for cn in ['BASE'] + list(CELLS):
    print(f'  {cn:12s}', ' '.join(f'{v*100:7.2f}' for v in res['main'][cn]['bears'].values()))
print('== 標籤（20 條）==')
for cn in CELLS:
    for seg in ('train', 'valid'):
        a = res['labels'][cn][seg]; b = rr['judge'][cn][seg]
        print(f'  {cn:12s} {seg:5s} 我 {a["label"]} dC {a["dC_med"]:+.3f}({a["dC_pos"]}) dG {a["dCAGR_med_pp"]:+.2f}({a["dCAGR_pos"]}) 空頭淺 {a.get("rep_bear_shallower")} 明顯 {a.get("clearly_better")}'
              f' | 研 {b.get("label")} dC {b.get("dC_med", float("nan")):+.3f}({b.get("dC_pos")}) dG {b.get("dCAGR_med_pp", float("nan")):+.2f} 空頭淺 {b.get("rep_bear_shallower")}')
print('== 2008 集中度 ==')
for cn in CELLS:
    a = res['conc'][cn]; b = rr['concentration_2008'][cn]
    print(f'  {cn:12s} 我 全期dC {a["full_dC"]:+.3f} 扣08 {a["ex2008_dC"]:+.3f} 集中 {a["concentrated"]} log08 {a["logdiff_2008"]:+.3f} logtot {a["logdiff_total"]:+.3f}'
          f' | 研 {b["full_dC_med"]:+.3f} {b["full_ex2008_dC_med"]:+.3f} {b["concentrated_in_2008"]} {b["logdiff_2008"]:+.3f} {b["logdiff_total"]:+.3f}')
print('== D_MA200B 驗證段中位數：', {k: round(v, 4) for k, v in res['labels']['D_MA200B']['valid'].items() if isinstance(v, float)}, ' 基底', res['base_paths']['valid'])
print('== 七段空頭 20 條中位數：', {k: {b: round(x * 100, 2) for b, x in v.items()} for k, v in res['bears_med'].items()})
print('== S54 ==')
for k, v in res['s54'].items():
    print(' ', k, json.dumps(v, ensure_ascii=False, default=lambda x: round(x, 4))[:400])
