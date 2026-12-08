# CBC-FIX 不連網單元測試（MON-50 勘誤五～九）。以既有 cbc/news/、cbc/snapshots/20261206/、ndc/ 存檔模擬網站。
# 用法：python3 -I -B cbc_fix_test.py <raw/ext_macro_vintage> <scratch 工作目錄> <修改前程式目錄 before/>
# 安全：真實資料夾只讀（只用 --out 寫到 scratch）；所有 monthly 執行都在 scratch 工作複本；proxy 指向不存在的埠，且攔截 curl。
import sys, os, shutil, csv, json, hashlib, glob, subprocess, re, io
REAL = os.path.abspath(sys.argv[1]); WORK = os.path.abspath(sys.argv[2]); BEFORE = os.path.abspath(sys.argv[3])
SCRIPTS = os.path.join(REAL, 'scripts')
for k in ('https_proxy', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY'): os.environ[k] = 'http://127.0.0.1:9'
RESULTS = []
def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + (('  ' + str(detail)) if detail else ''), flush=True)
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
def rows_of(p): return list(csv.DictReader(open(p, encoding='utf-8', newline='')))

REAL_SHA_BEFORE = {p: sha(p) for p in glob.glob(os.path.join(REAL, '*.csv')) + glob.glob(os.path.join(REAL, '*.json'))}

sys.path.insert(0, SCRIPTS)
import fetchlib as F
import cbc_parse as P
import monthly_snapshot as M
_real_run = subprocess.run
def guarded_run(cmd, *a, **k):
    if cmd and os.path.basename(str(cmd[0])) == 'curl': raise RuntimeError('測試中不得呼叫 curl')
    return _real_run(cmd, *a, **k)
F.subprocess.run = guarded_run

def point_to(base):
    F.BASE = base; F.SCRIPTS = os.path.join(base, 'scripts'); F.STAMP = os.path.join(F.SCRIPTS, '.last_request')
    F.LOCKFILE = os.path.join(F.SCRIPTS, '.fetch.lock'); F.LOCKLOG = os.path.join(F.SCRIPTS, 'request_lock_log.jsonl')
    F.STOPFILE = os.path.join(F.SCRIPTS, '.stopped_hosts.json')
F.GAP = 0.0   # 假網站不需間隔（正式值另測）

class Fake:
    def __init__(self): self.map = {}; self.calls = []
    def add(self, url, body, code='200'): self.map[url] = (code, body)
    def __call__(self, url, tmp):
        self.calls.append(url)
        if url not in self.map: open(tmp, 'wb').write(b'not found'); return '404', 'text/html', '', 0, ''
        code, body = self.map[url]
        open(tmp, 'wb').write(body); return code, 'text/html', '', 0, ''

LISTRX = M.LISTRX
SNAPD = os.path.join(REAL, 'cbc/snapshots/20261206')
NEWS = os.path.join(REAL, 'cbc/news')
EFURL = 'https://www.cbc.gov.tw/public/data/OpenData/經研處/'
OCT = 'cp-302-195215-0cac3-1.html'     # 民國115年10月金融情況（2026-10）
ndc_list_url = re.findall(r"'(https://ws\.ndc\.gov\.tw/Download\.ashx\?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYy[^']*)'", open(os.path.join(SCRIPTS, 'monthly_snapshot.py'), encoding='utf-8').read())[0]
ndc_press_url = re.findall(r"'(https://ws\.ndc\.gov\.tw/Download\.ashx\?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4[^']*)'", open(os.path.join(SCRIPTS, 'monthly_snapshot.py'), encoding='utf-8').read())[0]

def make_work(name, drop_cbc=(), drop_news=(), drop_pdf=()):
    w = os.path.join(WORK, name)
    if os.path.exists(w): shutil.rmtree(w)
    os.makedirs(w)
    shutil.copytree(os.path.join(REAL, 'cbc'), os.path.join(w, 'cbc'), ignore=shutil.ignore_patterns('list', 'probe', 'attach'))
    for fn in drop_news:
        for suf in ('', '.sha256', '.fetched_at'): os.remove(os.path.join(w, 'cbc/news', fn + suf))
    os.makedirs(os.path.join(w, 'scripts')); [shutil.copy(p, os.path.join(w, 'scripts')) for p in glob.glob(os.path.join(SCRIPTS, '*.py'))]
    os.makedirs(os.path.join(w, 'ndc/monthly_pdf'))
    drop_sha = set()
    for p in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*')):
        if any(os.path.basename(p).startswith(x) for x in drop_pdf):
            if p.endswith('.pdf'): drop_sha.add(sha(p))
            continue
        os.symlink(p, os.path.join(w, 'ndc/monthly_pdf', os.path.basename(p)))
    def copy_csv(src, dst, keep):
        lines = open(src, 'rb').read().split(b'\r\n')
        open(dst, 'wb').write(b'\r\n'.join([lines[0]] + [l for l in lines[1:] if l and keep(l)]) + b'\r\n')
    copy_csv(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'), os.path.join(w, 'cbc_m1b_m2_vintage.csv'), lambda l: l.split(b',')[0].decode() not in drop_cbc)
    copy_csv(os.path.join(REAL, 'ndc_signal_vintage.csv'), os.path.join(w, 'ndc_signal_vintage.csv'), lambda l: l.split(b',')[-1].decode() not in drop_sha)
    shutil.copy(os.path.join(REAL, 'cbc_parse_problems.json'), w)
    point_to(w)
    return w

def site(news_override=None, ef_swap=False, extra_list_links=(), ndc_extra_rows=(), override=None):
    fk = Fake()
    for pg in (1, 2, 3):
        b = open(os.path.join(SNAPD, 'lp-302-1-%d-20.html' % pg), 'rb').read()
        if pg == 1 and extra_list_links:
            b = b.replace(b'<time>', b''.join(b'<time>2026-12-23</time><a href="%s" title="\xe6\xb0\x91\xe5\x9c\x8b115\xe5\xb9\xb411\xe6\x9c\x88\xe9\x87\x91\xe8\x9e\x8d\xe6\x83\x85\xe6\xb3\x81">x</a>' % u.encode() for u in extra_list_links) + b'<time>', 1)
        fk.add('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, b)
        for d, h, t in LISTRX.findall(b.decode('utf-8', 'replace')):
            fn = os.path.basename(h)
            if os.path.exists(os.path.join(NEWS, fn)):
                body = open(os.path.join(NEWS, fn), 'rb').read()
                if news_override and fn in news_override: body = news_override[fn]
                fk.add(h if h.startswith('http') else 'https://www.cbc.gov.tw' + h, body)
    e15, e17 = open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read(), open(os.path.join(SNAPD, 'EF17M01.csv'), 'rb').read()
    fk.add(EFURL + 'EF15M01.csv', e17 if ef_swap else e15); fk.add(EFURL + 'EF17M01.csv', e15 if ef_swap else e17)
    lst = open(os.path.join(REAL, 'ndc/snapshots/20261206/31564_monthly_list.csv'), 'rb').read()
    if ndc_extra_rows: lst = lst.rstrip(b'\r\n') + b'\r\n' + b''.join(('台灣景氣指標,202512,國發會經濟處,每月,%s\r\n' % u).encode() for u in ndc_extra_rows)
    fk.add(ndc_list_url, lst)
    fk.add(ndc_press_url, open(os.path.join(REAL, 'ndc/snapshots/20261206/27543_press_list.csv'), 'rb').read())
    for r in list(csv.reader(lst.decode('utf-8-sig').splitlines()))[1:]:
        if len(r) >= 5 and r[4].startswith('https://ws.ndc.gov.tw'):
            for fa in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*.pdf.fetched_at')):
                if open(fa, encoding='utf-8').read().strip().split('\t', 1)[-1] == r[4]:
                    fk.add(r[4], open(fa[:-len('.fetched_at')], 'rb').read())
    for u, v in (override or {}).items(): fk.add(u, v[1], v[0])
    F._curl_once = fk
    return fk

def build(base, *extra):
    cp = _real_run([sys.executable, '-I', '-B', os.path.join(base, 'scripts', 'build_cbc_table.py'), base] + list(extra), capture_output=True, text=True)
    return cp.returncode, cp.stdout + cp.stderr

orig_rows = rows_of(os.path.join(BEFORE, 'cbc_m1b_m2_vintage.csv'))
orig_by = {r['data_month']: r for r in orig_rows}

# =============== 勘誤五：EF15＝日平均、EF17＝月底數
print('== 勘誤五')
txt = {fn: open(os.path.join(SCRIPTS, fn), encoding='utf-8').read() for fn in ('monthly_snapshot.py', 'build_cbc_table.py', 'cbc_parse.py', 'cbc_fetch_releases.py')}
wrong = re.compile(r'EF15M01?(?:）|\))?[＝=（(:：\s]*(?:是)?(?:月底|期底)|EF17M01?(?:）|\))?[＝=（(:：\s]*(?:是)?日平均')
check('5a 四支程式無「EF15＝月底／EF17＝日平均」寫法', not any(wrong.search(t) for t in txt.values()),
      [fn for fn, t in txt.items() if wrong.search(t)])
hdr = txt['monthly_snapshot.py'].split('import sys')[0]
check('5b monthly_snapshot 檔頭明寫 EF15M01（日平均）、EF17M01（月底數）', 'EF15M01（日平均）' in hdr and 'EF17M01（月底數）' in hdr)
check('5c 第 2 節註解 EF15M01＝日平均、EF17M01＝月底數', 'EF15M01＝日平均、EF17M01＝月底數' in txt['monthly_snapshot.py'])
e15, e17 = open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read(), open(os.path.join(SNAPD, 'EF17M01.csv'), 'rb').read()
r10 = orig_by['2026-10']
st, det = P.ef_check('2026-10', float(r10['m1b_yoy']), float(r10['m2_yoy']), e15, e17)
check('5d 資料佐證：新聞稿 2026-10 初值 7.08/7.11 合同日 EF15、不合 EF17', st == 'ok' and P.ef_yoy(e17)['2026-10'][0] < 6.1, det)
st2, det2 = P.ef_check('2026-10', float(r10['m1b_yoy']), float(r10['m2_yoy']), e17, e15)
check('5e EF15／EF17 對調時判為「月底數」錯誤', st2 == 'eop', det2)

# =============== 勘誤六：優先序統一、互核報錯、日平均檢查
print('== 勘誤六')
src_m = txt['monthly_snapshot.py']; src_b = txt['build_cbc_table.py']
check('6a 兩支程式都只透過 cbc_parse.release_record()／build_row() 取值組列（不再各自實作）',
      'P.release_record(' in src_m and 'P.build_row(' in src_m and 'P.release_record(' in src_b and 'P.build_row(' in src_b
      and 'P.choose(' not in src_m and 'P.choose(' not in src_b)
o = {'m1b_yoy_sentence': 1.0, 'm2_yoy_sentence': 2.0, 'mentions_daily_avg': True}
check('6b 只有文字 → 取文字', P.choose(o)['m1b'] == 1.0 and P.choose(o)['check'] == 'sentence_only' and not P.choose(o)['errors'])
o = {'m1b_yoy_table': 3.0, 'm2_yoy_table': 4.0, 'mentions_daily_avg': True}
check('6c 只有表 → 取表', P.choose(o)['m2'] == 4.0 and P.choose(o)['check'] == 'table_only' and not P.choose(o)['errors'])
o = {'m1b_yoy_sentence': 1.0, 'm2_yoy_sentence': 2.0, 'm1b_yoy_table': 1.0, 'm2_yoy_table': 2.5, 'mentions_daily_avg': True}
check('6d 文字≠表 → 錯誤', P.choose(o)['check'] == 'MISMATCH' and P.choose(o)['errors'])
raw11 = open(os.path.join(NEWS, 'cp-302-38265-D9C84-1.html'), 'rb').read()
rec11 = P.release_record(raw11, '民國100年1月金融情況', '2011-02-25', 'u')
check('6e 2011-01（文字 5.59／表 5.5）已人工裁定（sha 釘住）→ 取文字、無錯誤', rec11['m2'] == 5.59 and not rec11.get('errors') and rec11['adjudicated'] == 'sentence')
rec11b = P.release_record(raw11 + b' ', '民國100年1月金融情況', '2011-02-25', 'u')
check('6f 同內容但 sha 不同（未裁定）→ 錯誤', bool(rec11b.get('errors')), rec11b.get('errors'))
raw10 = open(os.path.join(NEWS, OCT), 'rb').read()
bad10 = raw10.replace('7.11%'.encode(), '7.31%'.encode(), 1)
rb = P.release_record(bad10, '民國115年10月金融情況', '2026-11-23', 'u')
check('6g 2026-10 新聞稿改文字 M2 → 文字≠表 → 錯誤、build_row 不產生列', rb.get('errors') and P.build_row([rb])[0] is None, rb.get('errors'))
nod = raw10.replace('日平均'.encode(), b'')
rn = P.release_record(nod, '民國115年10月金融情況', '2026-11-23', 'u')
check('6h 去掉「日平均」字樣 → 錯誤（不再以「未確認」寫入）', rn.get('errors') and P.build_row([rn])[0] is None)
_tt = {r['href'].split('/')[-1]: r['title'] for r in csv.DictReader(open(os.path.join(REAL, 'cbc/cbc_news_index.csv'), encoding='utf-8')) if r['href']}
_fs = [f for f in glob.glob(os.path.join(NEWS, '*.html')) if not _tt.get(os.path.basename(f), '').startswith('提前發布')]
check('6i news/ 全部 %d 則金融情況新聞稿（排除 1 則「提前發布」說明稿）：「日平均」字樣檢查全過' % len(_fs),
      len(_fs) == 233 and all(P.parse(open(f, 'rb').read().decode('utf-8', 'replace'))[0].get('mentions_daily_avg') for f in _fs))
# monthly 正常月：2026-10 從表與 news/ 拿掉 → monthly 追加，除 note 外逐欄等於原表；EF15 核對 ok；build --verify 通過
w = make_work('t6_ok', drop_cbc=('2026-10',), drop_news=(OCT,))
fk = site()
log = M.run(today='20261223')
new = {r['data_month']: r for r in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv'))}
r = new.get('2026-10')
check('6j monthly 追加 2026-10：數值／公布日／口徑／來源／sha 與原表相同', r and all(r[k] == orig_by['2026-10'][k] for k in r if k != 'note'), r)
check('6k monthly 追加列 note＝「monthly_snapshot 20261223」', r and r['note'] == 'monthly_snapshot 20261223', r and r['note'])
check('6l monthly 以同日 EF15 核對口徑 ok', any('EF15 核對 ok' in x for x in log), [x for x in log if 'EF15' in x])
check('6m monthly 追加後自動 build --verify 通過、無錯誤', any(x.startswith('重建核對： --verify') for x in log) and not M.run.errors, M.run.errors)
check('6n 其他 231 列逐位元組不變', open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read().startswith(
      b''.join(l + b'\r\n' for l in open(os.path.join(BEFORE, 'cbc_m1b_m2_vintage.csv'), 'rb').read().split(b'\r\n')[:-2])))
# monthly 文字≠表 → 不追加、結束碼錯誤
w = make_work('t6_mis', drop_cbc=('2026-10',), drop_news=(OCT,))
site(news_override={OCT: bad10}); M.run(today='20261223')
check('6o monthly：文字≠表 → 不追加、run.errors 記錄', '2026-10' not in {r['data_month'] for r in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv'))}
      and any('不一致' in e for e in M.run.errors), M.run.errors[:1])
w = make_work('t6_nod', drop_cbc=('2026-10',), drop_news=(OCT,))
site(news_override={OCT: nod}); M.run(today='20261223')
check('6p monthly：未見「日平均」→ 不追加、報錯', '2026-10' not in {r['data_month'] for r in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv'))}
      and any('日平均' in e for e in M.run.errors))
w = make_work('t6_eop', drop_cbc=('2026-10',), drop_news=(OCT,))
site(ef_swap=True); M.run(today='20261223')
check('6q monthly：初值合 EF17（月底數）不合 EF15 → 不追加、報錯', '2026-10' not in {r['data_month'] for r in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv'))}
      and any('月底數' in e for e in M.run.errors), M.run.errors[:1])
rc, out = build(w)
check('6r build 對同一份快照也報錯（exit 3），兩邊一致', rc == 3 and '月底數' in out, rc)
# 子程序結束碼
check('6s monthly 主程式有錯誤時 exit 1（原始碼）', "sys.exit(1)" in src_m and 'run.errors' in src_m)

# =============== 勘誤七：重建讀 snapshots/、不刪追加列
print('== 勘誤七')
w = make_work('t7', drop_cbc=('2026-10',), drop_news=(OCT,))
site(); M.run(today='20261223')
before7 = open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
rc, out = build(w)
after7 = open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
check('7a 追加後整檔重建（預設寫回模式）：exit 0、2026-10 追加列保留', rc == 0 and b'monthly_snapshot 20261223' in after7 and
      {r['data_month'] for r in csv.DictReader(io.StringIO(after7.decode()))} == {r['data_month'] for r in csv.DictReader(io.StringIO(before7.decode()))}, out[-300:])
rc, out = build(w, '--verify')
check('7b build --verify：重建＝現表', rc == 0, out[-200:])
shutil.move(os.path.join(w, 'cbc/snapshots/20261223'), os.path.join(WORK, 't7_hidden'))
rc, out = build(w)
check('7c 快照不見時（只剩 news/）→ 拒絕覆寫 exit 2、現表不變、2026-10 未刪', rc == 2 and open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == after7, rc)
rc, out = build(w, '--verify')
check('7d 同情境 --verify → exit 4', rc == 4, rc)
shutil.move(os.path.join(WORK, 't7_hidden'), os.path.join(w, 'cbc/snapshots/20261223'))
# 同一檔在兩個快照日：tag 用最早日期，兩邊一致
w = make_work('t7_twoday', drop_cbc=('2026-10',), drop_news=(OCT,))
os.makedirs(os.path.join(w, 'cbc/snapshots/20261222')); shutil.copy(os.path.join(NEWS, OCT), os.path.join(w, 'cbc/snapshots/20261222', OCT))
for pg in (1, 2, 3): shutil.copy(os.path.join(SNAPD, 'lp-302-1-%d-20.html' % pg), os.path.join(w, 'cbc/snapshots/20261222'))
site(); M.run(today='20261223')
r = {x['data_month']: x for x in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv'))}.get('2026-10')
check('7e 同檔已在較早快照 → note 用最早日期、verify 通過', r and r['note'] == 'monthly_snapshot 20261222' and not M.run.errors, (r and r['note'], M.run.errors))

# =============== 勘誤八：主機白名單與停止主機
print('== 勘誤八')
check('8a 白名單＝www.cbc.gov.tw、ws.ndc.gov.tw；停止主機含 www.ndc.gov.tw、index.ndc.gov.tw',
      M.ALLOWED_HOSTS == ('www.cbc.gov.tw', 'ws.ndc.gov.tw') and set(M.STOP_HOSTS) == {'www.ndc.gov.tw', 'index.ndc.gov.tw'}
      and tuple(F.ALLOWED_HOSTS) == M.ALLOWED_HOSTS and set(M.STOP_HOSTS) <= set(F.KNOWN_BLOCKED))
cases = {'https://www.cbc.gov.tw/x': True, 'https://ws.ndc.gov.tw/x': True, 'https://www.ndc.gov.tw/x': False, 'https://index.ndc.gov.tw/x': False,
         'https://evil.example.com/x': False, 'http://www.cbc.gov.tw/x': False, 'https://data.gov.tw/x': False}
check('8b host_ok／fetchlib.check_url 判定', all(M.host_ok(u)[0] == v and F.check_url(u)[0] == v for u, v in cases.items()),
      {u: (M.host_ok(u)[0], F.check_url(u)[0]) for u in cases})
check('8c 停止主機的拒絕原因寫明「停止主機」', '停止主機' in M.host_ok('https://index.ndc.gov.tw/a')[1])
w = make_work('t8')
bad_links = ['https://www.ndc.gov.tw/a.html', 'https://index.ndc.gov.tw/b.html', 'https://evil.example.com/c.html', 'http://www.cbc.gov.tw/d.html']
fk = site(extra_list_links=bad_links, ndc_extra_rows=['https://index.ndc.gov.tw/x.pdf', 'https://www.ndc.gov.tw/y.pdf'])
log = M.run(today='20261223')
hosts = {re.match(r'https?://([^/]+)', u).group(1) for u in fk.calls}
check('8d 清單內 4 個站外／停止主機連結＋國發會清單 2 個停止主機 PDF：0 次請求', hosts <= {'www.cbc.gov.tw', 'ws.ndc.gov.tw'} and
      not any(u in fk.calls for u in bad_links), hosts)
check('8e 拒絕都有記錄', sum('拒絕（主機白名單）' in x for x in log) >= 6, sum('拒絕（主機白名單）' in x for x in log))
check('8f 請求間隔 fetchlib.GAP 正式值 ≥3.2 秒、經跨程序鎖逐一發出', float(re.search(r'^GAP = ([\d.]+)', open(os.path.join(SCRIPTS, 'fetchlib.py')).read(), re.M).group(1)) >= 3.2
      and 'fcntl.flock' in open(os.path.join(SCRIPTS, 'fetchlib.py')).read())

# =============== 勘誤九：國發會同期兩份 PDF
print('== 勘誤九')
ndc_orig = {r['data_month']: r for r in rows_of(os.path.join(REAL, 'ndc_signal_vintage.csv'))}
w = make_work('t9', drop_pdf=('202502_',))
fk = site(); log = M.run(today='20261223')
nd = {r['data_month']: r for r in rows_of(os.path.join(w, 'ndc_signal_vintage.csv'))}
got = sorted(os.path.basename(p) for p in glob.glob(os.path.join(w, 'ndc/monthly_pdf/202502_*.pdf')))
dms = [dm for dm, r in ndc_orig.items() if '202502' in r['source']]
check('9a 202502 期兩份 PDF 都抓（202502_1、202502_2）', got == ['202502_1.pdf', '202502_2.pdf'], got)
check('9b 兩個資料月都追加，分數／燈號／上月值與原表相同', len(dms) == 2 and all(dm in nd and all(nd[dm][k] == ndc_orig[dm][k] for k in
      ('score', 'light', 'light_from_band', 'prev_month_value_in_release', 'prev_month_revision', 'release_date', 'source_file_sha256')) for dm in dms), dms)
check('9c 其他 20 份不重抓', sum(1 for u in fk.calls if 'ws.ndc.gov.tw' in u) == 4, sum(1 for u in fk.calls if 'ws.ndc.gov.tw' in u))
w = make_work('t9_trunc', drop_pdf=('202502_', '202503_', '202504_', '202505_', '202506_', '202507_'))
fk = site(); log = M.run(today='20261223')
got = sorted(os.path.basename(p) for p in glob.glob(os.path.join(w, 'ndc/monthly_pdf/2025*.pdf')) if os.path.basename(p)[:6] <= '202507')
check('9d 未抓 7 份 > 上限 6：以「期」截斷，202502 兩份不被拆開', ('202502_1.pdf' in got) == ('202502_2.pdf' in got) and len(got) == 5, got)

# =============== MON-CBC：非 200／壞內容／被擋（不當掉、不存壞快照、記未取得、下次補抓、重建跳過壞快照）
print('== F 下載失敗與壞檔')
EF15U = EFURL + 'EF15M01.csv'; OCTU = 'https://www.cbc.gov.tw/tw/' + OCT
MAINT = '<html><body>系統維護中，請稍後再試</body></html>'.encode()
def snap(w, fn): return os.path.join(w, 'cbc/snapshots/20261223', fn)
def nrow(w): return [x for x in rows_of(os.path.join(w, 'cbc_m1b_m2_vintage.csv')) if x['data_month'] == '2026-10']
for code in ('404', '500'):
    w = make_work('tf_ef' + code, drop_cbc=('2026-10',), drop_news=(OCT,))
    fk = site(override={EF15U: (code, b'<html>error</html>')})
    try: M.run(today='20261223'); exc = None
    except Exception as e: exc = e
    ev = [json.loads(l) for l in open(os.path.join(w, 'snapshots/unfetched_events.jsonl'), encoding='utf-8')] if os.path.exists(os.path.join(w, 'snapshots/unfetched_events.jsonl')) else []
    check('F1-%s EF15 回 %s：不當掉、不存檔、只請求 1 次、記「未取得」事件、新聞稿照常寫表、無錯誤' % (code, code),
          exc is None and not os.path.exists(snap(w, 'EF15M01.csv')) and fk.calls.count(EF15U) == 1 and len(nrow(w)) == 1
          and not M.run.errors and any('EF15M01' in e['what'] for e in M.run.unfetched) and ev, (exc, M.run.unfetched[:1]))
w = make_work('tf_efhtml', drop_cbc=('2026-10',), drop_news=(OCT,))
fk = site(override={EF15U: ('200', MAINT)})
M.run(today='20261223')
q = glob.glob(os.path.join(w, 'quarantine/cbc/snapshots/20261223/EF15M01.csv*'))
check('F2a EF15 回 200 維護頁：不留在 snapshots/、移到 quarantine/、記未取得、照常寫表', not os.path.exists(snap(w, 'EF15M01.csv')) and q
      and len(nrow(w)) == 1 and not M.run.errors and M.run.unfetched, q)
fk = site(); M.run(today='20261223')
check('F2b 同日重跑（網站恢復）：重新抓 EF15 一次並存成快照、verify 通過', fk.calls.count(EF15U) == 1 and P.ef_valid(open(snap(w, 'EF15M01.csv'), 'rb').read())
      and not M.run.errors and build(w, '--verify')[0] == 0)
w = make_work('tf_news500', drop_cbc=('2026-10',), drop_news=(OCT,))
fk = site(override={OCTU: ('500', b'<html>err</html>')}); M.run(today='20261223')
check('F3a 新聞稿回 500：該月不寫表、不存檔、記未取得、只請求 1 次', not nrow(w) and not os.path.exists(snap(w, OCT)) and fk.calls.count(OCTU) == 1
      and any('2026-10' in e['what'] for e in M.run.unfetched) and not M.run.errors)
fk = site(); M.run(today='20261224')
check('F3b 下次執行補抓：2026-10 寫表、note＝monthly_snapshot 20261224、verify 通過', len(nrow(w)) == 1 and nrow(w)[0]['note'] == 'monthly_snapshot 20261224'
      and nrow(w)[0]['m1b_yoy'] == '7.08' and build(w, '--verify')[0] == 0)
w = make_work('tf_newsmaint', drop_cbc=('2026-10',), drop_news=(OCT,))
fk = site(override={OCTU: ('200', MAINT)}); M.run(today='20261223')
check('F4a 新聞稿回 200 維護頁：隔離、不寫表、不算錯誤（記未取得）、build 不受影響', not nrow(w) and not os.path.exists(snap(w, OCT))
      and glob.glob(os.path.join(w, 'quarantine/cbc/snapshots/20261223/' + OCT)) and not M.run.errors and M.run.unfetched and build(w, '--verify')[0] == 0)
fk = site(); M.run(today='20261223')
check('F4b 同日重跑：重新抓到正常稿 → 寫表、verify 通過', len(nrow(w)) == 1 and build(w, '--verify')[0] == 0 and not M.run.errors)
w = make_work('tf_cachedbad', drop_cbc=('2026-10',), drop_news=(OCT,))
os.makedirs(os.path.dirname(snap(w, 'x')), exist_ok=True); open(snap(w, 'EF15M01.csv'), 'wb').write(MAINT)
fk = site(); M.run(today='20261223')
check('F5 既有快照是壞檔：先隔離再抓 1 次、EF15 核對 ok、寫表', fk.calls.count(EF15U) == 1 and P.ef_valid(open(snap(w, 'EF15M01.csv'), 'rb').read())
      and len(nrow(w)) == 1 and glob.glob(os.path.join(w, 'quarantine/cbc/snapshots/20261223/EF15M01.csv*')))
for code in ('403', '429'):
    w = make_work('tf_ef' + code, drop_cbc=('2026-10',), drop_news=(OCT,))
    fk = site(override={EF15U: (code, b'blocked')})
    try: M.run(today='20261223'); exc = None
    except Exception as e: exc = e
    i = fk.calls.index(EF15U); after = [u for u in fk.calls[i + 1:] if 'www.cbc.gov.tw' in u]
    st = json.load(open(os.path.join(w, 'scripts/.stopped_hosts.json')))
    check('F6-%s EF15 回 %s：不當掉、www.cbc.gov.tw 停止（之後 0 次請求）、寫停站檔、不存檔' % (code, code),
          exc is None and not after and 'www.cbc.gov.tw' in st and not os.path.exists(snap(w, 'EF15M01.csv')), (exc, len(after)))
w = make_work('tf_buildbad', drop_cbc=('2026-10',), drop_news=(OCT,))
site(); M.run(today='20261223')
t0 = open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read()
os.makedirs(os.path.join(w, 'cbc/snapshots/20261224'))
open(os.path.join(w, 'cbc/snapshots/20261224/cp-302-999999-zzzzz-1.html'), 'wb').write(MAINT)
open(os.path.join(w, 'cbc/snapshots/20261224/EF15M01.csv'), 'wb').write(MAINT)
open(os.path.join(w, 'cbc/snapshots/20261223/EF17M01.csv'), 'wb').write(MAINT)
rc, out = build(w)
check('F7 重建遇既有壞快照（維護頁新聞稿、壞 EF15、壞 EF17）：跳過並列出、exit 0、現表不變', rc == 0 and out.count('  略過') == 3
      and open(os.path.join(w, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == t0 and build(w, '--verify')[0] == 0, out[-400:])
# 403／429：該月記「未取得（403／429）」、該站停止、結束碼非 0
LP1 = 'https://www.cbc.gov.tw/tw/lp-302-1-1-20.html'
for nm, url, code in (('news403', OCTU, '403'), ('news429', OCTU, '429'), ('list429', LP1, '429'), ('ef403', EF15U, '403')):
    w = make_work('tf9_' + nm, drop_cbc=('2026-10',), drop_news=(OCT,))
    fk = site(override={url: (code, b'blocked')})
    try: M.run(today='20261223'); exc = None
    except Exception as e: exc = e
    i = fk.calls.index(url); after = [u for u in fk.calls[i + 1:] if 'www.cbc.gov.tw' in u]
    unf = [e for e in M.run.unfetched if '未取得（403／429）' in e['reason']]
    check('F9-%s %s 回 %s：不當掉、該站立即停止（0 次後續請求、只請求 1 次）、記「未取得（403／429）」、2026-10 未寫表、run.blocked 非空'
          % (nm, url.rsplit('/', 1)[-1], code), exc is None and not after and fk.calls.count(url) == 1 and unf and M.run.blocked and not nrow(w),
          [e['what'] for e in unf])
    if nm.startswith('news'):
        check('F9-%s′ 未取得事項指名 2026-10' % nm, any('2026-10' in e['what'] for e in unf))
    fk2 = site(); M.run(today='20261224')
    check('F9-%s″ 下次執行（仍停站）：www.cbc.gov.tw 0 次請求、仍記「未取得（403／429）」、run.blocked 非空' % nm,
          not any('www.cbc.gov.tw' in u for u in fk2.calls) and any('未取得（403／429）' in e['reason'] for e in M.run.unfetched) and M.run.blocked)
# 結束碼：以子程序執行 monthly 主程式（假網站經 sitecustomize 不可用 → 用已停站狀態，不發任何請求）
w = make_work('tf9_exit', drop_cbc=('2026-10',), drop_news=(OCT,))
json.dump({'www.cbc.gov.tw': 'test 429', 'ws.ndc.gov.tw': 'test 403'}, open(os.path.join(w, 'scripts/.stopped_hosts.json'), 'w'))
cp = _real_run([sys.executable, '-I', '-B', os.path.join(w, 'scripts/monthly_snapshot.py')], capture_output=True, text=True, cwd=w,
               env=dict(os.environ, PATH='/nonexistent'))   # PATH 無 curl：即使誤發請求也不可能連網
check('F9-exit 兩站皆已停（403／429）：主程式結束碼 3、0 次請求、輸出「未取得（403／429）」', cp.returncode == 3 and '未取得（403／429）' in cp.stdout
      and not os.path.exists(os.path.join(w, 'scripts/request_lock_log.jsonl')), (cp.returncode, cp.stdout[-300:], cp.stderr[-300:]))
check('F8 monthly 原始碼：結束碼 錯誤→1、被擋→3、未取得→2', "sys.exit(3)" in open(os.path.join(SCRIPTS, 'monthly_snapshot.py'), encoding='utf-8').read() and "sys.exit(2)" in open(os.path.join(SCRIPTS, 'monthly_snapshot.py'), encoding='utf-8').read())

# =============== 全表重建 vs 修改前
print('== 全表重建比對')
out_new = os.path.join(WORK, 'rebuild_new.csv')
rc, out = build(REAL, '--out', out_new)
new_rows = rows_of(out_new)
diff = [(a['data_month'], {k: (a[k], b[k]) for k in a if a[k] != b[k]}) for a, b in zip(orig_rows, new_rows) if a != b]
check('R1 新版整檔重建（讀 news/＋snapshots/）exit 0、232 列', rc == 0 and len(new_rows) == 232, rc)
check('R2 與修改前現表逐列比對：0 列差異、逐位元組相同', not diff and len(orig_rows) == len(new_rows) and sha(out_new) == sha(os.path.join(BEFORE, 'cbc_m1b_m2_vintage.csv')), diff[:5])
ob = os.path.join(WORK, 'old_base'); shutil.rmtree(ob, ignore_errors=True); os.makedirs(os.path.join(ob, 'scripts'))
for fn in ('build_cbc_table.py', 'cbc_parse.py'): shutil.copy(os.path.join(BEFORE, fn), os.path.join(ob, 'scripts'))
os.symlink(os.path.join(REAL, 'cbc'), os.path.join(ob, 'cbc'))
rc, out = build(ob, '--out', os.path.join(WORK, 'rebuild_old.csv'))
check('R3 修改前程式重建結果＝新版重建結果', rc == 0 and sha(os.path.join(WORK, 'rebuild_old.csv')) == sha(out_new))
pj_new = json.load(open(out_new + '.problems.json')); pj_old = json.load(open(os.path.join(BEFORE, 'cbc_parse_problems.json')))
check('R4 problems：同 1 筆（2011-01），只多 adjudicated 欄', len(pj_new) == len(pj_old) == 1 and
      {k: v for k, v in pj_new[0].items() if k != 'adjudicated'} == pj_old[0] and pj_new[0]['adjudicated'] == 'sentence')
hdr = list(new_rows[0].keys())
check('R5 C4-B 所需欄位：data_month、release_date、m1b_yoy、m2_yoy、口徑（全為日平均）', hdr[:5] == ['data_month', 'release_date', 'm1b_yoy', 'm2_yoy', '口徑']
      and all(r['口徑'] == '日平均' and r['m1b_yoy'] and r['m2_yoy'] and r['release_date'] for r in new_rows))
check('R6 真實資料夾整理表未被測試改動、未產生快照／鎖紀錄', all(sha(p) == h for p, h in REAL_SHA_BEFORE.items())
      and not glob.glob(os.path.join(REAL, 'cbc/snapshots/2026122*')) and not os.path.exists(os.path.join(REAL, 'scripts/request_lock_log.jsonl')))
print('\n合計 %d 項，PASS %d，FAIL %d' % (len(RESULTS), sum(ok for _, ok in RESULTS), sum(not ok for _, ok in RESULTS)))
sys.exit(0 if all(ok for _, ok in RESULTS) else 1)
