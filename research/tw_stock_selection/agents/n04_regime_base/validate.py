#!/usr/bin/env python3
"""N04 驗證期（凍結後只跑一次；PREREG 第七、八節）。驗證窗 2021-12-30 → 2026-10-22（訊號 2022-01～2026-10）。
重新起跑：只保留營收月份 ≥ 2021-12 的 SURGE 進場訊號；起始資金縮放使 2021-12-30 淨值＝名目資金（每格用自己的 100 萬、位移 0 重新起跑算比例）。
TAIEX 訊號狀態沿用 2021-12-30 收盤的狀態（只用過去的 TAIEX）。STATIC 的 w̄＝凍結格在驗證窗 (2021-12-30, 2026-10-22] 的 w_t 時間平均（只由訊號決定）。
判定（全部成立才通過）：
  第一關 B-VOL：benchlib v1.5 judge（凍結格全期連續主跑日報酬；σ* 由 judge 依 SPEC 決定，另記 FROZEN 的 BENCH01_TARGET_VOL 以供核對）；須「打贏」；p_adj 未定版 → 只能「暫定」。
  第二關 0050（對 CUR）：T0（FROZEN 的 T0_CUR_PASS）＋V1～V4。
  機制關（對 STATIC 同 w̄）：T0（FROZEN 的 T0_MECH_PASS）＋V1、V2、V3（凍結格與 STATIC 同禁同一批 5 筆）、V4。
  底線 S1～S5（驗證段重新起跑主跑）；DSR、PBO、RC／SPA 由 MON 依 MT_SPEC（本檔記輸入）。附加：成本 ×2 機制關 V2 > 0；對 E0「年化代價 ÷ 回撤改善」。
results.json 已存在就拒絕重跑。python3 -I -B validate.py [--dry]
乾跑 --dry（K5）：RB_HALF 的 w≡1、RB_ZERO 用亂數 w（seed 204）；凍結格預設當作 RB_ZERO（走「主格不是凍結格」分支），--dryfz=RB_HALF 走另一分支；
T0 當 False；輸出到 scratchpad/n04/dry2；不印任何報酬。
MON_N04_CODE 修訂（訓練前）：V1 主格非凍結格時另報主格 V1～V4（含禁買主格自己最賺 5 筆、兩段空頭；對 CUR 與對 STATIC 都報，描述不判定）；
V4 總判定在 MON 交出 DSR、PBO、RC／SPA 前一律帶「暫定」；σ* 斷言：judge 用的訓練窗波動（benchlib.sigma_star_from_returns，judge 內部同一函式）＝FROZEN 的 BENCH01_TARGET_VOL（相對差 < 1e-9）。"""
import sys, json, hashlib, time, resource, gc, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n04lib as L
from n04lib import s10lib, s2lib, stlib, BL

H0 = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H = H0
DRY = '--dry' in sys.argv
if not DRY:
    for n in ('PREREG', 'FROZEN'):
        assert sha(H / f'{n}.txt') == (H / f'{n}.sha256').read_text().split()[0], f'{n}.txt 與 sha256 不符'
    for ln in (H / 'CODE.sha256').read_text().split('\n'):
        if ln.strip():
            v, n = ln.split()
            assert sha(H / n) == v, f'{n} 在乾跑驗收後被改過'
    assert not (H / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次，拒絕重跑'
    FZT = (H / 'FROZEN.txt').read_text()
    FZ = re.search(r'FROZEN_CELL (\S+)', FZT).group(1)
    T0M = re.search(r'T0_MECH_PASS (\S+)', FZT).group(1) == 'True'
    T0C = re.search(r'T0_CUR_PASS (\S+)', FZT).group(1) == 'True'
    TVOL = float(re.search(r'BENCH01_TARGET_VOL (\S+?)（', FZT).group(1))
else:
    _a = [a for a in sys.argv if a.startswith('--dryfz=')]
    FZ, T0M, T0C, TVOL = (_a[0].split('=', 1)[1] if _a else 'RB_ZERO'), False, False, float('nan')
    H = L.DRYDIR; H.mkdir(parents=True, exist_ok=True)
assert FZ in L.CELLS
OTHER = [c for c in L.CELLS if c != FZ][0]
SFZ, SOT = L.STATIC_OF[FZ], L.STATIC_OF[OTHER]
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE = P.IDX[P.t0], P.IDX[-1]
TA, TB, D19, D24 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01'), lastb('2024-01-01')
WIN = {'valid': (TB, DE), 'y2022_2023': (TB, D24), 'since2024': (D24, DE), 'since2019': (D19, DE), 'full': (D0, DE), 'train': (TA, TB)}
cg = lambda nav, k: stlib.cagr(nav, *WIN[k])
med = lambda v: float(np.median(v))
tdates, tstate = L.taiex_state()
ON = L.target_on(P.IDX, tdates, tstate)
RF, RF_LAST = L.rf_daily(P.IDX)
DRYW = {'RB_HALF': np.ones(P.T), 'RB_ZERO': L.dry_random_w(P.IDX, 204)} if DRY else {}
MX = L.Mixer(P, ON, RF, dry_w=DRYW)
WBAR_V = {L.STATIC_OF[c]: L.window_mean_w(P.IDX, MX.w_of(c), TB, DE) for c in L.CELLS}
MX.wbar = WBAR_V
print('載入完成', FZ, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

SIG = {}


def signal(c, s):
    if c == 'CUR':
        return L.empty_signal(P)
    if s not in SIG:
        SIG[s] = s10lib.make_signal_s10(P, UT, RT, shift=s)
    return SIG[s]


UNIV = lambda c: UA if c == 'CUR' else UT
KEEP = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))


def run(c, s=0, cap=1e6, cost='strict', block=None, fresh=False):
    out = L.sim(P, signal(c, s), UNIV(c), MX.get(c, cost), cap=cap, cost=cost, block=block, fresh=fresh)
    assert L.restored_ok(P, KEEP), '替換後未還原'
    return out


# ---- 起始資金縮放（每格自己的比例）
MAINC = ('CUR', 'E0', FZ, SFZ, OTHER, SOT)
RATIO = {c: float(run(c, fresh=True)[0].loc[TB] / 1e6) for c in MAINC}
FCAP = lambda c, cap: cap / RATIO[c]
res = dict(PREREG_sha256='DRY' if DRY else (H / 'PREREG.sha256').read_text().split()[0], FROZEN_sha256='DRY' if DRY else (H / 'FROZEN.sha256').read_text().split()[0],
           dry=DRY, frozen=FZ, T0_mech=T0M, T0_cur=T0C, wbar_valid=WBAR_V, rf_last_month=RF_LAST,
           meta=dict(start=str(D0.date()), valid_from=str(TB.date()), end=str(DE.date()), fresh_capital_scale=RATIO), main={})

# ---- 主跑（位移 0、100 萬）：重新起跑＋全期連續
mainlg, mainnav = {}, {}
for mode in ('fresh', 'cont'):
    fresh = mode == 'fresh'
    b0 = TB if fresh else D0
    for c in MAINC:
        cap = FCAP(c, 1e6) if fresh else 1e6
        nav, lg, st = run(c, cap=cap, fresh=fresh)
        if len(lg):
            lg['code'] = lg['code'].astype(str)
        mainlg[f'{c}|{mode}'] = lg; mainnav[f'{c}|{mode}'] = nav
        x = lg[lg['ent_date'] >= pd.Timestamp('2022-01-01')] if (fresh and len(lg)) else lg
        ks = ('valid', 'y2022_2023', 'since2024') if fresh else tuple(WIN)
        R = dict(cagr={k: cg(nav, k) for k in ks}, maxdd=stlib.maxdd(nav, b0, DE), seg=L.seg_dd(nav), n_closed=int((x['why'] != 'open_end').sum()) if len(x) else 0,
                 n_all=int(len(x)), end_nav=float(nav.iloc[-1]), sharpe=stlib.sharpe(nav, b0, DE))
        if c in ('CUR', FZ, SFZ):
            R['costx2'] = {k: cg(run(c, cap=cap, cost='strict_x2', fresh=fresh)[0], k) for k in ks}
        R['yearly'] = {str(y): float(v) for y, v in nav.loc[b0:].resample('YE').last().pct_change().dropna().items()} if fresh else None
        res['main'][f'{c}|{mode}'] = R
        del st
    gc.collect()
g_ = res['main']['E0|cont']
assert g_['cagr']['since2019'] == L.TARGET['since2019'] and g_['n_closed'] == L.TARGET['n_closed'], 'SURGE 主跑與正式數字不符'
print('主跑完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- σ* 斷言（MON_N04_CODE）：judge 的訓練窗波動＝FROZEN 的 BENCH01_TARGET_VOL；不符就停（尚未寫任何結果檔）
SR_FZ = mainnav[f'{FZ}|cont'].loc[D0:].pct_change().dropna()
SIG_J = BL.sigma_star_from_returns(SR_FZ, TA, TB)[0]
if not DRY:
    assert abs(SIG_J / TVOL - 1) < 1e-9, 'judge 的訓練窗波動與 FROZEN 的 BENCH01_TARGET_VOL 不符'
res['sigma_check'] = dict(judge_train_vol=SIG_J, frozen_target_vol=TVOL, reldiff=(abs(SIG_J / TVOL - 1) if np.isfinite(TVOL) else None))

# ---- V3 禁買：凍結格重新起跑主跑最賺 5 筆（凍結格與 STATIC 同禁；CUR 無個股交易）
BLK, top5 = s2lib.block_from(mainlg[f'{FZ}|fresh'], 5)
res['V3_block'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in top5.itertuples()]

# ---- 20 條路徑
PCELLS = ('CUR', 'E0', FZ, SFZ, OTHER, SOT)
PATH = {f'{c}|fresh': {} for c in PCELLS}
for k in (f'{FZ}|fresh_blk', f'{SFZ}|fresh_blk', f'{FZ}|fresh_x2', f'{SFZ}|fresh_x2', f'{FZ}|cont', 'E0|cont', 'CUR|cont'):
    PATH[k] = {}
MC = L.MAIN_CANDIDATE
if MC != FZ:                                                   # PREREG 第六節末句：主格另報 V1～V4（禁買主格自己的最賺 5 筆，主格與其 STATIC 同禁）
    assert MC == OTHER
    BLKM, top5m = s2lib.block_from(mainlg[f'{MC}|fresh'], 5)
    res['V3_block_main_candidate'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in top5m.itertuples()]
    PATH[f'{MC}|fresh_blk'] = {}; PATH[f'{SOT}|fresh_blk'] = {}
for s in L.SHIFTS:
    for c in PCELLS:
        for cap in L.CAPS:
            key = f'{int(cap/1e4)}萬|+{s}'
            nav = run(c, s, cap=FCAP(c, cap), fresh=True)[0]
            sg = L.seg_dd(nav)
            PATH[f'{c}|fresh'][key] = dict(valid=cg(nav, 'valid'), valid_dd=stlib.maxdd(nav, TB, DE), y2022_2023=cg(nav, 'y2022_2023'), since2024=cg(nav, 'since2024'),
                                           seg={k: sg[k] for k in L.SEGV})
            if c in (FZ, SFZ):
                PATH[f'{c}|fresh_blk'][key] = dict(valid=cg(run(c, s, cap=FCAP(c, cap), fresh=True, block=BLK)[0], 'valid'))
                PATH[f'{c}|fresh_x2'][key] = dict(valid=cg(run(c, s, cap=FCAP(c, cap), cost='strict_x2', fresh=True)[0], 'valid'))
            if MC != FZ and c in (MC, SOT):
                PATH[f'{c}|fresh_blk'][key] = dict(valid=cg(run(c, s, cap=FCAP(c, cap), fresh=True, block=BLKM)[0], 'valid'))
            if c in ('CUR', FZ, 'E0'):
                nv = run(c, s, cap=cap)[0]
                PATH[f'{c}|cont'][key] = dict(since2019=cg(nv, 'since2019'), full=cg(nv, 'full'), train=cg(nv, 'train'), maxdd=stlib.maxdd(nv, D0, DE))
                del nv
            del nav
    gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
res['paths'] = PATH
keys = list(PATH['CUR|fresh'])
assert len(keys) == 20


def pair(a, b, f, sub=None):
    gg = (lambda d: d[f]) if sub is None else (lambda d: d[f][sub])
    d = np.array([gg(PATH[a][k]) - gg(PATH[b][k]) for k in keys]) * 100.0
    return dict(npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), median=med(d), min=float(d.min()), max=float(d.max()))


def gate(c, ref, blk_c, blk_ref):
    p = dict(valid=pair(f'{c}|fresh', f'{ref}|fresh', 'valid'), valid_dd=pair(f'{c}|fresh', f'{ref}|fresh', 'valid_dd'),
             blk=pair(blk_c, blk_ref, 'valid'), seg={sg: pair(f'{c}|fresh', f'{ref}|fresh', 'seg', sg) for sg in L.SEGV})
    V = dict(V1=p['valid']['npos'] >= 15, V2=p['valid']['median'] >= 2.0, V3=p['blk']['median'] > 0, V4=all(p['seg'][sg]['median'] >= -2.0 for sg in L.SEGV))
    return p, {k: bool(v) for k, v in V.items()}


p_cur, V_cur = gate(FZ, 'CUR', f'{FZ}|fresh_blk', 'CUR|fresh')
p_mech, V_mech = gate(FZ, SFZ, f'{FZ}|fresh_blk', f'{SFZ}|fresh_blk')
x2_mech = pair(f'{FZ}|fresh_x2', f'{SFZ}|fresh_x2', 'valid')
res['pairs'] = dict(vs_cur=p_cur, vs_static=p_mech, vs_static_costx2=x2_mech, vs_e0=dict(valid=pair(f'{FZ}|fresh', 'E0|fresh', 'valid'), valid_dd=pair(f'{FZ}|fresh', 'E0|fresh', 'valid_dd'),
                                                                                       seg={sg: pair(f'{FZ}|fresh', 'E0|fresh', 'seg', sg) for sg in L.SEGV}),
                    other_vs_cur=dict(valid=pair(f'{OTHER}|fresh', 'CUR|fresh', 'valid')), other_vs_static=dict(valid=pair(f'{OTHER}|fresh', f'{SOT}|fresh', 'valid')))
if MC != FZ:
    pm_cur, Vm_cur = gate(MC, 'CUR', f'{MC}|fresh_blk', 'CUR|fresh')
    pm_mech, Vm_mech = gate(MC, SOT, f'{MC}|fresh_blk', f'{SOT}|fresh_blk')
    res['main_candidate_descriptive'] = dict(cell=MC, note='事前指定的主格；非凍結格，只作描述，不取代判定（PREREG 第六節）',
                                             vs_cur=dict(pairs=pm_cur, **Vm_cur), vs_static=dict(pairs=pm_mech, **Vm_mech))
else:
    res['main_candidate_descriptive'] = dict(cell=MC, note='主格即凍結格')
res['paths_median'] = {nm: {f: med([D[k][f] for k in keys]) for f in D[keys[0]] if f != 'seg'} for nm, D in PATH.items()}

# ---- 對 E0「年化代價 ÷ 回撤改善」（驗證窗主跑）
mf, me = res['main'][f'{FZ}|fresh'], res['main']['E0|fresh']
d_cagr, d_dd = (me['cagr']['valid'] - mf['cagr']['valid']) * 100, (mf['maxdd'] - me['maxdd']) * 100
res['cost_per_dd_vs_e0'] = dict(cagr_cost_pp=d_cagr, dd_improve_pp=d_dd, ratio=(d_cagr / d_dd) if d_dd > 0 else None,
                                note='LONG-S38 固定降水位比率在 FINDINGS 並列引用（約 0.9pp 年化／1pp 水位，D-222 反方）；本檔不重跑 LONG-S38')

# ---- 底線 S1～S5（凍結格驗證段重新起跑主跑；月底淨值回撤、滾動 12 月、日超額夏普（扣臺銀一年期機動牌告））
nv = mainnav[f'{FZ}|fresh'].loc[TB:]
mo = nv.resample('ME').last()
yr0 = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), nv.resample('YE').last()]).pct_change().dropna()
r12 = (mo / mo.shift(12) - 1).dropna()
rd = nv.pct_change().dropna(); rfv = pd.Series(RF, index=P.IDX).reindex(rd.index)
ex = rd - rfv
S = dict(S1=bool(cg(mainnav[f'{FZ}|fresh'], 'valid') >= 0.06), S2=bool(float((mo / mo.cummax() - 1).min()) >= -0.20),
         S3=bool(int((yr0 < 0).sum()) <= 3 and float(yr0.min()) >= -0.10), S4=bool(float((r12 > 0).mean()) >= 0.80) if len(r12) else False,
         S5=bool(float(ex.mean() / ex.std(ddof=1) * np.sqrt(252)) >= 0.8))
res['floor_S1_S5'] = dict(passed=S, note='驗證段（2021-12-30 → 2026-10-22）重新起跑主跑；S3 年度含 2022-01 起的首段與 2026 未滿年')
res['multiple_testing_inputs'] = dict(sr_daily_excess=float(ex.mean() / ex.std(ddof=1)), T=int(len(ex)), skew=float(ex.skew()), kurt=float(ex.kurt() + 3.0),
                                      N_full=6488, N_upper=12077, note='DSR（N、N_upper）、PBO、RC／SPA 由 MON 依 MT_SPEC 計算；本檔只記輸入')

# ---- B-VOL（benchlib v1.5 judge；暫定）
sr = SR_FZ
try:
    j = BL.judge(sr, TA, TB, P.IDX[P.IDX > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
    jj = json.loads(BL.judge_json(j))
    (H / 'bvol_judge.json').write_text(json.dumps(jj, ensure_ascii=False, indent=1))
    res['bvol'] = dict(verdict=jj.get('verdict'), beat=jj.get('beat'), beat_provisional=jj.get('beat_provisional'), final=jj.get('final'), judge_core_sha256=jj.get('judge_core_sha256'),
                       strategy_sha256=jj.get('strategy_sha256'), frozen_target_vol=TVOL,
                       sigma_star_by_variant={lab: ev.get('sigma_star') for lab, ev in jj.get('variants', {}).items()}, file='bvol_judge.json')
    _rv = jj.get('variants', {}).get('realized', {}).get('sigma_star')
    res['sigma_check']['judge_realized_variant'] = _rv
    res['sigma_check']['judge_realized_equals_function'] = (None if _rv is None else bool(abs(_rv / SIG_J - 1) < 1e-12))
except Exception as e:                                         # 記錄錯誤，不改判定
    res['bvol'] = dict(error=f'{type(e).__name__}: {e}')
bvol_beat = res['bvol'].get('beat') is True or (res['bvol'].get('beat') is None and res['bvol'].get('beat_provisional') is True)   # beat＝None（p_adj 未定版）時取暫定值，並在 gate1_note 標「暫定」

# ---- 另報 b：轉弱期統計（只用訊號、0050 指數與定存；不判定）
offs = []
i = P.t0
while i < P.T:
    if not ON[i]:
        j_ = i
        while j_ + 1 < P.T and not ON[j_ + 1]:
            j_ += 1
        a_, b_ = max(i - 1, P.t0), j_
        offs.append(dict(start=str(P.IDX[i].date()), end=str(P.IDX[j_].date()), days=int(j_ - i + 1), e50_ret=float(P.E50[b_] / P.E50[a_] - 1),
                         dep_ret=float(np.prod(1 + RF[a_ + 1:b_ + 1]) - 1)))
        i = j_ + 1
    else:
        i += 1
res['off_stats'] = dict(n_switch_from_t0=int((np.diff(ON[P.t0:].astype(int)) != 0).sum()), off_frac_from_t0=float((~ON[P.t0:]).mean()), episodes=offs,
                        n_episode_e50_up=int(sum(o['e50_ret'] > 0 for o in offs)))
res['report_e'] = '資料不足（引擎逐日簿記不分設計底倉與停泊；REGIME_ATTRIBUTION 4.2）'
res['report_d'] = '引用 LONG-TIMING D_MA200B、M_MA200_SAT 既有序列並列於 FINDINGS；不重跑'

passed_cur = bool(T0C and all(V_cur.values()))
passed_mech = bool(T0M and all(V_mech.values()))
res['verdict'] = dict(frozen=FZ, gate1_bvol_beat=bool(bvol_beat), gate1_provisional=res['bvol'].get('beat') is None, gate1_note='p_adj 未定版只能暫定', gate2_vs_cur=dict(T0=T0C, **V_cur, passed=passed_cur),
                      mech_vs_static=dict(T0=T0M, **V_mech, passed=passed_mech), floor=S, costx2_mech_V2_positive=bool(x2_mech['median'] > 0),
                      overall=('暫定：' + ('通過' if (bvol_beat and passed_cur and passed_mech and all(S.values())) else '不通過')
                               + '（MON 交出 DSR、PBO、RC／SPA 前一律暫定；這些只會使判定更嚴）'),
                      note='DSR／PBO／RC／SPA 待 MON；任一不過即不通過')
res['meta'].update(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame({k: v for k, v in mainnav.items()}).to_csv(H / 'main_navs.csv.gz')
if DRY:
    print('DRY 檢查', json.dumps(dict(frozen=FZ, main_candidate_branch=res['main_candidate_descriptive']['note'], mc_keys=[k for k in res['main_candidate_descriptive'] if k.startswith('vs_')],
                                     overall_prefix=res['verdict']['overall'][:3], sigma_check_keys=list(res['sigma_check']),
                                     judge_realized_equals_function=res['sigma_check'].get('judge_realized_equals_function'),
                                     n_paths=len(keys), path_keys=list(PATH), n_offs=len(offs), bvol_error=res['bvol'].get('error'), file=str(H / 'results.json'),
                                     all_finite=bool(all(np.isfinite(v) for D in PATH.values() for k in keys for f, v in D[k].items() if f != 'seg'))), ensure_ascii=False))
    print({k: res['meta'][k] for k in ('runtime_s', 'maxrss_mb')})
else:
    print('判定', json.dumps(res['verdict'], ensure_ascii=False), flush=True)
    print(res['meta'])
