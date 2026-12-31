#!/usr/bin/env python3
"""python3 -I -B test_run_source_check.py　全部用暫存資料夾與假程式，不連網、不碰正式檔。"""
import datetime as dt, importlib.util, json, tempfile
from pathlib import Path
s = importlib.util.spec_from_file_location('m', Path(__file__).resolve().parent / 'run_source_check.py'); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
bad = 0; HD = 'date,official_status\n'
def t(n, ok):
    global bad; bad += not ok; print('過　' if ok else '不過', n)
def case(day='2027-01-04', hm=(9, 12), bd=True, r0815=('ok', 'ok'), man=(('200', '1'), ('200', '1')), stopped=None, log='', status='twse:ok/200 tpex:ok/200 twt49u:ok/200', write=True, dry=False):
    with tempfile.TemporaryDirectory() as T:
        S = Path(T); y, mo, d = map(int, day.split('-')); got = []
        for x in ('agents/c4d/disp_openapi_pipeline', 'agents/c4d/disp_openapi', 'agents/audit_daily'): (S / x).mkdir(parents=True)
        if r0815: (S / 'agents/c4d/disp_openapi_pipeline/runs.jsonl').write_text(''.join(json.dumps(dict(asof=day, slot='08:15', host=h, status=z)) + '\n' for h, z in zip((m.T, m.X), r0815)))
        if man: (S / 'agents/c4d/disp_openapi/MANIFEST.csv').write_text('utc,tag,name,url,http,bytes,sha256,valid_json\n' + ''.join(f"{day.replace('-', '')}T005252Z,0852,n,https://{h}/v1/x,{c},1,x,{v}\n" for h, (c, v) in zip((m.T, m.X), man)))
        sp = S / f'raw/official/openapi_daily/{day}/STOPPED_HOSTS.txt'
        if stopped: sp.parent.mkdir(parents=True); sp.write_text(stopped)
        L = S / 'agents/audit_daily/source_check_log.csv'; L.write_text(HD + log)
        def call(c):
            got.append(c)
            if write: L.open('a').write(f"{day},{'未連網' if '--no-fetch' in c else status}\n")
        rc = m.main(['--tsd', 'x'] + (['--dry'] if dry else []), S=S, now=dt.datetime(y, mo, d, *hm, tzinfo=m.TPE), bd=lambda *_: bd, call=call)
        return rc, (None if not got else '--no-fetch' in got[0]), sp.read_text() if sp.exists() else ''
t('平常日：連網、結束碼 0、不寫 STOPPED_HOSTS', case() == (0, False, ''))
t('08:59 不跑', case(hm=(8, 59))[:2] == (4, None)); t('06:49 不跑', case(hm=(6, 49))[:2] == (4, None)); t('18:00 不跑', case(hm=(18, 0))[:2] == (4, None))
t('非交易日不跑、不連網', case(bd=False)[:2] == (9, None))
t('1/7、1/13 不連網', case('2027-01-07')[:2] == (10, True) and case('2027-01-13')[:2] == (10, True))
t('今天已連過就不再跑', case(log='2027-01-04,twse:ok/200\n')[:2] == (0, None))
t('今天只有未連網的列，仍可跑', case(log='2027-01-04,未連網\n')[:2] == (0, False))
t('08:15 上市硬擋 → 不連', case(r0815=('hard_blocked', 'ok'))[:2] == (10, True)); t('08:15 櫃買硬擋 → 不連', case(r0815=('ok', 'hard_blocked'))[:2] == (10, True))
t('08:15 只是逾時（fail）→ 照連', case(r0815=('fail', 'ok'))[:2] == (0, False))
t('08:52 回 307 → 不連', case(man=(('307', '0'), ('200', '1')))[:2] == (10, True)); t('08:52 回 200 但內容不是 JSON → 不連', case(man=(('200', '1'), ('200', '0')))[:2] == (10, True))
t('08:52 回 525 或 curl_28 → 照連', case(man=(('525', '0'), ('curl_28', '0')))[:2] == (0, False))
t('STOPPED_HOSTS 寫 waf http=200 → 不連', case(stopped=m.X + ' 2027-01-04T01:00:00Z a waf http=200\n')[:2] == (10, True))
t('STOPPED_HOSTS 寫 http=403 → 不連', case(stopped=m.T + ' 2027-01-04T01:00:00Z a invalid http=403\n')[:2] == (10, True))
t('STOPPED_HOSTS 寫 curl_92 或 525 → 照連', case(stopped=f'{m.X} 2027-01-04T01:00:00Z a invalid http=curl_92\n{m.T} z a invalid http=525\n')[:2] == (0, False))
t('人手寫「回 WAF 頁…依遇擋即停該站」→ 不連', case(stopped=m.T + ' 今日 11:56（台北）v1 驗證時回 WAF 頁（見 MANIFEST 與 .rejected）；依遇擋即停該站，今晚不請求\n')[:2] == (10, True))
t('人手寫「WAF頁」沒有空格也認得', case(stopped=m.X + ' 回WAF頁\n')[:2] == (10, True))
t('別的主機（mopsfin）被擋 → 照連', case(stopped='mopsfin.twse.com.tw z a waf http=200\n')[:2] == (0, False))
t('08:15 與 08:52 都沒有紀錄 → 不連', case(r0815=None, man=None)[:2] == (10, True)); t('只有 08:52 有紀錄且正常 → 照連', case(r0815=None)[:2] == (0, False))
r = case(status='twse:ok/200 tpex:blocked/307 twt49u:skipped/'); t('比對自己被擋 → 記 STOPPED_HOSTS、結束碼 10', r[0] == 10 and r[2].startswith(m.X) and m.is_block(r[2]) and r[2].count('\n') == 1)
r = case(status='twse:ok/200 tpex:ok/200 twt49u:blocked/307'); t('主站被擋只記主站', r[0] == 10 and r[2].startswith(m.M + ' ') and m.T not in r[2])
t('比對只是逾時 → 不記、結束碼 0', case(status='twse:error/ tpex:ok/200 twt49u:ok/200') == (0, False, ''))
t('原程式沒留紀錄 → 結束碼 1', case(write=False)[0] == 1); t('--dry 不執行', case(dry=True)[:2] == (0, None))
print('全部過' if not bad else f'{bad} 項不過'); raise SystemExit(bool(bad))
