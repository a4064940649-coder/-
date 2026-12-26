#!/usr/bin/env python3
"""build_rev_base.py 的測試（合成上游，放在暫存資料夾）。用法：python3 -I -B test_build_rev_base.py"""
import importlib.util, json, os, subprocess, tempfile, traceback
from pathlib import Path
P = Path(__file__).resolve().parent / 'build_rev_base.py'
s = importlib.util.spec_from_file_location('brb', P); B = importlib.util.module_from_spec(s); s.loader.exec_module(B); REAL = (B.BASE, B.BASE_SHA)
W = Path(tempfile.mkdtemp(prefix='revbase_')); N = 40; n_ = [0]; CUT = '2027-01-19T22:00:00+08:00'; NOW = '2027-01-19T14:05:00Z'
BASE_TXT = 'month,market,code,name,revenue_k_twd\n' + ''.join(f'{m}-01,{"sii" if i < 30 else "otc"},{1000 + i},名{i},{100.0 + i}\n' for m in ('2026-08', '2026-09') for i in range(N))
def setbase(t=BASE_TXT, good=True):
    f = W / f'base{n_[0]}.csv'; n_[0] += 1; f.write_text(t, encoding='utf-8', newline=''); B.BASE = f; B.BASE_SHA = B.sha(f.read_bytes()) if good else B.BASE_SHA
class Up:
    def __init__(s): s.d = W / f'up{n_[0]}'; n_[0] += 1; s.d.mkdir(); s.g('init', '-q', '-b', 'main'); s.g('config', 'user.name', 't'); s.g('config', 'user.email', 't@example.invalid')
    def g(s, *a, t=None):
        e = dict(os.environ); e.update({'GIT_AUTHOR_DATE': t, 'GIT_COMMITTER_DATE': t} if t else {}); return subprocess.run(['git', '-C', str(s.d), *a], check=True, capture_output=True, env=e).stdout.decode().strip()
    def w(s, p, t): f = s.d / p; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(t, encoding='utf-8')
    def seen(s, m, stamp, rows): s.w(f'data/meta/revenue_seen/{m}/{stamp}.csv', 'stock_id,market,part,revenue\n' + ''.join(f'{c},{k},{p},{v}\n' for c, k, p, v in rows))
    def hist(s, m, k, rows): s.w(f'data/mops/revenue_hist/{m}_{k}.csv', 'stock_id,當月營收\n' + ''.join(f'{c},{v}\n' for c, v in rows))
    def ci(s, t): s.g('add', '-A'); s.g('commit', '-q', '--allow-empty', '-m', 'x', t=t); return s.g('rev-parse', 'HEAD')
STD = lambda n=N: [(1000 + i, 'twse' if i < 30 else 'tpex', 0, 200 + i) for i in range(n)]
def std(skip=(), n12=N, extra=()):
    u = Up()
    for m, st in (('2026-10', '2026-11-10T200000'), ('2026-11', '2026-12-10T200000'), ('2026-12', '2027-01-11T200000')):
        if m not in skip: u.seen(m, st, STD(n12 if m == '2026-12' else N) + [x[1:] for x in extra if x[0] == m]); u.hist(m, 'twse', [(c, v) for c, k, _, v in STD(n12 if m == '2026-12' else N) if k == 'twse'])
    return u
def go(u, out=None, **k):
    out = out or W / f'out{n_[0]}'; n_[0] += 1; k.setdefault('trial', True); k.setdefault('now', NOW); k.setdefault('cutoff', CUT); return out, B.build(u.d, out, **k)
def stops(code, fn, word):
    try: fn()
    except Exception as e:
        assert getattr(e, 'code', None) == code and word in str(e), (code, word, repr(e)); return
    raise AssertionError('應該停而沒停：' + word)
rows = lambda o: [l.split(',') for l in (o / 'REV_BASE.csv').read_text(encoding='utf-8').split('\n')[1:] if l]
def t01_prefix_and_format():
    setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00'); o, m = go(u); b = (o / 'REV_BASE.csv').read_bytes()
    assert b.startswith(BASE_TXT.encode()) and m['rev_base_sha256'] == B.sha(b) and m['n_by_month'] == {'2026-10': N, '2026-11': N, '2026-12': N}; r = rows(o)[2 * N:]
    assert r[0] == ['2026-10-01', 'sii', '1000', '', '200.0'] and len(r) == 3 * N and r == sorted(r, key=lambda x: (x[0], x[1] != 'sii', x[2])) and m['trial'] is True
def t02_base_changed(): setbase(); std().ci('2027-01-19T20:00:00+08:00'); B.BASE.write_text(BASE_TXT.replace('100.0', '100.1', 1), encoding='utf-8'); u = std(); u.ci('2027-01-19T20:00:00+08:00'); stops(2, lambda: go(u), '雜湊')
def t03_first_seen_not_correction():
    setbase(); u = std(); u.hist('2026-11', 'twse', [(1000, 999)] + [(1000 + i, 200 + i) for i in range(1, 30)]); u.seen('2026-11', '2026-12-12T200000', [(1001, 'twse', 0, 888)]); u.ci('2027-01-19T20:00:00+08:00'); o, m = go(u)
    v = {(x[0], x[2]): x[4] for x in rows(o)}; assert v[('2026-11-01', '1000')] == '200.0' and v[('2026-11-01', '1001')] == '201.0' and {x['code'] for x in m['corrections_not_used']} >= {'1000'}, m['corrections_not_used']
def t04_excluded():
    setbase(); u = std(extra=[('2026-12', 1600, 'twse', 1, 5), ('2026-12', 1601, 'twse', '', 5)]); u.hist('2026-12', 'tpex', [(1700, 7)]); u.ci('2027-01-19T20:00:00+08:00'); o, m = go(u)
    assert not {'1600', '1601', '1700'} & {x[2] for x in rows(o)} and m['n_part_not0'] == {'2026-12': 2} and m['only_in_summary_table'] == {'2026-12': ['otc:1700']}, m
def t05_commit_rule():
    setbase(); u = std(n12=N - 1); a = u.ci('2027-01-19T22:00:00+08:00'); u.seen('2026-12', '2027-01-19T215959', [(1039, 'tpex', 0, 1)]); u.ci('2027-01-19T22:00:01+08:00'); o, m = go(u)
    assert m['upstream_commit'] == a and m['n_by_month']['2026-12'] == N - 1 and m['next_upstream_commit_utc'] == '2027-01-19T14:00:01Z' and m['present_last_month_but_missing'] == [dict(month='2026-12', code='1039')]
def t06_no_commit(): setbase(); u = std(); u.ci('2027-01-20T08:00:00+08:00'); stops(2, lambda: go(u), '歷史太短')
def t07_missing_month(): setbase(); u = std(skip=('2026-11',)); u.ci('2027-01-19T20:00:00+08:00'); stops(4, lambda: go(u), '缺整月')
def t08_two_markets(): setbase(); u = std(extra=[('2026-12', 1000, 'tpex', 0, 5)]); u.ci('2027-01-19T20:00:00+08:00'); stops(4, lambda: go(u), '兩個市場')
def t09_not_number():
    for bad in ('nan', 'inf', 'abc'):
        setbase(); u = std(extra=[('2026-12', 1800, 'twse', 0, bad)]); u.ci('2027-01-19T20:00:00+08:00')
        try: go(u)
        except Exception as e: assert type(e).__name__ in ('Stop', 'RevError', 'ValueError'), repr(e)
        else: raise AssertionError(bad)
def t10_ratio():
    setbase(); u = std(n12=N - 2); u.ci('2027-01-19T20:00:00+08:00'); o = W / 'ratio'; stops(3, lambda: go(u, o), '0.97'); assert not o.exists() and not Path(str(o) + '.building').exists()
def t11_exists(): setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00'); o, _ = go(u); stops(2, lambda: go(u, o), '已存在')
def t12_formal_guards():
    setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00')
    stops(2, lambda: go(u, trial=False), '不得另給'); stops(2, lambda: go(u, trial=False, now=None, last='2026-11'), '不得另給'); stops(2, lambda: go(u, now='2027-01-19T13:59:59Z'), '還沒到')
def t13_base_last(): setbase(BASE_TXT + '2026-10-01,sii,1000,x,1.0\n'); u = std(); u.ci('2027-01-19T20:00:00+08:00'); stops(2, lambda: go(u), '最後一月')
def t14_deterministic(): setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00'); a, b = go(u), go(u); assert a[1]['rev_base_sha256'] == b[1]['rev_base_sha256']
def t15_downstream():
    setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00'); o, _ = go(u); fr = B.load_fr(); u.seen('2027-01', '2027-02-17T200000', STD()); u.ci('2027-02-17T21:00:00+08:00'); L = W / 'fw_ledger'
    fr.ingest(u.d, None, L, '2026-12', '2027-02-17T14:05:00Z'); m = fr.snapshot(L, o / 'REV_BASE.csv', '2027-01', '2027-02-17', W / 'snap', now='2027-02-17T14:06:00Z'); x = (W / 'snap/rev_snap_2027-01.csv').read_bytes()
    assert m['base_last'] == '2026-12' and m['n_current_month'] == N and m['batch_status'] == 'complete' and x.startswith((o / 'REV_BASE.csv').read_bytes())
def t16_program_lock():
    old = B.FR_SHA; B.FR_SHA = '0' * 64
    try: setbase(); u = std(); u.ci('2027-01-19T20:00:00+08:00'); stops(2, lambda: go(u), '鎖定值')
    finally: B.FR_SHA = old
def formal(prep):
    """正式模式：只把程式看到的現在時間換成 2027-01-19 14:05 UTC，抓取用真的 git。prep(本機, 上游) 決定抓取情形；回傳 (輸出, meta)。"""
    setbase(); u = std(n12=N - 1); u.ci('2027-01-18T20:00:00+08:00'); L = W / f'local{n_[0]}'; n_[0] += 1; subprocess.run(['git', 'clone', '-q', str(u.d), str(L)], check=True, capture_output=True)
    u.seen('2026-12', '2027-01-19T200000', [(1039, 'tpex', 0, 1)]); last = u.ci('2027-01-19T20:30:00+08:00'); g = lambda *a: subprocess.run(['git', '-C', str(L), *a], capture_output=True).returncode; prep(g, u)
    f = L / '.git/FETCH_HEAD'; t = B.dt.datetime.fromisoformat('2027-01-19T14:03:00+00:00').timestamp(); f.exists() and os.utime(f, (t, t)); real = B.dt
    class D(real.datetime):
        @classmethod
        def now(c, tz=None): return real.datetime(2027, 1, 19, 14, 5, tzinfo=tz)
    B.dt = type('X', (), dict(datetime=D, timezone=real.timezone)); o = W / f'formal{n_[0]}'; n_[0] += 1
    try: return o, B.build(L, o), last
    finally: B.dt = real
def t17_formal_pulled():
    def p(g, u): assert g('pull', '-q', '--ff-only', 'origin', 'main') == 0
    o, m, last = formal(p); assert m['trial'] is False and m['upstream_commit'] == last and m['n_by_month']['2026-12'] == N
def t18_formal_fetch_failed():
    def p(g, u): os.rename(u.d, str(u.d) + '_gone'); assert g('fetch', '-q', 'origin', 'main') != 0
    stops(2, lambda: formal(p), '成功更新並併入')
def t19_formal_fetched_not_merged():
    def p(g, u): assert g('fetch', '-q', 'origin', 'main') == 0
    stops(2, lambda: formal(p), '成功更新並併入')
def t20_gone_from_base():
    setbase(BASE_TXT + '2026-09-01,sii,1900,x,1.0\n'); u = std(); u.ci('2027-01-19T20:00:00+08:00'); _, m = go(u); assert m['present_last_month_but_missing'] == [dict(month='2026-10', code='1900')], m['present_last_month_but_missing']
ok = bad = 0
for k, f in sorted((k, f) for k, f in globals().items() if k.startswith('t') and k[1:3].isdigit()):
    try: f(); ok += 1; print('過', k)
    except Exception: bad += 1; print('不過', k); traceback.print_exc()
assert B.sha(REAL[0].read_bytes()) == REAL[1]; print(f'{ok} 過、{bad} 不過；真實原檔沒變'); raise SystemExit(bool(bad))
