#!/usr/bin/env python3
"""disp_0815_compare.py 的測試（只用暫存資料夾的合成檔；不讀正式名單、不讀 C4-D 正式目錄）。用法：python3 -I -B test_disp_0815_compare.py"""
import os, sys, json, tempfile, importlib.util
H = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('dc', os.path.join(H, 'disp_0815_compare.py')); dc = importlib.util.module_from_spec(sp); sp.loader.exec_module(dc)
fails = 0
def chk(name, ok):
    global fails; print(('PASS ' if ok else 'FAIL ') + name); fails += (not ok)
HDR = 'market,code,name,announce_date,start_date,end_date,cumulative,reason,measure,content,first_seen_utc,received_utc\n'
def snap(d, ts, mk, rows):
    os.makedirs(os.path.join(d, 'snapshots'), exist_ok=True)
    with open(os.path.join(d, 'snapshots', f'{ts}_{mk}.csv'), 'w', encoding='utf-8') as f:
        f.write(HDR)
        for c, n, a, s, e in rows: f.write(f'{mk},{c},{n},{a},{s},{e},1,r,m,c,x,y\n')
with tempfile.TemporaryDirectory() as T:
    lj = os.path.join(T, 'L.json'); json.dump({'sig_date': '2027-01-12', 'exec_date': '2027-01-13'}, open(lj, 'w'))
    lc = os.path.join(T, 'L.csv')
    open(lc, 'w', encoding='utf-8').write('區塊,名次,代號,名稱\nF1買進,1,1111,甲\n持股_賣出,,2222,乙\n持股_續抱,,3333,丙\nL_MA前20,1,1111,甲\nL_MA前20,5,4444,丁\n')
    A = os.path.join(T, 'A'); B = os.path.join(T, 'B')
    snap(A, '20270112T103000000Z', 'twse', [('9999', '外', '2027-01-08', '2027-01-09', '2027-01-15'), ('3333', '丙', '2027-01-05', '2027-01-06', '2027-01-14')])
    snap(A, '20270113T001500000Z', 'twse', [('1111', '甲', '2027-01-12', '2027-01-13', '2027-01-19'), ('5555', '戊', '2027-01-12', '2027-01-13', '2027-01-19'),
                                            ('3333', '丙', '2027-01-05', '2027-01-06', '2027-01-14')])
    snap(B, '20270112T103300000Z', 'tpex', [('2222', '乙', '2027-01-12', '2027-01-13', '2027-01-19')])
    out = os.path.join(T, 'o.json')
    rc = dc.main(['--list-json', lj, '--list', lc, '--snap-dir', A, '--snap-dir', B, '--out', out]); r = json.load(open(out))
    chk('取各市場最晚一份快照（上市取 01-13 那份）', r['sources']['twse']['ts'] == '20270113T001500000Z')
    codes = {x['code']: x for x in r['new_announcements']}
    chk('公告日 ≥ 訊號日的才列入新增（9999、3333 舊公告不列）', set(codes) == {'1111', '5555', '2222'})
    chk('1111 標為買進＋前20名', codes['1111']['在名單'] == '買進、前20名' and codes['1111']['名單內'])
    chk('2222（上櫃）標為賣出', codes['2222']['在名單'] == '賣出')
    chk('5555 不在名單：列出但名單內＝否', codes['5555']['名單內'] is False)
    chk('名單內新增 2 筆、結束碼 10', r['n_new_in_list'] == 2 and rc == 10)
    inp = {x['code'] for x in r['list_in_disposal_on_exec_date']}
    chk('下單日仍在處置的名單代號含舊公告的 3333', inp == {'1111', '2222', '3333'})
    # 缺上櫃快照、改用開放資料原始 JSON 備援
    R = os.path.join(T, 'R'); os.makedirs(R)
    json.dump([{'Date': '1160112', 'SecuritiesCompanyCode': '2222', 'CompanyName': '乙', 'DispositionPeriod': '1160113~1160119'}], open(os.path.join(R, '20270113T005200Z_tpex_disposal.json'), 'w'))
    rc2 = dc.main(['--list-json', lj, '--list', lc, '--snap-dir', A, '--openapi-raw-dir', R, '--out', out]); r2 = json.load(open(out))
    chk('上櫃缺 C4-D 快照時改用開放資料 JSON（民國日期轉換正確）', r2['sources']['tpex']['kind'] == 'openapi_raw'
        and any(x['code'] == '2222' and x['announce_date'] == '2027-01-12' and x['end_date'] == '2027-01-19' for x in r2['new_announcements']))
    rc3 = dc.main(['--list-json', lj, '--list', lc, '--snap-dir', A, '--out', out]); r3 = json.load(open(out))
    chk('完全找不到上櫃：結束碼 2 並標明缺市場', rc3 == 2 and r3['missing_markets'] == ['tpex'])
    # 上市開放資料 JSON 的期間格式（115/12/18～115/12/24）
    chk('上市期間格式轉換', dc.parse_period('116/01/13～116/01/19') == ('2027-01-13', '2027-01-19'))
print('合計不通過', fails); sys.exit(1 if fails else 0)
