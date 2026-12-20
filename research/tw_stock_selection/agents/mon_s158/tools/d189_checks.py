"""MON 複核 D-189：n-1（冪等比對只比 note 核心段）、n-2（月 m 用版本 m）、n-5（code_sha 組合、登記鎖定檔）的對抗情境實測。
輕量（不建面板）；只寫暫存目錄，受驗資料夾只讀。
用法：S158_CACHE_DIR=<已驗過的快取> python3 -I -B d189_checks.py <暫存目錄>"""
import sys, os, re, json, shutil, hashlib, random, subprocess
from pathlib import Path
SRC = Path('/home/user/-/research/tw_stock_selection/agents/s158_monitor')
sys.path.insert(0, str(SRC))
import pandas as pd
import s158_monitor as M
import build_revenue as BR
import test_s158_monitor as TT

D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True); out = {}
REAL_LEDGER = BR.LEDGER


def try_append(log, row):
    b = log.read_bytes()
    try:
        r = M.append_row(log, row)
    except M.Refuse as e:
        r = 'refused'
    if r != 'appended' and log.read_bytes() != b:
        r += '+FILE_CHANGED'
    if r == 'appended':
        log.write_bytes(b)
    return r


# ================================================================ n-1
REV = '營收檔 tw_revenue_s158_2026-11.csv 對前一版 tw_revenue_s158_2026-10.csv：已記錄月份（≤2026-10）差異 0 筆'
DRIFT = '前推面板重算 2026-09：F1 差 0.00e+00、F2 差 0.00e+00'
CLOSED = '人工確認臨時停市：2026-10-23'
log = D / 'n1.csv'; rows = TT.synth_rows(40); M.write_rows(log, rows)
a = TT.next_row(rows, 0.01, 0.04, data_sha='dA'); a['note'] = '；'.join([CLOSED, REV, DRIFT])
assert M.append_row(log, a) == 'appended'
n1 = {}
# (1) 應該 identical 的：只有版本欄或只記錄的兩段不同
same = {
 '營收檔名與前一版名不同': dict(a, note=a['note'].replace('2026-11.csv 對前一版 tw_revenue_s158_2026-10.csv', '2026-10.csv 對前一版 tw_revenue_ext.csv')),
 '差異筆數不同': dict(a, note=a['note'].replace('差異 0 筆', '差異 7 筆（月份 2026-09,2026-10）')),
 '漂移值不同': dict(a, note=a['note'].replace('F1 差 0.00e+00', 'F1 差 3.20e-03')),
 '沒有營收檔段': dict(a, note='；'.join([CLOSED, DRIFT])),
 '沒有漂移段': dict(a, note='；'.join([CLOSED, REV])),
 'data_sha、code_sha 不同': dict(a, data_sha='dB', code_sha='cB'),
}
n1['should_be_identical'] = {k: try_append(log, v) for k, v in same.items()}
# (2) 應該拒絕的：任何一個數值／狀態欄差一個字元；note 核心段不同
diff = {}
for k in M.COLUMNS:
    if k in M.VERSION_FIELDS or k in ('rev_month', 'note'):
        continue
    v = a[k]; diff[f'欄位 {k} 改一個字元'] = dict(a, **{k: (v[:-1] + ('1' if v[-1:] != '1' else '2')) if v else 'x'})
diff['status 正常→資料不足（其餘不變）'] = dict(a, status=M.INSUFF)
diff['停市日不同'] = dict(a, note=a['note'].replace('2026-10-23', '2026-10-22'))
diff['少了停市日段'] = dict(a, note='；'.join([REV, DRIFT]))
diff['多一段資料不足原因'] = dict(a, note=a['note'] + '；營收檔沒有 2026-10 的資料')
diff['多一段「營收檔 2026-10 上市只有 3 家」'] = dict(a, note=a['note'] + '；營收檔 2026-10 上市只有 3 家（前 3 個月中位數 990）')
diff['多一段視窗補算註記'] = dict(a, note=a['note'] + '；視窗補算：原列 M 為資料不足，視窗內的資料不足月已補算')
diff['多一段日 K 缺日'] = dict(a, note=a['note'] + '；行事曆開市但日 K 封存沒有的日子：2026-11-03（若為臨時停市，經人工確認後以 --confirm-closed 註明再跑）')
diff['營收檔名含空白（--rev 指到怪檔名）'] = dict(a, note=a['note'].replace('tw_revenue_s158_2026-11.csv', 'my file.csv'))
n1['should_be_refused'] = {k: try_append(log, v) for k, v in diff.items()}
# (3) 資料不足列：原因不同必須拒絕；原因相同、只有營收檔段不同 → identical
r2 = M.read_log(log); ins = TT.next_row(r2, None, None, status=M.INSUFF)
ins['note'] = '；'.join([REV, '營收檔 2026-11 上市只有 3 家（前 3 個月中位數 990）'] + [x for x in ins['note'].split('；') if x.startswith('視窗')])
log2 = D / 'n1b.csv'; shutil.copy2(log, log2); assert M.append_row(log2, ins) == 'appended'
n1['insuff'] = {
 '原因數字不同（3 家→5 家）': try_append(log2, dict(ins, note=ins['note'].replace('只有 3 家', '只有 5 家'))),
 '原因換成另一種': try_append(log2, dict(ins, note=ins['note'].replace('營收檔 2026-11 上市只有 3 家（前 3 個月中位數 990）', '營收檔沒有 2026-11 的資料'))),
 '原因相同、營收檔段不同': try_append(log2, dict(ins, note=ins['note'].replace('2026-11.csv 對前一版 tw_revenue_s158_2026-10.csv', '2026-12.csv 對前一版 tw_revenue_s158_2026-11.csv'))),
}
# (4) 工具可能產生的每一種 note 段：INFO_NOTE 只應比中「營收檔 X 對前一版 Y」與「前推面板重算」
gen = ['人工確認臨時停市：2026-10-23', '營收檔沒有 2026-10 的資料', '營收檔 2026-10 上市只有 3 家（前 3 個月中位數 990）', '營收檔沒有這個月',
       '訊號日不在面板內或暖機不足（k=3）', '股池內 SURGE 有值 < 50 檔', '日 K 的訊號日／持有期終點與行事曆不符（2026-11-10／無）',
       '行事曆開市但日 K 封存沒有的日子：2026-11-03（若為臨時停市，經人工確認後以 --confirm-closed 註明再跑）',
       '視窗未滿 36 個月', '視窗內資料不足的月份：2026-10', '視窗補算：原列 M 為資料不足，視窗內的資料不足月已補算']
n1['core_segments_wrongly_excluded'] = [g for g in gen if M.note_core(g) != g]
n1['info_segments_kept'] = [g for g in (REV, DRIFT, REV.replace('0 筆', '13 筆（月份 2025-01,2026-09…）'), '前推面板重算 2026-09：F1 差 nan、F2 差 nan') if M.note_core(g) != '']
# (5) 隨機：獨立寫的嚴格定義（完整格式比對）對工具的 note_core（前綴比對），在工具產得出的 note 上必須一致
STRICT = re.compile(r'^(營收檔 \S+ 對前一版 \S+：已記錄月份（≤\d{4}-\d{2}）差異 \d+ 筆(（月份 [\d\-,]+…?）)?|前推面板重算 \d{4}-\d{2}：F1 差 [\d.e+\-nainf]+、F2 差 [\d.e+\-nainf]+)$')
rnd = random.Random(189); bad = 0; N = 20000
for _ in range(N):
    segs = [g for g in gen if rnd.random() < 0.25]
    if rnd.random() < 0.6:
        segs.insert(rnd.randrange(len(segs) + 1), f'營收檔 tw_revenue_s158_{rnd.randint(2026, 2028)}-{rnd.randint(1, 12):02d}.csv 對前一版 {rnd.choice(["tw_revenue_ext.csv", "tw_revenue_s158_2027-01.csv"])}：已記錄月份（≤2026-{rnd.randint(1, 12):02d}）差異 {rnd.randint(0, 99)} 筆' + ('（月份 2026-09,2026-10）' if rnd.random() < 0.3 else ''))
    if rnd.random() < 0.6:
        segs.append(f'前推面板重算 2026-{rnd.randint(1, 12):02d}：F1 差 {rnd.random() * 1e-3:.2e}、F2 差 {rnd.random() * 1e-3:.2e}')
    note = '；'.join(segs)
    mine = '；'.join(x for x in note.split('；') if x and not STRICT.match(x))
    bad += (mine != M.note_core(note))
n1['random_notes_strict_vs_tool_mismatch'] = f'{bad}/{N}'
# (6) 已知的格式邊界（工具自己產不出來；只記錄行為）
n1['edge_info_segment_with_glued_text'] = try_append(log, dict(a, note=a['note'] + '，另有資料不足'))       # 黏在漂移段尾端、沒有全形分號 → 被當成只記錄段
n1['edge_confirm_closed_injection'] = M.note_core('人工確認臨時停市：2026-10-23；前推面板重算 x')
out['n1'] = n1

# ================================================================ n-2（輕量部分）
n2 = {}
for m, want in (('2026-09', 'tw_revenue_ext.csv'), ('2026-10', 'tw_revenue_s158_2026-10.csv'), ('2026-11', 'tw_revenue_s158_2026-11.csv')):
    p, name, pp, pn = M.resolve_revenue(None, m)
    reg = {r['version']: r['sha256'] for r in BR.read_ledger()}[m]
    n2[m] = dict(file=name, ok=(name == want and M.sha_file(p) == reg), prev=pn)
for m in ('2026-12', '2027-06'):
    try:
        M.resolve_revenue(None, m); n2[m] = 'accepted (BAD)'
    except M.NotYet as e:
        n2[m] = f'NotYet code={e.code}'
# CLI：登記檔只到 2026-09，--month 2026-10 → 結束碼 3、檔案不動；--status 顯示未登記
led = TT.temp_ledger(D, rows=1); BR.LEDGER = led
lg = D / 'n2.csv'; M.write_rows(lg, TT.synth_rows(40, start='2023-06')); b = lg.read_bytes()
rc = M.main(['--month', '2026-10', '--log', str(lg), '--asof', '2026-12-19', '--work', str(D / 'w')])
n2['cli_unregistered_rc'] = rc; n2['cli_unregistered_log_unchanged'] = lg.read_bytes() == b
st = M.status_table(lg, pd.Timestamp('2026-12-19'))
n2['status_2026-10'] = st['months'][0]['status']; n2['status_files'] = st['revenue_files']
BR.LEDGER = REAL_LEDGER
st = M.status_table(lg, pd.Timestamp('2027-03-19'))
n2['status_real_ledger'] = [(x['rev_month'], x['status'][:24], x['revenue'][-40:]) for x in st['months'][:4]]
out['n2'] = n2

# ================================================================ n-5：code_sha
n5 = {}
sh = subprocess.run('sha256sum build_cache.py build_revenue.py s158_monitor.py | sha256sum', shell=True, cwd=SRC, capture_output=True, text=True, check=True).stdout.split()[0]
n5['code_sha_tool'] = M.code_sha(); n5['code_sha_shell'] = sh; n5['code_sha_equal'] = sh == M.code_sha()
cd = D / 'cs'; cd.mkdir(exist_ok=True); chg = {}
for f in M.CODE_FILES:
    for g in M.CODE_FILES:
        shutil.copy2(SRC / g, cd / g)
    (cd / f).write_bytes((SRC / f).read_bytes() + b'\n')
    chg[f] = M.code_sha(d=cd) != sh
n5['code_sha_changes_when_file_changes'] = chg

# ================================================================ n-5：登記鎖定檔
def lock_case(name, ledger_bytes=None, lock_text=None, drop_lock=False, drop_ledger=False):
    d = D / 'led'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
    led = TT.temp_ledger(d); lp = BR.lock_path(led)
    shutil.copy2(BR.lock_path(REAL_LEDGER), lp)                               # 用正式鎖定檔原樣（含註解行）
    if ledger_bytes is not None:
        led.write_bytes(ledger_bytes(led.read_bytes()))
    if lock_text is not None:
        lp.write_text(lock_text(lp.read_text(encoding='utf-8')), encoding='utf-8')
    if drop_lock:
        lp.unlink()
    if drop_ledger:
        led.unlink()
    r = {}
    try:
        r['read_ledger'] = f'accepted（{len(BR.read_ledger(led))} 列）'
    except BR.RevError as e:
        r['read_ledger'] = 'RevError: ' + str(e)[:60]
    except Exception as e:
        r['read_ledger'] = f'未處理例外 {type(e).__name__}: {str(e)[:60]}'
    if not r['read_ledger'].startswith('accepted（3'):                        # 被擋或異常的才跑命令列（通過的會進到重計算）
        BR.LEDGER = led
        lg = D / 'lk.csv'; shutil.copy2(M.LOG, lg); b = lg.read_bytes()
        for flag, m in (('--month', '2026-09'),):
            try:
                r['cli_rc'] = M.main([flag, m, '--log', str(lg), '--asof', '2026-12-19', '--work', str(D / 'w')])
            except Exception as e:
                r['cli_rc'] = f'未處理例外 {type(e).__name__}'
        try:
            r['status_rc'] = M.main(['--status', '--log', str(lg), '--asof', '2026-12-19'])
        except Exception as e:
            r['status_rc'] = f'未處理例外 {type(e).__name__}'
        r['log_unchanged'] = lg.read_bytes() == b
        try:
            r['register_2026-12'] = BR.register('2026-12', os.environ['S158_CACHE_DIR'], led)['result'] + ' (BAD)'
        except BR.RevError as e:
            r['register_2026-12'] = 'RevError'
        except Exception as e:
            r['register_2026-12'] = f'未處理例外 {type(e).__name__}'
        BR.LEDGER = REAL_LEDGER
    return r

L = lambda b: b.splitlines(keepends=True)
cases = {
 '0 對照：未動': dict(),
 '1a 改舊列（第 2 列 rows 欄）': dict(ledger_bytes=lambda b: b.replace(b'\t428272\t', b'\t428273\t')),
 '1b 改舊列（第 1 列 sha 一個字元）': dict(ledger_bytes=lambda b: b.replace(b'7f6df7de', b'7f6df7df')),
 '1c 改最後一列（來源 blob 一個字元）': dict(ledger_bytes=lambda b: b[:-2] + (b'0' if b[-2:-1] != b'0' else b'1') + b'\n'),
 '1d 改表頭': dict(ledger_bytes=lambda b: b.replace(b'version\t', b'Version\t')),
 '1e 兩列對調': dict(ledger_bytes=lambda b: b''.join([L(b)[0], L(b)[2], L(b)[1], L(b)[3]])),
 '1f 換行改 CRLF': dict(ledger_bytes=lambda b: b.replace(b'\n', b'\r\n')),
 '2a 刪最後一列': dict(ledger_bytes=lambda b: b''.join(L(b)[:-1])),
 '2b 刪中間一列': dict(ledger_bytes=lambda b: b''.join(L(b)[:2] + L(b)[3:])),
 '2c 刪到只剩表頭': dict(ledger_bytes=lambda b: L(b)[0]),
 '2d 登記檔變 0 位元組': dict(ledger_bytes=lambda b: b''),
 '2e 登記檔整個不見': dict(drop_ledger=True),
 '3a 未經 --register 追加一列': dict(ledger_bytes=lambda b: b + b'2026-12\tx.csv\t' + b'0' * 64 + b'\t1\t\n'),
 '3b 追加一列且最後沒有換行': dict(ledger_bytes=lambda b: b + b'2026-12\tx.csv\t' + b'0' * 64 + b'\t1\t'),
 '3c 追加重複版本列': dict(ledger_bytes=lambda b: b + L(b)[-1]),
 '4a 缺鎖定檔': dict(drop_lock=True),
 '4b 鎖定檔清空（只剩註解）': dict(lock_text=lambda t: ''.join(x + '\n' for x in t.splitlines() if x.startswith('#'))),
 '4c 鎖定檔少最後一行': dict(lock_text=lambda t: ''.join(x + '\n' for x in t.splitlines()[:-1])),
 '4d 鎖定檔多一行': dict(lock_text=lambda t: t + '4\t' + '0' * 64 + '\n'),
 '4e 鎖定檔兩行對調': dict(lock_text=lambda t: ''.join(x + '\n' for x in (t.splitlines()[:2] + [t.splitlines()[3], t.splitlines()[2], t.splitlines()[4]]))),
 '5 蓄意：追加一列並自己補鎖定行（鎖定檔本身擋不住，靠 code.sha256／git）': dict(
     ledger_bytes=lambda b: b + b'2026-12\tx.csv\t' + b'0' * 64 + b'\t1\t\n',
     lock_text=lambda t: t + '4\t' + hashlib.sha256(REAL_LEDGER.read_bytes() + b'2026-12\tx.csv\t' + b'0' * 64 + b'\t1\t\n').hexdigest() + '\n'),
}
n5['lock_cases'] = {k: lock_case(k, **v) for k, v in cases.items()}

# 正常登記流程：登記檔只留前兩版（2026-09、2026-10），用工具 --register 2026-11 → 登記檔與鎖定檔應與正式檔逐位元組相同
d = D / 'reg'; shutil.rmtree(d, ignore_errors=True); (d / 'cache' / 'revenue').mkdir(parents=True)
for f in ('panel_cs.npz', 'innov.npz', 'tw_revenue_ext.csv', 'e50_ohlc.csv'):
    os.symlink(Path(os.environ['S158_CACHE_DIR']) / f, d / 'cache' / f)
led = TT.temp_ledger(d, rows=2)
lock_before = BR.lock_path(led).read_bytes()
try:
    res = BR.register('2026-11', d / 'cache', led)
    reg = dict(result=res['result'], sha256=res['sha256'],
               ledger_equals_official=led.read_bytes() == REAL_LEDGER.read_bytes(),
               lock_prefix_unchanged=BR.lock_path(led).read_bytes().startswith(lock_before),
               lock_entries_equal_official=[x for x in BR.lock_path(led).read_text().splitlines() if x and not x.startswith('#')]
               == [x for x in BR.lock_path(REAL_LEDGER).read_text().splitlines() if x and not x.startswith('#')],
               again=BR.register('2026-11', d / 'cache', led)['result'])
    try:
        BR.register('2027-01', d / 'cache', led); reg['skip_month'] = 'accepted (BAD)'
    except BR.RevError as e:
        reg['skip_month'] = 'RevError'
except BR.RevError as e:
    reg = 'RevError: ' + str(e)
n5['register_flow'] = reg
out['n5'] = n5
out['official_unchanged'] = dict(ledger=hashlib.sha256(REAL_LEDGER.read_bytes()).hexdigest()[:8], lock=hashlib.sha256(BR.lock_path(REAL_LEDGER).read_bytes()).hexdigest()[:8],
                                 log=hashlib.sha256(M.LOG.read_bytes()).hexdigest()[:8])
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
