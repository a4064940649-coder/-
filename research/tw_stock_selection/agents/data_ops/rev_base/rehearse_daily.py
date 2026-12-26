#!/usr/bin/env python3
"""確認題每日作業連走演練（合成資料；依稽核部 MON_REV_BASE_PROGRAM.txt 第五節、D-442 ⑤）。
照 gov07_confirm/RUNBOOK_FORWARD.txt 第一節的順序：同步 → 每日封存 → 訊號日營收快照 → 每月利率封包 → 組裝 → 進入點 → 封輸出 → 前綴檢查 → 對照序列 → 對照序列前綴檢查 → 核鏈。
只用合成資料（synth_gen.py、synth_upstream.py），不讀真實輸入、不連網；收件檔也是合成的，只放在合成資料夾。只印結束碼與耗時，不印淨值。
用法：python3 -I -B rehearse_daily.py <全新的暫存資料夾> ；任何一步結束碼不如預期就停，結束碼 1。"""
import csv, gzip, hashlib, json, resource, subprocess, sys, time
from pathlib import Path
G = Path(__file__).resolve().parents[2] / 'gov07_confirm'; sys.path.insert(0, str(G)); import fwd_inputs, fwd_revenue        # noqa: E402
S = Path(sys.argv[1]); S.mkdir(parents=True); PY = [sys.executable, '-I', '-B']; AR = G / 'fwd_archive.py'; LOG = []
FULL = ('2027-02-12', '2027-02-17', '2027-03-02', '2027-03-03')                       # 這幾天整套走完；其餘開市日只封存
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(); jl = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))
rows = lambda p: list(csv.DictReader(open(p, encoding='utf-8', newline='')))
git = lambda *a: subprocess.run(['git', *map(str, a)], check=True, capture_output=True, env=dict(fwd_inputs.GIT_ENV)).stdout.decode().strip()
def run(day, step, *cmd, ok=0):
    t = time.time(); r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True); LOG.append((day, step, r.returncode, time.time() - t))
    if day in FULL or step != '每日封存' or r.returncode != ok: print(f'{day}\t{step}\t結束碼 {r.returncode}\t{LOG[-1][3]:.1f} 秒', flush=True)
    if r.returncode != ok: print(r.stdout[-600:], r.stderr[-900:]); raise SystemExit(1)
    return r.stdout
def receipt(name, **kw): f = F / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', **kw)))
F, UPD = S / 'forward', S / 'up'
run('準備', '產生合成資料', *PY, G / 'synth_gen.py', '--out', S / 'pack'); run('準備', '產生合成上游', *PY, G / 'synth_upstream.py', '--pack', S / 'pack', '--out', UPD)
SRC = UPD / 'init_src'; C = {r['date']: r['commit'] for r in rows(UPD / 'commits.csv')}; cal = [x for x in (UPD / 'calendar_full.csv').read_text().split('\n')[1:] if x]
O, R = S / 'origin.git', S / 'clone'; git('clone', '-q', '--bare', UPD / 'upstream', O)
def tip(d): git('-C', O, 'update-ref', 'refs/heads/main', C[d]); git('-C', O, 'symbolic-ref', 'HEAD', 'refs/heads/main')      # 把遠端推進到那一天晚上
tip('2026-12-31'); git('clone', '-q', '--single-branch', '-b', 'main', f'file://{O}', R)
run('準備', '建基準包', *PY, AR, 'init', '--forward', F, '--upstream', R, '--commit', C['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv', '--twt49u-dir', SRC / 'twt49u',
    '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50', '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z')
yc = [*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', SRC / 'holiday/twse_holidaySchedule_2027.json', '--tpex', SRC / 'holiday/tpex_tradingDate_2027.json', '--now', '2027-01-01T02:00:00Z']
pv = json.loads(run('準備', '年度檔預覽', *yc, '--preview')); receipt('year_2027.json', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256']); run('準備', '年度檔封存', *yc, '--receipt', 'year_2027.json')
(S / 'sigma.json').write_text(json.dumps(dict(sigma_star=0.2)))
ext = {r['rev_month']: r['actual_deadline'] for r in rows(SRC / 'deadline/deadline_exceptions.csv') if r['apply'].strip() == '1'}
SIG = {fwd_revenue.signal_day(cal, m, ext): m for m in ('2027-01', '2027-02')}; prev = pb = None; sealed = []
def rate(d, M):
    y, m = int(M[:4]), int(M[5:]); last = f'{y - (m == 1):04d}-{(m - 2) % 12 + 1:02d}'; ks = [f'{y:04d}-{m:02d}' for y in range(2014, 2028) for m in range(1, 13) if f'{y:04d}-{m:02d}' <= last]
    f = S / f'A13Rate_{M}.csv.gz'; f.write_bytes(gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{int(k[:4]) - 1911}{k[5:]},1.700\n' for k in ks)).encode(), mtime=0))
    receipt(f'rate_{M}.json', kind='rate', date=M, evidence_sha256=sha(f)); run(d, f'利率封包 {M}', *PY, AR, 'rate', '--forward', F, '--month', M, '--file', f, '--receipt', f'rate_{M}.json', '--now', f'{d}T01:00:00Z'); sealed.append(M)
for d in [x for x in cal if '2026-12-31' < x <= FULL[-1]]:
    n = cal[cal.index(d) + 1]; tip(d)
    if d in SIG:
        c = run(d, '訊號日同步', *PY, AR, 'sync', '--upstream', R, '--forward', F, '--now', f'{d}T14:10:00Z').split()[1]
        run(d, f'營收快照 {SIG[d]}', *PY, AR, 'revsnap', '--forward', F, '--upstream', R, '--month', SIG[d], '--signal-day', d, '--commit', c, '--now', f'{d}T14:10:00Z')
    if d[:7] not in sealed: rate(d, d[:7])                                              # 每月第一個開市日封當月的利率包（內含到上個月）
    c = C[d]
    if d in FULL: c = run(d, '同步', *PY, AR, 'sync', '--upstream', R, '--forward', F, '--now', f'{n}T01:30:00Z').split()[1]; assert c == C[d], '同步到的提交不是當天的'
    else: git('-C', R, 'fetch', '-q', '--no-tags', 'origin')
    run(d, '每日封存', *PY, AR, 'day', '--forward', F, '--upstream', R, '--date', d, '--commit', c, '--now', f'{n}T01:30:00Z', '--test-completeness-min', '0.97')
    if d not in FULL: continue
    w, o, b = S / f'work_{d}', S / f'out_{d}', S / f'bench_{d}'
    run(d, '組裝', *PY, G / 'fwd_inputs.py', '--pack', F, '--end', d, '--work', w, '--init-repo', R)
    run(d, '進入點', *PY, G / 'forward_entry.py', '--end', d, '--inputs', w, '--out', o, '--cache', S / f'cache_{d}')
    run(d, '封輸出', *PY, AR, 'seal', '--forward', F, '--date', d, '--outputs', o, '--assembly', w / 'ASSEMBLY.json', '--now', f'{n}T02:00:00Z')
    if prev: print('\t' + run(d, '前綴檢查', *PY, G / 'fwd_prefix.py', 'surge', '--prev', prev[1], '--cur', o, '--prev-assembly', prev[0] / 'ASSEMBLY.json', '--cur-assembly', w / 'ASSEMBLY.json', '--cur-inputs', w, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_{d}.json', '--forward', F).split()[-1])
    prev = (w, o)
    run(d, '對照序列', *PY, G / 'fwd_bench.py', '--end', d, '--out', b, '--sigma-star-file', S / 'sigma.json', '--inputs', w, '--forward', F)
    if pb: print('\t' + run(d, '對照序列前綴檢查', *PY, G / 'fwd_prefix.py', 'bench', '--prev', pb, '--cur', b, '--log', S / 'PREFIX_LOG.csv', '--detail', S / f'prefix_bench_{d}.json').split()[-1])
    pb = b
v = json.loads(run('收尾', '核鏈', *PY, AR, 'verify', '--forward', F)); s = rows(F / 'SEALED_LOG.csv')
assert [x[0] for x in LOG if x[1] == '每日封存'] == [x for x in cal if '2026-12-31' < x <= FULL[-1]] and len(s) == len(FULL) and sealed == ['2027-01', '2027-02', '2027-03'] and v['head_manifest_sha256']
t = [x[3] for x in LOG if x[1] == '每日封存']; print(f'每日封存 {len(t)} 天，平均 {sum(t) / len(t):.2f} 秒；全部 {sum(x[3] for x in LOG):.0f} 秒；子程式記憶體峰值 {resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024:.0f} MB；全部走完')
