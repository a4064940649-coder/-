#!/usr/bin/env python3
"""S114 台指期隔夜效應：事前登記 → 訓練選格 → 凍結 → 驗證（只跑一次）。
用法：python3 -I -B run_s114.py prereg | train | validate
"""
import json, sys, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pandas as pd
import s114lib as L

PRIMARY_SLIP = 2.0


def wjson(name, obj):
    p = HERE / name
    p.write_text(json.dumps(L.rnd(obj), ensure_ascii=False, indent=1), encoding='utf-8')
    if name in ('PREREG.json', 'FROZEN.json'):
        (HERE / name.replace('.json', '.sha256')).write_text(L.sha(p) + '  ' + name + '\n')
    return p


def code_sha():
    return {f: L.sha(HERE / f) for f in ['s114lib.py', 'run_s114.py', 'data_check.py']}


def grid_block(m, g, lo, hi, with_corr=True, mult=200):
    sl = slice(lo, hi)
    out = {}
    net, gross, cost, s = L.strat_returns(m, g, slip=PRIMARY_SLIP, mult=mult)
    out['primary_slip2'] = L.metrics(net.loc[sl], s.loc[sl], gross.loc[sl], cost.loc[sl])
    out['gross_no_cost'] = L.metrics(gross.loc[sl], s.loc[sl])
    sens = {}
    for lab, kw in [('slip1', dict(slip=1.0)), ('slip3', dict(slip=3.0)), ('fee_x2_slip2', dict(slip=2.0, fee_mult=2.0)),
                    ('all_cost_x2_slip2', dict(slip=2.0, cost_mult=2.0))]:
        n2, g2, c2, s2 = L.strat_returns(m, g, mult=mult, **kw)
        mm = L.metrics(n2.loc[sl], s2.loc[sl], g2.loc[sl], c2.loc[sl])
        sens[lab] = {k: mm[k] for k in ['CAGR', 'sharpe', 'maxDD', 'mean_net_bps_in_market', 't_in_market', 'cost_share_of_gross']}
    if mult == 200:
        # 進場用實測「收盤最後最佳賣價 − 收盤價」，出場（開盤集合競價）1 點
        ex = L.close_exec(m).fillna(PRIMARY_SLIP)
        rt = (2 * (L.TAX * m['prev_close'] + L.FEE / 200) + ex + 1.0) / m['prev_close']
        n3 = gross - rt * s
        mm = L.metrics(n3.loc[sl], s.loc[sl], gross.loc[sl], (rt * s).loc[sl])
        sens['entry_actual_ask_exit_1pt'] = {k: mm[k] for k in ['CAGR', 'sharpe', 'maxDD', 'mean_net_bps_in_market', 't_in_market', 'cost_share_of_gross']}
    out['sensitivity'] = sens
    if with_corr:
        out['corr_surge'] = L.corr_with_surge(net.loc[sl], s.loc[sl])
    return out


def bh_block(m, lo, hi):
    sl = slice(lo, hi)
    r = L.bh_returns(m, slip=PRIMARY_SLIP).loc[sl]
    out = L.metrics(r)
    out['corr_surge'] = L.corr_with_surge(r, pd.Series(1.0, index=r.index))
    return out


def prereg():
    if (HERE / 'PREREG.json').exists():
        sys.exit('PREREG.json 已存在，拒絕覆寫')
    p = {
        'id': 'S114 台指期隔夜效應', 'written': str(datetime.date.today()),
        'prior_knowledge': 'tw_rule_edges/tx_futures_tests.json 已看過全期 O1 隔夜（+8.34bps、t 4.41）與三段分期結果，屬探索；O2–O4 在全期與驗證期的數字事前未看。',
        'data': {str(k): v for k, v in {L.TXDIR / 'input/prices.csv': L.sha(L.TXDIR / 'input/prices.csv'), L.TXDIR / 'input/all_contracts.csv': L.sha(L.TXDIR / 'input/all_contracts.csv'),
                                         L.TAIEX: L.sha(L.TAIEX), L.SURGE: L.sha(L.SURGE)}.items()},
        'code_sha256': code_sha(),
        'periods': {'train': L.TRAIN, 'valid': L.VALID, 'note': '資料實際到 2026-10-05'},
        'return_definition': '第 t 天報酬＝t 日日盤開盤 ÷ t−1 日日盤收盤 − 1，同一契約（prices.csv 在 t 日的近月；結算日收盤即改買次月）。名目曝險＝淨值×1，每晚重設（不做口數取整）。白天空手。',
        'grids': {'O1': '每天隔夜', 'O2': '只在進場日為週一到週四時隔夜', 'O3': '進場日加權指數收盤 > 自身 20 日均線時隔夜（加權 13:30 收盤，早於期貨 13:45）',
                  'O4': '進場日 TX 日盤下跌（同契約收盤 < 開盤）時隔夜'},
        'costs': {'tax': '0.002% 每邊', 'fee': '每口每邊 50 元（TX＝0.25 點）', 'slippage_primary': '每邊 2 點', 'sensitivity': ['每邊 1、3 點', '手續費×2', '全部成本×2', '進場用實測收盤最後最佳賣價−收盤價、出場 1 點'],
                  'round_trip': '每個在場夜晚一趟來回（收盤買、開盤賣）'},
        'benchmark': '買進持有 TX 近月（同契約收盤到收盤，結算日收盤換月扣兩邊成本、2 點滑價），名目＝淨值×1',
        'metrics': '年化（CAGR，245 日）、波動、Sharpe（rf=0，×√245，含空手日 0 報酬）、MDD、在場比例、成本占毛報酬比、最差單日、逐年、與 SURGE（s102 V_BRIDGE|現行）日報酬相關',
        'selection_rule': '訓練期（2016-10～2021-12）以主成本（2 點滑價）淨 Sharpe 最高者凍結；同時記錄該格訓練期是否滿足「在場夜平均淨報酬 > 0 且 t ≥ 2」。只凍結一格。',
        'validation_criteria(全部成立才算通過)': {
            'C1': '驗證期主成本下在場夜平均淨報酬 > 0 且 t ≥ 2',
            'C2': '驗證期年化 Sharpe > 買進持有 Sharpe',
            'C3': '驗證期 MDD 不深於買進持有 MDD',
            'C4': '驗證期全部成本×2（2 點滑價基礎上稅、費、滑價皆加倍）後在場夜平均淨報酬仍 > 0'},
        'validation_runs': '只跑一次；results.json 存在即拒跑。未凍結格的驗證數字只列參考，不算數。',
    }
    wjson('PREREG.json', p); print('PREREG 寫入', L.sha(HERE / 'PREREG.json'))


def train():
    if (HERE / 'FROZEN.json').exists():
        sys.exit('FROZEN.json 已存在，拒絕覆寫')
    m = L.load()
    res = {'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'period': L.TRAIN, 'grids': {}, 'buy_hold': bh_block(m, *L.TRAIN)}
    for g in L.GRIDS:
        res['grids'][g] = grid_block(m, g, *L.TRAIN)
    sh = {g: res['grids'][g]['primary_slip2']['sharpe'] for g in L.GRIDS}
    best = max(sh, key=sh.get)
    b = res['grids'][best]['primary_slip2']
    gate = bool(b['mean_net_bps_in_market'] > 0 and b['t_in_market'] >= 2)
    res['selection'] = {'sharpe_by_grid': sh, 'frozen': best, 'train_gate_mean>0_t>=2': gate}
    wjson('results_train.json', res)
    fz = {'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'results_train_sha256': L.sha(HERE / 'results_train.json'), 'code_sha256': code_sha(),
          'frozen_grid': best, 'definition': json.loads((HERE / 'PREREG.json').read_text())['grids'][best], 'primary_slip_pts': PRIMARY_SLIP,
          'train_gate_passed': gate, 'written': str(datetime.date.today())}
    wjson('FROZEN.json', fz)
    print(json.dumps(L.rnd(res['selection']), ensure_ascii=False))


def validate():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在，驗證只跑一次')
    fz = json.loads((HERE / 'FROZEN.json').read_text())
    g = fz['frozen_grid']
    m = L.load()
    res = {'frozen_sha256': L.sha(HERE / 'FROZEN.json'), 'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'code_sha256_now': code_sha(),
           'code_unchanged_since_freeze': code_sha() == fz['code_sha256'], 'period': L.VALID, 'frozen_grid': g}
    v = grid_block(m, g, *L.VALID)
    bh = bh_block(m, *L.VALID)
    p = v['primary_slip2']
    c = {'C1': bool(p['mean_net_bps_in_market'] > 0 and p['t_in_market'] >= 2),
         'C2': bool(p['sharpe'] > bh['sharpe']),
         'C3': bool(p['maxDD'] >= bh['maxDD']),
         'C4': bool(v['sensitivity']['all_cost_x2_slip2']['mean_net_bps_in_market'] > 0)}
    res['frozen_result'] = v; res['buy_hold'] = bh
    res['criteria'] = c; res['pass_all'] = all(c.values())
    # 小台／微台（假設價格與 TX 相同、同樣滑價點數、手續費每口每邊 50 元）
    last = float(m['close'].iloc[-1])
    small = {}
    for k, mult in L.MULT.items():
        n2, g2, c2, s2 = L.strat_returns(m, g, slip=PRIMARY_SLIP, mult=mult)
        mm = L.metrics(n2.loc[L.VALID[0]:L.VALID[1]], s2.loc[L.VALID[0]:L.VALID[1]], g2.loc[L.VALID[0]:L.VALID[1]], c2.loc[L.VALID[0]:L.VALID[1]])
        rt_bps = 2 * L.side_cost_pts(last, PRIMARY_SLIP, mult=mult) / last * 1e4
        small[k] = {'NTD_per_pt': mult, 'contract_value_at_last_close': last * mult, 'min_equity_1lot(名目×1)': last * mult,
                    'margin_15pct_assumed': last * mult * 0.15, 'round_trip_cost_bps_at_last_close': rt_bps,
                    'valid_CAGR': mm['CAGR'], 'valid_sharpe': mm['sharpe'], 'valid_mean_net_bps_in_market': mm['mean_net_bps_in_market'],
                    'valid_t_in_market': mm['t_in_market'], 'valid_cost_share_of_gross': mm['cost_share_of_gross']}
    res['contract_sizes'] = small
    res['reference_only_unselected_grids(不算數)'] = {x: grid_block(m, x, *L.VALID) for x in L.GRIDS if x != g}
    # 全期（訓練＋驗證）參考
    res['full_period_reference'] = {x: {k: grid_block(m, x, '2016-10-01', '2026-10-31', with_corr=False)['primary_slip2'][k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD', 'in_market', 'mean_net_bps_in_market', 't_in_market']} for x in L.GRIDS}
    res['full_period_reference']['buy_hold'] = {k: L.metrics(L.bh_returns(m))[k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD']}
    wjson('results.json', res)
    print(json.dumps(L.rnd({'grid': g, 'criteria': c, 'pass_all': res['pass_all'], 'valid': {k: p[k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD', 'mean_net_bps_in_market', 't_in_market', 'in_market', 'cost_share_of_gross']},
                            'bh': {k: bh[k] for k in ['CAGR', 'vol', 'sharpe', 'maxDD']}}), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'prereg': prereg, 'train': train, 'validate': validate}[sys.argv[1]]()
