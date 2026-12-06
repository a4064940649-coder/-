#!/usr/bin/env python3
"""LONG-S138 正式執行（只跑一次）：S138 凍結格 G2（INV_e50_k1.0）與 G1（INV_e50_k0.5）原樣套到 LONG-BASE 長期基底（v3 主、v2 敏感度）。
python3 -I -B run_long_s138.py
- 開跑前核 PREREG.sha256、CODE.sha256；results.json 已存在即拒跑。規則見 PREREG.txt。
- 只讀 import：../s138_inverse_etf_hedge/s138lib.py（overlay_etf、adj_series、load_raw_etf、常數）、../s135_hedge_switch/s135lib.py（訊號、TX 近月、overlay2）、
  ../long_base_v3/longlib.py（基底、成績單）。不改任何既有檔。
- 期交所資料（台指期）只在記憶體讀；輸出只有報酬、淨值、避險比例，不含任何台指期價格或可還原價格的序列。"""
import hashlib, json, math, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_base_v3')); sys.path.insert(0, str(AG / 's138_inverse_etf_hedge')); sys.path.insert(0, str(AG / 's135_hedge_switch'))
import longlib as LB      # noqa: E402
import s138lib as L8      # noqa: E402
import s135lib as S5      # noqa: E402
L4 = S5.L4

SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s138')
CACHE = SCR / 'etf_raw_00632R_0050.csv'
END = '2026-10-22'
N_PRIOR = 4249
CELLS = {'G2': 1.0, 'G1': 0.5}            # G2 主要判定、G1 描述
N_TRIALS = N_PRIOR + len(CELLS)           # 4,251
PA, PB, PF = ('2015-01', '2018-12'), ('2019-01', '2026-10'), ('2015-01', '2026-10')
SEGW = {'Pa_起點～2018-12': PA, 'Pb_2019-01～2026-10': PB, '全段_起點～2026-10': PF}
BEAR5 = {'2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'),
         '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ODD_INTRADAY = pd.Timestamp('2020-10-26')
OUT = HERE / 'results.json'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_hashes():
    h, f = (HERE / 'PREREG.sha256').read_text().split()
    assert sha(HERE / f) == h, 'PREREG sha256 不符'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = line.split()
        assert sha((HERE / f).resolve()) == h, f'{f} sha256 不符'


def nav_of(ret, idx):
    return LB.nav_from_returns(ret, 1e6, index=idx)


def rescale(nav, d0):
    s = nav.loc[d0:]
    return s / s.iloc[0] * 1e6


def gates(m, mb, with_dsr):
    g = dict(MDD淺5pp=bool((m['maxDD'] - mb['maxDD']) * 100 >= 5.0), 年化少不超過3pp=bool((m['CAGR'] - mb['CAGR']) * 100 >= -3.0),
             Calmar較高=bool(m['calmar'] > mb['calmar']))
    if with_dsr:
        g['DSR大於0.95'] = bool(m['dsr'] > 0.95)
    g['MDD差pp'] = round((m['maxDD'] - mb['maxDD']) * 100, 2); g['年化差pp'] = round((m['CAGR'] - mb['CAGR']) * 100, 2)
    return g


def bear5(nav, first):
    o = {}
    for k, (a, b) in BEAR5.items():
        a2 = max(pd.Timestamp(a), first)
        s = nav.loc[a2:b]
        mdd, pk, tr, _ = LB._dd(s)
        o[k] = dict(window=[str(a2.date()), b], mdd=mdd, peak=pk, trough=tr, seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def short(m):
    return dict(CAGR=round(m['CAGR'] * 100, 2), maxDD=round(m['maxDD'] * 100, 2), sharpe=round(m['sharpe'], 3), calmar=round(m['calmar'], 3),
                dsr=round(m['dsr'], 4), dd_peak=m['dd_peak'], dd_trough=m['dd_trough'], start=m['start'], end=m['end'], n_days=m['n_days'])


def main():
    if OUT.exists():
        sys.exit('results.json 已存在：本題只跑一次，拒跑。')
    check_hashes()
    t0 = time.time()
    SCR.mkdir(parents=True, exist_ok=True)
    b0 = LB.load_base('v3'); idx = b0.index
    risk = S5.build_signal(L8.SIG, idx)
    tx = S5.tx_frame(idx)                           # 只在記憶體
    raw = L8.load_raw_etf(CACHE)
    inv = L8.adj_series(raw, '00632R', L8.INV_RSPLIT, idx)
    tw50 = L8.adj_series(raw, '0050', L8.E50_SPLIT, idx)
    ins = inv[['o', 'c', 'trade']].copy()
    ins['trade'] = ins['trade'].values & tw50['trade'].values      # fund=e50：兩檔都要有成交才調整（同 S138 World.run）

    # ---- 起點：00632R（與 0050）在本機有成交資料後的第一個 SURGE 換股執行日
    first_data = inv.index[inv['trade'].values & tw50['trade'].values][0]
    ex = b0['exec_day']
    START = ex[(ex.index >= first_data) & ex.values].index[0]
    D0 = idx[idx.get_loc(START) - 1]                # 基底日（起點前一個交易日）
    assert str(START.date()) == '2015-01-14' and str(first_data.date()) == '2015-01-05', (START, first_data)
    assert pd.isna(raw[(raw.code == '00632R') & (pd.to_datetime(raw.date) < first_data)]['close']).all()

    NAV, RUN, TRADES = {}, {}, {}
    for ver in ('v3', 'v2'):
        for cost, cm in (('strict', 1.0), ('x2', 2.0)):
            b = LB.load_base(ver, cost); assert b.index.equals(idx)
            key = f'{ver}|{cost}'
            NAV[f'{key}|orig_full'] = b['navC'] / b['navC'].iloc[0] * 1e6
            NAV[f'{key}|orig'] = rescale(b['navC'], D0)
            for cell, k in CELLS.items():
                o = L8.overlay_etf(b, risk, ins, 1, 'e50', k, START, END, cost_mult=cm, log=(key == 'v3|strict'))
                NAV[f'{key}|{cell}'] = nav_of(o['ret'], idx)
                NAV[f'{key}|{cell}_hedge'] = o['hedge']
                RUN[f'{key}|{cell}'] = dict(n_switch=o['n_switch'], n_adj=o['n_adj'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'],
                                            mean_hedge=o['mean_hedge'], cap_n=o['cap_n'], deferred=o['deferred'])
                if o['trades']:
                    TRADES[f'{key}|{cell}'] = o['trades']
            oa = S5.overlay2(b, tx, risk, 'fut', 'M', 1.0, START, END, cost_mult=cm)
            NAV[f'{key}|A_restart'] = nav_of(oa['ret'], idx)
            RUN[f'{key}|A_restart'] = dict(n_switch=oa['n_switch'], cost_sum=oa['cost_sum'], risk_frac=oa['risk_frac'], mean_hedge=oa['mean_hedge'], minC=oa['minC'])
            oc = S5.overlay2(b, tx, risk, 'fut', 'M', 1.0, '2008-01-03', END, cost_mult=cm)
            Acont = nav_of(oc['ret'], idx)
            NAV[f'{key}|A_cont_full'] = Acont
            NAV[f'{key}|A_cont'] = rescale(Acont, D0)
            hed_at_D0 = float(oc['hedge'].loc[D0])
            RUN[f'{key}|A_cont'] = dict(n_switch=oc['n_switch'], cost_sum=oc['cost_sum'], minC=oc['minC'], hedge_at_splice_base=hed_at_D0)
            # 併接：2008-01-02～D0 用期貨版（S139 A 連續），START 起用 00632R G2
            g2 = NAV[f'{key}|G2']
            NAV[f'{key}|splice'] = pd.concat([Acont.loc[:D0], Acont.loc[D0] * g2.loc[START:] / g2.loc[D0]])

    # ---- 成績
    def seg_all(nav):
        return {s: LB.window(nav, a, bb, N_TRIALS) for s, (a, bb) in SEGW.items()}
    RES = {}
    for ver in ('v3', 'v2'):
        for cost in ('strict', 'x2'):
            key = f'{ver}|{cost}'
            seg = {c: seg_all(NAV[f'{key}|{c}']) for c in ('orig', 'G2', 'G1', 'A_restart', 'A_cont')}
            judge = {}
            for cell in ('G2', 'G1', 'A_restart'):
                jb = {'Pa_起點～2018-12': gates(seg[cell]['Pa_起點～2018-12'], seg['orig']['Pa_起點～2018-12'], False),
                      'Pb_2019-01～2026-10': gates(seg[cell]['Pb_2019-01～2026-10'], seg['orig']['Pb_2019-01～2026-10'], True),
                      '全段_起點～2026-10（描述）': gates(seg[cell]['全段_起點～2026-10'], seg['orig']['全段_起點～2026-10'], True)}
                pa_ok = all(v for k, v in jb['Pa_起點～2018-12'].items() if not k.endswith('pp'))
                pb_ok = all(v for k, v in jb['Pb_2019-01～2026-10'].items() if not k.endswith('pp'))
                jb['判定'] = '通過' if (pa_ok and pb_ok) else '未通過'
                jb['判定性質'] = '主要判定' if cell == 'G2' else '描述（不判定）'
                judge[cell] = jb
            bears = {c: bear5(NAV[f'{key}|{c}'], START) for c in ('orig', 'G2', 'G1', 'A_restart', 'A_cont')}
            yearly = {c: LB.yearly(NAV[f'{key}|{c}']) for c in ('orig', 'G2', 'G1', 'A_cont')}
            sp = LB.report(NAV[f'{key}|splice'], N_TRIALS, bench=NAV[f'{key}|orig_full'])
            fa = LB.report(NAV[f'{key}|A_cont_full'], N_TRIALS)
            RES[key] = dict(seg={c: {s: short(m) for s, m in v.items()} for c, v in seg.items()}, seg_raw=seg, judge=judge,
                            bears5={c: {k: round(x['mdd'] * 100, 2) for k, x in v.items()} for c, v in bears.items()}, bears5_raw=bears,
                            yearly={c: {y: round(r * 100, 2) for y, r in v.items()} for c, v in yearly.items()},
                            splice=dict(brief=LB.brief(sp), report=sp), futures_full=dict(brief=LB.brief(fa)))

    # ---- 自我檢查
    chk = {}
    b = LB.load_base('v3')
    o0 = L8.overlay_etf(b, risk * 0.0, ins, 1, 'e50', 1.0, START, END)
    r0 = b['navC'].pct_change().loc[START:]
    chk['永不避險_對原版日報酬最大差'] = float((o0['ret'] - r0).abs().max())
    s139 = json.loads((AG / 'long_base_v3/s139_on_v3.json').read_text())
    tA = s139['tables']['v3|strict|A']
    fb = RES['v3|strict']['futures_full']['brief']
    chk['期貨版連續_v3_對s139_on_v3'] = dict(全期CAGR=[fb['seg']['全期']['CAGR'], tA['seg']['全期']['CAGR']], 全期MDD=[fb['seg']['全期']['maxDD'], tA['seg']['全期']['maxDD']],
                                       bears_same=bool(all(abs(fb['bears'][k] - tA['bears'][k]) < 0.006 for k in tA['bears'])))
    # S138 原結果重現：同一 overlay 套在 S135 基底、S138 期間（確認接線正確）
    W = L8.World(CACHE)
    for per, (a, bb), want in (('valid', L8.VALID, (0.505237, -0.200483)), ('train', L8.TRAIN, (0.268365, -0.182750))):
        m = L4.metrics(W.run(L8.grid()[1], a, bb)['ret'])
        chk[f'S138_G2_{per}_重現'] = dict(CAGR=round(m['CAGR'], 5), maxDD=round(m['maxDD'], 5), S138=want,
                                         ok=bool(abs(m['CAGR'] - want[0]) < 1e-5 and abs(m['maxDD'] - want[1]) < 1e-5))
    chk['併接基底日期貨版避險比例'] = {k: v['hedge_at_splice_base'] for k, v in RUN.items() if k.endswith('A_cont')}
    chk['00632R_本機最早成交日'] = str(first_data.date())
    chk['反分割日在期間內'] = L8.INV_RSPLIT[0]

    # ---- 100 萬帳戶實務（v3 嚴成本；起點帳戶＝100 萬，金額照帳戶淨值成長；開盤口徑）
    rawi = raw[raw.code == '00632R'].copy(); rawi['date'] = pd.to_datetime(rawi['date']); rawi = rawi.set_index('date')
    raw5 = raw[raw.code == '0050'].copy(); raw5['date'] = pd.to_datetime(raw5['date']); raw5 = raw5.set_index('date')
    PR = {}
    for cell in CELLS:
        rows = []
        for tr in TRADES.get(f'v3|strict|{cell}', []):
            d = pd.Timestamp(tr['date'])
            amt_inv = abs(tr['dV']) * 1e6; amt_50 = abs(tr['d0050']) * 1e6
            pi, p5 = float(rawi.loc[d, 'open']), float(raw5.loc[d, 'open'])
            si, s5 = int(round(amt_inv / pi)), int(round(amt_50 / p5))
            rows.append(dict(date=tr['date'], risk=tr['risk'], 帳戶開盤值=round(tr['T'] * 1e6), 買賣00632R元=round(tr['dV'] * 1e6), 買賣0050元=round(tr['d0050'] * 1e6),
                             掃回元=round(tr['sweep'] * 1e6), 開盤價00632R=pi, 張00632R=si // 1000, 零股00632R=si % 1000, 開盤價0050=p5, 張0050=s5 // 1000, 零股0050=s5 % 1000,
                             占當日00632R成交金額=round(amt_inv / float(rawi.loc[d, 'amount']), 6), 占當日0050成交金額=round(amt_50 / float(raw5.loc[d, 'amount']), 6),
                             盤中零股可用=bool(d >= ODD_INTRADAY), 個股比例前一日=round(tr['sfp'], 4)))
        df = pd.DataFrame(rows)
        if len(df):
            yrs = pd.to_datetime(df['date']).dt.year.value_counts().sort_index()
            nz = df[df['買賣00632R元'] != 0]
            PR[cell] = dict(n_trade_days=int(len(df)), by_year={int(k): int(v) for k, v in yrs.items()},
                            amt_00632R_min=int(nz['買賣00632R元'].abs().min()), amt_00632R_max=int(nz['買賣00632R元'].abs().max()),
                            max_share_of_00632R_turnover=float(df['占當日00632R成交金額'].max()), max_share_of_0050_turnover=float(df['占當日0050成交金額'].max()),
                            n_before_intraday_odd=int((~df['盤中零股可用']).sum()), n_0050_with_odd=int((df['零股0050'] > 0).sum()),
                            cost_sum_pct_nav=round(RUN[f'v3|strict|{cell}']['cost_sum'] * 100, 3), cap_n=RUN[f'v3|strict|{cell}']['cap_n'],
                            deferred=RUN[f'v3|strict|{cell}']['deferred'], rows=rows)
    yi = rawi.loc[str(START.date()):END, 'amount']
    PR['00632R_日成交金額中位數_億元_各年'] = {int(y): round(float(v) / 1e8, 2) for y, v in yi.groupby(yi.index.year).median().items()}

    out = dict(題號='LONG-S138', 說明='S138 凍結格 G2（INV_e50_k1.0，主要判定）、G1（INV_e50_k0.5，描述）原樣套到 LONG-BASE v3（主）／v2（敏感度）；起點＝00632R 本機有資料後第一個換股執行日。'
                  '年化 245 日；MDD 含基底日；Sharpe ×√245；DSR 試驗數 4,251、變異數 0.25。單位：seg/bears5/yearly 為 %。不含任何台指期價格。',
               start=str(START.date()), base_day=str(D0.date()), end=END, n_trials=N_TRIALS, runs=RUN, check=chk,
               results={k: {kk: vv for kk, vv in v.items() if kk not in ('seg_raw', 'bears5_raw')} for k, v in RES.items()},
               bears5_windows={k: v for k, v in RES['v3|strict']['bears5_raw']['G2'].items()}, practical=PR,
               code_sha={f: sha(p) for f, p in (('run_long_s138.py', HERE / 'run_long_s138.py'), ('s138lib.py', AG / 's138_inverse_etf_hedge/s138lib.py'),
                                                ('s135lib.py', AG / 's135_hedge_switch/s135lib.py'), ('longlib.py', AG / 'long_base_v3/longlib.py'))},
               runtime_s=round(time.time() - t0, 1))
    # 逐日淨值（供監控重算）
    cols = {}
    for k, s in NAV.items():
        cols[k.replace('|', '_')] = s.reindex(idx)
    nav = pd.DataFrame(cols, index=idx); nav.index.name = 'date'
    nav.to_csv(HERE / 'nav_long_s138.csv.gz', float_format='%.10g')
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    v = RES['v3|strict']
    print('START', START.date(), 'trials', N_TRIALS, 'runtime', out['runtime_s'])
    for c in ('orig', 'G2', 'G1', 'A_restart'):
        print(c, json.dumps({s: (m['CAGR'], m['maxDD'], m['calmar'], m['dsr']) for s, m in v['seg'][c].items()}, ensure_ascii=False))
    print('judge G2', json.dumps(v['judge']['G2'], ensure_ascii=False))
    print('bears5', json.dumps(v['bears5'], ensure_ascii=False))
    print('check', json.dumps(chk, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
