#!/usr/bin/env python3
"""disp_0815_compare.py v2 的測試（只用暫存資料夾的合成檔；不讀正式名單、不讀 C4-D 正式目錄）。用法：python3 -I -B test_disp_0815_compare.py
涵蓋稽核部必改 P1～P5 與建議（MON_REBALANCE_0113_R2_REVIEW.txt）。"""
import os, sys, json, tempfile, importlib.util, io, contextlib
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
def run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): rc = dc.main(args)
    return rc, buf.getvalue()
with tempfile.TemporaryDirectory() as T:
    lj = os.path.join(T, 'L.json'); json.dump({'sig_date': '2027-01-12', 'exec_date': '2027-01-13'}, open(lj, 'w'))
    lj_noexec = os.path.join(T, 'L0.json'); json.dump({'sig_date': '2027-01-12', 'exec_date': None}, open(lj_noexec, 'w'))
    lc = os.path.join(T, 'L.csv')
    open(lc, 'w', encoding='utf-8').write('區塊,名次,代號,名稱\nF1買進,1,1111,甲\n持股_賣出,,2222,乙\n持股_續抱,,3333,丙\nL_MA前20,1,1111,甲\nL_MA前20,5,4444,丁\n')
    out = os.path.join(T, 'o.json')
    A = os.path.join(T, 'A')
    # 舊快照：01-12 18:30 台北（10:30Z）＝下單日 06:00 以前
    snap(A, '20270112T103000000Z', 'twse', [('3333', '丙', '2027-01-05', '2027-01-06', '2027-01-14')])
    snap(A, '20270112T103300000Z', 'tpex', [('2222', '乙', '2027-01-12', '2027-01-13', '2027-01-19')])
    R = os.path.join(T, 'R'); os.makedirs(R)
    # 08:52 開放資料（00:52Z）比舊快照新
    json.dump([{'Date': '1160112', 'Code': '1111', 'Name': '甲', 'DispositionPeriod': '116/01/13～116/01/19'},
               {'Date': '1160112', 'Code': '4444', 'Name': '丁', 'DispositionPeriod': '116/01/13～116/01/19'},
               {'Date': '1160105', 'Code': '3333', 'Name': '丙', 'DispositionPeriod': '116/01/06～116/01/14'}], open(os.path.join(R, '20270113T005200Z_twse_punish.json'), 'w'))
    rc, txt = run(['--list-json', lj, '--list', lc, '--snap-dir', A, '--openapi-raw-dir', R, '--out', out]); r = json.load(open(out))
    chk('P1 舊快照＋較新的開放資料 → 上市用開放資料並標示來源', r['markets']['twse']['kind'] == 'openapi_raw' and r['markets']['twse']['status'] == 'fresh')
    chk('P2 第一行印狀態「已更新，新增：1111 甲」、結束碼 10', txt.splitlines()[0].startswith('【已更新，新增：1111 甲】') and rc == 10)
    chk('P2 第一行含抓取時間（台北）與最新公告日', '2027-01-13 08:52' in txt.splitlines()[0] and '2027-01-12' in txt.splitlines()[0])
    chk('建議：只在前 20 名的 4444 另列，不算新增', [x['code'] for x in r['new_buy_sell'] if x['market'] == 'twse'] == ['1111'] and any(x['code'] == '4444' for x in r['new_other_blocks']))
    chk('P4 上櫃是舊資料：另印一行，不影響上市狀態', '上櫃另註' in txt and rc == 10)
    chk('P5 下單日仍在處置的名單股印出代號與名稱並標核對', '3333 丙' in txt and '昨晚應已提醒，請核對' in txt and any(x['code'] == '3333' for x in r['list_in_disposal_on_exec_date']))
    # 只有舊快照（早上全部失敗、也沒有 08:52）→ 還沒更新、結束碼 3
    rc2, txt2 = run(['--list-json', lj, '--list', lc, '--snap-dir', A, '--out', out]); r2 = json.load(open(out))
    chk('P2 上市只有下單日 06:00 以前的資料 → 還沒更新、結束碼 3（不是 0）', rc2 == 3 and txt2.startswith('【還沒更新】') and r2['status'] == '還沒更新')
    # 有新快照、沒有新增
    B = os.path.join(T, 'B'); snap(B, '20270113T001500000Z', 'twse', [('9999', '外', '2027-01-12', '2027-01-13', '2027-01-19'), ('3333', '丙', '2027-01-05', '2027-01-06', '2027-01-14')])
    rc3, txt3 = run(['--list-json', lj, '--list', lc, '--snap-dir', A, '--snap-dir', B, '--out', out])
    chk('上市 08:15 新快照、名單內沒有新增 → 已更新沒有新增、結束碼 0', rc3 == 0 and txt3.startswith('【已更新，沒有新增處置股】'))
    # 上市公告日不新（多天沒有新公告）也算已更新：只看抓取時間
    Cdir = os.path.join(T, 'C'); snap(Cdir, '20270113T001500000Z', 'twse', [('3333', '丙', '2027-01-05', '2027-01-06', '2027-01-14')])
    rc4, txt4 = run(['--list-json', lj, '--list', lc, '--snap-dir', Cdir, '--out', out])
    chk('P2 判斷看抓取時間不看公告日：最新公告日 01-05 仍為已更新', rc4 == 0 and txt4.startswith('【已更新'))
    chk('P4 完全沒有上櫃資料 → 另印一行，上市結果不被蓋掉', '上櫃另註：上櫃：沒有任何資料' in txt4 and rc4 == 0)
    # P3 下單日空的
    rc5, txt5 = run(['--list-json', lj_noexec, '--list', lc, '--snap-dir', B, '--out', out])
    chk('P3 名單 json 的下單日是空的、又沒給 --exec-date → 輸入錯誤、結束碼 1', rc5 == 1 and '沒有下單日' in txt5)
    rc6, _ = run(['--list-json', lj_noexec, '--list', lc, '--snap-dir', B, '--exec-date', '2027-01-13', '--out', out])
    chk('P3 明寫 --exec-date 就可以跑', rc6 == 0)
    # 解析失敗：上市有解析失敗 → 還沒更新
    Ddir = os.path.join(T, 'D'); snap(Ddir, '20270113T001500000Z', 'twse', [('1111', '甲', '2027-13-45', '2027-01-13', '2027-01-19')])
    rc7, txt7 = run(['--list-json', lj, '--list', lc, '--snap-dir', Ddir, '--out', out]); r7 = json.load(open(out))
    chk('建議：上市有解析失敗 → 還沒更新並印出筆數', rc7 == 3 and r7['markets']['twse']['parse_fail'] == 1 and '解析失敗 1 筆' in txt7)
    rc8, _ = run(['--list-json', os.path.join(T, 'nope.json'), '--list', lc, '--snap-dir', B, '--out', out])
    chk('名單讀不到 → 輸入錯誤、結束碼 1', rc8 == 1)
    E = os.path.join(T, 'E'); snap(E, '20270113T001500000Z', 'twse', [])
    rc9, txt9 = run(['--list-json', lj, '--list', lc, '--snap-dir', E, '--out', out])
    chk('Q1 上市名單抓到但是空的 → 還沒更新、結束碼 3、印請人工確認', rc9 == 3 and txt9.startswith('【還沒更新】') and '上市名單是空的，請人工確認' in txt9)
    chk('民國期間格式轉換', dc.parse_period('116/01/13～116/01/19') == ('2027-01-13', '2027-01-19') and dc.parse_period('1160113~1160119') == ('2027-01-13', '2027-01-19'))
print('合計不通過', fails); sys.exit(1 if fails else 0)
