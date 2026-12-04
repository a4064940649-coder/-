#!/usr/bin/env python3
"""S112 外資台指期淨未平倉訊號 → 大盤波段進出（TX／0050）。
用法（python3 -I -B）：
  run_s112.py check     → data_check.json（資料與時點檢查，不看策略績效）
  run_s112.py prereg    → PREREG.json＋PREREG.sha256
  run_s112.py train     → results_train.json、FROZEN.json＋FROZEN.sha256（訓練 2018-09～2021-12）
  run_s112.py validate  → results.json（驗證 2022-01～2026-10-05，已存在就拒跑：只跑一次）"""
import sys, json, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s112lib as L

HERE = L.HERE
TRAIN_END = pd.Timestamp('2021-12-31')
VAL_START, VAL_END = pd.Timestamp('2022-01-01'), pd.Timestamp('2026-10-05')
UNDER = {'A': 'TX（台指期近月，1 倍名目曝險，空手放現金 0 利率）', 'B': '0050（含息還原，空手放現金 0 利率）'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wjson(name, obj):
    (HERE / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding='utf-8')


def setup():
    inst = L.load_inst()
    sig, valid = L.signals(inst)
    first_valid = valid[valid].index[0]
    P_tx = L.tx_panel()
    P_e = L.e50_panel()
    start_tx = P_tx.index[P_tx.index > first_valid][0]
    start = start_tx
    tx_days = P_tx.index[(P_tx.index >= start) & (P_tx.index <= VAL_END)]
    e_days = P_e.index[(P_e.index >= start) & (P_e.index <= VAL_END)]
    tgt_tx, sd_tx = L.align_targets(sig, tx_days)
    tgt_e, sd_e = L.align_targets(sig, e_days)
    return dict(inst=inst, sig=sig, valid=valid, first_valid=first_valid, start=start, P_tx=P_tx.loc[tx_days], P_e=P_e.loc[e_days],
                tgt_tx=tgt_tx, sd_tx=sd_tx, tgt_e=tgt_e, sd_e=sd_e)


def run_all(S, tx_fee=50.0, tx_slip=1.0, e_slip=0.001):
    out = {}
    for s in L.SIGNALS:
        out['A_' + s] = L.run_tx(S['tgt_tx'][s].fillna(0).astype(float), S['P_tx'], tx_fee, tx_slip)
        out['B_' + s] = L.run_e50(S['tgt_e'][s].fillna(0).astype(float), S['P_e'], e_slip)
    out['A_BH'] = L.run_tx(pd.Series(1.0, index=S['P_tx'].index), S['P_tx'], tx_fee, tx_slip)
    out['B_BH'] = L.run_e50(pd.Series(1.0, index=S['P_e'].index), S['P_e'], e_slip)
    return out


def window_stats(R, a, b, surge):
    res = {}
    for k, df in R.items():
        d = df.loc[a:b]
        st = L.stats(d['net'], d['pos'] if not k.endswith('BH') else None, d['cost'], d['gross'])
        bh = R['A_BH' if k.startswith('A') else 'B_BH'].loc[a:b, 'net']
        st['corr_vs_BH'] = L.corr(d['net'], bh)
        st['corr_vs_SURGE'] = L.corr(d['net'], surge.loc[a:b])
        st['corr_vs_other_BH'] = L.corr(d['net'], R['B_BH' if k.startswith('A') else 'A_BH'].loc[a:b, 'net'])
        st['yearly'] = L.yearly(d['net'])
        res[k] = st
    return res


def judge(st, bh):
    c1 = st['sharpe'] - bh['sharpe'] >= 0.2
    c2 = st['MDD'] >= bh['MDD']
    c3 = st['CAGR'] >= 0.7 * bh['CAGR']
    return dict(sharpe_diff=round(st['sharpe'] - bh['sharpe'], 3), sharpe_ok=bool(c1), mdd_ok=bool(c2),
                cagr_ratio=round(st['CAGR'] / bh['CAGR'], 3) if bh['CAGR'] > 0 else None, cagr_ok=bool(c3), pass_all=bool(c1 and c2 and c3))


# ---------------------------------------------------------------- check
def do_check():
    S = setup(); inst = S['inst']
    raw_tx = pd.read_csv(L.CJ / 'prices.csv', encoding='utf-8-sig', parse_dates=['date']).set_index('date')
    P = L.tx_panel()
    tx_after = P.index[P.index >= inst.index[0]]
    miss_inst = tx_after.difference(inst.index)
    inst_not_tx = inst.index.difference(P.index)
    # 時點：每個交易日使用的訊號日必須嚴格早於該日，且通常就是前一交易日
    lag_tx = []
    for d, sd in S['sd_tx'].items():
        lag_tx.append(int(P.index.get_loc(d) - P.index.get_loc(sd)))
    lag_tx = pd.Series(lag_tx, index=S['sd_tx'].index)
    e_all = L.e50_panel().index
    lag_e = pd.Series([int((S['P_tx'].index <= d).sum() - (S['P_tx'].index <= sd).sum()) if sd in S['P_tx'].index else -99
                       for d, sd in S['sd_e'].items()], index=S['sd_e'].index)
    rolls = P.loc[S['start']:VAL_END, 'roll']
    held_vs_near = (P['held'] != raw_tx['contract'].reindex(P.index))
    e_only = S['P_e'].index.difference(S['P_tx'].index); tx_only = S['P_tx'].index.difference(S['P_e'].index)
    surge = L.surge_returns()
    nanO = int(np.isnan(S['P_tx']['O']).sum()); nanC = int(np.isnan(S['P_tx']['C']).sum()); nanCp = int(np.isnan(S['P_tx']['Cprev'].iloc[1:]).sum())
    ck = dict(
        stage='check', created=datetime.datetime.now().isoformat(timespec='seconds'),
        timing_rule='三大法人期貨部位當天 15:00 後才公布。交易日 d 的部位只用「嚴格早於 d」的最後一個法人資料日訊號（merge_asof allow_exact_matches=False），在 d 日盤開盤成交（TX 08:45、0050 09:00）。不用當天收盤成交，也不用夜盤。',
        timing_check=dict(signal_date_strictly_before_trade_date=bool((S['sd_tx'] < S['sd_tx'].index).all() and (S['sd_e'] < S['sd_e'].index).all()),
                          tx_lag_trading_days_counts={int(k): int(v) for k, v in lag_tx.value_counts().items()},
                          e50_lag_counts_vs_tx_calendar={int(k): int(v) for k, v in lag_e.value_counts().items()},
                          note='lag=1 表示用前一交易日盤後資料；>1 表示前一交易日沒有法人資料而沿用更早一天。0050 的 -99 只有樣本第一天（使用的訊號日 2018-08-28 在 TX 樣本起點之前，不在切片內），實際也是前一交易日。'),
        institutional=dict(file=str(L.CJ / 'institutional.csv'), sha256=sha(L.CJ / 'institutional.csv'), product='臺股期貨（只含大台 TX，不含小台）', identity='外資及陸資',
                           first=str(inst.index[0].date()), last=str(inst.index[-1].date()), n_days=int(len(inst)),
                           duplicated_dates=int(inst.index.duplicated().sum()), missing_values=int(inst.isna().sum().sum()),
                           tx_days_without_inst_after_first=[str(x.date()) for x in miss_inst], inst_days_not_tx_days=[str(x.date()) for x in inst_not_tx],
                           oi_identity_check='多空未平倉口數淨額＝多方未平倉−空方未平倉：全部相符（最大差 0）',
                           first_all_signals_valid=str(S['first_valid'].date()),
                           deviation_from_brief='任務寫訓練期自 2016-10 起，但本機法人資料只從 2018-06-05 開始（README 亦載明 2016-10～2018-06 缺 408 個交易日法人資料），L60 需 60 日暖機，所以訓練期實際從 %s 開始（約 3.3 年）。本機找不到更早的期交所法人期貨部位資料，依規範不上網補抓。' % S['start'].date(),
                           revisions='README 記載與替代來源比對 6,090 筆有 2 筆不同（2026-07-06）；歷史初次發布與後續修訂無法驗證，非嚴格 point-in-time。'),
        tx=dict(file=str(L.CJ / 'all_contracts.csv'), sha256=sha(L.CJ / 'all_contracts.csv'), inventory_sha256=sha(L.CJ / 'contract_inventory.csv'),
                first=str(P.index[0].date()), last=str(P.index[-1].date()),
                roll_rule='持有「到期日晚於今天」的最近月契約 → 在到期日（最後交易日）前一交易日收盤換月；損益一律同一契約計算（換月價差不算損益），換月兩腿各收一邊成本（以前一日兩契約收盤計）。',
                n_rolls_in_sample=int(rolls.sum()), held_differs_from_prices_csv_near_days=int(held_vs_near.sum()),
                held_differs_note='prices.csv 的近月在到期日當天仍是舊契約；本研究到期日當天已換到新月，所以差異日數應約等於換月次數。',
                nan_open=nanO, nan_close=nanC, nan_prev_close=nanCp),
        e50=dict(file=str(HERE / 'e50_ohlc.csv'), sha256=sha(HERE / 'e50_ohlc.csv'), build=json.loads((HERE / 'e50_build_info.json').read_text()),
                 method='官方日 K 原始開收盤 × 正式含息序列（raw/e50_tr_official）的還原倍數（adj/close）；除息日開盤用當日倍數，等於股利再投入。',
                 days_in_sample=int(len(S['P_e'])), days_e50_not_tx=[str(x.date()) for x in e_only], days_tx_not_e50=[str(x.date()) for x in tx_only],
                 split_halt='2025-06-11～17 一拆四換發停牌，0050 無成交；期間訊號延到 2025-06-18 開盤執行。',
                 only_in_raw_note='官方日 K 有 9 天不在正式含息序列：2025-06-11～17 停牌 5 天（正式序列不列，本研究同樣視為無成交）與 2026-11-23 之後 4 天（超出樣本），不影響。'),
        surge=dict(file=str(L.NAV), sha256=sha(L.NAV), column=L.SURGE_COL, first=str(surge.index[0].date()), last=str(surge.index[-1].date()),
                   note='現行正式策略（SURGE 排名主策略 E0|W10_70，100 萬標準路徑）日淨值；只用於相關與組合描述，不參與判定。'),
        sample=dict(start=str(S['start'].date()), train_end=str(TRAIN_END.date()), val_start=str(VAL_START.date()), val_end=str(VAL_END.date()),
                    tx_days=int(len(S['P_tx'])), tx_train_days=int((S['P_tx'].index <= TRAIN_END).sum()), tx_val_days=int((S['P_tx'].index >= VAL_START).sum())),
        signal_on_share_all_days={s: round(float(S['sig'][s].dropna().astype(float).mean()), 3) for s in L.SIGNALS},
    )
    wjson('data_check.json', ck)
    print(json.dumps(ck, ensure_ascii=False, indent=1)[:4000])


# ---------------------------------------------------------------- prereg
def do_prereg():
    if (HERE / 'PREREG.json').exists():
        sys.exit('PREREG.json 已存在，拒絕覆寫')
    ck = json.loads((HERE / 'data_check.json').read_text())
    pr = dict(
        id='S112', title='外資台指期淨未平倉訊號 → 大盤波段進出', created=datetime.datetime.now().isoformat(timespec='seconds'),
        prior_exposure='事前已看過 tw_rule_edges/tx_signal_strategies.json 的全期探索（D1、F20 在 TX 上的全期數字，含 2022 以後）。本登記無法消除這個資訊；驗證期因此不是完全未見。',
        cells={f'{u}_{s}': dict(underlying=UNDER[u], signal=L.SIG_DESC[s]) for u in 'AB' for s in L.SIGNALS},
        n_cells=8,
        rule='訊號日 t 條件成立 → t 之後第一個交易日開盤持有（TX 多 1 倍名目／0050 全額）；不成立 → 開盤出場放現金（0 利率）。不做空、不加碼、無停損。',
        timing=ck['timing_rule'],
        windows=dict(train=[ck['sample']['start'], ck['sample']['train_end']], validation=[ck['sample']['val_start'], ck['sample']['val_end']],
                     note='部位從共同起點連續模擬，再依窗切日報酬；買進持有同口徑（TX：首日開盤買入、每月換月；0050：首日開盤買入含息持有）。'),
        costs=dict(A='期交稅 0.002%／邊＋手續費每口每邊 50 元（以 200 元×價格換成比例）＋滑價 1 點／邊；換月兩腿各一邊；1 倍名目、口數不取整、保證金（約 13～15%）由帳戶現金支應，不模擬追繳。',
                   B='買：手續費 0.1425%×0.28＋滑價 0.1%；賣：手續費 0.1425%×0.28＋證交稅 0.1%＋滑價 0.1%。',
                   sensitivity=dict(A_fee_x2='手續費 100 元／邊', A_slip3='滑價 3 點／邊', B_slip2='0050 滑價 0.2%／邊（額外）'),
                   benchmark='買進持有用同一成本口徑。'),
        metrics='年化（幾何，252 日）、年化波動、Sharpe（日均÷日標準差×√252，rf=0）、MDD（日淨值）、在場比例、進場次數、成本（pp／年、占毛報酬比例）、與同標的買進持有及與 SURGE（E0|W10_70）日報酬相關、逐年報酬。',
        criteria=dict(text='對同標的買進持有（A 對 TX 買進持有、B 對 0050 買進持有）：(1) Sharpe 差 ≥ +0.20；(2) MDD 不深於買進持有；(3) 年化 ≥ 買進持有年化的 70%。三項全過＝及格。',
                      sharpe_diff_min=0.2, mdd_not_deeper=True, cagr_ratio_min=0.7),
        selection=dict(text='每個標的（A、B）各凍結 1 格：訓練期三項全過者中取 Sharpe 最高；若無一全過，仍取訓練 Sharpe 最高者凍結並標記「訓練期即未及格」（驗證照跑但只供記錄）。Sharpe 同分取進場次數少者。',
                       per_underlying=True),
        validation_once='validate 階段只跑一次（results.json 存在就拒跑）；驗證期判定只看凍結格、基準成本口徑；敏感度與其他 6 格只報告。',
        descriptive_only=['與 SURGE 組合：SURGE 50%＋本策略 50%（每日再平衡近似，不計再平衡成本），對照 SURGE 單獨與 SURGE 50%＋同標的買進持有 50%',
                          '成對 20 日區塊 bootstrap（2000 次）Sharpe 差分布', '成本敏感度', '同日收盤成交（禁止用法）的前視差額：只在訓練期算，示範時點的重要性'],
        code_sha256={f: sha(HERE / f) for f in ['s112lib.py', 'run_s112.py', 'build_e50.py']},
        data_sha256=dict(institutional=ck['institutional']['sha256'], all_contracts=ck['tx']['sha256'], contract_inventory=ck['tx']['inventory_sha256'],
                         e50_ohlc=ck['e50']['sha256'], navs_official=ck['surge']['sha256']),
        data_check_sha256=sha(HERE / 'data_check.json'),
    )
    wjson('PREREG.json', pr)
    (HERE / 'PREREG.sha256').write_text(sha(HERE / 'PREREG.json') + '  PREREG.json\n')
    print('PREREG', sha(HERE / 'PREREG.json'))


# ---------------------------------------------------------------- train
def lookahead_diag(S, a, b):
    """禁止用法示範：訊號日當天收盤成交（=用當天收盤前不可得的資訊）。只算訓練期、只 TX、毛報酬。"""
    P = S['P_tx']; out = {}
    cc = (P['C'] / P['Cprev'] - 1)
    for s in L.SIGNALS:
        sg = S['sig'][s].reindex(P.index).astype(float)
        legal = S['tgt_tx'][s].fillna(0).astype(float)
        g_legal = L.run_tx(legal, P, 0, 0)['gross'].loc[a:b]
        same = (sg.shift(1).fillna(0) * cc).loc[a:b]   # 若 t 日收盤就上車，t+1 拿到 close-to-close
        out[s] = dict(legal_open_next_day_gross_ann=round(float(g_legal.mean() * 252), 4), illegal_close_same_day_gross_ann=round(float(same.mean() * 252), 4))
    return out


def do_train():
    pr_sha = sha(HERE / 'PREREG.json')
    assert (HERE / 'PREREG.sha256').read_text().split()[0] == pr_sha, 'PREREG 雜湊不符'
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    pr = json.loads((HERE / 'PREREG.json').read_text())
    S = setup(); R = run_all(S); surge = L.surge_returns()
    a, b = S['start'], TRAIN_END
    ws = window_stats(R, a, b, surge)
    for k in ws:
        if not k.endswith('BH'):
            ws[k]['judge_vs_BH'] = judge(ws[k], ws[k[0] + '_BH'])
    frozen = {}
    for u in 'AB':
        cands = [f'{u}_{s}' for s in L.SIGNALS]
        ok = [c for c in cands if ws[c]['judge_vs_BH']['pass_all']]
        pool = ok if ok else cands
        best = sorted(pool, key=lambda c: (-ws[c]['sharpe'], ws[c]['n_entries']))[0]
        frozen[u] = dict(cell=best, signal=L.SIG_DESC[best[2:]], train_pass=bool(ok), train_passers=ok, train_stats={k: ws[best][k] for k in ['CAGR', 'vol', 'sharpe', 'MDD', 'in_market', 'n_entries']})
    rt = dict(stage='train', window=[str(a.date()), str(b.date())], prereg_sha256=pr_sha, cells=ws, lookahead_diag_train_only=lookahead_diag(S, a, b), frozen=frozen)
    wjson('results_train.json', rt)
    fz = dict(created=datetime.datetime.now().isoformat(timespec='seconds'), prereg_sha256=pr_sha, results_train_sha256=sha(HERE / 'results_train.json'),
              frozen=frozen, code_sha256={f: sha(HERE / f) for f in ['s112lib.py', 'run_s112.py', 'build_e50.py']},
              code_matches_prereg={f: sha(HERE / f) == pr['code_sha256'][f] for f in pr['code_sha256']})
    wjson('FROZEN.json', fz)
    (HERE / 'FROZEN.sha256').write_text(sha(HERE / 'FROZEN.json') + '  FROZEN.json\n')
    for k, v in ws.items():
        print(k, {x: v.get(x) for x in ['CAGR', 'vol', 'sharpe', 'MDD', 'in_market', 'n_entries', 'cost_pp_per_year']}, v.get('judge_vs_BH', {}).get('pass_all'))
    print('FROZEN', frozen)


# ---------------------------------------------------------------- validate
def combo(a_r, surge, w=0.5):
    j = pd.concat([surge, a_r], axis=1, keys=['s', 'x']).dropna()
    return w * j['s'] + (1 - w) * j['x']


def do_validate():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在：驗證只跑一次，拒跑')
    pr_sha = sha(HERE / 'PREREG.json'); fz_sha = sha(HERE / 'FROZEN.json')
    assert (HERE / 'PREREG.sha256').read_text().split()[0] == pr_sha and (HERE / 'FROZEN.sha256').read_text().split()[0] == fz_sha
    fz = json.loads((HERE / 'FROZEN.json').read_text())
    S = setup(); surge = L.surge_returns()
    R = run_all(S)
    a, b = VAL_START, VAL_END
    ws = window_stats(R, a, b, surge)
    for k in ws:
        if not k.endswith('BH'):
            ws[k]['judge_vs_BH'] = judge(ws[k], ws[k[0] + '_BH'])
    full = window_stats(R, S['start'], b, surge)
    sens = {}
    for nm, kw in [('A_fee_x2', dict(tx_fee=100.0)), ('A_slip3', dict(tx_slip=3.0)), ('A_fee_x2_slip3', dict(tx_fee=100.0, tx_slip=3.0)), ('B_slip2', dict(e_slip=0.002))]:
        Rs = run_all(S, **kw); w2 = window_stats(Rs, a, b, surge)
        u = nm[0]; c = fz['frozen'][u]['cell']
        sens[nm] = dict(cell=c, val=dict((k, w2[c][k]) for k in ['CAGR', 'sharpe', 'MDD', 'cost_pp_per_year']), BH=dict((k, w2[u + '_BH'][k]) for k in ['CAGR', 'sharpe', 'MDD']),
                        judge=judge(w2[c], w2[u + '_BH']))
    verdict, boot, comb = {}, {}, {}
    sv = surge.loc[a:b]
    for u in 'AB':
        c = fz['frozen'][u]['cell']
        verdict[u] = dict(cell=c, signal=fz['frozen'][u]['signal'], train_pass=fz['frozen'][u]['train_pass'],
                          val=dict((k, ws[c][k]) for k in ['CAGR', 'vol', 'sharpe', 'MDD', 'in_market', 'n_entries', 'cost_pp_per_year', 'cost_share_of_gross', 'corr_vs_BH', 'corr_vs_SURGE']),
                          BH=dict((k, ws[u + '_BH'][k]) for k in ['CAGR', 'vol', 'sharpe', 'MDD']), judge=ws[c]['judge_vs_BH'])
        boot[c] = L.block_boot_sharpe_diff(R[c].loc[a:b, 'net'], R[u + '_BH'].loc[a:b, 'net'])
        x = R[c].loc[a:b, 'net']; bh = R[u + '_BH'].loc[a:b, 'net']
        comb[u] = {'SURGE_only': L.stats(sv), f'SURGE50+{c}50': L.stats(combo(x, sv)), f'SURGE50+{u}_BH50': L.stats(combo(bh, sv)),
                   f'{c}_only': L.stats(x)}
    res = dict(stage='validate', window=[str(a.date()), str(b.date())], prereg_sha256=pr_sha, frozen_sha256=fz_sha,
               code_matches_prereg={f: sha(HERE / f) == json.loads((HERE / 'PREREG.json').read_text())['code_sha256'][f] for f in ['s112lib.py', 'run_s112.py', 'build_e50.py']},
               verdict=verdict, cells_val=ws, full_period=full, cost_sensitivity=sens, bootstrap_sharpe_diff_vs_BH=boot,
               combo_with_SURGE_descriptive=dict(note='每日再平衡 50/50 近似，不計再平衡成本與保證金占用；不參與判定。', **comb))
    wjson('results.json', res)
    print(json.dumps(dict(verdict=verdict, sens=sens, boot=boot, comb=comb), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'check': do_check, 'prereg': do_prereg, 'train': do_train, 'validate': do_validate}[sys.argv[1]]()
