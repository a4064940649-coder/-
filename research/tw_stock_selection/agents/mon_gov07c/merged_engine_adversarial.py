#!/usr/bin/env python3
"""MON 核對合併改版（D-225；commit 74e83c21）對抗檢查（二）：只在合成資料上執行封存工具、組裝工具、進入點與對照序列程式。
不讀任何真實輸入檔（對照序列程式的 benchlib 程式檔本身除外）、不對真實資料執行引擎、不算績效。
前置：先以 test_phase2.py --scratch <S>/tp2 --keep 跑完資料組的第二階段測試，留下合成上游（up/）、完整封存（forward/）、組裝（work_full/）與輸出（out_full/）。
情境：
  E1  日 K 倉庫加 refs/replace（物件名稱不變、fsck 通過）→ 進入點察覺與否（N1 的延伸）
  E2  營收快照 meta 竄改（讀法、截止時點、訊號日、快照雜湊；ASSEMBLY.json 一併改成相符）→ 應拒絕（N2）
  E3  空快照（A6）：某月快照改成空月 → 應照常跑完、該月不產生訊號；meta 與快照內容矛盾 → 應拒絕
  E4  基期導出（D-218 ②(f)）：止日在基期日以前、另給起始日
  E5  封存鏈（A1、A2）：缺日、暫收、不跳號、首見版不丟、補齊後依序封存、休市補記的濫用、中斷修復、鏈外的包
  E6  0050 含息當日列（A5）：以本部自己的算式由每日包內容逐日重算，與封存的當日列逐位元比（含休市日事件順延）
  E7  對照序列程式（A4）：位元組碼投毒、同名模組遮蔽、預設資料檔雜湊、保留函式以外的呼叫
用法：python3 -I -B merged_engine_adversarial.py <S>      （<S>/tp2 須已存在）"""
import sys, os, io, csv, json, gzip, shutil, hashlib, subprocess, traceback, importlib.util, py_compile
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent; GC = AG / 'gov07_confirm'
sys.path.insert(0, str(GC))
import fwd_archive, fwd_events, fwd_inputs, fwd_bench            # noqa: E402  （都不 import 引擎）
S = Path(sys.argv[1]); T = S / 'tp2'; X = S / ('adv' if len(sys.argv) <= 2 else 'adv_part')
if X.exists():
    shutil.rmtree(X)
X.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']
AR, FI, FE, FB, FP = GC / 'fwd_archive.py', GC / 'fwd_inputs.py', GC / 'forward_entry.py', GC / 'fwd_bench.py', GC / 'fwd_prefix.py'
UP, SRC, FW = T / 'up' / 'upstream', T / 'up' / 'init_src', T / 'forward'
END = '2027-08-31'
RES = {}


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def jload(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def short(r):
    return dict(rc=r.returncode, out=r.stdout.strip()[-200:], err=r.stderr.strip()[-160:] if r.returncode not in (0, 2, 3, 4, 6, 7, 10) else '')


def entry(tag, work, end, *extra):
    o, c = X / f'out_{tag}', X / f'cache_{tag}'
    r = sh(*PY, FE, '--end', end, '--inputs', work, '--out', o, '--cache', c, *extra)
    return o, dict(rc=r.returncode, out=r.stdout.strip()[:200], out_exists=o.exists())


def gitx(repo, *a, inp=None):
    env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1', GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@invalid', GIT_COMMITTER_NAME='x',
               GIT_COMMITTER_EMAIL='x@invalid', GIT_AUTHOR_DATE='2027-01-01T00:00:00Z', GIT_COMMITTER_DATE='2027-01-01T00:00:00Z')
    r = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(repo), *a], capture_output=True, input=inp, env=env)
    assert r.returncode == 0, (a, r.stderr[-300:])
    return r.stdout


def scen(fn):
    try:
        RES[fn.__name__] = fn()
    except Exception as e:                                   # noqa: BLE001
        RES[fn.__name__] = dict(SCRIPT_ERROR=f'{type(e).__name__}: {e}', tb=traceback.format_exc()[-900:])
    print(fn.__name__, json.dumps(RES[fn.__name__], ensure_ascii=False)[:1500], flush=True)


commit = {r['date']: r['commit'] for r in rows(T / 'up' / 'commits.csv')}
cal = [x for x in (T / 'up' / 'calendar_full.csv').read_text().split('\n')[1:] if x]
days = [d for d in cal if '2026-12-31' < d <= END]
nxt = lambda d: cal[cal.index(d) + 1]
W0, O0 = T / 'work_full', T / 'out_full'
asm0 = jload(W0 / 'ASSEMBLY.json')


def copy_work(tag):
    w = X / f'work_{tag}'
    shutil.copytree(W0, w, symlinks=True)
    return w


def fix_assembly(w, mut=None):
    a = jload(w / 'ASSEMBLY.json')
    for rel in list(a['files']):
        a['files'][rel] = sha(w / rel)
    if mut:
        mut(a)
    (w / 'ASSEMBLY.json').write_text(json.dumps(a, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- E1
def E1_replace_ref():
    out = {}
    w = copy_work('e1'); repo = w / 'daily_repo'
    day = '2027-03-15'
    line = [x for x in gitx(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n') if day in x][0]
    bsha = line.split()[2]
    body = gitx(repo, 'cat-file', 'blob', bsha).decode()
    L = body.split('\n'); k = next(i for i, r in enumerate(L) if r.split(',')[2:3] == ['0050'])
    f = L[k].split(','); f[8] = repr(round(float(f[8]) * 1.05, 2)); L[k] = ','.join(f)
    nsha = gitx(repo, 'hash-object', '-w', '--stdin', inp='\n'.join(L).encode()).decode().strip()
    gitx(repo, 'update-ref', f'refs/replace/{bsha}', nsha)
    out['ls_tree_unchanged'] = hashlib.sha256(gitx(repo, 'ls-tree', 'HEAD', 'data/universe/daily/')).hexdigest() == asm0['daily_ls_sha256']
    out['fsck_rc'] = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(repo), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress'], capture_output=True).returncode
    o, r = entry('e1', w, END); out['entry'] = r
    if o.exists():
        b = {x['date']: x for x in rows(O0 / 'l1.csv')}; c = {x['date']: x for x in rows(o / 'l1.csv')}
        diff = sorted(d for d in b if b[d] != c.get(d))
        out['l1_rows_differ_from_baseline'] = len(diff); out['l1_first_diff'] = diff[:1]
        out['l1_cols_differ_on_first'] = [k_ for k_ in b[diff[0]] if b[diff[0]][k_] != c[diff[0]][k_]] if diff else []
        out['nav_same_as_baseline'] = sha(o / 'nav.csv') == sha(O0 / 'nav.csv')
        out['DETECTED'] = False
    else:
        out['DETECTED'] = True
    # 對照：直接改鬆散物件內容（名稱不變）→ fsck 應抓到
    w2 = copy_work('e1b'); repo = w2 / 'daily_repo'
    obj = repo / 'objects' / bsha[:2] / bsha[2:]
    out['loose_object_exists'] = obj.is_file()
    if obj.is_file():
        import zlib
        nb = '\n'.join(L).encode(); os.chmod(obj, 0o644); obj.write_bytes(zlib.compress(b'blob %d\0' % len(nb) + nb))
        _, r = entry('e1b', w2, END); out['loose_object_tamper_entry'] = r
    return out


# ---------------------------------------------------------------- E2
def E2_meta_tamper():
    out = {}
    snaps = asm0['rev_snapshots']; m = snaps[2]['month']; d = snaps[2]['pack_day']
    muts = dict(read_B=lambda t: t.update(read='B'), cutoff_later=lambda t: t.update(cutoff_utc=f'{d}T16:00:00Z'),
                deadline_later=lambda t: t.update(receipt_deadline_utc=f'{nxt(d)}T14:30:00Z'), signal_day_other=lambda t: t.update(signal_day=nxt(d)),
                format_other=lambda t: t.update(format='GOV07C-REVSNAP-0'), month_other=lambda t: t.update(month='2027-01'),
                drop_read_key=lambda t: t.pop('read'))
    for name, mu in muts.items():
        w = copy_work('e2_' + name); mf = w / 'rev_snap' / f'rev_snap_{m}.meta.json'
        t = jload(mf); mu(t); mf.write_text(json.dumps(t, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8'); fix_assembly(w)
        o, r = entry('e2_' + name, w, END); out[name] = r
        shutil.rmtree(w, ignore_errors=True); shutil.rmtree(X / f'cache_e2_{name}', ignore_errors=True)
    # 快照內容改一格（某家公司當月營收 ×10），meta 的雜湊不改、ASSEMBLY 改成相符
    w = copy_work('e2_csv'); f = w / 'rev_snap' / f'rev_snap_{m}.csv'
    L = f.read_text().split('\n'); k = max(i for i, x in enumerate(L) if x.startswith(m + '-01,')); p = L[k].split(','); p[-1] = str(int(float(p[-1])) * 10); L[k] = ','.join(p)
    f.write_text('\n'.join(L)); fix_assembly(w)
    _, out['snapshot_changed_meta_sha_stale'] = entry('e2_csv', w, END)
    # meta 的雜湊也改成相符（等於整份重做）：進入點無從察覺——防線在封存鏈（這一層由 fwd_inputs／verify 擋）
    t = jload(w / 'rev_snap' / f'rev_snap_{m}.meta.json'); t['snapshot_sha256'] = sha(f)
    (w / 'rev_snap' / f'rev_snap_{m}.meta.json').write_text(json.dumps(t, ensure_ascii=False, indent=1, sort_keys=True) + '\n'); fix_assembly(w)
    shutil.rmtree(X / 'cache_e2_csv', ignore_errors=True)
    o, r = entry('e2_csv2', w, END); out['snapshot_and_meta_and_assembly_all_rewritten'] = dict(r, note='組裝目錄本身沒有外部簽章；防線＝封存鏈與 SEALED_LOG 的 assembly_sha256')
    # 同一種竄改放在封存鏈內（每日包）→ 組裝工具應拒絕
    F2 = X / 'fw_e2'; shutil.copytree(FW, F2)
    mf = F2 / 'inputs' / d / f'rev_snap_{m}.meta.json'; t = jload(mf); t['read'] = 'B'; mf.write_text(json.dumps(t))
    r = sh(*PY, FI, '--pack', F2, '--end', END, '--work', X / 'work_e2_chain', '--init-repo', UP); out['chain_pack_meta_tamper_assemble'] = short(r)
    shutil.rmtree(F2)
    return out


# ---------------------------------------------------------------- E3
def E3_empty_month():
    out = {}
    snaps = asm0['rev_snapshots']
    idx = 4; m = snaps[idx]['month']; d = snaps[idx]['pack_day']; out['month'] = m; out['signal_day'] = d

    def make(tag, drop_rows, mark_empty):
        w = copy_work(tag); f = w / 'rev_snap' / f'rev_snap_{m}.csv'; mf = w / 'rev_snap' / f'rev_snap_{m}.meta.json'
        if drop_rows:
            f.write_text(''.join(x + '\n' for x in f.read_text().split('\n') if x and not x.startswith(m + '-01,')))
        t = jload(mf); t['snapshot_sha256'] = sha(f)
        if mark_empty:
            t['empty_month'] = True; t['n_current_month'] = 0; t['batch_status'] = 'short'
        mf.write_text(json.dumps(t, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')

        def mu(a):
            for x in a['rev_snapshots']:
                if x['month'] == m:
                    x['empty_month'] = bool(mark_empty)
        fix_assembly(w, mu)
        return w
    w = make('e3', True, True); o, r = entry('e3', w, END); out['empty_snapshot_entry'] = r
    if o.exists():
        s0 = jload(O0 / 'signals.json'); s1 = jload(o / 'signals.json')
        mon0 = [x['month'] for x in s0['info']]; mon1 = [x['month'] for x in s1['info']]
        out['signal_months_baseline'] = mon0; out['signal_months_empty_case'] = mon1
        out['month_absent_from_signals'] = m not in mon1 and m in mon0
        out['other_months_keep_lists_same'] = all(a == b for a, b in zip([x for x in s0['info'] if x['month'] != m], [x for x in s1['info'] if x['month'] != m]))
        b = {x['date']: x for x in rows(O0 / 'l1.csv')}; c = {x['date']: x for x in rows(o / 'l1.csv')}
        diff = sorted(dd for dd in b if b[dd] != c.get(dd))
        out['l1_first_diff_date'] = diff[:1]; out['l1_first_diff_cols'] = [k for k in b[diff[0]] if b[diff[0]][k] != c[diff[0]][k]] if diff else []
        out['l1_diff_not_before_signal_day'] = (not diff) or diff[0] >= d
        nd = next((x['pack_day'] for x in snaps if x['month'] > m), END)          # 下一個訊號日
        tr = rows(o / 'trades.csv')
        cols = list(tr[0]) if tr else []
        out['trade_cols'] = cols
        tr0 = rows(O0 / 'trades.csv')
        out['n_trades_with_this_sig_date'] = len([x for x in tr if x.get('sig_date') == d]); out['baseline_n_trades_with_this_sig_date'] = len([x for x in tr0 if x.get('sig_date') == d])
        out['sig_dates_empty_case'] = sorted({x.get('sig_date') for x in tr}); out['sig_dates_baseline'] = sorted({x.get('sig_date') for x in tr0})
        out['next_signal_day'] = nd
        out['trades_with_earlier_sig_dates_same_entry'] = ([(x['code'], x['sig_date'], x.get('entry_date')) for x in tr if x['sig_date'] < d]
                                                          == [(x['code'], x['sig_date'], x.get('entry_date')) for x in tr0 if x['sig_date'] < d])
        ru = [x for x in jload(o / 'OVERRIDES.json')['rev_used'] if x.get('month') == m]; out['overrides_rev_used'] = ru
        cnt = jload(o / 'counters.json'); out['counters_keys'] = sorted(cnt)[:20]
    _, out['meta_empty_but_rows_present'] = entry('e3b', make('e3b', False, True), END)
    _, out['rows_removed_but_meta_not_empty'] = entry('e3c', make('e3c', True, False), END)
    return out


# ---------------------------------------------------------------- E4
def E4_base_day():
    out = {}
    for e in ('2027-01-20', '2027-01-29', '2027-02-01'):
        w = X / f'work_e4_{e}'
        r = sh(*PY, FI, '--pack', FW, '--end', e, '--work', w, '--init-repo', UP); out[f'assemble_{e}'] = r.returncode
        if r.returncode == 0:
            o, rr = entry(f'e4_{e}', w, e); out[f'entry_default_start_{e}'] = rr
            if o.exists():
                ov = jload(o / 'OVERRIDES.json'); out[f'base_{e}'] = (ov['start'], ov['base_day_derived'], ov['start_is_base_day'])
    w = X / 'work_e4_2027-02-01'
    _, out['explicit_start_2027-01-28_synthetic'] = entry('e4_s', w, '2027-02-01', '--start', '2027-01-28', '--rev-mode', 'single')
    w2 = X / 'work_e4_ns'; shutil.copytree(w, w2, symlinks=True)
    fix_assembly(w2, lambda a: a.update(synthetic=False))
    _, out['nonsynthetic_explicit_other_start'] = entry('e4_ns1', w2, '2027-02-01', '--start', '2027-01-28', '--rev-mode', 'single')
    _, out['nonsynthetic_default_base_snapshots'] = entry('e4_ns2', w2, '2027-02-01')
    _, out['nonsynthetic_base_single'] = entry('e4_ns3', w2, '2027-02-01', '--rev-mode', 'single')
    return out


# ---------------------------------------------------------------- E5
def build_archive(F, upto):
    r = sh(*PY, AR, 'init', '--forward', F, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv',
           '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50',
           '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z')
    assert r.returncode == 0, r.stdout + r.stderr
    TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
    pv = json.loads(sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--preview').stdout)
    (F / 'receipts').mkdir(parents=True, exist_ok=True)
    (F / 'receipts' / 'year_2027.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])))
    r = sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', '2027-01-01T02:00:00Z')
    assert r.returncode == 0, r.stdout + r.stderr
    for d in days:
        if d > upto:
            break
        r = day(F, d); assert r.returncode == 0, (d, r.stdout, r.stderr)


def day(F, d, c=None, extra=()):
    return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, *(() if c == '' else ('--commit', c or commit[d])), '--now', f'{nxt(d)}T01:30:00Z',
              '--test-completeness-min', '0.97', *extra)


def verify(F):
    r = sh(*PY, AR, 'verify', '--forward', F)
    try:
        return dict(rc=r.returncode, **{k: v for k, v in json.loads(r.stdout).items() if k in ('next_due_day', 'held_days', 'n_packs', 'upto', 'closures')})
    except ValueError:
        return dict(rc=r.returncode, out=r.stdout.strip()[-200:])


def alt_commit(d, mutate, msg):
    """以 commit[d] 的樹為底，只把 data/universe/daily/<d>.csv 換成 mutate(原文) 的內容，回傳新 commit（沒有父節點）。"""
    body = gitx(UP, 'cat-file', 'blob', f'{commit[d]}:data/universe/daily/{d}.csv').decode()
    h = gitx(UP, 'hash-object', '-w', '--stdin', inp=mutate(body).encode()).decode().strip()
    base = gitx(UP, 'ls-tree', '-r', commit[d]).decode()
    new = '\n'.join((f'100644 blob {h}\t' + x.split('\t')[1]) if x.endswith(f'daily/{d}.csv') else x for x in base.strip().split('\n')) + '\n'
    idx = X / 'tmp_index'
    env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_INDEX_FILE=str(idx), GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@invalid', GIT_COMMITTER_NAME='x',
               GIT_COMMITTER_EMAIL='x@invalid', GIT_AUTHOR_DATE=f'{nxt(d)}T03:00:00Z', GIT_COMMITTER_DATE=f'{nxt(d)}T03:00:00Z')
    subprocess.run(['git', '-C', str(UP), 'read-tree', '--empty'], env=env, check=True)
    subprocess.run(['git', '-C', str(UP), 'update-index', '--index-info'], input=new.encode(), env=env, check=True)
    t = subprocess.run(['git', '-C', str(UP), 'write-tree'], capture_output=True, env=env, check=True).stdout.decode().strip()
    c2 = subprocess.run(['git', '-C', str(UP), 'commit-tree', t, '-m', msg], capture_output=True, env=env, check=True).stdout.decode().strip()
    idx.unlink()
    return c2


def E5_archive_chain():
    out = {}
    k = days.index('2027-02-11') if '2027-02-11' in days else 25
    P_, N, N1, N2, N3 = days[k], days[k + 1], days[k + 2], days[k + 3], days[k + 4]
    out['days'] = dict(P=P_, N=N, N1=N1, N2=N2, N3=N3)
    B = X / 'fw_base'; build_archive(B, P_)
    out['base_verify'] = verify(B)
    # ---- (a) 缺日 N（上游當時沒有 N 的日 K）→ 4；N1、N2 → 6 暫收；不跳號
    F = X / 'fw_a'; shutil.copytree(B, F)
    a = {}
    a['N_missing'] = short(day(F, N, c=commit[P_]))
    a['N1_held'] = short(day(F, N1)); a['N2_held'] = short(day(F, N2))
    a['N1_pack_exists'] = (F / 'inputs' / N1).exists(); a['verify'] = verify(F)
    a['assemble_N2'] = short(sh(*PY, FI, '--pack', F, '--end', N2, '--work', X / 'work_a_N2', '--init-repo', UP))
    a['assemble_P'] = short(sh(*PY, FI, '--pack', F, '--end', P_, '--work', X / 'work_a_P', '--init-repo', UP))
    # 上游在暫收之後改寫 N1 的日 K（一檔收盤 +1）
    def bump(body):
        L = body.split('\n'); i = next(j for j, r in enumerate(L) if r.split(',')[2:3] == ['0050']); f = L[i].split(','); f[8] = repr(round(float(f[8]) + 1.0, 2)); L[i] = ','.join(f)
        return '\n'.join(L)
    c_rewrite = alt_commit(N1, bump, 'rewrite N1')
    a['N1_reheld_with_rewritten_commit'] = short(day(F, N1, c=c_rewrite))
    held_before = jload(F / 'held' / f'{N1}.json')
    a['N_supplied'] = short(day(F, N))
    a['verify_after'] = verify(F)
    if (F / 'inputs' / N1).exists():
        m1 = jload(F / 'inputs' / N1 / 'MANIFEST.json')
        orig = gitx(UP, 'cat-file', 'blob', f'{commit[N1]}:data/universe/daily/{N1}.csv')
        a['N1_archived_is_first_seen_version'] = (F / 'inputs' / N1 / f'daily_{N1}.csv').read_bytes() == orig and m1['upstream_commit'] == held_before['upstream_commit']
        a['N1_notes'] = m1['notes']
        ch = [x[0] for x in fwd_archive.chain(F)]
        a['chain_tail'] = ch[-4:]
        a['chain_days_in_date_order'] = [x for x in ch if fwd_archive.pack_kind(x) == 'day'] == sorted(x for x in ch if fwd_archive.pack_kind(x) == 'day')
    a['N1_rearchive_with_rewritten_commit'] = short(day(F, N1, c=c_rewrite))
    a['assemble_N2_after'] = short(sh(*PY, FI, '--pack', F, '--end', N2, '--work', X / 'work_a_N2b', '--init-repo', UP))
    out['a_missing_then_supplied'] = a
    # ---- (b) 跳號嘗試：N 缺、N1 不送、直接送 N2
    F = X / 'fw_b'; shutil.copytree(B, F); b = {}
    b['N_missing'] = short(day(F, N, c=commit[P_])); b['N2_direct'] = short(day(F, N2)); b['N2_pack_exists'] = (F / 'inputs' / N2).exists()
    b['N_supplied'] = short(day(F, N)); b['verify'] = verify(F)
    b['N3_before_N1'] = short(day(F, N3)); b['N1_supplied'] = short(day(F, N1)); b['verify_end'] = verify(F)
    ch = [x[0] for x in fwd_archive.chain(F)]; b['chain_tail'] = ch[-5:]
    out['b_skip_attempt'] = b
    # ---- (c) 暫收的版本本身收件不過（完整度不足）→ 補齊 N 後停在 N1；再以好的 commit 收 N1
    F = X / 'fw_c'; shutil.copytree(B, F); c = {}
    def shortfile(body):
        L = body.split('\n'); tw = [i for i, x in enumerate(L) if ',twse,' in x and x.split(',')[2][0] != '0' and len(x.split(',')[2]) == 4]
        return '\n'.join(x for i, x in enumerate(L) if i not in tw[:6])
    c_short = alt_commit(N1, shortfile, 'short N1')
    c['N_missing'] = short(day(F, N, c=commit[P_])); c['N1_held_short_version'] = short(day(F, N1, c=c_short)); c['N2_held'] = short(day(F, N2))
    c['N_supplied'] = short(day(F, N)); c['verify'] = verify(F)
    c['N1_good_commit'] = short(day(F, N1)); c['verify_end'] = verify(F)
    if (F / 'inputs' / N1).exists():
        c['N1_notes'] = jload(F / 'inputs' / N1 / 'MANIFEST.json')['notes']
    out['c_held_version_fails'] = c
    # ---- (d) 休市補記的濫用：N 其實有日 K（上游已有檔），仍以補記把它認定為休市
    F = X / 'fw_d'; shutil.copytree(B, F); d_ = {}
    ev = {}
    for kk, ag in (('twse', '臺灣證券交易所'), ('tpex', '證券櫃檯買賣中心')):
        f = F / 'evidence' / f'closure_{kk}.html'; f.parent.mkdir(exist_ok=True); f.write_bytes(f'synthetic {kk} closure notice {N}'.encode())
        ev[kk] = dict(agency=ag, notice_date=f'{P_}T20:00:00+08:00', notice_ref='合成公告', archive_file=f.name, archive_sha256=sha(f), retrieved_utc=f'{P_}T13:00:00Z',
                      source_location='合成網址', prepared_by='資料組')
    rec = dict(format='GOV07C-CLOSURE-1', closure_date=N, scope='全市場全日', sources=[ev['twse'], ev['tpex']])
    RF = X / 'closure_d.json'; RF.write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
    (F / 'receipts' / 'closure_d.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='closure', date=N, evidence_sha256=sha(RF))))
    cl = lambda F_, rf, rc: sh(*PY, AR, 'closure', '--forward', F_, '--upstream', UP, '--record', rf, '--receipt', rc, '--now', f'{nxt(N)}T02:00:00Z')
    # 出處檔路徑穿越
    bad = dict(rec, sources=[dict(ev['twse'], archive_file='../receipts/closure_d.json', archive_sha256=sha(F / 'receipts' / 'closure_d.json')), ev['tpex']])
    RB = X / 'closure_bad.json'; RB.write_text(json.dumps(bad, ensure_ascii=False), encoding='utf-8')
    (F / 'receipts' / 'closure_bad.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='closure', date=N, evidence_sha256=sha(RB))))
    d_['evidence_path_traversal'] = short(cl(F, RB, 'closure_bad.json'))
    # 收件檔種類不符
    (F / 'receipts' / 'closure_wrongkind.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='year_calendar', date=N, evidence_sha256=sha(RF))))
    d_['receipt_wrong_kind'] = short(cl(F, RF, 'closure_wrongkind.json'))
    d_['upstream_has_daily_for_N'] = bool(gitx(UP, 'ls-tree', commit[N], f'data/universe/daily/{N}.csv').strip())
    d_['closure_on_day_with_data'] = short(cl(F, RF, 'closure_d.json'))
    d_['verify'] = verify(F)
    d_['N_day_after_closure'] = short(day(F, N)); d_['N1_day'] = short(day(F, N1))
    r = sh(*PY, FI, '--pack', F, '--end', N1, '--work', X / 'work_d', '--init-repo', UP); d_['assemble_N1'] = short(r)
    if r.returncode == 0:
        wc = [x for x in (X / 'work_d' / 'calendar.csv').read_text().split('\n')[1:] if x]; d_['N_in_assembled_calendar'] = N in wc
        act = fwd_archive.actual_days(fwd_archive.calendar_state(fwd_archive.chain(F)), None)
        d_['assembled_calendar_tail_equals_archive_actual_days'] = [x for x in wc if x > '2026-12-31'] == [x for x in act if x <= N1]
    out['d_closure'] = d_
    # ---- (e) 中斷修復（S4）與鏈外的包
    F = X / 'fw_e'; shutil.copytree(B, F); e = {}
    il = (F / 'INPUT_LOG.csv').read_text(encoding='utf-8').split('\n')
    keep = [x for x in il if not x.startswith(P_ + ',')]; mv = [x for x in il if x.startswith(P_ + ',')]
    (F / 'INPUT_LOG.csv').write_text('\n'.join(keep), encoding='utf-8'); (F / 'INPUT_LOG.pending.csv').write_text('\n'.join(mv) + '\n', encoding='utf-8')
    e['verify_with_pending_log'] = verify(F)
    e['next_day_recovers'] = short(day(F, N)); e['verify_after'] = verify(F); e['pending_gone'] = not (F / 'INPUT_LOG.pending.csv').exists()
    e['input_log_same_rows_as_untouched'] = None
    F2 = X / 'fw_e_ref'; shutil.copytree(B, F2); day(F2, N)
    e['input_log_same_rows_as_untouched'] = sorted((F / 'INPUT_LOG.csv').read_text().split('\n')) == sorted((F2 / 'INPUT_LOG.csv').read_text().split('\n'))
    # 暫存目錄殘留（包未改名）＋暫存列
    F3 = X / 'fw_e3'; shutil.copytree(B, F3)
    (F3 / 'inputs' / f'{N}.tmp').mkdir(); (F3 / 'inputs' / f'{N}.tmp' / 'junk').write_text('x')
    (F3 / 'INPUT_LOG.pending.csv').write_text(f'{N},junk,{"0" * 64},1,2027-01-01T00:00:00Z,x,,{"0" * 64}\n')
    e['verify_with_tmp_dir'] = verify(F3); e['assemble_with_tmp_dir'] = short(sh(*PY, FI, '--pack', F3, '--end', P_, '--work', X / 'work_e3', '--init-repo', UP))
    e['day_after_tmp_leftover'] = short(day(F3, N)); e['verify_after_tmp'] = verify(F3)
    # 鏈外的包：手動放一個休市補記目錄
    F4 = X / 'fw_e4'; shutil.copytree(X / 'fw_d', F4) if (X / 'fw_d' / 'inputs' / f'_closure_{N}').exists() else shutil.copytree(B, F4)
    F5 = X / 'fw_e5'; shutil.copytree(B, F5)
    if (F4 / 'inputs' / f'_closure_{N}').exists():
        shutil.copytree(F4 / 'inputs' / f'_closure_{N}', F5 / 'inputs' / f'_closure_{P_}')
        e['offchain_closure_verify'] = verify(F5)
        e['offchain_closure_assemble'] = short(sh(*PY, FI, '--pack', F5, '--end', P_, '--work', X / 'work_e5', '--init-repo', UP))
        e['offchain_closure_day'] = short(day(F5, N))
    out['e_recovery_and_offchain'] = e
    # ---- (f) 日曆函式：年度檔須逐年連續
    st = dict(init_end='2026-12-31', years={2027: ['2027-01-04', '2027-12-30'], 2029: ['2029-01-02']}, closures={'2027-12-30'})
    out['f_actual_days_year_gap'] = fwd_archive.actual_days(st, None)
    st = dict(init_end='2027-06-30', years={2027: ['2027-06-30', '2027-07-01'], 2028: ['2028-01-03']}, closures=set())
    out['f_actual_days_mid_year_init'] = fwd_archive.actual_days(st, None)
    # ---- (g) 營收快照與暫收：訊號日前一日缺 → 訊號日暫收，快照在 pending，補齊後隨訊號日的包封存
    sig = sorted(x['pack_day'] for x in asm0['rev_snapshots'])[0]; g = dict(signal_day=sig)
    if True:
        F = X / 'fw_g'; build_archive(F, days[days.index(sig) - 2]); pd_ = days[days.index(sig) - 1]
        g['prev_missing'] = short(day(F, pd_, c=commit[days[days.index(sig) - 2]]))
        mth = next(x['month'] for x in asm0['rev_snapshots'] if x['pack_day'] == sig)
        g['revsnap'] = short(sh(*PY, AR, 'revsnap', '--forward', F, '--upstream', UP, '--month', mth, '--signal-day', sig, '--commit', commit[sig], '--now', f'{sig}T14:10:00Z'))
        g['signal_day_held'] = short(day(F, sig)); g['prev_supplied'] = short(day(F, pd_))
        g['snapshot_in_signal_day_pack'] = (F / 'inputs' / sig / f'rev_snap_{mth}.csv').is_file()
        if g['snapshot_in_signal_day_pack']:
            g['snapshot_same_as_full_chain'] = sha(F / 'inputs' / sig / f'rev_snap_{mth}.csv') == sha(FW / 'inputs' / sig / f'rev_snap_{mth}.csv')
        g['verify'] = verify(F)
    out['g_snapshot_with_held'] = g
    # ---- (h) 訊號日當天事後被認定為臨時休市：已出的快照作廢、對新的訊號日另出；進入點以引擎算的訊號日核對
    h = dict(signal_day=sig)
    try:
        F = X / 'fw_h'; build_archive(F, days[days.index(sig) - 1]); sig2 = nxt(sig); mth = next(x['month'] for x in asm0['rev_snapshots'] if x['pack_day'] == sig)
        h['revsnap_on_original_signal_day'] = short(sh(*PY, AR, 'revsnap', '--forward', F, '--upstream', UP, '--month', mth, '--signal-day', sig, '--commit', commit[sig], '--now', f'{sig}T14:10:00Z'))
        ev = {}
        for kk, ag in (('twse', '臺灣證券交易所'), ('tpex', '證券櫃檯買賣中心')):
            f = F / 'evidence' / f'closure_{kk}.html'; f.parent.mkdir(exist_ok=True); f.write_bytes(f'synthetic {kk} closure notice {sig}'.encode())
            ev[kk] = dict(agency=ag, notice_date=f'{sig}T06:00:00+08:00', notice_ref='合成公告', archive_file=f.name, archive_sha256=sha(f), retrieved_utc=f'{sig}T01:00:00Z',
                          source_location='合成網址', prepared_by='資料組')
        RF = X / 'closure_h.json'; RF.write_text(json.dumps(dict(format='GOV07C-CLOSURE-1', closure_date=sig, scope='全市場全日', sources=[ev['twse'], ev['tpex']]), ensure_ascii=False), encoding='utf-8')
        (F / 'receipts' / 'closure_h.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='closure', date=sig, evidence_sha256=sha(RF))))
        h['closure'] = short(sh(*PY, AR, 'closure', '--forward', F, '--upstream', UP, '--record', RF, '--receipt', 'closure_h.json', '--now', f'{sig2}T01:00:00Z'))
        h['void_dir'] = sorted(p_.name for p_ in (F / 'revenue' / 'void').glob('*')) if (F / 'revenue' / 'void').is_dir() else []
        h['revsnap_on_closed_day_again'] = short(sh(*PY, AR, 'revsnap', '--forward', F, '--upstream', UP, '--month', mth, '--signal-day', sig, '--commit', commit[sig], '--now', f'{sig}T14:20:00Z'))
        h['revsnap_on_new_signal_day'] = short(sh(*PY, AR, 'revsnap', '--forward', F, '--upstream', UP, '--month', mth, '--signal-day', sig2, '--commit', commit[sig2], '--now', f'{sig2}T14:10:00Z'))
        last = sig2
        for dd in days[days.index(sig2):days.index(sig2) + 4]:
            r = day(F, dd); h[f'day_{dd}'] = r.returncode; last = dd
        h['verify'] = verify(F)
        w = X / 'work_h'; r = sh(*PY, FI, '--pack', F, '--end', last, '--work', w, '--init-repo', UP); h['assemble'] = short(r)
        if r.returncode == 0:
            a_ = jload(w / 'ASSEMBLY.json'); h['assembled_snapshots'] = a_['rev_snapshots']
            o, rr = entry('h', w, last); h['entry'] = rr
            if o.exists():
                h['signal_info'] = [(x['month'], x.get('sig_date')) for x in jload(o / 'signals.json')['info']]
    except Exception as e:                                   # noqa: BLE001
        h['SCRIPT_ERROR'] = f'{type(e).__name__}: {e}'
    out['h_signal_day_closure'] = h
    return out


# ---------------------------------------------------------------- E6
def E6_e50_independent():
    """本部自己的算式：cum 起於基準包狀態；每個 0050 有成交的日子，若自上一個成交日以來有 0050 除息事件列（包內 twt49u_<D>.csv 的 0050 列），
    倍數＝前收 ÷（前收 − 息值）；當日列＝收盤 × cum。不呼叫 fwd_events.e50_step。"""
    out = {}
    init = FW / 'inputs' / '_init'
    st = json.loads((init / 'e50_state.json').read_text()); cum = float.fromhex(st['cum_hex']); pend = []; n = bad = 0; ndef = 0; first_bad = None
    for d in days:
        p = FW / 'inputs' / d
        tw = p / f'twt49u_{d}.csv'
        if tw.is_file():
            for r in rows(tw):
                if r['code'] == '0050':
                    pend.append((r['date'], float(r['prev_close']), float(r['value'])))
        body = (p / f'daily_{d}.csv').read_text().split('\n'); hdr = body[0].split(',')
        r50 = [x.split(',') for x in body[1:] if x and x.split(',')[hdr.index('stock_id')] == '0050']
        try:
            close = float(r50[0][hdr.index('close')]) if r50 else float('nan')
        except ValueError:
            close = float('nan')
        traded = close == close and close > 0
        rowf = p / f'e50_row_{d}.csv'
        if not traded:
            if rowf.is_file():
                bad += 1; first_bad = first_bad or d
            continue
        for ed, pc, val in pend:
            cum = cum * (pc / (pc - val))
            if ed != d:
                ndef += 1
        pend = []
        want = f'date,adj\n{d},{close * cum!r}\n'
        n += 1
        if not rowf.is_file() or rowf.read_text() != want:
            bad += 1; first_bad = first_bad or d
    out.update(days_checked=n, rows_not_bitwise_equal=bad, first_bad=first_bad, deferred_events=ndef)
    asm_tr = (W0 / 'etf_0050_tr.csv').read_text().split('\n')
    mine = [x for x in (init / 'etf_0050_tr.csv').read_text().split('\n') if x] + [(FW / 'inputs' / d / f'e50_row_{d}.csv').read_text().split('\n')[1] for d in days
                                                                                  if (FW / 'inputs' / d / f'e50_row_{d}.csv').is_file()]
    out['assembled_tr_equals_init_plus_rows'] = [x for x in asm_tr if x] == mine
    # e50_step 的邊界：兩個事件日之間沒有成交日 → 拒絕；同一事件在休市日與次日各出現一次（主管機關順延後上游兩天都出檔）→ 拒絕（不靜默重複乘）
    s0 = dict(cum=1.0, prev_close=100.0, last='d0', pending=[])
    def tryit(f):
        try:
            f(); return 'accepted'
        except fwd_events.EventError as e:
            return 'refused'
        except Exception as e:                               # noqa: BLE001
            return 'crash ' + type(e).__name__
    _, s1, _ = fwd_events.e50_step(s0, 'd1', None, [('息', 100.0, 98.0, 2.0, 'd1')])
    out['same_event_republished_next_day'] = tryit(lambda: fwd_events.e50_step(s1, 'd2', 99.0, [('息', 100.0, 98.0, 2.0, 'd2')]))
    out['deferred_split'] = fwd_events.e50_step(fwd_events.e50_step(s0, 'd1', float('nan'), [('分割', 100.0, 25.0, float('nan'), 'd1')])[1], 'd2', 25.5, [])[0]
    out['deferred_event_prev_close_mismatch'] = tryit(lambda: fwd_events.e50_step(fwd_events.e50_step(s0, 'd1', None, [('息', 101.0, 99.0, 2.0, 'd1')])[1], 'd2', 99.0, []))
    out['split_ratio_1_5_rounds_to_2'] = tryit(lambda: fwd_events.e50_step(s0, 'd1', 66.0, [('分割', 100.0, 66.6, float('nan'), 'd1')]))
    out['dividend_ge_prev_close'] = tryit(lambda: fwd_events.e50_step(s0, 'd1', 1.0, [('息', 100.0, 0.0, 100.0, 'd1')]))
    out['negative_dividend'] = tryit(lambda: fwd_events.e50_step(s0, 'd1', 101.0, [('息', 100.0, 101.0, -1.0, 'd1')]))
    return out


# ---------------------------------------------------------------- E7
def E7_bench():
    out = {}
    B = X / 'bench_in'; B.mkdir()
    (B / 'sigma.json').write_text(json.dumps(dict(sigma_star=0.2)))
    with gzip.open(B / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
        fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},1.700\n' for y in (2024, 2025, 2026, 2027) for m in range(1, 13)))
    tr = [x for x in (W0 / 'etf_0050_tr.csv').read_text().split('\n') if x]
    (B / 'e50.csv').write_text('\n'.join(x for x in tr if x.startswith('date') or x[:10] <= END) + '\n'); (B / 'td.txt').write_text(''.join(d + '\n' for d in cal if d <= END))

    def bench(name, prog=FB, extra=(), env=None):
        o = X / f'bench_{name}'
        r = sh(*PY, prog, '--end', END, '--out', o, '--sigma-star-file', B / 'sigma.json', '--e50-file', B / 'e50.csv', '--td-file', B / 'td.txt', '--rate-file', B / 'rate.csv.gz',
               '--deny', O0, *extra, env=env)
        return o, dict(rc=r.returncode, out=r.stdout.strip()[:160], tmp_left=Path(str(o) + '.tmp').exists())
    o0, out['baseline'] = bench('base')
    h0 = (sha(o0 / 'b0050_nav.csv'), sha(o0 / 'bvol_nav.csv')) if o0.exists() else None
    out['same_as_data_group_run'] = h0 == (sha(T / 'bench_full' / 'b0050_nav.csv'), sha(T / 'bench_full' / 'bvol_nav.csv')) if (T / 'bench_full').exists() and h0 else None
    # (i) 複本樹：benchlib 旁放投毒位元組碼（b_vol 改成回傳 b_0050 的結果）、程式目錄放同名模組 json.py、types.py
    MR = X / 'mr'; MB = MR / 'benchmark'; MP = MR / 'agents' / 'gov07_confirm'; MB.mkdir(parents=True); MP.mkdir(parents=True)
    bl = AG.parent / 'benchmark' / 'benchlib_v14.py'
    shutil.copyfile(bl, MB / 'benchlib_v14.py'); shutil.copyfile(FB, MP / 'fwd_bench.py')
    src = bl.read_text(encoding='utf-8'); assert src.count('\ndef b_vol(') == 1
    pois = MR / 'poison.py'; pois.write_text(src + '\n_orig_b_vol = b_vol\ndef b_vol(D, sig, *a, **k):\n    return _orig_b_vol(D, sig * 2.0, *a, **k)\n', encoding='utf-8')
    pyc = Path(importlib.util.cache_from_source(str(MB / 'benchlib_v14.py')))
    py_compile.compile(str(pois), cfile=str(pyc), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH, doraise=True)
    chk = sh(sys.executable, '-I', '-c', f'import sys; sys.path.insert(0, {str(MB)!r}); import benchlib_v14 as b; print(hasattr(b, "_orig_b_vol"))')
    out['poison_pyc_effective_under_import'] = chk.stdout.strip()
    o1, r = bench('poison', prog=MP / 'fwd_bench.py'); out['poison_pyc'] = dict(r, same_as_baseline=(o1.exists() and (sha(o1 / 'b0050_nav.csv'), sha(o1 / 'bvol_nav.csv')) == h0))
    for nm in ('json', 'types', 'hashlib', 'numpy'):
        (MP / f'{nm}.py').write_text('raise SystemExit(98)\n')
    o2, r = bench('shadow', prog=MP / 'fwd_bench.py'); out['shadow_modules_in_program_dir'] = dict(r, same_as_baseline=(o2.exists() and (sha(o2 / 'b0050_nav.csv'), sha(o2 / 'bvol_nav.csv')) == h0))
    for nm in ('json', 'types', 'hashlib', 'numpy'):
        (MP / f'{nm}.py').unlink()
    # 環境變數想改 Python 行為（-I 應忽略）
    o3, r = bench('env', env=dict(os.environ, PYTHONPATH=str(MR), PYTHONSTARTUP=str(pois), PYTHONPYCACHEPREFIX=str(MR / 'pc')))
    out['python_env_vars'] = dict(r, same_as_baseline=(o3.exists() and (sha(o3 / 'b0050_nav.csv'), sha(o3 / 'bvol_nav.csv')) == h0))
    # (ii) 正式模式在複本樹：預設資料檔（0050、交易日、利率）是合成的替身 → 雜湊與寫死值不符 → 應拒絕（3）
    for rel, text in (('agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', 'date,adj\n2026-11-20,100.0000000000\n'), ('raw/ext_ownership/trading_days.txt', '2026-12-03\n')):
        (MR / rel).parent.mkdir(parents=True, exist_ok=True); (MR / rel).write_text(text)
    rp = MR / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'; rp.parent.mkdir(parents=True); shutil.copyfile(B / 'rate.csv.gz', rp)
    r = sh(*PY, MP / 'fwd_bench.py', '--end', END, '--out', X / 'bench_mrin', '--sigma-star-file', B / 'sigma.json', '--inputs', W0, '--deny', O0)
    out['inputs_mode_with_substituted_default_data'] = dict(rc=r.returncode, out=r.stdout.strip()[:160])
    # (iii) 正式模式、真樹、合成組裝：非合成旗標 → σ* 未登記 → 3；同時給 --inputs 與 --e50-file → 2；--start 另給 → 合成才准
    wn = X / 'work_bn'; shutil.copytree(W0, wn, symlinks=True); fix_assembly(wn, lambda a: a.update(synthetic=False))
    r = sh(*PY, FB, '--end', END, '--out', X / 'bench_ns', '--sigma-star-file', B / 'sigma.json', '--inputs', wn); out['inputs_nonsynthetic'] = dict(rc=r.returncode, out=r.stdout.strip()[:160])
    r = sh(*PY, FB, '--end', END, '--out', X / 'bench_both', '--sigma-star-file', B / 'sigma.json', '--inputs', W0, '--e50-file', B / 'e50.csv'); out['inputs_and_files'] = dict(rc=r.returncode, out=r.stdout.strip()[:160])
    # (iv) 檔案模式對「非合成」沒有任何限制（照實記錄；BENCH_ENV 記 mode＝files）
    out['files_mode_env'] = {k: jload(o0 / 'BENCH_ENV.json').get(k) for k in ('mode', 'synthetic_inputs', 'sigma_star_registered', 'start')} if o0.exists() else None
    # (v) 執行期：保留清單以外的函式一律被換掉——在複本程式插入幾種呼叫
    shutil.copyfile(FB, MP / 'fwd_bench.py'); s = FB.read_text(encoding='utf-8'); a1 = '    b0 = benchlib.b_0050(D)\n'; calls = {}
    for i, ins in enumerate(("    z = vars(benchlib)['hac_mean_t'](np.zeros(30))\n", "    z = benchlib.b_vol.__globals__['metrics'](None, None, None)\n",
                             "    z = benchlib.simulate.__globals__['psr'] if 'psr' in benchlib.simulate.__globals__ else benchlib.simulate.__globals__['judge'](None, '', '', '', '')\n",
                             "    ns9 = {}; exec(code, ns9); z = ns9['hac_mean_t'](np.zeros(30))\n")):
        (MP / 'fwd_bench.py').write_text(s.replace(a1, ins + a1), encoding='utf-8')
        _, r = bench(f'call{i}', prog=MP / 'fwd_bench.py'); calls[ins.strip()[:60]] = r
    out['runtime_calls'] = calls
    shutil.rmtree(MR)
    return out


for fn in (E1_replace_ref, E2_meta_tamper, E3_empty_month, E4_base_day, E5_archive_chain, E6_e50_independent, E7_bench):
    if len(sys.argv) > 2 and fn.__name__[:2] not in sys.argv[2:]:
        continue
    scen(fn)
(S / ('merged_engine_adversarial_raw.json' if len(sys.argv) <= 2 else 'merged_engine_adversarial_part.json')).write_text(json.dumps(RES, ensure_ascii=False, indent=1).replace(str(S), '<暫存根目錄>') + '\n', encoding='utf-8')
print('done')
