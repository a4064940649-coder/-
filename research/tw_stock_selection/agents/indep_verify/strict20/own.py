#!/usr/bin/env python3
"""STRICT20-SENS 獨立重算（獨立複核；D-531）。只讀了 PLAN.md 第二節與它列的檔，沒有開 agents/strict20_sens 其他檔。
資料層（面板接合、參考價、漲跌停、股池、SURGE 分數）用計畫指定的 rep_s154/replib.py，只 import；三項都不改這一層。
以下是自己寫的：每月名單、晚 d 天、禁買、整個帳戶模擬、年化與回撤。
用法：python3 -I -B own.py <快取資料夾> base｜all <結果檔>。base＝只重現主要帳戶。主要帳戶對不上就停，不跑三項。"""
import csv
import gzip
import hashlib
import io
import json
import math
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

AG = Path(__file__).resolve().parents[2]
CAPS = (600_000, 800_000, 1_000_000, 1_500_000, 2_000_000)
FEE, TAX, ETF_TAX, MIN_FEE, SLIP = 0.001425 * 0.28, 0.003, 0.001, 20.0, 0.003


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- 名單
def deadline_row(idx, month, extended):
    """營收月 month 的出名單列：次月 10 日（或延後的期限）以後第一個交易日，再往後一個交易日。"""
    due = max((month + 1).to_timestamp() + pd.Timedelta(days=9), extended.get(month, pd.Timestamp(0)))
    return int(idx.searchsorted(due)) + 1


def monthly_lists(P, Z, late, tables):
    """每月名單 {出名單列: (買進欄號依名次, 可續抱欄號)}。late＝出名單日晚幾個交易日，用晚的那天重排。"""
    extended, day15 = tables
    out = {}
    for month in Z.index:
        first = deadline_row(P.IDX, month, extended)
        day = first + late
        if first < 61 or first >= P.T or day >= P.T:
            continue
        score = Z.loc[month].to_numpy(float).copy()
        if np.count_nonzero(P.U[first] & np.isfinite(score)) < 50:
            continue
        for code, a, b, dd in day15:                              # 15 日期限的保險、金控：還沒到期限就看不到
            if a <= month and (b is None or month <= b) and code in P.cj:
                if int(P.IDX.searchsorted((month + 1).to_timestamp() + pd.Timedelta(days=dd - 1))) > day:
                    score[P.cj[code]] = np.nan
        ranked = [(-score[j], j) for j in range(P.N) if P.U[day, j] and np.isfinite(score[j]) and P.ABOVE60[day, j]]
        ranked = [j for _, j in sorted(ranked)]
        out[day] = ([j for j in ranked[:10] if P.RET20[day, j] > 0.10], frozenset(ranked[:20]))
    return out


def list_tables(root):
    d = root / 'raw/rev_deadline_exceptions'
    ex = {pd.Period(r['rev_month'], 'M'): pd.Timestamp(r['actual_deadline']) for r in csv.DictReader(io.StringIO((d / 'deadline_exceptions.csv').read_text('utf-8-sig'))) if r['apply'].strip() == '1'}
    d15 = [(r['code'].strip(), pd.Period(r['start_month'], 'M'), pd.Period(r['end_month'], 'M') if (r['end_month'] or '').strip() else None, int(r['deadline_day']))
           for r in csv.DictReader(io.StringIO((d / 'ins15_list.csv').read_text('utf-8-sig')))]
    return ex, d15


def delayed(lists, d, T):
    """名單不變，買賣都晚 d 天：把第 k 列整份搬到 k＋d；搬出資料尾端的不做。"""
    return {k + d: v for k, v in lists.items() if k + d < T}


# ---------------------------------------------------------------- 帳戶
def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def fee(sh, px):
    whole = sh // 1000 * 1000
    return sum(max(MIN_FEE, q * px * FEE) for q in (whole, sh - whole) if q > 0)


class Account:
    def __init__(self, P, start, capital, banned=()):
        self.P, self.t0, self.banned = P, start, banned           # banned：[(欄號, 起列, 迄列)]
        self.cash, self.etf, self.floor = float(capital), 0.0, 0.3 * capital
        self.hold, self.trades = {}, []
        self.nav = np.full(P.T, np.nan)
        self.nav[start] = capital
        on = P.MK > 0
        self.last = np.where(on.any(0), P.T - 1 - np.argmax(on[::-1], axis=0), -1)

    def quoted(self, t, j):
        o = self.P.O[t, j]
        return np.isfinite(o) and o > 0

    def equity(self, t):
        x = self.cash + self.etf
        for j, h in self.hold.items():
            x += h['val'] * (self.P.O[t, j] / self.P.REF[t, j] if self.quoted(t, j) else 1.0)
        return x

    def receive(self, h, gross, sh):
        net = gross - fee(sh, gross / sh) - gross * TAX
        self.cash += net
        h['back'] += net

    def close_trade(self, j, t, why):
        h = self.hold.pop(j)
        self.trades.append(dict(j=int(j), code=str(self.P.COLS[j]), ent=h['ent'], exit=t, cost=h['cost'], back=h['back'], why=why))

    def round_lot(self, t, sh):
        return sh // 1000 * 1000 if t < self.P.odd_t else sh

    def sells(self, t):
        P, gone = self.P, set()
        for j in list(self.hold):
            h, o = self.hold[j], P.O[t, j]
            if t > self.last[j]:
                self.cash += h['val']
                h['back'] += h['val']
                self.close_trade(j, t, 'delist')
                gone.add(j)
            elif h['out'] and self.quoted(t, j) and o > P.LIMDN[t, j] + 1e-9:
                val, lim = h['val'] * o / P.REF[t, j], 0.05 * P.AMT[t, j]
                part = lim / val if np.isfinite(lim) and val > lim else 1.0
                sh = int(round(h['sh'] * part))
                self.receive(h, val * part * (1 - (0.5 * tick(o) / o + SLIP)), max(sh, 1))
                gone.add(j)
                if part >= 1.0:
                    self.close_trade(j, t, 'rule')
                else:
                    h['val'] *= 1 - part
                    h['sh'] = max(h['sh'] - sh, 0)
        return gone

    def rebalance(self, t):
        """換股日：衛星占比離 70% 超過 10 個百分點才動底倉的帳；衛星太多而閒錢不夠時，等比例減碼。"""
        P, eq = self.P, self.equity(t)
        if eq <= 0:
            return
        off = (eq - self.floor) / eq - 0.7
        if abs(off) <= 0.1 + 1e-12:
            return
        want = (1 - 0.7) * eq
        if off < 0:
            self.floor = want
            return
        need = want - (self.cash + self.etf)
        if need > 1e-6:
            can = {j: h['val'] * P.O[t, j] / P.REF[t, j] for j, h in self.hold.items() if not h['out'] and self.quoted(t, j) and P.O[t, j] > P.LIMDN[t, j] + 1e-9}
            total = sum(can.values())
            for j, val in can.items():
                h, o = self.hold[j], P.O[t, j]
                sh = self.round_lot(t, int(math.floor(h['sh'] * min(1.0, need / total))))
                if np.isfinite(P.AMT[t, j]):
                    sh = min(sh, self.round_lot(t, int(0.05 * P.AMT[t, j] / o)))
                if sh > 0 and h['sh'] > 0:
                    part = sh / h['sh']
                    self.receive(h, val * part * (1 - (0.5 * tick(o) / o + SLIP)), sh)
                    h['val'] *= 1 - part
                    h['sh'] -= sh
        self.floor = min(want, self.cash + self.etf)

    def buys(self, t, names, gone, half):
        P = self.P
        names = [j for j in names if j not in self.hold and j not in gone]
        room = 10 - len(self.hold)
        if not names or room <= 0:
            return
        from_etf = max(self.etf * (1 - half) * (1 - FEE - ETF_TAX) - (MIN_FEE if self.etf > 0 else 0.0), 0.0)
        each = max(self.equity(t) - self.floor, 0.0) / 10.0
        for j in names:
            if room <= 0:
                break
            o = P.O[t, j]
            if any(j == b and x <= t <= y for b, x, y in self.banned) or not self.quoted(t, j) or o >= P.LIMUP[t, j] - 1e-9:
                continue
            px = o * (1 + (0.5 * tick(o) / o + SLIP))
            money = max(self.cash, 0.0) + from_etf
            sh = self.round_lot(t, int(min(each, money) / (px * (1 + FEE))))
            if np.isfinite(P.AMT[t, j]):
                sh = min(sh, self.round_lot(t, int(0.05 * P.AMT[t, j] / o)))
            while sh > 0 and sh * px + fee(sh, px) > money + 1e-6:
                sh -= 1000 if t < P.odd_t else 1
            if sh <= 0 or sh * o < 0.5 * each:
                continue
            paid = sh * px + fee(sh, px)
            if self.cash < paid:
                from_etf -= paid - max(self.cash, 0.0)
            self.cash -= paid
            self.hold[j] = dict(val=sh * o, sh=sh, ent=t, cost=paid, back=0.0, out=False, new=True)
            room -= 1

    def park(self, half):
        """現金為負就賣 0050 補；現金滿 2 萬元（各種資金都一樣）就全買 0050。"""
        def got(x):
            g = x * (1 - half)
            return g - max(MIN_FEE, g * FEE) - g * ETF_TAX
        if self.cash < -1e-6 and self.etf > 0:
            need = -self.cash
            x = min(self.etf, (need + MIN_FEE) / ((1 - half) * (1 - FEE - ETF_TAX)))
            for _ in range(3):
                if got(x) >= need or x >= self.etf:
                    break
                x = min(self.etf, x + (need - got(x)) * 1.002)
            self.etf -= x
            self.cash += got(x)
        elif self.cash >= 20000.0:
            self.etf += (self.cash - max(MIN_FEE, self.cash * FEE)) / (1 + half)
            self.cash = 0.0

    def run(self, lists):
        P = self.P
        for t in range(self.t0 + 1, P.T):
            up = P.E50O[t] / P.E50[t - 1]
            self.etf *= up
            self.floor *= up
            gone = self.sells(t)
            po = P.E50O_raw[t] if np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0 else 100.0
            half = 0.5 * (0.01 if po < 50 else 0.05) / po
            if t - 1 in lists:
                self.rebalance(t)
                self.buys(t, lists[t - 1][0], gone, half)
            self.park(half)
            up = P.E50[t] / P.E50O[t]
            self.etf *= up
            self.floor *= up
            for j, h in self.hold.items():
                h['val'] *= P.CF[t, j] / P.O[t, j] if h['new'] else 1 + P.R[t, j]
                h['new'] = False
                if t in lists and j not in lists[t][1]:
                    h['out'] = True
            self.floor = min(self.floor, max(self.cash + self.etf, 0.0))
            self.nav[t] = self.cash + self.etf + sum(h['val'] for h in self.hold.values())
        for j in list(self.hold):
            self.hold[j]['back'] += self.hold[j]['val']
            self.close_trade(j, P.T - 1, 'open_end')
        return self


# ---------------------------------------------------------------- 統計
def stats(P, a, z, nav):
    days = (P.IDX[z] - P.IDX[a]).days
    peak, low = 0.0, 0.0
    for v in nav[a:z + 1]:
        peak = max(peak, v)
        low = min(low, v / peak - 1)
    return dict(cagr=float((nav[z] / nav[a]) ** (365.25 / days) - 1), maxdd=float(low))


def summary(P, lists, start, base_lists, make_lists, run):
    """三項。make_lists(晚幾天)→名單；run(名單, 資金, 禁買)→(成績, Account)。"""
    z = P.T - 1
    etf = stats(P, start, z, P.E50)['cagr']
    main, acct = run(base_lists, 1_000_000)
    paths = {}
    for late in range(4):
        L4 = base_lists if late == 0 else make_lists(late)
        for cap in CAPS:
            paths[f'{cap}|{late}'] = run(L4, cap)[0]
    c, d = [x['cagr'] for x in paths.values()], [x['maxdd'] for x in paths.values()]
    one = dict(cagr_min=min(c), cagr_median=statistics.median(c), cagr_max=max(c), maxdd_shallowest=max(d), maxdd_deepest=min(d), n_beat_0050=sum(x > etf for x in c), n=len(c))
    late = {n: {cap: run(delayed(base_lists, n, P.T) if n else base_lists, cap)[0] for cap in CAPS} for n in (0, 1, 2)}
    med = {n: statistics.median(x['cagr'] for x in late[n].values()) for n in late}
    two = {str(n): dict(median=med[n], median_minus_ontime_pp=(med[n] - med[0]) * 100, paired_pp={str(k): (late[n][k]['cagr'] - late[0][k]['cagr']) * 100 for k in CAPS},
                        maxdd_1m=late[n][1_000_000]['maxdd'], runs={str(k): v for k, v in late[n].items()}) for n in late}
    done = sorted((t for t in acct.trades if t['why'] != 'open_end'), key=lambda t: t['cost'] - t['back'])
    top = done[:5]
    ban = [(t['j'], t['ent'], t['exit']) for t in top]
    got = run(base_lists, 1_000_000, ban)[0]
    three = dict(top5=[dict(code=t['code'], ent=str(P.IDX[t['ent']].date()), exit=str(P.IDX[t['exit']].date())) for t in top], **got,
                 cagr_minus_main_pp=(got['cagr'] - main['cagr']) * 100, maxdd_minus_main_pp=(got['maxdd'] - main['maxdd']) * 100)
    return dict(cagr_0050=etf, main=main, item1=one, item1_paths=paths, item2=two, item3=three)


def main():
    cache, mode, target = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    t0 = time.time()
    sys.path.insert(0, str(AG / 'rep_s154'))
    import replib as L
    assert sha(L.__file__).startswith('53cedab6cceb')
    known = json.loads((AG / 'rep_s154c/out_strict.json').read_text())['inputs']
    L.OFF = cache
    for p, v in known.items():                                    # 輸入檔要和主要帳戶當時逐位相同
        q = cache / Path(p).name if '/eng/cache/' in p else Path(p)
        assert sha(q) == v['sha256'], f'輸入檔不同：{q}'
    P = L.derive(L.assemble('2005-01-03'), '2006-01-02')
    Z, _ = L.surge(P, 'B2', '2006-01', True)
    start = int(P.IDX.searchsorted(pd.Timestamp('2006-10-20')))
    tables = list_tables(L.RS)
    make = lambda late: monthly_lists(P, Z, late, tables)
    lists = make(0)

    def run(ls, cap, banned=()):
        a = Account(P, start, cap, banned).run(ls)
        return stats(P, start, P.T - 1, a.nav), a
    got, a = run(lists, 1_000_000)
    ref = pd.read_csv(AG / 'rep_s154c/nav_strict_2006_10_20.csv.gz')['strict_nav'].to_numpy()
    rt = pd.read_csv(AG / 'rep_s154c/trades_strict.csv.gz', dtype={'code': str})
    key = lambda c, e, x, w: (c, int(e), int(x), w)
    chk = dict(cagr=got['cagr'], maxdd=got['maxdd'], max_rel_nav_diff=float(np.max(np.abs(a.nav[start:] / ref - 1))), n_trades=len(a.trades),
               trades_same=sorted(key(t['code'], t['ent'], t['exit'], t['why']) for t in a.trades) == sorted(map(key, rt['code'], rt['ent_t'], rt['exit_t'], rt['why'])))
    chk['ok'] = bool(round(got['cagr'], 4) == .2382 and round(got['maxdd'], 4) == -.5169 and chk['max_rel_nav_diff'] < 1e-9 and chk['trades_same'])
    print('主要帳戶重現', chk, f'{time.time() - t0:.0f}s', flush=True)
    if not chk['ok']:
        sys.exit('停：主要帳戶對不上，沒有跑三項')
    if mode != 'all':
        return
    out = dict(program_sha256=sha(__file__), first=str(P.IDX[start].date()), last=str(P.IDX[-1].date()), reproduce=chk, **summary(P, lists, start, lists, make, run))
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
    print('已存', target.name, sha(target), f'{time.time() - t0:.0f}s')             # 不印三項數字


if __name__ == '__main__':
    main()
