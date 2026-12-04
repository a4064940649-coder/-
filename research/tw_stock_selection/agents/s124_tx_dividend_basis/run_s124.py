#!/usr/bin/env python3
"""S124 主程式。用法：python3 -I -B run_s124.py {divpts|check|prereg|train|validate} [--out 資料夾 --dry]
  divpts   → div_points.csv（加權指數每日實際除息點數，2015～2026-10）
  check    → data_check.json（不含任何驗證期報酬）
  prereg   → PREREG.json＋PREREG.sha256
  train    → results_train.json、FROZEN.json＋FROZEN.sha256（只用 2016-10-05～2021-12-31）
  validate → results.json（已存在就拒跑；只跑一次）
"""
import sys, json, argparse, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s124lib as L

HERE = Path(__file__).resolve().parent
CODE = ['s124lib.py', 'run_s124.py']
DATA = {'all_contracts.csv': L.ALLC, 'taiex_twii.csv': L.TAIEX, 'etf_0050_tr.csv': L.E50, 'div_points.csv': L.DIVPTS,
        'twt49u_SHA256SUMS': L.RS / 'raw/twt49u/SHA256SUMS'}


def dump(o, p):
    Path(p).write_text(json.dumps(L.rnd(o), ensure_ascii=False, indent=1), encoding='utf-8')


def write_sha(p):
    h = L.sha(p)
    Path(str(p).replace('.json', '.sha256')).write_text('%s  %s\n' % (h, Path(p).name))
    return h


def shas():
    return {'code': {c: L.sha(HERE / c) for c in CODE}, 'data': {k: L.sha(v) for k, v in DATA.items()}}


def base():
    allc = L.load_allc(); tw = L.load_taiex(); e50 = L.load_e50(); divp = L.load_div_points()
    cal_all = pd.DatetimeIndex(e50.index)
    return allc, tw, e50, divp, cal_all


def cyc_rows(cyc, lo, hi):
    out = []
    for c in cyc:
        if not (pd.Timestamp(lo) <= c['sig'] <= pd.Timestamp(hi)):
            continue
        r = {'expiring': c['expiring'], 'sig': c['sig'], 'exe': c['exe'], 'index_sig': c['index_sig']}
        for w in ('near', 'next'):
            if c[w]:
                r[w] = {k: c[w][k] for k in ('contract', 'expiry', 'fut_sig', 'basis', 'est_div', 'excess', 'excess_pct', 'realized_div_expost')}
        out.append(r)
    return out


def run_cell(allc, e50, cyc, g, lo, hi, **kw):
    df, tr = L.simulate(allc, e50, cyc, g, lo, hi, **kw)
    s = L.summarize(df, tr)
    return df, tr, s


def full_report(allc, tw, e50, divp, cyc, g, lo, hi):
    df, tr, s = run_cell(allc, e50, cyc, g, lo, hi)
    out = {'main': s, 'trades': [{'entry': t['entry'], 'exit': t.get('exit'), 'contracts': t['contracts'], 'rolls': t['rolls'], 'sig_excess_pct': t['sig_excess_pct'],
                                   'strat': float((1 + df.loc[t['entry']:t['exit'], 'r_strat'].iloc[1:]).prod() * (1 - df.loc[t['entry'], 'cost']) - 1),
                                   'bench': float((1 + df.loc[t['entry']:t['exit'], 'r_bench'].iloc[1:]).prod() - 1)} for t in tr]}
    for t in out['trades']:
        t['excess'] = t['strat'] - t['bench']
    sens = {}
    for name, kw in [('cost_x2', {'cost_mult': 2.0}), ('slip_1', {'slip': 1.0}), ('slip_3', {'slip': 3.0}), ('slip_5', {'slip': 5.0}),
                     ('rf_1.5pct', {'rf': 0.015}), ('no_cost', {'cost_mult': 0.0}), ('MTX_mult50_fee50', {'mult': 50}), ('TMF_mult10_fee50', {'mult': 10})]:
        _, _, ss = run_cell(allc, e50, cyc, g, lo, hi, **kw)
        sens[name] = {k: ss[k] for k in ('ann_excess', 'sw_t', 'sw_mean_daily_ex_bp', 'total_cost', 'years_positive')} | {'CAGR': ss['strat']['CAGR'], 'maxDD': ss['strat']['maxDD']}
    out['sensitivity'] = sens
    out['margin_risk'] = {('fund_%.1fx' % m): L.margin_risk(df, allc, tr, m) for m in (1.0, 1.5, 2.0)}
    # 拆解：換倉期間 TX 對「加權＋實際除息」與 0050 對「加權＋實際除息」
    twr = (tw / tw.shift(1) - 1).reindex(df.index)
    trr = twr + (divp['pts'] / divp['prev_index']).reindex(df.index).fillna(0.0)
    m = df['in_tx']
    out['decomp_tx_days'] = {'n': int(m.sum()), 'sum_tx_gross': float(df.loc[m, 'r_gross'].sum()), 'sum_taiex_tr': float(trr[m].sum()), 'sum_0050': float(df.loc[m, 'r_bench'].sum()),
                             'sum_tx_minus_taiex_tr': float((df.loc[m, 'r_gross'] - trr[m]).sum()), 'sum_taiex_tr_minus_0050': float((trr[m] - df.loc[m, 'r_bench']).sum()),
                             't_tx_minus_taiex_tr': L.tstat(df.loc[m, 'r_gross'] - trr[m]), 'sum_cost_all': float(df['cost'].sum())}
    return df, out


def cmd_divpts(a):
    d = L.build_div_points(); d.to_csv(L.DIVPTS); print(len(d), d['pts'].sum())


def cmd_check(a):
    allc, tw, e50, divp, cal_all = base()
    exp = L.contract_expiries(allc).dropna()
    rule = {c: L.third_wed_expiry(int(c[2:6]), int(c[6:8]), cal_all) for c in exp.index}
    cyc = L.cycles(allc, tw, divp, cal_all)
    raw = pd.read_csv(L.RAW, encoding='utf-8-sig', usecols=['交易日期', '到期月份(週別)', '成交量', '交易時段'], dtype=str)
    raw = raw[raw['到期月份(週別)'].str.fullmatch(r'\d{6}')]
    raw['date'] = pd.to_datetime(raw['交易日期']); raw['contract'] = 'TX' + raw['到期月份(週別)']; raw['vol'] = pd.to_numeric(raw['成交量'], errors='coerce')
    vol = raw.groupby(['contract', 'date'])['vol'].max()
    vrows = {'near': [], 'next': []}
    for c in cyc:
        for w in ('near', 'next'):
            if c[w]:
                vrows[w].append(vol.get((c[w]['contract'], c['exe']), np.nan))
    volq = {w: {'n': len(v), 'median': float(np.nanmedian(v)), 'p10': float(np.nanpercentile(v, 10)), 'min': float(np.nanmin(v))} for w, v in vrows.items()}
    tr = [c for c in cyc if c['sig'] <= pd.Timestamp(L.TRAIN[1])]
    err = {}
    for w in ('near', 'next'):
        x = pd.DataFrame([{'est': c[w]['est_div'], 'real': c[w]['realized_div_expost'], 'idx': c['index_sig'], 'basis': c[w]['basis'], 'm': c[w]['contract'][6:8]} for c in tr if c[w]])
        e = (x['est'] - x['real'])
        err[w] = {'n': len(x), 'mean_est': float(x['est'].mean()), 'mean_real': float(x['real'].mean()), 'mean_err_pts': float(e.mean()), 'mae_pts': float(e.abs().mean()),
                  'mae_pct_of_index': float((e.abs() / x['idx']).mean()), 'corr': float(x['est'].corr(x['real'])), 'max_abs_err_pts': float(e.abs().max()),
                  'mean_basis_pts': float(x['basis'].mean()), 'by_contract_month_mean(est,real,basis)': {m: [float(g['est'].mean()), float(g['real'].mean()), float(g['basis'].mean())] for m, g in x.groupby('m')}}
    yr = divp.groupby(divp.index.year).agg(pts=('pts', 'sum'), yld=('yld', 'sum'), pts_mixed=('pts_mixed', 'sum'), n_events=('n_events', 'sum'))
    cal_tx = pd.DatetimeIndex(sorted(allc['date'].unique()))
    out = {
        'written_at': str(datetime.datetime.now())[:19],
        'coverage': {'TX_all_contracts': [str(cal_tx[0].date()), str(cal_tx[-1].date()), len(cal_tx)], 'TAIEX': [str(tw.index[0].date()), str(tw.index[-1].date())],
                     'e50_tr': [str(e50.index[0].date()), str(e50.index[-1].date())], 'div_points': [str(divp.index[0].date()), str(divp.index[-1].date()), len(divp)],
                     'tx_days_missing_in_taiex': [str(d.date()) for d in cal_tx if d not in tw.index], 'tx_days_missing_in_e50': [str(d.date()) for d in cal_tx if d not in e50.index]},
        'expiry_rule_check': {'n_contracts': len(exp), 'rule_equals_data': int(sum(rule[c] == exp[c] for c in exp.index)), 'mismatch': {c: [str(rule[c]), str(exp[c])] for c in exp.index if rule[c] != exp[c]}},
        'cycles': {'n_total': len(cyc), 'n_train': len(tr), 'n_valid': len(cyc) - len(tr), 'missing_near': [c['expiring'] for c in cyc if c['near'] is None], 'missing_next': [c['expiring'] for c in cyc if c['next'] is None],
                   'exe_day_volume_lots': volq},
        '輸入在訊號日（S−2 收盤後）是否已公開': {
            '加權指數收盤（訊號日）': '是。13:30 收盤即公布。',
            'TX 各月份契約收盤（訊號日）': '是。13:45 收盤即公布。注意現貨 13:30、期貨 13:45，價差有 15 分鐘時間差（雜訊，非偷看）。',
            '契約預定結算日': '是。第三個週三、遇假日順延；交易所行事曆前一年底公布。程式用規則＋事後實際交易日曆，與資料 %d/%d 相符；颱風臨時停市造成的順延事前不知道（樣本內規則全相符）。' % (int(sum(rule[c] == exp[c] for c in exp.index)), len(exp)),
            '預估除息點數（主估法）': '是。只用去年同月份契約結算日 E′ 往前 n 天窗口內「已實際發生」的除息事件（TWT49U，除息當日公布）＋除息前一日收盤與發行股數（當日公布）。E′ 比訊號日早約 11 個月以上，程式有 assert。',
            '今年已公告但尚未除息的股利（TWT48U 預告表、董事會決議重訊）': '本機沒有帶「公告日」的存檔（TWT49U 只有除息日當天的結果），無法不偷看地使用，所以不用。這是主估法最大的資訊缺口：實務上除息日至少在兩三週前就公告，真實交易者知道的比本估法多。',
            '事後實際除息點數（realized_div_expost）': '否（事後才知道）。只在本檔與 FINDINGS 做估計誤差檢查，不進訊號、不進判定。',
            '0050 含息序列': '報酬計算用，不進訊號。除息日以參考價再投入。',
            '執行價': '執行日＝訊號日的次一交易日（S−1）收盤；0050 13:30 收盤、TX 13:45 收盤。',
        },
        'div_points_method': L.build_div_points.__doc__,
        'div_points_yearly': {str(y): {k: float(v) for k, v in r.items()} for y, r in yr.iterrows()},
        'div_points_spot_checks': {'2024-06-13（台積電除息 4.0 元，媒體報導蒸發約 32 點）': float(divp.loc['2024-06-13', 'pts']),
                                    'top5_days': {str(d.date()): float(v) for d, v in divp['pts'].sort_values().tail(5).items()},
                                    'mixed_event_share_of_points': float(divp['pts_mixed'].sum() / divp['pts'].sum())},
        'est_vs_realized_TRAIN_only(訊號日~契約結算日)': err,
        'e50_tr_check': {'n': len(e50), 'max_abs_daily_ret': float((e50 / e50.shift(1) - 1).abs().max()), 'cagr_2016-10_2021-12': L.perf((e50 / e50.shift(1) - 1).loc['2016-10-06':'2021-12-31'])['CAGR']},
        'note': '本檔不含任何驗證期（2022 起）的基差、訊號或報酬統計；div_points 是輸入資料，涵蓋全期。',
        'shas': shas(),
    }
    dump(out, HERE / 'data_check.json'); print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1)[:6000])


def cmd_prereg(a):
    assert not (HERE / 'PREREG.json').exists()
    p = {
        'id': 'S124', 'title': '除息季台指期逆價差：只在逆價差大於預估股利點時，用 TX 多單取代 0050', 'written_at': str(datetime.datetime.now())[:19],
        'hypothesis': '期貨價應扣掉到期前預期除息點數；若（現貨 − 期貨）− 預估除息點數 > 門檻，TX 多單持有到接近結算可多賺這段超額貼水，贏過同名目的 0050 含息。',
        'periods': {'train': list(L.TRAIN), 'valid': list(L.VALID), 'note': 'TX 逐契約資料 2016-10-05～2026-10-05。訓練與驗證各自從持有 0050 起算，部位不跨期。'},
        'exceptions': ['執行日 0050 沒有交易（2025-06-11～17 一拆四停牌，資料檢查時發現）→ 順延到 0050 下一個交易日收盤執行；若因此落在結算日且手上是到期契約，用到期契約當日收盤（13:30 最後成交價）出場。', 'next 月份契約在訊號日未掛牌（2018 年中以前只掛 2 個連續月＋季月，共 14 個月）→ 視為無訊號，持有 0050。', 'next 契約執行日成交量中位數約 280 口、最少 32 口，2 點滑價偏樂觀，另看 5 點。'],
        'timing': {'訊號日': '每月近月契約結算日 S 的前 2 個交易日（S−2）收盤', '執行日': 'S−1 收盤（0050 與 TX 都用收盤）', '持有': '到下一個月 S′−1 收盤；依 S′−2 訊號續抱（換月，2 邊成本）或換回 0050',
                   '契約': 'near＝執行日的次近月（隔天結算後成為近月；持有到它自己結算前一日）；next＝再下一個月份（持有一個月後仍剩約一個月）。全程不碰到期契約在結算日的價格（S123 口徑）。'},
        'signal': {'超額貼水': '（訊號日加權指數收盤 − 該契約訊號日收盤）− 預估除息點數', '門檻比較': '超額貼水 ÷ 訊號日加權指數 > 門檻 → 等名目換成 TX；否則持有 0050',
                   '預估除息點數（主估法，判定用）': '去年同月份契約結算日 E′（第三個週三規則）往前 n 日曆天（n＝本契約預定結算日 − 訊號日）窗口 (E′−n, E′] 內，加權指數實際除息蒸發點數合計，原樣不縮放。',
                   '為何不用已公告除權息表': '本機 TWT49U 只有除息當日結果、沒有公告日，無法不偷看；改用純歷史估法（題目允許）。',
                   '利息': '依題目定義不扣持有成本（利率）。現金 0 利率為主設定。'},
        'grids(最多6格)': {k: {'contract': v[0], 'threshold_excess_over_index': v[1]} for k, v in L.GRIDS.items()},
        'position': '等名目：換入時 TX 名目＝當時 0050 部位市值（可分割口數，不取整）；保證金外的現金 0 利率（敏感度 1.5%，對 85% 現金按日曆天計）。持有期間不再平衡。',
        'costs': {'TX': '期交稅 0.002%／邊＋手續費 50 元／口／邊＋滑價 2 點／邊（另報 1／3／5 點）；換月＝2 邊', '0050': '買 0.1425%；賣 0.1425%＋證交稅 0.1%', '成本加倍': 'TX 與 0050 所有成本 ×2'},
        'benchmark': '同一段日期一直持有 0050 含息（不扣成本）',
        'train_selection_rule': '六格中，換入次數 ≥ 3 且 TX 持有日 ≥ 60 的格子裡，取「換倉期間日超額報酬 t 值」最高者凍結；沒有格子符合次數條件時取 TX 持有日最多者。'
                                '訓練門檻＝年化超額 > 0 且 t ≥ 2；若凍結格沒過訓練門檻，仍跑一次驗證，但最終不得判通過。',
        'verdict_rule(驗證期，事前寫死)': {
            'C1': '驗證期相對 0050 含息的年化超額（策略年化 − 0050 年化）> 0，且換倉期間日超額報酬（策略日報酬 − 0050 日報酬；「換倉期間」＝當日報酬來自 TX 或當日有換倉成本的日子）平均 > 0、t ≥ 2',
            'C2': '所有成本加倍後，年化超額仍 > 0',
            'C3': '2022～2026 五個曆年，策略年報酬 − 0050 年報酬 > 0 的年數 ≥ 4（整年沒換倉＝超額 0＝不算正）',
            '通過': 'C1、C2、C3 全過，且凍結格有過訓練門檻', '另報（不判定）': 'MDD、追繳風險（原始保證金 15%、維持 75%；期貨帳戶放 1.0／1.5／2.0 倍原始保證金三種情境，只看日收盤）',
        },
        'also_report(不判定)': ['滑價 1／3／5 點、利率 1.5%、小台／微台成本', '預估點數改用「去年同窗口殖利率 × 今年指數」的敏感度', '換倉日拆解：TX 對（加權＋實際除息）、（加權＋實際除息）對 0050',
                             '30% 底倉帳戶的年化影響＝0.3 × 年化超額', '小台／微台最低資金'],
        'prior_knowledge(寫 PREREG 前已知)': [
            'S103：0050 底倉全期改 TX 不通過；驗證期 0050 因台積電權重高，2024～2026 大幅贏以加權為標的的 TX（F3_S70 少 3.5pp／年）。所以本題先驗偏負。',
            'S103：TX − 加權的日差按曆月平均年化約 +4.0%，6～7 月最大；逐年差異大（2026 轉正價差）。',
            '已看過 div_points 的逐年合計（輸入資料）：除息點數 2023～2026 每年約 560～720 點、殖利率由 4.8% 降到 1.6%。因此主估法選「點數不縮放」而不是「殖利率縮放」，這個選擇受到該觀察影響。',
            '寫 PREREG 前沒有看過任何一格的報酬，也沒看過任何驗證期的基差／超額貼水數字；data_check.json 只含訓練期的估計誤差。',
        ],
        'validation_once': 'validate 只跑一次；results.json 已存在就拒跑。驗證後不換格；事後分析另存 results_posthoc.json。',
        'shas': shas(),
    }
    dump(p, HERE / 'PREREG.json'); print(write_sha(HERE / 'PREREG.json'))


def cmd_train(a, out=None, period=None):
    out = Path(out or HERE); lo, hi = period or L.TRAIN
    pre = json.loads((HERE / 'PREREG.json').read_text())
    allc, tw, e50, divp, cal_all = base()
    cyc = L.cycles(allc, tw, divp, cal_all)
    res = {}
    for g in L.GRIDS:
        df, rep = full_report(allc, tw, e50, divp, cyc, g, lo, hi)
        res[g] = rep
    elig = [g for g in L.GRIDS if res[g]['main']['n_switch_in'] >= 3 and res[g]['main']['tx_days'] >= 60]
    pick = max(elig, key=lambda g: res[g]['main']['sw_t']) if elig else max(L.GRIDS, key=lambda g: res[g]['main']['tx_days'])
    pm = res[pick]['main']
    passed = bool(pm['ann_excess'] > 0 and (pm['sw_t'] or 0) >= 2 and (pm['sw_mean_daily_ex_bp'] or 0) > 0)
    cur = shas()
    dump({'period': [lo, hi], 'grids': res, 'eligible': elig, 'picked': pick, 'train_gate_passed': passed, 'cycles_train': cyc_rows(cyc, lo, hi),
          'code_matches_prereg': cur['code'] == pre['shas']['code'], 'data_matches_prereg': cur['data'] == pre['shas']['data']}, out / 'results_train.json')
    if not a.dry:
        assert not (HERE / 'FROZEN.json').exists()
        dump({'frozen_grid': pick, 'definition': {'contract': L.GRIDS[pick][0], 'threshold': L.GRIDS[pick][1]}, 'train_gate_passed': passed,
              'train_main': {k: pm[k] for k in ('ann_excess', 'sw_t', 'sw_mean_daily_ex_bp', 'n_switch_in', 'tx_days', 'years_positive', 'n_years')},
              'eligible': elig, 'train_table': {g: {k: res[g]['main'][k] for k in ('ann_excess', 'sw_t', 'n_switch_in', 'tx_days')} for g in L.GRIDS},
              'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'frozen_at': str(datetime.datetime.now())[:19], 'shas': cur,
              'note': '若 train_gate_passed 為 False：仍依事前規則跑一次驗證，但最終不得判通過。'}, HERE / 'FROZEN.json')
        print(write_sha(HERE / 'FROZEN.json'))
    for g in L.GRIDS:
        m = res[g]['main']; print(g, {k: m[k] for k in ('ann_excess', 'sw_t', 'sw_mean_daily_ex_bp', 'n_switch_in', 'n_rolls', 'tx_days', 'years_positive')})
    print('picked', pick, passed)


def cmd_validate(a, out=None, period=None):
    out = Path(out or HERE); lo, hi = period or L.VALID
    if not a.dry:
        assert not (HERE / 'results.json').exists(), 'results.json 已存在：驗證只跑一次'
    fz = json.loads((HERE / ('FROZEN.json')).read_text()) if not a.dry else {'frozen_grid': a.grid or 'N00', 'train_gate_passed': False, 'shas': shas()}
    g = fz['frozen_grid']
    allc, tw, e50, divp, cal_all = base()
    cyc = L.cycles(allc, tw, divp, cal_all)
    df, rep = full_report(allc, tw, e50, divp, cyc, g, lo, hi)
    m = rep['main']; x2 = rep['sensitivity']['cost_x2']
    J = {'C1_ann_excess_gt0_and_t_ge2': bool(m['ann_excess'] > 0 and (m['sw_mean_daily_ex_bp'] or 0) > 0 and (m['sw_t'] or 0) >= 2),
         'C2_cost_x2_still_positive': bool(x2['ann_excess'] > 0),
         'C3_years_positive_ge4of5': bool(m['years_positive'] >= 4),
         'train_gate_passed': bool(fz['train_gate_passed'])}
    verdict = '通過' if all(J.values()) else '不通過'
    # 敏感度：殖利率縮放估法（不判定）
    cyc_y = L.cycles(allc, tw, divp, cal_all, est_mode='yield')
    _, _, sy = run_cell(allc, e50, cyc_y, g, lo, hi)
    last_px = float(allc[allc['date'] == allc['date'].max()].sort_values('contract')['close'].iloc[0])
    cap = {k: {'notional_per_lot': last_px * v, 'margin_15pct': last_px * v * 0.15, 'min_account_if_30pct_base_1lot': last_px * v / 0.3, 'min_account_if_30pct_base_5lots(取整誤差≤10%)': last_px * v * 5 / 0.3}
           for k, v in L.MULT.items()}
    cur = shas()
    res = {'period': [lo, hi], 'last_data_day': str(df.index[-1].date()), 'frozen_grid': g, 'verdict': verdict, 'judgement': J, 'main': m,
           'cost_x2': x2, 'sensitivity': rep['sensitivity'], 'margin_risk': rep['margin_risk'], 'decomp_tx_days': rep['decomp_tx_days'], 'trades': rep['trades'],
           'est_yield_scaled_sensitivity(不判定)': {k: sy[k] for k in ('ann_excess', 'sw_t', 'n_switch_in', 'tx_days', 'years_positive')},
           'base30_account_ann_pp': 0.3 * m['ann_excess'] * 100, 'min_capital(以 %s 近月收盤 %.0f 計)' % (df.index[-1].date(), last_px): cap,
           'cycles_valid': cyc_rows(cyc, lo, hi),
           'code_matches_frozen': cur['code'] == fz['shas']['code'], 'data_matches_frozen': cur['data'] == fz['shas']['data'], 'ran_at': str(datetime.datetime.now())[:19]}
    dump(res, out / 'results.json')
    print(verdict, J); print(json.dumps(L.rnd({k: m[k] for k in m if k != 'yearly'}), ensure_ascii=False)); print(json.dumps(L.rnd(m['yearly']), ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--out'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--grid')
    a = ap.parse_args()
    if a.cmd == 'dryrun':     # 把驗證流程套在訓練期，輸出到暫存資料夾；只確認程式能跑，不碰驗證期
        a.dry = True; cmd_validate(a, a.out, L.TRAIN)
    else:
        {'divpts': cmd_divpts, 'check': cmd_check, 'prereg': cmd_prereg, 'train': cmd_train, 'validate': cmd_validate}[a.cmd](a)
