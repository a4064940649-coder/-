#!/usr/bin/env python3
"""MON（D-240 K3）：利率包夾在封存鏈中段時，封存工具、組裝工具、進入點、前綴檢查、對照序列是否照常。只用合成資料（test_phase2 留下的合成上游）。
用法：python3 -I -B k3_midchain_check.py <S>   （<S>/tp2 須已存在）"""
import sys, os, csv, json, gzip, shutil, hashlib, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent; GC = HERE.parent / 'gov07_confirm'
S = Path(sys.argv[1]); T = S / 'tp2'; X = S / 'k3'
if X.exists():
    shutil.rmtree(X)
X.mkdir()
PY = [sys.executable, '-I', '-B']; AR, FI, FE, FB, FP = (GC / f for f in ('fwd_archive.py', 'fwd_inputs.py', 'forward_entry.py', 'fwd_bench.py', 'fwd_prefix.py'))
UP, SRC = T / 'up' / 'upstream', T / 'up' / 'init_src'
sh = lambda *c: subprocess.run([str(x) for x in c], capture_output=True, text=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))
commit = {r['date']: r['commit'] for r in rows(T / 'up' / 'commits.csv')}
cal = [x for x in (T / 'up' / 'calendar_full.csv').read_text().split('\n')[1:] if x]; days = [d for d in cal if '2026-12-31' < d <= '2027-03-10']; nxt = lambda d: min(x for x in cal if x > d)
RES = {}
def init(F):
    r = sh(*PY, AR, 'init', '--forward', F, '--upstream', UP, '--commit', commit['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv', '--twt49u-dir', SRC / 'twt49u',
           '--reduce-csv', SRC / 'reduce.csv', '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50', '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z'); assert r.returncode == 0, r.stdout
def yearcal(F):
    TWJ, TPJ = SRC / 'holiday' / 'twse_holidaySchedule_2027.json', SRC / 'holiday' / 'tpex_tradingDate_2027.json'
    pv = json.loads(sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--preview').stdout); (F / 'receipts').mkdir(parents=True, exist_ok=True)
    (F / 'receipts' / 'year_2027.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='year_calendar', date='2027', evidence_sha256=pv['scheduled_sha256'])))
    r = sh(*PY, AR, 'yearcal', '--forward', F, '--year', '2027', '--twse', TWJ, '--tpex', TPJ, '--receipt', 'year_2027.json', '--now', '2027-01-01T02:00:00Z'); assert r.returncode == 0, r.stdout
def day(F, d, c=None):
    return sh(*PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', c or commit[d], '--now', f'{nxt(d)}T01:30:00Z', '--test-completeness-min', '0.97')
def rate(F, M, hi, now, val=1.7, fix=None):
    f = X / f'rate_{M}_{now[:10]}.csv.gz'
    f.write_bytes(gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},{(fix or {}).get((y, m), val):.3f}\n' for y in range(2024, 2028) for m in range(1, 13) if (y, m) <= hi)).encode(), mtime=0))
    (F / 'receipts').mkdir(parents=True, exist_ok=True); (F / 'receipts' / f'rate_{M}.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='rate', date=M, evidence_sha256=sha(f))))
    r = sh(*PY, AR, 'rate', '--forward', F, '--month', M, '--file', f, '--receipt', f'rate_{M}.json', '--now', now); return dict(rc=r.returncode, out=r.stdout.strip()[-110:])
def verify(F, upto=None):
    r = sh(*PY, AR, 'verify', '--forward', F, *(('--upto', upto) if upto else ()))
    try:
        j = json.loads(r.stdout); return dict(rc=r.returncode, n_packs=j['n_packs'], upto=j['upto'], next_due=j['next_due_day'], held=j['held_days'])
    except ValueError:
        return dict(rc=r.returncode, out=r.stdout.strip()[-150:])
def run(F, end, tag):
    w = X / f'work_{tag}'; r = sh(*PY, FI, '--pack', F, '--end', end, '--work', w, '--init-repo', UP); res = dict(assemble_rc=r.returncode, assemble_out=r.stdout.strip()[-80:])
    if r.returncode == 0:
        o = X / f'out_{tag}'; r = sh(*PY, FE, '--end', end, '--inputs', w, '--out', o, '--cache', X / f'cache_{tag}', '--start', '2027-01-28', '--rev-mode', 'single'); res.update(entry_rc=r.returncode, entry_out=r.stdout.strip()[:40])
        a = json.loads((w / 'ASSEMBLY.json').read_text()); res.update(n_packs=a['n_packs'], chain_kinds=sorted({n[:6] if n.startswith('_') else 'day' for n, _ in a['chain']}))
    return res, w, (X / f'out_{tag}')
# ---- 對照：沒有利率包的鏈
A = X / 'fw_plain'; init(A); yearcal(A)
for d in days:
    assert day(A, d).returncode == 0, d
ra, wa, oa = run(A, days[-1], 'plain'); RES['plain'] = dict(ra, verify=verify(A))
# ---- 利率包夾在中段：基準包之後年度檔之前一包、每日包之間兩包、缺日暫收期間一包、鏈尾一包
Bf = X / 'fw_mid'; init(Bf); steps = {}
steps['rate_2026-12_before_yearcal'] = rate(Bf, '2026-12', (2026, 11), '2027-01-01T01:40:00Z'); yearcal(Bf)
k1, k2, k3 = 6, 20, 30
for i, d in enumerate(days):
    if i == k1:
        steps['rate_2027-01_between_days'] = rate(Bf, '2027-01', (2026, 12), f'{d}T05:00:00Z')
        steps['rate_2027-01_again'] = rate(Bf, '2027-01', (2026, 12), f'{d}T05:10:00Z'); steps['rate_skip_to_2027-03'] = rate(Bf, '2027-03', (2027, 2), f'{d}T05:20:00Z')
    if i == k2:                                              # 缺日（當時上游沒有檔）→ 下一日暫收 → 此時封利率包（修正了 2026-10 的值）→ 補上缺日 → 暫收日自動封存
        steps['day_missing'] = day(Bf, d, c=commit[days[i - 1]]).returncode; steps['next_day_held'] = day(Bf, days[i + 1]).returncode
        steps['rate_2027-02_while_held'] = rate(Bf, '2027-02', (2027, 1), f'{days[i + 1]}T05:00:00Z', fix={(2026, 10): 9.0}); steps['verify_while_held'] = verify(Bf)
        r = day(Bf, d); steps['missing_day_supplied'] = dict(rc=r.returncode, drained='from held' in r.stdout); continue
    if i == k2 + 1:
        continue
    assert day(Bf, d).returncode == 0, (d, i)
steps['rate_2027-03_at_tail'] = rate(Bf, '2027-03', (2027, 2), f'{nxt(days[-1])}T05:00:00Z')
RES['mid_steps'] = steps; RES['mid_verify'] = verify(Bf); RES['mid_verify_upto'] = verify(Bf, days[k1 + 2])
ch = [l.split(',')[0] for l in (Bf / 'INPUT_LOG.csv').read_text().split('\n')[1:] if l]; order = list(dict.fromkeys(ch)); RES['mid_rate_positions_in_chain'] = {n: order.index(n) for n in order if n.startswith('_rate_')} | {'n_packs': len(order)}
rb, wb, ob = run(Bf, days[-1], 'mid'); RES['mid'] = rb
if rb.get('entry_rc') == 0 and ra.get('entry_rc') == 0:
    RES['entry_outputs_identical_with_and_without_rate_packs'] = {f: sha(oa / f) == sha(ob / f) for f in ('nav.csv', 'trades.csv', 'signals.json', 'l1.csv', 'fills.csv', 'state.csv')}
    aa, bb = json.loads((wa / 'ASSEMBLY.json').read_text()), json.loads((wb / 'ASSEMBLY.json').read_text()); RES['assembled_data_identical'] = aa['files'] == bb['files'] and aa['git_tree'] == bb['git_tree']
    e1 = days[k2 + 3]; r1, w1, o1 = run(Bf, e1, 'mid_early'); RES['mid_early'] = r1
    r = sh(*PY, FP, 'surge', '--prev', o1, '--cur', ob, '--prev-assembly', w1 / 'ASSEMBLY.json', '--cur-assembly', wb / 'ASSEMBLY.json', '--cur-inputs', wb, '--log', X / 'PL.csv', '--detail', X / 'pd.json')
    RES['prefix_across_rate_packs'] = r.stdout.strip().split()[-1] if r.stdout.split() else r.stderr[-80:]
# ---- 對照序列：正式旗標的組裝＋登記的參數檔＋鏈上利率包（合成資料）
(X / 'sigma.json').write_text(json.dumps(dict(sigma_star=0.2)))
r = sh(*PY, FB, '--end', days[-1], '--out', X / 'bench_mid', '--sigma-star-file', X / 'sigma.json', '--inputs', wb, '--forward', Bf, '--deny', ob)
RES['bench_with_chain_rates'] = dict(rc=r.returncode, out=r.stdout.strip()[:120])
if (X / 'bench_mid' / 'BENCH_ENV.json').is_file():
    e = json.loads((X / 'bench_mid' / 'BENCH_ENV.json').read_text()); RES['bench_env'] = dict(rate_mode=e.get('rate_mode'), sources=[x[0] for x in e.get('rate_sources') or []], revisions=e.get('rate_revisions_disclosed'))
r = sh(*PY, FB, '--end', days[-1], '--out', X / 'bench_plain', '--sigma-star-file', X / 'sigma.json', '--inputs', wa, '--forward', A, '--deny', oa); RES['bench_no_rate_packs_on_chain'] = dict(rc=r.returncode, out=r.stdout.strip()[:120])
(HERE / 'k3_midchain_check_output.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1).replace(str(S), '<暫存根目錄>') + '\n', encoding='utf-8')
print(json.dumps(RES, ensure_ascii=False, indent=0))
