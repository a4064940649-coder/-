#!/usr/bin/env python3
"""GOV07c 確認題　補列包（GOV07C-AMEND-1）與官方原始檔→日 K 轉檔的合成測試（GOV07c_AMEND_SPEC 第七節 5；D-237 ③）。
只用合成資料（synth_gen.py → synth_upstream.py 的合成上游）；不跑引擎、不讀任何淨值（前綴檢查與新舊並列用手寫的合成輸出目錄）；不連網。
  a1 (C) 晚到事件：day 自動開待補列紀錄、當日包照常封存並記 pending_amend；amend 預覽→MON 收件→封存；AMEND_LOG、組裝套用（止日早於所屬日不套用）
  a2 (E) 上游改寫：COMPARE_LOG upstream_rewrite＋待補列；官方原始檔轉日 K（fwd_official convert）；amend 封存；轉檔程式雜湊不符、日期不符被拒；
     第二來源比對 crosscheck 預設關閉（2）、比對函式本身抓得到不符
  a3 拒絕：月營收、(A)(B)(D) 類、沒有待補列紀錄（人觸發）、出處機關不是官方、MON 收件 pack 不符、未封存日、--commit 不含晚到事件檔
  a4 期限：逾期 (E) → DEADLINE_LOG window_closed、不再收補列、day 照常；逾期 (C) → incomplete_close、day 此後一律 8；MON 收件撤回待補列紀錄
  a5 組裝（第一層）：偽造補列包改到別日檔、類別 A、營收快照、多出資料檔、收件所引雜湊不符、old_sha256 不是現行 → 拒絕；合法的第二包以最後一包為準
  a6 前綴檢查：清單只由 AMEND_LOG 導出 → PASS_B；第一個不同日早於所屬日 → FAIL；手寫 --amend → 2；AMEND_LOG 被改 → 2；不給 --forward → FAIL
  a7 新舊並列 amend-replay：PASS_B → old.json＋AMEND_REPLAY_LOG；組裝不含本包 → 2；不得重記；FAIL 細節 → 7
  a8 利率包月份標籤（D-243 M4、D-245）：於 M 月封存、內含截至 M−1 月 → 收；只到 M−2 月 → 拒；晚於 M−1（補封）須 MON 收件記 late_seal＋latest_data_month；收件檔帶 BOM → 拒；
     最新年月只看土地銀行列（D-247 S1）
  （D-247）a2 另含 B2：E 類改到 0050 列 → 7；a5 另含 B2 組裝層同核；（D-248 N2）a5 另含加引號的偽 0050 列 → 組裝拒絕、fwd_archive.count_rows 拒收（4）
  a9 B1：上游只改事件檔換行 → 不開待補列紀錄、不結案（COMPARE_LOG event_rewrite_same_rows 一列）；改了列 → 照舊開
  a10 B3：seal 同一止日只准追加 ok_amended（新組裝補列包集合嚴格包含前一列）
  a11 S3：fwd_official 方向欄辨識（缺「漲跌(+/-)」不乘號）
用法：python3 -I -B test_amend.py [--scratch <目錄>] [--keep]"""
import sys, csv, json, gzip, shutil, hashlib, argparse, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_inputs, fwd_archive, fwd_official                # noqa: E402

PY = [sys.executable, '-I', '-B']
RESULTS = []


def sh(*cmd, ok=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if ok is not None and r.returncode != ok:
        raise AssertionError(f'結束碼 {r.returncode}（預期 {ok}）：{" ".join(map(str, cmd[2:6]))[-120:]} | {r.stdout[-400:]} | {r.stderr[-300:]}')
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
    ap.add_argument('--scratch', default='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_amend')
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
    cal = [x for x in (UPD / 'calendar_full.csv').read_text().split('\n')[1:] if x]
    days = [d for d in cal if '2026-12-31' < d <= '2027-03-31']
    AR, OF = HERE / 'fwd_archive.py', HERE / 'fwd_official.py'
    nxt = lambda d: cal[cal.index(d) + 1]
    sh_ = {}

    def commit_with(base, files):
        """合成上游：在 base 上加（或換）幾個檔，回傳新 commit（不動分支、commit 時間同 base）。"""
        env = dict(fwd_inputs.GIT_ENV)
        env['GIT_COMMITTER_DATE'] = subprocess.run(['git', '-C', str(UP), 'show', '-s', '--format=%cI', base], capture_output=True, env=env, check=True).stdout.decode().strip()
        idx = S / 'tmp_index'; e2 = dict(env, GIT_INDEX_FILE=str(idx))
        subprocess.run(['git', '-C', str(UP), 'read-tree', base], env=e2, check=True, capture_output=True)
        for path, data in files.items():
            h = subprocess.run(['git', '-C', str(UP), 'hash-object', '-w', '--stdin'], input=data, capture_output=True, env=env, check=True).stdout.decode().strip()
            subprocess.run(['git', '-C', str(UP), 'update-index', '--add', '--cacheinfo', f'100644,{h},{path}'], env=e2, check=True, capture_output=True)
        t = subprocess.run(['git', '-C', str(UP), 'write-tree'], capture_output=True, env=e2, check=True).stdout.decode().strip(); idx.unlink()
        return subprocess.run(['git', '-C', str(UP), 'commit-tree', t, '-p', base, '-m', 'amend test'], capture_output=True, env=env, check=True).stdout.decode().strip()

    def up_file(c, path):
        return subprocess.run(['git', '-C', str(UP), 'cat-file', 'blob', f'{c}:{path}'], capture_output=True, env=dict(fwd_inputs.GIT_ENV), check=True).stdout

    def day(F, d, ok=0, c=None, now=None):
        return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', c or commit[d], '--now', now or f'{nxt(d)}T01:30:00Z',
                  '--test-completeness-min', '0.97', ok=ok)

    def receipt(F, name, **kw):
        f = F / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', **kw), ensure_ascii=False)); return f

    def sources(F, name, files, agency='臺灣證券交易所'):
        out = []
        for fn in files:
            out.append(dict(agency=agency, announce_date=days[0], doc_no_or_title='合成公告', archive_file=fn, archive_sha256=sha(F / 'evidence' / fn),
                            retrieved_utc='2027-01-30T01:00:00Z', source_location='合成來源（測試）'))
        p = S / name; p.write_text(json.dumps(out, ensure_ascii=False)); return p

    def amend(F, d, cls, src, *extra, ok=0, now=None, rpack=None):
        """預覽 → 寫 MON 收件檔 → 封存。回傳 (預覽 dict 或 None, stdout 物件)。"""
        base = [*PY, AR, 'amend', '--forward', F, '--date', d, '--class', cls, '--sources', src, '--now', now or f'{nxt(days[19])}T05:00:00Z', *extra]
        pv = sh(*base, '--preview')
        if pv.returncode != 0:
            assert ok == pv.returncode, pv.stdout
            return None, pv
        pv = json.loads(pv.stdout); rn = f'amend_{pv["pack"]}.json'
        receipt(F, rn, kind='amend', date=d, pack=rpack or pv['pack'], evidence_sha256=pv['evidence_sha256'])
        return pv, sh(*base, '--receipt', rn, ok=ok)

    def assemble(F, end, name, ok=0):
        w = S / f'work_{name}'
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F, '--end', end, '--work', w, '--init-repo', UP, ok=ok)
        return w if ok == 0 else r

    # ---- 共同前置：基準包、年度檔、封存 days[0..13]
    sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
       '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
       '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z', ok=0)
    TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
    pv = json.loads(sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--preview', ok=0).stdout)
    receipt(FW, 'year_2027.json', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])
    sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', '2027-01-01T02:00:00Z', ok=0)
    for d in days[:14]:
        day(FW, d)
    W_OLD = assemble(FW, days[13], 'old13')                    # 補列前的組裝（舊）
    FB = S / 'forward_base14'; shutil.copytree(FW, FB)        # D-247 B1 用：只封到 days[13] 的複本
    exr = set(x.split('/')[-1][:10] for x in subprocess.run(['git', '-C', str(UP), 'ls-tree', '--name-only', commit[days[20]], 'data/universe/exright/'],
                                                             capture_output=True, text=True, env=dict(fwd_inputs.GIT_ENV), check=True).stdout.split())
    D_C = next(d for d in reversed(days[8:12]) if d not in exr)   # 晚到事件的所屬日（該日原本沒有除權息檔）
    D_E = days[12]                                            # 上游改寫的日子
    first_c = next(ln.split(',')[2] for ln in up_file(commit[D_C], f'data/universe/daily/{D_C}.csv').decode().split('\n')[1:]
                   if ln and len(ln.split(',')[2]) == 4 and ln.split(',')[2] != '0050')
    late = f'date,stock_id,pre_close,ref_price,value,kind,open_base,limit_up,limit_down,ex_div_ref\n{D_C},{first_c},50.00,49.00,1.000000,息,,,,\n'.encode()

    def a1_late_event():
        out = []
        m13 = (FW / 'inputs' / days[13] / 'MANIFEST.json').read_bytes()
        cC = commit_with(commit[days[14]], {f'data/universe/exright/{D_C}.csv': late}); sh_['cC'] = cC
        r = day(FW, days[14], c=cC)
        pend = f'{D_C}.C.1.json'
        assert (FW / 'amend_pending' / pend).is_file() and f'amend_pending_opened {pend}' in r.stdout, r.stdout
        m = jload(FW / 'inputs' / days[14] / 'MANIFEST.json'); assert f'pending_amend: {pend}' in m['notes'] and 'event_files' in m
        out.append(f'day 偵測晚到事件 {D_C}（{first_c} 除息）→ {pend}；{days[14]} 照常封存、notes 記 pending_amend')
        r = day(FW, days[15], c=commit_with(commit[days[15]], {f'data/universe/exright/{D_C}.csv': late}))
        assert len(list((FW / 'amend_pending').glob(f'{D_C}.C.*.json'))) == 1, '同一晚到事件檔不重開'
        assert f'amend_pending {pend} 剩' in r.stdout, r.stdout
        (FW / 'evidence').mkdir(exist_ok=True); (FW / 'evidence' / 'ann_C.pdf').write_bytes(b'%PDF synthetic exright notice')
        src = sources(FW, 'srcC.json', ['ann_C.pdf'])
        pv, r = amend(FW, D_C, 'C', src, '--upstream', UP, '--commit', cC)
        name = f'{D_C}.amend1'; assert pv['pack'] == name and pv['replaced'] == [f'twt49u_{D_C}.csv'] and r.stdout.startswith(f'amend {name}'), r.stdout
        man = jload(FW / 'inputs' / name / 'MANIFEST.json'); am = man['amend']
        assert man['kind'] == 'amend' and am['class'] == 'C' and am['replaced_files'][0]['old_sha256'] is None and am['deadline_trading_day'] == days[days.index(D_C) + 10]
        assert fwd_inputs.canon_sha({k: v for k, v in am.items() if k != 'mon_receipt'}) == pv['evidence_sha256']
        al = rows(FW / 'AMEND_LOG.csv'); assert len(al) == 1 and al[0]['pack'] == name and al[0]['class'] == 'C' and al[0]['trigger_ref'] == pend
        assert fwd_archive.pending_state(FW)[pend]['status'] == 'amended'
        assert (FW / 'inputs' / days[13] / 'MANIFEST.json').read_bytes() == m13, '原包不動'
        sh(*PY, AR, 'verify', '--forward', FW, ok=0)
        w = assemble(FW, days[15], 'new15'); asm = jload(w / 'ASSEMBLY.json')
        assert asm['amends'] == [[name, al[0]['amend_manifest_sha256'], 'C', D_C]] and asm['chain'][-1][0] == name
        tw = gzip.decompress((w / 'twt49u' / 'twse-exright' / D_C[:4] / f'{D_C[:7]}.csv.gz').read_bytes()).decode()
        assert f'{D_C},{first_c},50,49,1,息' in tw, '組裝套用了晚到事件列'
        w2 = assemble(FW, days[days.index(D_C) - 1], 'before'); assert jload(w2 / 'ASSEMBLY.json')['amends'] == [], '止日早於所屬日不套用'
        r = sh(*PY, AR, 'amend', '--forward', FW, '--date', D_C, '--class', 'C', '--sources', src, '--upstream', UP, '--commit', cC, '--preview')
        assert r.returncode == 2 and '待補列紀錄' in r.stdout, '已補過、沒有新的待補列紀錄就不得再補'
        out.append(f'amend {name}（twt49u 新增一檔，old_sha256 null）→ AMEND_LOG、原包不動、verify 過、組裝套用、止日早於所屬日不套用、無新紀錄不得再補')
        return '；'.join(out)

    def a2_upstream_rewrite():
        out = []
        old = up_file(commit[D_E], f'data/universe/daily/{D_E}.csv').decode().split('\n')
        tgt = next(i for i, ln in enumerate(old) if ln and ln.split(',')[4] == 'twse' and len(ln.split(',')[2]) == 4 and ln.split(',')[2] != '0050' and ln.split(',')[8])
        f = old[tgt].split(','); f[8] = f'{float(f[8]) + 1:.2f}'; bad = list(old); bad[tgt] = ','.join(f)
        cE = commit_with(commit[days[16]], {f'data/universe/daily/{D_E}.csv': '\n'.join(bad).encode()})
        r = day(FW, days[16], c=cE)
        cl = rows(FW / 'COMPARE_LOG.csv'); pend = f'{D_E}.E.1.json'
        assert len(cl) == 1 and cl[0]['date'] == D_E and cl[0]['status'] == 'upstream_rewrite' and (FW / 'amend_pending' / pend).is_file(), r.stdout
        day(FW, days[17], c=commit_with(commit[days[17]], {f'data/universe/daily/{D_E}.csv': '\n'.join(bad).encode()}))
        assert len(rows(FW / 'COMPARE_LOG.csv')) == 1, '同一 (日, 上游 blob) 只記一次'
        assert (FW / 'inputs' / D_E / f'daily_{D_E}.csv').read_bytes() == '\n'.join(old).encode(), '首見版不動'
        out.append(f'上游改寫 {D_E} → COMPARE_LOG upstream_rewrite＋{pend}（不重記、首見版不動）')
        cur = (FW / 'inputs' / D_E / f'daily_{D_E}.csv').read_text().split('\n')
        fix = next(i for i, ln in enumerate(cur) if ln and ln.split(',')[4] == 'tpex' and ln.split(',')[8])

        def official(market, corr):
            data = []
            for i, ln in enumerate(cur[1:], 1):
                if not ln or ln.split(',')[4] != market:
                    continue
                x = ln.split(','); c = f'{float(x[8]) + 0.5:.2f}' if (i == corr and x[8]) else x[8]
                ch = x[11]
                if market == 'twse':
                    data.append([x[2], x[3], f'{int(x[9]):,}', x[14], f'{int(x[10]):,}', x[5], x[6], x[7], c, '<p>-</p>' if ch.startswith('-') else '<p>+</p>',
                                 ch.lstrip('-')])
                else:
                    data.append([x[2], x[3], c, ch, x[5], x[6], x[7], f'{int(x[9]):,}', f'{int(x[10]):,}', x[14], x[13]])
            if market == 'twse':
                return dict(stat='OK', date=D_E.replace('-', ''), tables=[dict(title='合成', fields=['證券代號', '證券名稱', '成交股數', '成交筆數', '成交金額', '開盤價',
                                                                                               '最高價', '最低價', '收盤價', '漲跌(+/-)', '漲跌價差'], data=data)])
            roc = f'{int(D_E[:4]) - 1911}/{D_E[5:7]}/{D_E[8:]}'
            return dict(date=roc, tables=[dict(fields=['代號', '名稱', '收盤', '漲跌', '開盤', '最高', '最低', '成交股數', '成交金額(元)', '成交筆數', '發行股數'], data=data)])
        EV = FW / 'evidence'; EV.mkdir(exist_ok=True)
        (EV / f'twse_{D_E}.json').write_text(json.dumps(official('twse', -1), ensure_ascii=False))
        (EV / f'tpex_{D_E}.json').write_text(json.dumps(official('tpex', fix), ensure_ascii=False))
        (EV / f'carry_{D_E}.csv').write_bytes((FW / 'inputs' / D_E / f'daily_{D_E}.csv').read_bytes())
        sh(*PY, OF, 'convert', '--date', D_E, '--twse', EV / f'twse_{D_E}.json', '--tpex', EV / f'tpex_{D_E}.json', '--carry', EV / f'carry_{D_E}.csv',
           '--out', EV / f'conv_{D_E}.csv', '--record', EV / f'conv_{D_E}.json', ok=0)
        rec = jload(EV / f'conv_{D_E}.json'); new = (EV / f'conv_{D_E}.csv').read_text().split('\n')
        assert rec['program_sha256'] == sha(OF) and rec['carried']['twse_shares'] > 50 and rec['dropped_codes'] == [], rec
        diff = [(a_, b_) for a_, b_ in zip(cur, new) if a_ != b_]
        assert len(cur) == len(new) and all(a_.split(',')[:11] == b_.split(',')[:11] and float(a_.split(',')[11] or 0) == float(b_.split(',')[11] or 0)
                                            for a_, b_ in diff if a_.split(',')[2] != cur[fix].split(',')[2]), '除更正那一列與漲跌寫法外，與首見版相同'
        assert new[fix].split(',')[8] == f'{float(cur[fix].split(",")[8]) + 0.5:.2f}'
        bad_j = official('twse', -1); bad_j['date'] = '20000101'; (S / 'tw_bad.json').write_text(json.dumps(bad_j, ensure_ascii=False))
        r = sh(*PY, OF, 'convert', '--date', D_E, '--twse', S / 'tw_bad.json', '--tpex', EV / f'tpex_{D_E}.json', '--carry', EV / f'carry_{D_E}.csv',
               '--out', S / 'x.csv', '--record', S / 'x.json', ok=4); assert '日期' in r.stdout
        r = sh(*PY, OF, 'crosscheck', '--date', D_E, ok=2); assert '未獲產品擁有者核准' in r.stdout
        mm = fwd_official.crosscheck_rows('\n'.join(cur).encode(), {**fwd_official.parse_market((EV / f'twse_{D_E}.json').read_bytes(), D_E, 'twse'),
                                                                      **fwd_official.parse_market((EV / f'tpex_{D_E}.json').read_bytes(), D_E, 'tpex')})
        assert [m[:2] for m in mm] == [[cur[fix].split(',')[2], 'close']], mm
        out.append('轉檔：除更正列外與首見版逐欄相同（漲跌寫法除外）、上市 shares 沿用 carry；日期不符 → 4；crosscheck 預設關閉 → 2、比對函式只抓到更正那一格')
        src = sources(FW, 'srcE.json', [f'twse_{D_E}.json', f'tpex_{D_E}.json'])
        (EV / 'conv_tam.json').write_text(json.dumps(dict(rec, program_sha256='0' * 64), ensure_ascii=False))
        _, r = amend(FW, D_E, 'E', src, '--convert-record', 'conv_tam.json', ok=2); assert '轉檔程式' in r.stdout, r.stdout
        i50 = next(i for i, ln in enumerate(cur) if ln and ln.split(',')[2] == '0050')          # D-247 B2：官方檔改到 0050 列 → 7
        (EV / f'twse50_{D_E}.json').write_text(json.dumps(official('twse', i50), ensure_ascii=False))
        sh(*PY, OF, 'convert', '--date', D_E, '--twse', EV / f'twse50_{D_E}.json', '--tpex', EV / f'tpex_{D_E}.json', '--carry', EV / f'carry_{D_E}.csv',
           '--out', EV / f'conv50_{D_E}.csv', '--record', EV / f'conv50_{D_E}.json', ok=0)
        src50 = sources(FW, 'srcE50.json', [f'twse50_{D_E}.json', f'tpex_{D_E}.json'])
        _, r = amend(FW, D_E, 'E', src50, '--convert-record', f'conv50_{D_E}.json', ok=7); assert '0050' in r.stdout, r.stdout
        assert not (FW / 'inputs' / f'{D_E}.amend1').exists()
        out.append('B2：更正後日 K 的 0050 列與現行版不同 → 7（不寫包）')
        pv, r = amend(FW, D_E, 'E', src, '--convert-record', f'conv_{D_E}.json')
        name = f'{D_E}.amend1'; am = jload(FW / 'inputs' / name / 'MANIFEST.json')['amend']
        assert am['class'] == 'E' and am['replaced_files'] == [dict(path=f'daily_{D_E}.csv', old_sha256=sha(FW / 'inputs' / D_E / f'daily_{D_E}.csv'),
                                                                     new_sha256=sha(EV / f'conv_{D_E}.csv'))] and am['converter']['sha256'] == sha(OF)
        w = assemble(FW, days[17], 'new17'); asm = jload(w / 'ASSEMBLY.json')
        assert [x[0] for x in asm['amends']] == [f'{D_C}.amend1', name]
        b = subprocess.run(['git', '-C', str(w / 'daily_repo'), 'cat-file', 'blob', f'HEAD:data/universe/daily/{D_E}.csv'], capture_output=True, env=dict(fwd_inputs.GIT_ENV)).stdout
        assert b == (EV / f'conv_{D_E}.csv').read_bytes(), '組裝的日 K 倉庫用更正後的整檔'
        sh_['W_NEW'] = w
        out.append(f'amend {name}：轉檔程式雜湊不符 → 2；封存後組裝的日 K 倉庫為官方轉檔整檔')
        return '；'.join(out)

    def a3_refusals():
        out = []
        src = sources(FW, 'srcR.json', ['ann_C.pdf'])
        for cls in ('A', 'B', 'D', 'REV'):
            r = sh(*PY, AR, 'amend', '--forward', FW, '--date', D_C, '--class', cls, '--sources', src, '--preview', ok=2); assert '月營收不得補列' in r.stdout
        out.append('(A)(B)(D)、月營收 → 2')
        r = sh(*PY, AR, 'amend', '--forward', FW, '--date', days[3], '--class', 'E', '--sources', src, '--preview', ok=2); assert '不得由人觸發' in r.stdout
        r = sh(*PY, AR, 'amend', '--forward', FW, '--date', days[25], '--class', 'E', '--sources', src, '--preview', ok=2); assert '沒有已封存的每日包' in r.stdout
        F2 = S / 'forward_ref'; shutil.copytree(FW, F2)
        cC2 = commit_with(commit[days[18]], {f'data/universe/exright/{days[16]}.csv': late.replace(D_C.encode(), days[16].encode())})
        day(F2, days[18], c=cC2)
        bad = sources(F2, 'srcBad.json', ['ann_C.pdf'], agency='合成交易所')
        r = sh(*PY, AR, 'amend', '--forward', F2, '--date', days[16], '--class', 'C', '--sources', bad, '--upstream', UP, '--commit', cC2, '--preview', ok=2)
        assert '機關' in r.stdout
        src2 = sources(F2, 'srcC2.json', ['ann_C.pdf'])
        _, r = amend(F2, days[16], 'C', src2, '--upstream', UP, '--commit', cC2, rpack=f'{days[16]}.amend9', ok=2); assert 'pack' in r.stdout
        _, r = amend(F2, days[16], 'C', src2, '--upstream', UP, '--commit', commit[days[18]], ok=2); assert '不含待補列紀錄' in r.stdout
        out.append('人觸發（沒有待補列紀錄）、未封存日、非官方機關、MON 收件 pack 不符、--commit 不含晚到事件檔 → 2')
        sh_['F2'], sh_['cC2'] = F2, cC2
        return '；'.join(out)

    def a4_deadlines():
        out = []
        F3 = S / 'forward_dl'; shutil.copytree(FW, F3)
        lines = up_file(commit[days[2]], f'data/universe/daily/{days[2]}.csv').decode().split('\n')
        x = lines[5].split(','); x[8] = f'{float(x[8] or 1) + 1:.2f}'; lines[5] = ','.join(x); bad = '\n'.join(lines).encode()
        day(F3, days[18], c=commit_with(commit[days[18]], {f'data/universe/daily/{days[2]}.csv': bad}))
        pend = f'{days[2]}.E.1.json'; assert (F3 / 'amend_pending' / pend).is_file()
        r = day(F3, days[19]); dlg = rows(F3 / 'DEADLINE_LOG.csv')
        assert dlg and dlg[0]['pending'] == pend and dlg[0]['outcome'] == 'window_closed' and dlg[0]['deadline_trading_day'] == days[12], (r.stdout, dlg)
        r = sh(*PY, AR, 'amend', '--forward', F3, '--date', days[2], '--class', 'E', '--sources', S / 'srcE.json', '--preview', ok=2); assert '期限已過' in r.stdout
        day(F3, days[20])
        out.append(f'(E) {days[2]} 逾期（期限 {days[12]}）→ DEADLINE_LOG window_closed、不再收補列、day 照常')
        F2 = sh_['F2']                                       # 有 C 類待補列（days[16]）的複本
        r = day(F2, days[19], ok=8, now=f'{days[27]}T01:30:00Z'); assert '未完成' in r.stdout
        dlg = rows(F2 / 'DEADLINE_LOG.csv'); assert [(x['class'], x['outcome']) for x in dlg] == [('C', 'incomplete_close')]
        day(F2, days[19], ok=8)
        sh(*PY, AR, 'amend', '--forward', F2, '--date', days[16], '--class', 'C', '--sources', S / 'srcC2.json', '--upstream', UP, '--commit', sh_['cC2'], '--preview', ok=2)
        out.append(f'(C) {days[16]} 逾期 → DEADLINE_LOG incomplete_close、day 此後一律 8、不再收補列')
        F4 = S / 'forward_wd'; shutil.copytree(FW, F4)
        day(F4, days[18], c=commit_with(commit[days[18]], {f'data/universe/daily/{days[17]}.csv': bad.replace(days[2].encode(), days[17].encode())}))
        pend = f'{days[17]}.E.1.json'; v = fwd_archive.pending_state(F4)[pend]
        receipt(F4, 'wd.json', kind='amend_withdraw', date=days[17], evidence_sha256='0' * 64)
        sh(*PY, AR, 'amend-withdraw', '--forward', F4, '--pending', pend, '--receipt', 'wd.json', ok=2)
        receipt(F4, 'wd.json', kind='amend_withdraw', date=days[17], evidence_sha256=v['sha256'])
        sh(*PY, AR, 'amend-withdraw', '--forward', F4, '--pending', pend, '--receipt', 'wd.json', ok=0)
        assert fwd_archive.pending_state(F4)[pend]['status'] == 'withdrawn'
        sh(*PY, AR, 'amend', '--forward', F4, '--date', days[17], '--class', 'E', '--sources', S / 'srcE.json', '--preview', ok=2)
        for F_ in (F2, F3, F4):
            shutil.rmtree(F_)
        out.append('待補列紀錄只能以 MON 收件撤回（所引雜湊不符 → 2）；撤回後不得補列')
        return '；'.join(out)

    def a5_assembly_forgery():
        out = []
        name1 = f'{D_E}.amend1'; am1 = jload(FW / 'inputs' / name1 / 'MANIFEST.json')['amend']
        cur = (FW / 'inputs' / name1 / f'daily_{D_E}.csv').read_bytes(); lines = cur.decode().split('\n')
        i = next(k for k, ln in enumerate(lines) if ln and ln.split(',')[4] == 'twse' and ln.split(',')[2] != '0050' and ln.split(',')[8])
        x = lines[i].split(','); x[8] = f'{float(x[8]) + 0.25:.2f}'; lines[i] = ','.join(x); nb = '\n'.join(lines).encode()

        def forge(tag, mutate, expect):
            F5 = S / 'forward_forge'; shutil.copytree(FW, F5)
            ch = fwd_archive.chain(F5); n2 = f'{D_E}.amend2'; path = f'daily_{D_E}.csv'
            am = json.loads(json.dumps(am1)); am.pop('mon_receipt'); am['pack'] = n2
            am['replaced_files'] = [dict(path=path, old_sha256=hashlib.sha256(cur).hexdigest(), new_sha256=hashlib.sha256(nb).hexdigest())]
            files = {path: nb}; rk = dict(kind='amend', date=D_E, pack=n2)
            mutate(am, files, rk)
            rb = json.dumps(dict(format='GOV07C-RECEIPT-1', evidence_sha256=rk.pop('ev', None) or fwd_inputs.canon_sha(am), **rk), ensure_ascii=False).encode()
            am['mon_receipt'] = dict(file='mon_receipt_x.json', sha256=hashlib.sha256(rb).hexdigest())
            fl = [(p, b, 'forged') for p, b in files.items()] + [('mon_receipt_x.json', rb, 'forged')]
            fwd_archive.write_pack(F5, n2, 'amend', fl, dict(amend=am, notes=[]), ch[-1][3], '2027-02-01T00:00:00Z')
            w = S / 'work_forge'
            r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F5, '--end', days[17], '--work', w, '--init-repo', UP)
            if expect == 0:
                assert r.returncode == 0, r.stdout
                b = subprocess.run(['git', '-C', str(w / 'daily_repo'), 'cat-file', 'blob', f'HEAD:data/universe/daily/{D_E}.csv'],
                                   capture_output=True, env=dict(fwd_inputs.GIT_ENV)).stdout
                assert b == nb, '同一路徑以鏈上最後一個補列包為準'
            else:
                assert r.returncode == 2 and expect in r.stdout, (tag, r.stdout)
            shutil.rmtree(F5); shutil.rmtree(w, ignore_errors=True); out.append(f'{tag}→{"OK" if expect == 0 else "拒絕"}')

        other = days[11]
        forge('合法的第二包', lambda am, f, rk: None, 0)

        def other_day(am, f, rk):
            ob = (FW / 'inputs' / other / f'daily_{other}.csv').read_bytes(); f.clear(); f[f'daily_{other}.csv'] = ob
            am['replaced_files'] = [dict(path=f'daily_{other}.csv', old_sha256=hashlib.sha256(ob).hexdigest(), new_sha256=hashlib.sha256(ob).hexdigest())]
        forge('改到別日檔', other_day, '不准的路徑')
        forge('類別 A', lambda am, f, rk: am.update({'class': 'A'}), '只准 C、E')

        def revsnap(am, f, rk):
            f.clear(); f['rev_snap_2027-01.csv'] = b'x\n'; am['replaced_files'] = [dict(path='rev_snap_2027-01.csv', old_sha256=None, new_sha256=hashlib.sha256(b'x\n').hexdigest())]
        forge('營收快照', revsnap, '不准的路徑')
        forge('多出資料檔', lambda am, f, rk: f.update({'e50_row_x.csv': b'date,adj\n'}), '清單以外')
        forge('收件所引雜湊不符', lambda am, f, rk: rk.update(ev='0' * 64), '所引雜湊不符')
        def e50(am, f, rk):                                   # D-247 B2：組裝層同核
            ls = cur.decode().split('\n'); k = next(j for j, ln in enumerate(ls) if ln and ln.split(',')[2] == '0050')
            y = ls[k].split(','); y[8] = f'{float(y[8]) + 0.05:.2f}'; ls[k] = ','.join(y); b = '\n'.join(ls).encode()
            f[f'daily_{D_E}.csv'] = b; am['replaced_files'][0]['new_sha256'] = hashlib.sha256(b).hexdigest()
        forge('E 類改到 0050 列', e50, '0050 列')
        def quoted(am, f, rk):                                # D-248 N2：加引號的偽 0050 列（split 認不到、pandas 會讀到）
            ls = cur.decode().split('\n'); k = next(j for j, ln in enumerate(ls) if ln and ln.split(',')[2] == '0050')
            y = ls[k].split(','); y[0] = '"' + y[0] + '"'; y[2] = '"0050"'; y[8] = '90.00'; ls.insert(k, ','.join(y)); b = '\n'.join(ls).encode()
            f[f'daily_{D_E}.csv'] = b; am['replaced_files'][0]['new_sha256'] = hashlib.sha256(b).hexdigest()
            sh_['quoted'] = b
        forge('加引號的偽 0050 列', quoted, '雙引號')
        try:
            fwd_archive.count_rows(sh_['quoted'], D_E); raise AssertionError('count_rows 應拒收含雙引號的日 K')
        except fwd_archive.ArchiveError as e:
            assert e.code == 4 and '雙引號' in str(e)
        forge('old_sha256 不是現行內容', lambda am, f, rk: am['replaced_files'][0].update(old_sha256=am1['replaced_files'][0]['old_sha256']), 'old_sha256')
        return '；'.join(out)

    def mkout(d, end, diff_from=None, env_asm=None):
        """手寫的合成輸出目錄（前綴檢查只比檔案；不跑引擎）：diff_from 起 nav、l1 不同。"""
        d.mkdir(parents=True)
        ds = [x for x in cal if '2027-01-01' <= x <= end]
        (d / 'nav.csv').write_text('date,nav\n' + ''.join(f'{x},{1 + (0.5 if diff_from and x >= diff_from else 0)}\n' for x in ds))
        (d / 'state.csv').write_text('date,n\n' + ''.join(f'{x},0\n' for x in ds))
        (d / 'l1.csv').write_text('date,h\n' + ''.join(f'{x},{"b" if diff_from and x >= diff_from else "a"}\n' for x in ds))
        (d / 'trades.csv').write_text('code,ent_date,exit_date,why\n'); (d / 'fills.csv').write_text('date,code,side\n')
        (d / 'signals.json').write_text(json.dumps(dict(info=[])))
        (d / 'ENV.json').write_text(json.dumps(dict(entry_sha256='e' * 64, assembly_sha256=env_asm)))
        (d / 'OVERRIDES.json').write_text(json.dumps(dict(start='2027-01-04', rev_mode='snapshot')))
        return d

    def prefix(prev, cur, wprev, wcur, tag, *extra):
        r = sh(*PY, HERE / 'fwd_prefix.py', 'surge', '--prev', prev, '--cur', cur, '--prev-assembly', wprev / 'ASSEMBLY.json', '--cur-assembly', wcur / 'ASSEMBLY.json',
               '--cur-inputs', wcur, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_{tag}.json', *extra)
        return r.returncode, r.stdout.strip().split()[-1] if r.stdout.strip() else ''

    def a6_prefix():
        W_NEW = sh_['W_NEW']; old = mkout(S / 'out_old', days[13])
        good = mkout(S / 'out_good', days[17], diff_from=D_C, env_asm=sha(W_NEW / 'ASSEMBLY.json'))
        early = mkout(S / 'out_early', days[17], diff_from=days[5])
        rc, st = prefix(old, good, W_OLD, W_NEW, 'good', '--forward', FW); assert (rc, st) == (0, 'PASS_B'), st
        det = jload(S / 'prefix_good.json'); assert det['L0']['amend_packs'] == [f'{D_C}.amend1', f'{D_E}.amend1'] and det['L0']['amend_first'] == D_C, det['L0']
        sh_['good'] = good
        rc, st = prefix(old, early, W_OLD, W_NEW, 'early', '--forward', FW); assert (rc, st) == (1, 'FAIL')
        rc, st = prefix(old, good, W_OLD, W_NEW, 'nofw'); assert (rc, st) == (1, 'FAIL'), '不給 --forward 就沒有補列清單'
        (S / 'hand.json').write_text(json.dumps([dict(pack=f'{D_C}.amend1', earliest_data_date=D_C)]))
        rc, st = prefix(old, good, W_OLD, W_NEW, 'hand', '--amend', S / 'hand.json'); assert rc == 2
        rc, st = prefix(old, good, W_OLD, W_NEW, 'hand2', '--forward', FW, '--amend', S / 'hand.json', '--receipts', FW / 'receipts'); assert rc == 2
        F6 = S / 'forward_log'; shutil.copytree(FW, F6)
        t = (F6 / 'AMEND_LOG.csv').read_text(); (F6 / 'AMEND_LOG.csv').write_text(t.replace(f',{D_E},', f',{days[2]},'))
        rc, st = prefix(old, good, W_OLD, W_NEW, 'tam', '--forward', F6); assert rc == 2
        shutil.rmtree(F6)
        return 'AMEND_LOG 導出 → PASS_B（兩包、最早所屬日＝晚到事件日）；補列所屬日之前就不同 → FAIL；不給 --forward → FAIL；手寫 --amend／--receipts → 2；AMEND_LOG 被改 → 2'

    def a7_replay():
        P = f'{D_C}.amend1'; new = FW / 'outputs_amend' / P / 'new'; new.parent.mkdir(parents=True)
        shutil.copytree(sh_['good'], new); old = S / 'out_old'
        base = [*PY, AR, 'amend-replay', '--forward', FW, '--pack', P, '--old', old, '--new', new]
        sh(*base, '--new-assembly', W_OLD / 'ASSEMBLY.json', '--prefix-detail', S / 'prefix_good.json', ok=2)    # 組裝不含本包
        r = sh(*base, '--new-assembly', sh_['W_NEW'] / 'ASSEMBLY.json', '--prefix-detail', S / 'prefix_good.json', ok=0); assert 'PASS_B' in r.stdout
        oj = jload(FW / 'outputs_amend' / P / 'old.json'); assert oj['files']['nav.csv'] == sha(old / 'nav.csv')
        rl = rows(FW / 'AMEND_REPLAY_LOG.csv'); assert len(rl) == 1 and rl[0]['replay_new_nav_sha256'] == sha(new / 'nav.csv') and rl[0]['prefix_status'] == 'PASS_B'
        sh(*base, '--new-assembly', sh_['W_NEW'] / 'ASSEMBLY.json', '--prefix-detail', S / 'prefix_good.json', ok=2)
        P2 = f'{D_E}.amend1'; new2 = FW / 'outputs_amend' / P2 / 'new'; new2.parent.mkdir(parents=True); shutil.copytree(sh_['good'], new2)
        sh(*PY, AR, 'amend-replay', '--forward', FW, '--pack', P2, '--old', old, '--new', new2, '--new-assembly', sh_['W_NEW'] / 'ASSEMBLY.json',
           '--prefix-detail', S / 'prefix_early.json', ok=7)
        assert rows(FW / 'AMEND_LOG.csv')[0]['replay_new_dir'] == '', 'AMEND_LOG 不改'
        return '新舊並列：PASS_B → old.json（舊輸出逐檔 sha256，不複製）＋AMEND_REPLAY_LOG；組裝不含本包 → 2；不得重記 → 2；前綴 FAIL → 7；AMEND_LOG 不改'

    def a8_rate_label():
        F7 = S / 'forward_rate'; shutil.copytree(FW, F7)

        def gz(upto):
            ms = [f'{y}-{m:02d}' for y in (2026, 2027) for m in range(1, 13) if f'{y}-{m:02d}' <= upto]
            return gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'土地銀行,{int(k[:4]) - 1911}{k[5:]},1.700\n' for k in ms)).encode('utf-8'), mtime=0)

        def seal(M, upto, ok, bom=False, F=None, **kw):
            F = F or F7; src = S / f'rate_{M}_{upto}.csv.gz'; src.write_bytes(gz(upto))
            f = receipt(F, f'rate_{M}.json', kind='rate', date=M, evidence_sha256=sha(src), **kw)
            if bom:
                f.write_bytes(b'\xef\xbb\xbf' + f.read_bytes())
            return sh(*PY, AR, 'rate', '--forward', F, '--month', M, '--file', src, '--receipt', f'rate_{M}.json', '--now', '2027-03-01T00:00:00Z', ok=ok)
        r = seal('2027-03', '2027-01', 2); assert 'M−1' in r.stdout, r.stdout
        src = S / 'rate_s1.csv.gz'                                                                     # D-247 S1：別家銀行多一個月不算
        src.write_bytes(gzip.compress(gzip.decompress(gz('2027-01')) + '臺灣銀行,11602,1.600\n'.encode('utf-8'), mtime=0))
        receipt(F7, 'rate_2027-03.json', kind='rate', date='2027-03', evidence_sha256=sha(src))
        r = sh(*PY, AR, 'rate', '--forward', F7, '--month', '2027-03', '--file', src, '--receipt', 'rate_2027-03.json', '--now', '2027-03-01T00:00:00Z', ok=2)
        assert 'M−1' in r.stdout and '2027-01' in r.stdout, r.stdout
        r = seal('2027-03', '2027-03', 2); assert 'late_seal' in r.stdout, r.stdout                      # 晚於 M−1 卻沒記補封
        seal('2027-03', '2027-03', 2, late_seal=True, latest_data_month='2027-02')                         # 所記最新月不符
        seal('2027-03', '2027-02', 2, late_seal=True, latest_data_month='2027-02')                         # 不是補封卻記 late_seal
        r = seal('2027-03', '2027-02', 2, bom=True); assert 'BOM' in r.stdout, r.stdout
        F8 = S / 'forward_rate_late'; shutil.copytree(F7, F8)
        seal('2027-03', '2027-02', 0)
        m = jload(F7 / 'inputs' / '_rate_2027-03' / 'MANIFEST.json'); assert m['late_seal'] is False and m['latest_data_month'] == '2027-02'
        seal('2027-03', '2027-05', 0, F=F8, late_seal=True, latest_data_month='2027-05')                  # D-245 補封：標籤照逐月連續取 M、檔內到 2027-05
        seal('2027-04', '2027-05', 0, F=F8, late_seal=True, latest_data_month='2027-05')
        m = jload(F8 / 'inputs' / '_rate_2027-04' / 'MANIFEST.json'); assert m['late_seal'] is True and m['latest_data_month'] == '2027-05'
        shutil.rmtree(F8)
        shutil.rmtree(F7)
        return '利率包 2027-03：只到 2027-01 → 2；土地銀行只到 2027-01、別家銀行到 2027-02 → 2（S1）；含 2027-03 未記補封、所記最新月不符、非補封卻記 late_seal、收件檔帶 BOM → 2；截至 2027-02 → 收；補封（D-245）2027-03、2027-04 兩包皆含到 2027-05、收件記 late_seal＋latest_data_month → 收'

    def a9_event_rewrite_same_rows():
        """D-247 B1：上游只改舊日事件檔的換行（列內容相同）→ 不開待補列紀錄、不結案；COMPARE_LOG 只記一列。"""
        DX = next(d for d in days[1:6] if d in exr)          # 期限（DX 後第 10 個開市日）在 days[14] 之前就已過
        ob = up_file(commit[days[13]], f'data/universe/exright/{DX}.csv'); nb = ob.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        assert nb != ob
        cX = commit_with(commit[days[14]], {f'data/universe/exright/{DX}.csv': nb})
        r = day(FB, days[14], c=cX)
        assert not list((FB / 'amend_pending').glob('*.json')) if (FB / 'amend_pending').is_dir() else True, r.stdout
        cl = rows(FB / 'COMPARE_LOG.csv'); assert [(x['date'], x['status']) for x in cl] == [(DX, 'event_rewrite_same_rows')], cl
        day(FB, days[15], c=commit_with(commit[days[15]], {f'data/universe/exright/{DX}.csv': nb}))
        r = day(FB, days[16], c=commit_with(commit[days[16]], {f'data/universe/exright/{DX}.csv': nb}))
        assert len(rows(FB / 'COMPARE_LOG.csv')) == 1 and not (FB / 'DEADLINE_LOG.csv').exists() and '未完成' not in r.stdout
        ls_ = nb.decode().split('\r\n'); x = ls_[1].split(','); x[4] = f'{float(x[4] or 0) + 0.5:.6f}'; ls_[1] = ','.join(x)   # 對照：改了列內容 → 照舊開
        F9 = S / 'forward_b1'; shutil.copytree(FB, F9)
        day(F9, days[17], c=commit_with(commit[days[17]], {f'data/universe/exright/{DX}.csv': '\r\n'.join(ls_).encode()}))
        assert (F9 / 'amend_pending' / f'{DX}.C.1.json').is_file()
        shutil.rmtree(F9); shutil.rmtree(FB)
        return f'{DX} 除權息檔只改換行（\\n→\\r\\n）：days[14]～[16] 三次 day 結束碼 0、不開待補列紀錄、沒有 DEADLINE_LOG、COMPARE_LOG 只一列 event_rewrite_same_rows；改了列內容 → 照舊開 {DX}.C.1'

    def a10_seal_amended():
        """D-247 B3：同一止日只准追加 ok_amended，且新組裝的補列包集合嚴格包含前一列。"""
        F10 = S / 'forward_seal'; shutil.copytree(FW, F10); E = days[17]      # seal 讀鏈（W4，D-254：止日須有每日包）
        (F10 / 'SEALED_LOG.csv').unlink(missing_ok=True)
        o = mkout(S / 'out_seal', E); env = jload(o / 'ENV.json'); env.update(panel_last=E, python='3.x'); (o / 'ENV.json').write_text(json.dumps(env))
        def seal(tag, amends, ok):
            p = S / f'asm_{tag}.json'; p.write_text(json.dumps(dict(end=E, manifest_chain_head='h' * 64, amends=[[n, h, 'E', n[:10]] for n, h in amends])))
            return sh(*PY, AR, 'seal', '--forward', F10, '--date', E, '--outputs', o, '--assembly', p, '--now', f'{nxt(E)}T01:00:00Z', ok=ok)
        A1, A2, A3 = (f'{days[10]}.amend1', '1' * 64), (f'{days[15]}.amend1', '2' * 64), (f'{days[16]}.amend1', '3' * 64)
        seal('a', [A1], 0)
        r = seal('b', [A1], 2); assert '嚴格包含' in r.stdout
        seal('c', [A2], 2)                                   # 不包含前一列
        seal('d', [A2, A3], 2)
        r = seal('e', [A1, A2], 0); assert 'ok_amended' in r.stdout
        seal('f', [A1, A3], 2)                               # 不嚴格包含前一列（少 A2）
        seal('g', [A1, A2, A3], 0)
        sl = rows(F10 / 'SEALED_LOG.csv')
        assert [x['status'] for x in sl] == ['ok', 'ok_amended', 'ok_amended'] and sl[-1]['amends'] == ' '.join(f'{n}@{h}' for n, h in (A1, A2, A3)), sl
        shutil.rmtree(F10)
        return '同日再封：補列包相同、不包含、不嚴格包含 → 2；嚴格包含 → ok_amended（兩次）；amends 欄＝包名@MANIFEST sha256'

    def a11_official_sign():
        """D-247 S3：沒有「漲跌(+/-)」方向欄時不乘號；方向欄只認含「+」的欄。"""
        D = days[3]; ymd = D.replace('-', '')
        base = ['證券代號', '證券名稱', '成交股數', '成交筆數', '成交金額', '開盤價', '最高價', '最低價', '收盤價']
        row = ['1101', 'X', '1,000', '3', '50,000', '50.00', '51.00', '49.00', '49.50']
        p = lambda fields, data: fwd_official.parse_market(json.dumps(dict(stat='OK', date=ymd, tables=[dict(fields=fields, data=data)])).encode(), D, 'twse')['1101'][11]
        assert p(base + ['漲跌價差'], [row + ['-0.50']]) == '-0.5', '缺方向欄：價差帶號照原值，不再反轉'
        assert p(base + ['漲跌價差'], [row + ['0.50']]) == '0.5'
        assert p(base + ['漲跌(+/-)', '漲跌價差'], [row + ['<p style= color:green>-</p>', '0.50']]) == '-0.5'
        assert p(base + ['漲跌(+/-)', '漲跌價差'], [row + ['<p style= color:red>+</p>', '0.50']]) == '0.5'
        assert fwd_official.RULES == 'GOV07C-CONVERT-RULES-2'
        return '缺「漲跌(+/-)」欄：價差 -0.50 → -0.5、0.50 → 0.5（舊版會把 -0.50 反成 0.5）；有方向欄照乘號'

    for fn in (a1_late_event, a2_upstream_rewrite, a3_refusals, a4_deadlines, a5_assembly_forgery, a6_prefix, a7_replay, a8_rate_label,
               a9_event_rewrite_same_rows, a10_seal_amended, a11_official_sign):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
