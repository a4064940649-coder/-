#!/usr/bin/env python3
"""確認題基準輸入包試建與利率封包演練（真實輸入；佇列「確認題稽核前缺件」）。不連網、不跑引擎、不算對照序列、不印股價或淨值。
輸入一律先複製到名稱中性的 <DRY>/src 再建包；基準包標 synthetic＝true（試作，不得當正式包）；收件檔是演練用的，標 trial。
用法：python3 -I -B rehearse_real_init.py <全新的試作資料夾> <上游倉庫> <加權指數檔> <到 2026-12-11 的開市日檔> <有完整日 K 的倉庫>；任一步不如預期即停（結束碼 1）。"""
import csv, filecmp, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
RS = Path(__file__).resolve().parents[3]; DRY, UP = Path(sys.argv[1]), Path(sys.argv[2]); DRY.mkdir(parents=True); SRC, F = DRY / 'src', DRY / 'forward'
G, OPS = RS / 'agents/gov07_confirm', RS / 'agents/data_ops'; PY = [sys.executable, '-I', '-B']; AR = G / 'fwd_archive.py'; END = '2026-12-11'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(step, *c, ok=0):
    t = time.time(); so, se = DRY / 'o.txt', DRY / 'e.txt'
    with open(so, 'w') as o, open(se, 'w') as e:
        p = subprocess.Popen([str(x) for x in c], stdout=o, stderr=e, cwd=RS); _, st, ru = os.wait4(p.pid, 0); p.returncode = os.waitstatus_to_exitcode(st)
    rc = p.returncode; print(f'{step}\t結束碼 {rc}\t{time.time() - t:.1f} 秒\t{ru.ru_maxrss / 1024:.0f} MB', flush=True)
    if rc != ok: print(so.read_text()[-500:], se.read_text()[-900:]); raise SystemExit(1)
    return so.read_text() + (se.read_text() if ok else '')
def receipt(folder, name, **kw): f = folder / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', trial=True, **kw)))
# ---- 1 複製輸入
twii = Path(sys.argv[3]); SRC.mkdir(); pairs = [(twii, SRC / 'taiex_twii.csv'), (RS / 'raw/twse_reduce/twse_reduce_events.csv', SRC / 'twse_reduce_events.csv')]
for d, n in (('raw/twt49u/twse-exright', 'twse-exright'), ('raw/rev_deadline_exceptions', 'rev_deadline'), ('raw/e50_tr_official', 'e50')): pairs += [(p, SRC / n / p.relative_to(RS / d)) for p in sorted((RS / d).rglob('*')) if p.is_file()]
for y in ('2026', '2027'): pairs += [(RS / f'raw/official/twse_holiday/20261207/twse_holidaySchedule_{y}.json', SRC / f'twse_{y}.json'), (RS / f'raw/official/tpex_holiday/20261207/tpex_tradingDate_{y}.json', SRC / f'tpex_{y}.json')]
pairs.append((RS / 'raw/official/cbc_a13rate/20261223/A13Rate.csv', SRC / 'A13Rate_raw.csv'))
for a, b in pairs: b.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(a, b); assert sha(a) == sha(b)
git = lambda *a: subprocess.run(['git', '-C', str(UP), '-c', 'gc.auto=0', *a], check=True, capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH='1')).stdout.decode()
C = git('rev-parse', 'HEAD').strip(); days = [x[-14:-4] for x in git('ls-tree', '--name-only', C, 'data/universe/daily/').split('\n') if x.endswith('.csv')]
# 開市日檔：日 K 有檔的那幾年須與日 K 檔名逐日相同
old = [x for x in (SRC / 'e50/etf_0050_tr.csv').read_text().split('\n')[1:] if x]; assert old[-1][:10] == END
tail = [d for d in days if d <= END]; print(f'複製 {len(pairs)} 檔，雜湊全部相同；上游提交 {C[:12]}；日 K 到 {days[-1]}')
CAL = Path(sys.argv[4]); shutil.copyfile(CAL, SRC / 'calendar.csv'); cal = [x for x in CAL.read_text().split('\n')[1:] if x]; assert cal[-1] == END and [d for d in cal if d >= tail[0]] == tail
# ---- 2 營收基準檔、3 基準包
run('營收基準檔試建', *PY, OPS / 'rev_base/build_rev_base.py', '--upstream', UP, '--out', DRY / 'revbase', '--trial', '--last', '2026-11', '--cutoff', '2026-12-26T22:00+08:00')
run('建基準包', *PY, AR, 'init', '--forward', F, '--upstream', UP, '--commit', C, '--init-end', END, '--calendar', SRC / 'calendar.csv', '--twt49u-dir', SRC / 'twse-exright', '--reduce-csv', SRC / 'twse_reduce_events.csv',
    '--deadline-dir', SRC / 'rev_deadline', '--e50-dir', SRC / 'e50', '--twii', SRC / 'taiex_twii.csv', '--rev-base', DRY / 'revbase/REV_BASE.csv', '--synthetic')
n = sum(1 for _ in open(F / 'inputs/_init/twt49u.csv')) - 1; print(f'除權息 {n} 列、營收基準檔 {sha(F / "inputs/_init/REV_BASE.csv")[:12]}'); assert n >= 12689
PUSH = [*PY, OPS / 'fwd_backup/fwd_backup.py', 'pushlist', '--forward', F, '--path-ok', DRY]
run('推送檢查（基準包）', *PUSH)
# ---- 4 年度檔
yc = lambda y: [*PY, AR, 'yearcal', '--forward', F, '--year', y, '--twse', SRC / f'twse_{y}.json', '--tpex', SRC / f'tpex_{y}.json']
for y in ('2026', '2027'):
    pv = json.loads(run(f'年度檔預覽 {y}', *yc(y), '--preview')); receipt(F, f'year_{y}.json', kind='year_calendar', date=y, evidence_sha256=pv['scheduled_sha256']); run(f'年度檔封存 {y}', *yc(y), '--receipt', f'year_{y}.json')
# ---- 5 真實利率檔
R12, R01 = DRY / 'A13Rate_2026-12.csv.gz', DRY / 'A13Rate_2027-01.csv.gz'
def rate(folder, step, M, f, ok=0): receipt(folder, f'rate_{M}.json', kind='rate', date=M, evidence_sha256=sha(f)); return run(step, *PY, AR, 'rate', '--forward', folder, '--month', M, '--file', f, '--receipt', f'rate_{M}.json', ok=ok)
info = json.loads(run('利率轉檔 2026-12（真實）', *PY, OPS / 'rate_convert.py', SRC / 'A13Rate_raw.csv', R12, '--month', '2026-12')); print('各銀行最新月', info['last_month_by_bank'])
run('利率轉檔 2027-01（真實，應停 4）', *PY, OPS / 'rate_convert.py', SRC / 'A13Rate_raw.csv', R01, '--month', '2027-01', ok=4); assert not R01.exists()
rate(F, '利率封包 2026-12（真實）', '2026-12', R12); assert '2026-11' in rate(F, '利率封包 2027-01（同一檔，應拒 2）', '2027-01', R12, ok=2); (F / 'receipts/rate_2027-01.json').unlink()
# ---- 6 真實每日包
for d in [x for x in days if x > END]: run(f'每日封存 {d}', *PY, AR, 'day', '--forward', F, '--upstream', UP, '--date', d, '--commit', C)
L = [x for x in days if x > END][-1]; v = json.loads(run('核鏈', *PY, AR, 'verify', '--forward', F)); print('包數', v['n_packs'], '止日', v['upto']); assert v['upto'] == L
run('推送檢查（全部）', *PUSH); run(f'組裝到 {L}', *PY, G / 'fwd_inputs.py', '--pack', F, '--end', L, '--work', DRY / 'work', '--init-repo', sys.argv[5])
# ---- 7 複本：補一列合成的土地銀行 2026-12，走完登記前要封的標籤 2027-01
Z = DRY / 'copy'; shutil.copytree(F, Z); raw = (SRC / 'A13Rate_raw.csv').read_bytes(); lines = raw.decode('utf-8-sig').rstrip('\r\n').split('\r\n'); k = max(i for i, x in enumerate(lines) if x.startswith('土地銀行,'))
lines.insert(k + 1, lines[k].replace(',11511,', ',11512,', 1)); syn = DRY / 'A13Rate_synthetic_raw.csv'; syn.write_bytes(('\ufeff' + '\r\n'.join(lines) + '\r\n').encode('utf-8'))
info = json.loads(run('利率轉檔 2027-01（合成補一列）', *PY, OPS / 'rate_convert.py', syn, R01, '--month', '2027-01', '--prev', R12)); assert info['added'] == ['土地銀行 2026-12'] and not info['removed'] and not info['revised_months']
rate(Z, '利率封包 2027-01（複本）', '2027-01', R01); run('核鏈（複本）', *PY, AR, 'verify', '--forward', Z)
sys.path.insert(0, str(G)); import types, fwd_bench                                                                    # noqa: E402  只取讀利率的函式，不算對照序列
bl = types.ModuleType('bl'); bl.__file__ = str(fwd_bench.BENCHLIB); exec(compile(fwd_bench.BENCHLIB.read_bytes(), 'benchlib', 'exec'), vars(bl)); r = fwd_bench.sealed_rates(Z, '2027-01', bl.load_rate_monthly)[0]
raw_land = {f'{int(x[1]) // 100 + 1911}-{int(x[1]) % 100:02d}': float(x[15]) / 100 for x in csv.reader(lines[1:]) if x[0] == '土地銀行' and x[15]}; assert set(r) == set(raw_land) and all(abs(r[m] - raw_land[m]) < 1e-12 for m in r)
print(f'封存鏈讀回的土地銀行利率 {len(r)} 個月，與原始檔逐月相同，{min(r)}～{max(r)}'); (DRY / 'o.txt').unlink(); (DRY / 'e.txt').unlink(); print('全部走完')
