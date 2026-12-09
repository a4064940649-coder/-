#!/usr/bin/env python3
"""C4-D 處置名單核對（D-077 ④；PREREG v1.2 15.1(0)）。

輸入兩份名單（A＝官方、B＝管道；順序不影響判定），在公告日區間內、上市與上櫃分開比對：
  通過＝每個市場 筆數相同，且（代號, 公告日, 起日, 迄日）逐筆一致（以多重集合比對；同鍵重複列也要次數相同）。
  任一市場不符即不通過。--markets 指定的市場兩邊都 0 筆時記「無資料」，不算通過（避免空檔誤判）。

可讀格式（CSV 或 .csv.gz，欄名自動辨識）：
  c4d_disp_fetch 快照或 first_seen.csv：market,code,announce_date,start_date,end_date
  上游 tw-stock-data disposal.csv：stock_id,market,announce_date,start_date,end_date
  其他：代號欄 code／stock_id／證券代號；市場欄 market／市場（twse、上市、TWSE → twse；tpex、上櫃、otc → tpex）。
  可給多個檔（例如同一份名單分多次快照）：--a f1 f2 …；同一側多檔先合併、再以整列去重（快照重複收到同一列不重複計）。

用法：python3 -I -B c4d_disp_verify.py --a 官方.csv --b 管道.csv --from 2026-12-01 --to 2026-12-31 [--markets twse,tpex] [--report out.txt]
結束碼：0 通過；1 不通過；2 輸入錯誤。
"""
from __future__ import annotations
import argparse, collections, csv, gzip, io, sys

MK = {'twse': 'twse', '上市': 'twse', 'sii': 'twse', 'tpex': 'tpex', '上櫃': 'tpex', 'otc': 'tpex'}
ALIASES = dict(code=['code', 'stock_id', '證券代號'], market=['market', '市場'], announce_date=['announce_date', '公告日', '公布日期'],
               start_date=['start_date', '起日'], end_date=['end_date', '迄日'])
KEY = ('code', 'announce_date', 'start_date', 'end_date')


class InputError(Exception):
    pass


def read_rows(path):
    with open(path, 'rb') as fh:
        raw = fh.read()
    if path.endswith('.gz'):
        raw = gzip.decompress(raw)
    rd = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    cols = {}
    for k, al in ALIASES.items():
        hit = [c for c in al if c in (rd.fieldnames or [])]
        if not hit:
            raise InputError(f'{path}：找不到 {k} 欄（可用 {al}）；檔頭 {rd.fieldnames}')
        cols[k] = hit[0]
    out = []
    for r in rd:
        m = MK.get(str(r[cols['market']]).strip().lower(), MK.get(str(r[cols['market']]).strip()))
        if m is None:
            raise InputError(f'{path}：無法辨識市場 {r[cols["market"]]!r}')
        rec = dict(market=m, **{k: str(r[cols[k]]).strip() for k in KEY})
        for k in ('announce_date', 'start_date', 'end_date'):
            if len(rec[k]) != 10:
                raise InputError(f'{path}：日期格式須為 YYYY-MM-DD：{rec}')
        out.append(rec)
    return out


def load_side(paths):
    rows, seen = [], set()
    for p in paths:
        for r in read_rows(p):
            t = tuple(sorted(r.items()))
            if len(paths) > 1 and t in seen:
                continue
            seen.add(t); rows.append(r)
    return rows


def compare(A, B, d0, d1, markets):
    res = {}
    for m in markets:
        ka = collections.Counter(tuple(r[k] for k in KEY) for r in A if r['market'] == m and d0 <= r['announce_date'] <= d1)
        kb = collections.Counter(tuple(r[k] for k in KEY) for r in B if r['market'] == m and d0 <= r['announce_date'] <= d1)
        na, nb = sum(ka.values()), sum(kb.values())
        only_a = sorted((ka - kb).elements()); only_b = sorted((kb - ka).elements())
        status = '無資料' if na == nb == 0 else ('通過' if (na == nb and not only_a and not only_b) else '不通過')
        res[m] = dict(n_a=na, n_b=nb, only_a=only_a, only_b=only_b, dup_a=sorted(k for k, v in ka.items() if v > 1),
                      dup_b=sorted(k for k, v in kb.items() if v > 1), status=status)
    return res


def report(res, d0, d1, a_paths, b_paths):
    L = [f'處置名單核對（D-077 ④）：公告日 {d0}～{d1}；A＝{", ".join(a_paths)}；B＝{", ".join(b_paths)}',
         '鍵＝(代號, 公告日, 起日, 迄日)；市場分開；通過＝筆數相同且逐筆一致']
    for m, r in res.items():
        L.append(f'[{m}] A {r["n_a"]} 筆／B {r["n_b"]} 筆 → {r["status"]}')
        for lab, xs in (('只在 A', r['only_a']), ('只在 B', r['only_b']), ('A 同鍵重複', r['dup_a']), ('B 同鍵重複', r['dup_b'])):
            if xs:
                L.append(f'  {lab} {len(xs)}：' + '；'.join(','.join(x) for x in xs[:50]) + (' …' if len(xs) > 50 else ''))
    ok = all(r['status'] == '通過' for r in res.values())
    L.append('總結：' + ('通過' if ok else '不通過'))
    return ok, '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', nargs='+', required=True); ap.add_argument('--b', nargs='+', required=True)
    ap.add_argument('--from', dest='d0', required=True); ap.add_argument('--to', dest='d1', required=True)
    ap.add_argument('--markets', default='twse,tpex'); ap.add_argument('--report')
    a = ap.parse_args(argv)
    try:
        A, B = load_side(a.a), load_side(a.b)
    except (InputError, OSError, UnicodeDecodeError) as e:
        print('輸入錯誤：', e); return 2
    res = compare(A, B, a.d0, a.d1, [m.strip() for m in a.markets.split(',') if m.strip()])
    ok, txt = report(res, a.d0, a.d1, a.a, a.b)
    print(txt)
    if a.report:
        open(a.report, 'w', encoding='utf-8').write(txt + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
