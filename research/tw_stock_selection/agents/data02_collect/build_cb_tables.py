#!/usr/bin/env python3
# DATA-02 資料席：櫃買可轉債每日行情原檔 → 乾淨年表 raw/ext_cb/cb_daily/cb_daily_<年>.csv.gz
#   原檔：raw/ext_cb/daily_orig/<年>/RSta0113.<YYYYMMDD>-C.csv.gz（cp950；TITLE/DATADATE/ALIGN/HEADER/BODY 列）
#   每個代號一天可能有「等價」「議價」（早年另有「鉅額」）多列；全部保留，trade_type 欄區分。全空的議價列（沒有成交、也沒有參考價）丟掉。
#   欄位：date, cb_id, name, trade_type, close, change, open, high, low, trades, units, amount_twd, avg_price, next_ref, next_limit_up, next_limit_down, file_date_roc
#   avail_date：當日收盤後公布 ⇒ 次一交易日開盤可用；next_* 三欄本來就是給次一交易日用的。
# 另：把 raw/ext_daily_snapshot/tpex_bond_ISSBD5/ 最新一份（轉換債發行條件）複製一份到 raw/ext_cb/issue_terms/。
# 用法：python3 -I -B build_cb_tables.py
import os, sys, csv, io, gzip, glob, json, re, shutil, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
CB = os.path.join(ROOT, 'raw', 'ext_cb')
SNAP = os.path.join(ROOT, 'raw', 'ext_daily_snapshot', 'tpex_bond_ISSBD5')
TD = [l.strip() for l in open(os.path.join(HERE, 'trading_days_twse_2004_2026.txt')) if l.strip()]
COLS = ['date', 'cb_id', 'name', 'trade_type', 'close', 'change', 'open', 'high', 'low', 'trades', 'units', 'amount_twd', 'avg_price', 'next_ref', 'next_limit_up', 'next_limit_down', 'avail_date', 'file_date_roc']


def nxt(d):
    i = next((k for k, x in enumerate(TD) if x > d), None)
    if i is not None: return TD[i]
    x = datetime.date.fromisoformat(d) + datetime.timedelta(days=1)
    while x.weekday() >= 5: x += datetime.timedelta(days=1)
    return x.isoformat()


def num(s):
    s = s.strip().replace(',', '')
    return s


def main():
    stats = {}
    hdr_seen = collections.Counter()
    for yd in sorted(glob.glob(os.path.join(CB, 'daily_orig', '*'))):
        y = os.path.basename(yd)
        rows = []; nf = 0; bad = []
        for p in sorted(glob.glob(os.path.join(yd, '*.csv.gz'))):
            d8 = re.search(r'(\d{8})', os.path.basename(p)).group(1)
            d = '%s-%s-%s' % (d8[:4], d8[4:6], d8[6:])
            txt = gzip.open(p).read().decode('cp950', 'replace')
            lines = list(csv.reader(io.StringIO(txt)))
            nf += 1
            roc = next((l[1] for l in lines if l and l[0] == 'DATADATE'), '')
            hdr = next((tuple(l[1:]) for l in lines if l and l[0] == 'HEADER'), ())
            hdr_seen[hdr] += 1
            m = re.search(r'(\d+)年(\d+)月(\d+)日', roc)
            if not m or '%04d-%02d-%02d' % (int(m[1]) + 1911, int(m[2]), int(m[3])) != d: bad.append(d)
            ad = nxt(d)
            cur_id = cur_name = ''
            for l in lines:
                if not l or l[0] != 'BODY': continue
                v = [x.strip() for x in l[1:]] + [''] * 15
                if v[0]: cur_id, cur_name = v[0], v[1]
                if v[0] == '合計': v[2] = '合計'  # 當日全市場合計列（筆數、單位、金額）
                if not any(v[3:15]): continue
                rows.append([d, cur_id, cur_name, v[2]] + [num(x) for x in v[3:15]] + [ad, roc.replace('日期:', '').strip()])
        p = os.path.join(CB, 'cb_daily', 'cb_daily_%s.csv.gz' % y)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with gzip.open(p + '.part', 'wt', encoding='utf-8', newline='', compresslevel=9) as g:
            w = csv.writer(g); w.writerow(COLS); w.writerows(rows)
        os.replace(p + '.part', p)
        traded = sum(1 for r in rows if r[4])
        stats[y] = dict(files=nf, rows=len(rows), traded_rows=traded, ids=len({r[1] for r in rows}), first=rows[0][0] if rows else '', last=rows[-1][0] if rows else '',
                        types=dict(collections.Counter(r[3] for r in rows)), datadate_mismatch=bad)
        print(y, stats[y], flush=True)
    # 抓取紀錄統計
    log = [json.loads(l) for l in open(os.path.join(CB, 'fetch_log.jsonl'), encoding='utf-8')]
    last = {}
    for r in log: last[r['date']] = r
    stats['_fetch'] = dict(requests=len(log), dates=len(last), ok=sum(1 for r in last.values() if r['result'] == 'ok'),
                           nofile=sorted(d for d, r in last.items() if r['result'] == 'nofile'),
                           blocked=[r for r in log if r['result'] not in ('ok', 'nofile')])
    stats['_headers'] = [[list(h), n] for h, n in hdr_seen.items()]
    # 發行條件最新一份
    snaps = sorted(glob.glob(os.path.join(SNAP, '*.csv.gz')))
    if snaps:
        os.makedirs(os.path.join(CB, 'issue_terms'), exist_ok=True)
        dst = os.path.join(CB, 'issue_terms', 'tpex_ISSBD5_' + os.path.basename(snaps[-1]))
        if not os.path.exists(dst): shutil.copyfile(snaps[-1], dst)
        stats['_issue_terms'] = os.path.relpath(dst, CB)
    json.dump(stats, open(os.path.join(HERE, 'cb_stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
