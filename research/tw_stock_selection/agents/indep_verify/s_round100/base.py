"""共用：載入資料、跑一條路徑、開跑前檢查（登記第八節 2）。檢查只跑對照組，不碰任何湊法。"""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parents[1]
sys.path[:0] = [str(HERE), str(AG / 'r109_replicate_s108')]
import r109lib as L
import round_engine as E
from judge import STARTS

PREREG = AG / 's_round100/PREREG.txt'
PREREG_SHA = '23e339f35dbbf55e4ecac4e57485f3de7ac5de34528cb4061ee7057be03018d9'
CODE = ('round_engine.py', 'judge.py', 'base.py', 'step0.py', 'run.py')


def code_sha():
    return {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in CODE}


MISSING = [('2023-04-14', '2731', 169.0)]      # D-473：參考檔唯一准缺的一筆，169.00＝官方日 K 開盤價


def check_open(buys, ref):
    """買進 [(日期, 代號, 開盤價)] 對參考檔：有的逐筆相同；沒有的必須剛好是 MISSING 那一筆、價格也相同（D-473）。"""
    miss = [x for x in buys if x[:2] not in ref]
    bad = [x for x in buys if x[:2] in ref and not abs(ref[x[:2]] - x[2]) <= 1e-9]
    return dict(n=len(buys), n_same=len(buys) - len(miss) - len(bad), missing=miss, different=bad, ok=miss == MISSING and not bad)


class Data:
    def __init__(self):
        self.P, self.U, rt = L.load()
        from s19lib import COSTS, s10lib, stlib
        self.s10lib, self.stlib, self.strict = s10lib, stlib, COSTS['strict']
        self.sig = {s: s10lib.make_signal_s10(self.P, self.U, rt, shift=s) for s in L.SHIFTS}
        ix = self.P.IDX
        self.t = {STARTS[0]: int(np.searchsorted(ix.values, np.datetime64(STARTS[0]))), STARTS[1]: int(self.P.t0)}
        assert all(str(ix[t].date()) == k for k, t in self.t.items()) and str(ix[-1].date()) == '2026-10-22'

    def paths(self, start, rule=None):
        """20 條路徑：[(成績, st, 淨值, 交易)]，次序＝晚 0～3 天 × 80～120 萬。"""
        P, ts, out = self.P, self.t[start], []
        for s in L.SHIFTS:
            for m in L.MULTS:
                nav, lg, st = E.simulate_round(P, self.sig[s], self.U, start_t=ts, capital=1e6 * m, sweep_min=2e4 * m, cost=self.strict, rule=rule)
                row = dict(shift=s, mult=m, cagr=self.stlib.cagr(nav, P.IDX[ts], P.IDX[-1]), maxdd=self.stlib.maxdd(nav, P.IDX[ts], P.IDX[-1]),
                           **{k: st[k] for k in ('maxw', 'maxw_date', 'maxw_code', 'n_buy', 'n_up', 'n_down', 'n_same', 'cut_cap', 'cut_cash')})
                out.append((row, st, nav, lg))
        return out


def precheck(D):
    """(a) 正式基準；(b) 對照組 40 條與 S108 存檔相同；(c) 標準路徑 2021 起買進開盤價＝證交所盤後檔。回傳 (結果, 對照組)。"""
    P, st = D.P, D.stlib
    n, lg, _ = D.s10lib.simulate_s10(P, D.sig[0], D.U, sat_w=0.7, sizing='W10', lock=False, cost=D.strict, capital=1e6)
    a = dict(since2019=st.cagr(n, pd.Timestamp(STARTS[0]), P.IDX[-1]), full=st.cagr(n, P.IDX[P.t0], P.IDX[-1]), maxdd=st.maxdd(n, P.IDX[P.t0], P.IDX[-1]),
             n_closed=int((lg['why'] != 'open_end').sum()))
    a['ok'] = bool(abs(a['since2019'] - L.TARGET['since2019']) < 1e-9 and abs(a['full'] - L.TARGET['full']) < 1e-9 and round(a['maxdd'], 4) == -.3161 and a['n_closed'] == 381)
    old = json.loads((AG / 's108_whole_lot_flex/results.json').read_text())['cells']
    ctl, worst = {}, 0.0
    for start, nm in zip(STARTS, ('2019', 'full')):
        ctl[start] = D.paths(start)
        for row, *_ in ctl[start]:
            o = old[f'{nm}|Z0|100萬']['paths'][f"x{row['mult']}|+{row['shift']}"]
            worst = max(worst, abs(row['cagr'] - o['cagr']), abs(row['maxdd'] - o['maxdd']), abs(row['maxw'] - o['wmax_max']))
    b = dict(max_abs_diff_vs_s108=worst, ok=worst <= 1e-9)
    ref = {(r['date'], r['code']): float(r['whole_open']) for r in csv.DictReader(open(AG / 's155_intraday_oddlot/events.csv')) if r['side'] == 'B'}
    std = ctl[STARTS[0]][2]
    assert (std[0]['shift'], std[0]['mult']) == (0, 1.0)
    buys = [(str(P.IDX[f['t']].date()), str(P.COLS[f['j']]), f['open']) for f in std[1]['fills'] if P.IDX[f['t']].year >= 2021]
    c = check_open(buys, ref)
    return dict(a=a, b=b, c=c, ok=a['ok'] and b['ok'] and c['ok']), ctl
