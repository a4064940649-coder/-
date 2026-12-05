#!/usr/bin/env python3
# DATA-02：ext_macro 交叉核對（結果寫 macro_check.json，供 COVERAGE.txt）
#   1. 國發會景氣指標：本次 vintage（2026-11-26）vs 上游 data/meta/ndc_signal（vintage 2026-09-29）——回溯修正有多少
#   2. 美元兌新台幣：央行 7232 銀行間收盤匯率 vs 央行 6563 BP01D01（另一張表）vs FRED DEXTAUS（美股席 raw/ext_usmkt 已抓；紐約中午買入價）
#   3. 隔夜拆款利率：央行 6023 WebF2 vs 10808 EG37D01 隔夜加權平均
#   4. 主計總處進出口物價 XML：期間起訖
# 用法：python3 -I -B check_macro.py
import os, io, csv, gzip, json, subprocess, statistics, collections
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
M = os.path.join(ROOT, 'raw', 'ext_macro')
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'


def rows(rel, enc='utf-8-sig'):
    import glob as _g
    org, fn = rel.split('/')
    if fn.startswith('ndc6099'):
        path = _g.glob(os.path.join(M, org, '6099_*', fn))[0]
    else:
        did, _, base = fn.split('_', 2)
        path = _g.glob(os.path.join(M, org, did + '_*', base))[0]
    b = gzip.open(path).read()
    try:
        t = b.decode(enc)
    except UnicodeDecodeError:
        t = b.decode('cp950')
    return [r for r in csv.reader(io.StringIO(t)) if r and any(x.strip() for x in r)]


def fnum(x):
    try:
        return float(x)
    except ValueError:
        return None


def main():
    out = {}
    # 1
    new = {r[0]: r for r in rows('ndc/ndc6099_signal_indexes.csv.gz')[1:]}
    up = list(csv.reader(io.StringIO(subprocess.run(['git', '-C', TSD, 'show', 'HEAD:data/meta/ndc_signal/ndc_signal.csv'], capture_output=True, text=True).stdout)))[1:]
    diff_score = []; dl = []; n = 0
    for r in up:
        k = r[0].replace('-', '')
        if k not in new: continue
        n += 1
        a, b = fnum(r[1]), fnum(new[k][1])
        if a is not None and b is not None: dl.append(abs(a - b))
        sa, sb = r[7].strip(), new[k][7].strip().replace('-', '')
        if sa != sb: diff_score.append((k, sa, sb))
    out['ndc_vintage_compare'] = dict(overlap_periods=n, signal_score_changed=len(diff_score), changed_examples=diff_score[-10:],
                                      leading_index_max_abs_diff=round(max(dl), 6) if dl else None, leading_index_changed=sum(1 for x in dl if x > 1e-6),
                                      new_last=max(new), upstream_last=up[-1][0])
    # 2
    a = {r[0]: fnum(r[1]) for r in rows('cbc/7232_1_FTDOpenData015.csv.gz')[1:]}
    b = {r[0]: fnum(r[1]) for r in rows('cbc/6563_3_BP01D01.csv.gz')[1:]}
    fred = {}
    fp = os.path.join(ROOT, 'raw', 'ext_usmkt', 'raw_dl', 'fred', 'DEXTAUS.csv')
    if os.path.exists(fp):
        for r in list(csv.reader(open(fp, encoding='utf-8')))[1:]:
            if len(r) > 1 and fnum(r[1]) is not None: fred[r[0].replace('-', '')] = fnum(r[1])
    ab = [abs(a[k] - b[k]) for k in a if k in b and a[k] and b[k]]
    af = [abs(a[k] - fred[k]) for k in a if k in fred and a[k]]
    out['usdtwd'] = dict(cbc7232_days=len(a), cbc7232_range=[min(a), max(a)], vs_BP01D01=dict(n=len(ab), max_abs=round(max(ab), 4), mean_abs=round(statistics.mean(ab), 5), exact_le_0_001=sum(1 for x in ab if x <= 0.001)),
                         vs_FRED_DEXTAUS=dict(n=len(af), mean_abs=round(statistics.mean(af), 4) if af else None, p95=round(sorted(af)[int(len(af) * 0.95)], 4) if af else None, max_abs=round(max(af), 4) if af else None))
    # 3
    w = {}
    for r in rows('cbc/6023_1_WebF2.csv.gz', 'cp950')[1:]:
        y, mth, d = r[0].split('/')
        w['%s%02d%02d' % (y, int(mth), int(d))] = fnum(r[1])
    e = {r[0]: fnum(r[1]) for r in rows('cbc/10808_1_EG37D01.csv.gz')[1:]}
    dd = [abs(w[k] - e[k]) for k in w if k in e and w[k] is not None and e[k] is not None]
    out['overnight'] = dict(webf2_days=len(w), webf2_range=[min(w), max(w)], eg37_days=len(e), eg37_range=[min(e), max(e)], overlap=len(dd), max_abs=round(max(dd), 4) if dd else None,
                            equal_le_0_001=sum(1 for x in dd if x <= 0.001))
    # 4
    xr = {}
    import glob as _g
    for fp_ in sorted(_g.glob(os.path.join(M, 'dgbas', '*', '*.xml.gz'))):
        f = os.path.relpath(fp_, M)
        root = ET.fromstring(gzip.open(fp_).read())
        per = sorted({o.findtext('TIME_PERIOD') for o in root})
        items = sorted({o.findtext('Item') for o in root})
        xr[f] = dict(obs=len(root), first=per[0], last=per[-1], items=len(items), name=root.get('Tab_NAME'))
    out['dgbas_xml'] = xr
    json.dump(out, open(os.path.join(HERE, 'macro_check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
