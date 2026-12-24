#!/usr/bin/env python3
"""ky_alert_check.py、ky_rev_census.py 的測試（合成營收檔、合成 git 倉庫、合成名單；不讀正式資料）。用法：python3 -I -B test_ky_alert_check.py"""
import os, sys, json, tempfile, subprocess, importlib.util
H = os.path.dirname(os.path.abspath(__file__))
def load(n):
    sp = importlib.util.spec_from_file_location(n, os.path.join(H, n + '.py')); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
ky = load('ky_alert_check'); kc = load('ky_rev_census')
fails = 0
def chk(name, ok):
    global fails; print(('PASS ' if ok else 'FAIL ') + name); fails += (not ok)
def months(a, b):
    y, m = map(int, a.split('-')); out = []
    while f'{y:04d}-{m:02d}' <= b:
        out.append(f'{y:04d}-{m:02d}'); m += 1
        if m == 13: y, m = y + 1, 1
    return out
with tempfile.TemporaryDirectory() as T:
    base = os.path.join(T, 'rev.csv')
    with open(base, 'w', encoding='utf-8') as f:
        f.write('month,market,code,name,revenue_k_twd\n')
        for i, m in enumerate(months('2022-01', '2026-09')):
            f.write(f'{m}-01,sii,1111,一般,{1000 + i * 7 + (i % 5) * 3}\n')
            f.write(f'{m}-01,sii,4444,丁-KY,{2000 + i * 11 + (i * i) % 17 * 9}\n')            # 上市 KY，營收齊全
            f.write(f'{m}-01,otc,5555,戊-KY,{500 + i * 3 + (i % 4)}\n')                  # 上櫃 KY
            if m >= '2025-01': f.write(f'{m}-01,sii,6666,己-KY,{300 + i}\n')             # 上市 KY，月份不足
            f.write(f'{m}-01,sii,7777,F-庚,{0 if m == "2026-09" else 900 + i * 2 + (i % 2)}\n')   # 最新月營收 0 → 不算有值
    repo = os.path.join(T, 'repo'); os.makedirs(os.path.join(repo, 'data', 'mops', 'revenue_hist'))
    with open(os.path.join(repo, 'data', 'mops', 'revenue_hist', '2026-10_twse.csv'), 'w', encoding='utf-8') as f:
        f.write('stock_id,name,period,當月營收\n1111,一般,2026-10,1500\n4444,丁-KY,2026-10,2700\n6666,己-KY,2026-10,330\n7777,F-庚,2026-10,1000\n')
    env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid')
    for c in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 't']):
        subprocess.run(['git', '-C', repo] + c, check=True, env=env, capture_output=True)
    dl = os.path.join(T, 'dl.json'); json.dump([{'Code': '8888', 'Company': '辛-KY'}], open(dl, 'w'))
    ky.DELIST = dl; ky.REV_N0_SHA = ky.fsha(base); ky.MAKE_LIST_SHA = ky.fsha(ky.MAKE_LIST)
    L = os.path.join(T, 'L.json'); json.dump({'top20': [{'code': '1111', 'name': '一般', 'rank': 1}, {'code': '4444', 'name': '丁-KY', 'rank': 2}], 'f1': [{'code': '1111', 'name': '一般'}]}, open(L, 'w'))
    out = os.path.join(T, 'o.json'); log = os.path.join(T, 'log.csv')
    rc = ky.main(['2026-11-12', L, out, '--repo', repo, '--rev-csv', base, '--log', log]); r = json.load(open(out))
    chk('補充月份照名單程式取 2026-10', r['supplement_months'] == ['2026-10'] and r['latest_rev_month'] == '2026-10')
    chk('(a) top20 出現 KY 4444 → 示警', [h['code'] for h in r['a_list_hits']] == ['4444'])
    chk('(b) 可算分數的 KY 上市只有 4444（6666 月份不足；7777 最新前一月營收 0 也被剔除則不足）', r['b_score_ky_sii'] == ['4444'])
    chk('(b) 上櫃 5555 只列參考、不示警', '5555' not in r['b_score_ky_sii'] and all('上櫃' not in a for a in r['alerts']))
    chk('有示警時結束碼 10、result＝ALERT', rc == 10 and r['result'] == 'ALERT')
    chk('(b′) 6666 列在離湊滿最近的名單', any(x['code'] == '6666' for x in r['b_next5_sii_months_short']))
    json.dump({'top20': [{'code': '1111', 'name': '一般'}], 'f1': []}, open(L, 'w'))
    os.remove(os.path.join(repo, 'data', 'mops', 'revenue_hist', '2026-10_twse.csv'))
    subprocess.run(['git', '-C', repo, 'commit', '-q', '-am', 'rm'], check=True, env=env, capture_output=True)
    rc2 = ky.main(['2026-11-12', L, out, '--repo', repo, '--rev-csv', base, '--log', log]); r2 = json.load(open(out))
    chk('最新營收月營收 0 的不算有值（7777 不在 b）', '7777' not in r2['b_score_ky_sii'])
    rc3 = ky.main(['2026-11-12', os.path.join(T, 'nope.json'), out, '--repo', repo, '--rev-csv', base, '--log', log]); r3 = json.load(open(out))
    chk('名單檔讀不到 → 檢查失敗、結束碼 1（不是無示警）', rc3 == 1 and r3['result'] == '檢查失敗')
    rc4 = ky.main(['2026-11-12', L, out, '--repo', os.path.join(T, 'norepo'), '--rev-csv', base, '--log', log]); r4 = json.load(open(out))
    chk('上游倉庫讀不到 → 檢查失敗', rc4 == 1 and r4['result'] == '檢查失敗')
    rc5 = ky.main(['2026-11-12', L, out, '--rev-csv', base, '--log', log]); r5 = json.load(open(out))
    chk('沒給 --repo → 檢查失敗', rc5 == 1 and r5['result'] == '檢查失敗')
    ky.REV_N0_SHA = '0' * 64
    ky.main(['2026-11-12', L, out, '--repo', repo, '--rev-csv', base, '--log', log]); r6 = json.load(open(out))
    chk('基底營收檔雜湊不同 → 示警請跑普查', any('ky_rev_census' in a for a in r6['alerts']))
    import csv as _csv
    chk('紀錄檔每次附加一列（含檢查失敗）', len(list(_csv.reader(open(log, encoding='utf-8')))) == 7)
    oc = os.path.join(T, 'c.json'); rcc = kc.main([base, oc]); c = json.load(open(oc))
    chk('普查：KY 代號 4 家（4444、5555、6666、7777）', rcc == 0 and c['ky_codes'] == 4 and set(c['by_code']) == {'4444', '5555', '6666', '7777'})
    rcc2 = kc.main([os.path.join(T, 'nope.csv'), oc]); chk('普查：檔案讀不到 → 檢查失敗', rcc2 == 1 and json.load(open(oc))['result'] == '檢查失敗')
print('合計不通過', fails); sys.exit(1 if fails else 0)
