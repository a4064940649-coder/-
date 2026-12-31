#!/usr/bin/env python3
"""產生網站資料集 nav20：20 年回測（嚴格版，帳戶 2006-10-20 開張，到 2026-10-22）100 萬會變多少。
python3 -I -B make_nav20.py <輸出.json>
只讀三個已在庫的檔，不連網、不跑回測：每日淨值 agents/rep_s154c/nav_strict_2006_10_20.csv.gz（longrun「整體20年_嚴格版」的來源，稽核部 D-165 重算過）、
xq_scripts/site/data/longrun.json（核對用）、agents/s154_long_horizon/nav_ext_2006_2026.csv.gz（0050 含息另一份，核對用）。
每週取最後一個交易日，另加起點、終點與兩條線最大回撤的高點、低點、收復日，所以圖上的最深跌幅等於日資料的最大回撤。
年化、最大回撤、期末金額、21 個年度任何一個和 longrun 不同就停，不寫檔。"""
import csv, datetime as dt, gzip, hashlib, json, sys
from pathlib import Path
S = Path(__file__).resolve().parents[3]; SITE = S.parents[1] / 'xq_scripts/site/data'
SRC = S / 'agents/rep_s154c/nav_strict_2006_10_20.csv.gz'; SHA = 'f072decfbf823e1b2ad8c679ffd2be774611dde84be07e8900938f52388829df'
EXT = S / 'agents/s154_long_horizon/nav_ext_2006_2026.csv.gz'
K = ('現行策略', '0050')


def stats(d, v):
    pk = mdd = 0; hi = p = t = None
    for a, x in zip(d, v):
        if x > pk: pk, hi = x, a
        if x / pk - 1 < mdd: mdd, p, t = x / pk - 1, hi, a
    top = v[d.index(p)]; rec = next((a for a, x in zip(d, v) if a > t and x >= top), None)
    days = (dt.date.fromisoformat(d[-1]) - dt.date.fromisoformat(d[0])).days
    y = {}; prev = v[0]
    for i, a in enumerate(d):
        if i + 1 == len(d) or d[i + 1][:4] != a[:4]: y[a[:4]] = (v[i] / prev - 1) * 100; prev = v[i]
    return {'年化': ((v[-1] / v[0]) ** (365.25 / days) - 1) * 100, '回撤': mdd * 100, '期末萬': v[-1] / 1e4, '高低收復': (p, t, rec), '逐年': y}


def check(st, lr):
    """和 longrun 逐項比，回傳不同的項目。"""
    L = {r['項目']: r for r in lr}; m = L['整體20年_嚴格版']; bad = []
    def eq(n, a, b):
        if round(a, 2) != b: bad.append(f'{n}：算出 {a:.4f}，longrun {b}')
    for k, dd in (('現行策略', '策略最大回撤'), ('0050', '0050最大回撤')):
        eq(k + ' 年化', st[k]['年化'], m[k]); eq(k + ' 最大回撤', st[k]['回撤'], m[dd])
        for y, x in st[k]['逐年'].items(): eq(f'{k} {y}', x, L[y][k])
        if sum(r['區塊'] == '逐年' for r in lr) != len(st[k]['逐年']): bad.append(k + ' 年數不同')
    for k, w in (('現行策略', '100 萬期末 {:,.0f} 萬'), ('0050', '只買 0050 期末 {:,.0f} 萬')):
        if w.format(st[k]['期末萬']) not in m['說明']: bad.append(f"{k} 期末 {st[k]['期末萬']:,.0f} 萬，longrun 說明沒有這個數字")
    return bad


def pick(d, st):
    keep = {d[0], d[-1]} | {x for k in K for x in st[k]['高低收復'] if x}
    wk = lambda a: dt.date.fromisoformat(a).isocalendar()[:2]
    return [a for i, a in enumerate(d) if a in keep or i + 1 == len(d) or wk(a) != wk(d[i + 1])]


def main(out):
    b = SRC.read_bytes()
    if hashlib.sha256(b).hexdigest() != SHA: sys.exit('停：每日淨值檔雜湊不符')
    r = list(csv.DictReader(gzip.decompress(b).decode().splitlines())); d = [x['date'] for x in r]
    v = {'現行策略': [float(x['strict_nav']) for x in r], '0050': [float(x['e50_per_1m']) for x in r]}
    if d != sorted(set(d)): sys.exit('停：日期不是遞增或有重複')
    lr = json.load(open(SITE / 'longrun.json', encoding='utf-8'))['rows']; st = {k: stats(d, v[k]) for k in K}; bad = check(st, lr)
    e = {x['date']: float(x['0050']) for x in csv.DictReader(gzip.open(EXT, 'rt'))}
    gap = max(abs(e[a] / e[d[0]] * 1e6 / y - 1) for a, y in zip(d, v['0050']))
    if gap > 1e-6: bad.append(f'0050 和 nav_ext 最大差 {gap:.2e}')
    if bad: sys.exit('停：對不上\n' + '\n'.join(bad))
    keep = set(pick(d, st)); rows = [{'日期': a, **{k: round(v[k][i]) for k in K}} for i, a in enumerate(d) if a in keep]
    for k in K:                                                       # 畫出來的點，最深跌幅也要一樣
        z = stats([x['日期'] for x in rows], [x[k] for x in rows])
        if abs(z['回撤'] - st[k]['回撤']) > .001: sys.exit(f'停：{k} 週資料最大回撤 {z["回撤"]:.3f} 不等於日資料')
    f = lambda k: '年化 {年化:.2f}%、最大回撤 {回撤:.2f}%（{高低收復[0]} 高點，{高低收復[1]} 低點，{高低收復[2]} 收復）、期末 {期末萬:,.0f} 萬'.format(**st[k])
    meta = [('產生程式', 'research/tw_stock_selection/agents/data_ops/nav20/make_nav20.py'), ('資料最後一天', d[-1]), ('起點', d[0] + ' 開張，兩條線都換算成 100 萬'),
            ('來源', f'agents/rep_s154c/nav_strict_2006_10_20.csv.gz（sha256 {SHA}），和 longrun「整體20年_嚴格版」同一個帳戶'),
            ('取樣', f'每週最後一個交易日，另加最大回撤的高點、低點、收復日；{len(d):,} 個交易日取 {len(rows):,} 列'), ('現行策略', f('現行策略')), ('0050', f('0050')),
            ('核對', '年化、最大回撤、期末金額、21 個年度都和 longrun 相同'), ('XQ版', '只有 2015-07 以後才有，這裡沒有')]
    Path(out).write_text(json.dumps({'rows': rows, 'meta': [{'label': a, 'value': c} for a, c in meta]}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(len(rows), '列', rows[0], rows[-1]); print('0050 和 nav_ext 最大相對差 %.1e' % gap); [print(k, f(k)) for k in K]


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
