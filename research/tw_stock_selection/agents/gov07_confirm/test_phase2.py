#!/usr/bin/env python3
"""GOV07c 確認題　第二階段測試（封存鏈、事件與 0050 當日列、營收版本帳與快照、正式封存格式的組裝、前綴檢查、對照序列）。
只用合成資料（synth_gen.py 的 full 包 → synth_upstream.py 的合成上游倉庫）；不讀任何真實輸入檔、不對真實資料執行引擎或對照序列程式。
（benchlib 的程式檔本身是真的——p26 用它在合成的 0050 序列與利率檔上算合成的對照序列；不讀它預設的真實資料檔。）
用法：python3 -I -B test_phase2.py [--scratch <目錄>] [--keep]
N6～N8（2026-12-20）：p20 加停牌出處結構化與完整度放行程序；p22 加缺批分母（本月截止時版本帳內上月全部家數）、移除讀法乙開關的檢查。
A1～A7、S1～S17、D-220 ③④（2026-12-21）：p20 加年度檔（兩所公告→排定開市日、MON 收件、兩份不一致→7）、缺日暫收與官方補件、臨時休市補記（2027-06-09）、
  沒有 0050 列須 MON 收件（S1）；p21 加休市日的除息事件順延與 e50_step 單元測試；p22 加興櫃略過、未知市場拒絕、空快照；p24 加補列收件檔（S16）與執行條件（S17）；
  p25 改為寫死 benchlib 雜湊（不再由命令列給）、加位元組碼投毒、延伸檔規則與正式模式、尾端與中段 0050 停牌（甲、乙窗）。
R1～R7 中的 R2、R3、R5、R7（2026-12-22，D-232）：p20 加補記日上游有日 K（7）、補記 commit 時間早於最後封存包（7，D-233 T1）、年中新增交易日（7）、0050 事件三邊界（記缺 4）；p26 加 fwd_prefix 的 git 環境，以及 fwd_archive、fwd_events 讀上游 clone 不套用 refs/replace。
D-429（2026-12-26）：p22 加訊號日當天台北 20:00 首見的一家須收；加 p27 首見檔名時區（檔名是台北時間）：訊號日 21:59、22:00 收、22:01 不收、首見後 2 小時的更正取更正值、跨日檔名。
對應：p20＝封存鏈與收件條件（設計書 T6）；p21＝T10 的合成版；p22＝T7、T20；p23＝正式格式組裝＋進入點＋SEALED_LOG；p24＝T5、T19；p25、p26＝T9、T21 的合成部分。"""
import sys, os, csv, gzip, json, shutil, hashlib, argparse, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_revenue, fwd_inputs, fwd_events                 # noqa: E402

PY = [sys.executable, '-I', '-B']
BASE, END = '2027-01-29', '2027-08-31'
RESULTS = []


def sh(*cmd, ok=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if ok is not None and r.returncode != ok:
        raise AssertionError(f'結束碼 {r.returncode}（預期 {ok}）：{" ".join(map(str, cmd[2:7]))[-160:]} | {r.stdout[-300:]} | {r.stderr[-300:]}')
    return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def jload(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def test(fn):
    t = time.time()
    try:
        RESULTS.append((fn.__name__, 'PASS', fn() or ''))
    except Exception as e:                                   # noqa: BLE001
        RESULTS.append((fn.__name__, 'FAIL', f'{type(e).__name__}: {e}'))
    print(RESULTS[-1][1], RESULTS[-1][0], f'({time.time() - t:.1f}s)', RESULTS[-1][2], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scratch', default='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_run2')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    S = Path(a.scratch)
    if S.exists():
        shutil.rmtree(S)
    S.mkdir(parents=True)
    PF, UPD, FW = S / 'pack_full', S / 'up', S / 'forward'
    sh(*PY, HERE / 'synth_gen.py', '--out', PF, ok=0)
    sh(*PY, HERE / 'synth_upstream.py', '--pack', PF, '--out', UPD, ok=0)
    UP, SRC = UPD / 'upstream', UPD / 'init_src'
    commit = {r['date']: r['commit'] for r in rows(UPD / 'commits.csv')}
    truth = jload(UPD / 'TRUTH.json'); SC = jload(PF / 'truth' / 'SCENARIOS.json')
    cal = [x for x in (UPD / 'calendar_full.csv').read_text().split('\n')[1:] if x]     # 整份實際開市日（基準包的日曆只到 2026-12-31）
    CLO = truth['closure']['day']
    assert CLO not in cal and [x for x in (SRC / 'calendar.csv').read_text().split('\n')[1:] if x][-1] == '2026-12-31'
    days = [d for d in cal if '2026-12-31' < d <= END]
    ext = {r['rev_month']: r['actual_deadline'] for r in rows(SRC / 'deadline' / 'deadline_exceptions.csv') if r['apply'].strip() == '1'}
    sigs = {fwd_revenue.signal_day(cal, m, ext): m for m in ('2027-01', '2027-02', '2027-03', '2027-04', '2027-05', '2027-06', '2027-07')}
    AR = HERE / 'fwd_archive.py'
    nxt = lambda d: cal[cal.index(d) + 1]
    nxt_after = lambda x: min(d for d in cal if d > x)
    prev_of = lambda x: max(d for d in cal if d < x)
    shared = {}
    import datetime as _dt
    R7DAY = next(d for d in days if d > '2027-04-01' and _dt.date.fromisoformat(d).weekday() == 0 and prev_of(d) == str(_dt.date.fromisoformat(d) - _dt.timedelta(days=3)))

    def up_blob(c, path):
        return subprocess.run(['git', '-C', str(UP), 'cat-file', 'blob', f'{c}:{path}'], capture_output=True, env=dict(fwd_inputs.GIT_ENV), check=True).stdout

    def commit_with(base, path, data, date=None):
        """合成上游：在 base commit 上加（或換）一個檔，回傳新 commit（不動分支）；commit 時間預設同 base（date 可另給）。"""
        env = dict(fwd_inputs.GIT_ENV)
        env['GIT_COMMITTER_DATE'] = date or subprocess.run(['git', '-C', str(UP), 'show', '-s', '--format=%cI', base], capture_output=True, env=env, check=True).stdout.decode().strip()
        idx = S / 'tmp_index_d232'; e2 = dict(env, GIT_INDEX_FILE=str(idx))
        h = subprocess.run(['git', '-C', str(UP), 'hash-object', '-w', '--stdin'], input=data, capture_output=True, env=env, check=True).stdout.decode().strip()
        subprocess.run(['git', '-C', str(UP), 'read-tree', base], env=e2, check=True, capture_output=True)
        subprocess.run(['git', '-C', str(UP), 'update-index', '--add', '--cacheinfo', f'100644,{h},{path}'], env=e2, check=True, capture_output=True)
        t = subprocess.run(['git', '-C', str(UP), 'write-tree'], capture_output=True, env=e2, check=True).stdout.decode().strip(); idx.unlink()
        return subprocess.run(['git', '-C', str(UP), 'commit-tree', t, '-p', base, '-m', 'd232'], capture_output=True, env=env, check=True).stdout.decode().strip()

    def archive_day(F, d, ok=0, extra=(), c=None):
        return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', c or commit[d], '--now', f'{nxt(d)}T01:30:00Z', '--test-completeness-min', '0.97', *extra, ok=ok)

    def receipt(F, name, **kw):
        f = F / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', **kw), ensure_ascii=False)); return f

    def source(F, d, fmt, name, body, **kw):
        """合成的結構化官方出處：存檔檔案放 <F>/evidence/，出處檔寫到 S/src.json。"""
        ev = F / 'evidence' / name; ev.parent.mkdir(parents=True, exist_ok=True); ev.write_bytes(body)
        src = dict(format=fmt, date=d, agency='合成交易所', announce_date=d, doc_no_or_title='合成公告第 1 號', archive_file=name, archive_sha256=sha(ev), **kw)
        (S / 'src.json').write_text(json.dumps(src, ensure_ascii=False)); return src

    def p20_archive_chain():
        r = sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
               '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
               '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z', ok=0)
        sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
           '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
           '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', ok=2)             # 基準包不得重建
        archive_day(FW, days[0], ok=2)                       # A1：年度檔未封存 → 2027 年的日子不是實際開市日
        TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
        yc = lambda *x, ok=0: sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, *x, '--now', '2027-01-01T02:00:00Z', ok=ok)
        pv = json.loads(yc('--preview').stdout)
        assert pv['n_scheduled'] == len([d for d in cal if d[:4] == '2027']) + 1, pv           # 合成年度檔：排定開市日＝合成日曆＋臨時休市日
        bad_tp = S / 'tpex_bad.json'; import re; jt = jload(TPJ); jt['data']['html'] = re.sub(r'<tr><td class="x">合成休市日</td>.*?</tr>\r\n', '', jt['data']['html'], count=1, flags=re.S)
        bad_tp.write_text(json.dumps(jt, ensure_ascii=False), encoding='utf-8')
        r = sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', bad_tp, '--preview', ok=7); assert '不同' in r.stdout
        bad_tw = S / 'twse_bad.json'; j = jload(TWJ); j['data'].append(['2027-03-06', '補行交易日', '星期六補行交易。']); bad_tw.write_text(json.dumps(j, ensure_ascii=False))
        sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', bad_tw, '--tpex', TPJ, '--preview', ok=7)      # 規則外（補行交易）→ 停
        yc(ok=2)                                                                                  # 沒有 MON 收件檔
        receipt(FW, 'year_2027.json', kind='year_calendar', date='2027', evidence_sha256='0' * 64)
        yc('--receipt', 'year_2027.json', ok=2)                                                   # 收件檔所引雜湊不符
        receipt(FW, 'year_2027.json', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])
        yc('--receipt', 'year_2027.json', ok=0); yc('--receipt', 'year_2027.json', ok=2)          # 年度檔不得重做
        ym = jload(FW / 'inputs' / '_year_2027' / 'MANIFEST.json')
        assert ym['kind'] == 'year' and CLO in ym['scheduled'] and ym['notes'] == ['archived_on_or_after_dec01_of_previous_year']
        n_snap = 0
        for d in days:
            if d in sigs:                                    # 訊號日台北 22:10 的營收收件（用當晚的上游狀態）
                r = sh(*PY, AR, 'revsnap', '--forward', FW, '--upstream', UP, '--month', sigs[d], '--signal-day', d, '--commit', commit[d], '--now', f'{d}T14:10:00Z', ok=0)
                n_snap += 1
            if d == '2027-03-02':                            # 收件條件的反例（在複本上試，不污染主鏈）
                F2 = S / 'forward_neg'; shutil.copytree(FW, F2)
                env = dict(fwd_inputs.GIT_ENV)
                body = subprocess.run(['git', '-C', str(UP), 'cat-file', 'blob', f'{commit[d]}:data/universe/daily/{d}.csv'], capture_output=True, env=env).stdout.decode()
                L = body.split('\n')
                tw = [i for i, x in enumerate(L) if ',twse,' in x and x.split(',')[2][0] != '0' and len(x.split(',')[2]) == 4]
                variants = dict(short='\n'.join(x for i, x in enumerate(L) if i not in tw[:4]), no0050='\n'.join(x for x in L if f'{d}_0050,' not in x),
                                wrongdate=body.replace(f'{d}_1', '2027-03-01_1', 1).replace(f',{d},1', ',2027-03-01,1', 1), nohdr='\n'.join(L[1:]))
                got = {}
                for k, txt in variants.items():
                    h = subprocess.run(['git', '-C', str(UP), 'hash-object', '-w', '--stdin'], input=txt.encode(), capture_output=True, env=env).stdout.decode().strip()
                    base = subprocess.run(['git', '-C', str(UP), 'ls-tree', '-r', commit[d]], capture_output=True, env=env).stdout.decode()
                    new = '\n'.join((f'100644 blob {h}\t' + x.split('\t')[1]) if x.endswith(f'daily/{d}.csv') else x for x in base.strip().split('\n')) + '\n'
                    idx = S / 'tmp_index'
                    e2 = dict(env, GIT_INDEX_FILE=str(idx))
                    subprocess.run(['git', '-C', str(UP), 'read-tree', '--empty'], env=e2, check=True)
                    subprocess.run(['git', '-C', str(UP), 'update-index', '--index-info'], input=new.encode(), env=e2, check=True)
                    t = subprocess.run(['git', '-C', str(UP), 'write-tree'], capture_output=True, env=e2, check=True).stdout.decode().strip()
                    c2 = subprocess.run(['git', '-C', str(UP), 'commit-tree', t, '-m', k], capture_output=True, env=env, check=True).stdout.decode().strip()
                    idx.unlink()
                    r = archive_day(F2, d, ok=4, c=c2); got[k] = r.stdout.strip()[:60]
                    assert not (F2 / 'inputs' / d).exists()
                    if k == 'no0050':                        # N8：附結構化官方停牌出處才收
                        F3 = S / 'forward_neg3'; shutil.copytree(F2, F3)
                        r = archive_day(F3, d, ok=4, c=c2, extra=('--allow-no-0050', '合成：證交所公告 0050 停牌（測試）'))   # 自由文字不收
                        src = source(F3, d, 'GOV07C-SUSPENSION-0050-1', 'susp.pdf', b'synthetic suspension notice')
                        bad = dict(src, archive_sha256='0' * 64); (S / 'bad_src.json').write_text(json.dumps(bad))
                        archive_day(F3, d, ok=4, c=c2, extra=('--allow-no-0050', S / 'bad_src.json'))                          # 存檔雜湊不符不收
                        bad = {k_: v_ for k_, v_ in src.items() if k_ != 'doc_no_or_title'}; (S / 'bad_src.json').write_text(json.dumps(bad))
                        archive_day(F3, d, ok=4, c=c2, extra=('--allow-no-0050', S / 'bad_src.json'))                          # 缺文號不收
                        archive_day(F3, d, ok=4, c=c2, extra=('--allow-no-0050', S / 'src.json'))                              # S1：沒有 MON 收件檔不收
                        rcp = receipt(F3, f'susp_{d}.json', kind='suspension_0050', date=d, evidence_sha256=src['archive_sha256'])
                        src = dict(src, mon_receipt=dict(file=rcp.name, sha256=sha(rcp))); (S / 'src.json').write_text(json.dumps(src))
                        archive_day(F3, d, ok=0, c=c2, extra=('--allow-no-0050', S / 'src.json'))
                        man = jload(F3 / 'inputs' / d / 'MANIFEST.json')
                        assert 'no_0050_row_allowed' in man['notes'] and man['official_sources'][0]['agency'] == '合成交易所' and man['official_sources'][0]['kind'] == 'no_0050_row'
                        assert any(e_['path'] == 'evidence_susp.pdf' for e_ in man['files']); shutil.rmtree(F3)
                    if k == 'short':                         # N7：完整度不足的放行——官方出處＋MON 收件檔都在才收
                        F3 = S / 'forward_neg3'; shutil.copytree(F2, F3)
                        src = source(F3, d, 'GOV07C-COMPLETENESS-RELEASE-1', 'listed.csv', b'synthetic listed count', official_listed_count=dict(twse=900, tpex=800),
                                     mon_receipt=dict(file=f'release_{d}.json', sha256='0' * 64))
                        archive_day(F3, d, ok=4, c=c2, extra=('--release-low-completeness', S / 'src.json'))                   # 沒有 MON 收件檔
                        rcp = F3 / 'receipts' / f'release_{d}.json'; rcp.parent.mkdir(exist_ok=True)
                        rcp.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='completeness_release', date=d, evidence_sha256=src['archive_sha256'])))
                        archive_day(F3, d, ok=4, c=c2, extra=('--release-low-completeness', S / 'src.json'))                   # 收件檔雜湊不符
                        src['mon_receipt']['sha256'] = sha(rcp); (S / 'src.json').write_text(json.dumps(src))
                        nocnt = {k_: v_ for k_, v_ in src.items() if k_ != 'official_listed_count'}; (S / 'bad_src.json').write_text(json.dumps(nocnt))
                        archive_day(F3, d, ok=4, c=c2, extra=('--release-low-completeness', S / 'bad_src.json'))               # 缺官方家數
                        archive_day(F3, d, ok=0, c=c2, extra=('--release-low-completeness', S / 'src.json'))
                        man = jload(F3 / 'inputs' / d / 'MANIFEST.json')
                        assert man['completeness']['released'] is True and man['official_sources'][0]['mon_receipt_sha256'] == sha(rcp); shutil.rmtree(F3)
                assert '完整度' in got['short'] and '0050' in got['no0050'], got
                # A2：03-02 記缺後，03-03 只暫收（結束碼 6）、不跳日封存；03-02 以官方原始來源補件（MON 收件後）→ 03-02、03-03 依序封存
                r = archive_day(F2, '2027-03-03', ok=6); assert not (F2 / 'inputs' / '2027-03-03').exists() and (F2 / 'held' / '2027-03-03.json').is_file()
                archive_day(F2, '2027-03-03', ok=2)                                                  # 已暫收，不重收
                vv = json.loads(sh(*PY, AR, 'verify', '--forward', F2, ok=0).stdout); assert vv['next_due_day'] == d and vv['held_days'] == ['2027-03-03'], vv
                r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F2, '--end', '2027-03-03', '--work', S / 'work_held', '--init-repo', UP)
                assert r.returncode != 0 and not (S / 'work_held' / 'ASSEMBLY.json').exists()        # 待認定期間只封存不重播
                cv = F2 / 'evidence' / f'dk_{d}.csv'; cv.parent.mkdir(exist_ok=True); cv.write_bytes(body.encode())
                src = source(F2, d, 'GOV07C-OFFICIAL-DAILYK-1', f'raw_{d}.json', b'{"synthetic official raw response": 1}', converted_file=cv.name,
                             converted_sha256=sha(cv), mon_receipt=dict(file=f'odk_{d}.json', sha256='0' * 64))
                archive_day(F2, d, ok=4, extra=('--official-dailyk', S / 'src.json'))               # 沒有 MON 收件檔
                rcp = receipt(F2, f'odk_{d}.json', kind='official_dailyk', date=d, evidence_sha256=sha(cv))
                src['mon_receipt']['sha256'] = sha(rcp); (S / 'src.json').write_text(json.dumps(src))
                r = archive_day(F2, d, ok=0, extra=('--official-dailyk', S / 'src.json'))
                assert '2027-03-03' in r.stdout and 'from held' in r.stdout, r.stdout
                m2 = jload(F2 / 'inputs' / d / 'MANIFEST.json'); m3 = jload(F2 / 'inputs' / '2027-03-03' / 'MANIFEST.json')
                assert 'daily_from_official_source' in m2['notes'] and (F2 / 'inputs' / d / f'daily_{d}.csv').read_bytes() == body.encode()
                assert any(x.startswith('held_since') for x in m3['notes']) and m3['prev_manifest_sha256'] == sha(F2 / 'inputs' / d / 'MANIFEST.json')
                assert json.loads(sh(*PY, AR, 'verify', '--forward', F2, ok=0).stdout)['held_days'] == []
                shared['neg'] = got; shutil.rmtree(F2)
            if d == nxt_after(CLO):                            # A1：臨時休市日 CLO（年度檔列為開市、上游沒有日 K）
                archive_day(FW, d, ok=6)                     # 下一日只暫收
                ev = {}
                for k, ag in (('twse', '臺灣證券交易所'), ('tpex', '證券櫃檯買賣中心')):
                    f = FW / 'evidence' / f'closure_{k}.html'; f.parent.mkdir(exist_ok=True); f.write_bytes(f'synthetic {k} closure notice {CLO}'.encode())
                    ev[k] = dict(agency=ag, notice_date=f'{prev_of(CLO)}T20:00:00+08:00', notice_ref='合成公告', archive_file=f.name, archive_sha256=sha(f),
                                 retrieved_utc=f'{prev_of(CLO)}T13:00:00Z', source_location='合成網址', prepared_by='資料組')
                rec = dict(format='GOV07C-CLOSURE-1', closure_date=CLO, scope='全市場全日', sources=[ev['twse'], ev['tpex']])
                RF = S / 'closure.json'
                cl = lambda rec_, rc, ok, c=None: (RF.write_text(json.dumps(rec_, ensure_ascii=False), encoding='utf-8'),
                                                   sh(*PY, AR, 'closure', '--forward', FW, '--upstream', UP, '--record', RF, '--receipt', rc, '--commit', c or commit[d],
                                                      '--now', f'{d}T02:00:00Z', ok=ok))[1]
                cl(dict(rec, sources=[ev['twse']]), 'closure.json', 2)                                 # 只有一所的公告
                cl(dict(rec, scope='上市'), 'closure.json', 2)                                         # 不是全市場全日
                cl(rec, 'closure.json', 2)                                                             # 沒有 MON 收件檔
                RF.write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
                receipt(FW, 'closure.json', kind='closure', date=CLO, evidence_sha256=sha(RF))
                cl(dict(rec, closure_date=d), 'closure.json', 2)                                       # 不是下一個應封存日
                c_bad = commit_with(commit[d], f'data/universe/daily/{CLO}.csv', up_blob(commit[d], f'data/universe/daily/{prev_of(CLO)}.csv').replace(prev_of(CLO).encode(), CLO.encode()))
                r = cl(rec, 'closure.json', 7, c=c_bad); assert '有日 K' in r.stdout and not (FW / 'inputs' / f'_closure_{CLO}').exists(), r.stdout   # R2：上游有該日日 K → 停
                assert 'Traceback' not in r.stderr
                c_old = commit_with(commit[d], 'data/d233_t1.txt', b't1\n', date='2000-01-01T00:00:00 +0000')
                r = cl(rec, 'closure.json', 7, c=c_old); assert '早於' in r.stdout and not (FW / 'inputs' / f'_closure_{CLO}').exists(), r.stdout   # T1（D-233）
                r = cl(rec, 'closure.json', 0); assert f'closure {CLO}' in r.stdout and f'archived {d}' in r.stdout and 'from held' in r.stdout, r.stdout
                cl(rec, 'closure.json', 2)                                                             # 不得重補
                assert [x['closure_date'] for x in rows(FW / 'CLOSURE_LIST.csv')] == [CLO]
                assert jload(FW / 'inputs' / f'_closure_{CLO}' / 'MANIFEST.json')['upstream_commit'] == commit[d]
                shared['r2'] = True
                continue
            if d == R7DAY:                                   # D-232 R7、R3（在複本上試）
                F5 = S / 'forward_d232'; shutil.copytree(FW, F5)
                sat = str(_dt.date.fromisoformat(d) - _dt.timedelta(days=2)); body = up_blob(commit[d], f'data/universe/daily/{d}.csv')
                c7 = commit_with(commit[d], f'data/universe/daily/{sat}.csv', body.replace(d.encode(), sat.encode()))
                r = archive_day(F5, d, ok=7, c=c7); assert sat in r.stdout and '年中新增交易日' in r.stdout and not (F5 / 'inputs' / d).exists(), r.stdout
                r = sh(*PY, AR, 'day', '--forward', F5, '--upstream', UP, '--date', sat, '--commit', c7, '--now', f'{d}T01:30:00Z', ok=7); assert '年中新增交易日' in r.stdout
                sh(*PY, AR, 'day', '--forward', F5, '--upstream', UP, '--date', sat, '--commit', commit[d], '--now', f'{d}T01:30:00Z', ok=2)   # 上游沒有該日 → 照舊 2
                pd5 = prev_of(d); pc = fwd_events.e50_close((F5 / 'inputs' / pd5 / f'daily_{pd5}.csv').read_bytes(), pd5); assert pc == pc and pc > 0
                exh = 'date,stock_id,pre_close,ref_price,value,kind,open_base,limit_up,limit_down,ex_div_ref\n'
                bad3 = {'息值＝前收': ('exright', exh + f'{d},0050,{pc!r},0.01,{pc!r},息,,,,\n'), '息值＞前收': ('exright', exh + f'{d},0050,{pc!r},0.01,{pc * 1.2!r},息,,,,\n'),
                        '息值為負': ('exright', exh + f'{d},0050,{pc!r},{pc + 1.0!r},-1.0,息,,,,\n'),
                        '分割比 1.5': ('etfsplit', f'date,stock_id,pre_close,ref_price\n{d},0050,{pc!r},{pc / 1.5!r}\n'),
                        '分割比 3.6': ('etfsplit', f'date,stock_id,pre_close,ref_price\n{d},0050,{pc!r},{pc / 3.6!r}\n')}
                for k3, (sub3, txt3) in bad3.items():
                    r = archive_day(F5, d, ok=4, c=commit_with(commit[d], f'data/universe/{sub3}/{d}.csv', txt3.encode()))
                    assert '事件' in r.stdout and 'Traceback' not in r.stderr and not (F5 / 'inputs' / d).exists(), (k3, r.stdout, r.stderr[-300:])
                r = archive_day(F5, d, ok=0, c=commit_with(commit[d], f'data/universe/etfsplit/{d}.csv', f'date,stock_id,pre_close,ref_price\n{d},0050,{pc!r},{round(pc / 4, 2)!r}\n'.encode()))
                ev4 = rows(F5 / 'inputs' / d / f'e50_events_{d}.csv')[0]; assert ev4['factor'] == '4.0', ev4      # 對照：參考價取整的一拆四照收
                shutil.rmtree(F5); shared['r7r3'] = (sat, sorted(bad3))
            archive_day(FW, d)
        archive_day(FW, days[10], ok=2)                      # 已封存的日子不得重收（首見定版）
        v = json.loads(sh(*PY, AR, 'verify', '--forward', FW, ok=0).stdout)
        assert v['n_packs'] == len(days) + 3 and v['upto'] == END and v['closures'] == [CLO] and v['held_days'] == []
        v2 = json.loads(sh(*PY, AR, 'verify', '--forward', FW, '--upto', '2027-03-31', ok=0).stdout)
        assert v2['head_manifest_sha256'] == sha(FW / 'inputs' / '2027-03-31' / 'MANIFEST.json') and v2['input_log_prefix_rows'] < v['input_log_prefix_rows']
        F4 = S / 'forward_tamper'; shutil.copytree(FW, F4)
        f = F4 / 'inputs' / '2027-04-07' / 'daily_2027-04-07.csv'; f.write_bytes(f.read_bytes().replace(b'.50,', b'.55,', 1))
        assert sh(*PY, AR, 'verify', '--forward', F4).returncode == 3
        shutil.rmtree(F4); shutil.copytree(FW, F4)
        m = F4 / 'inputs' / '2027-04-07' / 'MANIFEST.json'; m.write_text(m.read_text().replace('"created_utc": "2027-04-08T01:30:00Z"', '"created_utc": "2027-04-08T01:30:01Z"'))
        r = sh(*PY, AR, 'verify', '--forward', F4); assert r.returncode == 3 and '鏈' in r.stdout
        shutil.rmtree(F4)
        ops = rows(FW / 'OPS_LOG.csv'); il = rows(FW / 'INPUT_LOG.csv')
        assert ops[-1]['exit_code'] == '2' and len(ops) > len(days) + n_snap and len({r['date'] for r in il}) == len(days) + 3
        shared['verify'] = v
        return (f'基準包＋{len(days)} 個每日包、{n_snap} 份營收快照；雜湊鏈與 INPUT_LOG 核對通過（鏈頭 {v["head_manifest_sha256"][:12]}）；'
                '完整度不足、沒有 0050 列、檔內日期不符、沒有欄名 → 記缺不封存（結束碼 4）；沒有 0050 列：結構化官方停牌出處才收（自由文字、雜湊不符、缺文號不收）；'
                '完整度不足：官方出處＋官方家數＋MON 收件檔才放行（缺收件檔、收件檔雜湊不符、缺家數不收）；'
                '重收已封存日、重建基準包 → 拒絕；改每日包一個位元組或改 MANIFEST → verify 不過；'
                f'年度檔：兩所公告導出的排定開市日一致（{pv["n_scheduled"]} 日）才收、須 MON 收件、兩份不一致或補行交易 → 7、未封存年度檔的日子不收；'
                f'缺日：後一日只暫收（6）、組裝停、官方原始來源補件（MON 收件）後依日序補封；臨時休市 {CLO}：下一日暫收、補記（兩所出處＋MON 收件；'
                '單一出處、非全市場、無收件、非下一應封存日、重補 → 拒絕）後自動封存；沒有 0050 列：結構化出處＋MON 收件檔才收（S1）')

    def p21_events_and_e50():
        init = FW / 'inputs' / '_init'
        e50 = init.joinpath('etf_0050_tr.csv').read_text() + ''.join((FW / 'inputs' / d / f'e50_row_{d}.csv').read_text().split('\n', 1)[1]
                                                                     for d in days if (FW / 'inputs' / d / f'e50_row_{d}.csv').is_file())
        assert e50 == (UPD / 'e50_full_recomputed.csv').read_text(), '逐日帶狀態算出的 0050 含息序列與整段一次算的不逐位元相同'
        st = fwd_events.state_load((FW / 'inputs' / END / f'e50_state_{END}.json').read_text())
        last = e50.strip().split('\n')[-1].split(',')
        assert repr(st['prev_close'] * st['cum']) == last[1] and st['last'] == last[0]
        noopen = SC['_meta']['e50_noopen'][0]
        assert not (FW / 'inputs' / noopen / f'e50_row_{noopen}.csv').exists() and 'e50_no_trade' in jload(FW / 'inputs' / noopen / 'MANIFEST.json')['notes']
        evd = sorted(p.parent.name for p in (FW / 'inputs').glob('*/e50_events_*.csv'))
        nc = nxt_after(CLO)
        assert evd == ['2027-01-20', nc, '2027-07-19'], evd  # 合成 0050 前推期兩次除息＋休市日的除息（順延到下一個成交日套用，A5）
        er = rows(FW / 'inputs' / nc / f'e50_events_{nc}.csv')[0]; mn = jload(FW / 'inputs' / nc / 'MANIFEST.json')
        assert er['event_date'] == CLO and er['date'] == nc and f'event_files_from_non_trading_days: {CLO}' in mn['notes'] and mn['event_days'] == [CLO]
        cr = [x for x in (FW / 'inputs' / nc / f'twt49u_{nc}.csv').read_text().split('\n')[1:] if x.startswith(CLO)]
        assert sorted(x.split(',')[1] for x in cr) == ['0050', truth['closure']['code']], cr
        # e50_step 單元：無成交日的事件順延、前收核對、累積兩個事件、反分割
        st0 = dict(cum=1.0, prev_close=100.0, last='d0', pending=[])
        r1, st1, e1 = fwd_events.e50_step(st0, 'd1', float('nan'), [('息', 100.0, 98.0, 2.0, 'd1')])
        assert r1 is None and e1 is None and len(st1['pending']) == 1
        st1 = fwd_events.state_load(fwd_events.state_json(st1)); assert st1['pending'] == [['息', 100.0, 98.0, 2.0, 'd1']]
        r2, st2, e2 = fwd_events.e50_step(st1, 'd2', 99.0, [])
        assert e2['event_date'] == 'd1' and e2['date'] == 'd2' and r2 == f'd2,{99.0 * (100.0 / 98.0)!r}' and st2['pending'] == []
        r1, st1, _ = fwd_events.e50_step(st0, 'd1', None, [('息', 100.0, 98.0, 2.0, 'd1')])              # 沒有 0050 列（停牌）也順延
        assert r1 is None and st1['pending']
        for bad_st, d_, cl_, evs_ in ((st0, 'd1', 99.0, [('息', 101.0, 99.0, 2.0, 'd1')]), (st1, 'd2', None, [('息', 100.0, 98.0, 1.0, 'd2')]),
                                      (st0, 'd1', 50.0, [('分割', 100.0, 200.0, float('nan'), 'd1')])):
            try:
                st_ = fwd_events.e50_step(bad_st, d_, cl_, evs_)[1]
                if st_.get('pending') and len(st_['pending']) > 1:
                    fwd_events.e50_step(st_, 'd3', 99.0, [])
                raise AssertionError(('應拒絕', evs_))
            except fwd_events.EventError:
                pass
        pk = {f.name[7:17]: sorted(x for x in f.read_text().split('\n')[1:] if x) for f in sorted((PF / 'days').glob('*/twt49u_*.csv'))}
        n = 0
        for d, want in pk.items():
            got = [x for x in (FW / 'inputs' / d / f'twt49u_{d}.csv').read_text().split('\n')[1:] if x and ',0050,' not in x and not x.startswith(CLO)]
            norm = lambda r: ','.join([r.split(',')[0], r.split(',')[1]] + [str(float(x)) for x in r.split(',')[2:5]] + [r.split(',')[5]])
            assert sorted(map(norm, got)) == sorted(map(norm, want)), d; n += len(got)
        rk = sorted(x for f in sorted((PF / 'days').glob('*/reduce_*.csv')) for x in f.read_text().split('\n')[1:] if x)
        ra = sorted(x for f in sorted((FW / 'inputs').glob('*/reduce_*.csv')) for x in f.read_text().split('\n')[1:] if x)
        assert rk == ra and len(rk) >= 1
        shared['e50_rows'] = len(e50.strip().split('\n')) - 1
        return (f'0050 含息：逐日列接起來與整段重算逐位元相同（{shared["e50_rows"]} 列）；無成交日不出列；除權息每日列 {n} 筆、減資 {len(rk)} 筆與來源相同；'
                f'臨時休市日 {CLO} 的 0050 除息與個股除息隨 {nc} 的包收件、0050 事件在 {nc} 以前收核對後套用（A5）；'
                'e50_step：無成交或無列的事件順延並存入狀態檔、前收不符、累積兩事件、反分割 → 拒絕')

    def p22_revenue_ledger_and_snapshots():
        led = rows(FW / 'revenue' / 'REV_VERSIONS.csv'); fx = truth['correction']
        hist = [r for r in led if r['kind'] == 'hist']
        assert len(hist) == 1 and hist[0]['code'] == fx['code'] and hist[0]['revenue_k_twd'] == fx['new'] and hist[0]['part'] == '0', hist[:2]
        assert len({(r['month'], r['market'], r['code'], r['revenue_k_twd']) for r in led}) == len(led), '同值重列被記成新版本'
        snap = lambda m: {(r['month'][:7], r['code']): r['revenue_k_twd'] for r in rows(FW / 'inputs' / next(d for d, mm in sigs.items() if mm == m) / f'rev_snap_{m}.csv')}
        s2, s3 = snap('2027-02'), snap('2027-03')
        assert s2[('2027-02', fx['code'])] == fx['old'] and s3[('2027-02', fx['code'])] == fx['new'], '讀法甲：當月首次值、之後的快照用當時已更正的值'
        assert not any(c in truth['part1'] for _, c in s3), 'part＝1 的公司進了快照'
        lt = next((k, v) for k, v in SC.items() if isinstance(v, dict) and v.get('type') == 'REV_LATE')
        assert ('2027-02', lt[0]) not in s2 and ('2027-02', lt[0]) in s3, '遲報：當月不用、之後的月份看得到'
        ev = truth['signal_day_evening']; ea = next(r for r in led if r['month'] == ev['month'] and r['code'] == ev['code'])
        assert sigs[ev['day']] == ev['month'] and ea['upstream_utc'] == f'{ev["day"]}T12:00:00Z', ea                    # D-429：檔名台北 20:00＝12:00Z
        assert (ev['month'], ev['code']) in snap(ev['month']), '訊號日台北 20:00 首見的公司沒進當月快照'
        metas = {m: jload(FW / 'inputs' / d / f'rev_snap_{m}.meta.json') for d, m in sigs.items()}
        assert all(x['batch_status'] == 'complete' and x['read'] == 'A' for x in metas.values())
        assert all(x['cutoff_utc'] == f'{d}T14:00:00Z' and x['receipt_deadline_utc'] == f'{d}T14:30:00Z' and x['signal_day'] == d
                   and x['snapshot_sha256'] == sha(FW / 'inputs' / d / f'rev_snap_{m}.csv') for d, m in ((dd, mm) for dd, mm in sigs.items()) for x in [metas[m]])
        assert metas['2027-02']['corrections_applied_by_month'] == {} and metas['2027-03']['corrections_applied_by_month'] == {'2027-02': 1}, metas['2027-03']
        assert metas['2027-01']['n_prev_month_reference'] > 100 and metas['2027-03']['n_excluded_part_not0'] > 0
        assert '2027-02' in metas['2027-07']['hist_tables_observed']
        bl = rows(FW / 'revenue' / 'REV_BATCH_LOG.csv'); assert len(bl) == 7
        # N6：分母＝本月截止時版本帳內上月已到的全部家數（含上月截止後才到的遲報者）
        m3 = metas['2027-03']
        assert m3['n_prev_month_reference_definition'] == 'ledger_prev_month_part0_at_this_cutoff' and m3['n_prev_month_after_its_own_cutoff'] >= 1
        assert m3['n_prev_month_reference'] == m3['n_prev_month_at_its_own_cutoff'] + m3['n_prev_month_after_its_own_cutoff'] == metas['2027-02']['n_current_month'] + m3['n_prev_month_after_its_own_cutoff']
        assert metas['2027-01']['n_prev_month_reference_definition'] == 'base_file_rows'
        # 快照不得重做；讀法乙與外部截止時點的開關已移除（N2）；缺批（到齊比不足）照樣出快照但記 short
        import inspect
        assert list(inspect.signature(fwd_revenue.snapshot).parameters) == ['ledger_dir', 'base', 'month', 'signal_day', 'out_dir', 'now']
        assert 'read' not in inspect.signature(fwd_revenue.pick_cells).parameters
        r = sh(*PY, HERE / 'fwd_revenue.py', 'snapshot', '--ledger-dir', S / 'x', '--base', S / 'x', '--month', '2027-03', '--signal-day', '2027-04-15', '--out-dir', S / 'x', '--read', 'B')
        assert r.returncode == 2 and 'unrecognized' in r.stderr
        T = S / 'rev_tmp'; shutil.copytree(FW / 'revenue', T)
        try:
            fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-03', '2027-04-15', T / 'pending'); raise AssertionError('快照被重做')
        except fwd_revenue.RevError:
            pass
        ms = fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-06', '2027-07-07', T / 'outS', now='2027-07-07T14:10:00Z')
        assert ms['batch_status'] == 'short' and ms['arrival_ratio'] < 0.97 and ms['n_current_month'] > 0
        sd7 = next(d for d, m in sigs.items() if m == '2027-07')    # 上月（2027-06）在其提早的截止時點缺批 → 本月分母不因此變小
        m7 = fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-07', sd7, T / 'outS2', now=f'{sd7}T14:10:00Z')
        assert m7['n_prev_month_at_its_own_cutoff'] == ms['n_current_month'] and m7['n_prev_month_reference'] > ms['n_current_month']
        assert m7['batch_status'] == 'complete' and m7['n_prev_month_after_its_own_cutoff'] > 0, m7
        me = fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-07', '2027-08-01', T / 'outN', now='2027-08-01T14:10:00Z')   # A6：空快照
        assert me['empty_month'] is True and me['n_current_month'] == 0 and me['batch_status'] == 'short', me
        assert not [x for x in (T / 'outN' / 'rev_snap_2027-07.csv').read_text().split('\n')[1:] if x.startswith('2027-07')]
        # A3：興櫃彙總表與逐批檔的興櫃列略過並記數；未知市場代碼 → 拒絕（結束碼 4）
        assert '7777' not in {r['code'] for r in led}
        esb_notes = [x for d in days for x in jload(FW / 'inputs' / d / 'MANIFEST.json')['notes'] if x.startswith('revenue_esb_skipped')]
        assert esb_notes, '興櫃略過沒有記在包內'
        U2 = S / 'up_bad'
        for nm, body in (('data/mops/revenue_hist/2027-01_xyz.csv', 'stock_id,name,period,market,產業別,當月營收\n1101,x,2027-01,xyz,x,1\n'),
                         ('data/meta/revenue_seen/2027-01/2027-02-05T020000.csv', 'stock_id,market,part,revenue\n1101,zzz,0,1\n')):
            if U2.exists():
                shutil.rmtree(U2)
            (U2 / nm).parent.mkdir(parents=True); (U2 / nm).write_text(body, encoding='utf-8')
            env = dict(fwd_inputs.GIT_ENV, GIT_AUTHOR_DATE='2027-02-05T00:00:00Z', GIT_COMMITTER_DATE='2027-02-05T00:00:00Z')
            for c_ in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'x']):
                subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(U2), *c_], env=env, check=True, capture_output=True)
            try:
                fwd_revenue.ingest(U2, 'HEAD', S / 'led_bad', '2026-12', '2027-02-05T02:00:00Z'); raise AssertionError(('未知市場被收', nm))
            except fwd_revenue.RevError as e:
                assert e.code == 4, e
        shutil.rmtree(U2)
        for bad_day in ('2027-7-31', '2027-07-31T14:00:00Z', '2027-06-30'):                    # 訊號日格式不符或不晚於營收月
            try:
                fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-07', bad_day, T / 'outX'); raise AssertionError(bad_day)
            except (fwd_revenue.RevError, ValueError):
                pass
        shutil.rmtree(T)
        return (f'版本帳 {len(led)} 列（更正版本 1 列；同值重列不另記）；讀法甲：2027-02 快照取首次值、2027-03 快照取已更正值；part＝1 不收；'
                f'遲報當月不用；7 份快照到齊比皆 ≥ 0.97、meta 的截止＝訊號日 14:00Z、收件期限 14:30Z、快照雜湊相符；讀法乙與外部截止參數已移除；重做被拒；'
                f'提早截止 → short（到齊比 {ms["arrival_ratio"]:.2f}，照樣只用截止前資料）；上月缺批時本月分母仍為上月全部已到家數（{m7["n_prev_month_reference"]}，'
                f'上月截止時 {m7["n_prev_month_at_its_own_cutoff"]}）；截止前一家都沒到 → 出空快照並標 empty_month（A6）；訊號日格式不符 → 不出快照；'
                f'興櫃彙總表與逐批興櫃列略過並記在包內（{len(esb_notes)} 包）、未知市場代碼 → 拒絕（4）（A3）')

    def assemble(end, name):
        w = S / f'work_{name}'
        sh(*PY, HERE / 'fwd_inputs.py', '--pack', FW, '--end', end, '--work', w, '--init-repo', UP, ok=0)
        return w

    def entry(w, end, name, ok=0, extra=()):
        o = S / f'out_{name}'
        r = sh(*PY, HERE / 'forward_entry.py', '--end', end, '--inputs', w, '--out', o, '--cache', S / f'cache_{name}', *extra, ok=ok)
        return o, r

    def p23_assemble_archive_and_entry():
        w = assemble(END, 'full'); shared['w'] = w
        asm = jload(w / 'ASSEMBLY.json')
        assert asm['pack_format'] == 'GOV07C-ARCHIVE-1' and asm['n_packs'] == len(days) + 3 and asm['manifest_chain_head'] == shared['verify']['head_manifest_sha256']
        assert [x['month'] for x in asm['rev_snapshots']] == sorted(sigs.values()) and asm['synthetic'] is True
        wc = [x for x in (w / 'calendar.csv').read_text().split('\n')[1:] if x]
        assert wc == [d for d in cal if d <= END] and CLO not in wc, '組出的日曆＝基準日曆＋年度檔排定開市日－臨時休市補記'
        for f in sorted((SRC / 'twt49u').glob('*/*.csv.gz')):   # 基準月檔經「接成一個檔 → 組裝工具再分月」之後逐位元相同
            assert (w / 'twt49u' / 'twse-exright' / f.parent.name / f.name).read_bytes() == f.read_bytes(), f.name
        o, _ = entry(w, END, 'full'); shared['o'] = o
        ov = jload(o / 'OVERRIDES.json'); assert ov['start'] == BASE and ov['base_day_derived'] == BASE and ov['start_is_base_day'] is True   # 基期由日曆導出（②(f)）
        cnt = jload(o / 'counters.json'); assert cnt['n_delist'] >= 1 and cnt['n_buy'] > 10
        r = sh(*PY, AR, 'seal', '--forward', FW, '--date', END, '--outputs', o, '--assembly', w / 'ASSEMBLY.json', '--now', '2027-09-01T02:00:00Z', ok=0)
        sl = rows(FW / 'SEALED_LOG.csv'); assert len(sl) == 1 and sl[0]['nav_sha256'] == sha(o / 'nav.csv') and sl[0]['inputs_head_manifest_sha256'] == asm['manifest_chain_head']
        sh(*PY, AR, 'seal', '--forward', FW, '--date', END, '--outputs', o, '--assembly', w / 'ASSEMBLY.json', ok=2)
        # 鏈被動過 → 組裝拒絕；缺一日 → 組裝拒絕
        F4 = S / 'forward_gap'; shutil.copytree(FW, F4); shutil.rmtree(F4 / 'inputs' / '2027-05-05')
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', END, '--work', S / 'work_gap', '--init-repo', UP); assert r.returncode == 2 and '鏈' in r.stdout, r.stdout
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', '2027-04-30', '--work', S / 'work_gap2', '--init-repo', UP)
        assert r.returncode == 2, '鏈中段被抽掉一包時，連較早的止日也拒絕（鏈依指標走、不依名稱）'
        shutil.rmtree(F4); shutil.copytree(FW, F4)
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', '2027-04-30', '--work', S / 'work_gap4', '--init-repo', UP, ok=0)
        f = F4 / 'inputs' / '2027-04-07' / 'e50_row_2027-04-07.csv'; f.write_text(f.read_text().replace('2027-04-07,1', '2027-04-07,2'))
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', '2027-04-30', '--work', S / 'work_gap3', '--init-repo', UP); assert r.returncode == 2 and 'sha256 不符' in r.stdout
        shutil.rmtree(F4)
        return f'正式封存格式組裝（鏈 {asm["n_packs"]} 包＝基準＋年度檔＋休市補記＋每日包、7 份快照；日曆扣掉 {CLO}）→ 進入點快照模式跑完（基期由日曆導出 {BASE}）；基準月檔往返逐位元相同；SEALED_LOG 一列、同止日不得再封；缺日或改檔 → 組裝拒絕'

    def prefix(prev, cur, wprev, wcur, name, extra=(), ok=None):
        r = sh(*PY, HERE / 'fwd_prefix.py', 'surge', '--prev', prev, '--cur', cur, '--prev-assembly', wprev / 'ASSEMBLY.json', '--cur-assembly', wcur / 'ASSEMBLY.json',
               '--cur-inputs', wcur, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_{name}.json', *extra)
        st = r.stdout.split()[-1] if r.stdout.split() else r.stdout
        if ok is not None:
            assert st == ok, f'{name}: {r.stdout.strip()}（預期 {ok}）{r.stderr[-200:]}'
        return st, (jload(S / f'prefix_{name}.json') if (S / f'prefix_{name}.json').is_file() else None)

    def p24_prefix_three_levels():
        o, w = shared['o'], shared['w']; out = []
        su = next(v for v in SC.values() if isinstance(v, dict) and v.get('type') == 'SUSPEND_RESUME'); su_code = next(k for k, v in SC.items() if v is su)
        runs = {}
        for t1 in ('2027-02-01', '2027-03-03', '2027-04-20', '2027-06-30'):
            wt = assemble(t1, t1); ot, _ = entry(wt, t1, t1); runs[t1] = (ot, wt)
        st, det = prefix(*[runs['2027-02-01'][0], o], runs['2027-02-01'][1], w, 'empty', ok='PASS'); out.append('空交易表 PASS')
        st, det = prefix(runs['2027-06-30'][0], o, runs['2027-06-30'][1], w, 'pass', ok='PASS')
        st, det = prefix(runs['2027-04-20'][0], o, runs['2027-04-20'][1], w, 'newcode', ok='PASS'); out.append('新代號上市日（欄位插入）PASS')
        st, det = prefix(runs['2027-03-03'][0], o, runs['2027-03-03'][1], w, 'A', ok='PASS_A')
        assert det['delist_reversals'] == [dict(code=su_code, s_star=su['absent_from'], reappear=su['resume'])] and det['L1']['same'] and det['L0']['same'], det
        out.append(f'持股缺席中 PASS_A（{su_code}，{su["absent_from"]} 被判下市、{su["resume"]} 復牌）')
        st, det = prefix(runs['2027-03-03'][0], runs['2027-06-30'][0], runs['2027-03-03'][1], runs['2027-06-30'][1], 'A2', ok='PASS_A')
        # T19：只改一格中間量、只改輸出、只改鏈 → FAIL
        op, wp = runs['2027-06-30']

        def doctored(name, fn, expect, extra=()):
            d = S / 'out_doc'; shutil.copytree(o, d); wd = S / 'work_doc'; wd.mkdir(); shutil.copyfile(w / 'ASSEMBLY.json', wd / 'ASSEMBLY.json')
            os.symlink(w / 'daily_repo', wd / 'daily_repo'); fn(d, wd)
            st, det = prefix(op, d, wp, wd, 'doc', extra=extra, ok=expect)
            shutil.rmtree(d); shutil.rmtree(wd); out.append(f'{name}→{expect}'); return det

        def cell(col, day='2027-05-20'):
            def f(d, wd):
                L = rows(d / 'l1.csv'); hdr = list(L[0])
                for r in L:
                    if r['date'] == day:
                        r[col] = '0' * 16 if len(r[col]) == 16 else repr(float(r[col]) + 1.0)
                (d / 'l1.csv').write_text(','.join(hdr) + '\n' + ''.join(','.join(r[k] for k in hdr) + '\n' for r in L))
            return f
        for col in ('X', 'rank', 'sig', 'E50O_raw', 'AMT', 'MK'):
            det = doctored(f'只改 {col} 一格', cell(col), 'FAIL'); assert det['L1']['l1_columns'] == [col] and det['L2']['same']
        det = doctored('刪掉面板一天', lambda d, wd: (d / 'l1.csv').write_text(''.join(x + '\n' for x in (d / 'l1.csv').read_text().split('\n') if x and not x.startswith('2027-05-20,'))), 'FAIL')
        det = doctored('只改淨值一日', lambda d, wd: (d / 'nav.csv').write_text((d / 'nav.csv').read_text().replace('2027-05-20,1', '2027-05-20,2')), 'FAIL')
        det = doctored('只改續抱名單', lambda d, wd: (d / 'signals.json').write_text(json.dumps(dict(jload(d / 'signals.json'), info=[dict(x, keep=x['keep'][:-1]) if x['month'] == '2027-04' else x for x in jload(d / 'signals.json')['info']]))), 'FAIL')

        def chain(d, wd):
            a_ = jload(wd / 'ASSEMBLY.json'); a_['chain'] = [[n, ('f' * 64 if n == '2027-06-29' else s)] for n, s in a_['chain']]; (wd / 'ASSEMBLY.json').write_text(json.dumps(a_))
        det = doctored('舊輸入包被換（無補列紀錄）', chain, 'FAIL'); assert det['L0']['changed'] == ['2027-06-29']
        am = S / 'amend.json'; am.write_text(json.dumps([dict(pack='2027-06-29', earliest_data_date='2027-06-29', mon_receipt='合成收件檔')]))
        RD = S / 'amend_receipts'; RD.mkdir()
        r = sh(*PY, HERE / 'fwd_prefix.py', 'surge', '--prev', op, '--cur', o, '--prev-assembly', wp / 'ASSEMBLY.json', '--cur-assembly', w / 'ASSEMBLY.json',
               '--cur-inputs', w, '--log', S / 'PREFIX_LOG.csv', '--detail', S / 'prefix_hand.json', '--amend', am, '--receipts', RD, ok=2)
        assert '手寫補列清單不收' in r.stdout                      # GOV07c_AMEND_SPEC 1.4：清單只准由 AMEND_LOG 導出（PASS_B 的正例在 test_amend.py a6）
        det = doctored('執行條件不同（營收模式，S17）', lambda d, wd: (d / 'OVERRIDES.json').write_text(json.dumps(dict(jload(d / 'OVERRIDES.json'), rev_mode='single'))), 'FAIL')
        assert det['run_params']['same'] is False

        def chain_and_early(d, wd):
            chain(d, wd); (d / 'nav.csv').write_text((d / 'nav.csv').read_text().replace('2027-05-20,1', '2027-05-20,2'))
        det = doctored('補列之前就不同（無補列紀錄）', chain_and_early, 'FAIL')
        pl = rows(S / 'PREFIX_LOG.csv'); assert len(pl) >= 12 and {r['status'] for r in pl} == {'PASS', 'PASS_A', 'FAIL'}
        assert {r['run_params'] for r in pl} == {'same', 'diff'}
        out.append('補列：手寫 --amend／--receipts 清單 → 2（只准由 AMEND_LOG 導出；PASS_B 正例在 test_amend.py）；營收模式不同 FAIL（S17）')
        shared['runs'] = runs
        return '；'.join(out)

    def p25_bench():
        import fwd_bench, fwd_guard
        w = shared['w']; B = S / 'bench_in'; B.mkdir()
        bl = HERE.parents[1] / 'benchmark' / 'benchlib_v14.py'; assert sha(bl) == fwd_bench.BENCHLIB_SHA256
        (B / 'sigma.json').write_text(json.dumps(dict(sigma_star=0.2))); (B / 'sigma2.json').write_text(json.dumps(dict(sigma_star=0.25)))
        with gzip.open(B / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
            fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'土地銀行,{y - 1911}{m:02d},1.700\n' for y in (2024, 2025, 2026, 2027) for m in range(1, 13)))
        tr = [x for x in (w / 'etf_0050_tr.csv').read_text().split('\n') if x]

        def bench(end, name, ok=0, extra=(), prog=None, e50_end=None, sig='sigma.json'):
            (B / f'e50_{name}.csv').write_text('\n'.join(x for x in tr if x.startswith('date') or x[:10] <= (e50_end or end)) + '\n')
            (B / f'td_{name}.txt').write_text(''.join(d + '\n' for d in cal if d <= end))
            o = S / f'bench_{name}'
            cmd = [*PY, prog or HERE / 'fwd_bench.py', '--end', end, '--out', o, '--sigma-star-file', B / sig,
                   '--e50-file', B / f'e50_{name}.csv', '--td-file', B / f'td_{name}.txt', '--rate-file', B / 'rate.csv.gz', '--deny', shared['o'], *extra]
            r_ = sh(*cmd, ok=ok)
            assert ok == 0 or not (Path(str(o) + '.tmp').exists() or o.exists()), '被拒絕卻留下暫存目錄'
            return o, r_

        def pf(o1, o2, name, ok):
            return sh(*PY, HERE / 'fwd_prefix.py', 'bench', '--prev', o1, '--cur', o2, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_{name}.json', ok=ok)
        o2, r = bench(END, 'full')
        b0, bv = rows(o2 / 'b0050_nav.csv'), rows(o2 / 'bvol_nav.csv'); env = jload(o2 / 'BENCH_ENV.json')
        assert b0[0] == dict(date=BASE, nav='10000000.0', x='0.0', e50_traded='1') and b0[-1]['date'] == END and len(b0) == len(bv) == len([d for d in cal if BASE <= d <= END])
        assert float(b0[5]['x']) > 0.99 and all(0.0 <= float(r_['x']) <= 1.0 for r_ in bv) and 'hac_mean_t' in env['replaced_functions'] and 'judge' in env['replaced_functions']
        assert set(env['kept_functions']).isdisjoint(env['replaced_functions']) and len(env['replaced_functions']) >= 25 and r.stdout.split()[0] == 'written'
        assert env['start'] == BASE and env['benchlib_sha256'] == fwd_bench.BENCHLIB_SHA256 and env['tail_untraded_days'] == [] and env['window_B_end'] == END
        noopen = SC['_meta']['e50_noopen'][0]                 # 中段 0050 無成交日：照常、標 0
        assert [r_['e50_traded'] for r_ in b0 if r_['date'] == noopen] == ['0'] and env['n_untraded_days_in_window'] == 1
        o1, _ = bench('2027-06-30', 't1'); o3, _ = bench(END, 'again')
        assert sha(o3 / 'b0050_nav.csv') == sha(o2 / 'b0050_nav.csv') and sha(o3 / 'bvol_nav.csv') == sha(o2 / 'bvol_nav.csv')
        assert 'PASS' in pf(o1, o2, 'bench', 0).stdout
        d = S / 'bench_doc'; shutil.copytree(o2, d); (d / 'bvol_nav.csv').write_text((d / 'bvol_nav.csv').read_text().replace('2027-05-20,1', '2027-05-20,2'))
        pf(o1, d, 'bench2', 1); shutil.rmtree(d)
        o4, _ = bench('2027-06-30', 'sig2', sig='sigma2.json'); pf(o4, o2, 'bench3', 1)                     # S17：σ* 檔不同 → FAIL
        assert jload(S / 'prefix_bench3.json')['run_params']['same'] is False
        # ---- D-220 ④：止日 0050 停牌（尾端）——照常輸出甲的序列，記乙的窗
        e1 = noopen; o5, _ = bench(e1, 'tail1')               # 評估日＝0050 無成交日（以前會因日曆止於含息序列最後一日而拒絕）
        env5 = jload(o5 / 'BENCH_ENV.json'); b5 = rows(o5 / 'b0050_nav.csv')
        assert env5['tail_untraded_days'] == [e1] and env5['e50_last_traded'] == prev_of(e1) and env5['window_A_end'] == e1 and env5['window_B_end'] == prev_of(e1)
        assert b5[-1]['date'] == e1 and b5[-1]['e50_traded'] == '0'
        full = {r_['date']: r_ for r_ in b0}
        assert all(full[r_['date']] == r_ for r_ in b5), '尾端停牌的序列＝全期序列的前段（甲）'
        me = max(d for d in cal if d[:7] == '2027-05')        # 多日尾端停牌，中間跨一個排定的月底調整日
        ee = nxt_after(nxt_after(me)); ls = prev_of(prev_of(me))
        o6, _ = bench(ee, 'tailN', e50_end=ls)
        env6 = jload(o6 / 'BENCH_ENV.json'); v6 = rows(o6 / 'bvol_nav.csv')
        tail = [d for d in cal if ls < d <= ee]
        assert env6['tail_untraded_days'] == tail and len(tail) == 4 and env6['window_B_end'] == ls and env6['n_untraded_days_in_window'] == 4 + (1 if noopen <= ee else 0)
        xs = {r_['date']: r_['x'] for r_ in v6}
        assert max(abs(float(xs[d]) - float(xs[ls])) for d in tail) < 1e-4, '尾端停牌期間（含月底）不換倉（調整順延；只有現金利息造成的微小漂移）'
        vf = {r_['date']: r_ for r_ in bv}
        assert all(vf[r_['date']] == r_ for r_ in v6 if r_['date'] <= ls), '最後成交日以前與全期序列相同'
        _, r = bench(ee, 'tailX', ok=5, e50_end=ls, extra=('--start', ee))         # 基期＝止日 → 拒絕
        # ---- A7：延伸檔規則（單元）與正式模式（合成組裝；讀 benchlib 預設三檔只為接續段與雜湊，不印任何數值）
        et, tt = fwd_bench.make_extension(['date,adj', '2026-11-20,100.0000000000'], ['2026-12-03'],
                                          ['date,adj', '2026-11-19,5', '2026-11-20,10', '2026-11-23,11', '2026-12-04,12', '2026-12-08,13'],
                                          ['2026-12-03', '2026-12-04', '2026-12-07', '2026-12-08'], '2026-12-07')
        assert et == 'date,adj\n2026-11-20,100.0000000000\n2026-11-23,110.0000000000\n2026-12-04,120.0000000000\n' and tt == '2026-12-03\n2026-12-04\n2026-12-07\n', (et, tt)
        for args in ((['date,adj', '2026-11-21,1.0'], ['2026-12-03'], ['date,adj', '2026-11-20,1'], ['2026-12-03'], '2026-12-07'),
                     (['date,adj', '2026-11-20,1.0'], ['2026-12-02'], ['date,adj', '2026-11-20,1'], ['2026-12-03'], '2026-12-07')):
            try:
                fwd_bench.make_extension(*args); raise AssertionError(args)
            except fwd_bench.Refuse as e:
                assert e.code == 3
        oi = S / 'bench_inputs'
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', oi, '--sigma-star-file', B / 'sigma.json', '--inputs', w, '--deny', shared['o'], ok=0)
        envi = jload(oi / 'BENCH_ENV.json'); bi = rows(oi / 'b0050_nav.csv'); vi = rows(oi / 'bvol_nav.csv')
        assert envi['mode'] == 'inputs' and envi['synthetic_inputs'] is True and envi['extension']['e50_sha256'] == sha(oi / 'ext' / 'e50_ext.csv')
        assert [r_['date'] for r_ in bi] == [r_['date'] for r_ in b0] and [r_['e50_traded'] for r_ in bi] == [r_['e50_traded'] for r_ in b0]
        rel = max(abs(float(x['nav']) / float(y['nav']) - 1) for x, y in zip(bi, b0))      # B-0050（買進持有）：只差在利率檔（正式模式用 benchlib 預設利率檔）
        assert rel < 1e-5 and [x['x'] for x in bi] == [y['x'] for y in b0], '正式模式（延伸檔）與直接給檔的 B-0050 相對差過大'
        assert [x['date'] for x in vi] == [y['date'] for y in bv]                               # B-VOL 的波動估計用到接續日以前的歷史（正式模式＝benchlib 預設檔），不比數值
        ext_l = (oi / 'ext' / 'e50_ext.csv').read_text().split('\n')
        assert ext_l[0] == 'date,adj' and ext_l[1][:10] == '2026-11-20' and [x[:10] for x in ext_l[2:] if x] == [x[:10] for x in tr[1:] if '2026-11-20' < x[:10] <= END]
        # ---- D-238 ①②、K3（D-240）：現金腿讀封存鏈上的逐月利率包（首版）；缺月 → 4；修正版不進鏈；抽換首版 → 鏈斷
        mon = lambda a_, b_: [f'{y}-{m:02d}' for y in range(2014, 2028) for m in range(1, 13) if a_ <= f'{y}-{m:02d}' <= b_]
        def gz(rows):
            return gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'土地銀行,{int(k[:4]) - 1911}{k[5:]},{v:.3f}\n' for k, v in rows)).encode('utf-8'), mtime=0)
        def seal_rate(Fr, M, rows, ok=0, bad_receipt=False):
            (Fr / 'rate_src').mkdir(exist_ok=True); src = Fr / 'rate_src' / f'{M}.csv.gz'; src.write_bytes(gz(rows))
            receipt(Fr, f'rate_{M}.json', kind='rate', date=M, evidence_sha256='0' * 64 if bad_receipt else sha(src))
            return sh(*PY, AR, 'rate', '--forward', Fr, '--month', M, '--file', src, '--receipt', f'rate_{M}.json', '--now', '2027-09-01T00:00:00Z', ok=ok)
        def rate_chain(name, upto='2027-08', revise=None):
            Fr = S / name; shutil.copytree(FW, Fr, symlinks=True)
            for M in mon('2027-03', upto):
                rows = [(k, 1.6 if k < '2027-03' else 1.7) for k in mon('2014-01', mon('2014-01', M)[-2])]
                if revise and M == revise[0]:
                    rows = [(k, 9.9 if k == revise[1] else v) for k, v in rows]
                seal_rate(Fr, M, rows)
            return Fr
        F1 = rate_chain('rates_ok'); F2 = rate_chain('rates_rev', revise=('2027-08', '2027-01')); F3 = rate_chain('rates_miss', upto='2027-07')
        (F2 / 'rates_revised' / '2027-08_r1').mkdir(parents=True); (F2 / 'rates_revised' / '2027-08_r1' / 'A13Rate.csv.gz').write_bytes(b'junk')
        r = seal_rate(F1, '2027-08', [('2027-07', 1.7)], ok=2); assert '已封存' in r.stdout, r.stdout                     # 同月不得重封（首版）
        r = seal_rate(F1, '2027-10', [('2027-09', 1.7)], ok=2); assert '逐月' in r.stdout, r.stdout                       # 不得跳月
        r = seal_rate(F3, '2027-08', [('2027-07', 1.7)], ok=2, bad_receipt=True); assert '收件' in r.stdout, r.stdout     # 收件檔不符
        wr = S / 'work_rate'; sh(*PY, HERE / 'fwd_inputs.py', '--pack', F1, '--end', END, '--work', wr, '--init-repo', UP, ok=0)   # 組裝工具接受鏈上的利率包
        assert (wr / 'calendar.csv').read_bytes() == (w / 'calendar.csv').read_bytes() and jload(wr / 'ASSEMBLY.json')['n_packs'] == jload(w / 'ASSEMBLY.json')['n_packs']   # 利率包在止日最後一個每日包之後，不進組裝
        ro1, ro2 = S / 'bench_rate1', S / 'bench_rate2'
        sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', ro1, '--sigma-star-file', B / 'sigma.json', '--inputs', w, '--forward', F1, ok=0)
        sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', ro2, '--sigma-star-file', B / 'sigma.json', '--inputs', w, '--forward', F2, ok=0)
        e1, e2 = jload(ro1 / 'BENCH_ENV.json'), jload(ro2 / 'BENCH_ENV.json')
        assert e1['rate_mode'] == 'sealed_monthly' and [x[0] for x in e1['rate_sources']] == mon('2027-03', '2027-08') \
            and e1['rate_sources'][-1][1] == sha(F1 / 'inputs' / '_rate_2027-08' / 'A13Rate.csv.gz'), (e1.get('rate_mode'), e1.get('rate_sources'))
        assert all((ro1 / f).read_bytes() == (ro2 / f).read_bytes() for f in ('b0050_nav.csv', 'bvol_nav.csv')), '首版：後一份對 2027-01 的修正值不得採用'
        assert e2['rate_revisions_disclosed'] == ['2027-08:2027-01'] and e2['rate_revised_area'] == ['2027-08_r1'] and e1['rate_revisions_disclosed'] == [], (e2.get('rate_revisions_disclosed'), e2.get('rate_revised_area'))
        assert (ro1 / 'bvol_nav.csv').read_bytes() != (oi / 'bvol_nav.csv').read_bytes(), 'same as default'                # 確實改用封存利率
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_rate3', '--sigma-star-file', B / 'sigma.json', '--inputs', w, '--forward', F3, ok=4)
        assert 'rate_month_missing' in r.stdout and not (S / 'bench_rate3').exists() and not (S / 'bench_rate3.tmp').exists(), r.stdout
        shutil.rmtree(F2 / 'inputs' / '_rate_2027-03')                                       # MON 實測情境：抽掉首版那一包 → 鏈斷
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_rate4', '--sigma-star-file', B / 'sigma.json', '--inputs', w, '--forward', F2, ok=3); assert 'archive_chain_broken' in r.stdout, r.stdout
        rate_msg = ('D-238 ①②：封存鏈上逐月利率包（首版；後一份修正 2027-01 不採用、輸出逐位元相同並揭露；並列區不讀）、缺 2027-07 → 4、抽掉首版那一包 → 3（鏈斷）；fwd_archive rate：同月重封、跳月、收件不符 → 2；組裝工具接受利率包；正式組裝不給 --forward → 2；')
        wn = S / 'work_nonsyn'; shutil.copytree(w, wn, symlinks=True)
        (wn / 'ASSEMBLY.json').write_text(json.dumps(dict(jload(w / 'ASSEMBLY.json'), synthetic=False)))
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_ns', '--sigma-star-file', B / 'sigma.json', '--inputs', wn, ok=2); assert 'forward_required' in r.stdout
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_ns', '--sigma-star-file', B / 'sigma.json', '--inputs', wn, '--forward', F1, ok=3); assert 'sigma_star_sha_mismatch' in r.stdout     # D-237：正式模式只收登記的凍結檔
        PARAMS = HERE.parents[1] / 'governance' / 'GOV07c_PARAMS.json'; assert sha(PARAMS) == fwd_bench.SIGMA_STAR_SHA256
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_ns1', '--sigma-star-file', PARAMS, '--inputs', wn, '--forward', F1); assert 'sigma_star' not in r.stdout, r.stdout
        if r.returncode == 0:
            assert jload(S / 'bench_ns1' / 'BENCH_ENV.json')['sigma_star_registered'] is True
        assert jload(oi / 'BENCH_ENV.json')['sigma_star_registered'] is False                  # 合成組裝＋合成 σ* 檔照跑、記未登記
        (wn / 'ASSEMBLY.json').write_text((w / 'ASSEMBLY.json').read_text()); (wn / 'calendar.csv').write_text((wn / 'calendar.csv').read_text() + '2099-01-01\n')
        r = sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / 'bench_ns2', '--sigma-star-file', B / 'sigma.json', '--inputs', wn, ok=3); assert 'inputs_changed_after_assembly' in r.stdout
        shutil.rmtree(wn)
        # ---- A4：benchlib 雜湊寫死；不經 import、不讀位元組碼。程式複本放在 <根>/agents/gov07_confirm/，<根>/benchmark/ 放 benchlib 的複本
        MR = S / 'mr'; MB = MR / 'benchmark'; MP = MR / 'agents' / 'gov07_confirm'; MB.mkdir(parents=True); MP.mkdir(parents=True)
        shutil.copyfile(bl, MB / 'benchlib_v14.py')
        src = (HERE / 'fwd_bench.py').read_text(encoding='utf-8'); (MP / 'fwd_bench.py').write_text(src, encoding='utf-8')
        import py_compile, importlib.util
        pois = MR / 'poison_src.py'
        pois.write_text(bl.read_text(encoding='utf-8').replace('def b_0050(', 'POISONED = True\ndef _unused(', 1).replace('def _unused(', 'def b_0050(D):\n    raise SystemExit(99)\ndef _unused(', 1), encoding='utf-8')
        pyc = Path(importlib.util.cache_from_source(str(MB / 'benchlib_v14.py')))
        py_compile.compile(str(pois), cfile=str(pyc), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH, doraise=True)
        chk = subprocess.run([sys.executable, '-I', '-c', f'import sys; sys.path.insert(0, {str(MB)!r}); import benchlib_v14 as b; print(getattr(b, "POISONED", False))'],
                             capture_output=True, text=True)
        assert chk.stdout.strip() == 'True', '投毒的位元組碼沒有生效（測試本身不成立）'
        op, _ = bench(END, 'poison', prog=MP / 'fwd_bench.py')
        assert sha(op / 'b0050_nav.csv') == sha(o2 / 'b0050_nav.csv') and sha(op / 'bvol_nav.csv') == sha(o2 / 'bvol_nav.csv')
        (MP / 'fwd_bench.py').write_text(src.replace(fwd_bench.BENCHLIB_SHA256, '0' * 64), encoding='utf-8')
        _, r = bench(END, 'x1', ok=3, prog=MP / 'fwd_bench.py'); assert 'benchlib_sha_mismatch' in r.stdout
        (MB / 'benchlib_v14.py').write_text(bl.read_text(encoding='utf-8') + '\n', encoding='utf-8'); (MP / 'fwd_bench.py').write_text(src, encoding='utf-8')
        _, r = bench(END, 'x1b', ok=3, prog=MP / 'fwd_bench.py'); assert 'benchlib_sha_mismatch' in r.stdout   # benchlib 多一個換行
        shutil.copyfile(bl, MB / 'benchlib_v14.py')
        _, r = bench(END, 'x2', ok=5, extra=('--start', '2027-01-30'))
        _, r = bench(END, 'x3', ok=2, extra=('--out', o2))
        _, r = bench(END, 'x4', ok=8, extra=('--deny', B)); assert 'file_access_not_allowed' in r.stdout          # 被列為禁讀的目錄（判定序列輸出目錄）下的檔打不開
        a1 = '    b0 = benchlib.b_0050(D)\n'; assert src.count(a1) == 1
        n = 0
        for ins in ('    z = benchlib.hac_mean_t(np.zeros(30))\n', '    z = benchlib.metrics(None, None, None)\n', "    z = benchlib.judge(None, '', '', '', '')\n",
                    '    z = benchlib.sharpe_diff_lw([0.0], [0.0])\n', '    z = benchlib.excess_frame(None, None)\n'):
            (MP / 'fwd_bench.py').write_text(src.replace(a1, ins + a1), encoding='utf-8')
            _, r = bench(END, f'm{n}', ok=7, prog=MP / 'fwd_bench.py'); assert 'refused_judgement_call' in r.stdout; n += 1
        shutil.rmtree(MR)
        sh(*PY, HERE / 'fwd_guard.py', HERE / 'fwd_bench.py', ok=0)
        for ins in ('    z = benchlib.hac_mean_t(np.zeros(30))\n', '    q = benchlib\n', "    setattr(benchlib, 'b_vol', None)\n", '    import scipy.stats\n', '    psr = 1\n',
                    '    import importlib\n', "    benchlib = __import__('benchlib_v14')\n"):
            assert fwd_guard.check_source(src.replace(a1, ins + a1)), ins
        return rate_msg + (f'合成 0050 序列上產生 B-0050 與 B-VOL（{len(b0)} 日；基期由日曆導出、全現金、次日建倉）；重跑逐位元相同；前綴 PASS、改一格 FAIL、σ* 檔不同 FAIL（S17）；'
                f'中段 0050 無成交日照常並標 0；評估日＝0050 停牌日（1 日、4 日跨月底）照常輸出甲、記乙窗止日＝最後成交日，停牌期間不換倉、前段與全期相同（D-220 ④）；'
                f'延伸檔規則單元測試與正式模式（合成組裝）通過，與直接給檔相對差 {rel:.1e}；非合成資料而 σ* 未登記、組裝後改檔 → 拒絕（3）；'
                f'benchlib 旁放投毒位元組碼（import 會載入）→ 結果逐位元相同；benchlib 雜湊寫死、不符 → 3；'
                f'{len(env["replaced_functions"])} 個統計與判定函式被換成拒絕函式，5 種呼叫全部被拒（7）；基期非交易日、輸出已存在、禁讀目錄 → 拒絕')

    def p26_d232_prefix_git_env():
        """R5（D-232）：fwd_prefix 的 git 子行程清掉 GIT_ 設定、不套用 refs/replace。"""
        import fwd_prefix
        w = shared['w']; W2 = S / 'work_r5'; shutil.copytree(w, W2); repo = W2 / 'daily_repo'
        plain = {k: v for k, v in fwd_inputs.GIT_ENV.items() if k != 'GIT_NO_REPLACE_OBJECTS'}
        g = lambda rp, *x, inp=None: subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(rp), *x], input=inp, capture_output=True, env=plain, check=True).stdout
        ls = g(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n'); dl = ls[-1].split('\t')[1].rsplit('/', 1)[1][:10]; old = ls[-1].split()[2]
        assert fwd_prefix.reappear(W2, 'ZZ99', '2000-01-01', '2099-12-31') is None
        new = g(repo, 'cat-file', 'blob', old) + f'{dl}_ZZ99,{dl},ZZ99\n'.encode(); h = g(repo, 'hash-object', '-w', '--stdin', inp=new).decode().strip()
        D2 = S / 'decoy_repo'; shutil.copytree(repo, D2)                   # 誘餌倉庫：最後一日多一列 ZZ99
        t = g(D2, 'mktree', inp=f'100644 blob {h}\t{dl}.csv\n'.encode()).decode().strip()
        for sub in ('daily', 'universe', 'data'):
            t = g(D2, 'mktree', inp=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
        g(D2, 'update-ref', 'refs/heads/main', g(D2, 'commit-tree', t, '-m', 'decoy').decode().strip())
        saved = {k: os.environ.get(k) for k in ('GIT_DIR', 'GIT_NO_REPLACE_OBJECTS')}
        try:
            os.environ['GIT_DIR'] = str(D2); os.environ.pop('GIT_NO_REPLACE_OBJECTS', None)
            assert subprocess.run(['git', '-C', str(repo), 'ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True).stdout.count(b'\n') == 1   # GIT_DIR 確實會改讀誘餌
            assert fwd_prefix.reappear(W2, 'ZZ99', '2000-01-01', '2099-12-31') is None, '沿用了環境中的 GIT_DIR'
            del os.environ['GIT_DIR']
            g(repo, 'replace', old, h); assert g(repo, 'cat-file', 'blob', old) == new                 # refs/replace 在不帶變數時生效
            assert fwd_prefix.reappear(W2, 'ZZ99', '2000-01-01', '2099-12-31') is None, '吃了 refs/replace'
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        shutil.rmtree(W2); shutil.rmtree(D2)
        # R1 同理（D-232 追加）：fwd_archive、fwd_events 讀上游 clone 也不套用 refs/replace
        import fwd_archive
        U2 = S / 'up_r1'; shutil.copytree(UP, U2, symlinks=True); dd = days[5]; pth = f'data/universe/daily/{dd}.csv'
        orig = up_blob(commit[dd], pth); bs = g(U2, 'rev-parse', f'{commit[dd]}:{pth}').decode().strip()
        fake = orig.replace(b'\n', b'\n' + f'{dd}_ZZ98,{dd},ZZ98\n'.encode(), 1); hf = g(U2, 'hash-object', '-w', '--stdin', inp=fake).decode().strip()
        g(U2, 'replace', bs, hf); assert g(U2, 'cat-file', 'blob', bs) == fake                       # 不帶變數時讀到換過的內容
        b_ar, s_ar = fwd_archive.blob(U2, commit[dd], pth); assert b_ar == orig and s_ar == bs, 'fwd_archive 吃了 refs/replace'
        hd = g(U2, 'rev-parse', 'HEAD').decode().strip()
        if g(U2, 'rev-parse', f'HEAD:{pth}').decode().strip() == bs:
            assert fwd_events.repo_files(U2, 'data/universe/daily')[dd] == orig, 'fwd_events 吃了 refs/replace'
        else:
            raise AssertionError(f'HEAD {hd[:12]} 的 {pth} 不是同一個物件，測試設定有誤')
        shutil.rmtree(U2)
        return ('R1 追加：上游 clone 加 refs/replace → fwd_archive.blob、fwd_events.repo_files 讀到的仍是原物件；R5：環境設 GIT_DIR 指向誘餌倉庫、日 K 倉庫加 refs/replace → fwd_prefix.reappear 都不受影響；'
                f'R2（p20）：補記日上游有日 K → 7；T1（p20）：補記 commit 早於最後封存包的上游 commit → 7；R7（p20，{shared["r7r3"][0]}）：上游有年度檔以外的交易日 → 7；R3（p20）：{"、".join(shared["r7r3"][1])} → 記缺 4、不當掉；參考價取整的一拆四照收')

    def p27_seen_filename_timezone():
        """D-429：首見檔名是台北時間。以小型合成上游走 ingest → snapshot → arrival。"""
        U, L = S / 'tz_up', S / 'tz_led'; sd = '2027-01-12'; HH = 'stock_id,market,part,revenue\n'; bad = []
        def commit_files(files, date):
            for nm, body in files.items():
                (U / nm).parent.mkdir(parents=True, exist_ok=True); (U / nm).write_text(body, encoding='utf-8')
            env = dict(fwd_inputs.GIT_ENV, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
            for c_ in ([] if (U / '.git').is_dir() else [['init', '-q']]) + [['add', '-A'], ['commit', '-q', '-m', 'x']]:
                subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(U), *c_], env=env, check=True, capture_output=True)
        sn = 'data/meta/revenue_seen/2026-12/'
        # 1001：01-11 台北 12:00 首見 100，台北 14:00（06:00Z）彙總表更正為 200；1002：跨日檔名，01-11 台北 04:02＝01-10 20:02Z
        commit_files({sn + '2027-01-11T040214_first.csv': HH + '1002,sii,0,102\n', sn + '2027-01-11T120000.csv': HH + '1001,sii,0,100\n',
                      'data/mops/revenue_hist/2026-12_twse.csv': 'stock_id,當月營收\n1001,200\n1002,102\n'}, '2027-01-11T06:00:00Z')
        fwd_revenue.ingest(U, 'HEAD', L, '2026-11', '2027-01-11T06:10:00Z')
        commit_files({sn + f'{sd}T215900.csv': HH + '1003,sii,0,103\n', sn + f'{sd}T220000.csv': HH + '1004,sii,0,104\n', sn + f'{sd}T220100.csv': HH + '1005,sii,0,105\n'}, f'{sd}T14:05:00Z')
        fwd_revenue.ingest(U, 'HEAD', L, '2026-11', f'{sd}T14:10:00Z')
        (S / 'tz_base.csv').write_text('month,market,code,name,revenue_k_twd\n2026-11-01,sii,1001,,1.0\n', encoding='utf-8')
        m = fwd_revenue.snapshot(L, S / 'tz_base.csv', '2026-12', sd, S / 'tz_out', now=f'{sd}T14:20:00Z')
        got = {r['code']: r['revenue_k_twd'] for r in rows(S / 'tz_out' / 'rev_snap_2026-12.csv') if r['month'][:7] == '2026-12'}
        led = {(r['code'], r['kind']): r['upstream_utc'] for r in rows(L / 'REV_VERSIONS.csv')}
        ar = fwd_revenue.arrival(U / 'data/meta/revenue_seen', '2026-12', f'{sd}T14:00:00Z')
        for nm, a_, b_ in (('訊號日台北 21:59 要收', got.get('1003'), '103.0'), ('台北 22:00 整要收', got.get('1004'), '104.0'), ('台北 22:01 不收', got.get('1005'), None),
                           ('截止後家數', m['n_current_after_cutoff'], 1), ('首見後 2 小時更正取更正值', got.get('1001'), '200.0'),
                           ('跨日檔名', led[('1002', 'seen')], '2027-01-10T20:02:14Z'), ('提交時間不動', led[('1001', 'hist')], '2027-01-11T06:00:00Z'),
                           ('iso 檔名', fwd_revenue.iso('2026-10-13T040214'), '2026-10-12T20:02:14Z'), ('iso 帶 Z 不動', fwd_revenue.iso('2026-10-13T04:02:14Z'), '2026-10-13T04:02:14Z'),
                           ('iso 帶 +08:00', fwd_revenue.iso('2026-10-13T04:02:14+08:00'), '2026-10-12T20:02:14Z'),
                           ('arrival 截止後', (ar['n_part0_before_cutoff'], ar['n_part0_after_cutoff']), (4, 1))):
            if a_ != b_:
                bad.append(f'{nm}：得 {a_}、應為 {b_}')
        assert not bad, '；'.join(bad)
        return '首見檔名當台北時間換成 UTC：訊號日 21:59、22:00 收、22:01 不收；首見後 2 小時的更正取更正值；台北 04:02＝前一日 20:02Z；提交時間與帶時區的時戳不動；arrival 同一口徑'

    for fn in (p20_archive_chain, p21_events_and_e50, p22_revenue_ledger_and_snapshots, p23_assemble_archive_and_entry, p24_prefix_three_levels, p25_bench, p26_d232_prefix_git_env, p27_seen_filename_timezone):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
