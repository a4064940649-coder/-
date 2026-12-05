#!/usr/bin/env python3
# 總資料庫目錄產生器（DATA-01 追加任務，2026-12-05）
# 掃描 research/tw_stock_selection/raw/ 底下所有資料，產生 data_catalog/catalog.csv（一列一個資料表）。可重跑；只讀 raw/，不改任何資料。
#
# 用法（一律 -I -B）：
#   python3 -I -B research/tw_stock_selection/data_catalog/build_catalog.py
#   python3 -I -B .../build_catalog.py --fast     # 大表只讀前 20 萬列估起訖（筆數欄會標「≥」）
#
# 「一個資料表」怎麼認：
#   1. raw/tsd_extra/：照它自己的 manifest.json（每個 dataset 一列；筆數、起訖、欄位都取自 manifest，不重讀 parquet）。
#   2. 其他資料夾：同一個資料夾裡、檔名把數字換成 N 之後相同的檔算同一張表（例：insider_predeclare_2003.csv.gz … _2026.csv.gz 是一張表）。
#   3. raw/jb7k6295r7-bot_tw-stock-data/ 是上游倉庫的部分複製（git），只列一列，細目看 agents/data01_source_map/upstream_tree.json。
# 內容、頻率、資料日→可得日規則、來源、核對狀態：程式只能自動推一部分（頻率由日期間隔推；來源取同資料夾 SOURCE.txt／README 的第一個網址）。
#   其餘請各席位在 data_catalog/catalog_notes.csv 補一列（資料夾＋檔案 兩欄要和 catalog.csv 完全相同），重跑時會併進來，手寫的優先。
#   catalog_notes.csv 的「檔案」欄寫 * 表示該資料夾底下每張表都套用。頻率欄是由日期間隔推的，事件表（不定期）僅供參考。
#   資料夾有 COVERAGE.txt 而 notes 沒寫時，核對狀態欄會寫「見 <資料夾>/COVERAGE.txt」；兩者都沒有就寫「未核對」。
import os, re, sys, csv, gzip, json, io, datetime, collections

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.normpath(os.path.join(HERE, '..', 'raw'))
OUT = os.path.join(HERE, 'catalog.csv')
NOTES = os.path.join(HERE, 'catalog_notes.csv')
FAST = '--fast' in sys.argv
FAST_ROWS = 200000
csv.field_size_limit(10 ** 9)

COLS = ['資料夾', '檔案', '內容', '欄位', '起訖', '筆數', '頻率', '資料日→可得日規則', '來源', '核對狀態', '最後更新', '檔數', '大小MB', '備註']
DATA_EXT = ('.csv', '.csv.gz', '.tsv', '.tsv.gz', '.json', '.json.gz', '.jsonl', '.jsonl.gz', '.parquet', '.txt.gz', '.html.gz', '.xlsx', '.zip')
SKIP_NAMES = re.compile(r'^(README|SOURCE|COVERAGE|SHA256SUMS|LICENSE|_parts|_sources|manifest|build_info|fetch_log|upstream_HEAD|upstream_filelist|trading_days|codes_)', re.I)
SKIP_EXT = ('.py', '.sh', '.md', '.tmp', '.log', '.pyc', '.gitignore')
DATE_COLS = ['date', 'Date', 'DATE', '日期', '交易日期', '資料日期', 'declare_date', 'observation_date', 'data_ym', '資料年月', 'period', 'ym', 'published', 'ex_date', '出表日期', 'CDATE', 'year']
RX_DATE = [
    (re.compile(r'^\s*((?:19|20)\d{2})Q([1-4])'), lambda m: '%sQ%s' % (m[1], m[2])),
    (re.compile(r'^\s*((?:19|20)\d{2})[-/]?(0[1-9]|1[0-2])\s*$'), lambda m: '%s-%s' % (m[1], m[2])),
    (re.compile(r'^\s*((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})'), lambda m: '%s-%02d-%02d' % (m[1], int(m[2]), int(m[3]))),
    (re.compile(r'^\s*((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)'), lambda m: '%s-%s-%s' % (m[1], m[2], m[3])),
    (re.compile(r'^\s*(\d{2,3})[-/]?(\d{2})[-/]?(\d{2})\s*$'), lambda m: '%04d-%s-%s' % (int(m[1]) + 1911, m[2], m[3])),  # 民國
    (re.compile(r'^\s*((?:19|20)\d{2})\s*$'), lambda m: m[1]),
]
RX_FN = [
    (re.compile(r'(?<!\d)((?:19|20)\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)'), lambda m: '%s-%s-%s' % (m[1], m[2], m[3])),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})Q([1-4])'), lambda m: '%sQ%s' % (m[1], m[2])),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})[-_]?(0[1-9]|1[0-2])(?!\d)'), lambda m: '%s-%s' % (m[1], m[2])),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})(?!\d)'), lambda m: m[1]),
]


def norm_date(s):
    if not s: return None
    for rx, f in RX_DATE:
        m = rx.match(s)
        if m:
            try:
                d = f(m)
            except ValueError:
                return None
            if len(d) == 10 and not ('01' <= d[5:7] <= '12' and '01' <= d[8:10] <= '31'): return None
            return d
    return None


def fn_dates(name):
    out = []
    for rx, f in RX_FN:
        for m in rx.finditer(name):
            out.append(f(m))
        if out: break
    return out


def open_text(path):
    raw = gzip.open(path, 'rb') if path.endswith('.gz') else open(path, 'rb')
    head = raw.read(65536); raw.seek(0)
    enc = 'utf-8-sig'
    try:
        head.decode('utf-8')
    except UnicodeDecodeError as e:
        if e.start < len(head) - 8: enc = 'cp950'
    return io.TextIOWrapper(raw, encoding=enc, errors='replace', newline='')


def scan_csv(path, st, budget):
    """讀一個 CSV：欄位、筆數、日期欄的唯一值。budget[0]＝剩餘可讀列數（--fast 用）。"""
    delim = '\t' if '.tsv' in path else ','
    with open_text(path) as f:
        rd = csv.reader(f, delimiter=delim)
        try:
            hdr = next(rd)
        except StopIteration:
            return
        hdr = [h.strip().lstrip('﻿') for h in hdr]
        n = 0
        h0 = norm_date(hdr[0]) if hdr else None
        if h0 and len(h0) == 10 and not re.search(r'[A-Za-z一-鿿]', ''.join(hdr)):
            # 沒有表頭：第一列就是資料（第一欄是日期）
            if not st['cols']: st['cols'] = ['（無表頭，%d 欄，第 1 欄是日期）' % len(hdr)]
            st['dates'].add(h0); di = 0; n = 1; st['datecol'] = '第 1'
        else:
            if not st['cols']: st['cols'] = hdr
            di = next((hdr.index(c) for c in DATE_COLS if c in hdr), None)
            if di is None:
                di = next((i for i, h in enumerate(hdr) if re.search(r'date$|_date|日期$|年月$', h, re.I)), None)
            st['datecol'] = hdr[di] if di is not None else st.get('datecol')
        for row in rd:
            n += 1
            if di is not None and di < len(row):
                d = norm_date(row[di])
                if d: st['dates'].add(d)
            if budget[0] is not None:
                budget[0] -= 1
                if budget[0] <= 0:
                    st['truncated'] = True; break
        st['rows'] += n


def scan_json(path, st):
    with open_text(path) as f:
        txt = f.read(50_000_000)
    try:
        d = json.loads(txt)
    except ValueError:
        st['note'].append('JSON 無法解析或過大'); return
    rows = d
    if isinstance(d, dict):
        if not st['cols']: st['cols'] = ['{頂層鍵}'] + list(d.keys())[:25]
        for k in ('data', 'tables', 'rows', 'items', 'aaData'):
            if isinstance(d.get(k), list):
                rows = d[k]; break
        else:
            st['rows'] += 1; return
    if isinstance(rows, list):
        st['rows'] += len(rows)
        if rows and isinstance(rows[0], dict):
            st['cols'] = list(rows[0].keys())
            dk = next((c for c in DATE_COLS if c in rows[0]), None)
            if dk:
                st['datecol'] = dk
                for r in rows:
                    x = norm_date(str(r.get(dk, '')))
                    if x: st['dates'].add(x)


def scan_parquet(path, st):
    try:
        import pyarrow.parquet as pq
    except Exception:
        st['note'].append('沒有 pyarrow，parquet 只列檔名'); return
    try:
        pf = pq.ParquetFile(path)
        st['rows'] += pf.metadata.num_rows
        if not st['cols']: st['cols'] = list(pf.schema_arrow.names)
        dk = next((c for c in DATE_COLS if c in pf.schema_arrow.names), None)
        if dk:
            st['datecol'] = dk; st['sparse'] = True  # 只讀各區塊的最小／最大值，不能用來推頻率
            i = pf.schema_arrow.names.index(dk)
            for g in range(pf.metadata.num_row_groups):
                s = pf.metadata.row_group(g).column(i).statistics
                if s is not None and s.has_min_max:
                    for v in (s.min, s.max):
                        x = norm_date(str(v)[:10])
                        if x: st['dates'].add(x)
    except Exception as e:
        st['note'].append('parquet 讀取失敗：%s' % type(e).__name__)


def freq_of(dates, nfiles_dates):
    full = sorted(d for d in dates if len(d) == 10)
    if len(full) >= 5:
        dd = [datetime.date.fromisoformat(x) for x in full]
        gaps = sorted((b - a).days for a, b in zip(dd, dd[1:]))
        med = gaps[len(gaps) // 2]
        if med <= 4: return '日'
        if med <= 9: return '週'
        if med <= 45: return '月'
        if med <= 120: return '季'
        return '年或不定期（事件）'
    if any('Q' in d for d in dates): return '季'
    if any(len(d) == 7 for d in dates): return '月'
    return ''


def first_url(folder):
    for n in ('SOURCE.txt', 'README.md', 'README.txt', 'build_info.json'):
        p = os.path.join(folder, n)
        if os.path.exists(p):
            try:
                m = re.search(r'https?://[^\s"\'）)>,]+', open(p, encoding='utf-8', errors='replace').read())
            except OSError:
                m = None
            if m: return m.group(0) + '（詳見 %s）' % n
            return '見 %s' % n
    return ''


def find_up(folder, name):
    """往上找到 raw/<頂層>/ 為止，回傳最近的 name 檔路徑。"""
    d = folder
    while len(d) >= len(RAW) and d != RAW:
        p = os.path.join(d, name)
        if os.path.exists(p): return p
        d = os.path.dirname(d)
    return None


def load_notes():
    notes = {}
    if os.path.exists(NOTES):
        for r in csv.DictReader(open(NOTES, encoding='utf-8-sig')):
            notes[(r.get('資料夾', '').strip(), r.get('檔案', '').strip())] = r
    return notes


def tsd_extra_rows():
    mp = os.path.join(RAW, 'tsd_extra', 'manifest.json')
    if not os.path.exists(mp): return []
    m = json.load(open(mp, encoding='utf-8'))
    out = []
    for name, t in sorted(m.get('datasets', {}).items()):
        cols = t.get('columns', {})
        fk, lk = str(t.get('first_key', '')), str(t.get('last_key', ''))
        d0 = norm_date(fk); d1 = norm_date(lk)
        fr = '日' if (d0 and len(d0) == 10 and t.get('days')) else ('季' if 'Q' in fk else ('年檔' if len(fk) == 4 else ''))
        if name.startswith('tdcc'): fr = '週'
        out.append({'資料夾': 'raw/tsd_extra/' + name, '檔案': t.get('layout', '<年>/<分檔>.parquet').split('；')[0], '內容': t.get('description', ''),
                    '欄位': '、'.join(cols.keys() if isinstance(cols, dict) else cols), '起訖': '%s～%s' % (fk, lk), '筆數': t.get('rows', ''), '頻率': fr,
                    '資料日→可得日規則': '', '來源': '上游倉庫 %s 的 %s（由 raw/tsd_extra/update_daily.py 轉存）' % (m.get('upstream_repo', ''), '、'.join(t.get('source_dirs', []) or [])),
                    '核對狀態': '缺日 %d、來源空檔 %d（manifest 自檢）' % (len(t.get('missing_days_vs_daily_calendar', []) or []), len(t.get('empty_source_days', []) or [])),
                    '最後更新': str(t.get('last_change_commit_time', ''))[:10], '檔數': t.get('files', ''), '大小MB': round(t.get('bytes', 0) / 1e6, 2), '備註': '取自 manifest.json'})
    return out


def is_data(fn):
    if SKIP_NAMES.match(fn) or fn.endswith(SKIP_EXT) or fn.startswith('.'): return False
    return fn.endswith(DATA_EXT)


def main():
    notes = load_notes()
    rows = tsd_extra_rows()
    groups = collections.OrderedDict()
    for top in sorted(os.listdir(RAW)):
        tp = os.path.join(RAW, top)
        if not os.path.isdir(tp) or top == 'tsd_extra': continue
        if os.path.isdir(os.path.join(tp, '.git')):
            rows.append({'資料夾': 'raw/' + top, '檔案': '（git 部分複製）', '內容': '上游公開倉庫的本機複本；多數檔案內容還沒下載，讀取要用 git show（會連網補抓）。細目見 agents/data01_source_map/upstream_tree.json。',
                         '欄位': '', '起訖': '', '筆數': '', '頻率': '', '資料日→可得日規則': '', '來源': first_url(tp) or '見 research/tw_stock_selection/restore_env.sh', '核對狀態': '不適用（上游複本）',
                         '最後更新': '', '檔數': '', '大小MB': '', '備註': '不逐檔掃描'})
            continue
        for root, dirs, files in os.walk(tp):
            dirs[:] = sorted(d for d in dirs if d != '.git' and d != '__pycache__')
            for fn in sorted(files):
                if not is_data(fn): continue
                rel = os.path.relpath(root, os.path.dirname(RAW))
                # 檔名數字換成 N；路徑中純數字的資料夾（年份／年月）也收斂
                rel_n = '/'.join('N' if re.fullmatch(r'[\d\-_]+', p) else p for p in rel.split('/'))
                key = (rel_n, re.sub(r'\d+', 'N', fn))
                groups.setdefault(key, []).append(os.path.join(root, fn))
    for (folder, pat), paths in groups.items():
        st = {'cols': [], 'rows': 0, 'dates': set(), 'note': [], 'datecol': None, 'truncated': False}
        budget = [FAST_ROWS if FAST else None]
        size = 0; mt = 0; fdates = []
        for p in paths:
            size += os.path.getsize(p); mt = max(mt, os.path.getmtime(p))
            fdates += fn_dates(os.path.relpath(p, RAW))
            if st['truncated']: continue
            try:
                if '.csv' in p or '.tsv' in p: scan_csv(p, st, budget)
                elif '.json' in p and '.jsonl' not in p: scan_json(p, st)
                elif p.endswith('.parquet'): scan_parquet(p, st)
                else: st['note'].append('未解析的格式')
            except Exception as e:
                st['note'].append('讀取失敗 %s：%s' % (os.path.basename(p), type(e).__name__))
        dates = st['dates']
        src = 'col'
        if not dates and fdates:
            ok = [d for d in fdates if len(d) != 4 or '1990' <= d <= '2027']
            dates = set(ok); src = 'fn'
        ds = sorted(dates)
        # 混合精度（年／年月／日）時只比同精度最長的那一類
        if ds:
            L = max(len(d) for d in ds); ds = [d for d in ds if len(d) == L] or ds
        real = os.path.dirname(os.path.relpath(paths[0], os.path.dirname(RAW)))
        cov = find_up(os.path.dirname(paths[0]), 'COVERAGE.txt')
        r = {'資料夾': folder, '檔案': pat if len(paths) > 1 else os.path.basename(paths[0]), '內容': '', '欄位': '、'.join(st['cols'][:60]),
             '起訖': ('%s～%s' % (ds[0], ds[-1]) + ('（由檔名推）' if src == 'fn' else '（%s 欄）' % st['datecol'] if st['datecol'] else '')) if ds else '',
             '筆數': ('≥' if st['truncated'] else '') + str(st['rows']) if st['rows'] else '', '頻率': '' if st.get('sparse') else freq_of(dates, fdates), '資料日→可得日規則': '',
             '來源': first_url(os.path.dirname(paths[0])) or (lambda p: first_url(os.path.dirname(p)) if p else '')(find_up(os.path.dirname(paths[0]), 'SOURCE.txt') or find_up(os.path.dirname(paths[0]), 'README.md')),
             '核對狀態': ('見 %s' % os.path.relpath(cov, os.path.dirname(RAW))) if cov else '未核對（資料夾沒有 COVERAGE.txt）',
             '最後更新': datetime.datetime.fromtimestamp(mt, datetime.timezone.utc).strftime('%Y-%m-%d'), '檔數': len(paths), '大小MB': round(size / 1e6, 2),
             '備註': '；'.join(sorted(set(st['note'])))}
        if '/upstream_tsd/' in real + '/':
            r['備註'] = (r['備註'] + '；' if r['備註'] else '') + '上游倉庫原樣複本（不進 git，可用 fetch_upstream.sh 重抓）'
        rows.append(r)
    # 併入手寫說明（手寫優先；只覆蓋有填的欄）
    used = set()
    for r in rows:
        k = (r['資料夾'], r['檔案'])
        n = notes.get(k)
        if not n:
            k = (r['資料夾'], '*'); n = notes.get(k)  # 檔案欄寫 * ＝整個資料夾每張表共用
        if n:
            used.add(k)
            for c in ('內容', '頻率', '資料日→可得日規則', '來源', '核對狀態', '備註'):
                if (n.get(c) or '').strip(): r[c] = n[c].strip()
    rows.sort(key=lambda r: (r['資料夾'], r['檔案']))
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader()
        for r in rows: w.writerow({c: r.get(c, '') for c in COLS})
    os.replace(tmp, OUT)
    stale = [k for k in notes if k not in used]
    print('catalog.csv：%d 個資料表（tsd_extra %d、其他 %d）' % (len(rows), sum(1 for r in rows if r['資料夾'].startswith('raw/tsd_extra/')), sum(1 for r in rows if not r['資料夾'].startswith('raw/tsd_extra/'))))
    print('沒有內容說明的：%d 個（請在 catalog_notes.csv 補）' % sum(1 for r in rows if not r['內容']))
    print('沒有可得日規則的：%d 個' % sum(1 for r in rows if not r['資料日→可得日規則']))
    if stale: print('catalog_notes.csv 有 %d 列對不到任何資料表（資料夾／檔案改名了？）：%s' % (len(stale), stale[:5]))


if __name__ == '__main__':
    main()
