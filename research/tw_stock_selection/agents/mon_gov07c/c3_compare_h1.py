#!/usr/bin/env python3
"""MON　歷史重播驗收 C3 比對程式（MON_PRE_REVIEW 第八節；D-211 ⑥）。數據稽核部撰寫；不 import 引擎、不執行引擎、不算任何績效。
比對「進入點的一次輸出」與「既有正式結果」四項，每項只輸出：相同／不同、筆數、最大絕對差、第一個不同處的日期（或月份、列號）與欄。
**不輸出任何淨值、報酬、損益的數值本身**（最大絕對差是兩邊相減的差，不是績效）。
  (i)  淨值：進入點 nav.csv 以 pandas round(2)（與 run_official.py L154 同一個運算）後，對正式淨值檔的 E0|W10_70 欄：日期集合相同、逐日差為 0。
  (ii) 交易明細：進入點 trades.csv 對正式 trades_E0.csv：欄名相同、列數相同、逐列逐欄文字相同（另報數值欄的最大絕對差）。
  (iii) 各月買進名單與訊號日：進入點 signals.json 的 info 對正式結果檔 strats['E0|W10_70'] 的 targets、sig_dates（月份集合、名單順序、日期）。
  (iv) 期末：最後一日淨值的全精度值、未平倉名單（why＝open_end 的代號）對正式結果檔 std.final_nav、std.open_end。
--upto D（演練 T11 用）：只比日期 ≤ D 的部分——(i) 只讀到 D 為止的列（之後的列不解析、不輸出）；(ii) 只比出場日 ≤ D 且不是 open_end 的列；
  (iii) 只比訊號日 ≤ D 的月份；(iv) 不比。
結束碼：0＝四項（或 --upto 時前三項）全部相同；1＝有任何一項不同；2＝檔案或格式錯。
用法：python3 -I -B c3_compare_h1.py --out <進入點輸出目錄> --official-nav <navs_official.csv.gz> --official-trades <trades_E0.csv>
                                      --official-res <res_official.json> [--upto YYYY-MM-DD] [--report <json>]"""
import sys, io, csv, gzip, json, argparse, hashlib
from pathlib import Path
import pandas as pd

COL = 'E0|W10_70'
NUMERIC = ('sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'shares', 'ret', 'pnl', 'hold_days', 'score')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_text(p):
    b = Path(p).read_bytes()
    return (gzip.decompress(b) if str(p).endswith('.gz') else b).decode('utf-8')


def rows(p):
    r = list(csv.reader(io.StringIO(read_text(p))))
    return r[0], [x for x in r[1:] if x]


def cmp_nav(out, official, upto):
    h1, r1 = rows(Path(out) / 'nav.csv'); h2, r2 = rows(official)
    if h1 != ['date', 'nav'] or h2[0] != 'date' or COL not in h2:
        raise ValueError('淨值檔欄名不符')
    j = h2.index(COL)
    if upto:
        r1 = [x for x in r1 if x[0] <= upto]; r2 = [x for x in r2 if x[0] <= upto]
    a = pd.Series([float(x[1]) for x in r1], index=[x[0] for x in r1]).round(2)      # 與 run_official.py L154 的 .round(2) 相同
    b = pd.Series([float(x[j]) if x[j] != '' else float('nan') for x in r2], index=[x[0] for x in r2]).dropna()
    res = dict(n_entry=len(a), n_official=len(b), dates_same=list(a.index) == list(b.index))
    common = [d for d in a.index if d in set(b.index)]
    d = (a.loc[common] - b.loc[common]).abs()
    bad = d[d > 0]
    res.update(n_compared=len(common), n_diff=int(len(bad)), max_abs_diff=float(d.max()) if len(d) else 0.0,
               first_diff=(dict(date=bad.index[0], column=COL) if len(bad) else None),
               first_date_only_in_one=(sorted(set(a.index) ^ set(b.index))[0] if not res['dates_same'] and set(a.index) ^ set(b.index) else None))
    res['same'] = bool(res['dates_same'] and res['n_diff'] == 0 and len(common) > 0)
    return res


def cmp_trades(out, official, upto):
    h1, r1 = rows(Path(out) / 'trades.csv'); h2, r2 = rows(official)
    res = dict(columns_same=h1 == h2)
    if not res['columns_same']:
        res.update(same=False, first_diff=dict(row=0, column='(欄名列)')); return res
    if upto:
        iw, ie = h1.index('why'), h1.index('exit_date')
        keep = lambda r: r[iw] != 'open_end' and r[ie][:10] <= upto
        r1 = [x for x in r1 if keep(x)]; r2 = [x for x in r2 if keep(x)]
    res.update(n_entry=len(r1), n_official=len(r2))
    first = None; ntext = 0; mx = 0.0; nnum = 0
    ix = h1.index('exit_date')
    for k in range(min(len(r1), len(r2))):
        for c, x, y in zip(h1, r1[k], r2[k]):
            if x != y:
                ntext += 1
                numdiff = None
                if c in NUMERIC:
                    try:
                        numdiff = abs(float(x) - float(y))
                    except ValueError:
                        numdiff = float('inf')
                    if numdiff > 0:
                        nnum += 1; mx = max(mx, numdiff)
                if first is None:
                    first = dict(row=k + 1, column=c, exit_date=r1[k][ix][:10], numeric_equal=(numdiff == 0 if numdiff is not None else False))
    res.update(n_cells_text_diff=ntext, n_cells_numeric_diff=nnum, max_abs_diff_numeric=mx, first_diff=first)
    res['same'] = bool(len(r1) == len(r2) and ntext == 0 and len(r1) > 0)
    return res


def cmp_signals(out, res_official, upto):
    info = json.loads(read_text(Path(out) / 'signals.json'))['info']
    e = json.loads(read_text(res_official))['strats'][COL]
    if upto:
        info = [x for x in info if x['sig_date'] <= upto]
    mine_t = {x['month']: [str(c) for c in x['targets']] for x in info}; mine_d = {x['month']: x['sig_date'] for x in info}
    off_t = {m: [str(c) for c in v] for m, v in e['targets'].items()}; off_d = {m: str(v)[:10] for m, v in e['sig_dates'].items()}
    if upto:
        off_t = {m: v for m, v in off_t.items() if off_d.get(m, '9999') <= upto}; off_d = {m: v for m, v in off_d.items() if v <= upto}
    months = sorted(set(mine_t) | set(off_t))
    bad_t = [m for m in months if mine_t.get(m) != off_t.get(m)]; bad_d = [m for m in months if mine_d.get(m) != off_d.get(m)]
    return dict(n_months_entry=len(mine_t), n_months_official=len(off_t), months_same=sorted(mine_t) == sorted(off_t),
                n_months_targets_diff=len(bad_t), n_months_sigdate_diff=len(bad_d),
                first_diff=(dict(month=min(bad_t + bad_d), column='targets' if min(bad_t + bad_d) in bad_t else 'sig_dates') if bad_t or bad_d else None),
                same=bool(not bad_t and not bad_d and len(months) > 0))


def cmp_final(out, res_official):
    h, r = rows(Path(out) / 'nav.csv'); e = json.loads(read_text(res_official))['strats'][COL]['std']
    ht, rt = rows(Path(out) / 'trades.csv')
    oe = sorted(x[ht.index('code')] for x in rt if x[ht.index('why')] == 'open_end')
    d = abs(float(r[-1][1]) - float(e['final_nav']))
    return dict(final_nav_same=bool(d == 0), final_nav_abs_diff=d, last_date=r[-1][0], open_end_same=oe == sorted(str(c) for c in e['open_end']),
                n_open_end_entry=len(oe), n_open_end_official=len(e['open_end']), same=bool(d == 0 and oe == sorted(str(c) for c in e['open_end'])),
                first_diff=(None if d == 0 and oe == sorted(str(c) for c in e['open_end']) else dict(date=r[-1][0], column='final_nav' if d != 0 else 'open_end')))


def main():
    ap = argparse.ArgumentParser()
    for k in ('--out', '--official-nav', '--official-trades', '--official-res'):
        ap.add_argument(k, required=True)
    ap.add_argument('--upto'); ap.add_argument('--report')
    a = ap.parse_args()
    try:
        rep = dict(format='MON-C3-1', upto=a.upto, inputs={k: sha(p) for k, p in (('entry_nav', Path(a.out) / 'nav.csv'), ('entry_trades', Path(a.out) / 'trades.csv'),
                   ('entry_signals', Path(a.out) / 'signals.json'), ('official_nav', a.official_nav), ('official_trades', a.official_trades), ('official_res', a.official_res))},
                   items=dict(i_nav=cmp_nav(a.out, a.official_nav, a.upto), ii_trades=cmp_trades(a.out, a.official_trades, a.upto),
                              iii_signals=cmp_signals(a.out, a.official_res, a.upto)))
        if not a.upto:
            rep['items']['iv_final'] = cmp_final(a.out, a.official_res)
    except Exception as e:
        print('error 2', type(e).__name__, str(e)[:200]); sys.exit(2)
    rep['all_same'] = all(v['same'] for v in rep['items'].values())
    for k, v in rep['items'].items():
        print(k, '相同' if v['same'] else '不同', json.dumps({x: y for x, y in v.items() if x != 'same'}, ensure_ascii=False, sort_keys=True))
    print('C3', '全部相同' if rep['all_same'] else '有不同')
    if a.report:
        Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    sys.exit(0 if rep['all_same'] else 1)


if __name__ == '__main__':
    main()
