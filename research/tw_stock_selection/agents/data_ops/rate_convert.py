#!/usr/bin/env python3
"""央行利率原始檔 → 確認題每月利率包要的 A13Rate.csv.gz（登記草稿 13.7 (b)、(b2)、(b3)；資料組）。只轉欄位與編碼，不改數值；不連網。
  python3 -I -B rate_convert.py <原始 A13Rate.csv> <輸出 A13Rate.csv.gz> --month YYYY-MM [--prev <上月的 A13Rate.csv.gz>]
--month＝封包標籤 M：土地銀行最新月須＝M−1；較早即停（4，央行還沒公布）；較晚只提示要走補封。輸出檔已存在即停，不覆寫。
印出給稽核部開收件檔用的資料：雜湊、各銀行最新月、和上月相比新增與改動的月份。結束碼：0 可用；2 用法或格式不符；4 缺月。"""
import argparse, csv, gzip, hashlib, io, json, re, sys
from pathlib import Path
COL, BANK = '定存利率-一年期-機動', '土地銀行'
sha = lambda b: hashlib.sha256(b).hexdigest()
iso = lambda x: f'{int(x) // 100 + 1911:04d}-{int(x) % 100:02d}'


class Stop(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code


def convert(raw):
    """逐列一致：只取三欄，其餘不動。"""
    try:
        R = list(csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline='')))
    except UnicodeDecodeError:
        raise Stop('原始檔不是 UTF-8')
    if not R or R[0][:2] != ['銀行', '年月'] or R[0].count(COL) != 1:
        raise Stop('原始檔欄名不符')
    i = R[0].index(COL); out, seen = [['銀行', '年月', COL]], set()
    for r in R[1:]:
        if len(r) != len(R[0]) or not re.fullmatch(r'\d{5}', r[1]) or not 1 <= int(r[1][3:]) <= 12 or not re.fullmatch(r'(\d+\.\d+)?', r[i]) or (r[0], r[1]) in seen or re.search(r'[,"\r\n]', r[0]):
            raise Stop(f'原始檔有不認得或重複的列：{r[:2]}')
        seen.add((r[0], r[1])); out.append([r[0], r[1], r[i]])
    return ''.join(','.join(x) + '\n' for x in out).encode('utf-8')


def table(b):
    return {(r[0], r[1]): r[2] for r in csv.reader(io.StringIO(b.decode('utf-8'))) if r[1] != '年月'}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('raw'); ap.add_argument('out'); ap.add_argument('--month', required=True); ap.add_argument('--prev'); a = ap.parse_args(argv)
    try:
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', a.month):
            raise Stop('--month 須為 YYYY-MM')
        if Path(a.out).exists():
            raise Stop('輸出檔已存在')
        raw = Path(a.raw).read_bytes(); b = convert(raw); T = table(b)
        last = {}
        for (k, m), v in T.items():
            if v and float(v) > 0:
                last[k] = max(last.get(k, ''), iso(m))
        y, m = int(a.month[:4]), int(a.month[5:]); want = f'{y - (m == 1):04d}-{(m - 2) % 12 + 1:02d}'
        if last.get(BANK, '') < want:
            raise Stop(f'{BANK}最新只到 {last.get(BANK)}，標籤 {a.month} 要有 {want}；不轉檔', 4)
        P = table(gzip.decompress(Path(a.prev).read_bytes())) if a.prev else None
        g = gzip.compress(b, mtime=0); assert gzip.decompress(g) == b; Path(a.out).write_bytes(g)
        info = dict(raw_sha256=sha(raw), out_sha256=sha(g), rows=len(T), last_month_by_bank=last, label=a.month, late_seal=last[BANK] > want, latest_data_month=last[BANK])
        if P is not None:
            info.update(prev_sha256=sha(Path(a.prev).read_bytes()), added=sorted(f'{k} {iso(m)}' for k, m in set(T) - set(P)), removed=sorted(f'{k} {iso(m)}' for k, m in set(P) - set(T)),
                        revised_months=sorted(f'{k} {iso(m)}' for k, m in set(T) & set(P) if T[k, m] != P[k, m]))
        print(json.dumps(info, ensure_ascii=False, indent=1)); return 0
    except Stop as e:
        print(f'停：{e}', file=sys.stderr); return e.code


if __name__ == '__main__':
    sys.exit(main())
