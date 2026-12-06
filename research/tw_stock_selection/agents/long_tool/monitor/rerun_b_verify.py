# 監控員 MON-07b 複本：與 ../verify_longtool.py（修正版）只差輸出路徑。
#!/usr/bin/env python3
"""LONG-TOOL 驗收：python3 -I -B verify_longtool.py → longtool_check.json（只寫這一個檔）。
A 不加掛勾＝原版：v3／v2 × V_BRIDGE／V_MASK 逐日淨值（四捨五入到分）與公布 nav 檔差 0、交易明細逐筆相同、主要數字與 results 檔相同；
  開盤淨值／個股比例與 long_base_v3 基底相同；成本 ×2 與基底 x2 相同；20 條路徑與 results_v3 相同。
B 參數直通＝既有引擎：div=8（S51 S70_D8）、idle='cash'（S54）與 s47lib.simulate_s47 逐位相同；sizing='WN'＋lock（S8 主格寫法）與 s10lib.simulate_s10 逐位相同。
C 掛勾換成「與原版相同的函式」：選股、續抱集合、出場（exit_replace）、進場、金額、帳戶，各自及全部一起，結果逐位不變。
D 會改變結果的掛勾：事先寫明預期方向，跑完核對。
E 成績單：report 必須明確給試驗數；結果與 longlib 直接算相同。
F 跑完掛勾後再跑一次原版，仍逐位相同（沒有殘留狀態）。"""
import sys, json, time, csv
from pathlib import Path
OUTD = Path(__file__).resolve().parent
HERE = OUTD.parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import longtool as T

t_start = time.time()
CHK = {}; TIMES = {}


def rec(name, ok, **info):
    CHK[name] = dict(pass_=bool(ok), **info)
    print(('PASS ' if ok else 'FAIL ') + name, {k: v for k, v in info.items() if not isinstance(v, (list, dict)) or len(str(v)) < 200}, flush=True)


def trades_equal(a, b):
    """同 run_v3.py trades_equal：筆數、訊號／進場／出場列、代號、股數、原因相同，成本與賣得金額差 < 1e-6。"""
    a = a.reset_index(drop=True); b = b.reset_index(drop=True)
    if len(a) != len(b):
        return False
    ok = all((a[c].to_numpy() == b[c].to_numpy()).all() for c in ('sig_t', 'ent_t', 'exit_t', 'shares', 'why')) and (a['code'].astype(str).to_numpy() == b['code'].astype(str).to_numpy()).all()
    return bool(ok and np.allclose(a['cost'].to_numpy(float), b['cost'].to_numpy(float), rtol=0, atol=1e-6)
                and np.allclose(a['proceeds'].to_numpy(float), b['proceeds'].to_numpy(float), rtol=0, atol=1e-6))


def same_run(a, b):
    """兩個 Result 逐位相同（淨值、開盤淨值、個股比例、交易明細全部欄位）。"""
    n = np.array_equal(a.nav.to_numpy(), b.nav.to_numpy())
    d = all(np.array_equal(a.daily[c].to_numpy(float), b.daily[c].to_numpy(float), equal_nan=True) for c in ('navO', 'stockfrac', 'B'))
    tr = a.trades.shape == b.trades.shape and all(
        (a.trades[c].astype(str).to_numpy() == b.trades[c].astype(str).to_numpy()).all() for c in a.trades.columns if c != 'score')
    return bool(n and d and tr)


# ================================================================ A 不加掛勾＝原版
pub = {'v3': (T.V3 / 'nav_2008_2026_v3.csv.gz', T.V3 / 'trades_v3.csv.gz', T.V3 / 'results_v3.json'),
       'v2': (T.V2 / 'nav_2008_2026_v2.csv.gz', T.V2 / 'trades_v2.csv.gz', T.V2 / 'results_v2.json')}
BASE = {}
for ver in ('v3', 'v2'):
    nf, tf, rf = pub[ver]
    navref = pd.read_csv(nf, index_col=0, parse_dates=True)
    trref = pd.read_csv(tf, dtype={'code': str})
    resref = json.loads(rf.read_text())['versions']
    for rule, vname in (('B2', 'V_BRIDGE'), ('MASK', 'V_MASK')):
        t0 = time.time()
        r = T.run(version=ver, rule=rule)
        TIMES[f'run_{ver}_{vname}_s'] = round(time.time() - t0, 2)
        if rule == 'B2':
            BASE[ver] = r
        ref = navref[vname]
        same_idx = bool(r.nav.index.equals(ref.index))
        dmax = float((r.nav.round(2) - ref).abs().max()) if same_idx else None
        nd = int((r.nav.round(2) != ref).sum()) if same_idx else None
        teq = trades_equal(r.trades, trref[trref['version'] == vname])
        rv = resref[vname]
        x = r.trades[r.trades['why'] != 'open_end']
        D0, DE = r.nav.index[0], r.nav.index[-1]
        nums = dict(final_nav=[float(r.nav.iloc[-1]), rv['final_nav']], cagr=[T.K.cagr(r.nav, D0, DE), rv['cagr']], maxdd=[T.K.dd_info(r.nav), rv['maxdd']],
                    n_closed=[int(len(x)), rv['n_closed']], n_all=[int(len(r.trades)), rv['n_all']])
        num_ok = all(a == b for a, b in nums.values())
        rec(f'A_{ver}_{vname}_無掛勾等於公布', same_idx and dmax == 0 and nd == 0 and teq and num_ok,
            n_days=len(r.nav), nav_max_abs_diff_rounded2=dmax, n_days_differ=nd, trades_same=teq, n_trades=len(r.trades), numbers_same=num_ok,
            final_nav=nums['final_nav'][0], cagr_cal=nums['cagr'][0], maxdd=nums['maxdd'][0]['maxdd'])
        del r

# 開盤淨值、個股比例、旗標＝long_base_v3 基底；成本 ×2
LBD = T.AG / 'long_base_v3'
for ver in ('v3', 'v2'):
    for cost, fn in (('strict', f'base_daily_{ver}.csv.gz'), ('x2', f'base_daily_{ver}_x2.csv.gz')):
        b = pd.read_csv(LBD / fn, parse_dates=['date']).set_index('date')
        r = BASE[ver] if cost == 'strict' else T.run(version=ver, cost=cost)
        rel = {c: float(((r.daily[c] - b[c]).abs() / b[c].abs().clip(lower=1e-12)).max()) for c in ('navC', 'navO', 'stockfrac', 'e50C', 'e50O')}
        flags = bool((r.daily['exec_day'].values == b['exec_day'].astype(bool).values).all() and (r.daily['sig_day'].values == b['sig_day'].astype(bool).values).all())
        ok = r.daily.index.equals(b.index) and max(rel.values()) < 1e-12 and flags
        rec(f'A_{ver}_{cost}_開盤淨值與個股比例等於基底', ok, max_rel_diff=rel, flags_same=flags, file=fn)

# 20 條路徑＝results_v3 paths20（v3 V_BRIDGE）
t0 = time.time()
p20 = T.paths20(version='v3')
TIMES['paths20_v3_s'] = round(time.time() - t0, 1)
ref20 = json.loads((T.V3 / 'results_v3.json').read_text())['versions']['V_BRIDGE']
kk = ('cagr_full_median', 'cagr_full_min', 'cagr_full_max', 'maxdd_median', 'maxdd_worst')
pp_ok = all(abs(p20[k] - ref20['paths20'][k]) < 1e-12 for k in kk)
per_ok = all(abs(p20['paths'][key]['cagr_full'] - ref20['paths'][key]['cagr_full']) < 1e-12 and p20['paths'][key]['n_all'] == ref20['paths'][key]['n_all'] for key in ref20['paths'])
rec('A_v3_20條路徑等於公布', pp_ok and per_ok, mine={k: p20[k] for k in kk}, ref={k: ref20['paths20'][k] for k in kk}, per_path_same=per_ok)

# ================================================================ B 參數直通＝既有引擎
P, U = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2')
sg = T.s10lib.make_signal_s10(P, U, RT, shift=0); S2, _ = T.s10lib.variant_S(sg, 'E0')
kw0 = dict(cost=T.COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False)
for name, mine_kw, ref_fn in (
        ('div8_S51_S70_D8', dict(div=8), lambda: T.L.simulate_s47(P, S2, U, ndiv=8, idle='e50', **kw0)),
        ('idle_cash_S54', dict(idle='cash'), lambda: T.L.simulate_s47(P, S2, U, ndiv=None, idle='cash', **kw0)),
        ('WN_lock_S8主格寫法', dict(sizing='WN', lock=True), lambda: T.s10lib.simulate_s10(P, S2, U, **{**kw0, 'sizing': 'WN', 'lock': True})),
        ('sat60_div12', dict(sat_w=0.6, div=12), lambda: T.L.simulate_s47(P, S2, U, ndiv=12, idle='e50', **{**kw0, 'sat_w': 0.6}))):
    r = T.run(version='v3', **mine_kw)
    T._set_version('v3')
    nav2, lg2, st2 = ref_fn()
    ok = np.array_equal(r.nav.to_numpy(), nav2.to_numpy()) and trades_equal(r.trades, lg2.drop(columns=['j']))
    rec(f'B_{name}_等於既有引擎', ok, final_mine=float(r.nav.iloc[-1]), final_ref=float(nav2.iloc[-1]), n_trades=len(r.trades),
        differs_from_base=bool(not np.array_equal(r.nav.to_numpy(), BASE['v3'].nav.to_numpy())))
del sg, S2

# ================================================================ C 掛勾換成與原版相同的函式 → 結果不變
b3 = T.run(version='v3')
ident = {
    'selector_回傳原名單': dict(selector=lambda c: list(c.default_targets)),
    'selector_回傳代號字串': dict(selector=lambda c: [str(c.P.COLS[j]) for j in c.default_targets]),
    'selector_名單加續抱集合': dict(selector=lambda c: dict(targets=list(c.default_targets), keep=list(c.default_keep))),
    'exit_replace_重寫原版E0': dict(exit=lambda c: (('rule' if c.is_sig else 'ma_daily') if c.x_default else False), exit_replace=True),
    'exit_附加_永不賣': dict(exit=lambda c: False),
    'entry_原樣': dict(entry=lambda c: c.order),
    'size_原樣': dict(size=lambda c: c.u),
    'account_None': dict(account=lambda c: None),
    'account_空dict與idle_e50': dict(account=lambda c: {'idle': 'e50'}),
}
ident['全部一起'] = dict(selector=lambda c: dict(targets=list(c.default_targets), keep=list(c.default_keep)),
                       exit=lambda c: (('rule' if c.is_sig else 'ma_daily') if c.x_default else False), exit_replace=True,
                       entry=lambda c: c.order, size=lambda c: c.u, account=lambda c: {'idle': 'e50', 'block_buys': False})
for name, kw in ident.items():
    r = T.run(version='v3', **kw)
    rec(f'C_{name}_結果不變', same_run(r, b3), final=float(r.nav.iloc[-1]))
r = T.run(version='v2', exit=lambda c: (('rule' if c.is_sig else 'ma_daily') if c.x_default else False), exit_replace=True,
          selector=lambda c: list(c.default_targets), size=lambda c: c.u, entry=lambda c: c.order)
rec('C_v2_全部原樣掛勾_結果不變', same_run(r, BASE['v2']))

# ================================================================ D 會改變結果的掛勾（預期方向事先寫在 expect）
e50 = T.bench_nav()


def cg(nav):
    return T.K.cagr(nav, nav.index[0], nav.index[-1])


# D1 全期不買股：預期 0 筆交易、個股比例恆 0；帳戶在第二個交易日（2008-01-03）開盤把 100 萬買進 0050，之後逐日報酬與 0050 完全相同；
#    第一天報酬＝0050 當天「開盤→收盤」扣一次買進成本（小於 0）。
#    （初版預期寫「年化比 0050 低 0～0.5 個百分點」，實跑高 0.10：0050 基準從 2008-01-02 收盤起算，帳戶 01-03 開盤才進場，
#      躲過 01-03 開盤跳空；這是預期寫錯，不是工具錯，改成下面可精確核對的寫法。）
r = T.run(version='v3', account=lambda c: {'block_buys': True})
d = (cg(r.nav) - cg(e50)) * 100
rn = r.nav.pct_change(); re_ = e50.reindex(r.nav.index).pct_change()
dmax = float((rn.iloc[2:] - re_.iloc[2:]).abs().max())
P_, _ = T.panel(); t1 = P_.t0 + 1
first = float(r.nav.iloc[1] / 1e6 / (P_.E50[t1] / P_.E50O[t1]) - 1)
rec('D1_帳戶掛勾全期擋買_等於0050', len(r.trades) == 0 and float(r.daily['stockfrac'].max()) == 0.0 and dmax < 1e-12 and -0.01 < first < 0,
    expect='0 筆交易；個股比例恆 0；第 3 天起逐日報酬＝0050；第 2 天＝0050 開盤→收盤扣買進成本（−1%～0）', n_trades=len(r.trades),
    daily_ret_maxdiff_from_day3=dmax, first_day_cost=first, cagr_cal=cg(r.nav), cagr_0050_from_close_0102=cg(e50), diff_pp=d,
    original_expect='年化比 0050 低 0～0.5 個百分點（寫錯：沒考慮進場在 01-03 開盤）')

# D2 每檔金額減半：預期平均個股比例約為原版一半（0.35～0.65 倍）；筆數不多於原版，且少掉的集中在 2020-10-26 前（整股限制：
#    目標減半後買不起一張的股票變多，blk_lot 增加），2020-10-26 起筆數差 ±15% 內。
#    （初版預期寫「全期筆數 ±15%」，實跑 −15.2%：少掉的是整股限制擋下的買進；改成分前後段核對。）
r = T.run(version='v3', size=lambda c: 0.5 * c.u)
q = float(r.daily['stockfrac'].mean() / b3.daily['stockfrac'].mean()); nt = len(r.trades) / len(b3.trades)
ODD = pd.Timestamp('2020-10-26')
npost, npost0 = int((r.trades['ent_date'] >= ODD).sum()), int((b3.trades['ent_date'] >= ODD).sum())
rec('D2_金額掛勾減半_個股比例約半', 0.35 < q < 0.65 and nt <= 1.0 and 0.85 < npost / npost0 < 1.15 and r.stats['blk_lot'] > b3.stats['blk_lot'],
    expect='平均個股比例 0.35～0.65 倍；筆數 ≤ 原版；2020-10-26 起筆數 ±15%；整股擋下次數增加',
    stockfrac_ratio=q, trades_ratio=nt, n_post_odd=npost, n_post_odd_base=npost0, blk_lot=r.stats['blk_lot'], blk_lot_base=b3.stats['blk_lot'],
    cagr_cal=cg(r.nav), cagr_base=cg(b3.nav), original_expect='全期筆數 ±15%（實跑 −15.2%，原因＝2020-10 前整股限制）')

# D3 月中停損（非換股日收盤持有期含息報酬 < −15% → 次日開盤賣，只賣不補）：預期有停損筆數、平均持有天數縮短、
#    每筆 stop15 都在觸發日的次一個交易日（或之後，遇跌停／無開盤順延）賣出、觸發日都不是訊號日。
#    （初版另寫「筆數增加」，實跑已平倉筆數與原版同為 619：月中賣掉的空位要到下個換股日才補，筆數不一定增加；這條拿掉。）
TRIG = {}


def stop15(c):
    if not c.is_sig and c.p['g'] < 0.85:
        TRIG[(c.j, c.p['e'])] = c.t
        return 'stop15'
    return False


r = T.run(version='v3', exit=stop15)
tj = r.trades_j; s = tj[tj['why'] == 'stop15']
lag_ok = all(int(x.exit_t) >= TRIG[(int(x.j), int(x.ent_t))] + 1 for x in s.itertuples())
lag1 = float(np.mean([int(x.exit_t) == TRIG[(int(x.j), int(x.ent_t))] + 1 for x in s.itertuples()])) if len(s) else None
cl = r.trades[r.trades['why'] != 'open_end']; cl0 = b3.trades[b3.trades['why'] != 'open_end']
nonsig = all(not bool(T.panel()[0].IDX[TRIG[(int(x.j), int(x.ent_t))]] in set(pd.to_datetime([q_['sig_date'] for q_ in r.signals]))) for x in s.itertuples())
rec('D3_出場掛勾月中停損15', len(s) > 0 and cl['hold_days'].mean() < cl0['hold_days'].mean() and lag_ok and nonsig,
    expect='有停損筆數、平均持有天數縮短、賣出日≥觸發日＋1、觸發日不是訊號日', trigger_not_sig_day=nonsig, original_expect='另有「筆數增加」（拿掉，理由見程式註解）', n_stop=len(s), n_closed=len(cl), n_closed_base=len(cl0),
    hold_mean=float(cl['hold_days'].mean()), hold_mean_base=float(cl0['hold_days'].mean()), share_sold_next_day=lag1, cagr_cal=cg(r.nav), cagr_base=cg(b3.nav))

# D4 帳戶回撤上限（前一天收盤淨值距歷史高點 < −25%：清空個股、停買、空位留現金；回到 −10% 以內恢復）：預期全期最大回撤比原版淺
#    有狀態的掛勾寫成工廠函式：每次 run 呼叫 make_ddcap() 產生新實例（MON-07 錯 5）。
def make_ddcap(lo=-0.25, hi=-0.10):
    state = dict(on=False)

    def ddcap(c):
        h = c.nav_hist
        dd = h[-1] / h.max() - 1
        if not state['on'] and dd < lo:
            state['on'] = True
        elif state['on'] and dd > hi:
            state['on'] = False
            return {'idle': 'e50'}
        if state['on']:
            return {'flag': 'all', 'why': 'ddcap', 'block_buys': True, 'idle': 'cash'}
        return None
    return ddcap


r = T.run(version='v3', account=make_ddcap())
md, md0 = float((r.nav / r.nav.cummax() - 1).min()), float((b3.nav / b3.nav.cummax() - 1).min())
rec('D4_帳戶掛勾回撤上限25', md > md0 and (r.trades['why'] == 'ddcap').sum() > 0, expect='全期最大回撤比原版淺', maxdd=md, maxdd_base=md0,
    n_ddcap_sells=int((r.trades['why'] == 'ddcap').sum()), n_account_days=len(r.account_log), cagr_cal=cg(r.nav), cagr_base=cg(b3.nav))

# D5 選股只取前 5 名：預期平均持股檔數下降、交易筆數減少
r = T.run(version='v3', selector=lambda c: list(c.default_targets)[:5])
rec('D5_選股掛勾只取前5', r.daily['npos'].mean() < b3.daily['npos'].mean() and len(r.trades) < len(b3.trades), expect='平均持股檔數下降、筆數減少',
    npos_mean=float(r.daily['npos'].mean()), npos_mean_base=float(b3.daily['npos'].mean()), n_trades=len(r.trades), n_trades_base=len(b3.trades))

# D6 進場掛勾：剔除 2010 年以前的買進 → 2010 年以前 0 筆進場、2010 起照常
r = T.run(version='v3', entry=lambda c: [] if c.date < pd.Timestamp('2010-01-01') else c.order)
pre = int((r.trades['ent_date'] < pd.Timestamp('2010-01-01')).sum())
rec('D6_進場掛勾2010前不買', pre == 0 and len(r.trades) > 0 and float(r.daily['stockfrac'].loc[:'2009-12-31'].max()) == 0.0, expect='2010 前 0 筆、之後有交易',
    n_pre2010=pre, n_trades=len(r.trades))

# ================================================================ E 成績單
try:
    T.report(b3)  # noqa
    rec('E_report沒給試驗數要報錯', False)
except TypeError:
    rec('E_report沒給試驗數要報錯', True)
try:
    T.report(b3, n_trials=None)
    rec('E_report試驗數None要報錯', False)
except ValueError:
    rec('E_report試驗數None要報錯', True)
led = list(csv.reader(open(T.AG / 'data_monitor' / 'trial_ledger.csv', encoding='utf-8')))
NT = int(led[-1][2])
rp = T.report(b3, n_trials=NT, bench='0050')
rl = T.LB.report(T.LB.base_nav('v3'), NT, bench=T.LB.e50_nav('v3'))
eq = all(abs(rp['seg'][k][m] - rl['seg'][k][m]) < 1e-9 for k in rp['seg'] for m in ('CAGR', 'maxDD', 'sharpe', 'dsr')) and \
    all(abs(rp['bears'][k]['mdd'] - rl['bears'][k]['mdd']) < 1e-12 for k in rp['bears']) and rp['yearly'].keys() == rl['yearly'].keys()
rec('E_report等於longlib直接算', eq, n_trials_used=NT, ledger_last_row=led[-1][0], full_CAGR245=rp['seg']['全期']['CAGR'], full_maxDD=rp['seg']['全期']['maxDD'],
    bears={k: round(v['mdd'] * 100, 2) for k, v in rp['bears'].items()})
rb2 = T.report(T.run(version='v3', size=lambda c: 0.5 * c.u), n_trials=NT)
rec('E_report_base對照可用', 'vs_bench' in rb2 and abs(rb2['bench']['seg']['全期']['CAGR'] - rl['seg']['全期']['CAGR']) < 1e-12,
    vs_base_full_CAGR_pp=rb2['vs_bench']['seg']['全期']['CAGR_pp'])


# ================================================================ G MON-07 修正的測試
# G1 entry 回傳值檢查（錯 2）：加已持有、重複、不在候選裡 → ValueError；回傳 None → ValueError
def _held_plus(c):
    return list(c.order) + list(c.pos)[:1] if c.pos else list(c.order)


for name, fn in (('加已持有股票', _held_plus), ('重複第1名', lambda c: list(c.order) + list(c.order)[:1]),
                 ('加不在候選裡的股票', lambda c: list(c.order) + [int(c.P.ci['2330'])] if int(c.P.ci['2330']) not in c.order else list(c.order)),
                 ('回傳None', lambda c: None)):
    try:
        T.run(version='v3', entry=fn)
        rec(f'G1_entry_{name}_要報錯', False)
    except ValueError as e:
        rec(f'G1_entry_{name}_要報錯', True, msg=str(e)[:120])
r = T.run(version='v3', entry=lambda c: list(reversed(c.order)))
rec('G1_entry_合法重排可跑且結果改變', not np.array_equal(r.nav.to_numpy(), b3.nav.to_numpy()), final=float(r.nav.iloc[-1]))

# G2 size 回傳值檢查與警告（錯 3）
for name, fn in (('NaN', lambda c: float('nan')), ('負數', lambda c: -1e6), ('無限大', lambda c: float('inf')), ('非數字', lambda c: 'abc')):
    try:
        T.run(version='v3', size=fn)
        rec(f'G2_size_{name}_要報錯', False)
    except ValueError as e:
        rec(f'G2_size_{name}_要報錯', True, msg=str(e)[:120])
r = T.run(version='v3', size=lambda c: 0.0)
rec('G2_size_0_等於不買', len(r.trades) == 0 and float(r.daily['stockfrac'].max()) == 0.0)
r = T.run(version='v3', size=lambda c: 5 * c.u)
wc = r.hook_warning_counts
rec('G2_size_超過可用資金_有警告', wc.get('size_over_avail', 0) > 0 and wc.get('size_min_frac_skip', 0) > 0 and wc['size_min_frac_skip'] == r.stats['blk_min']
    and float(r.daily['navC'].min()) > 0, counts=wc, blk_min=r.stats['blk_min'], n_trades=len(r.trades))
r = T.run(version='v3', size=lambda c: c.u); wc = r.hook_warning_counts
rec('G2_size_原樣_結果不變且警告數＝引擎計數', same_run(r, b3) and wc.get('size_min_frac_skip', 0) == b3.stats['blk_min']
    and wc.get('size_over_avail', 0) >= b3.stats['shrunk'] + b3.stats['skip_cash'],
    note='原版本來就有「現金不足縮量」與「不到一半不買」；掛勾開著時這些照實記成警告，數目＝引擎計數', counts=wc,
    blk_min=b3.stats['blk_min'], shrunk=b3.stats['shrunk'], skip_cash=b3.stats['skip_cash'])

# G3 防前視（錯 1）：account 的 v50、B 是前一天收盤；cash＋v50＋持股＝前一天收盤淨值；navO_today 2015-01-05 前 NaN；
#    entry／size 在 2015-01-05 前 cash、v50、B、eq、sv 為 NaN、之後有限
REC = dict(acc=[], buy=[])


def acc_probe(c):
    REC['acc'].append((c.t, c.v50, c.B, c.cash + c.v50 + sum(p['v'] for p in c.pos.values()), c.nav_hist[-1], c.navO_today))
    return None


def size_probe(c):
    REC['buy'].append((c.t, c.cash, c.v50, c.B, c.eq, c.sv))
    return c.u


r = T.run(version='v3', account=acc_probe, size=size_probe)
TE = T._STATE['t_e50o']; P_, _ = T.panel()
A = np.array([x[:5] for x in REC['acc']], float); nO = np.array([x[5] for x in REC['acc']], float)
Bc = r.daily['B'].to_numpy(); tt = A[:, 0].astype(int) - P_.t0
b_ok = float(np.max(np.abs(A[:, 2] / Bc[tt - 1] - 1), where=Bc[tt - 1] > 0, initial=0))
nav_ok = float(np.max(np.abs(A[:, 3] / A[:, 4] - 1)))
pre = A[:, 0] < TE
nO_ok = bool(np.isnan(nO[pre]).all() and np.isfinite(nO[~pre]).all())
Bu = np.array(REC['buy'], float); preb = Bu[:, 0] < TE
buy_ok = bool(np.isnan(Bu[preb, 1:]).all() and np.isfinite(Bu[~preb, 1:]).all() and preb.any() and (~preb).any())
rec('G3_防前視_account與buy的ctx', b_ok < 1e-12 and nav_ok < 1e-12 and nO_ok and buy_ok and same_run(r, b3),
    account_B_vs_prev_close_B_maxrel=b_ok, account_cash_v50_pos_vs_prev_nav_maxrel=nav_ok, navO_today_nan_before_2015_01_05=nO_ok,
    buy_fields_nan_before_and_finite_after=buy_ok, n_account_calls=len(A), n_size_calls=len(Bu), e50_open_from=str(P_.IDX[TE].date()),
    result_unchanged=same_run(r, b3))
# G4 report(bench='base') 對齊全部參數（錯 4）：MASK、shift=2、sat_w=0.6＋div=12、idle='cash'、v2＋x2 的無掛勾版本，相對 base 差 0
for name, kw in (('MASK', dict(rule='MASK')), ('shift2', dict(shift=2)), ('sat60_div12', dict(sat_w=0.6, div=12)), ('idle_cash', dict(idle='cash')),
                 ('v2_x2_150萬', dict(version='v2', cost='x2', capital=1.5e6))):
    rp = T.report(T.run(**kw), n_trials=NT)
    z = max([abs(x) for blk in rp['vs_bench']['seg'].values() for x in blk.values()] + [abs(x) for x in rp['vs_bench']['bears_pp'].values()])
    rec(f'G4_report_base對齊_{name}_無掛勾差0', z == 0.0, max_abs_diff=z)
try:
    T.report(b3.nav, n_trials=NT)
    rec('G4_report_只給Series且bench=base要報錯', False)
except ValueError:
    rec('G4_report_只給Series且bench=base要報錯', True)

# G5 有狀態掛勾（錯 5）：同一個實例連跑兩次結果不同（狀態殘留，示範為什麼要用工廠）；工廠每次新實例 → 兩次相同；
#    paths20(factory=...) 每條路徑新實例：抽兩條和單獨用新實例跑的結果相同
h = make_ddcap()
ra, rb_ = T.run(version='v3', account=h), T.run(version='v3', account=h)
rf1, rf2 = T.run(version='v3', account=make_ddcap()), T.run(version='v3', account=make_ddcap())
p20f = T.paths20(version='v3', factory=lambda: dict(account=make_ddcap()))
one = T.run(version='v3', shift=3, capital=2e6, account=make_ddcap())
one_ok = abs(p20f['paths']['200萬|+3']['cagr_full'] - T.K.cagr(one.nav, one.nav.index[0], one.nav.index[-1])) < 1e-15
rec('G5_有狀態掛勾_工廠函式', same_run(rf1, rf2) and one_ok, reused_instance_same_twice=same_run(ra, rb_), factory_same_twice=same_run(rf1, rf2),
    paths20_factory_path_matches_fresh_run=one_ok, note='reused_instance_same_twice 可能為 True（若第一次跑完狀態剛好回到 off），重點是工廠版一定相同')

# ================================================================ F 掛勾跑完後原版仍不變
for ver in ('v3', 'v2'):
    r = T.run(version=ver)
    rec(f'F_{ver}_掛勾後原版仍逐位相同', same_run(r, BASE[ver]))

out = dict(說明='LONG-TOOL 驗收（verify_longtool.py）。pass_all＝全部項目通過。', pass_all=all(v['pass_'] for v in CHK.values()), n_checks=len(CHK),
           n_fail=sum(not v['pass_'] for v in CHK.values()), checks=CHK, engine_sha=T.SRC_SHA, panel_load_s=T._STATE['load_s'], times_s=TIMES,
           total_runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb(),
           註=dict(試驗數='E 項只檢查 report 的機制；n_trials 取 trial_ledger.csv 最後一列只是示範，不是任何研究結論。D 項的數字是工具測試，不是研究結果。'))
(OUTD / 'rerun_b_longtool_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print('pass_all', out['pass_all'], out['n_checks'], 'fail', out['n_fail'], out['total_runtime_s'], 's', out['maxrss_mb'], 'MB')
sys.exit(0 if out['pass_all'] else 2)
