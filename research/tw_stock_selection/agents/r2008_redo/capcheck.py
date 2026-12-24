#!/usr/bin/env python3
"""R2008 容量檢核（PREREG 四之二；交易研究員 13 項＋D.2 九點）。只出比例、次數、金額分布；**不輸出任何報酬、淨值、代號、名單**。
  python3 -I -B capcheck.py            正式跑（一次；CAPCHECK.json 已存在就拒跑）→ agents/r2008_redo/CAPCHECK.json（＋CAPCHECK.sha256 由執行者另記）
  python3 -I -B capcheck.py --dry      乾跑：只跑 2 格 × 2 條路徑、輸出寫 scratchpad/r2008/dry/，結構檢查後刪除
門禁（K9）：PERIODS.txt＋雜湊＋核對檔、PREREG、資料版本雜湊、CODE.sha256；任一不符 → 拒跑。除權息主口徑 DIV-U1（D-314 ①）。
期間：只算開發窗（PERIODS.txt DEV_START～DEV_END）的換股執行日；面板截斷到 DEV_END（K3），保留窗不碰。
做法：每格每條路徑跑一次引擎（與 dev.py 同一套 r2008lib.run_cell），用 longtool 的 size 掛勾（原樣回傳 ctx.u，不改行為）記下每一筆「要買」的目標金額，
      用 account 掛勾在每天開盤記下「已標記要賣但還沒賣掉」的持股（算跌停順延天數）；交易明細只取金額與日期，不取報酬欄。
各項定義（寫死；交易研究員簽核時逐項確認）：
  #1 每檔目標金額＝引擎 u（(開盤估淨值−底倉)÷10），每個執行日取平均，報各路徑最小值與中位數；另報「每個執行日把帳戶當成剛好 c 元」口徑（c×衛星比例÷10）。
  #2 一張的金額＝每筆要買的股票在執行日的收盤 ×1,000：中位數、第 75、90 百分位。
  #3 整張可建比例＝每個執行日 Σ實買金額 ÷ Σ目標金額（買不起、不到一半不買者實買記 0）；報中位數、最小值、≥60% 的日數占比；2008～2012、2013～2018 分段。
      MON C1：名額已滿（ctx.free ≤ 0）、沒有開盤價、開盤漲停的候選**不進 #3**（量的是整張建不建得起），這三類另報次數（excluded_from_3）。
      過關＝中位數 ≥ 60% 且 ≥60% 的日數占比 ≥ 2/3。
  #4 實際持有檔數（D-338；MON_R2008_CAPCHECK_DEF.txt 一）：兩口徑（r2008lib.held_ratios），名義 0 的月份不計：
     (A) 現行口徑＝執行日收盤持股檔數 ÷ min(10, 當月名單檔數)（含名單外續抱股，可 > 1）；
     (B) 名單內口徑＝名單內持有檔數 ÷ min(10 − 名單外續抱檔數, 名單內持有＋有名額、可成交卻沒買到的檔數)；名單外續抱占滿名額的月份為 nan、不計並另報月數。
     過關＝(A)、(B) 中位數都 ≥ 80%（r2008lib.hold_pass）；兩口徑數字與各自旗標（#4a_pass、#4b_pass）都輸出。門檻 80% 不變。
  #5 執行日成交值 < 1,000 萬的名額占比（分段報）。
  #6 參與率：實買金額 ÷ 當日成交值；超過 1% 的金額占比；另報超過 0.34% 的金額占比（D2-4：以 2020-03-23 新制比例套用於舊制，僅供參考）。
  #7 開盤漲停不買次數、跌停順延賣出次數、單筆最長順延天數；2008 年第四季另列（D2-5）。幅度＝v3 口徑（2015-06-01 前 7%、2008-10-13～10-24 跌幅 3.5%）。
  #8 處置：要買的股票在執行日落在官方處置期間（agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv，2003 起；上市）的次數；全額交割：倉庫無歷史名單，寫「未排除」。
  #9 D1 格：執行日底倉簿記 B ≥ 一張 0050（0050 原始收盤 ×1,000）的日數占比；過關＝≥ 2/3（判定路徑逐條）；D2 不適用。
      0050 原始收盤：2015-01-05 起用 scratchpad eng/cache 的 e50_ohlc.csv；之前用 raw/tsd_extra_new/7e6e6ed4/daily_early（官方早期日 K，只取 0050 收盤；
      **此來源屬未入帳的早期日 K，只用於本項容量比例、不進任何報酬；須總監核可，否則本項只報 2015 年起**）。
      2015-01-05 以前沒有 0050 開盤價，引擎用前一日收盤代替（D2-8）。現金利率與利率＝0 情境屬 B-VOL，見 dev.py。
  #10 零股：2020-10-26 前整股（開發窗全在整股時代），寫入結果。
  #11 實買金額 < 50,125 元（2.8 折時最低手續費 20 元開始高於費率）與 < 23,392 元（6 折）的筆數；筆數 ×20 元 ÷ Σ目標金額。
  #12 判定路徑（200／300／500 萬 × 位移 0～3）每一條都要過 #3、#4（D1 另加 #9）；100、150 萬只報告。
  #13 本檔即為程式算出並存檔的結果。
處置（PREREG 四之二）：任一判定路徑 #3、#4、#9 不過 → 該格標「容量不可執行」（Q5 不過）；100 萬不過只加註。另報 D1、D2 各被標掉幾格（D2-2）。"""
import sys, json, time, resource, gc, shutil
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

DRY = '--dry' in sys.argv
OUTDIR = R.dry_dir('capcheck') if DRY else H
OUT = OUTDIR / ('CAPCHECK_dry.json' if DRY else 'CAPCHECK.json')
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()

PER = R.read_periods()
R.check_prereg()
R.check_data()
if not DRY:
    R.check_code()
    R.refuse_if_exists(OUT)
    R.kcheck_gate(('k1k2', 'k3'))                       # MON 建議 3：K1～K3 通過後才做容量檢核
OUTDIR.mkdir(parents=True, exist_ok=True)

R.set_div('U1')
T = R.engine()
DEPS_SHA = R.check_deps()
if not DRY:
    R.run_log_start('capcheck')
P0, U0 = T.panel()
P, U = R.truncate(P0, U0, PER.DEV_END)
assert str(P.IDX[P.t0].date()) == PER.DEV_START and str(P.IDX[-1].date()) == PER.DEV_END
Z, _F = R.scores(P0, 'B2')
del _F; gc.collect()
IDX = P.IDX
SEG1_END = pd.Timestamp(PER.Q4_SEG1_END)
ODD = pd.Timestamp('2020-10-26')
assert IDX[-1] < ODD

# 0050 原始收盤（#9）
e50 = pd.read_csv(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')['close']
early = []
for f in sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'code', 'close'])
    d = d[d['code'].astype(str) == '0050']
    if len(d):
        early.append(d)
e50_early = pd.concat(early).assign(date=lambda x: pd.to_datetime(x['date'])).set_index('date')['close'].astype(float).sort_index() if early else pd.Series(dtype=float)
E50RAW = pd.concat([e50_early[e50_early.index < pd.Timestamp('2015-01-05')], e50[e50.index >= pd.Timestamp('2015-01-05')]]).sort_index()
E50RAW = E50RAW[~E50RAW.index.duplicated(keep='last')].reindex(IDX).ffill()
SER = (OUTDIR / 'series') if DRY else (H / 'series')
SER.mkdir(parents=True, exist_ok=True)
E50F = SER / 'capcheck_e50raw.csv'
pd.DataFrame({'close': E50RAW}).to_csv(E50F, float_format='%.4f')
EARLY_FILES = sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet'))
C2 = dict(e50raw_series_file=str(E50F.relative_to(H)) if not DRY else 'dry', e50raw_series_sha256=R.sha(E50F),
          early_daily_files_sha256_of_list=R.hashlib.sha256('\n'.join(f'{R.sha(f)}  {f.relative_to(R.RS)}' for f in EARLY_FILES).encode()).hexdigest(),
          n_early_files=len(EARLY_FILES), e50_ohlc_sha256=R.sha(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv'),
          disposal_sha256=R.sha(R.AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv'),
          CODE_sha256=R.sha(H / 'CODE.sha256') if (H / 'CODE.sha256').exists() else None, DEPS_sha256=DEPS_SHA)

# 處置名單（#8）
disp = pd.read_csv(R.AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv', dtype={'code': str}, parse_dates=['start', 'end'])
DISP = {}
for c, a, b in zip(disp['code'], disp['start'], disp['end']):
    DISP.setdefault(c, []).append((a, b))


def in_disp(code, d):
    return any(a <= d <= b for a, b in DISP.get(code, ()))


def one(cell, cap, shift):
    a, b, c, d = cell.split('-')
    sw = R.D_SATW[d]
    rec = []                                            # (t, j, u)
    skip = dict(noslot=0, noopen=0, limup=0)
    flag_first = {}                                     # (j, e) → 第一次在開盤看到 flag 的 t
    flag_days = {}

    def size(ctx):
        t, j = int(ctx.t), int(ctx.j)
        cat = R.cap_category(P, t, j, ctx.free)
        if cat is not None:
            skip[cat] += 1; return ctx.u
        rec.append((t, j, float(ctx.u)))
        return ctx.u

    def account(ctx):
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
    npos = T.K.npos_series(P, lg).reindex(IDX) if len(lg) else pd.Series(0.0, index=IDX)
    Bs = r.st['B']
    Bser = (Bs if isinstance(Bs, pd.Series) else pd.Series(np.asarray(Bs, float)[-len(IDX):], index=IDX[-len(np.asarray(Bs)):])).reindex(IDX)
    rows = pd.DataFrame(rec, columns=['t', 'j', 'u'])
    rows = rows[rows['t'] <= P.T - 1]
    rows['bought'] = [bought.get((t, j), 0.0) for t, j in zip(rows['t'], rows['j'])]
    rows['date'] = IDX[rows['t'].to_numpy()]
    rows['code'] = [str(P.COLS[j]) for j in rows['j']]
    rows['C'] = P.C[rows['t'].to_numpy(), rows['j'].to_numpy()]
    rows['O'] = P.O[rows['t'].to_numpy(), rows['j'].to_numpy()]
    rows['AMT'] = P.AMT[rows['t'].to_numpy(), rows['j'].to_numpy()]
    out = {}
    if len(rows):
        g = rows.groupby('t')
        day = pd.DataFrame(dict(u=g['u'].mean(), su=g['u'].sum(), sb=g['bought'].sum()))
        day['ratio'] = day['sb'] / day['su']
        day['date'] = IDX[day.index.to_numpy()]
        # 「帳戶剛好 c 元」口徑：每檔預算＝c×sw÷10，整股、5% 成交值上限
        bc = cap * sw / 10.0
        lot = rows['O'] * 1000.0
        nl = np.floor(bc / lot); capl = np.floor(0.05 * rows['AMT'] / lot)
        nl = np.minimum(nl, np.where(np.isfinite(capl), capl, 0)); nl = np.where(np.isfinite(nl), nl, 0)
        rows['c_ratio'] = nl * lot / bc
        cday = rows.groupby('t')['c_ratio'].mean()
        seg = lambda s: dict(all=s, seg1=s[day['date'] <= SEG1_END], seg2=s[day['date'] > SEG1_END])
        r3 = {}
        for k, s in seg(day['ratio']).items():
            r3[k] = dict(median=float(s.median()) if len(s) else None, min=float(s.min()) if len(s) else None,
                         share_ge60=float((s >= 0.6).mean()) if len(s) else None, n_days=int(len(s)))
        n_fail = rows[rows['bought'] == 0].groupby('t').size().to_dict()          # D-338：有名額、可成交卻沒買到的名單檔數
        hr = R.held_ratios(P, lg, r.S2['info'], n_fail)
        hold = [a_ for a_, _ in hr.values()]; hold_in = [b_ for _, b_ in hr.values()]
        hp = R.hold_pass(hold, hold_in)
        b_amt = rows.loc[rows['bought'] > 0]
        amt_tot = float(b_amt['bought'].sum())
        e5 = rows['AMT'] < 1e7
        out = {
            '#1_target_per_stock': dict(min=float(day['u'].min()), median=float(day['u'].median()),
                                        c_account_ratio_median=float(cday.median()), c_account_ratio_min=float(cday.min())),
            '#2_lot_value': dict(median=float((rows['C'] * 1000).median()), p75=float((rows['C'] * 1000).quantile(0.75)), p90=float((rows['C'] * 1000).quantile(0.90))),
            '#3_fill_ratio': r3,
            '#3_pass': bool(r3['all']['median'] is not None and r3['all']['median'] >= 0.6 and r3['all']['share_ge60'] >= 2 / 3),
            '#4_held_over_nominal': dict(median=float(np.median(hold)) if hold else None, min=float(np.min(hold)) if hold else None, n=len(hold)),
            '#4b_in_list': dict(median=hp['median_B'], min=hp['min_B'], n=hp['n_B'], n_months_offlist_full_not_counted=hp['n_B_nan']),
            '#4a_pass': hp['pass_A'], '#4b_pass': hp['pass_B'],
            '#4_pass': hp['pass'],
            '#5_amt_lt_10m_share': dict(all=float(e5.mean()), seg1=float(e5[rows['date'] <= SEG1_END].mean()) if (rows['date'] <= SEG1_END).any() else None,
                                       seg2=float(e5[rows['date'] > SEG1_END].mean()) if (rows['date'] > SEG1_END).any() else None),
            '#6_participation': dict(share_amt_over_1pct=float(b_amt.loc[b_amt['bought'] > 0.01 * b_amt['AMT'], 'bought'].sum() / amt_tot) if amt_tot > 0 else None,
                                     share_amt_over_0_34pct=float(b_amt.loc[b_amt['bought'] > 0.0034 * b_amt['AMT'], 'bought'].sum() / amt_tot) if amt_tot > 0 else None),
            '#7_limits': dict(blk_limup=int(r.st.get('blk_limup', 0)), sell_defer_limdn=int(r.st.get('sell_defer_limdn', 0)),
                              sell_defer_noopen=int(r.st.get('sell_defer_noopen', 0)),
                              max_defer_days=int(max([v - 1 for v in flag_days.values()], default=0)),
                              q4_2008_deferred_sells=int(sum(1 for k, v in flag_days.items() if v > 1 and pd.Timestamp('2008-10-01') <= IDX[flag_first[k]] <= pd.Timestamp('2008-12-31'))),
                              q4_2008_max_defer_days=int(max([v - 1 for k, v in flag_days.items() if pd.Timestamp('2008-10-01') <= IDX[flag_first[k]] <= pd.Timestamp('2008-12-31')], default=0))),
            '#8_disposal_hits': int(sum(in_disp(c_, d_) for c_, d_ in zip(rows['code'], rows['date']))),
            '#8_full_delivery': '未排除（倉庫無歷史名單）',
            '#11_min_fee': dict(n_lt_50125=int((b_amt['bought'] < 50125).sum()), n_lt_23392=int((b_amt['bought'] < 23392).sum()),
                                fee_share_28=float(20 * (b_amt['bought'] < 50125).sum() / rows['u'].sum()),
                                fee_share_60=float(20 * (b_amt['bought'] < 23392).sum() / rows['u'].sum())),
            'n_buy_attempts': int(len(rows)), 'n_exec_days': int(len(day)), 'excluded_from_3': dict(skip),
        }
        if d == 'D1':
            ex = sorted(t for t in n_tgt if t <= P.T - 1)
            okd = [float(Bser.iloc[t]) >= float(E50RAW.iloc[t]) * 1000 for t in ex if np.isfinite(E50RAW.iloc[t])]
            out['#9_e50_lot_share'] = float(np.mean(okd)) if okd else None
            out['#9_pass'] = bool(okd and np.mean(okd) >= 2 / 3)
            out['#9_n_days_with_price'] = len(okd)
        else:
            out['#9_pass'] = True
    else:
        out = {'#3_pass': False, '#4_pass': False, '#4a_pass': False, '#4b_pass': False, '#9_pass': d != 'D1', 'n_buy_attempts': 0, 'excluded_from_3': dict(skip)}
    del r, rows; gc.collect()
    return out


cells = R.CELLS if not DRY else ['A1-B1-C3-D1', 'A3-B2-C1-D2']
paths = R.PATHS if not DRY else [(2e6, 0), (1e6, 1)]
res = dict(PREREG_sha256=R.PREREG_SHA, PERIODS_sha256=PER.sha256, dry=DRY, div='DIV-U1', window=[PER.DEV_START, PER.DEV_END],
           definitions=__doc__, e50raw_pre2015_source='raw/tsd_extra_new/7e6e6ed4/daily_early（須總監核可）', n_e50raw_pre2015=int(len(e50_early)),
           odd_lot='2020-10-26 前整股（開發窗全在整股時代）', hashes=C2, provenance={k: v for k, v in R.provenance().items()},
           note_1='#1 隨帳戶大小變動，可粗看哪一格帳戶較大；容量檢核跑出後選格程式一字不能改，簽核意見不得評論 #1 的格間大小（MON 二之 4）', cells={})
for cell in cells:
    res['cells'][cell] = dict(gid=R.GID[cell], paths={})
    for cap, s in paths:
        res['cells'][cell]['paths'][R.pkey(cap, s)] = one(cell, cap, s)
    pv = res['cells'][cell]['paths']
    jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS if R.pkey(c, s) in pv]
    fail = [k for k in jp if not (pv[k]['#3_pass'] and pv[k]['#4_pass'] and pv[k]['#9_pass'])]
    note100 = [k for k in pv if k.startswith('100萬') and not (pv[k]['#3_pass'] and pv[k]['#4_pass'] and pv[k]['#9_pass'])]
    res['cells'][cell].update(capacity_unexecutable=bool(fail), failed_judge_paths=fail, note_100w_fail=note100,
                              failed_judge_paths_4a=[k for k in jp if not pv[k]['#4a_pass']], failed_judge_paths_4b=[k for k in jp if not pv[k]['#4b_pass']])
    print(cell, 'done', f'{time.time() - t_all:.0f}s', rss(), 'MB', 'flag' if fail else '', flush=True)
flag = [c for c in res['cells'] if res['cells'][c]['capacity_unexecutable']]
res['summary'] = dict(n_flagged=len(flag), flagged=flag,
                      flagged_by_4a=[c for c in res['cells'] if res['cells'][c]['failed_judge_paths_4a']],
                      flagged_by_4b=[c for c in res['cells'] if res['cells'][c]['failed_judge_paths_4b']], flagged_D1=sum(c.endswith('D1') for c in flag), flagged_D2=sum(c.endswith('D2') for c in flag),
                      D2_2_a_condition=(sum(c.endswith('D1') for c in flag) - sum(c.endswith('D2') for c in flag)) >= 3,
                      all_36_flagged=(len(flag) == 36 and not DRY))
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
if not DRY:
    R.run_log_end('capcheck', [OUT, E50F])
print('wrote', OUT, res['summary'], flush=True)
if DRY:
    x = json.loads(OUT.read_text())
    assert set(x['cells']) == set(cells) and all(len(v['paths']) == len(paths) for v in x['cells'].values())
    txt = OUT.read_text()
    assert '"nav' not in txt
    shutil.rmtree(OUTDIR, ignore_errors=True)
    print('dry ok (output removed)')
