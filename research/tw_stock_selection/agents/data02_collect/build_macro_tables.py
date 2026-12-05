#!/usr/bin/env python3
# DATA-02 資料席：raw/ext_macro/ 原檔整理與自檢
#   1. 國發會 6099「景氣指標及燈號」ZIP 解開成 5 張表（UTF-8 csv.gz）：ndc/6099_景氣指標及燈號/ndc6099_<表名>.csv.gz（加 vintage 欄＝ZIP 內檔案時間）
#   2. 逐檔統計：欄位、列數、第一欄（期間）起訖、"-" 缺值數 → agents/data02_collect/macro_stats.json（COVERAGE.txt 用）
#   3. 主計總處 XML 轉成長表 <原檔名>_long.csv.gz
# 用法：python3 -I -B build_macro_tables.py
import os, sys, io, csv, gzip, json, zipfile, re, glob, hashlib
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'raw', 'ext_macro')
NAMES = {'景氣指標與燈號': 'signal_indexes', '景氣對策信號構成項目': 'signal_components', '領先指標構成項目': 'leading_components',
         '同時指標構成項目': 'coincident_components', '落後指標構成項目': 'lagging_components'}


def dec(b):
    for e in ('utf-8-sig', 'cp950', 'big5'):
        try:
            return b.decode(e)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def main():
    zp = glob.glob(os.path.join(OUT, 'ndc', '6099_*', 'download.zip.gz'))[0]
    z = zipfile.ZipFile(io.BytesIO(gzip.open(zp).read()))
    for i in z.infolist():
        fn = i.filename if i.flag_bits & 0x800 else i.filename.encode('cp437').decode('cp950', 'replace')
        stem = fn[:-4]
        if stem not in NAMES: continue
        t = dec(z.read(i))
        rows = list(csv.reader(io.StringIO(t)))
        vint = '%04d-%02d-%02d %02d:%02d' % i.date_time[:5]
        p = os.path.join(os.path.dirname(zp), 'ndc6099_%s.csv.gz' % NAMES[stem])
        with gzip.open(p, 'wt', encoding='utf-8', newline='', compresslevel=9) as g:
            w = csv.writer(g); w.writerow(rows[0] + ['vintage'])
            for r in rows[1:]:
                if r: w.writerow(r + [vint])
    # 主計總處 XML → 長表 CSV（Item, TIME_PERIOD, FREQ, TYPE, Item_VALUE），總目錄才讀得到
    for xp in sorted(glob.glob(os.path.join(OUT, 'dgbas', '*', '*.xml.gz'))):
        root = ET.fromstring(gzip.open(xp).read())
        cp = xp[:-7] + '_long.csv.gz'
        with gzip.open(cp, 'wt', encoding='utf-8', newline='', compresslevel=9) as g:
            w = csv.writer(g); w.writerow(['item', 'period', 'freq', 'type', 'value'])
            for o in root:
                w.writerow([o.findtext('Item'), o.findtext('TIME_PERIOD'), o.findtext('FREQ'), o.findtext('TYPE'), (o.findtext('Item_VALUE') or '').strip()])
    st = {}
    for p in sorted(glob.glob(os.path.join(OUT, '*', '*', '*.gz'))):
        rel = os.path.relpath(p, OUT)
        b = gzip.open(p).read()
        e = dict(bytes=len(b), sha256_raw=hashlib.sha256(b).hexdigest())
        if '.csv' in p:
            rows = [r for r in csv.reader(io.StringIO(dec(b))) if r]
            col0 = [r[0].strip() for r in rows[1:]]
            per = [c for c in col0 if re.match(r'^\d{4}', c)]
            e.update(cols=rows[0][:12], ncols=len(rows[0]), rows=len(rows) - 1, first=per[0] if per else (col0[0] if col0 else ''), last=per[-1] if per else (col0[-1] if col0 else ''),
                     dash=sum(1 for r in rows[1:] for c in r[1:] if c.strip() in ('-', '')))
            if per and per[0] > per[-1]: e['first'], e['last'] = per[-1], per[0]
        elif '.xml' in p:
            try:
                root = ET.fromstring(b)
                recs = list(root)
                e['rows'] = len(recs)
                if recs:
                    e['cols'] = [c.tag for c in recs[0]][:12]
                    vals = [recs[k][0].text for k in (0, -1)] if len(recs[0]) else []
                    e['first'], e['last'] = (vals + ['', ''])[:2]
            except ET.ParseError as ex:
                e['err'] = str(ex)
        elif '.zip' in p:
            e['members'] = [ (i.filename if i.flag_bits & 0x800 else i.filename.encode('cp437').decode('cp950', 'replace')) for i in zipfile.ZipFile(io.BytesIO(b)).infolist()]
        st[rel] = e
        print(rel, {k: v for k, v in e.items() if k in ('rows', 'first', 'last', 'ncols')})
    json.dump(st, open(os.path.join(HERE, 'macro_stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
