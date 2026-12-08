# MON-CBC2 複審反例測試（不連網）。沿用 mon_cbc_test.py 的假網站與工作複本（只執行其前置段，不跑其測試）。
# 用法：python3 -I -B mon_cbc_test2.py <raw/ext_macro_vintage> <scratch 工作目錄> <agents/data08/before>
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'mon_cbc_test.py'), encoding='utf-8').read()
exec(compile(_src[:_src.index('# =========================================================================== 第 5 點')], 'mon_cbc_test.py', 'exec'))

LINK = [('2026-12-23', '/tw/cp-302-199999-aaaaa-1.html', NOVT)]
HTML = '<html><head><title>系統維護中</title></head><body>本行網站系統維護中，請稍後再試。</body></html>'.encode()
EF15 = EFURL + 'EF15M01.csv'; EF17 = EFURL + 'EF17M01.csv'
def exit_code():   # 與 monthly_snapshot.py __main__ 相同規則（MON-CBC3：錯誤 1 ＞ 被擋 3 ＞ 未取得 2 ＞ 0）
    return 1 if M.run.errors else 3 if getattr(M.run, 'blocked', []) else 2 if getattr(M.run, 'unfetched', []) else 0
MAIN_SRC = MSRC[MSRC.index("if __name__ == '__main__':"):]
check('X0 exit_code() 與 monthly __main__ 規則一致（errors→1、blocked→3、unfetched→2）',
      MAIN_SRC.index('run.errors') < MAIN_SRC.index('run.blocked') < MAIN_SRC.index('run.unfetched') and 'sys.exit(3)' in MAIN_SRC and 'sys.exit(1)' in MAIN_SRC and 'sys.exit(2)' in MAIN_SRC)
def qfiles(w): return sorted(os.path.relpath(p, w) for p in glob.glob(os.path.join(w, 'quarantine/**/*'), recursive=True) if os.path.isfile(p))
def unf(w):
    p = os.path.join(w, 'snapshots/unfetched_events.jsonl')
    return [json.loads(l) for l in open(p, encoding='utf-8')] if os.path.exists(p) else []
def ncalls(fk, url): return [u for u, _ in fk.calls].count(url)

# ---------------------------------------------------------------- A. EF15 異常：照常寫表、記未取得、可補抓
print('== A. EF15 異常')
for nm, resp in (('A1', ('404', b'not found', '')), ('A2', ('500', HTML, '')), ('A3', ('200', HTML, '')), ('A4', ('200', b'', '')),
                 ('A5', ('200', '﻿"期間","某欄"\r\n"2026M10","1"\r\n'.encode(), ''))):
    w = make_work('w' + nm)
    fk = site(inject=LINK, pages={NOV_URL: release(), EF15: resp})
    out, errs, exc = run_monthly('20261223')
    in_snap = os.path.exists(os.path.join(w, 'cbc/snapshots/20261223/EF15M01.csv'))
    u = unf(w)
    check('%s EF15 回 %s%s：不當掉、2026-11 照常寫表、EF15 只請求 1 次、不留在 snapshots/、記未取得、結束碼 2' % (nm, resp[0], '（空檔）' if nm == 'A4' else '（表頭不符）' if nm == 'A5' else '（HTML）' if resp[1] == HTML else ''),
          exc is None and len(nov_row(w)) == 1 and ncalls(fk, EF15) == 1 and not in_snap and any('EF15' in e['what'] for e in u) and exit_code() == 2,
          (repr(exc), len(nov_row(w)), ncalls(fk, EF15), in_snap, [e['what'] for e in u], exit_code(), qfiles(w)))
    if nm == 'A4':   # 200 空檔：fetchlib 判 fail、根本不存檔，無需隔離
        check('A4′ 200 空檔：fetchlib 不存檔（snapshots/ 與 quarantine/ 皆無）', not in_snap and not qfiles(w), qfiles(w))
    elif resp[0] == '200':
        check('%s′ 200 壞檔進 quarantine/cbc/snapshots/20261223/（連同 .sha256、.fetched_at），不在 cbc/snapshots/' % nm,
              'quarantine/cbc/snapshots/20261223/EF15M01.csv' in qfiles(w) and 'quarantine/cbc/snapshots/20261223/EF15M01.csv.sha256' in qfiles(w), qfiles(w))
    rc, bo = build(w, '--verify')
    check('%s″ 之後 build --verify exit 0' % nm, rc == 0, bo.strip().splitlines()[-1][:100])
    # 同日補抓：網站恢復
    fk2 = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV)
    out2, errs2, exc2 = run_monthly('20261223')
    check('%s‴ 同日重跑（網站恢復）：EF15 重新請求 1 次並存入快照、2026-11 不重複追加' % nm,
          exc2 is None and ncalls(fk2, EF15) == 1 and P.ef_valid(open(os.path.join(w, 'cbc/snapshots/20261223/EF15M01.csv'), 'rb').read()) and len(nov_row(w)) == 1,
          (ncalls(fk2, EF15), len(nov_row(w))))

# ---------------------------------------------------------------- B. 新聞稿異常：該月未取得、不寫表、下次補抓
print('== B. 新聞稿異常')
for nm, resp, day2 in (('B1', ('404', b'not found', ''), '20261224'), ('B2', ('500', HTML, ''), '20261224'), ('B3', ('200', HTML, ''), '20261223'),
                       ('B4', ('200', HTML, ''), '20261224')):
    w = make_work('w' + nm)
    fk = site(inject=LINK, pages={NOV_URL: resp}, ef15=EF15_NOV, ef17=EF17_NOV)
    out, errs, exc = run_monthly('20261223')
    u = unf(w)
    check('%s 新聞稿回 %s%s：不當掉、不寫表、記「2026-11 新聞稿」未取得、無錯誤、結束碼 2、請求 1 次' % (nm, resp[0], '（HTML）' if resp[1] == HTML else ''),
          exc is None and not nov_row(w) and any('2026-11' in e['what'] for e in u) and not errs and exit_code() == 2 and ncalls(fk, NOV_URL) == 1,
          (repr(exc), [e['what'] for e in u], errs[:1], exit_code(), ncalls(fk, NOV_URL)))
    if resp[0] == '200':
        check('%s′ 維護頁進 quarantine、cbc/snapshots/ 無 cp 檔' % nm, any('cp-302-199999' in q for q in qfiles(w))
              and not os.path.exists(os.path.join(w, 'cbc/snapshots/20261223/cp-302-199999-aaaaa-1.html')), qfiles(w))
    rc, bo = build(w, '--verify'); check('%s″ build --verify exit 0（維護頁不參與重建）' % nm, rc == 0, bo.strip().splitlines()[-1][:80])
    fk2 = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV, ef17=EF17_NOV)
    out2, errs2, exc2 = run_monthly(day2)
    nr = nov_row(w)
    check('%s‴ %s 再跑（網站恢復）：補抓寫表 6.9/7.02、公布日 2026-12-23、note 標 %s、--verify 通過、結束碼 0' % (nm, day2, day2),
          exc2 is None and len(nr) == 1 and nr[0]['m1b_yoy'] == '6.9' and nr[0]['release_date'] == '2026-12-23' and nr[0]['note'].startswith('monthly_snapshot ' + day2)
          and '重建核對' in out2 and exit_code() == 0, (nr[0]['note'][:40] if nr else errs2[:1], exit_code()))
    rc, bo = build(w); check('%s⁗ 補抓後 build 預設模式 exit 0、現表不變' % nm, rc == 0, bo.strip().splitlines()[-1][:60])

# 既有壞快照（例如舊版程式留下的維護頁）：先隔離再抓一次
print('== C. 既有壞快照')
w = make_work('wC1')
d = os.path.join(w, 'cbc/snapshots/20261223'); os.makedirs(d)
open(os.path.join(d, 'EF15M01.csv'), 'wb').write(HTML); open(os.path.join(d, 'cp-302-199999-aaaaa-1.html'), 'wb').write(HTML)
rc0, bo0 = build(w, '--out', os.path.join(w, 'x.csv'))
check('C1 快照目錄內有壞 EF15 與壞 cp（無清單頁）：build 不當掉、列出「略過」、重建 232 列與現表逐位元組相同',
      rc0 == 0 and '略過' in bo0 and open(os.path.join(w, 'x.csv'), 'rb').read() == open(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'), 'rb').read(),
      [l for l in bo0.splitlines() if '略過' in l][:3])
rc1, bo1 = build(w, '--verify'); check('C2 同上 --verify exit 0', rc1 == 0, rc1)
fk = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV, ef17=EF17_NOV)
out, errs, exc = run_monthly('20261223')
check('C3 monthly 遇既有壞快照：兩檔先隔離、各重抓 1 次、2026-11 寫表、EF15 核對 ok、結束碼 0',
      exc is None and ncalls(fk, EF15) == 1 and ncalls(fk, NOV_URL) == 1 and len(nov_row(w)) == 1 and 'EF15 核對 ok' in out and exit_code() == 0
      and len([q for q in qfiles(w) if not q.endswith(('.sha256', '.fetched_at'))]) == 2, (qfiles(w), exit_code()))
# 壞 EF17、截斷 EF15、壞 cp 混在真快照目錄
w = make_work('wC4')
d = os.path.join(w, 'cbc/snapshots/20261206')
open(os.path.join(d, 'EF17M01.csv'), 'wb').write(b'')
open(os.path.join(d, 'EF15M01.csv'), 'wb').write(open(os.path.join(SNAPD, 'EF15M01.csv'), 'rb').read()[:300])
open(os.path.join(d, 'cp-302-000001-zzzzz-1.html'), 'wb').write(b'\x00\xff garbage')
rc, bo = build(w, '--out', os.path.join(w, 'x.csv'))
check('C4 真快照目錄放入空 EF17、截斷 EF15、亂碼 cp：build exit 0、略過並報告、重建與現表相同',
      rc == 0 and open(os.path.join(w, 'x.csv'), 'rb').read() == open(os.path.join(REAL, 'cbc_m1b_m2_vintage.csv'), 'rb').read() and bo.count('  略過') >= 2,
      [l.strip()[:70] for l in bo.splitlines() if '略過' in l])

# ---------------------------------------------------------------- D. 403／429：立即停止、不重試；是否記未取得、結束碼
print('== D. 403／429')
for nm, url, code in (('D1', NOV_URL, '403'), ('D2', NOV_URL, '429'), ('D3', EF15, '403'), ('D4', EF15, '429')):
    w = make_work('w' + nm)
    fk = site(inject=LINK, pages={NOV_URL: release(), url: (code, b'blocked', '')}, ef15=EF15_NOV)
    out, errs, exc = run_monthly('20261223')
    urls = [u for u, _ in fk.calls]; i = urls.index(url)
    later = [u for u in urls[i + 1:] if 'www.cbc.gov.tw' in u]
    st = json.load(open(os.path.join(w, 'scripts/.stopped_hosts.json')))
    check('%s %s 回 %s：同網址 1 次、之後 cbc 0 次、寫 .stopped_hosts.json、不當掉、未寫表' % (nm, 'EF15' if url == EF15 else '新聞稿', code),
          exc is None and urls.count(url) == 1 and not later and 'www.cbc.gov.tw' in st and not nov_row(w), (urls.count(url), len(later)))
    u = unf(w)
    want = (lambda e: '2026-11' in e['what']) if url == NOV_URL else (lambda e: 'EF15' in e['what'] or '新聞稿清單' in e['what'])
    check('%s′ 記「未取得（403／429）」（新聞稿被擋須指名 2026-11）、寫入 unfetched_events.jsonl、結束碼 3' % nm,
          any(want(e) and '403' in e['reason'] for e in u) and exit_code() == 3,
          '未取得事件=%s；errors=%d；結束碼=%d；log 提及「被擋」=%s' % ([e['what'] for e in u], len(errs), exit_code(), '被擋' in out))
    fk2 = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV)
    out2, errs2, exc2 = run_monthly('20261224')
    check('%s″ 次日再跑：cbc 0 次請求（停站持續，不重試、不繞過）' % nm, not any('www.cbc.gov.tw' in u for u, _ in fk2.calls))
    check('%s‴ 次日再跑（停站中）：0 次 cbc 請求、仍記未取得（403／429）、結束碼 3、未寫表' % nm,
          exit_code() == 3 and any('403' in e['reason'] for e in M.run.unfetched) and not nov_row(w),
          '結束碼=%d；未取得事件=%s' % (exit_code(), [e['what'] for e in M.run.unfetched]))

w = make_work('wD5')
fk = site(inject=LINK, pages={NOV_URL: release(), NDC_LIST_URL: ('429', b'x', '')}, ef15=EF15_NOV, ef17=EF17_NOV)
out, errs, exc = run_monthly('20261223')
check('D5 只有國發會被擋（429）：央行 2026-11 照常寫表、國發會記未取得、結束碼 3、ws 後續 0 次',
      exc is None and len(nov_row(w)) == 1 and any('國發會' in e['what'] for e in M.run.unfetched) and exit_code() == 3
      and [u for u, _ in fk.calls if 'ws.ndc.gov.tw' in u][-1] == NDC_LIST_URL, (exit_code(), [e['what'] for e in M.run.unfetched]))
w = make_work('wD6')
fk = site(inject=LINK, pages={NOV_URL: release(), 'https://www.cbc.gov.tw/tw/lp-302-1-2-20.html': ('429', b'x', '')}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
check('D6 清單第 2 頁 429：2026-11 未寫表、記清單階段未取得、結束碼 3（清單頁 1 已取得也不得繼續抓新聞稿）',
      exc is None and not nov_row(w) and any('清單' in e['what'] for e in M.run.unfetched) and exit_code() == 3
      and NOV_URL not in [u for u, _ in fk.calls], [e['what'] for e in M.run.unfetched])
# 被擋前已追加的月份：保留且不被誤報；被擋的是較晚的月份
w = make_work('wD7')
DEC_URL = 'https://www.cbc.gov.tw/tw/cp-302-200000-ccccc-1.html'
fk = site(inject=[('2027-01-22', '/tw/cp-302-200000-ccccc-1.html', '115年12月金融情況')] + LINK, pages={NOV_URL: release(), DEC_URL: ('403', b'x', '')}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20270123')
check('D7 同次執行 2026-11 已追加後 2026-12 被 403：2026-11 列保留、只記 2026-12 未取得、結束碼 3',
      exc is None and len(nov_row(w)) == 1 and [e['what'] for e in M.run.unfetched if '新聞稿' in e['what']] == ['央行 2026-12 新聞稿'] and exit_code() == 3,
      [e['what'] for e in M.run.unfetched])
note('D7′ 被擋時跳過 --verify', '本次 log 含「重建核對」=%s；改用 build --verify 補驗 exit %d' % ('重建核對' in out, build(w, '--verify')[0]))

# ---------------------------------------------------------------- E. 新問題掃描
print('== E. 回歸')
w = make_work('wE1')
fk = site(inject=LINK, pages={NOV_URL: release(m1t='6.99')}, ef15=EF15_NOV, ef17=EF17_NOV)
out, errs, exc = run_monthly('20261223')
check('E1 文字≠表的真新聞稿：不被 looks_like_release 吞成「未取得」，仍為錯誤（結束碼 1）、原始檔留在快照', errs and exit_code() == 1
      and os.path.exists(os.path.join(w, 'cbc/snapshots/20261223/cp-302-199999-aaaaa-1.html')) and not qfiles(w), (len(errs), exit_code(), qfiles(w)))
w = make_work('wE2')
fk = site(inject=LINK, pages={NOV_URL: release(daily=False)}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
check('E2 無「日平均」的真新聞稿：仍為錯誤（結束碼 1），非未取得', errs and exit_code() == 1 and not qfiles(w))
w = make_work('wE3')
fk = site(inject=LINK, pages={NOV_URL: release(mutate=lambda h: h.replace('貨幣總計數', '貨幣總量'))}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
note('E3 央行改版（段名「貨幣總計數」改字）', '判為=%s；結束碼=%d；隔離=%s' % ('未取得' if M.run.unfetched else '錯誤' if errs else '寫表', exit_code(), bool(qfiles(w))))
w = make_work('wE4'); F.GAP = REAL_GAP
fk = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223')
lk = [json.loads(l) for l in open(os.path.join(w, 'scripts/request_lock_log.jsonl'), encoding='utf-8')]
gl = [x['gap_prev_start_s'] for x in lk if x.get('result') == 'request' and x.get('gap_prev_start_s')]
check('E4 正式 GAP 全流程：相鄰開始間隔最小 %.3f ≥3.2、逐一無重疊、正常結束碼 0' % min(gl), min(gl) >= 3.2 and exit_code() == 0 and len(nov_row(w)) == 1)
F.GAP = 0.0
w = make_work('wE5')
fk = site(inject=LINK, pages={NOV_URL: release()}, ef15=EF15_NOV)
out, errs, exc = run_monthly('20261223', dry=True)
check('E5 --dry：0 次請求、不寫表、不寫快照', exc is None and not fk.calls and not nov_row(w) and not os.path.exists(os.path.join(w, 'cbc/snapshots/20261223')))
check('E6 fetchlib.py、cbc_fetch_releases.py 未改（sha 同第一輪）', sha(os.path.join(SCRIPTS, 'fetchlib.py')).startswith('e477ed94') and sha(os.path.join(SCRIPTS, 'cbc_fetch_releases.py')).startswith('c36ca5d4'))

check('Z1 真實 csv／json／scripts sha 全未變、未新增快照目錄、無 quarantine/、未呼叫 curl',
      all(sha(p) == s for p, s in REAL_STATE.items()) and sorted(os.listdir(os.path.join(REAL, 'cbc/snapshots'))) == REAL_SNAPDIRS and not CURL_CALLS
      and not os.path.exists(os.path.join(REAL, 'quarantine')))
n = len(RES); f = [x for x, ok in RES if not ok]
print('\n合計 %d 項，PASS %d，FAIL %d %s' % (n, n - len(f), len(f), f))
