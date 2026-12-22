#!/usr/bin/env python3
"""GOV07c 確認題　(A)(B) 規則表更新 ruleupd（GOV07C-RULEUPD-1；AMEND 規格 v0.3 第九節、D-250、D-251 M3、D-252）的合成測試。
只用合成資料（synth_gen.py → synth_upstream.py 的合成上游）；不跑引擎（前綴檢查用手寫的合成輸出目錄）；不連網。
  r1 沒有 ruleupd：新版 fwd_inputs 與 ruleupd 實作前的版本（commit ff0ad2c4，6892a570d8e7）對同一封存組出的目錄逐檔相同（ASSEMBLY.json 只差 assembler_sha256）；--final 與每日組裝逐位元相同
  r2 ruleupd A：預覽 → MON 收件 → 封存、RULEUPD_LOG、effective_signal_date 由程式導出；每日組裝不含止日那包之後封存者、--final 含；次日每日組裝含
  r3 封存拒絕：表不是 A／B、刪列、更正列沒有對到出處、與前一版相同、含雙引號、出處機關不是官方、MON 收件 pack 不符；更正列有出處 → 收（B 表）
  r4 組裝拒絕（第一層）：跳號、包內多出兩表以外的檔、收件所引雜湊不符、row_diff 不符、prev_table_sha256 不是前一版；合法的第二版 → 收
  r5 seal：每日組裝封 ok 後，期末組裝（多 ruleupd）追加 ok_amended；同一組裝再封 → 2
  r6 前綴檢查：生效訊號日 ≤ D′ 的 ruleupd 由 RULEUPD_LOG 導出 → PASS_B；第一個不同日早於生效訊號日 → FAIL；不給 --forward → FAIL；RULEUPD_LOG 被改 → 2
  r7 D-253 ③：fwd_archive 與 fwd_judge 的 EVAL_ANCHOR 同值；D-252 ②：評估日後第 8 個交易日台北 24:00 之後 ruleupd 一律拒收（2）；之前可收
  r9 ruleupd-replay（D-253 ①）：不在 RULEUPD_LOG、組裝不含本包、重記 → 2；PASS_B → old.json＋RULEUPD_REPLAY_LOG；前綴 FAIL → 7
  r8 rulecheck（D-252 ①）：每月兩個固定日（當月第 1 個實際交易日、10 日（含）以前最後一個實際交易日）；未到固定日、跳序、重複、範圍缺機關 → 2
用法：python3 -I -B test_ruleupd.py [--scratch <目錄>] [--keep]"""
import sys, csv, json, shutil, hashlib, argparse, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_inputs, fwd_archive, fwd_revenue                 # noqa: E402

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
    ap.add_argument('--scratch', default='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_ruleupd')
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
    AR = HERE / 'fwd_archive.py'
    nxt = lambda d: cal[cal.index(d) + 1]
    st = {}

    def day(F, d, ok=0):
        return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', commit[d], '--now', f'{nxt(d)}T01:30:00Z',
                  '--test-completeness-min', '0.97', ok=ok)

    def receipt(F, name, **kw):
        f = F / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', **kw), ensure_ascii=False)); return f

    def sources(F, name, files, agency='金融監督管理委員會', rows_=None):
        out = []
        for fn in files:
            x = dict(agency=agency, announce_date=days[0], doc_no_or_title='合成公告', archive_file=fn, archive_sha256=sha(F / 'evidence' / fn),
                     retrieved_utc='2027-01-30T01:00:00Z', source_location='合成來源（測試）')
            if rows_ is not None:
                x['rows'] = rows_
            out.append(x)
        p = S / name; p.write_text(json.dumps(out, ensure_ascii=False)); return p

    def ruleupd(F, T, table_bytes, src, ok=0, now=None, rpack=None, tag='x'):
        """預覽 → 寫 MON 收件檔 → 封存。回傳 (預覽 dict 或 None, 結果)。"""
        tf = S / f'table_{T}_{tag}.csv'; tf.write_bytes(table_bytes)
        base = [*PY, AR, 'ruleupd', '--forward', F, '--table', T, '--file', tf, '--sources', src, '--now', now or f'{nxt(days[19])}T05:00:00Z']
        pv = sh(*base, '--preview')
        if pv.returncode != 0:
            assert ok == pv.returncode, pv.stdout
            return None, pv
        pv = json.loads(pv.stdout); rn = f'ruleupd_{pv["pack"]}_{tag}.json'
        receipt(F, rn, kind='ruleupd', date=pv['effective_signal_date'], pack=rpack or pv['pack'], evidence_sha256=pv['evidence_sha256'])
        return pv, sh(*base, '--receipt', rn, ok=ok)

    def assemble(F, end, name, ok=0, final=False, prog=HERE / 'fwd_inputs.py'):
        w = S / f'work_{name}'
        r = sh(*PY, prog, '--pack', F, '--end', end, '--work', w, '--init-repo', UP, *(['--final'] if final else []), ok=ok)
        return w if ok == 0 else r

    def mkout(d, end, diff_from=None):
        """手寫的合成輸出目錄（前綴檢查只比檔案；不跑引擎）：diff_from 起 nav、l1 不同。"""
        d.mkdir(parents=True)
        ds = [x for x in cal if '2027-01-01' <= x <= end]
        (d / 'nav.csv').write_text('date,nav\n' + ''.join(f'{x},{1 + (0.5 if diff_from and x >= diff_from else 0)}\n' for x in ds))
        (d / 'state.csv').write_text('date,n\n' + ''.join(f'{x},0\n' for x in ds))
        (d / 'l1.csv').write_text('date,h\n' + ''.join(f'{x},{"b" if diff_from and x >= diff_from else "a"}\n' for x in ds))
        (d / 'trades.csv').write_text('code,ent_date,exit_date,why\n'); (d / 'fills.csv').write_text('date,code,side\n')
        (d / 'signals.json').write_text(json.dumps(dict(info=[])))
        (d / 'ENV.json').write_text(json.dumps(dict(entry_sha256='e' * 64, panel_last=end, python='3.x')))
        (d / 'OVERRIDES.json').write_text(json.dumps(dict(start='2027-01-04', rev_mode='snapshot')))
        return d

    # ---- 共同前置：基準包、年度檔、封存 days[0..19]
    sh(*PY, AR, 'init', '--forward', FW, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
       '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
       '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z', ok=0)
    TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
    pv = json.loads(sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--preview', ok=0).stdout)
    receipt(FW, 'year_2027.json', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])
    sh(*PY, AR, 'yearcal', '--forward', FW, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', '2027-01-01T02:00:00Z', ok=0)
    for d in days[:20]:
        day(FW, d)
    A0 = (FW / 'inputs' / '_init' / 'deadline_exceptions.csv').read_bytes(); B0 = (FW / 'inputs' / '_init' / 'ins15_list.csv').read_bytes()
    (FW / 'evidence').mkdir(exist_ok=True); (FW / 'evidence' / 'ann_R.pdf').write_bytes(b'%PDF synthetic FSC notice')
    E19 = days[19]
    # 生效訊號日 ≤ days[19] 的新增列：2026-12 營收（訊號日＝2027-01-10（含）以後第一個交易日的下一個交易日）
    i0 = next(i for i, d in enumerate(cal) if d >= '2027-01-10'); EFF_A = cal[i0 + 1]
    A1 = A0 + '2026-12,2027-01-11,2027-01-15,1,全體,合成：延長,合成資料\n'.encode()

    def r1_no_ruleupd_identical():
        old = S / 'fwd_inputs_pre_ruleupd.py'
        b = subprocess.run(['git', '-C', str(HERE), '--no-optional-locks', 'show', 'ff0ad2c4:./fwd_inputs.py'], capture_output=True, check=True,
                           env=dict(fwd_inputs.GIT_ENV)).stdout
        old.write_bytes(b); assert hashlib.sha256(b).hexdigest()[:12] == '6892a570d8e7', '對照版＝ruleupd 實作前（D-248，commit ff0ad2c4）'
        wn, wo, wf = assemble(FW, E19, 'r1_new'), assemble(FW, E19, 'r1_old', prog=old), assemble(FW, E19, 'r1_final', final=True)
        fl = lambda w: sorted(p.relative_to(w).as_posix() for p in w.rglob('*') if p.is_file() and '/objects/' not in p.as_posix() and p.name != 'ASSEMBLY.json'
                              and '_blobs' not in p.as_posix())
        assert fl(wn) == fl(wo) and all((wn / p).read_bytes() == (wo / p).read_bytes() for p in fl(wn)), '新舊版組出的檔相同'
        an, ao = jload(wn / 'ASSEMBLY.json'), jload(wo / 'ASSEMBLY.json')
        assert an['assembler_sha256'] != ao['assembler_sha256'] and {k: v for k, v in an.items() if k != 'assembler_sha256'} == {k: v for k, v in ao.items() if k != 'assembler_sha256'}
        assert 'ruleupd' not in an and (wf / 'ASSEMBLY.json').read_bytes() == (wn / 'ASSEMBLY.json').read_bytes(), '沒有 ruleupd 時 --final 與每日組裝逐位元相同'
        nf = len(fl(wn))
        for w in (wn, wo, wf):
            shutil.rmtree(w)
        return f'止日 {E19}：新版與實作前版（6892a570d8e7）組出 {nf} 檔逐位元相同、git tree {an["git_tree"][:12]} 相同，ASSEMBLY.json 只差 assembler_sha256、無 ruleupd 鍵；--final 逐位元相同'

    def r2_ruleupd_A():
        src = sources(FW, 'srcA.json', ['ann_R.pdf'])
        pv, r = ruleupd(FW, 'A', A1, src, tag='a1')
        name = '_ruleupd_A_1'
        assert pv['pack'] == name and pv['effective_signal_date'] == EFF_A and pv['sealed_before_effect'] is False and pv['added'] == 1, pv
        man = jload(FW / 'inputs' / name / 'MANIFEST.json'); ru = man['ruleupd']
        assert man['kind'] == 'ruleupd' and ru['prev_table_sha256'] == hashlib.sha256(A0).hexdigest() and ru['new_table_sha256'] == hashlib.sha256(A1).hexdigest()
        assert ru['row_diff'] == dict(added=[dict(row=len(A0.decode().split('\n')) - 1, new=A1.decode().split('\n')[-2])], corrected=[])
        assert fwd_inputs.canon_sha({k: v for k, v in ru.items() if k != 'mon_receipt'}) == pv['evidence_sha256'] and '逾時' in r.stdout
        rl = rows(FW / 'RULEUPD_LOG.csv'); assert len(rl) == 1 and rl[0]['pack'] == name and rl[0]['effective_signal_date'] == EFF_A and rl[0]['sealed_before_effect'] == 'false'
        sh(*PY, AR, 'verify', '--forward', FW, ok=0)
        wd, wf = assemble(FW, E19, 'r2_daily'), assemble(FW, E19, 'r2_final', final=True)
        assert (wd / 'rev_deadline' / 'deadline_exceptions.csv').read_bytes() == A0 and 'ruleupd' not in jload(wd / 'ASSEMBLY.json'), '每日組裝不含止日那包之後封存的 ruleupd'
        af = jload(wf / 'ASSEMBLY.json')
        assert (wf / 'rev_deadline' / 'deadline_exceptions.csv').read_bytes() == A1 and af['ruleupd'] == [[name, rl[0]['ruleupd_manifest_sha256'], 'A', 1]]
        assert (wf / 'rev_deadline' / 'ins15_list.csv').read_bytes() == B0
        day(FW, days[20])
        w21 = assemble(FW, days[20], 'r2_next'); assert (w21 / 'rev_deadline' / 'deadline_exceptions.csv').read_bytes() == A1, '次日每日組裝含之'
        st.update(wd=wd, wf=wf, w21=w21, srcA=src)
        return (f'{name}：生效訊號日 {EFF_A}（程式導出）、逾時旗標 false、RULEUPD_LOG 一列、verify 過；止日 {E19} 每日組裝用登記版、--final 用新版且 ASSEMBLY.ruleupd 記包；'
                f'{days[20]} 每日組裝用新版')

    def r3_refusals():
        out = []; src = st['srcA']
        r = sh(*PY, AR, 'ruleupd', '--forward', FW, '--table', 'C', '--file', S / 'table_A_a1.csv', '--sources', src, '--preview', ok=2); assert 'A|B' in r.stdout
        L = A1.decode().split('\n')
        _, r = ruleupd(FW, 'A', ('\n'.join(L[:1] + L[2:])).encode(), src, ok=2, tag='del'); assert '刪列' in r.stdout or '少了列' in r.stdout, r.stdout
        cor = list(L); f = cor[1].split(','); f[2] = '2025-09-16'; cor[1] = ','.join(f); corb = '\n'.join(cor).encode()
        _, r = ruleupd(FW, 'A', corb, src, ok=2, tag='cor'); assert '更正列須對到' in r.stdout, r.stdout
        _, r = ruleupd(FW, 'A', A1, src, ok=2, tag='same'); assert '相同' in r.stdout
        _, r = ruleupd(FW, 'A', A1 + b'2027-01,2027-02-10,2027-02-12,1,"x",y,z\n', src, ok=2, tag='quote'); assert '雙引號' in r.stdout
        bad = sources(FW, 'srcBad.json', ['ann_R.pdf'], agency='合成新聞網')
        _, r = ruleupd(FW, 'A', A1 + b'2027-01,2027-02-10,2027-02-12,1,x,y,z\n', bad, ok=2, tag='agency'); assert '機關' in r.stdout
        _, r = ruleupd(FW, 'A', A1 + b'2027-01,2027-02-10,2027-02-12,1,x,y,z\n', src, ok=2, rpack='_ruleupd_A_9', tag='rp'); assert 'pack' in r.stdout
        out.append('表 C、刪列、更正列沒有出處、與前一版相同、含雙引號、非官方機關、收件 pack 不符 → 2')
        BL = B0.decode().split('\n'); g = BL[2].split(','); g[4] = '2027-06'; BL[2] = ','.join(g); B1 = '\n'.join(BL).encode()
        pv, r = ruleupd(FW, 'B', B1, sources(FW, 'srcB.json', ['ann_R.pdf'], rows_=[2]), tag='b1')
        i1 = next(i for i, d in enumerate(cal) if d >= '2027-05-10')       # end_month 2027-03 → 2027-06：第一個受影響營收月＝2027-04，其訊號日
        assert pv['pack'] == '_ruleupd_B_1' and pv['corrected'] == 1 and pv['effective_signal_date'] == cal[i1 + 1] and pv['sealed_before_effect'] is True, pv
        out.append(f'B 表原位更正 end_month（出處 rows 列出該列）→ 收，生效訊號日 {pv["effective_signal_date"]}（end_month 次月的訊號日）')
        assert len(rows(FW / 'RULEUPD_LOG.csv')) == 2
        return '；'.join(out)

    def r4_forgery():
        out = []
        n1 = '_ruleupd_A_1'; ru1 = jload(FW / 'inputs' / n1 / 'MANIFEST.json')['ruleupd']
        A2 = A1 + '2027-01,2027-02-10,2027-02-12,1,全體,合成二,合成資料\n'.encode()

        def forge(tag, mutate, expect, name='_ruleupd_A_2'):
            F5 = S / 'forward_forge'; shutil.copytree(FW, F5)
            ch = fwd_archive.chain(F5)
            ru = json.loads(json.dumps(ru1)); ru.pop('mon_receipt'); ru.update(pack=name, version=int(name[11:]), prev_table_sha256=hashlib.sha256(A1).hexdigest(),
                                                                                 new_table_sha256=hashlib.sha256(A2).hexdigest(), row_diff=fwd_inputs.table_diff(A1, A2, 'A'))
            files = {'deadline_exceptions.csv': A2}; rk = dict(kind='ruleupd', date=ru['effective_signal_date'], pack=name)
            mutate(ru, files, rk)
            rb = json.dumps(dict(format='GOV07C-RECEIPT-1', evidence_sha256=rk.pop('ev', None) or fwd_inputs.canon_sha(ru), **rk), ensure_ascii=False).encode()
            ru['mon_receipt'] = dict(file='mon_receipt_x.json', sha256=hashlib.sha256(rb).hexdigest())
            fl = [(p, b, 'forged') for p, b in files.items()] + [('mon_receipt_x.json', rb, 'forged')]
            fwd_archive.write_pack(F5, name, 'ruleupd', fl, dict(ruleupd=ru, notes=[]), ch[-1][3], '2027-02-05T00:00:00Z')
            w = S / 'work_forge'
            r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', F5, '--end', days[20], '--work', w, '--init-repo', UP, '--final')
            if expect == 0:
                assert r.returncode == 0 and (w / 'rev_deadline' / 'deadline_exceptions.csv').read_bytes() == A2, r.stdout
            else:
                assert r.returncode == 2 and expect in r.stdout, (tag, r.stdout)
            shutil.rmtree(F5); shutil.rmtree(w, ignore_errors=True); out.append(f'{tag}→{"OK" if expect == 0 else "拒絕"}')
        forge('合法的第二版', lambda ru, f, rk: None, 0)
        forge('跳號（A_3）', lambda ru, f, rk: None, '不連號', name='_ruleupd_A_3')
        forge('多出兩表以外的檔', lambda ru, f, rk: f.update({'daily_2027-01-04.csv': b'x\n'}), '只准整檔取代')
        forge('改到 B 表的檔', lambda ru, f, rk: (f.clear(), f.update({'ins15_list.csv': B0})), '只准整檔取代')
        forge('收件所引雜湊不符', lambda ru, f, rk: rk.update(ev='0' * 64), '所引雜湊不符')
        forge('row_diff 不符', lambda ru, f, rk: ru['row_diff']['added'].clear(), 'row_diff')
        forge('prev_table_sha256 不是前一版', lambda ru, f, rk: ru.update(prev_table_sha256=hashlib.sha256(A0).hexdigest()), 'prev_table_sha256')
        return '；'.join(out)

    def r5_seal():
        import argparse as ap_
        F10 = S / 'forward_seal'; shutil.copytree(FW, F10); o = mkout(S / 'out_seal', E19)
        sh(*PY, AR, 'seal', '--forward', F10, '--date', E19, '--outputs', o, '--assembly', st['wd'] / 'ASSEMBLY.json', '--now', f'{nxt(E19)}T01:00:00Z', ok=0)
        r = sh(*PY, AR, 'seal', '--forward', F10, '--date', E19, '--outputs', o, '--assembly', st['wf'] / 'ASSEMBLY.json', '--now', f'{nxt(E19)}T02:00:00Z', ok=2)
        assert '--final' in r.stdout, r.stdout                 # W4（D-254）：止日不是評估日 → 每日執行不得用期末組裝
        old = fwd_archive.EVAL_ANCHOR; fwd_archive.EVAL_ANCHOR = E19   # 移錨點：E19 即評估日 → 期末組裝可封
        try:
            ns = lambda now: ap_.Namespace(forward=str(F10), date=E19, outputs=str(o), assembly=str(st['wf'] / 'ASSEMBLY.json'), now=now)
            assert 'ok_amended' in fwd_archive.cmd_seal(ns(f'{nxt(E19)}T02:00:00Z'))
            try:
                fwd_archive.cmd_seal(ns(None)); raise AssertionError('同一期末組裝再封應拒')
            except fwd_archive.ArchiveError as e:
                assert e.code == 2 and '嚴格包含' in str(e), e
        finally:
            fwd_archive.EVAL_ANCHOR = old
        sl = rows(F10 / 'SEALED_LOG.csv'); assert [x['status'] for x in sl] == ['ok', 'ok_amended'] and sl[0]['amends'] == '' and sl[1]['amends'].startswith('_ruleupd_A_1@')
        shutil.rmtree(F10)
        return ('每日組裝封 ok（amends 空）；止日不是評估日而用期末組裝（含止日之後的 _ruleupd_A_1）→ 2（W4）；'
                '（移錨點使止日＝評估日）期末組裝追加 ok_amended；同一期末組裝再封 → 2')

    def r6_prefix():
        prev, good, early = mkout(S / 'p_prev', E19), mkout(S / 'p_good', days[20], diff_from=EFF_A), mkout(S / 'p_early', days[20], diff_from=days[2])
        wp, wc = st['wd'], st['w21']

        def prefix(cur, tag, *extra):
            r = sh(*PY, HERE / 'fwd_prefix.py', 'surge', '--prev', prev, '--cur', cur, '--prev-assembly', wp / 'ASSEMBLY.json', '--cur-assembly', wc / 'ASSEMBLY.json',
                   '--cur-inputs', wc, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_{tag}.json', *extra)
            return r.returncode, r.stdout.strip().split()[-1] if r.stdout.strip() else ''
        assert EFF_A <= E19
        assert prefix(good, 'good', '--forward', FW) == (0, 'PASS_B')
        det = jload(S / 'prefix_good.json')['L0']; assert det['ruleupd_packs'] == ['_ruleupd_A_1'] and det['amend_first'] == EFF_A, det
        assert prefix(early, 'early', '--forward', FW) == (1, 'FAIL')
        assert prefix(good, 'nofw') == (1, 'FAIL')
        F6 = S / 'forward_log'; shutil.copytree(FW, F6)
        t = (F6 / 'RULEUPD_LOG.csv').read_text(); (F6 / 'RULEUPD_LOG.csv').write_text(t.replace(f',{EFF_A},', f',{days[1]},'))
        assert prefix(good, 'tam', '--forward', F6)[0] == 2
        shutil.rmtree(F6)
        return f'生效訊號日 {EFF_A} ≤ D′ {E19}：RULEUPD_LOG 導出 → PASS_B；第一個不同日早於生效日 → FAIL；不給 --forward → FAIL；RULEUPD_LOG 被改 → 2'

    def r7_cutoff():
        import argparse as ap_
        Bc = (FW / 'inputs' / '_ruleupd_B_1' / 'ins15_list.csv').read_bytes(); lr = Bc.decode().split('\n')[-2].split(','); lr[0] = '9999'
        tf = S / 'table_cut.csv'; tf.write_bytes(Bc + (','.join(lr) + '\n').encode())   # 用 B 表（A 表另受 R1～R3 快照核對；本例只測截止）
        import re as re_                                       # D-253 ③：fwd_archive 與 fwd_judge 的 EVAL_ANCHOR 同值（判定評估日與 ruleupd 截止同一來源）
        ja = re_.findall(r"^EVAL_ANCHOR = '(\d{4}-\d{2}-\d{2})'", (HERE / 'fwd_judge.py').read_text(encoding='utf-8'), re_.M)
        assert ja == [fwd_archive.EVAL_ANCHOR], (ja, fwd_archive.EVAL_ANCHOR)
        jb = re_.findall(r"^BASE_ANCHOR = '(\d{4}-\d{2}-\d{2})'", (HERE / 'fwd_judge.py').read_text(encoding='utf-8'), re_.M)
        assert jb == [fwd_archive.BASE_ANCHOR] and fwd_archive.RULECHECK_FIRST_MONTH == '2027-02', (jb, fwd_archive.BASE_ANCHOR)
        old = fwd_archive.EVAL_ANCHOR; fwd_archive.EVAL_ANCHOR = '2027-02-26'
        try:
            ch = fwd_archive.chain(FW); E, cut = fwd_archive.ruleupd_cutoff(ch)
            act = [d for d in cal if d > E]; assert E == max(d for d in cal if d <= '2027-02-26') and cut == act[7], (E, cut)
            ns = lambda now: ap_.Namespace(forward=str(FW), table='B', file=str(tf), sources=str(st['srcA']), preview=True, receipt=None, now=now)
            pv = json.loads(fwd_archive.cmd_ruleupd(ns(f'{cut}T15:59:00Z'))); assert pv['pack'] == '_ruleupd_B_2'     # 台北 cut 23:59 → 仍收
            try:
                fwd_archive.cmd_ruleupd(ns(f'{cut}T16:00:00Z')); raise AssertionError('期限後應拒收')
            except fwd_archive.ArchiveError as e:
                assert e.code == 2 and '拒收 ruleupd' in str(e), e
            tA = S / 'table_cut_A.csv'                         # T1（D-257）：A 表期限後亦 2（期限拒收先於快照核對；合成鏈無快照，期限前會被 R3 擋成 7，不作對照）
            tA.write_bytes((FW / 'inputs' / '_ruleupd_A_1' / 'deadline_exceptions.csv').read_bytes() + '2027-06,2027-07-10,2027-07-14,1,全體,合成：未來月份,合成資料\n'.encode())
            nsA = ap_.Namespace(forward=str(FW), table='A', file=str(tA), sources=str(st['srcA']), preview=True, receipt=None, now=f'{cut}T16:00:00Z')
            try:
                fwd_archive.cmd_ruleupd(nsA); raise AssertionError('A 表期限後應拒收')
            except fwd_archive.ArchiveError as e:
                assert e.code == 2 and '拒收 ruleupd' in str(e), e
        finally:
            fwd_archive.EVAL_ANCHOR = old
        return f'EVAL_ANCHOR 兩支同值（{old}）、BASE_ANCHOR 同值（RULECHECK 起始月 2027-02）；（移錨點）評估日 {E}、第 8 個交易日 {cut}：台北 {cut} 23:59 → 收（預覽）；台北 {nxt(cut)} 00:00 → 2；A 表（_ruleupd_A_1 加 2027-06 列）台北 {nxt(cut)} 00:00 → 2（期限拒收先於快照核對）'

    def r8_rulecheck():
        F8 = S / 'forward_rc'; shutil.copytree(FW, F8)
        feb = [d for d in cal if d[:7] == '2027-02']; mar = [d for d in cal if d[:7] == '2027-03']
        s1, s2 = feb[0], [d for d in feb if d <= '2027-02-10'][-1]
        cal8 = fwd_archive.table_calendar(F8, fwd_archive.chain(F8))
        assert fwd_archive.rulecheck_fixed_day(cal8, '2027-02', '1') == s1 and fwd_archive.rulecheck_fixed_day(cal8, '2027-02', '2') == s2
        assert fwd_archive.rulecheck_fixed_day(cal8, '2027-03', '1') == mar[0] and fwd_archive.rulecheck_fixed_day(cal8, '2027-03', '2') == [d for d in mar if d <= '2027-03-10'][-1]
        scope = S / 'scope.json'; scope.write_text(json.dumps([dict(agency=x, location='合成位置') for x in ('金融監督管理委員會', '臺灣證券交易所', '證券櫃檯買賣中心', '公開資訊觀測站')], ensure_ascii=False))
        none = S / 'none.json'; none.write_text('[]')
        found = S / 'found.json'; found.write_text(json.dumps([dict(agency='金融監督管理委員會', announce_date=days[0], doc_no_or_title='合成公告', table='A',
                                                                    archive_file='ann_R.pdf', archive_sha256=sha(F8 / 'evidence' / 'ann_R.pdf'))], ensure_ascii=False))
        short = S / 'short.json'; short.write_text(json.dumps([dict(agency='臺灣證券交易所', location='x')], ensure_ascii=False))
        rc = lambda M, slot, now, f=none, sc=scope, ok=0: sh(*PY, AR, 'rulecheck', '--forward', F8, '--month', M, '--slot', slot, '--scope', sc, '--found', f,
                                                                '--checker', '資料組（測試）', '--now', now, ok=ok)
        prev = cal[cal.index(s1) - 1]
        r = rc('2027-03', '1', f'{mar[0]}T01:00:00Z', ok=2); assert '前推起始月' in r.stdout   # W3：第一列月份＝前推起始月 2027-02
        rc('2027-02', '1', f'{prev}T08:00:00Z', ok=2)                                  # 未到固定日
        rc('2027-02', '1', f'{s1}T01:00:00Z', sc=short, ok=2)                          # 範圍缺機關
        rc('2027-02', '1', f'{s1}T01:00:00Z')
        rc('2027-02', '1', f'{s1}T02:00:00Z', ok=2)                                    # 重複
        rc('2027-03', '1', f'{mar[0]}T01:00:00Z', ok=2)                               # 跳過 slot 2
        rc('2027-02', '2', f'{s2}T01:00:00Z', f=found)
        r = rc('2027-03', '1', f'{nxt(mar[0])}T01:00:00Z'); assert '逾時' in r.stdout       # 逾時補寫：照收、late＝1
        lg = rows(F8 / 'RULECHECK_LOG.csv')
        assert [(x['check_month'], x['slot'], x['fixed_day'], x['result'], x['late']) for x in lg] == [
            ('2027-02', '1', s1, 'none', '0'), ('2027-02', '2', s2, 'found', '0'), ('2027-03', '1', mar[0], 'none', '1')]
        shutil.rmtree(F8)
        return f'2027-02 固定日 slot 1＝{s1}、slot 2＝{s2}（10 日（含）以前最後一個交易日；合成日曆 2 月 2～10 日休市）、2027-03 兩固定日亦相符；第一列不是前推起始月、未到固定日、範圍缺機關、重複、跳序 → 2；沒有變動也寫（none）、查到記 found；固定日後補寫照收並自動記 late＝1（W3）'

    def r9_replay():
        """D-253 ①：ruleupd-replay（比照 amend-replay）。"""
        P = '_ruleupd_A_1'; base = FW / 'outputs_ruleupd' / P; base.mkdir(parents=True)
        new = base / 'new'; shutil.copytree(S / 'p_good', new); w21 = st['w21']
        env = jload(new / 'ENV.json'); env['assembly_sha256'] = sha(w21 / 'ASSEMBLY.json'); (new / 'ENV.json').write_text(json.dumps(env))
        rp = lambda pack, nw, asm, det, ok: sh(*PY, AR, 'ruleupd-replay', '--forward', FW, '--pack', pack, '--old', S / 'p_prev', '--new', nw, '--new-assembly', asm,
                                               '--prefix-detail', det, ok=ok)
        rp('_ruleupd_A_7', new, w21 / 'ASSEMBLY.json', S / 'prefix_good.json', 2)                          # 不在 RULEUPD_LOG
        rp(P, new, st['wd'] / 'ASSEMBLY.json', S / 'prefix_good.json', 2)                                   # 組裝不含本包
        r = rp(P, new, w21 / 'ASSEMBLY.json', S / 'prefix_good.json', 0); assert 'PASS_B' in r.stdout
        oj = jload(base / 'old.json'); assert oj['format'] == 'GOV07C-RULEUPD-OLD-1' and oj['files']['nav.csv'] == sha(S / 'p_prev' / 'nav.csv')
        rp(P, new, w21 / 'ASSEMBLY.json', S / 'prefix_good.json', 2)                                        # 不得重記
        P2 = '_ruleupd_B_1'; wfin = assemble(FW, days[20], 'r9_final', final=True)
        assert [x[0] for x in jload(wfin / 'ASSEMBLY.json')['ruleupd']] == ['_ruleupd_A_1', P2]
        b2 = FW / 'outputs_ruleupd' / P2; b2.mkdir(parents=True); new2 = b2 / 'new'; shutil.copytree(S / 'p_early', new2)
        env = jload(new2 / 'ENV.json'); env['assembly_sha256'] = sha(wfin / 'ASSEMBLY.json'); (new2 / 'ENV.json').write_text(json.dumps(env))
        r = rp(P2, new2, wfin / 'ASSEMBLY.json', S / 'prefix_early.json', 7); assert '停下' in r.stdout
        lg = rows(FW / 'RULEUPD_REPLAY_LOG.csv')
        assert [(x['pack'], x['prefix_status']) for x in lg] == [(P, 'PASS_B'), (P2, 'FAIL')] and lg[0]['effective_signal_date'] == EFF_A and lg[0]['replay_new_nav_sha256'] == sha(new / 'nav.csv')
        assert lg[1]['prefix_first_diff_date'] == days[2]
        return f'ruleupd-replay：不在 RULEUPD_LOG、組裝不含本包 → 2；PASS_B → old.json＋RULEUPD_REPLAY_LOG；重記 → 2；前綴 FAIL（第一個不同日 {days[2]}）→ 記一列並 7'

    def r10_now_formal():
        """W2（D-254）：正式（非合成）封存目錄一律拒收 --now。"""
        F11 = S / 'forward_formal'
        ia = ['init', '--forward', F11, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
              '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
              '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv']
        r = sh(*PY, AR, *ia, '--now', '2027-01-01T01:30:00Z', ok=2); assert '--synthetic' in r.stdout
        assert not (F11 / 'inputs' / '_init').exists()
        sh(*PY, AR, *ia, ok=0)                                                        # 非合成基準包（實際時間）
        assert jload(F11 / 'inputs' / '_init' / 'MANIFEST.json')['synthetic'] is False
        fake = '2027-01-01T02:00:00Z'
        r = sh(*PY, AR, 'yearcal', '--forward', F11, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', fake, ok=2)
        assert '只准合成資料' in r.stdout and not (F11 / 'inputs' / '_year_2027').exists()
        r = sh(*PY, AR, 'rulecheck', '--forward', F11, '--month', '2027-02', '--slot', '1', '--scope', S / 'none.json', '--found', S / 'none.json',
               '--checker', 'x', '--now', fake, ok=2)
        ol = rows(F11 / 'OPS_LOG.csv'); assert [x['exit_code'] for x in ol] == ['2', '0', '2', '2'] and all(x['utc'] != fake and x['utc'] > '2026-12' for x in ol), ol
        shutil.rmtree(F11)
        return 'init 帶 --now 不帶 --synthetic → 2；非合成封存目錄的 yearcal、rulecheck 帶 --now → 2（不寫包、OPS_LOG 時間用實際時間）；合成目錄照收（其餘各例）'

    def r11_snapshot_signal():
        """R1（D-254 ①②④）：A 表更新改到已取快照月份的訊號日 → 7；未取快照月份的更新照收，revsnap 須用新訊號日。"""
        F12 = S / 'forward_snap'; shutil.copytree(FW, F12); out = []
        ch = fwd_archive.chain(F12); tc = fwd_archive.table_calendar(F12, ch)
        ext1 = fwd_archive.a_table_ext(A1)
        sJ = fwd_archive.engine_signal_day(tc, '2027-01', ext1)
        assert sJ == fwd_revenue.signal_day(cal, '2027-01', ext1), '排程函式與封存工具同值'
        done = {x[0] for x in ch if x[1] == 'day'}
        for d in [x for x in cal if '2027-01-01' < x < sJ and x not in done]:
            day(F12, d)
        sh(*PY, AR, 'revsnap', '--forward', F12, '--upstream', UP, '--month', '2027-01', '--signal-day', nxt(sJ), '--commit', commit[sJ],
           '--now', f'{sJ}T14:10:00Z', ok=2)                                                    # ②：不是引擎規則算出的訊號日
        sh(*PY, AR, 'revsnap', '--forward', F12, '--upstream', UP, '--month', '2027-01', '--signal-day', sJ, '--commit', commit[sJ], '--now', f'{sJ}T14:10:00Z', ok=0)
        late = [x for x in cal if x > sJ][2]
        A2c = A1 + f'2027-01,2027-02-10,{late},1,全體,合成：延長,合成資料\n'.encode()             # 把 2027-01 期限延後到快照日之後
        src = st['srcA']; n_log = len(rows(F12 / 'RULEUPD_LOG.csv'))
        tf = S / 'table_A_conf.csv'; tf.write_bytes(A2c)
        base = [*PY, AR, 'ruleupd', '--forward', F12, '--table', 'A', '--file', tf, '--sources', src, '--now', f'{nxt(sJ)}T05:00:00Z']
        r = sh(*base, '--preview', ok=7); assert '待封存' in r.stdout and sJ in r.stdout, r.stdout
        out.append(f'2027-01 快照在待封存區（訊號日 {sJ}）時 A 表把期限延到 {late} → 預覽即 7')
        day(F12, sJ); assert (F12 / 'inputs' / sJ / 'rev_snap_2027-01.csv').is_file()
        r = sh(*base, '--preview', ok=7); assert '已封存' in r.stdout
        r = sh(*base, '--receipt', 'none.json', ok=7)
        assert len(rows(F12 / 'RULEUPD_LOG.csv')) == n_log and not (F12 / 'inputs' / '_ruleupd_A_2').exists()
        out.append('隨訊號日每日包封存後再試 → 7、不封存、RULEUPD_LOG 不加列')
        sF_old = fwd_archive.engine_signal_day(tc, '2027-02', ext1)
        late2 = [x for x in cal if x > sF_old][1]
        A2 = A1 + f'2027-02,2027-03-10,{late2},1,全體,合成：延長,合成資料\n'.encode()            # 2027-02 尚未取快照
        pv, r = ruleupd(F12, 'A', A2, src, now=f'{nxt(sJ)}T05:00:00Z', tag='feb')
        assert pv['pack'] == '_ruleupd_A_2' and r.returncode == 0
        sF_new = fwd_archive.engine_signal_day(fwd_archive.table_calendar(F12, fwd_archive.chain(F12)), '2027-02', fwd_archive.a_table_ext(A2))
        assert sF_new > sF_old and sF_new == fwd_revenue.signal_day(cal, '2027-02', fwd_archive.a_table_ext(A2)), (sF_old, sF_new)
        for d in [x for x in cal if sJ < x < sF_new]:
            day(F12, d)
        assert sF_old < sF_new and sF_old in {x[0] for x in fwd_archive.chain(F12)}
        r = sh(*PY, AR, 'revsnap', '--forward', F12, '--upstream', UP, '--month', '2027-02', '--signal-day', sF_old, '--commit', commit[sF_old],
               '--now', f'{sF_new}T14:10:00Z', ok=2); assert sF_new in r.stdout
        sh(*PY, AR, 'revsnap', '--forward', F12, '--upstream', UP, '--month', '2027-02', '--signal-day', sF_new, '--commit', commit[sF_new], '--now', f'{sF_new}T14:10:00Z', ok=0)
        day(F12, sF_new); assert (F12 / 'inputs' / sF_new / 'rev_snap_2027-02.csv').is_file()
        out.append(f'2027-02（未取快照）期限延後 → 照收 _ruleupd_A_2；revsnap 用舊訊號日 {sF_old} → 2，用新訊號日 {sF_new} → 收並隨該日封存')
        shutil.rmtree(F12)
        return '；'.join(out)

    def r12_withdraw_delay():
        """R2（D-255）：現行 A 表延後 → 該月依新排程未取快照 → 官方撤回延後使訊號日回到已過日期 → 停 7。"""
        F13 = S / 'forward_withdraw'; shutil.copytree(FW, F13)
        ch = fwd_archive.chain(F13); tc = fwd_archive.table_calendar(F13, ch); LD0 = fwd_archive.last_day(ch)
        sJ = fwd_archive.engine_signal_day(tc, '2027-01', fwd_archive.a_table_ext(A1))       # 法定訊號日
        dl = [x for x in cal if x > sJ][2]
        Ad = A1 + f'2027-01,2027-02-10,{dl},1,全體,合成：延長,合成資料\n'.encode()
        sD = fwd_archive.engine_signal_day(tc, '2027-01', fwd_archive.a_table_ext(Ad))
        assert LD0 < sJ < sD, (LD0, sJ, sD)
        pv, r = ruleupd(F13, 'A', Ad, st['srcA'], now=f'{nxt(LD0)}T05:00:00Z', tag='delay')   # 延後：當時尚未到任何相關日 → 收
        assert r.returncode == 0 and pv['pack'] == '_ruleupd_A_2'
        for d in [x for x in cal if LD0 < x <= sJ]:                                       # 依新排程，法定訊號日 sJ 不取快照
            day(F13, d)
        L = Ad.decode().split('\n'); g = L[-2].split(','); g[3] = '0'; L[-2] = ','.join(g); Aw = '\n'.join(L).encode()   # 撤回延後：apply 1 → 0
        nrow = len(L) - 2
        assert fwd_archive.engine_signal_day(tc, '2027-01', fwd_archive.a_table_ext(Aw)) == sJ
        srcW = sources(F13, 'srcW.json', ['ann_R.pdf'], rows_=[nrow]); n_log = len(rows(F13 / 'RULEUPD_LOG.csv'))
        tf = S / 'table_A_wd.csv'; tf.write_bytes(Aw)
        base = [*PY, AR, 'ruleupd', '--forward', F13, '--table', 'A', '--file', tf, '--sources', srcW, '--now', f'{nxt(sJ)}T05:00:00Z']
        r = sh(*base, '--preview', ok=7); assert '沒有快照' in r.stdout and sJ in r.stdout, r.stdout
        r = sh(*base, '--receipt', 'none.json', ok=7)
        assert len(rows(F13 / 'RULEUPD_LOG.csv')) == n_log and not (F13 / 'inputs' / '_ruleupd_A_3').exists()
        shutil.rmtree(F13)
        return (f'2027-01 期限延到 {dl}（訊號日 {sD}）→ 收 _ruleupd_A_2；封存到法定訊號日 {sJ} 未取快照；撤回延後（apply→0）使訊號日回到 {sJ}'
                f'（≤ 最新已封存每日包）→ 預覽與封存都 7、不寫包、RULEUPD_LOG 不加列')

    def r13_snapshot_window():
        """R3（D-256；併 MON 探針 r13）：新訊號日當晚取快照時點已過、該日包未封存 → 7；新訊號日當天台北 22:00 前 → 照收。"""
        out = []
        for tag, hh, ok in (('after', None, 7), ('before', 'T13:00:00Z', 0)):
            F14 = S / f'forward_win_{tag}'; shutil.copytree(FW, F14)
            ch = fwd_archive.chain(F14); tc = fwd_archive.table_calendar(F14, ch); LD0 = fwd_archive.last_day(ch)
            sJ = fwd_archive.engine_signal_day(tc, '2027-01', fwd_archive.a_table_ext(A1))
            dl = [x for x in cal if x > sJ][2]
            Ad = A1 + f'2027-01,2027-02-10,{dl},1,全體,合成：延長,合成資料\n'.encode()
            pv, r = ruleupd(F14, 'A', Ad, st['srcA'], now=f'{nxt(LD0)}T05:00:00Z', tag=f'dl_{tag}'); assert r.returncode == 0
            for d in [x for x in cal if LD0 < x < sJ]:                                    # 封存到 sJ 前一天；sJ 依新排程不取快照
                day(F14, d)
            assert fwd_archive.last_day(fwd_archive.chain(F14)) < sJ
            L = Ad.decode().split('\n'); g = L[-2].split(','); g[3] = '0'; L[-2] = ','.join(g); Aw = '\n'.join(L).encode()
            src = sources(F14, f'srcWin_{tag}.json', ['ann_R.pdf'], rows_=[len(L) - 2])
            now = f'{nxt(sJ)}T00:30:00Z' if hh is None else f'{sJ}{hh}'               # 台北 sJ 次日 08:30／sJ 當天 21:00
            n_log = len(rows(F14 / 'RULEUPD_LOG.csv'))
            pv, r = ruleupd(F14, 'A', Aw, src, ok=ok, now=now, tag=f'wd_{tag}')
            if ok == 7:
                assert pv is None and '取快照時點已過' in r.stdout and sJ in r.stdout, r.stdout
                tf = S / f'table_A_wd_{tag}.csv'
                r = sh(*PY, AR, 'ruleupd', '--forward', F14, '--table', 'A', '--file', tf, '--sources', src, '--now', now, '--receipt', 'none.json', ok=7)
                assert len(rows(F14 / 'RULEUPD_LOG.csv')) == n_log and not (F14 / 'inputs' / '_ruleupd_A_3').exists()
                out.append(f'sJ {sJ} 包未封存（最新封存 {fwd_archive.last_day(fwd_archive.chain(F14))}）、台北 {nxt(sJ)} 08:30 撤回延後 → 預覽與封存都 7、不寫包')
            else:
                assert pv['pack'] == '_ruleupd_A_3' and len(rows(F14 / 'RULEUPD_LOG.csv')) == n_log + 1
                out.append(f'台北 {sJ} 21:00（未過 22:00）撤回延後 → 照收 _ruleupd_A_3（排程重產後當晚仍可取快照）')
            shutil.rmtree(F14)
        return '；'.join(out)

    for fn in (r1_no_ruleupd_identical, r2_ruleupd_A, r3_refusals, r4_forgery, r5_seal, r6_prefix, r7_cutoff, r8_rulecheck, r9_replay, r10_now_formal, r11_snapshot_signal, r12_withdraw_delay, r13_snapshot_window):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
