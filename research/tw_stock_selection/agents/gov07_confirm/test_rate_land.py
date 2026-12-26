#!/usr/bin/env python3
"""D-446 ①②：確認題無風險利率改看土地銀行的測試（治理組 GOV07c_RATE_GAP_OPTIONS.txt 第八節「要特別測」1～4；稽核部 MON_RATE_LAND_CHECK.txt 必改 1）。
封存鏈、日 K 全是合成的；利率用央行官方檔（raw/official/cbc_a13rate/20261223/A13Rate.csv，2026-12-23 抓取）轉檔，後面的月份另加合成值。不印任何淨值。
用法：python3 -I -B test_rate_land.py <全新的暫存資料夾>"""
import csv, gzip, hashlib, io, json, math, re, subprocess, sys, traceback, types
from pathlib import Path
HERE = Path(__file__).resolve().parent; RS = HERE.parents[1]; sys.path.insert(0, str(HERE)); import fwd_archive, fwd_bench, fwd_judge        # noqa: E402
import numpy as np, pandas as pd                                                                                                             # noqa: E402
S = Path(sys.argv[1]); S.mkdir(parents=True); PY = [sys.executable, '-I', '-B']; AR = HERE / 'fwd_archive.py'
REAL = RS / 'raw/official/cbc_a13rate/20261223/A13Rate.csv'; REAL_SHA = '7a0c1a37b14fcfb82b6e4aa3ee77f57e4b2d34f5723d16d3953c5ecac6b256f4'; COL = '定存利率-一年期-機動'
sha = lambda b: hashlib.sha256(b).hexdigest(); LAND, BOT = '土地銀行', '臺灣銀行'
def sh(*c, ok=0):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True); assert r.returncode == ok, (r.returncode, ok, r.stdout[-300:], r.stderr[-500:]); return r.stdout
assert sha(REAL.read_bytes()) == REAL_SHA; ROWS = [(r['銀行'], int(r['年月']), r[COL]) for r in csv.DictReader(io.StringIO(REAL.read_text(encoding='utf-8-sig'))) if (r['年月'] or '').isdigit()]
def gz(extra=(), drop=lambda b, m: False): return gzip.compress((f'銀行,年月,{COL}\n' + ''.join(f'{b},{m},{v}\n' for b, m, v in [x for x in ROWS if not drop(x[0], x[1])] + list(extra))).encode('utf-8'), mtime=0)
rows = lambda p: list(csv.DictReader(open(p, encoding='utf-8', newline='')))
# ---- 合成封存鏈：基準包＋年度檔＋每日包到 2027-02-17，並組裝一次
UPD, F0, END = S / 'up', S / 'f0', '2027-02-17'
sh(*PY, HERE / 'synth_gen.py', '--out', S / 'pack'); sh(*PY, HERE / 'synth_upstream.py', '--pack', S / 'pack', '--out', UPD); SRC, UP = UPD / 'init_src', UPD / 'upstream'
C = {r['date']: r['commit'] for r in rows(UPD / 'commits.csv')}; cal = [x for x in (UPD / 'calendar_full.csv').read_text().split('\n')[1:] if x]
sh(*PY, AR, 'init', '--forward', F0, '--upstream', UP, '--commit', C['2026-12-31'], '--init-end', '2026-12-31', '--calendar', SRC / 'calendar.csv', '--twt49u-dir', SRC / 'twt49u', '--reduce-csv', SRC / 'reduce.csv',
   '--deadline-dir', SRC / 'deadline', '--e50-dir', SRC / 'e50', '--twii', SRC / 'taiex_twii.csv', '--rev-base', SRC / 'REV_BASE.csv', '--synthetic', '--now', '2027-01-01T01:30:00Z')
def receipt(F, name, **kw): f = F / 'receipts' / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', **kw)))
yc = [*PY, AR, 'yearcal', '--forward', F0, '--year', '2027', '--twse', SRC / 'holiday/twse_holidaySchedule_2027.json', '--tpex', SRC / 'holiday/tpex_tradingDate_2027.json', '--now', '2027-01-01T02:00:00Z']
receipt(F0, 'y.json', kind='year_calendar', date='2027', evidence_sha256=json.loads(sh(*yc, '--preview'))['scheduled_sha256']); sh(*yc, '--receipt', 'y.json')
for d in [x for x in cal if '2026-12-31' < x <= END]:
    if d == '2027-02-12': sh(*PY, AR, 'revsnap', '--forward', F0, '--upstream', UP, '--month', '2027-01', '--signal-day', d, '--commit', C[d], '--now', f'{d}T14:10:00Z')
    sh(*PY, AR, 'day', '--forward', F0, '--upstream', UP, '--date', d, '--commit', C[d], '--now', f'{cal[cal.index(d) + 1]}T01:30:00Z', '--test-completeness-min', '0.97')
sh(*PY, HERE / 'fwd_inputs.py', '--pack', F0, '--end', END, '--work', S / 'work', '--init-repo', UP); (S / 'sigma.json').write_text('{"sigma_star": 0.2}')
def chain(name, packs):
    """複製合成鏈後依序封利率包；packs＝[(標籤, 檔案位元組, 預期結束碼, 收件附加欄)]。回傳 (資料夾, 最後一次輸出)。"""
    F = S / name; subprocess.run(['cp', '-a', str(F0), str(F)], check=True); out = ''
    for i, (M, b, ok, kw) in enumerate(packs):
        f = S / f'{name}_{i}.csv.gz'; f.write_bytes(b); receipt(F, f'r{i}.json', kind='rate', date=M, evidence_sha256=sha(b), **kw)
        out = sh(*PY, AR, 'rate', '--forward', F, '--month', M, '--file', f, '--receipt', f'r{i}.json', '--now', '2027-02-18T00:00:00Z', ok=ok)
    return F, out
def bench(F, name, ok=0): return S / name, sh(*PY, HERE / 'fwd_bench.py', '--end', END, '--out', S / name, '--sigma-star-file', S / 'sigma.json', '--inputs', S / 'work', '--forward', F, ok=ok)
def lib(): m = types.ModuleType('bl'); m.__file__ = str(fwd_bench.BENCHLIB); exec(compile(fwd_bench.BENCHLIB.read_bytes(), 'benchlib', 'exec'), vars(m)); return m
X12, X01 = (LAND, 11512, '1.700'), (LAND, 11601, '1.725')                                     # 合成的土地銀行 2026-12、2027-01
OKP = [('2027-01', gz([X12]), 0, {}), ('2027-02', gz([X12, X01]), 0, {})]
def t1_same_code():
    src = {p: (HERE / f'{p}.py').read_text(encoding='utf-8') for p in ('fwd_archive', 'fwd_bench', 'fwd_judge')}
    assert {fwd_archive.RATE_BANK, fwd_bench.RATE_BANK, fwd_judge.RATE_BANK} == {LAND}
    fn = lambda s: re.search(r'^def sealed_rates\(.*?(?=^def )', s, re.M | re.S).group(0); assert fn(src['fwd_bench']) == fn(src['fwd_judge'])
    line = lambda s: re.search(r'^RATE_BANK = .*$', s, re.M).group(0); assert len({line(s) for s in src.values()}) == 1
    for p in ('fwd_bench', 'fwd_judge'): assert all('bank=RATE_BANK' in x for x in re.findall(r'load_rate_monthly\([^)]*\)', src[p])) and 'load(f, bank=RATE_BANK)' in src[p], p
    assert sha((RS / 'benchmark/benchlib_v14.py').read_bytes()) == fwd_bench.BENCHLIB_SHA256; return '取值段逐字相同、三支同一家、呼叫都帶銀行參數、benchlib 沒動'
def t2_real_file():
    F, _ = chain('real', [('2026-12', gz(), 0, {})]); m = json.loads((F / 'inputs/_rate_2026-12/MANIFEST.json').read_text()); assert m['latest_data_month'] == '2026-11' and m['late_seal'] is False
    _, o = chain('real2', [('2027-01', gz(), 2, {})]); assert '2026-11' in o, o; return '真實檔：標籤 2026-12 收、標籤 2027-01 拒收（還沒有 2026-12）'
def t3_only_other_bank_newer():
    _, o = chain('bot', [('2027-01', gz([(BOT, m, '1.690') for m in range(11412, 11413)] + [(BOT, m, '1.690') for m in range(11501, 11513)]), 2, {})]); assert '2026-11' in o, o; return '只有臺灣銀行補到 2026-12 → 仍拒收'
def t4_bot_backfill_ignored():
    A, _ = chain('A', OKP); bf = [(BOT, 11412, '9.000')] + [(BOT, m, '9.000') for m in list(range(11501, 11513)) + [11601]]
    B, _ = chain('B', [(M, gz(e + bf), 0, {}) for M, e in (('2027-01', [X12]), ('2027-02', [X12, X01]))]); a, _ = bench(A, 'bA'); b, _ = bench(B, 'bB')
    assert all((a / f).read_bytes() == (b / f).read_bytes() for f in ('b0050_nav.csv', 'bvol_nav.csv'))
    bl = lib(); r = [m.sealed_rates(x, '2027-02', bl.load_rate_monthly) for m in (fwd_bench, fwd_judge) for x in (A, B)]; assert r[0][0] == r[1][0] == r[2][0] == r[3][0] and r[0][1] == r[2][1] and r[1][1] == r[3][1]
    assert abs(r[0][0]['2026-12'] - .017) < 1e-12 and abs(r[0][0]['2027-01'] - .01725) < 1e-12; I = pd.DatetimeIndex([d for d in cal if '2027-01-29' <= d <= END])
    rf = [bl.rf_daily(I, pd.Series(list(x[0].values()), index=pd.PeriodIndex(list(x[0]), freq='M'), dtype=float).sort_index())[0] for x in r]; assert all(np.array_equal(rf[0], y) for y in rf) and np.isfinite(rf[0]).all()
    return '臺灣銀行補值（另給 9%）後，對照序列逐位元組相同；對照與判定逐日 rf 相同'
def t5_early_blank():
    A = S / 'A'; bl = lib(); IDX = bl.load_calendar_and_e50()[0]; rate = fwd_bench.sealed_rates(A, '2027-02', bl.load_rate_monthly)[0]; assert min(rate) == '2008-11'
    rf = bl.rf_daily(IDX, pd.Series(list(rate.values()), index=pd.PeriodIndex(list(rate), freq='M'), dtype=float).sort_index())[0]; nan = np.flatnonzero(np.isnan(rf)); assert len(nan) and IDX[nan[-1]] < pd.Timestamp('2009-02-01')
    for f in ('b0050_nav.csv', 'bvol_nav.csv'):
        R = rows(S / 'bA' / f); assert R[0]['date'] == '2027-01-29' and R[-1]['date'] == END and len(R) == len([d for d in cal if '2027-01-29' <= d <= END])
        assert all(v != '' and math.isfinite(float(v)) for r in R for k, v in r.items() if k != 'date'), f
    return f'早年空值 {len(nan)} 日（最後一日 {IDX[nan[-1]].date()}）；對照序列輸出沒有空值'
def t6_missing_then_late():
    F, _ = chain('miss', OKP[:1]); _, o = bench(F, 'bm', ok=4); assert 'rate_month_missing 2027-01' in o and not (S / 'bm').exists(), o
    b = gz([X12, X01, (LAND, 11602, '1.725')]); f = S / 'late.csv.gz'; f.write_bytes(b); receipt(F, 'late.json', kind='rate', date='2027-02', evidence_sha256=sha(b), late_seal=True, latest_data_month='2027-02')
    sh(*PY, AR, 'rate', '--forward', F, '--month', '2027-02', '--file', f, '--receipt', 'late.json', '--now', '2027-03-05T00:00:00Z'); g, _ = bench(F, 'bl')
    assert all((g / x).read_bytes() == (S / 'bA' / x).read_bytes() for x in ('b0050_nav.csv', 'bvol_nav.csv')); return '缺 2027-01 → 停（4）、不留檔；補封後跑得完，和按時封存逐位元組相同'
def t7_blank_or_dash():
    for name, v, code in (('blank', '', 2), ('dash', '-', 4)):
        F, o = chain(name, [('2027-01', gz([(LAND, 11512, v)]), code, {})]); assert not (F / 'inputs/_rate_2027-01').exists() and ('2026-11' in o if code == 2 else '不是數字' in o), (name, o)
    b = gzip.compress(gzip.decompress(gz([X12])).replace(COL.encode('utf-8'), '別欄'.encode('utf-8')), mtime=0); F, o = chain('nocol', [('2027-01', b, 4, {})]); assert not (F / 'inputs/_rate_2027-01').exists(), o
    return '土地銀行最新月有列但值空白 → 2；值是「-」→ 4；缺利率欄 → 4；都不留下利率包'
ok = bad = 0
for k, f in sorted((k, f) for k, f in globals().items() if re.match(r't\d_', k)):
    try: print('PASS', k, f(), flush=True); ok += 1
    except Exception: bad += 1; print('FAIL', k); traceback.print_exc()
print(f'{ok} PASS、{bad} FAIL'); raise SystemExit(bool(bad))
