#!/usr/bin/env python3
"""MON 核對 D-232 ① 修正（R1、R2、R3、R5、R7；commit 9711ddc6、cecc9f89）對抗檢查。只在合成資料上執行；另以既有封存檔（0050 事件表）核對 R3 的容許值，不經引擎。
前置：test_phase2.py --scratch <S>/tp2 --keep。用法：python3 -I -B r1r7_adversarial.py <S>"""
import sys, os, csv, json, shutil, hashlib, subprocess, zlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent; GC = AG / 'gov07_confirm'; R = AG.parent
sys.path.insert(0, str(GC))
import fwd_archive, fwd_events, fwd_prefix
S = Path(sys.argv[1]); T = S / 'tp2'; X = S / 'adv'
if X.exists():
    shutil.rmtree(X)
X.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']; AR, FI, FE = GC / 'fwd_archive.py', GC / 'fwd_inputs.py', GC / 'forward_entry.py'
UP, SRC, FW = T / 'up' / 'upstream', T / 'up' / 'init_src', T / 'forward'
END = '2027-08-31'; W0, O0 = T / 'work_full', T / 'out_full'
sh = lambda *c, **k: subprocess.run([str(x) for x in c], capture_output=True, text=True, **k)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
jload = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))
short = lambda r: dict(rc=r.returncode, out=r.stdout.strip()[-170:])
GENV = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1', GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@invalid', GIT_COMMITTER_NAME='x', GIT_COMMITTER_EMAIL='x@invalid',
            GIT_AUTHOR_DATE='2027-01-01T00:00:00Z', GIT_COMMITTER_DATE='2027-01-01T00:00:00Z')
def gitx(repo, *a, inp=None, env=GENV):
    r = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(repo), *a], capture_output=True, input=inp, env=env); assert r.returncode == 0, (a, r.stderr[-200:]); return r.stdout
def entry(tag, work, end=END, env=None):
    o = X / f'out_{tag}'; r = sh(*PY, FE, '--end', end, '--inputs', work, '--out', o, '--cache', X / f'cache_{tag}', env=env)
    d = dict(rc=r.returncode, out=r.stdout.strip()[:120])
    if o.exists():
        d['nav_same_as_baseline'] = sha(o / 'nav.csv') == sha(O0 / 'nav.csv'); d['l1_same_as_baseline'] = sha(o / 'l1.csv') == sha(O0 / 'l1.csv')
    return d
RES = {}
commit = {r['date']: r['commit'] for r in rows(T / 'up' / 'commits.csv')}
cal = [x for x in (T / 'up' / 'calendar_full.csv').read_text().split('\n')[1:] if x]; days = [d for d in cal if '2026-12-31' < d <= END]; nxt = lambda d: min(x for x in cal if x > d)

# ---------------- R1：倉庫參照
def evil_blob(repo):
    day = '2027-03-15'; line = [x for x in gitx(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n') if day in x][0]; b = line.split()[2]
    L = gitx(repo, 'cat-file', 'blob', b).decode().split('\n'); k = next(i for i, r in enumerate(L) if r.split(',')[2:3] == ['0050']); f = L[k].split(','); f[8] = repr(round(float(f[8]) * 1.05, 2)); L[k] = ','.join(f)
    return b, gitx(repo, 'hash-object', '-w', '--stdin', inp='\n'.join(L).encode()).decode().strip()
r1 = {}
def case(tag, mut, env=None):
    w = X / f'work_{tag}'; shutil.copytree(W0, w, symlinks=True); mut(w / 'daily_repo'); r1[tag] = entry(tag, w, env=env); shutil.rmtree(w); shutil.rmtree(X / f'cache_{tag}', ignore_errors=True)
def m_replace(repo):
    b, n = evil_blob(repo); gitx(repo, 'update-ref', f'refs/replace/{b}', n)
def m_replace_packed(repo):
    m_replace(repo); gitx(repo, 'pack-refs', '--all')
head = lambda repo: gitx(repo, 'rev-parse', 'HEAD').decode().strip()
def alt_commit(repo):
    """另一個 commit：同一棵樹但 2027-03-15 的檔換成改過的內容。"""
    b, n = evil_blob(repo); ls = gitx(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n')
    t = gitx(repo, 'mktree', inp=('\n'.join(x.replace(b, n).replace('data/universe/daily/', '') for x in ls) + '\n').encode()).decode().strip()
    for sub in ('daily', 'universe', 'data'):
        t = gitx(repo, 'mktree', inp=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
    return gitx(repo, 'commit-tree', t, '-m', 'x').decode().strip()
case('replace_ref', m_replace); case('replace_ref_packed', m_replace_packed)
case('extra_branch', lambda r: gitx(r, 'update-ref', 'refs/heads/other', alt_commit(r)))
case('extra_tag', lambda r: gitx(r, 'update-ref', 'refs/tags/v1', head(r)))
case('head_to_other_branch', lambda r: (gitx(r, 'update-ref', 'refs/heads/other', alt_commit(r)), gitx(r, 'symbolic-ref', 'HEAD', 'refs/heads/other')))
case('head_detached_same_commit', lambda r: (r / 'HEAD').write_text(head(r) + '\n'))
case('head_detached_alt_commit', lambda r: (r / 'HEAD').write_text(alt_commit(r) + '\n'))
case('main_moved_to_alt_commit', lambda r: gitx(r, 'update-ref', 'refs/heads/main', alt_commit(r)))
def m_packed_main_only(repo):                                 # 只把 main 收進 packed-refs（內容不變；合法的儲存形式）
    gitx(repo, 'pack-refs', '--all')
case('packed_refs_only_main_unchanged', m_packed_main_only)
def m_alternates(repo):                                       # 物件搬到別處、以 alternates 指過去（內容不變）
    alt = X / 'altobj'; shutil.copytree(repo / 'objects', alt, dirs_exist_ok=True)
    for d in list((repo / 'objects').iterdir()):
        if len(d.name) == 2:
            shutil.rmtree(d)
    (repo / 'objects' / 'info').mkdir(exist_ok=True); (repo / 'objects' / 'info' / 'alternates').write_text(str(alt) + '\n')
case('objects_via_alternates_unchanged', m_alternates)
def m_loose(repo):
    b, _ = evil_blob(repo); L = gitx(repo, 'cat-file', 'blob', b).decode().replace('.50,', '.55,', 1).encode(); obj = repo / 'objects' / b[:2] / b[2:]; os.chmod(obj, 0o644); obj.write_bytes(zlib.compress(b'blob %d\0' % len(L) + L))
case('loose_object_content', m_loose)
def m_config_replace_base(repo):                              # 倉庫設定檔想重開替換（core.useReplaceRefs 預設即 true；另放 replace 參照已由參照清單擋）
    with open(repo / 'config', 'a') as fh:
        fh.write('[core]\n\tuseReplaceRefs = true\n')
    m_replace(repo)
case('config_plus_replace', m_config_replace_base)
# 環境變數想把替換重新打開或改讀別的倉庫
case('env_GIT_DIR_and_no_replace_0', lambda r: None, env=dict(os.environ, GIT_NO_REPLACE_OBJECTS='0', GIT_REPLACE_REF_BASE='refs/x/'))
w = X / 'work_envdir'; shutil.copytree(W0, w, symlinks=True); other = X / 'other_repo'; shutil.copytree(W0 / 'daily_repo', other, symlinks=True); gitx(other, 'update-ref', 'refs/heads/main', alt_commit(other))
r1['env_GIT_DIR_points_to_tampered_repo'] = entry('envdir', w, env=dict(os.environ, GIT_DIR=str(other)))
# 組裝工具：--init-repo 的上游有 refs/replace 時，組出的內容應仍是原物件
U2 = X / 'up_replace'; shutil.copytree(UP, U2, symlinks=True)
d0 = '2026-12-30'; bl = gitx(U2, 'rev-parse', f'{commit["2026-12-31"]}:data/universe/daily/{d0}.csv').decode().strip()
nb = gitx(U2, 'hash-object', '-w', '--stdin', inp=gitx(U2, 'cat-file', 'blob', bl).replace(b'.50,', b'.55,', 1)).decode().strip(); gitx(U2, 'update-ref', f'refs/replace/{bl}', nb)
r = sh(*PY, FI, '--pack', FW, '--end', END, '--work', X / 'work_up_replace', '--init-repo', U2)
r1['assemble_from_upstream_with_replace'] = dict(short(r), tree_same_as_clean=(r.returncode == 0 and jload(X / 'work_up_replace' / 'ASSEMBLY.json')['git_tree'] == jload(W0 / 'ASSEMBLY.json')['git_tree']))
# R5：fwd_prefix.reappear 在有 replace 的倉庫與 GIT_DIR 環境下
w = X / 'work_r5'; shutil.copytree(W0, w, symlinks=True); os.environ['GIT_DIR'] = str(other)
try:
    a_ = fwd_prefix.reappear(str(W0), '0050', '2027-03-10', '2027-03-20'); b_ = fwd_prefix.reappear(str(w), '0050', '2027-03-10', '2027-03-20')
finally:
    del os.environ['GIT_DIR']
RES['R5_prefix_reappear_with_GIT_DIR_env'] = dict(clean=a_, copy=b_, ok=a_ == b_ == '2027-03-11')
RES['R1'] = r1

# ---------------- R2、R7：封存鏈
def build(F, upto):
    r = sh(*PY, AR, 'init', '--forward', F, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv', '--twt49u-dir', SRC / 'twt49u',
           '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50', '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z'); assert r.returncode == 0, r.stdout
    TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
    pv = json.loads(sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--preview').stdout); (F / 'receipts').mkdir(parents=True, exist_ok=True)
    (F / 'receipts' / 'year_2027.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])))
    assert sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', '2027-01-01T02:00:00Z').returncode == 0
    for d in days:
        if d > upto:
            break
        assert day(F, d).returncode == 0, d
def day(F, d, c=None, up=UP):
    return sh(*PY, AR, 'day', '--forward', F, '--upstream', up, '--date', d, '--commit', c or commit[d], '--now', f'{nxt(d)}T01:30:00Z', '--test-completeness-min', '0.97')
def closure(F, N, tag, c, notice_day):
    ev = {}
    for kk, ag in (('twse', '臺灣證券交易所'), ('tpex', '證券櫃檯買賣中心')):
        f = F / 'evidence' / f'cl_{tag}_{kk}.html'; f.parent.mkdir(exist_ok=True); f.write_bytes(f'synthetic {kk} {N}'.encode())
        ev[kk] = dict(agency=ag, notice_date=f'{notice_day}T20:00:00+08:00', notice_ref='合成公告', archive_file=f.name, archive_sha256=sha(f), retrieved_utc=f'{notice_day}T13:00:00Z', source_location='合成網址', prepared_by='資料組')
    RF = X / f'closure_{tag}.json'; RF.write_text(json.dumps(dict(format='GOV07C-CLOSURE-1', closure_date=N, scope='全市場全日', sources=[ev['twse'], ev['tpex']]), ensure_ascii=False), encoding='utf-8')
    (F / 'receipts' / f'cl_{tag}.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='closure', date=N, evidence_sha256=sha(RF))))
    return sh(*PY, AR, 'closure', '--forward', F, '--upstream', UP, '--record', RF, '--receipt', f'cl_{tag}.json', *(('--commit', c) if c else ()), '--now', f'{nxt(N)}T02:00:00Z')
k = days.index('2027-02-11'); P_, N, N1, N2 = days[k], days[k + 1], days[k + 2], days[k + 3]
B = X / 'fw_base'; build(B, P_); r2 = dict(P=P_, N=N, N1=N1)
F = X / 'fw_r2a'; shutil.copytree(B, F)
r2['closure_without_commit'] = short(closure(F, N, 'a0', None, P_))
r2['closure_commit_has_daily'] = short(closure(F, N, 'a1', commit[N], P_))
r2['closure_old_commit_without_daily_(evasion)'] = short(closure(F, N, 'a2', commit[P_], P_))
r2['then_day_N1_with_current_commit'] = short(day(F, N1)); r2['then_day_N_itself'] = short(day(F, N))
r2['pack_N1_exists_after'] = (F / 'inputs' / N1).exists()
F = X / 'fw_r2b'; shutil.copytree(B, F)                      # N 缺（當時上游沒有）、N1 暫收（其 commit 已有 N 的檔）→ 以舊 commit 補記 N
r2['b_N_missing'] = short(day(F, N, c=commit[P_])); r2['b_N1_held'] = short(day(F, N1)); r2['b_closure_old_commit_but_held_commit_has_N'] = short(closure(F, N, 'b', commit[P_], P_))
# 真正的休市（合成 CLO：上游沒有日 K）仍收得進
CLO = jload(T / 'up' / 'TRUTH.json')['closure']['day']; pc = max(d for d in cal if d < CLO); nc = min(d for d in cal if d > CLO)
F = X / 'fw_r2c'; build(F, pc); r2['c_real_closure_day'] = CLO; r2['c_next_day_held'] = short(day(F, nc)); r2['c_closure_ok'] = short(closure(F, CLO, 'c', commit[nc], pc))
RES['R2'] = r2
# R7：上游多出一個不在年度檔內的交易日（星期六補行交易）
import datetime as dt
sat = next((dt.date.fromisoformat(N1) - dt.timedelta(days=i)).isoformat() for i in range(1, 7) if (dt.date.fromisoformat(N1) - dt.timedelta(days=i)).weekday() == 5)
def commit_with_extra(base_day, extra_day):
    body = gitx(UP, 'cat-file', 'blob', f'{commit[base_day]}:data/universe/daily/{base_day}.csv').decode().replace(base_day, extra_day)
    h = gitx(UP, 'hash-object', '-w', '--stdin', inp=body.encode()).decode().strip(); base = gitx(UP, 'ls-tree', '-r', commit[N1]).decode().strip().split('\n')
    new = '\n'.join(base + [f'100644 blob {h}\tdata/universe/daily/{extra_day}.csv']) + '\n'; idx = X / 'idx'; e2 = dict(GENV, GIT_INDEX_FILE=str(idx), GIT_COMMITTER_DATE=f'{nxt(N1)}T00:30:00Z', GIT_AUTHOR_DATE=f'{nxt(N1)}T00:30:00Z')
    gitx(UP, 'read-tree', '--empty', env=e2); gitx(UP, 'update-index', '--index-info', inp=new.encode(), env=e2); t = gitx(UP, 'write-tree', env=e2).decode().strip(); idx.unlink()
    return gitx(UP, 'commit-tree', t, '-m', 'extra', env=e2).decode().strip()
cx = commit_with_extra(N, sat); r7 = dict(extra_trading_day=sat)
F = X / 'fw_r7'; shutil.copytree(B, F); assert day(F, N).returncode == 0
r7['day_N1_with_extra_saturday_upstream'] = short(day(F, N1, c=cx)); r7['day_saturday_itself'] = short(day(F, sat, c=cx)); r7['N1_pack_exists'] = (F / 'inputs' / N1).exists()
r7['day_N1_with_clean_commit_(evasion_by_older_commit)'] = short(day(F, N1))
r7['next_day_with_commit_containing_saturday'] = short(day(F, N2, c=None))      # 乾淨上游沒有星期六檔 → 應照常
RES['R7'] = r7

# ---------------- R3：0050 事件邊界＋真實事件表
s0 = dict(cum=1.0, prev_close=100.0, last='d0', pending=[])
def t(ev, close=99.0):
    try:
        r = fwd_events.e50_step(s0, 'd1', close, [ev]); return 'accepted ' + r[0]
    except fwd_events.EventError:
        return 'refused'
    except Exception as e:                                   # noqa: BLE001
        return 'crash ' + type(e).__name__
nan = float('nan')
r3 = {'div_eq_prev': t(('息', 100.0, 0.0, 100.0, 'd1')), 'div_gt_prev': t(('息', 100.0, -1.0, 101.0, 'd1')), 'div_negative': t(('息', 100.0, 101.0, -1.0, 'd1')), 'div_zero': t(('息', 100.0, 100.0, 0.0, 'd1')),
      'div_nan': t(('息', 100.0, 98.0, nan, 'd1')), 'div_normal': t(('息', 100.0, 98.0, 2.0, 'd1')), 'split_1.5': t(('分割', 100.0, 66.6, nan, 'd1'), 66.0), 'split_1.9': t(('分割', 100.0, 52.6, nan, 'd1'), 52.0),
      'split_2.004': t(('分割', 100.0, 49.9, nan, 'd1'), 50.0), 'split_2.001': t(('分割', 100.0, 49.975, nan, 'd1'), 50.0), 'split_exact_4': t(('分割', 100.0, 25.0, nan, 'd1'), 25.5),
      'split_ref_zero': t(('分割', 100.0, 0.0, nan, 'd1'), 25.0), 'split_ref_nan': t(('分割', 100.0, nan, nan, 'd1'), 25.0), 'split_ref_negative': t(('分割', 100.0, -25.0, nan, 'd1'), 25.0),
      'reverse_split_0.25': t(('分割', 25.0, 100.0, nan, 'd1'), 100.0), 'split_huge': t(('分割', 100.0, 1e-9, nan, 'd1'), 1.0)}
s0b = dict(s0, prev_close=0.0); 
try:
    fwd_events.e50_step(s0b, 'd1', 1.0, [('息', 0.0, -1.0, 1.0, 'd1')]); r3['prev_close_zero'] = 'accepted'
except fwd_events.EventError:
    r3['prev_close_zero'] = 'refused'
real = []
for e in rows(R / 'raw/e50_tr_official/etf_0050_events.csv'):
    pc, ref = float(e['prev_close']), float(e['ref_price']); val = float(e['value']) if e['value'] not in ('', 'nan') else nan
    st = dict(cum=1.0, prev_close=pc, last='x', pending=[])
    try:
        _, _, er = fwd_events.e50_step(st, e['date'], ref, [(e['kind'], pc, ref, val, e['date'])]); ok = er['factor'] == e['factor']
        real.append(dict(date=e['date'], kind=e['kind'], accepted=True, factor_repr_same_as_registered=ok, ratio_rel_dev=(abs(pc / ref - round(pc / ref)) / round(pc / ref) if e['kind'] == '分割' else None)))
    except fwd_events.EventError as x:
        real.append(dict(date=e['date'], kind=e['kind'], accepted=False, why=str(x)[:80]))
r3['real_events'] = dict(n=len(real), n_accepted=sum(x['accepted'] for x in real), n_factor_same=sum(1 for x in real if x.get('factor_repr_same_as_registered')),
                         splits=[x for x in real if x['kind'] == '分割'], not_ok=[x for x in real if not (x['accepted'] and x.get('factor_repr_same_as_registered'))], SPLIT_TOL=fwd_events.SPLIT_TOL)
RES['R3'] = r3
import re
(HERE / 'r1r7_adversarial_output.json').write_text(re.sub(r'/tmp/[^"\s]*scratchpad[^"\s/]*', '<暫存根目錄>', json.dumps(RES, ensure_ascii=False, indent=1)) + '\n', encoding='utf-8')
print(json.dumps(RES, ensure_ascii=False, indent=0))
