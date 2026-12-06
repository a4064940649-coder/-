# DATA-08 不連網測試：以本機已下載檔模擬網站（替換 fetchlib._curl_once 為讀本機檔的假物件），驗證 MON-50 勘誤五～九與程序鎖。
# 用法：python3 -I -B data08_test.py <raw/ext_macro_vintage> <scratch 工作目錄>
# 安全：所有寫入都在 <scratch>/ 下的工作複本；真實資料夾只讀。另把 https_proxy 指向不存在的埠，並攔截 curl，確保不會發出任何網路請求。
import sys, os, shutil, csv, json, hashlib, glob, subprocess, time, re
REAL = os.path.abspath(sys.argv[1]); WORK = os.path.abspath(sys.argv[2])
SCRIPTS = os.path.join(REAL, 'scripts')
for k in ('https_proxy', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY'): os.environ[k] = 'http://127.0.0.1:9'
os.environ['NO_PROXY'] = ''; os.environ['no_proxy'] = ''
RESULTS = []
def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + (('  ' + str(detail)) if detail else ''), flush=True)
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

# ---------------- 子程序模式：鎖測試 worker
if len(sys.argv) > 3 and sys.argv[3] == 'lockworker':
    sys.path.insert(0, SCRIPTS); import fetchlib as F
    base = WORK
    F.BASE = base; F.SCRIPTS = os.path.join(base, 'scripts'); F.STAMP = os.path.join(F.SCRIPTS, '.last_request')
    F.LOCKFILE = os.path.join(F.SCRIPTS, '.fetch.lock'); F.LOCKLOG = os.path.join(F.SCRIPTS, 'request_lock_log.jsonl')
    F.STOPFILE = os.path.join(F.SCRIPTS, '.stopped_hosts.json')
    def fake(url, tmp):
        time.sleep(0.4); open(tmp, 'wb').write(b'ok ' + url.encode()); return '200', 'text/plain', '', 0, ''
    F._curl_once = fake
    for i in range(4):
        F.fetch('https://www.cbc.gov.tw/lockt/%s-%d' % (sys.argv[4], i), 'locktest', 'x', save=False)
    sys.exit(0)

sys.path.insert(0, SCRIPTS)
import fetchlib as F
import cbc_parse as P
import monthly_snapshot as M

# 攔截：任何 curl 呼叫都視為測試失敗
_real_run = subprocess.run
def guarded_run(cmd, *a, **k):
    if cmd and os.path.basename(str(cmd[0])) == 'curl': raise RuntimeError('測試中不得呼叫 curl：%s' % cmd)
    return _real_run(cmd, *a, **k)
F.subprocess.run = guarded_run

def point_to(base):
    F.BASE = base; F.SCRIPTS = os.path.join(base, 'scripts'); F.STAMP = os.path.join(F.SCRIPTS, '.last_request')
    F.LOCKFILE = os.path.join(F.SCRIPTS, '.fetch.lock'); F.LOCKLOG = os.path.join(F.SCRIPTS, 'request_lock_log.jsonl')
    F.STOPFILE = os.path.join(F.SCRIPTS, '.stopped_hosts.json')

class Fake:
    """假網站：url → (code, ctype, redirect, body)。記錄每次呼叫。"""
    def __init__(self): self.map = {}; self.calls = []
    def add(self, url, body=None, path=None, code='200', ctype='text/html', redirect=''):
        self.map[url] = (code, ctype, redirect, body if body is not None else (open(path, 'rb').read() if path else b''))
    def __call__(self, url, tmp):
        self.calls.append(url)
        if url not in self.map:
            open(tmp, 'wb').write(b'not found'); return '404', 'text/html', '', 0, ''
        code, ctype, redir, body = self.map[url]
        open(tmp, 'wb').write(body); return code, ctype, redir, 0, ''

def make_work(name, drop_cbc=(), drop_news=(), drop_pdf=(), drop_ndc_sha=()):
    w = os.path.join(WORK, name)
    if os.path.exists(w): shutil.rmtree(w)
    os.makedirs(w)
    shutil.copytree(os.path.join(REAL, 'cbc'), os.path.join(w, 'cbc'), symlinks=False,
                    ignore=shutil.ignore_patterns('list', 'probe', 'attach'))
    for fn in drop_news:
        for suf in ('', '.sha256', '.fetched_at'): os.remove(os.path.join(w, 'cbc/news', fn + suf))
    os.makedirs(os.path.join(w, 'scripts')); [shutil.copy(p, os.path.join(w, 'scripts')) for p in glob.glob(os.path.join(SCRIPTS, '*.py'))]
    os.makedirs(os.path.join(w, 'ndc/monthly_pdf'))
    for p in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*')):
        if any(os.path.basename(p).startswith(x) for x in drop_pdf): continue
        os.symlink(p, os.path.join(w, 'ndc/monthly_pdf', os.path.basename(p)))   # 只讀連結
    def copy_csv(src, dst, keep):
        lines = open(src, 'rb').read().split(b'\r\n')
        out = [lines[0]] + [l for l in lines[1:] if l and keep(l)]
        open(dst, 'wb').write(b'\r\n'.join(out) + b'\r\n')
    copy_csv(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'), os.path.join(w, 'cbc_m1b_m2_vintage.csv'),
             lambda l: l.split(b',')[0].decode() not in drop_cbc)
    copy_csv(os.path.join(REAL, 'ndc_signal_vintage.csv'), os.path.join(w, 'ndc_signal_vintage.csv'),
             lambda l: not any(s.encode() in l for s in drop_ndc_sha))
    shutil.copy(os.path.join(REAL, 'cbc_parse_problems.json'), w)
    point_to(w)
    return w

def rows(p): return {r['data_month']: r for r in csv.DictReader(open(p, encoding='utf-8'))}
def build(w, *extra):
    cp = _real_run([sys.executable, '-I', '-B', os.path.join(w, 'scripts/build_cbc_table.py'), w] + list(extra), capture_output=True, text=True)
    return cp.returncode, cp.stdout + cp.stderr

ORIG = rows(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'))
NDC_ORIG = list(csv.DictReader(open(os.path.join(REAL, 'ndc_signal_vintage.csv'), encoding='utf-8')))
IDX = {r['href'].rsplit('/', 1)[-1]: r for r in csv.DictReader(open(os.path.join(REAL, 'cbc/cbc_news_index.csv'), encoding='utf-8')) if r['href']}
SNAP_REAL = os.path.join(REAL, 'cbc/snapshots/20261206')
NDC_SNAP = os.path.join(REAL, 'ndc/snapshots/20261206')
L31564 = 'https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYyL2ZiNmYyNmZlLWE0YzctNGYzOC04M2MwLTc4NjFmYmRjZjYzZi5jc3Y%3d&n=6Ie654Gj5pmv5rCj5oyH5qiZ5pyI5YiKLmNzdg%3d%3d&icon=..csv'
L27543 = 'https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4MS8yNTEzOS85MThmYjdmMi00MTY1LTQ0ZjUtYjIzOC01NDc4NWQ0ODBlZTEuY3N2&n=5pyA5paw5pmv5rCj5qaC5rOB5paw6IGe56i%2fLmNzdg%3d%3d&icon=.csv'
EF = 'https://www.cbc.gov.tw/public/data/OpenData/經研處/'
F.GAP = 0.02   # 功能測試縮短間隔；鎖測試（T5）用正式 GAP

print('== T0 重建（DATA-08 版 build_cbc_table.py）與現表逐位元組相同（只有 news/ 來源時）')
w0 = make_work('t0')
rc, out = build(w0, '--out', os.path.join(WORK, 't0_rebuild.csv'))
check('T0 --out 重建 csv sha 等於現表', sha(os.path.join(WORK, 't0_rebuild.csv')) == sha(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv')), sha(os.path.join(WORK, 't0_rebuild.csv')))
check('T0 --out 重建 problems sha 等於現表', sha(os.path.join(WORK, 't0_rebuild.csv.problems.json')) == sha(os.path.join(REAL, 'cbc_parse_problems.json')))
rc, out = build(w0)
check('T0 預設路徑重建：判定相同、不改寫', rc == 0 and '逐位元組相同' in out and sha(os.path.join(w0, 'cbc_m1b_m2_vintage.csv')) == sha(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv')), out.strip().splitlines()[-1])

print('== T1 正常月：2026-10 新聞稿只在快照（monthly 追加）＋國發會同期兩份 PDF（202502_1、202502_2）')
NEWS1010 = 'cp-302-195215-0cac3-1.html'
pdf_url = {}
for fa in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*.fetched_at')):
    pdf_url[os.path.basename(fa)[:-len('.fetched_at')]] = open(fa, encoding='utf-8').read().strip().split('\t', 1)[1]
drop_sha = [sha(os.path.join(REAL, 'ndc/monthly_pdf', f)) for f in ('202502_1.pdf', '202502_2.pdf')]
w1 = make_work('t1', drop_cbc=('2026-10',), drop_news=(NEWS1010,), drop_pdf=('202502_',), drop_ndc_sha=drop_sha)
fk = Fake(); F._curl_once = fk
for pg in (1, 2, 3): fk.add('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, path=os.path.join(SNAP_REAL, 'lp-302-1-%d-20.html' % pg))
fk.add('https://www.cbc.gov.tw/tw/' + NEWS1010, path=os.path.join(REAL, 'cbc/news', NEWS1010))
for fn in ('EF15M01.csv', 'EF17M01.csv'): fk.add(EF + fn, path=os.path.join(SNAP_REAL, fn), ctype='application/octet-stream')
fk.add(L31564, path=os.path.join(NDC_SNAP, '31564_monthly_list.csv')); fk.add(L27543, path=os.path.join(NDC_SNAP, '27543_press_list.csv'))
for f in ('202502_1.pdf', '202502_2.pdf'): fk.add(pdf_url[f], path=os.path.join(REAL, 'ndc/monthly_pdf', f), ctype='application/pdf')
log1 = M.run(today='20261223')
new = rows(os.path.join(w1, 'cbc_m1b_m2_vintage.csv'))
a, o = new.get('2026-10', {}), ORIG['2026-10']
check('T1 2026-10 已追加', bool(a))
check('T1 追加列除 note 外與原表逐欄相同', all(a.get(k) == o[k] for k in o if k != 'note'), {k: (a.get(k), o[k]) for k in o if a.get(k) != o[k]})
check('T1 追加列 note＝monthly_snapshot 20261223', a.get('note') == 'monthly_snapshot 20261223', a.get('note'))
check('T1 其餘 231 列不變', all(new[k] == ORIG[k] for k in ORIG if k != '2026-10') and len(new) == 232)
check('T1 新聞稿只抓 2026-10 一則（2026-08、09 已在表上未抓）', [u for u in fk.calls if '/tw/cp-302' in u] == ['https://www.cbc.gov.tw/tw/' + NEWS1010], [u for u in fk.calls if '/tw/cp-302' in u])
nd = list(csv.DictReader(open(os.path.join(w1, 'ndc_signal_vintage.csv'), encoding='utf-8')))
orig_by = {r['source_file_sha256']: r for r in NDC_ORIG}
got = [r for r in nd if r['source_file_sha256'] in drop_sha]
check('T1 國發會同期兩份 PDF 都抓', sum(1 for u in fk.calls if u in (pdf_url['202502_1.pdf'], pdf_url['202502_2.pdf'])) == 2,
      [os.path.basename(p) for p in glob.glob(os.path.join(w1, 'ndc/monthly_pdf/202502_*.pdf'))])
check('T1 兩份各自的資料月都追加（2 列）', len(got) == 2, [(r['data_month'], r['score']) for r in got])
keys = ['data_month', 'release_date', 'score', 'light', 'light_from_band', 'prev_month_value_in_release', 'prev_month_revision', 'source_url', 'source_file_sha256']
check('T1 追加國發會列與原表（parse_ndc.py）逐欄相同（source 文字除外）', all(all(r[k] == orig_by[r['source_file_sha256']][k] for k in keys) for r in got),
      [{k: (r[k], orig_by[r['source_file_sha256']][k]) for k in keys if r[k] != orig_by[r['source_file_sha256']][k]} for r in got])
check('T1 其餘 22 期 PDF 未重抓（以網址判斷）', sum(1 for u in fk.calls if 'ws.ndc.gov.tw' in u) == 4, len(fk.calls))
rc, out = build(w1)
check('T1 build_cbc_table 讀 snapshots/ 重建：與 monthly 追加後的表逐位元組相同、不改寫', rc == 0 and '逐位元組相同' in out, out.strip().splitlines()[-1])
rc, out = build(w1, '--out', os.path.join(WORK, 't1_rebuild.csv'))
check('T1 --out 重建 sha＝追加後表 sha', sha(os.path.join(WORK, 't1_rebuild.csv')) == sha(os.path.join(w1, 'cbc_m1b_m2_vintage.csv')))
n_old = sum(1 for _ in open(os.path.join(REAL, 'cbc/monthly_fetch_log.jsonl'), encoding='utf-8'))   # 工作複本沿用真實舊紀錄 6 筆
fl = [json.loads(l) for l in open(os.path.join(w1, 'cbc/monthly_fetch_log.jsonl'), encoding='utf-8')][n_old:]
check('T1 本次抓取紀錄（舊 %d 筆之後）每筆含 pid／lock_wait_s／gap_prev_start_s／start_ts' % n_old,
      fl and all(all(k in r for k in ('pid', 'lock_wait_s', 'gap_prev_start_s', 'start_ts')) for r in fl), len(fl))
ll = [json.loads(l) for l in open(os.path.join(w1, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
check('T1 request_lock_log 每個實際請求一筆', len(ll) == len(fk.calls), (len(ll), len(fk.calls)))

print('== T2 防呆：現表含 news/、snapshots/ 以外來源的列 → 拒絕覆寫')
w2 = os.path.join(WORK, 't2'); shutil.rmtree(w2, ignore_errors=True); shutil.copytree(w1, w2, symlinks=True)
csvp = os.path.join(w2, 'cbc_m1b_m2_vintage.csv')
open(csvp, 'ab').write(('2026-11,2026-12-23,7.0,7.0,日平均,https://www.cbc.gov.tw/tw/cp-302-999999-xxxxx-1.html,%s,人工追加（測試）\r\n' % ('0' * 64)).encode('utf-8'))
before = sha(csvp)
rc, out = build(w2)
check('T2a 有來源不明列：exit 2、拒絕、檔案不變', rc == 2 and '拒絕覆寫' in out and sha(csvp) == before, [l for l in out.splitlines() if '拒絕' in l or '消失' in l])
w2b = os.path.join(WORK, 't2b'); shutil.rmtree(w2b, ignore_errors=True); shutil.copytree(w1, w2b, symlinks=True)
shutil.rmtree(os.path.join(w2b, 'cbc/snapshots/20261223'))   # 模擬舊版（只讀 news/）重建情境：追加列的來源檔不在輸入
before = sha(os.path.join(w2b, 'cbc_m1b_m2_vintage.csv'))
rc, out = build(w2b)
check('T2b 追加列來源缺席：exit 2、拒絕、檔案不變（舊版會靜默刪掉 2026-10）', rc == 2 and sha(os.path.join(w2b, 'cbc_m1b_m2_vintage.csv')) == before,
      [l for l in out.splitlines() if '消失' in l])
# 對照：DATA-06 原版 build_cbc_table.py 在同一情境會刪列
orig_build = os.environ.get('DATA08_ORIG_BUILD')
if orig_build and os.path.exists(orig_build):
    w2c = os.path.join(WORK, 't2c'); shutil.rmtree(w2c, ignore_errors=True); shutil.copytree(w2b, w2c, symlinks=True)
    shutil.copy(orig_build, os.path.join(w2c, 'scripts/build_cbc_table.py')); shutil.copy(os.path.join(os.path.dirname(orig_build), 'cbc_parse.py'), os.path.join(w2c, 'scripts/cbc_parse.py'))
    _real_run([sys.executable, '-I', '-B', os.path.join(w2c, 'scripts/build_cbc_table.py'), w2c], capture_output=True)
    check('T2c 對照：原版重建確實刪掉 2026-10（重現勘誤七）', '2026-10' not in rows(os.path.join(w2c, 'cbc_m1b_m2_vintage.csv')))

print('== T3 文字≠表（2011-01）、未見「日平均」（2026-09 改造檔）、主機白名單、重導')
NEWS1101 = 'cp-302-38265-D9C84-1.html'; NEWS0926 = 'cp-302-193075-5bcb1-1.html'
w3 = make_work('t3', drop_cbc=('2011-01', '2026-09'), drop_news=(NEWS1101, NEWS0926))
fk = Fake(); F._curl_once = fk
mod = open(os.path.join(REAL, 'cbc/news', NEWS0926), 'rb').read().replace('日平均'.encode(), b'')
lp = ('<ul><li><span class="num">1</span><time>2011-02-25</time><a href="/tw/%s" title="民國100年1月金融情況">x</a></li>'
      '<li><span class="num">2</span><time>2026-10-27</time><a href="/tw/%s" title="115年9月金融情況">x</a></li>'
      '<li><span class="num">3</span><time>2026-12-23</time><a href="https://evil.example.com/tw/cp-302-1-x-1.html" title="115年11月金融情況">x</a></li>'
      '<li><span class="num">4</span><time>2026-12-23</time><a href="https://www.ndc.gov.tw/tw/cp-302-2.html" title="115年12月金融情況">x</a></li>'
      '<li><span class="num">5</span><time>2026-12-23</time><a href="http://www.cbc.gov.tw/tw/cp-302-3.html" title="116年1月金融情況">x</a></li>'
      '<li><span class="num">6</span><time>2026-12-23</time><a href="https://www.cbc.gov.tw:8443/tw/cp-302-4.html" title="116年2月金融情況">x</a></li>'
      '</ul>') % (NEWS1101, NEWS0926)
fk.add('https://www.cbc.gov.tw/tw/lp-302-1-1-20.html', body=lp.encode())
fk.add('https://www.cbc.gov.tw/tw/lp-302-1-2-20.html', body=b'<ul></ul>'); fk.add('https://www.cbc.gov.tw/tw/lp-302-1-3-20.html', body=b'<ul></ul>')
fk.add('https://www.cbc.gov.tw/tw/' + NEWS1101, path=os.path.join(REAL, 'cbc/news', NEWS1101))
fk.add('https://www.cbc.gov.tw/tw/' + NEWS0926, body=mod)
fk.add(EF + 'EF17M01.csv', code='302', redirect='https://evil.example.com/EF17M01.csv')
fk.add(EF + 'EF15M01.csv', code='302', redirect='/public/data/moved/EF15M01.csv')
fk.add('https://www.cbc.gov.tw/public/data/moved/EF15M01.csv', path=os.path.join(SNAP_REAL, 'EF15M01.csv'), ctype='application/octet-stream')
fk.add(L31564, path=os.path.join(NDC_SNAP, '31564_monthly_list.csv')); fk.add(L27543, path=os.path.join(NDC_SNAP, '27543_press_list.csv'))
log3 = M.run(today='20261223')
new = rows(os.path.join(w3, 'cbc_m1b_m2_vintage.csv'))
a = new.get('2011-01', {})
check('T3 2011-01 取文字 M2 5.59（不取表 5.5）', a.get('m2_yoy') == '5.59' and a.get('m1b_yoy') == '9.35', (a.get('m1b_yoy'), a.get('m2_yoy')))
check('T3 2011-01 note 寫明文字與表兩組數字並標 ⚠待人工確認', '文字 9.35/5.59；表 9.35/5.5' in a.get('note', '') and '⚠待人工確認' in a.get('note', ''), a.get('note'))
check('T3 2011-01 數值、公布日、網址、sha 與原表相同', all(a.get(k) == ORIG['2011-01'][k] for k in ('release_date', 'm1b_yoy', 'm2_yoy', '口徑', 'source_url', 'source_file_sha256')))
b = new.get('2026-09', {})
check('T3 2026-09（去掉「日平均」字樣）口徑＝未確認、note 標記', b.get('口徑') == '未確認' and '未見「日平均」' in b.get('note', '') and '⚠待人工確認' in b.get('note', ''), (b.get('口徑'), b.get('note')))
check('T3 2026-09 數值仍與原表相同（只標記不改值）', (b.get('m1b_yoy'), b.get('m2_yoy')) == (ORIG['2026-09']['m1b_yoy'], ORIG['2026-09']['m2_yoy']))
bad_hosts = ('evil.example.com', 'www.ndc.gov.tw', 'http://www.cbc.gov.tw', ':8443')
check('T3 白名單外連結 0 次送到假網站（evil、www.ndc.gov.tw、http、非預設埠）', not any(any(h in u for h in bad_hosts) for u in fk.calls), fk.calls)
rej = [json.loads(l) for l in open(os.path.join(w3, 'cbc/monthly_fetch_log.jsonl'), encoding='utf-8') if 'rejected_host' in l]
check('T3 拒絕紀錄 5 筆（4 個連結＋1 個重導目的地），寫入 monthly_fetch_log.jsonl', len(rej) == 5, [(r['host'], r['reason']) for r in rej])
check('T3 拒絕也寫入 request_lock_log.jsonl', sum(1 for l in open(os.path.join(w3, 'scripts/request_lock_log.jsonl'), encoding='utf-8') if 'rejected_host' in l) == 5)
check('T3 EF17 重導到白名單外主機：不跟、不存檔', not os.path.exists(os.path.join(w3, 'cbc/snapshots/20261223/EF17M01.csv')) and 'https://evil.example.com/EF17M01.csv' not in fk.calls)
ok15 = [json.loads(l) for l in open(os.path.join(w3, 'cbc/monthly_fetch_log.jsonl'), encoding='utf-8') if 'EF15M01' in l and '"ok"' in l][-1:]
check('T3 EF15 站內重導：逐跳檢查後跟隨、存檔、紀錄 hops', os.path.exists(os.path.join(w3, 'cbc/snapshots/20261223/EF15M01.csv')) and ok15 and ok15[0].get('hops'),
      ok15[0].get('hops') if ok15 else '')
check('T3 未把任何主機寫進 .stopped_hosts.json（拒絕≠被擋）', not os.path.exists(os.path.join(w3, 'scripts/.stopped_hosts.json')))
# 本情境 monthly 追加的是較早的資料月（2011-01），追加在檔尾；重建按資料月排序 → 列序不同，逐列內容須完全相同
lines3 = open(os.path.join(w3, 'cbc_m1b_m2_vintage.csv'), 'rb').read().split(b'\r\n')
sorted3 = b'\r\n'.join([lines3[0]] + sorted(l for l in lines3[1:] if l)) + b'\r\n'
rc, out = build(w3)
check('T3 build_cbc_table 讀 snapshots/ 重建：結果＝monthly 追加後表依資料月排序（逐位元組），沒有任何列消失或改變', rc == 0 and open(os.path.join(w3, 'cbc_m1b_m2_vintage.csv'), 'rb').read() == sorted3 and '新增 0 列' in out, out.strip().splitlines()[-1])
pj = json.load(open(os.path.join(w3, 'cbc_parse_problems.json'), encoding='utf-8'))
check('T3 重建後 cbc_parse_problems.json 列出兩筆標記列（2011-01 MISMATCH、2026-09 未見日平均）', sorted(x['data_month'] for x in pj) == ['2011-01', '2026-09'],
      [(x['file'], x['check'], x['daily_avg']) for x in pj])
check('T3 check_url 單元：data.gov.tw 不在白名單', not F.check_url('https://data.gov.tw/dataset/31564')[0])
check('T3 check_url 單元：index.ndc.gov.tw 標為已知被擋', '已知被擋' in F.check_url('https://index.ndc.gov.tw/n/zh_tw')[2])
check('T3 check_url 單元：帳密 URL 拒絕', not F.check_url('https://u:p@www.cbc.gov.tw/x')[0])

print('== T4 國發會解析與 parse_ndc.py 一致（22 份本機 PDF）')
diff = []
for r in NDC_ORIG:
    f = [p for p in glob.glob(os.path.join(REAL, 'ndc/monthly_pdf/*.pdf')) if sha(p) == r['source_file_sha256']][0]
    x = M.ndc_parse_text(M.pdf_text(f))
    for k in ('data_month', 'score', 'light', 'light_from_band', 'prev_month_value_in_release', 'prev_month_revision'):
        if str(x[k]) != r[k]: diff.append((r['data_month'], k, x[k], r[k]))
check('T4 22 列分數／燈號／上月值逐欄相同', not diff, diff)

print('== T5 跨程序互斥：3 個程序同時各發 4 次請求（假 curl 每次 0.4 秒；正式 GAP=%.1f）' % 3.2)
w5 = os.path.join(WORK, 't5'); shutil.rmtree(w5, ignore_errors=True); os.makedirs(os.path.join(w5, 'scripts'))
ps = [subprocess.Popen([sys.executable, '-I', '-B', os.path.abspath(__file__), REAL, w5, 'lockworker', 'p%d' % i]) for i in range(3)]
rcs = [p.wait() for p in ps]
ll = [json.loads(l) for l in open(os.path.join(w5, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
import datetime as _dt
ts = lambda s: _dt.datetime.fromisoformat(s).timestamp()
ll.sort(key=lambda r: r['start_ts'])
gaps = [round(ts(b['start_ts']) - ts(a['start_ts']), 3) for a, b in zip(ll, ll[1:])]
overlap = [(a['pid'], b['pid']) for a, b in zip(ll, ll[1:]) if ts(b['start_ts']) < ts(a['end_ts'])]
check('T5 3 個程序都完成、共 12 筆請求、3 個 pid', rcs == [0, 0, 0] and len(ll) == 12 and len({r['pid'] for r in ll}) == 3, (rcs, len(ll)))
check('T5 相鄰請求開始間隔全部 ≥3.2 秒', min(gaps) >= 3.2, 'min %.3f max %.3f' % (min(gaps), max(gaps)))
check('T5 請求期間無重疊（整段持鎖）', not overlap, overlap)
check('T5 有程序實際等過鎖（lock_wait_s>0）並記錄', any(r['lock_wait_s'] > 0.1 for r in ll), sorted(r['lock_wait_s'] for r in ll)[-3:])
print('   T5 開始間隔（秒）：', gaps)

print('\n總計：%d 項，PASS %d，FAIL %d' % (len(RESULTS), sum(ok for _, ok in RESULTS), sum(not ok for _, ok in RESULTS)))
sys.exit(0 if all(ok for _, ok in RESULTS) else 1)
