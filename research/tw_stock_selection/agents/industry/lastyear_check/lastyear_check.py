#!/usr/bin/env python3
"""去年同月營收口徑檢查（D-519 ③）。只查、只印，不寫任何檔、不連網、不改名單與資料。
用法：python3 -I -B lastyear_check.py --list <名單.json> --tsd <官方日K倉庫> [--limit 5]
比兩個數字：
  官方值＝名單當時用的那一份營收彙總表裡的「去年當月營收」（用名單檔記下的 blob，不是最新檔）
  庫內值＝名單程式算分數時用的去年同月營收（tw_revenue.csv；名單檔記的路徑，讀不到就用倉庫封存）
差距％＝官方值 ÷ 庫內值 − 1；絕對值超過 --limit（預設 5）就列出。
結束碼：0＝前 20 名、買進與續抱都沒有；10＝有，要告訴總監；2＝查不成（不可當成沒有）。
"""
import argparse, csv, gzip, hashlib, io, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.join(HERE, '..', '..', '..', 'raw', 'revenue_strategy', 'tw_revenue_ae3126d.csv.gz')
REV_ARCH = os.path.join(HERE, '..', '..', '..', 'raw', 'tsd_extra', 'revenue_raw', 'rev', 'mops', 'revenue_hist')


def stop(msg):
    print('查不成：' + msg + '。這不等於沒有問題，請告訴總監。'); sys.exit(2)


def num(s):
    try:
        v = float(str(s).replace(',', '').strip())
    except ValueError:
        return None
    return v if v > 0 else None


def pct(a, b):
    return None if a is None or b is None else (a / b - 1) * 100


def fmt(v, sign=True):
    return '無資料' if v is None else (f'{v:+.1f}%' if sign else f'{v / 1e5:,.2f}')


def official(tsd, sup, rm):
    """回傳 {代號: (名稱, 產業, 當月, 去年當月)}。"""
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_OPTIONAL_LOCKS='0')
    p = subprocess.run(['git', '-C', tsd, 'cat-file', 'blob', sup['blob']], capture_output=True, env=env)
    b = p.stdout; fp = os.path.join(REV_ARCH, f'{rm}_twse.csv.{sup["blob"][:12]}.gz')
    if p.returncode and os.path.exists(fp):          # 舊月份：倉庫是部分複本，改讀本倉庫封存的同一份
        b = gzip.open(fp).read()
    elif p.returncode:
        stop('官方日 K 倉庫裡讀不到名單用的那份營收彙總表 ' + sup['blob'][:12])
    if hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() != sup['blob']:
        stop('營收彙總表的雜湊和名單記的不同')
    rows = list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
    need = {'stock_id', 'name', '當月營收', '去年當月營收'}
    if not rows or not need <= set(rows[0]):
        stop('營收彙總表的欄位和預期不同')
    return {r['stock_id']: (r['name'], r.get('產業別', ''), num(r['當月營收']), num(r['去年當月營收'])) for r in rows}


def library(path, month):
    """庫內去年同月；同一代號兩個市場都有時取上市（和名單程式相同）。"""
    if not os.path.exists(path):
        path = ARCH
    op = gzip.open if path.endswith('.gz') else open
    out = {}
    with op(path, 'rt', encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            if r['month'][:7] == month and (r['code'] not in out or r['market'] == 'sii'):
                out[r['code']] = num(r['revenue_k_twd'])
    if len(out) < 500:
        stop(f'庫內 {month} 的營收只有 {len(out)} 家')
    return out, path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', required=True); ap.add_argument('--tsd', required=True)
    ap.add_argument('--limit', type=float, default=5.0)
    a = ap.parse_args()
    try:
        d = json.load(open(a.list, encoding='utf-8'))
        rm = d['rev_month']; top = d['top20']; rev = d['meta']['rev']; sup = rev['supplement'][rm]
        buys = {x['code'] for x in d.get('f1', [])} | {x['code'] for x in d.get('plan', {}).get('buys', [])}
        keeps = {x['code'] for x in d.get('plan', {}).get('keeps', [])}
    except (OSError, KeyError, ValueError, TypeError) as e:
        stop(f'名單檔讀不到需要的欄位（{e!r}）')
    ly = f'{int(rm[:4]) - 1}{rm[4:]}'
    off = official(a.tsd, sup, rm); lib, src = library(rev['rev_csv'], ly)
    if len(off) < 900:
        stop(f'營收彙總表只有 {len(off)} 家')
    rank = {x['code']: x['rank_ma'] for x in top}
    watch = list(rank) + sorted((buys | keeps) - set(rank))
    tag = lambda c: '買進名單' if c in buys else '續抱中' if c in keeps else '沒有入選'

    def line(c):
        n, ind, cur, o = off.get(c, ('', '', None, None)); l = lib.get(c); g = pct(o, l)
        return n, ind, cur, o, l, g
    print(f'去年同月營收檢查：訊號月 {d["signal_month"]}、營收月 {rm}、去年同月 {ly}；門檻 {a.limit:g}%')
    print(f'官方：{sup["source"]}（{len(off)} 家）；庫內：{os.path.basename(src)}（{len(lib)} 家）')
    hit = []; nodata = []
    for c in watch:
        g = line(c)[5]
        if g is None: nodata.append(c)
        elif abs(g) > a.limit: hit.append(c)
    print(f'\n一、前 20 名、買進與續抱（共查 {len(watch)} 檔，買進 {len(buys)} 檔、續抱 {len(keeps)} 檔）：超過門檻 {len(hit)} 檔')
    for c in sorted(hit, key=lambda c: (c not in buys, c not in keeps, rank.get(c) or 99)):
        n, ind, cur, o, l, g = line(c)
        print(f'  第 {rank.get(c, "—")} 名 {c} {n}（{tag(c)}）：去年同月 官方 {fmt(o, 0)} 億、庫內 {fmt(l, 0)} 億，差 {fmt(g)}；'
              f'今年 {fmt(cur, 0)} 億；年增 官方 {fmt(pct(cur, o))}、程式 {fmt(pct(cur, l))}')
    for c in nodata:
        print(f'  {c}（{tag(c)}）：官方或庫內沒有去年同月的數字，比不出來，要人工看')
    print('\n二、固定要看的兩檔（不論有沒有上榜）')
    for c in ('5203', '2608'):
        n, ind, cur, o, l, g = line(c)
        w = f'第 {rank[c]} 名' if c in rank else '不在前 20 名'
        print(f'  {c} {n}：{w}；差 {fmt(g)}；年增 官方 {fmt(pct(cur, o))}、程式 {fmt(pct(cur, l))}')
    al = sorted((c for c in off if (line(c)[5] is not None and abs(line(c)[5]) > a.limit)), key=lambda c: -abs(line(c)[5]))
    fin = [c for c in al if '金融' in off[c][1]]
    print(f'\n三、全部上市公司超過門檻 {len(al)} 家（金融保險 {len(fin)} 家）')
    print('  ' + '、'.join(f'{c} {off[c][0]} {fmt(line(c)[5])}' for c in al))
    print(f'  官方或庫內缺去年同月、比不出來的 {sum(line(c)[5] is None for c in off)} 家')
    sys.exit(10 if hit or nodata else 0)


if __name__ == '__main__':
    main()
