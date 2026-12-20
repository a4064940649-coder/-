#!/usr/bin/env python3
"""MON　C3、C6 比對程式的合成資料測試：證明「相同」與「故意弄成不同」兩種情況都判得出來，且第一個不同處報得對。
只用 synth_gen.py 產生的假資料；引擎只在假資料上執行（進入點 3 次）。「正式結果」三個檔是照 run_official.py 的寫法由其中一次執行的輸出另行產生的假檔。
用法：python3 -I -B c3c6_synth_test.py <全新暫存目錄>"""
import sys, os, io, csv, gzip, json, shutil, subprocess, math
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent; GC = AG / 'gov07_confirm'
S = Path(sys.argv[1])
if S.exists(): shutil.rmtree(S)
S.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']
def sh(*cmd): return subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
res = []
def check(name, cond, detail=''):
    res.append((name, bool(cond), detail)); print(('PASS' if cond else 'FAIL'), name, detail, flush=True)
pack = S / 'pack'; assert sh(*PY, GC / 'synth_gen.py', '--out', pack, '--seed', '20261220', '--profile', 'full').returncode == 0
def run(tag, end):
    w = S / f'work_{tag}'; r = sh(*PY, GC / 'fwd_inputs.py', '--pack', pack, '--end', end, '--work', w); assert r.returncode == 0, r.stdout
    o = S / f'out_{tag}'; r = sh(*PY, GC / 'forward_entry.py', '--end', end, '--inputs', w, '--out', o, '--cache', S / f'cache_{tag}', '--start', '2025-07-01', '--rev-mode', 'single')
    assert r.returncode == 0, r.stdout + r.stderr; return w, o
END = '2026-10-22'
wa, oa = run('a', END); wb, ob = run('b', END); wc, oc = run('c', '2026-06-30')
# ---- 假的「正式結果」：照 run_official.py L139、L154～156、L125～137 的寫法，由 ob 產生
OFF = S / 'official'; OFF.mkdir()
nav = pd.read_csv(ob / 'nav.csv', index_col=0)['nav']
df = pd.DataFrame({'0050': nav * 0 + 1e6, 'E0|W10_70': nav, 'XT|W10_70': nav * 0 + 1.0}).round(2); df.index.name = 'date'
df.to_csv(OFF / 'navs.csv.gz')
shutil.copyfile(ob / 'trades.csv', OFF / 'trades_E0.csv')
info = json.loads((ob / 'signals.json').read_text())['info']
tr = list(csv.DictReader(open(ob / 'trades.csv')))
std = dict(final_nav=float(nav.iloc[-1]), open_end=sorted(r['code'] for r in tr if r['why'] == 'open_end'))
resj = dict(strats={'E0|W10_70': dict(targets={x['month']: x['targets'] for x in info}, sig_dates={x['month']: x['sig_date'] for x in info}, std=std)})
(OFF / 'res.json').write_text(json.dumps(resj, ensure_ascii=False, default=str, indent=1))
def c3(out, navf=None, trf=None, resf=None, upto=None, tag='r'):
    cmd = [*PY, HERE / 'c3_compare_h1.py', '--out', out, '--official-nav', navf or OFF / 'navs.csv.gz', '--official-trades', trf or OFF / 'trades_E0.csv',
           '--official-res', resf or OFF / 'res.json', '--report', S / f'c3_{tag}.json']
    if upto: cmd += ['--upto', upto]
    r = sh(*cmd); rep = json.loads((S / f'c3_{tag}.json').read_text()) if (S / f'c3_{tag}.json').is_file() else None
    return r.returncode, rep, r.stdout
rc, rep, so = c3(oa, tag='same')
check('C3-01 兩次獨立執行對假正式檔：四項全部相同、結束碼 0', rc == 0 and rep['all_same'] and all(v['same'] for v in rep['items'].values()), f"逐日 {rep['items']['i_nav']['n_compared']} 日、交易 {rep['items']['ii_trades']['n_entry']} 列、訊號月 {rep['items']['iii_signals']['n_months_entry']}")
check('C3-02 輸出不含淨值數值（只含差、日期、欄名、筆數）', str(float(nav.iloc[-1])) not in so and f'{float(nav.iloc[100]):.2f}' not in so)
dates = list(df.index); dmid = dates[len(dates) // 2]
d2 = df.copy(); d2.loc[dmid, 'E0|W10_70'] += 0.01; d2.to_csv(S / 'nav_bad1.csv.gz')
rc, rep, _ = c3(oa, navf=S / 'nav_bad1.csv.gz', tag='nav1')
it = rep['items']['i_nav']
check('C3-03 正式淨值改一格 0.01：判不同、第一個不同日與欄正確、差約 0.01', rc == 1 and not it['same'] and it['first_diff'] == dict(date=dmid, column='E0|W10_70') and it['n_diff'] == 1 and abs(it['max_abs_diff'] - 0.01) < 1e-6
      and rep['items']['ii_trades']['same'] and rep['items']['iii_signals']['same'], f"first={it['first_diff']}")
df.iloc[:-1].to_csv(S / 'nav_bad2.csv.gz'); rc, rep, _ = c3(oa, navf=S / 'nav_bad2.csv.gz', tag='nav2')
check('C3-04 正式淨值少最後一日：日期集合不同', rc == 1 and not rep['items']['i_nav']['dates_same'] and rep['items']['i_nav']['first_date_only_in_one'] == dates[-1])
d3 = df.copy(); d3['0050'] += 5.0; d3.to_csv(S / 'nav_ok3.csv.gz'); rc, rep, _ = c3(oa, navf=S / 'nav_ok3.csv.gz', tag='nav3')
check('C3-05 只改別的欄（0050 欄）：仍相同（只比 E0 欄）', rc == 0)
L = (OFF / 'trades_E0.csv').read_text().split('\n'); hdr = L[0].split(','); k = 7
f = L[k].split(','); f[hdr.index('shares')] = str(int(f[hdr.index('shares')]) + 1); L2 = L[:]; L2[k] = ','.join(f); (S / 'tr_bad1.csv').write_text('\n'.join(L2))
rc, rep, _ = c3(oa, trf=S / 'tr_bad1.csv', tag='tr1'); it = rep['items']['ii_trades']
check('C3-06 交易明細改一格（第 7 列股數 +1）：判不同、列與欄正確', rc == 1 and it['first_diff']['row'] == 7 and it['first_diff']['column'] == 'shares' and it['n_cells_text_diff'] == 1 and it['max_abs_diff_numeric'] == 1.0, str(it['first_diff']))
f = L[k].split(','); j = hdr.index('proceeds'); f[j] = repr(math.nextafter(float(f[j]), math.inf)); L2 = L[:]; L2[k] = ','.join(f); (S / 'tr_bad2.csv').write_text('\n'.join(L2))
rc, rep, _ = c3(oa, trf=S / 'tr_bad2.csv', tag='tr2'); it = rep['items']['ii_trades']
check('C3-07 交易明細一格差一個最小浮點單位：判不同', rc == 1 and it['first_diff']['column'] == 'proceeds' and 0 < it['max_abs_diff_numeric'] < 1e-6, f"差 {it['max_abs_diff_numeric']:.1e}")
(S / 'tr_bad3.csv').write_text('\n'.join(L[:k] + L[k + 1:])); rc, rep, _ = c3(oa, trf=S / 'tr_bad3.csv', tag='tr3')
check('C3-08 交易明細少一列：判不同', rc == 1 and rep['items']['ii_trades']['n_entry'] == rep['items']['ii_trades']['n_official'] + 1)
(S / 'tr_bad4.csv').write_text('\n'.join([L[0].replace('score', 'Score')] + L[1:])); rc, rep, _ = c3(oa, trf=S / 'tr_bad4.csv', tag='tr4')
check('C3-09 交易明細欄名不同：判不同', rc == 1 and not rep['items']['ii_trades']['columns_same'])
mth = [x['month'] for x in info if len(x['targets']) >= 2][3]
r2 = json.loads(json.dumps(resj)); t = r2['strats']['E0|W10_70']['targets'][mth]; t[0], t[1] = t[1], t[0]; (S / 'res_bad1.json').write_text(json.dumps(r2))
rc, rep, _ = c3(oa, resf=S / 'res_bad1.json', tag='res1'); it = rep['items']['iii_signals']
check('C3-10 某月買進名單前兩名對調：判不同、月份正確', rc == 1 and it['first_diff'] == dict(month=mth, column='targets') and it['n_months_targets_diff'] == 1, str(it['first_diff']))
r2 = json.loads(json.dumps(resj)); r2['strats']['E0|W10_70']['sig_dates'][mth] = '2000-01-01'; (S / 'res_bad2.json').write_text(json.dumps(r2))
rc, rep, _ = c3(oa, resf=S / 'res_bad2.json', tag='res2'); it = rep['items']['iii_signals']
check('C3-11 某月訊號日改掉：判不同', rc == 1 and it['first_diff'] == dict(month=mth, column='sig_dates'))
r2 = json.loads(json.dumps(resj)); del r2['strats']['E0|W10_70']['targets'][mth]; del r2['strats']['E0|W10_70']['sig_dates'][mth]; (S / 'res_bad3.json').write_text(json.dumps(r2))
rc, rep, _ = c3(oa, resf=S / 'res_bad3.json', tag='res3')
check('C3-12 正式結果少一個訊號月：判不同', rc == 1 and not rep['items']['iii_signals']['months_same'])
r2 = json.loads(json.dumps(resj)); r2['strats']['E0|W10_70']['std']['final_nav'] = math.nextafter(std['final_nav'], math.inf); (S / 'res_bad4.json').write_text(json.dumps(r2))
rc, rep, _ = c3(oa, resf=S / 'res_bad4.json', tag='res4'); it = rep['items']['iv_final']
check('C3-13 期末淨值差一個最小浮點單位：判不同（四捨五入到分的逐日比對仍相同）', rc == 1 and not it['final_nav_same'] and rep['items']['i_nav']['same'], f"差 {it['final_nav_abs_diff']:.1e}")
r2 = json.loads(json.dumps(resj)); oe = r2['strats']['E0|W10_70']['std']['open_end']
if oe:
    oe.pop(); (S / 'res_bad5.json').write_text(json.dumps(r2)); rc, rep, _ = c3(oa, resf=S / 'res_bad5.json', tag='res5')
    check('C3-14 未平倉名單少一檔：判不同', rc == 1 and not rep['items']['iv_final']['open_end_same'], f"未平倉 {len(std['open_end'])} 檔")
else:
    check('C3-14 未平倉名單少一檔：判不同', False, '合成資料期末沒有未平倉，無法測')
rc, rep, _ = c3(oc, tag='short')
check('C3-15 進入點止日較早（06-30）對假正式檔（10-22）：判不同', rc == 1 and not rep['items']['i_nav']['dates_same'])
rc, rep, _ = c3(oa, upto='2026-06-30', tag='upto1')
check('C3-16 --upto 2026-06-30：只比該日以前，三項相同、不比期末', rc == 0 and 'iv_final' not in rep['items'] and rep['items']['i_nav']['n_compared'] == sum(1 for d in dates if d <= '2026-06-30'))
dl = [d for d in dates if d > '2026-06-30'][3]; d4 = df.copy(); d4.loc[dl, 'E0|W10_70'] += 1.0; d4.to_csv(S / 'nav_bad4.csv.gz')
rc, rep, _ = c3(oa, navf=S / 'nav_bad4.csv.gz', upto='2026-06-30', tag='upto2'); rc_full, _, _ = c3(oa, navf=S / 'nav_bad4.csv.gz', tag='upto2f')
check('C3-17 --upto 之後才不同的格不影響結果；不加 --upto 則判不同', rc == 0 and rc_full == 1)
de = [d for d in dates if d <= '2026-06-30'][-5]; d5 = df.copy(); d5.loc[de, 'E0|W10_70'] -= 0.01; d5.to_csv(S / 'nav_bad5.csv.gz')
rc, rep, _ = c3(oa, navf=S / 'nav_bad5.csv.gz', upto='2026-06-30', tag='upto3')
check('C3-18 --upto 之前不同：判不同、日期正確', rc == 1 and rep['items']['i_nav']['first_diff']['date'] == de)
rc, rep, _ = c3(S / 'nonexistent', tag='err'); check('C3-19 檔案不存在：結束碼 2', rc == 2)
# ---- C6
def c6(tag, *extra, engine=None):
    cmd = [*PY, HERE / 'c6_h1b_rev_snapshot.py', '--repo', wa / 'daily_repo', '--end', END, '--revenue', wa / 'tw_revenue.csv', '--tmp', S / f'c6tmp_{tag}', '--report', S / f'c6_{tag}.json', *extra]
    if engine: cmd += ['--engine-root', engine]
    r = sh(*cmd); rep = json.loads((S / f'c6_{tag}.json').read_text()) if (S / f'c6_{tag}.json').is_file() else None
    return r.returncode, rep, r.stdout
rc, rep, so = c6('same')
asm = json.loads((wa / 'ASSEMBLY.json').read_text()); env = json.loads((oa / 'ENV.json').read_text())
check('C6-01 整檔一次對逐月截斷：全部相同、結束碼 0', rc == 0 and rep['all_same'] and rep['n_months'] > 12 and rep['n_finite_cells_compared'] > 1000, f"{rep['n_months']} 個月、{rep['n_codes']} 檔、有值的格 {rep['n_finite_cells_compared']}")
check('C6-02 代號清單與進入點面板的代號清單雜湊相同（不經 load() 取得的欄位＝引擎的 P.COLS）', rep['codes_sha256'] == env['panel_sha256']['COLS'] and rep['n_codes'] == env['N'] and rep['n_daily_files'] == asm['n_daily_files'])
text = (wa / 'tw_revenue.csv').read_text().split('\n'); head, body = text[0], [x for x in text[1:] if x]
months = sorted({x[:7] for x in body}); SN = S / 'snaps'; SN.mkdir()
for m in months:
    (SN / f'rev_snap_{m}.csv').write_text(head + '\n' + ''.join(x + '\n' for x in body if x[:7] <= m))
rc, rep, _ = c6('snap', '--snap-dir', SN, '--first-month', months[0])
check('C6-03 以外部快照目錄（每月＝截到該月）比：全部相同', rc == 0 and rep['all_same'] and rep['n_months'] == len(months))
A_fin = None
mt = months[-4]; f = SN / f'rev_snap_{mt}.csv'; rows = f.read_text().split('\n')
prev = months[months.index(mt) - 3]; cand = [i for i, x in enumerate(rows) if x.startswith(prev)]
import collections
cnt = collections.Counter(x.split(',')[2] for x in body); full = [i for i in cand if cnt[rows[i].split(',')[2]] >= len(months) - 2]
i = full[len(full) // 2]; fl = rows[i].split(','); code = fl[2]; fl[4] = repr(float(fl[4]) * 1.5); rows[i] = ','.join(fl); f.write_text('\n'.join(rows))
rc, rep, so = c6('snapbad', '--snap-dir', SN, '--first-month', months[0])
check('C6-04 某月快照裡三個月前的一格營收改掉：判不同、月份與代號正確、只有這一個月不同', rc == 1 and rep['n_months_diff'] == 1 and rep['first_diff'] == dict(month=mt, code=code), f"first={rep['first_diff']}、不同格數 {rep['n_cells_diff']}")
check('C6-05 輸出不含分數或營收數值', fl[4] not in so and 'nan' not in so.lower())
f.write_text('\n'.join(rows) + '\n' + body[-1].replace(body[-1][:7], months[-1]) + '\n') if mt != months[-1] else None
rc, rep, so = c6('snaplate', '--snap-dir', SN, '--first-month', months[0])
check('C6-06 快照含更晚月份的列：結束碼 2（與進入點相同的檢查）', rc == 2 and '更晚月份' in so)
eng = S / 'engine_copy'
for rel in ('s19_xq_threshold/s19lib.py', 's10_exit_details/s10lib.py', 's9_signal_timing/s9lib.py', 's8_drawdown_cap/s8lib.py', 's7_locked_base/s7lib.py', 's6_satellite_sizing/s6lib.py',
            's5_core_satellite/s5lib.py', 's4_e3_purity/s4lib.py', 's3_winners_momentum/s3lib.py', 's2_surge_strict_details/s2lib.py', 's1_shortterm_leaderboard/stlib.py', 'o_ext_canslim_xs/cslib.py'):
    (eng / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(AG / rel, eng / rel)
rc, rep, _ = c6('engok', engine=eng); check('C6-07 引擎複本（雜湊相符）：全部相同', rc == 0)
p = eng / 's19_xq_threshold' / 's19lib.py'; p.write_text(p.read_text().replace('w = 24', 'w = 23'))
rc, rep, so = c6('engbad', engine=eng); check('C6-08 引擎複本被改（視窗 24→23）：結束碼 2、不執行', rc == 2 and 'sha256' in so)
rc, rep, so = c6('same'); check('C6-09 暫存目錄已存在：結束碼 2', rc == 2)
n_fail = sum(1 for _, ok, _ in res if not ok)
print(f'彙總：{len(res) - n_fail} PASS、{n_fail} FAIL')
sys.exit(1 if n_fail else 0)
