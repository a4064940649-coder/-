#!/usr/bin/env python3
"""GOV07c 確認題　起始日覆寫的獨立對照程式（極簡；不 import 引擎鏈任何模組、不 import numpy／pandas）。
目的（設計書 1.7 V4(ii)）：在合成資料的簡單情境上，照規則文字檔（GOV07c_RULES_TEXT_DRAFT）第七～十三節，從「起始日收盤全現金」起算帳戶，
與進入點（forward_entry.py）在同一包資料、同一起始日的輸出逐日比對，用來驗證「覆寫 stlib.START 之後引擎的帳戶行為」就是規則所寫的行為。
輸入：--pack 合成資料包（直接讀原始日 K、TWT49U、0050 含息序列，不經組裝工具）；--signals 進入點輸出的 signals.json
     （只取每個訊號月的訊號日、買進名單 targets〔已依分數由大到小〕、續抱名單 keep；訊號本身不依賴起始日，另由測試驗證）。
只支援簡單情境；遇到下列任何一種就停（NotImplementedError），不猜：持股或候選當日無成交或不在日 K、開盤觸及漲跌停、成交值 5% 上限會綁住、
底倉拉回需要減碼持股、除權息參考價落在 ±10.1% 外、0050 當日無成交或含息序列缺值。
用法：python3 -I -B indep_account.py --pack <包> --signals <signals.json> --start YYYY-MM-DD --end YYYY-MM-DD --out <nav.csv>
限制（如實說明）：寫這支程式的人讀過引擎原始碼，所以是「不共用程式碼的獨立實作」，不是「不知道引擎怎麼寫的獨立實作」。
12.3(a) 賣 0050 補負現金的金額，規則文字檔沒有寫出算式；本程式用「(缺口＋一筆最低手續費) ÷ ((1−滑價率)×(1−手續費率−0.1%))」，這是引擎的算法（已列入 PROGRESS 的文字檔缺漏）。"""
import sys, csv, json, math, argparse
from pathlib import Path

FEE, MINFEE, TAX, TAX_ETF, XSLIP = 0.001425 * 0.28, 20.0, 0.003, 0.001, 0.003
CAPITAL, SAT_W, BAND, SLOTS, CAP_PCT, SWEEP_MIN, MIN_FRAC = 1e6, 0.7, 0.10, 10, 0.05, 20000.0, 0.5


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def stock_fee(shares, px):                                   # 13.2：整張與零股各自計最低手續費
    lot = (shares // 1000) * 1000; odd = shares - lot
    return (max(MINFEE, lot * px * FEE) if lot else 0.0) + (max(MINFEE, odd * px * FEE) if odd else 0.0)


def num(x):
    return float(x) if x not in ('', None) else float('nan')


def load(pack, end):
    pack = Path(pack)
    files = sorted(pack.glob('_init/daily/*.csv')) + sorted(pack.glob('days/*/daily_*.csv'))
    days, K = [], {}
    for f in files:
        d = f.name[-14:-4]
        if d > end:
            continue
        days.append(d); K[d] = {}
        with open(f, encoding='utf-8', newline='') as fh:
            for r in csv.DictReader(fh):
                K[d][r['stock_id']] = (num(r['open']), num(r['close']), num(r['change']), num(r['amount']), r['market'])
    ev = {}
    for f in [pack / '_init' / 'twt49u.csv'] + sorted(pack.glob('days/*/twt49u_*.csv')):
        with open(f, encoding='utf-8', newline='') as fh:
            for r in csv.DictReader(fh):
                ev[(r['date'], r['code'])] = float(r['ref_price'])
    E = {}
    for f in [pack / '_init' / 'etf_0050_tr.csv'] + sorted(pack.glob('days/*/e50_row_*.csv')):
        with open(f, encoding='utf-8', newline='') as fh:
            for r in csv.DictReader(fh):
                E[r['date']] = float(r['adj'])
    return sorted(days), K, ev, E


def simulate(pack, signals, start, end):
    days, K, ev, E = load(pack, end)
    if start not in days or days[-1] != end:
        raise NotImplementedError('起始日或止日不是資料內的交易日')
    sig = {x['sig_date']: x for x in signals['info']}

    def bar(d, c):                                           # 回傳（開盤, 收盤, 參考價, 成交值）；參考價＝收盤 − 漲跌價差（除權息日用 TWT49U 參考價）
        if c not in K[d]:
            raise NotImplementedError(f'{c} 在 {d} 不在日 K')
        o, cl, chg, amt, mk = K[d][c]
        if not (o > 0 and cl > 0):
            raise NotImplementedError(f'{c} 在 {d} 無成交')
        if (d, c) in ev and mk == 'twse' and chg == 0:
            if not 0.899 <= cl / ev[(d, c)] <= 1.101:
                raise NotImplementedError('除權息參考價落在 ±10.1% 外')
            chg = cl - ev[(d, c)]
        ref = cl - chg
        t1 = tick(ref * 1.10); up = math.floor(ref * 1.10 / t1 + 1e-9) * t1
        t2 = tick(ref * 0.90); dn = math.ceil(ref * 0.90 / t2 - 1e-9) * t2
        if o >= up - 1e-9 or o <= dn + 1e-9:
            raise NotImplementedError(f'{c} 在 {d} 開盤觸及漲跌停')
        return o, cl, ref, amt

    cash, v50, B, pos = CAPITAL, 0.0, (1 - SAT_W) * CAPITAL, {}      # 7.1、7.2：起始日收盤全現金
    nav, trades = [(start, CAPITAL)], []
    i0 = days.index(start)
    for i in range(i0 + 1, len(days)):
        d, dp = days[i], days[i - 1]
        if d not in E or dp not in E or '0050' not in K[d] or not K[d]['0050'][0] > 0:
            raise NotImplementedError(f'0050 在 {d} 無成交或含息序列缺值')
        po, pc = K[d]['0050'][0], K[d]['0050'][1]
        EO = E[d] * (po / pc)                                # 12.1：0050 還原開盤
        v50 *= EO / E[dp]; B *= EO / E[dp]                   # 八(1)
        bars = {c: bar(d, c) for c in pos}
        sold = set()
        for c in list(pos):                                  # 八(2)、第九節：已標記者開盤賣出
            p = pos[c]
            if not p['flag']:
                continue
            o, cl, ref, amt = bars[c]
            vopen = p['v'] * o / ref
            if vopen > CAP_PCT * amt:
                raise NotImplementedError('賣出碰到成交值 5% 上限')
            gross = vopen * (1 - (0.5 * tick(o) / o + XSLIP))
            f = stock_fee(p['sh'], gross / p['sh'])
            cash += gross - f - gross * TAX; sold.add(c)
            trades.append((c, p['ent'], d, p['sh'], p['cost'], gross - f - gross * TAX)); del pos[c]
        x = sig.get(dp)                                      # 前一交易日是訊號日 → 今天是成交日
        eq = cash + v50 + sum(p['v'] * bars[c][0] / bars[c][2] for c, p in pos.items())      # 7.5：開盤估值的總權益
        if x is not None:                                    # 八(3)、第十節：底倉拉回
            dev = (eq - B) / eq - SAT_W
            if dev < -(BAND + 1e-12):
                B = (1 - SAT_W) * eq
            elif dev > BAND + 1e-12:
                if (1 - SAT_W) * eq - (cash + v50) > 1e-6:
                    raise NotImplementedError('底倉拉回需要減碼持股')
                B = min((1 - SAT_W) * eq, cash + v50)
            sl50 = 0.5 * (0.01 if po < 50 else 0.05) / po
            liq = max(v50 * (1 - sl50) * (1 - FEE - TAX_ETF) - (MINFEE if v50 > 0 else 0.0), 0.0)     # 11.5：0050 可變現金額
            u = max(eq - B, 0.0) / SLOTS                     # 7.5
            own = cash                                       # 尚未動用的現金（用完才動用 0050）
            for c in x['targets']:                           # 第十一節：依分數由大到小
                if c in pos or c in sold:
                    continue
                if len(pos) >= SLOTS:
                    break
                o, cl, ref, amt = bar(d, c)
                px = o * (1 + 0.5 * tick(o) / o + XSLIP)
                avail = max(own, 0.0) + liq
                sh = int(min(u, avail) / (px * (1 + FEE)))
                if sh <= 0:
                    continue
                if sh > int(CAP_PCT * amt / o):
                    raise NotImplementedError('買進碰到成交值 5% 上限')
                while sh > 0 and sh * px + stock_fee(sh, px) > avail + 1e-6:
                    sh -= 1
                if sh <= 0 or sh * o < MIN_FRAC * u:
                    continue
                cost = sh * px + stock_fee(sh, px)
                if own < cost:
                    liq -= cost - max(own, 0.0)
                cash -= cost; own -= cost
                pos[c] = dict(v=sh * o, sh=sh, ent=d, cost=cost, flag=False, new=True)
        sl50 = 0.5 * (0.01 if po < 50 else 0.05) / po        # 12.3、13.5
        if cash < -1e-6 and v50 > 0:
            xs = min(v50, (-cash + MINFEE) / ((1 - sl50) * (1 - FEE - TAX_ETF)))
            g = xs * (1 - sl50)
            v50 -= xs; cash += g - max(MINFEE, g * FEE) - g * TAX_ETF
        elif cash >= SWEEP_MIN:
            v50 += (cash - max(MINFEE, cash * FEE)) / (1 + sl50); cash = 0.0
        v50 *= E[d] / EO; B *= E[d] / EO                     # 八(6)
        tot = 0.0
        for c, p in pos.items():
            o, cl, ref, amt = bars[c] if c in bars else bar(d, c)
            p['v'] = p['v'] * (cl / o) if p['new'] else p['v'] * (1 + (cl / ref - 1))
            p['new'] = False; tot += p['v']
        if d in sig:                                         # 八(7)：訊號日收盤後標記不在續抱名單者
            keep = set(sig[d]['keep'])
            for c, p in pos.items():
                if c not in keep:
                    p['flag'] = True
        if B > cash + v50:                                   # 7.3
            B = max(cash + v50, 0.0)
        nav.append((d, cash + v50 + tot))
    return nav, trades


def main():
    ap = argparse.ArgumentParser()
    for k in ('--pack', '--signals', '--start', '--end', '--out'):
        ap.add_argument(k, required=True)
    a = ap.parse_args()
    nav, trades = simulate(a.pack, json.loads(Path(a.signals).read_text(encoding='utf-8')), a.start, a.end)
    Path(a.out).write_text('date,nav\n' + ''.join(f'{d},{v!r}\n' for d, v in nav), encoding='utf-8')
    Path(a.out).with_suffix('.trades.csv').write_text('code,ent_date,exit_date,shares,cost,proceeds\n' + ''.join(
        f'{c},{e},{x},{s},{co!r},{pr!r}\n' for c, e, x, s, co, pr in trades), encoding='utf-8')
    print('indep written', len(nav), 'days', len(trades), 'closed trades')


if __name__ == '__main__':
    main()
