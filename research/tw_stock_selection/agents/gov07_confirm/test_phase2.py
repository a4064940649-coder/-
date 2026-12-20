#!/usr/bin/env python3
"""GOV07c 確認題　第二階段測試（封存鏈、事件與 0050 當日列、營收版本帳與快照、正式封存格式的組裝、前綴檢查、對照序列）。
只用合成資料（synth_gen.py 的 full 包 → synth_upstream.py 的合成上游倉庫）；不讀任何真實輸入檔、不對真實資料執行引擎或對照序列程式。
（benchlib 的程式檔本身是真的——p26 用它在合成的 0050 序列與利率檔上算合成的對照序列；不讀它預設的真實資料檔。）
用法：python3 -I -B test_phase2.py [--scratch <目錄>] [--keep]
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
    cal = [x for x in (SRC / 'calendar.csv').read_text().split('\n')[1:] if x]
    days = [d for d in cal if '2026-12-31' < d <= END]
    ext = {r['rev_month']: r['actual_deadline'] for r in rows(SRC / 'deadline' / 'deadline_exceptions.csv') if r['apply'].strip() == '1'}
    sigs = {fwd_revenue.signal_day(cal, m, ext): m for m in ('2027-01', '2027-02', '2027-03', '2027-04', '2027-05', '2027-06', '2027-07')}
    AR = HERE / 'fwd_archive.py'
    nxt = lambda d: cal[cal.index(d) + 1]
    shared = {}

    def archive_day(F, d, ok=0, extra=(), c=None):
        return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', c or commit[d], '--now', f'{nxt(d)}T01:30:00Z', '--test-completeness-min', '0.97', *extra, ok=ok)

    def p20_archive_chain():
        r = sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
               '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
               '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z', ok=0)
        sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
           '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
           '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', ok=2)             # 基準包不得重建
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
                    if k == 'no0050':                        # 附官方停牌公告出處才收
                        F3 = S / 'forward_neg3'; shutil.copytree(F2, F3)
                        archive_day(F3, d, ok=0, c=c2, extra=('--allow-no-0050', '合成：證交所公告 0050 停牌（測試）'))
                        assert any('no_0050_row_allowed' in x for x in jload(F3 / 'inputs' / d / 'MANIFEST.json')['notes']); shutil.rmtree(F3)
                assert '完整度' in got['short'] and '0050' in got['no0050'], got
                r = archive_day(F2, '2027-03-03')
                assert r.returncode == 0                      # 03-02 記缺後 03-03 仍可封存（鏈接到前一個存在的包）；組裝時會因缺日被擋
                shared['neg'] = got; shutil.rmtree(F2)
            archive_day(FW, d)
        archive_day(FW, days[10], ok=2)                      # 已封存的日子不得重收（首見定版）
        v = json.loads(sh(*PY, AR, 'verify', '--forward', FW, ok=0).stdout)
        assert v['n_packs'] == len(days) + 1 and v['upto'] == END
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
        assert len(ops) == 2 + len(days) + n_snap + 1 and ops[-1]['exit_code'] == '2' and len({r['date'] for r in il}) == len(days) + 1
        shared['verify'] = v
        return (f'基準包＋{len(days)} 個每日包、{n_snap} 份營收快照；雜湊鏈與 INPUT_LOG 核對通過（鏈頭 {v["head_manifest_sha256"][:12]}）；'
                '完整度不足、沒有 0050 列、檔內日期不符、沒有欄名 → 記缺不封存（結束碼 4）；附官方停牌出處才收沒有 0050 列的日子；'
                '重收已封存日、重建基準包 → 拒絕；改每日包一個位元組或改 MANIFEST → verify 不過')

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
        assert evd == ['2027-01-20', '2027-07-19'], evd      # 合成 0050 前推期兩次除息
        pk = {f.name[7:17]: sorted(x for x in f.read_text().split('\n')[1:] if x) for f in sorted((PF / 'days').glob('*/twt49u_*.csv'))}
        n = 0
        for d, want in pk.items():
            got = [x for x in (FW / 'inputs' / d / f'twt49u_{d}.csv').read_text().split('\n')[1:] if x and ',0050,' not in x]
            norm = lambda r: ','.join([r.split(',')[0], r.split(',')[1]] + [str(float(x)) for x in r.split(',')[2:5]] + [r.split(',')[5]])
            assert sorted(map(norm, got)) == sorted(map(norm, want)), d; n += len(got)
        rk = sorted(x for f in sorted((PF / 'days').glob('*/reduce_*.csv')) for x in f.read_text().split('\n')[1:] if x)
        ra = sorted(x for f in sorted((FW / 'inputs').glob('*/reduce_*.csv')) for x in f.read_text().split('\n')[1:] if x)
        assert rk == ra and len(rk) >= 1
        shared['e50_rows'] = len(e50.strip().split('\n')) - 1
        return f'0050 含息：逐日列接起來與整段重算逐位元相同（{shared["e50_rows"]} 列）；無成交日不出列；除權息每日列 {n} 筆、減資 {len(rk)} 筆與來源相同'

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
        metas = {m: jload(FW / 'inputs' / d / f'rev_snap_{m}.meta.json') for d, m in sigs.items()}
        assert all(x['batch_status'] == 'complete' and x['read'] == 'A' for x in metas.values())
        assert metas['2027-02']['corrections_applied_by_month'] == {} and metas['2027-03']['corrections_applied_by_month'] == {'2027-02': 1}, metas['2027-03']
        assert metas['2027-01']['n_prev_month_reference'] > 100 and metas['2027-03']['n_excluded_part_not0'] > 0
        assert '2027-02' in metas['2027-07']['hist_tables_observed']
        bl = rows(FW / 'revenue' / 'REV_BATCH_LOG.csv'); assert len(bl) == 7
        # 快照不得重做；讀法乙只供差異統計；缺批（到齊比不足）照樣出快照但記 short
        T = S / 'rev_tmp'; shutil.copytree(FW / 'revenue', T)
        try:
            fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-03', '2027-04-15T14:00:00Z', T / 'pending'); raise AssertionError('快照被重做')
        except fwd_revenue.RevError:
            pass
        mb = fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-03', '2027-04-15T14:00:00Z', T / 'outB', read='B', now='2027-04-15T14:10:00Z')
        sb = {(r['month'][:7], r['code']): r['revenue_k_twd'] for r in rows(T / 'outB' / 'rev_snap_2027-03.csv')}
        assert sb[('2027-02', fx['code'])] == fx['old'] and sum(1 for k in s3 if s3[k] != sb.get(k)) == 1
        ms = fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-06', '2027-07-07T14:00:00Z', T / 'outS', now='2027-07-07T14:10:00Z')
        assert ms['batch_status'] == 'short' and ms['arrival_ratio'] < 0.97 and ms['n_current_month'] > 0
        try:
            fwd_revenue.snapshot(T, FW / 'inputs' / '_init' / 'REV_BASE.csv', '2027-07', '2027-08-01T00:00:00Z', T / 'outN'); raise AssertionError('沒有任何一列卻出了快照')
        except fwd_revenue.RevError:
            pass
        shutil.rmtree(T)
        return (f'版本帳 {len(led)} 列（更正版本 1 列；同值重列不另記）；讀法甲：2027-02 快照取首次值、2027-03 快照取已更正值；part＝1 不收；'
                f'遲報當月不用；7 份快照到齊比皆 ≥ 0.97；重做被拒；提早截止 → short（到齊比 {ms["arrival_ratio"]:.2f}，照樣只用截止前資料）；截止前沒有任何一列 → 不出快照')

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
        assert asm['pack_format'] == 'GOV07C-ARCHIVE-1' and asm['n_packs'] == len(days) + 1 and asm['manifest_chain_head'] == shared['verify']['head_manifest_sha256']
        assert [x['month'] for x in asm['rev_snapshots']] == sorted(sigs.values()) and asm['synthetic'] is True
        for f in sorted((SRC / 'twt49u').glob('*/*.csv.gz')):   # 基準月檔經「接成一個檔 → 組裝工具再分月」之後逐位元相同
            assert (w / 'twt49u' / 'twse-exright' / f.parent.name / f.name).read_bytes() == f.read_bytes(), f.name
        o, _ = entry(w, END, 'full'); shared['o'] = o
        cnt = jload(o / 'counters.json'); assert cnt['n_delist'] >= 1 and cnt['n_buy'] > 10
        r = sh(*PY, AR, 'seal', '--forward', FW, '--date', END, '--outputs', o, '--assembly', w / 'ASSEMBLY.json', '--now', '2027-09-01T02:00:00Z', ok=0)
        sl = rows(FW / 'SEALED_LOG.csv'); assert len(sl) == 1 and sl[0]['nav_sha256'] == sha(o / 'nav.csv') and sl[0]['inputs_head_manifest_sha256'] == asm['manifest_chain_head']
        sh(*PY, AR, 'seal', '--forward', FW, '--date', END, '--outputs', o, '--assembly', w / 'ASSEMBLY.json', ok=2)
        # 鏈被動過 → 組裝拒絕；缺一日 → 組裝拒絕
        F4 = S / 'forward_gap'; shutil.copytree(FW, F4); shutil.rmtree(F4 / 'inputs' / '2027-05-05')
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', END, '--work', S / 'work_gap', '--init-repo', UP); assert r.returncode == 2 and '缺每日包' in r.stdout
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', '2027-04-30', '--work', S / 'work_gap2', '--init-repo', UP, ok=0)
        f = F4 / 'inputs' / '2027-04-07' / 'e50_row_2027-04-07.csv'; f.write_text(f.read_text().replace('2027-04-07,1', '2027-04-07,2'))
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F4, '--end', '2027-04-30', '--work', S / 'work_gap3', '--init-repo', UP); assert r.returncode == 2 and 'sha256 不符' in r.stdout
        shutil.rmtree(F4)
        return f'正式封存格式組裝（鏈 {asm["n_packs"]} 包、7 份快照）→ 進入點快照模式跑完；基準月檔往返逐位元相同；SEALED_LOG 一列、同止日不得再封；缺日或改檔 → 組裝拒絕'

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
        det = doctored('舊輸入包被換（有 MON 收件的補列）', chain, 'PASS_B', extra=('--amend', am))

        def chain_and_early(d, wd):
            chain(d, wd); (d / 'nav.csv').write_text((d / 'nav.csv').read_text().replace('2027-05-20,1', '2027-05-20,2'))
        det = doctored('補列之前就不同', chain_and_early, 'FAIL', extra=('--amend', am))
        pl = rows(S / 'PREFIX_LOG.csv'); assert len(pl) >= 15 and {r['status'] for r in pl} == {'PASS', 'PASS_A', 'PASS_B', 'FAIL'}
        shared['runs'] = runs
        return '；'.join(out)

    def p25_bench():
        w = shared['w']; B = S / 'bench_in'; B.mkdir()
        bl = HERE.parents[1] / 'benchmark' / 'benchlib_v14.py'; bsha = sha(bl)
        (B / 'sigma.json').write_text(json.dumps(dict(sigma_star=0.2)))
        with gzip.open(B / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
            fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},1.700\n' for y in (2024, 2025, 2026, 2027) for m in range(1, 13)))
        outs = {}

        def bench(end, name, ok=0, extra=(), **kw):
            (B / f'e50_{name}.csv').write_text('\n'.join(x for x in (w / 'etf_0050_tr.csv').read_text().split('\n') if x and (x.startswith('date') or x[:10] <= end)) + '\n')
            (B / f'td_{name}.txt').write_text(''.join(d + '\n' for d in cal if d <= end))
            o = S / f'bench_{name}'
            cmd = [*PY, kw.get('prog', HERE / 'fwd_bench.py'), '--end', end, '--out', o, '--sigma-star-file', B / 'sigma.json', '--benchlib-sha256', kw.get('sha', bsha),
                   '--e50-file', B / f'e50_{name}.csv', '--td-file', B / f'td_{name}.txt', '--rate-file', B / 'rate.csv.gz', '--deny', shared['o'], *extra]
            return o, sh(*cmd, ok=ok)
        o2, r = bench(END, 'full'); outs[END] = o2
        b0, bv = rows(o2 / 'b0050_nav.csv'), rows(o2 / 'bvol_nav.csv'); env = jload(o2 / 'BENCH_ENV.json')
        assert b0[0] == dict(date=BASE, nav='10000000.0', x='0.0') and b0[-1]['date'] == END and len(b0) == len(bv) == len([d for d in cal if BASE <= d <= END])
        assert float(b0[5]['x']) > 0.99 and all(0.0 <= float(r_['x']) <= 1.0 for r_ in bv) and 'hac_mean_t' in env['replaced_functions'] and 'judge' in env['replaced_functions']
        assert set(env['kept_functions']).isdisjoint(env['replaced_functions']) and len(env['replaced_functions']) >= 25 and r.stdout.split()[0] == 'written'
        o1, _ = bench('2027-06-30', 't1'); o3, _ = bench(END, 'again')
        assert sha(o3 / 'b0050_nav.csv') == sha(o2 / 'b0050_nav.csv') and sha(o3 / 'bvol_nav.csv') == sha(o2 / 'bvol_nav.csv')
        r = sh(*PY, HERE / 'fwd_prefix.py', 'bench', '--prev', o1, '--cur', o2, '--log', S / 'PREFIX_LOG.csv', '--detail', S / 'prefix_bench.json', ok=0); assert 'PASS' in r.stdout
        d = S / 'bench_doc'; shutil.copytree(o2, d); (d / 'bvol_nav.csv').write_text((d / 'bvol_nav.csv').read_text().replace('2027-05-20,1', '2027-05-20,2'))
        r = sh(*PY, HERE / 'fwd_prefix.py', 'bench', '--prev', o1, '--cur', d, '--log', S / 'PREFIX_LOG.csv', '--detail', S / 'prefix_bench2.json', ok=1); shutil.rmtree(d)
        _, r = bench(END, 'x1', ok=3, sha='0' * 64)
        _, r = bench(END, 'x2', ok=5, extra=('--start', '2027-01-30'))
        _, r = bench(END, 'x3', ok=2, extra=('--out', o2))
        _, r = bench(END, 'x4', ok=8, extra=('--deny', B)); assert 'file_access_not_allowed' in r.stdout          # 被列為禁讀的目錄（判定序列輸出目錄）下的檔打不開
        src = (HERE / 'fwd_bench.py').read_text(encoding='utf-8'); a1 = '    b0 = benchlib.b_0050(D)\n'; assert src.count(a1) == 1
        n = 0
        for ins in ('    z = benchlib.hac_mean_t(np.zeros(30))\n', '    z = benchlib.metrics(None, None, None)\n', "    z = benchlib.judge(None, '', '', '', '')\n",
                    '    z = benchlib.sharpe_diff_lw([0.0], [0.0])\n', '    z = benchlib.excess_frame(None, None)\n'):
            f = S / 'bench_mut' / 'fwd_bench.py'; f.parent.mkdir(exist_ok=True); f.write_text(src.replace(a1, ins + a1), encoding='utf-8')
            _, r = bench(END, f'm{n}', ok=7, prog=f, extra=('--benchlib', bl)); assert 'refused_judgement_call' in r.stdout; n += 1
        shutil.rmtree(S / 'bench_mut')
        p = sh(*PY, HERE / 'fwd_guard.py', HERE / 'fwd_bench.py', ok=0)
        import fwd_guard
        for ins in ('    z = benchlib.hac_mean_t(np.zeros(30))\n', '    q = benchlib\n', "    setattr(benchlib, 'b_vol', None)\n", '    import scipy.stats\n', '    psr = 1\n'):
            assert fwd_guard.check_source(src.replace(a1, ins + a1)), ins
        return (f'合成 0050 序列上產生 B-0050 與 B-VOL（{len(b0)} 日；基期全現金、次日建倉）；重跑逐位元相同；前綴 PASS、改一格 FAIL；'
                f'benchlib 的 {len(env["replaced_functions"])} 個統計與判定函式被換成拒絕函式，5 種呼叫全部被拒（結束碼 7）；雜湊不符、基期非交易日、禁讀目錄 → 拒絕')

    for fn in (p20_archive_chain, p21_events_and_e50, p22_revenue_ledger_and_snapshots, p23_assemble_archive_and_entry, p24_prefix_three_levels, p25_bench):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
