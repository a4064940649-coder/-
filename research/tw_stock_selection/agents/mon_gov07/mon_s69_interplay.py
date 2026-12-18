#!/usr/bin/env python3
"""MON-GOV07 補充：確認題（B 案兩關）與 S69 十年計畫（PLAN_FROZEN）在同一條路徑上的交互作用（近似）。
近似：月＝每年 12 個等長區間（約 20.46 個交易日）；兩題視為同一起點（實際 S69 早約 2.5 個月）；S69 用策略與 0050 的 21 日複利報酬差。
只讀 S69 的登記文件（PLAN_FROZEN.json）；不讀任何前推或實盤淨值。python3 -I -B mon_s69_interplay.py
"""
import sys, json, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import mon_recalc as m
ROOT = m.ROOT
plan = json.loads((ROOT / 'agents/s69_forward_validation_plan/PLAN_FROZEN.json').read_text())
UT = [l['efficacy_t_min'] for l in plan['looks']]; FT = [l['futility_t3_max'] for l in plan['looks']]
PRAG = [l['pragmatic_stop_if_m_lt0'] for l in plan['looks']]
NSIM, B = 20000, 21


def one(pool, years, rng):
    T = m.YEARS[years]; n = len(pool); nb = math.ceil(T / B); off = np.arange(B)
    acc = {k: 0 for k in ('both', 'both6', 's69_eff', 'stop_before_end', 'both_and_not_stopped', 'both6_and_not_stopped',
                          'both_or_s69eff', 'both6_or_s69eff', 'eff_before_final', 'both_and_gS1S5', 'term_stop')}
    for s0 in range(0, NSIM, 1000):
        st = rng.integers(0, n, size=(1000, nb))
        idx = ((st[:, :, None] + off[None, None, :]) % n).reshape(1000, nb * B)[:, :T]
        X = pool[idx]
        x = X[:, :, :4]; mu = x.mean(axis=1); y = x - mu[:, None, :]; var = (y ** 2).mean(axis=1)
        sr = mu / np.sqrt(var * T / (T - 1)); g3 = (y ** 3).mean(axis=1) / var ** 1.5; g4 = (y ** 4).mean(axis=1) / var ** 2
        zp = sr * math.sqrt(T - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
        q = m.bl.nw_lag(T); S = var.copy()
        for j in range(1, q + 1):
            S += 2 * (1 - j / (q + 1)) * (y[:, j:, :] * y[:, :-j, :]).sum(axis=1) / T
        th = mu / np.sqrt(S / T)
        both = m.judge(zp, th, m.zk(1)); both6 = m.judge(zp, th, m.zk(6))
        nav = np.cumprod(1 + X[:, :, 4], axis=1); navb = np.cumprod(1 + X[:, :, 6], axis=1)
        me_i = (np.arange(1, 12 * years + 1) * T / (12 * years)).round().astype(int) - 1   # 每年 12 個等長「月」（約 20.46 日）
        me = np.concatenate([np.ones((1000, 1)), nav[:, me_i]], axis=1); meb = np.concatenate([np.ones((1000, 1)), navb[:, me_i]], axis=1)
        xm = me[:, 1:] / me[:, :-1] - meb[:, 1:] / meb[:, :-1]
        eff = np.zeros(1000, bool); stop = np.zeros(1000, bool); eff_early = np.zeros(1000, bool); term = np.zeros(1000, bool)
        nlook = min(10, xm.shape[1] // 12)
        for k in range(1, nlook + 1):
            w = xm[:, :12 * k]; mean = w.mean(axis=1); se = w.std(axis=1, ddof=1) / math.sqrt(12 * k)
            t = mean / se; t3 = (mean - 0.0025) / se
            e = (t >= UT[k - 1]) & ~stop                 # 已停用者不再檢視
            eff |= e
            if k < years:
                eff_early |= e
                s = ((t3 <= FT[k - 1]) | (PRAG[k - 1] & (mean < 0))) & ~eff
                stop |= s
            if k == 10:
                term |= (mean * 12 < 0.03) & ~eff & ~stop
        acc['both'] += both.sum(); acc['both6'] += both6.sum(); acc['s69_eff'] += eff.sum(); acc['stop_before_end'] += stop.sum()
        acc['both_and_not_stopped'] += (both & ~stop).sum(); acc['both6_and_not_stopped'] += (both6 & ~stop).sum()
        acc['both_or_s69eff'] += (both | eff).sum(); acc['both6_or_s69eff'] += (both6 | eff).sum()
        acc['eff_before_final'] += eff_early.sum(); acc['term_stop'] += term.sum()
    return {k: v / NSIM for k, v in acc.items() if k != 'both_and_gS1S5'}


out = {}
for col, h in (('V_BRIDGE', (1.1032, 1.2208)), ('V_MASK', None)):
    df, hh = m.load(col, h); sc = m.scenarios(df); rng = np.random.default_rng(690069)
    for name in ('N0_full', 'N0_late', 'I_2.4', 'I_9', 'I_20', 'II_9'):
        for y in (6, 10):
            out[f'{col}|{name}|{y}y'] = one(sc[name], y, rng)
            print(col, name, y, {k: round(v, 4) for k, v in out[f'{col}|{name}|{y}y'].items()}, flush=True)
(Path(__file__).parent / 'mon_s69_interplay_results.json').write_text(json.dumps(out, indent=1))
