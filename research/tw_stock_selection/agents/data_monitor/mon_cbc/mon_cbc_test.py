# MON-CBC 獨立反例測試（不連網）。稽核資料席 CBC-FIX 對 MON-50 第八節第 5～9 點的修正。
# 用法：python3 -I -B mon_cbc_test.py <raw/ext_macro_vintage> <scratch 工作目錄> <agents/data08/before>
# 安全：真實資料夾只讀；所有執行都在 scratch 工作複本；proxy 指向無效埠；curl 被攔截（任何 curl 呼叫即 FAIL）。
# 假網站：替換 fetchlib._curl_once（唯一發請求處），記錄每次「請求」的 URL 與開始時間。
import sys, os, shutil, csv, json, hashlib, glob, subprocess, re, io, time, contextlib, decimal, multiprocessing
REAL = os.path.abspath(sys.argv[1]); WORK = os.path.abspath(sys.argv[2]); BEFORE = os.path.abspath(sys.argv[3])
SCRIPTS = os.path.join(REAL, 'scripts')
for k in ('https_proxy', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY', 'all_proxy', 'ALL_PROXY'): os.environ[k] = 'http://127.0.0.1:9'
RES = []
def check(name, cond, detail=''):
    RES.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + (('  | ' + str(detail)) if detail != '' else ''), flush=True)
def note(name, detail): print('NOTE ' + name + '  | ' + str(detail), flush=True)
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
def rows_of(p): return list(csv.DictReader(open(p, encoding='utf-8', newline='')))

REAL_STATE = {p: sha(p) for p in glob.glob(os.path.join(REAL, '*.csv')) + glob.glob(os.path.join(REAL, '*.json')) + glob.glob(os.path.join(SCRIPTS, '*.py'))}
REAL_SNAPDIRS = sorted(os.listdir(os.path.join(REAL, 'cbc/snapshots')))
LOCKLOG_REAL = os.path.join(SCRIPTS, 'request_lock_log.jsonl'); LOCKLOG_SHA0 = sha(LOCKLOG_REAL) if os.path.exists(LOCKLOG_REAL) else None

sys.path.insert(0, SCRIPTS)
import fetchlib as F
import cbc_parse as P
import monthly_snapshot as M
_real_run = subprocess.run
CURL_CALLS = []
def guarded_run(cmd, *a, **k):
    if cmd and os.path.basename(str(cmd[0])) == 'curl': CURL_CALLS.append(cmd); raise RuntimeError('測試中不得呼叫 curl')
    return _real_run(cmd, *a, **k)
F.subprocess.run = guarded_run
REAL_GAP = F.GAP

def point_to(base):
    F.BASE = base; F.SCRIPTS = os.path.join(base, 'scripts'); F.STAMP = os.path.join(F.SCRIPTS, '.last_request')
    F.LOCKFILE = os.path.join(F.SCRIPTS, '.fetch.lock'); F.LOCKLOG = os.path.join(F.SCRIPTS, 'request_lock_log.jsonl')
    F.STOPFILE = os.path.join(F.SCRIPTS, '.stopped_hosts.json')

SNAPD = os.path.join(REAL, 'cbc/snapshots/20261206')
NEWS = os.path.join(REAL, 'cbc/news')
EFURL = 'https://www.cbc.gov.tw/public/data/OpenData/經研處/'
OCT = 'cp-302-195215-0cac3-1.html'
OCT_HTML = open(os.path.join(NEWS, OCT), encoding='utf-8').read()
NOV_URL = 'https://www.cbc.gov.tw/tw/cp-302-199999-aaaaa-1.html'
COR_URL = 'https://www.cbc.gov.tw/tw/cp-302-199998-bbbbb-1.html'
MSRC = open(os.path.join(SCRIPTS, 'monthly_snapshot.py'), encoding='utf-8').read()
NDC_LIST_URL = re.findall(r"'(https://ws\.ndc\.gov\.tw/Download\.ashx\?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYy[^']*)'", MSRC)[0]
NDC_PRESS_URL = re.findall(r"'(https://ws\.ndc\.gov\.tw/Download\.ashx\?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4[^']*)'", MSRC)[0]

def release(m1s='6.90', m2s='7.02', m1t=None, m2t=None, rel='115年12月23日', dm='115年11月', daily=True, mutate=None):
    """以真實 2026-10 新聞稿為模板造 2026-11 新聞稿（文字 m1s/m2s，表 m1t/m2t）。"""
    h = OCT_HTML
    h = h.replace('115年11月23日', rel).replace('115年10月金融情況', dm + '金融情況').replace('10月日平均', dm[-3:] + '日平均' if daily else dm[-3:] + '月底')
    h = h.replace('7.08%', m1s + '%').replace('7.11%', m2s + '%')
    h = h.replace('>7.08<', '>%s<' % (m1t or m1s)).replace('>7.11<', '>%s<' % (m2t or m2s))
    if mutate: h = mutate(h)
    return h.encode('utf-8')

def ef_with(fn, rows):
    """在真實 EF 快照後加列：rows={'2026M11': (m1b, m2)}。"""
    b = open(os.path.join(SNAPD, fn), 'rb').read().decode('utf-8-sig')
    rd = list(csv.reader(io.StringIO(b)))
    h = [c.replace(' ', '') for c in rd[0]]
    i1 = h.index('貨幣總計數-Ｍ１Ｂ-年增率'); i2 = h.index('貨幣總計數-Ｍ２-年增率')
    out = io.StringIO(); w = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator='\r\n')
    for r in rd: w.writerow(r)
    for per, (a, c) in rows.items():
        r = list(rd[-1]); r[0] = per; r[i1] = a; r[i2] = c; w.writerow(r)
    return ('﻿' + out.getvalue()).encode('utf-8')

class Fake:
    """url → (code, body, redirect_location)。記錄每次請求（url, t_start）。"""
    def __init__(self): self.map = {}; self.calls = []
    def add(self, url, body, code='200', loc=''): self.map[url] = (code, body, loc)
    def __call__(self, url, tmp):
        self.calls.append((url, time.time()))
        code, body, loc = self.map.get(url, ('404', b'not found', ''))
        open(tmp, 'wb').write(body); return code, 'text/html', loc, 0, ''
    def hosts(self):
        import urllib.parse
        return [urllib.parse.urlsplit(u).hostname for u, _ in self.calls]

def lp(pg, inject=()):
    b = open(os.path.join(SNAPD, 'lp-302-1-%d-20.html' % pg), 'rb').read()
    if pg == 1 and inject:
        ins = b''.join(('<time>%s</time><a href="%s" title="%s">x</a>' % (d, u, t)).encode('utf-8') for d, u, t in inject)
        b = b.replace(b'<time>', ins + b'<time>', 1)
    return b

def site(inject=(), pages=None, ef15=None, ef17=None, ndc_rows=None):
    fk = Fake()
    for pg in (1, 2, 3):
        b = lp(pg, inject); fk.add('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, b)
        for d, h, t in M.LISTRX.findall(b.decode('utf-8', 'replace')):
            fn = os.path.basename(h)
            if os.path.exists(os.path.join(NEWS, fn)): fk.add('https://www.cbc.gov.tw' + h, open(os.path.join(NEWS, fn), 'rb').read())
    fk.add(EFURL + 'EF15M01.csv', ef15 if ef15 is not None else open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read())
    fk.add(EFURL + 'EF17M01.csv', ef17 if ef17 is not None else open(os.path.join(SNAPD, 'EF17M01.csv'), 'rb').read())
    ndc_list = open(os.path.join(REAL, 'ndc/snapshots/20261206/31564_monthly_list.csv'), 'rb').read()
    if ndc_rows is not None: ndc_list = ndc_rows
    fk.add(NDC_LIST_URL, ndc_list)
    fk.add(NDC_PRESS_URL, open(os.path.join(REAL, 'ndc/snapshots/20261206/27543_press_list.csv'), 'rb').read())
    for fa in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*.pdf.fetched_at')):
        u = open(fa, encoding='utf-8').read().strip().split('\t', 1)[-1]
        fk.add(u, open(fa[:-len('.fetched_at')], 'rb').read())
    for u, v in (pages or {}).items():
        fk.add(u, v[1], v[0], v[2]) if isinstance(v, tuple) else fk.add(u, v)
    F._curl_once = fk
    return fk

def make_work(name, scripts_from=None, drop_pdf=()):
    w = os.path.join(WORK, name)
    if os.path.exists(w): shutil.rmtree(w)
    os.makedirs(w)
    shutil.copytree(os.path.join(REAL, 'cbc'), os.path.join(w, 'cbc'), ignore=shutil.ignore_patterns('list', 'probe', 'attach'))
    os.makedirs(os.path.join(w, 'scripts'))
    for p in glob.glob(os.path.join(SCRIPTS, '*.py')): shutil.copy(p, os.path.join(w, 'scripts'))
    if scripts_from:
        for p in glob.glob(os.path.join(scripts_from, '*.py')): shutil.copy(p, os.path.join(w, 'scripts'))
    os.makedirs(os.path.join(w, 'ndc/monthly_pdf'))
    drop_sha = set()
    for p in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*')):
        bn = os.path.basename(p)
        if any(bn == x or bn.startswith(x + '.') for x in drop_pdf):
            if bn.endswith('.pdf'): drop_sha.add(sha(p))
            continue
        os.symlink(p, os.path.join(w, 'ndc/monthly_pdf', bn))
    shutil.copy(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'), w)
    shutil.copy(os.path.join(REAL, 'cbc_parse_problems.json'), w)
    src = open(os.path.join(REAL, 'ndc_signal_vintage.csv'), 'rb').read().split(b'\r\n')
    open(os.path.join(w, 'ndc_signal_vintage.csv'), 'wb').write(b'\r\n'.join([src[0]] + [l for l in src[1:] if l and l.split(b',')[-1].decode() not in drop_sha]) + b'\r\n')
    point_to(w)
    return w

def run_monthly(today, dry=False):
    buf = io.StringIO()
    exc = None
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try: M.run(dry=dry, today=today)
        except BaseException as e: exc = e
    return buf.getvalue(), list(getattr(M.run, 'errors', [])), exc

def build(w, *extra):
    cp = _real_run([sys.executable, '-I', '-B', os.path.join(w, 'scripts', 'build_cbc_table.py'), w] + list(extra), capture_output=True, text=True)
    return cp.returncode, cp.stdout + cp.stderr

def nov_row(w):
    return [r for r in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv')) if r['data_month'] == '2026-11']

F.GAP = 0.0
EF15_NOV = ef_with('EF15M01.csv', {'2026M11': ('6.90123', '7.01876')})
EF17_NOV = ef_with('EF17M01.csv', {'2026M11': ('5.40000', '6.20000')})
NOVT = '115年11月金融情況'

# =========================================================================== 第 5 點：口徑註解
print('== 第 5 點')
hdr = MSRC.split('import sys')[0]
check('5a monthly_snapshot 註解：EF15M01＝日平均、EF17M01＝月底數，無反寫', ('EF15M01（日平均）' in MSRC and 'EF17M01（月底數）' in MSRC
      and not re.search(r'EF17M01[（(]日平均', MSRC) and not re.search(r'EF15M01[（(]月底', MSRC)))
sec2 = MSRC[MSRC.find('# ---------------- 2.'):MSRC.find('# ---------------- 1.')]
check('5b 第 2 節註解與實際 URL：EF15M01＝日平均、EF17M01＝月底數', 'EF15M01＝日平均' in sec2 and 'EF17M01＝月底數' in sec2, sec2.splitlines()[0])
e15 = P.ef_yoy(open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read()); e17 = P.ef_yoy(open(os.path.join(SNAPD, 'EF17M01.csv'), 'rb').read())
tab = {r['data_month']: r for r in rows_of(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'))}
ok15 = [dm for dm in tab if dm >= '2012-01' and dm in e15 and abs(e15[dm][0] - float(tab[dm]['m1b_yoy'])) <= 0.005 and abs(e15[dm][1] - float(tab[dm]['m2_yoy'])) <= 0.005]
ok17 = [dm for dm in tab if dm >= '2012-01' and dm in e17 and abs(e17[dm][0] - float(tab[dm]['m1b_yoy'])) <= 0.005 and abs(e17[dm][1] - float(tab[dm]['m2_yoy'])) <= 0.005]
n12 = len([dm for dm in tab if dm >= '2012-01'])
check('5c 獨立資料核對：2012 起新聞稿初值合 EF15（日平均）%d/%d 月、合 EF17（月底數）%d 月' % (len(ok15), n12, len(ok17)), len(ok15) == n12 and len(ok17) < n12 // 10)

# =========================================================================== 第 6 點：解析一致、不一致就報錯、日平均
print('== 第 6 點')
r = P.release_record(release(), NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=EF15_NOV, ef17_bytes=EF17_NOV)
check('6a 正常稿：table=sentence、EF15 核對 ok、無錯誤', r['check'] == 'table=sentence' and r['ef_check'].startswith('ok') and not r.get('errors'), (r['m1b'], r['m2'], r.get('ef_check')))
cases = {
 '6b 表 M1B 與文字不同（6.90 vs 6.99）': release(m1t='6.99'),
 '6c 表 M2 與文字不同（7.02 vs 7.20）': release(m2t='7.20'),
 '6d 表兩欄對調（文字 6.90/7.02，表 7.02/6.90）': release(m1t='7.02', m2t='6.90'),
 '6e 無「日平均」（改為「11月月底貨幣總計數」）': release(daily=False),
 '6f 「日平均」只出現在放款段、不在貨幣總計數段': release(daily=False, mutate=lambda h: h.replace('金融機構放款與投資</', '金融機構放款與投資（日平均）</', 1)),
 '6g 句子先給月底數再給日平均（文字 5.40/6.20 在前）、表為日平均': release(mutate=lambda h: h.replace('M1B及M2年增率分別下降為', 'M1B及M2月底年增率分別為5.40%及6.20%；日平均M1B及M2年增率分別下降為', 1)),
}
for name, raw in cases.items():
    rr = P.release_record(raw, NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=EF15_NOV, ef17_bytes=EF17_NOV)
    row, errs = P.build_row([rr])
    if name.startswith('6g'):   # 可接受結果：報錯，或取到日平均值（不得取月底數 5.4/6.2）
        check(name + ' → 不得寫入月底數（報錯或取日平均皆可）', (row is None and errs) or (row and (row['m1b_yoy'], row['m2_yoy']) == (6.9, 7.02)),
              (rr['check'], rr['m1b'], rr['m2'], (rr.get('errors') or [''])[0][:60]))
        continue
    check(name + ' → 錯誤、不產生列', row is None and errs, (rr['check'], rr['m1b'], rr['m2'], (rr.get('errors') or [''])[0][:60]))
# 非日平均口徑：文字與表都是月底數、字樣「日平均」仍在 → 靠 EF15 數值核對
eop = release(m1s='5.40', m2s='6.20')
rr = P.release_record(eop, NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=EF15_NOV, ef17_bytes=EF17_NOV)
check('6h 數字為月底數（合 EF17）但印「日平均」，EF15 已含該月 → eop 錯誤', P.build_row([rr])[0] is None and rr['ef_check'].startswith('eop'), rr.get('ef_check'))
rr = P.release_record(eop, NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=EF15_NOV, ef17_bytes=None)
check('6i 同上、無 EF17 → mismatch 錯誤', P.build_row([rr])[0] is None and rr['ef_check'].startswith('mismatch'), rr.get('ef_check'))
rr = P.release_record(eop, NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read(), ef17_bytes=EF17_NOV)
row, errs = P.build_row([rr])
note('6j 殘餘風險：同上但 EF15 尚未含 2026-11（只記 log）', '寫表=%s ef_check=%s' % (row is not None, rr.get('ef_check')))
# 只有表（文字句無法解析）時不互核
tonly = release(mutate=lambda h: h.replace('M1B及M2年增率分別下降為6.90%及7.02%', 'M1B及M2年增率分別降至約七成', 1))
rr = P.release_record(tonly, NOVT, '2026-12-23', NOV_URL, tag='t', ef15_bytes=open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read())
note('6k 殘餘風險：文字句改寫無法解析→table_only（無互核）、EF15 未含該月', 'check=%s 寫表=%s' % (rr['check'], P.build_row([rr])[0] is not None))
# 兩支程式同一段：monthly 與 build 呼叫同一函式
bsrc = open(os.path.join(SCRIPTS, 'build_cbc_table.py'), encoding='utf-8').read()
check('6l monthly 與 build 都只經 cbc_parse.release_record／build_row 取值組列（無各自的 parse/choose 呼叫）',
      'P.release_record(' in MSRC and 'P.build_row(' in MSRC and 'P.release_record(' in bsrc and 'P.build_row(' in bsrc
      and 'P.parse(' not in MSRC + bsrc and 'P.choose(' not in MSRC + bsrc)

# monthly 全流程：不一致稿 → 不寫表、結束碼語意（errors 非空）
for nm, raw in (('6m', release(m1t='6.99')), ('6n', release(daily=False)), ('6o', eop)):
    w = make_work('w' + nm); before = open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
    site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: raw}, ef15=EF15_NOV, ef17=EF17_NOV)
    out, errs, exc = run_monthly('20261223')
    after = open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
    rc, bo = build(w, '--out', os.path.join(w, 'rebuild.csv'))
    check('%s monthly 全流程（%s）：errors 非空、現表逐位元組不變；build --out exit 3' % (nm, {'6m': '文字≠表', '6n': '無日平均', '6o': '月底數'}[nm]),
          exc is None and errs and before == after and rc == 3, (len(errs), errs[0][:70] if errs else '', rc))

# =========================================================================== 第 7 點：重建保留追加列、vintage
print('== 第 7 點／第 4 項 vintage')
w7 = make_work('w7')
site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release()}, ef15=EF15_NOV, ef17=EF17_NOV)
out, errs, exc = run_monthly('20261223')
nr = nov_row(w7)
check('7a monthly 追加 2026-11（6.9/7.02、公布日 2026-12-23、note 以 monthly_snapshot 20261223 開頭）、自動 --verify 通過',
      exc is None and not errs and len(nr) == 1 and nr[0]['m1b_yoy'] == '6.9' and nr[0]['m2_yoy'] == '7.02' and nr[0]['release_date'] == '2026-12-23'
      and nr[0]['note'].startswith('monthly_snapshot 20261223') and '重建核對' in out, nr[0] if nr else out[-300:])
csv7 = open(os.path.join(w7, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
rc, bo = build(w7)
check('7b 新版 build 預設模式（整檔重建）：exit 0、追加列保留、現表逐位元組不變', rc == 0 and open(os.path.join(w7, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == csv7, bo.strip().splitlines()[-1])
rc, bo = build(w7, '--verify'); check('7c --verify exit 0（233 列逐列相同）', rc == 0 and '233' in bo, bo.strip().splitlines()[-1])
rc, bo = build(w7, '--out', os.path.join(w7, 'rb.csv'))
check('7d --out 重建結果與追加後現表逐位元組相同', rc == 0 and open(os.path.join(w7, 'rb.csv'), 'rb').read() == csv7)
# 修改前程式（只讀 news/）確實會刪掉追加列 → 證明缺陷存在且新版已修
wb = os.path.join(WORK, 'w7_before'); shutil.rmtree(wb, ignore_errors=True); shutil.copytree(w7, wb, symlinks=True)
for p in glob.glob(os.path.join(BEFORE, '*.py')): shutil.copy(p, os.path.join(wb, 'scripts'))
rc, bo = build(wb, '--out', os.path.join(wb, 'rb.csv'))
nb = [l for l in open(os.path.join(wb, 'rb.csv'), encoding='utf-8') if l.startswith('2026-11')] if os.path.exists(os.path.join(wb, 'rb.csv')) else None
note('7e 對照：data08/before 版 build 重建是否含追加列', 'exit %d；含 2026-11 列=%s（DATA-08 版已讀 snapshots/）' % (rc, bool(nb)))
# 快照原始檔遺失 → 拒絕覆寫
w7x = os.path.join(WORK, 'w7_missing'); shutil.rmtree(w7x, ignore_errors=True); shutil.copytree(w7, w7x, symlinks=True)
os.remove(os.path.join(w7x, 'cbc/snapshots/20261223/cp-302-199999-aaaaa-1.html'))
before = open(os.path.join(w7x, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
rc, bo = build(w7x)
check('7f 追加列的快照原始檔遺失 → build exit 2 拒絕覆寫、現表不變', rc == 2 and open(os.path.join(w7x, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == before, rc)
rc, bo = build(w7x, '--verify'); check('7g 同上 --verify exit 4', rc == 4, rc)

# 第 4 項 vintage：日後更正稿不覆寫初值
point_to(w7)
site(inject=[('2026-12-28', '/tw/cp-302-199998-bbbbb-1.html', NOVT), ('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)],
     pages={COR_URL: release(m1s='6.95', m2s='7.05', rel='115年12月28日'), NOV_URL: release(m1s='6.95', m2s='7.05')}, ef15=EF15_NOV, ef17=EF17_NOV)
fk = F._curl_once
out, errs, exc = run_monthly('20261229')
nr2 = nov_row(w7)
check('4a 次月再跑：清單上有更正稿、原網址內容也被改 → 「已在表上，略過」、不請求、2026-11 列不變',
      nr2 == nr and not any('199998' in u or '199999' in u for u, _ in fk.calls) and '2026-11 已在表上' in out, (nr2[0]['m1b_yoy'], nr2[0]['m2_yoy']))
# 若有人把更正稿放進快照（不同日目錄）再整檔重建
d2 = os.path.join(w7, 'cbc/snapshots/20261229'); os.makedirs(d2, exist_ok=True)
open(os.path.join(d2, 'cp-302-199998-bbbbb-1.html'), 'wb').write(release(m1s='6.95', m2s='7.05', rel='115年12月28日'))
shutil.copy(os.path.join(SNAPD, 'EF15M01.csv'), d2)
csvb = open(os.path.join(w7, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
rc, bo = build(w7, '--out', os.path.join(w7, 'rb2.csv'))
r2 = [r for r in rows_of(os.path.join(w7, 'rb2.csv')) if r['data_month'] == '2026-11']
check('4b 更正稿（12-28、6.95/7.05）進入快照後重建：仍取最早公布 12-23 初值 6.9/7.02，更正值只列在 note',
      r2 and r2[0]['m1b_yoy'] == '6.9' and r2[0]['release_date'] == '2026-12-23' and '6.95' in r2[0]['note'], r2[0] if r2 else bo[-300:])
rc, bo = build(w7)
check('4c 同上預設模式：note 會變 → exit 2 拒絕覆寫、現表不變（初值列不被改寫）', rc == 2 and open(os.path.join(w7, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == csvb, rc)
# 原地改寫（同網址、同公布日、不同數字）在不同日快照 → 取最早快照
os.remove(os.path.join(d2, 'cp-302-199998-bbbbb-1.html'))   # 保留該日清單頁（monthly 每次都存）
open(os.path.join(d2, 'cp-302-199999-aaaaa-1.html'), 'wb').write(release(m1s='6.95', m2s='7.05'))
rc, bo = build(w7, '--out', os.path.join(w7, 'rb3.csv'))
r3 = [r for r in rows_of(os.path.join(w7, 'rb3.csv')) if r['data_month'] == '2026-11']
check('4d 原地改寫（同網址、同公布日）存在較晚快照 → 重建仍取最早快照（6.9/7.02）', r3 and r3[0]['m1b_yoy'] == '6.9' and r3[0]['m2_yoy'] == '7.02', r3[0] if r3 else bo[-200:])
shutil.rmtree(d2)
# 首次跑時清單同時有原稿與更正稿
w4 = make_work('w4')
site(inject=[('2026-12-28', '/tw/cp-302-199998-bbbbb-1.html', NOVT), ('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)],
     pages={COR_URL: release(m1s='6.95', m2s='7.05', rel='115年12月28日'), NOV_URL: release()})   # EF15 尚未含 2026-11
out, errs, exc = run_monthly('20261230')
nr4 = nov_row(w4)
check('4e 首跑時清單已有原稿＋更正稿 → 追加原稿初值 6.9/7.02（12-23），更正值列 note；--verify 通過',
      not errs and nr4 and nr4[0]['m1b_yoy'] == '6.9' and nr4[0]['release_date'] == '2026-12-23' and '6.95' in nr4[0]['note'], nr4[0]['note'] if nr4 else errs)
w4b = make_work('w4b')
site(inject=[('2026-12-28', '/tw/cp-302-199998-bbbbb-1.html', NOVT), ('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)],
     pages={COR_URL: release(m1s='6.95', m2s='7.05', rel='115年12月28日'), NOV_URL: release()}, ef15=EF15_NOV, ef17=EF17_NOV)
out, errs, exc = run_monthly('20261230')
note('4f 同上但 EF15 已含 2026-11（合原稿）：更正稿 EF15 核對不合 → 整月報錯不寫表（須人工裁定）', '寫表=%s；errors=%d' % (bool(nov_row(w4b)), len(errs)))

# =========================================================================== 第 8 點：白名單、停止主機、轉址、403/429
print('== 第 8 點／網路行為')
bad_links = [('2026-12-20', 'https://www.ndc.gov.tw/x.html', '116年1月金融情況'), ('2026-12-20', 'https://index.ndc.gov.tw/x.html', '116年2月金融情況'),
             ('2026-12-20', 'http://www.cbc.gov.tw/tw/cp-1.html', '116年3月金融情況'), ('2026-12-20', 'https://evil.example/cp-2.html', '116年4月金融情況'),
             ('2026-12-20', 'https://www.cbc.gov.tw@evil.example/cp-3.html', '116年5月金融情況'), ('2026-12-20', 'https://www.cbc.gov.tw:8443/cp-4.html', '116年6月金融情況'),
             ('2026-12-20', 'https://www.cbc.gov.tw.evil.example/cp-5.html', '116年7月金融情況'), ('2026-12-20', 'https://WWW.NDC.GOV.TW/cp-6.html', '116年8月金融情況')]
w8 = make_work('w8')
fk = site(inject=bad_links)
out, errs, exc = run_monthly('20261223')
hosts = set(fk.hosts())
check('8a 清單含 8 種非白名單／停止主機連結 → 0 次請求、各記「拒絕」', exc is None and hosts <= {'www.cbc.gov.tw', 'ws.ndc.gov.tw'} and out.count('拒絕（主機白名單）') >= 8 and not CURL_CALLS,
      (sorted(hosts), out.count('拒絕（主機白名單）')))
for nm, loc in (('8b', 'https://www.ndc.gov.tw/News.aspx'), ('8c', 'https://index.ndc.gov.tw/n/zh_tw'), ('8d', 'https://evil.example/x'), ('8e', 'http://www.cbc.gov.tw/x')):
    w = make_work('w' + nm)
    fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: ('302', b'', loc)}, ef15=EF15_NOV)
    out, errs, exc = run_monthly('20261223')
    lk = [json.loads(l) for l in open(os.path.join(w, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
    rej = [x for x in lk if x.get('result') == 'rejected_host']
    check('%s 轉址到 %s → 該主機 0 次請求、記 rejected_host、未寫表' % (nm, loc.split('/')[2]),
          exc is None and set(fk.hosts()) <= {'www.cbc.gov.tw', 'ws.ndc.gov.tw'} and rej and rej[-1].get('redirect_from') == NOV_URL and not nov_row(w), (len(rej), rej[-1]['reason'] if rej else ''))
# 兩跳：cbc → cbc → 停止主機
w = make_work('w8f'); mid = 'https://www.cbc.gov.tw/tw/mid.html'
fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: ('302', b'', mid), mid: ('301', b'', 'https://www.ndc.gov.tw/a')}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
check('8f 兩跳轉址（cbc→cbc→www.ndc.gov.tw）→ 第二跳不發、ndc 0 次', set(fk.hosts()) <= {'www.cbc.gov.tw', 'ws.ndc.gov.tw'} and [u for u, _ in fk.calls].count(mid) == 1, [u for u, _ in fk.calls if 'cbc' in u][-2:])
# 轉址過多
w = make_work('w8g'); loop = 'https://www.cbc.gov.tw/tw/loop.html'
fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: ('302', b'', loop), loop: ('302', b'', loop)}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
n_loop = [u for u, _ in fk.calls].count(loop)
check('8g 轉址迴圈 → 最多 3 跳後放棄（不無限重試）、未寫表', n_loop <= 3 and not nov_row(w), n_loop)
# 403 / 429 / 挑戰頁
for nm, url, resp, desc in (('8h', NOV_URL, ('403', b'Forbidden', ''), '新聞稿 403'), ('8i', EFURL + 'EF15M01.csv', ('429', b'Too Many', ''), 'EF15 429'),
                            ('8j', 'https://www.cbc.gov.tw/tw/lp-302-1-1-20.html', ('200', b'<html><title>Just a moment...</title>cf-chl</html>', ''), '清單頁挑戰頁'),
                            ('8k', NDC_LIST_URL, ('403', b'Forbidden', ''), '國發會清單 403')):
    w = make_work('w' + nm)
    fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release(), url: resp}, ef15=EF15_NOV)
    out, errs, exc = run_monthly('20261223')
    urls = [u for u, _ in fk.calls]
    host = url.split('/')[2]
    i = urls.index(url)
    after = [u for u in urls[i + 1:] if u.split('/')[2] == host]
    st = json.load(open(os.path.join(w, 'scripts/.stopped_hosts.json')))
    check('%s %s → 該站停止（之後同主機 0 次請求、同網址只請求 1 次、寫入 .stopped_hosts.json）' % (nm, desc),
          exc is None and not after and urls.count(url) == 1 and host in st, (len(after), urls.count(url), list(st)))
    fk2 = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release()}, ef15=EF15_NOV)
    out2, errs2, exc2 = run_monthly('20261224')
    check('%s′ 被擋後下次再跑：該主機 0 次請求（不重試、不繞過）' % nm, exc2 is None and host not in set(fk2.hosts()), sorted(set(fk2.hosts())))
# 非 403/429 的失敗（EF15 回 404／500）
for nm, code in (('8l', '404'), ('8m', '500')):
    w = make_work('w' + nm)
    fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release(), EFURL + 'EF15M01.csv': (code, b'<html>error page</html>', '')})
    out, errs, exc = run_monthly('20261223')
    urls = [u for u, _ in fk.calls]
    logf = os.path.join(w, 'snapshots/monthly_snapshot_log.txt')
    check('%s EF15 回 %s：不重試（EF15 只請求 1 次）' % (nm, code), urls.count(EFURL + 'EF15M01.csv') == 1)
    check('%s′ EF15 回 %s：依設計應「只記 log」並照常處理新聞稿（不應當掉）' % (nm, code), exc is None and len(nov_row(w)) == 1,
          '例外=%r；2026-11 寫表=%s；log 檔存在=%s' % (exc, bool(nov_row(w)), os.path.exists(logf)))

# EF15 回 200 但內容是 HTML（維護頁）
w = make_work('w8r')
fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release(), EFURL + 'EF15M01.csv': ('200', '<html>系統維護中</html>'.encode(), '')})
out, errs, exc = run_monthly('20261223')
cached = os.path.exists(os.path.join(w, 'cbc/snapshots/20261223/EF15M01.csv'))
fk2 = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release()}, ef15=EF15_NOV)
out2, errs2, exc2 = run_monthly('20261223')
rc, bo = build(w, '--verify')
check('8r EF15 回 200 但為 HTML 維護頁：不應當掉、應只記 log 照常寫表',
      exc is None and len(nov_row(w)) == 1,
      '例外=%r；維護頁已存成快照 EF15M01.csv=%s；同日重跑（網站已恢復）例外=%r、寫表=%s；build --verify exit %d（%s）'
      % (exc, cached, exc2, bool(nov_row(w)), rc, (bo.strip().splitlines() or [''])[-1][:80]))

# 間隔（正式 GAP）與不並行：monthly 單程序
print('== 間隔／不並行')
check('8n fetchlib.GAP（模組原值）≥3.2；monthly 啟動時 assert', REAL_GAP >= 3.2 and 'assert F.GAP >= 3.2' in MSRC, REAL_GAP)
w = make_work('w8o'); F.GAP = REAL_GAP
fk = site(inject=[('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)], pages={NOV_URL: release()}, ef15=EF15_NOV)
t0 = time.time(); out, errs, exc = run_monthly('20261223'); el = time.time() - t0
lk = [json.loads(l) for l in open(os.path.join(w, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
gl = [x['gap_prev_start_s'] for x in lk if x.get('result') == 'request' and x.get('gap_prev_start_s')]
st = [x['start_ts'] for x in lk if x.get('result') == 'request']
check('8o monthly 全流程（正式 GAP）%d 次請求，fetchlib 記錄之相鄰開始間隔最小 %.3f 秒 ≥3.2；請求逐一、無重疊' % (len(lk), min(gl)),
      len(gl) >= 5 and min(gl) >= 3.2 and nov_row(w) and all(a['end_ts'] <= b['start_ts'] for a, b in zip(lk, lk[1:])), round(el, 1))
ts = [t for _, t in fk.calls]; gaps = [b - a for a, b in zip(ts, ts[1:])]
note('8o′ 以假 curl 被呼叫時刻量的間隔', '最小 %.4f 秒（行程啟動抖動約毫秒；規則 ≥3 秒、程式 3.2 留 0.2 秒餘裕）' % min(gaps))
# 跨程序：兩程序同時抓，間隔仍 ≥3.2、無重疊
def worker(base, k, q):
    point_to(base); F.GAP = REAL_GAP
    def slow(url, tmp):
        t = time.time(); time.sleep(0.8); open(tmp, 'wb').write(b'x'); q.put((os.getpid(), t, time.time())); return '200', 'text/plain', '', 0, ''
    F._curl_once = slow
    for i in range(3): F.fetch('https://www.cbc.gov.tw/tw/p%d_%d.html' % (k, i), 'cbc', 'mp/%d_%d' % (k, i), save=False)
w = make_work('w8p'); q = multiprocessing.get_context('fork').Queue()
ps = [multiprocessing.get_context('fork').Process(target=worker, args=(w, k, q)) for k in range(2)]
[p.start() for p in ps]; [p.join() for p in ps]
ev = sorted([q.get() for _ in range(6)], key=lambda x: x[1])
gaps = [b[1] - a[1] for a, b in zip(ev, ev[1:])]; overlap = any(b[1] < a[2] for a, b in zip(ev, ev[1:]))
lk = [json.loads(l) for l in open(os.path.join(w, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
gl = [x['gap_prev_start_s'] for x in lk if x.get('gap_prev_start_s')]
check('8p 兩程序並發 6 次請求：fetchlib 記錄之相鄰開始間隔最小 %.3f ≥3.2；假 curl 執行期間無重疊（跨程序鎖整段持有）' % min(gl),
      len(gl) == 5 and min(gl) >= 3.2 and not overlap and len({e[0] for e in ev}) == 2 and all(a['end_ts'] <= b['start_ts'] for a, b in zip(lk, lk[1:])))
note('8p′ 以假 curl 被呼叫時刻量的跨程序間隔', '最小 %.3f 秒（鎖內記錄開始時刻到實際發出之間的排程延遲；仍 ≥3 秒規則）' % min(gaps))
F.GAP = 0.0
allsrc = ''.join(open(p, encoding='utf-8').read() for p in [os.path.join(SCRIPTS, x) for x in ('monthly_snapshot.py', 'build_cbc_table.py', 'cbc_parse.py', 'cbc_fetch_releases.py', 'fetchlib.py')])
check('8q 靜態：無 thread／asyncio／multiprocessing／concurrent；curl 無 -L、無 --retry；無 sleep 後重試迴圈',
      not re.search(r'import\s+(threading|asyncio|multiprocessing|concurrent)|ThreadPool|--retry|\'-L\'|"-L"|requests\.|urllib\.request', allsrc))

# =========================================================================== 第 9 點：國發會同期兩份
print('== 第 9 點')
ndc_rows = list(csv.reader(open(os.path.join(REAL, 'ndc/snapshots/20261206/31564_monthly_list.csv'), encoding='utf-8-sig')))
dup = sorted({r[1] for r in ndc_rows[1:] if [x[1] for x in ndc_rows[1:]].count(r[1]) == 2})
w = make_work('w9a', drop_pdf=('202502_1.pdf', '202502_2.pdf'))
before = rows_of(os.path.join(w, 'ndc_signal_vintage.csv'))
fk = site(); out, errs, exc = run_monthly('20261223')
after = rows_of(os.path.join(w, 'ndc_signal_vintage.csv'))
new = [r['data_month'] for r in after[len(before):]]
check('9a 同期（202502）兩份都未抓 → 兩份都抓（_1、_2）、兩個資料月都追加', exc is None and os.path.exists(os.path.join(w, 'ndc/monthly_pdf/202502_1.pdf')) and
      os.path.exists(os.path.join(w, 'ndc/monthly_pdf/202502_2.pdf')) and len(new) == 2, (dup, new))
w = make_work('w9b', drop_pdf=('202502_2.pdf',))
before = rows_of(os.path.join(w, 'ndc_signal_vintage.csv'))
fk = site(); out, errs, exc = run_monthly('20261223')
after = rows_of(os.path.join(w, 'ndc_signal_vintage.csv'))
check('9b 同期第 1 份已抓、第 2 份未抓 → 抓第 2 份存 202502_2.pdf、追加 1 個資料月（不因「同期號已有檔」略過）',
      os.path.exists(os.path.join(w, 'ndc/monthly_pdf/202502_2.pdf')) and len(after) - len(before) == 1, [r['data_month'] for r in after[len(before):]])
# 截斷：兩份同期剛好跨在上限邊界
for nm, drop in (('9c', ('202502_1.pdf', '202502_2.pdf', '202503_1.pdf', '202504_1.pdf', '202505_1.pdf', '202506_1.pdf', '202507_1.pdf')),
                 ('9d', ('202403_1.pdf', '202403_2.pdf', '202502_1.pdf', '202502_2.pdf', '202503_1.pdf', '202504_1.pdf', '202505_1.pdf')),
                 ('9e', ('202502_1.pdf', '202502_2.pdf', '202503_1.pdf', '202504_1.pdf', '202505_1.pdf', '202506_1.pdf'))):
    w = make_work('w' + nm, drop_pdf=drop)
    fk = site(); out, errs, exc = run_monthly('20261223')
    got = sorted(os.path.basename(p) for p in glob.glob(os.path.join(w, 'ndc/monthly_pdf/*.pdf')) if not os.path.islink(p))
    pers = {}
    for d in drop: pers.setdefault(d[:6], []).append(d)
    split = [p for p, fs in pers.items() if 0 < sum(1 for g in got if g.startswith(p)) < len(fs)]
    check('%s 未抓 %d 份（上限 %d）：無任何一期被拆開抓一半' % (nm, len(drop), M.MAX_NEW_PDF), not split and len(got) <= M.MAX_NEW_PDF, got)

# =========================================================================== 第 2 項：離線重建 232 列逐位元組相同
print('== 全表離線重建')
before_csv = os.path.join(BEFORE, 'cbc_m1b_m2_vintage.csv')
check('R0 before/ 的整理表 sha＝現表 sha（a29a0076…）', sha(before_csv) == sha(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv')) == 'a29a0076eb627139f9a4800ed4813502d2c5904202b124ee5060657610d75b4e')
wr = make_work('wR')
rc, bo = build(wr, '--out', os.path.join(wr, 'new.csv'))
nb = open(os.path.join(wr, 'new.csv'), 'rb').read()
check('R1 新版程式由 cbc/news/＋cbc/snapshots/ 整檔重建：exit 0、232 列、與修改前現表逐位元組相同', rc == 0 and nb == open(before_csv, 'rb').read()
      and len(rows_of(os.path.join(wr, 'new.csv'))) == 232, hashlib.sha256(nb).hexdigest())
wrb = make_work('wRb', scripts_from=BEFORE)
rc2, bo2 = build(wrb, '--out', os.path.join(wrb, 'old.csv'))
check('R2 修改前程式（before/）重建結果＝新版重建結果', rc2 == 0 and open(os.path.join(wrb, 'old.csv'), 'rb').read() == nb)
rc, bo = build(wr, '--verify'); check('R3 新版 --verify 對現表 exit 0', rc == 0, bo.strip().splitlines()[-1])
rc, bo = build(wr, '--check'); check('R4 新版 --check：exit 0、不寫現表', rc == 0 and sha(os.path.join(wr, 'cbc_m1b_m2_vintage.csv')) == sha(before_csv), bo.strip().splitlines()[-1])
pn = json.load(open(os.path.join(wr, 'new.csv.problems.json'), encoding='utf-8')); po = json.load(open(os.path.join(BEFORE, 'cbc_parse_problems.json'), encoding='utf-8'))
check('R5 problems：新版與原檔同筆數、同資料月；差異只有 adjudicated 欄', len(pn) == len(po) and [x['data_month'] for x in pn] == [x['data_month'] for x in po]
      and all({k: v for k, v in a.items() if k != 'adjudicated'} == b for a, b in zip(pn, po)), [(x['data_month'], x.get('adjudicated')) for x in pn])

# =========================================================================== 第 3 項：C4-B 欄位可照字面計算
print('== C4-B 欄位')
T = rows_of(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'))
dms = [r['data_month'] for r in T]
def nxt(m): y, mo = map(int, m.split('-')); return '%04d-%02d' % (y + mo // 12, mo % 12 + 1)
cont = all(nxt(a) == b for a, b in zip(dms, dms[1:]))
check('C1 欄位 data_month、release_date、m1b_yoy、m2_yoy、口徑、source_url、source_file_sha256 齊全；資料月 2007-07～2026-10 連續無重複',
      list(T[0].keys())[:7] == ['data_month', 'release_date', 'm1b_yoy', 'm2_yoy', '口徑', 'source_url', 'source_file_sha256'] and cont and len(set(dms)) == len(dms) == 232, (dms[0], dms[-1]))
D = decimal.Decimal
dec_ok = all(re.fullmatch(r'-?\d+(\.\d{1,2})?', r[k]) for r in T for k in ('m1b_yoy', 'm2_yoy'))
check('C2 年增率字串皆為 ≤2 位小數十進位（可直接 Decimal，不經浮點；R-02）', dec_ok)
check('C3 口徑全為「日平均」（R-01）', all(r['口徑'] == '日平均' for r in T))
rd_ok = all(re.fullmatch(r'\d{4}-\d{2}-\d{2}', r['release_date']) and r['release_date'] > r['data_month'] + '-31' for r in T)
check('C4 release_date 皆為 ISO 日期且晚於資料月（R-05 可做「嚴格早於 x」比較）', rd_ok)
# 照字面算一次 gap/margin（只為確認可算；不報數值）
g = {r['data_month']: D(r['m1b_yoy']) - D(r['m2_yoy']) for r in T}
mg = {dms[i]: g[dms[i]] - g[dms[i - 3]] for i in range(3, len(dms))}
check('C5 gap＝M1B−M2、margin＝gap(L)−gap(L−3) 以 Decimal 精確計算，%d 個 L 月可算；首個 F 段執行（L＝2026-11、L−3＝2026-08）所需 2026-08 列在表' % len(mg),
      len(mg) == 229 and '2026-08' in g and all(x == x.quantize(D('0.01')) for x in mg.values()))
dl = [(r['data_month'], r['release_date']) for r in T]
note('C6 公布延遲（release_date − 資料月末）', '最晚公布日相對資料月 = M+%d' % max((int(rd[:4]) * 12 + int(rd[5:7])) - (int(dm[:4]) * 12 + int(dm[5:7])) for dm, rd in dl))
check('C7 每列 note 無「清單日期」差異（公布日＝清單日；或有則列出）', all('清單日期' not in r['note'] for r in T), sum('清單日期' in r['note'] for r in T))

# =========================================================================== 收尾
print('== 真實資料夾未變')
check('Z1 真實 csv／json／scripts sha 全未變、未新增快照目錄、未呼叫 curl',
      all(sha(p) == s for p, s in REAL_STATE.items()) and sorted(os.listdir(os.path.join(REAL, 'cbc/snapshots'))) == REAL_SNAPDIRS and not CURL_CALLS
      and (sha(LOCKLOG_REAL) if os.path.exists(LOCKLOG_REAL) else None) == LOCKLOG_SHA0)
n = len(RES); f = [x for x, ok in RES if not ok]
print('\n合計 %d 項，PASS %d，FAIL %d %s' % (n, n - len(f), len(f), f))
