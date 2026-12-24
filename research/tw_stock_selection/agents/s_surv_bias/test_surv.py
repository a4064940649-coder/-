#!/usr/bin/env python3
"""S-SURV 單元測試（不算任何報酬；只用合成資料、檔案雜湊、分數表與名單層級的比較）。nice -n 19 python3 -I -B test_surv.py
合成引擎測試只驗 S-a 補丁的帳務（部位記 0），面板與價格全為亂數，不涉及任何真實報酬。"""
import sys, tempfile, shutil, json
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import survlib as S                                     # noqa: E402

OK = []


def check(name, cond):
    OK.append((name, bool(cond)))
    print('PASS' if cond else 'FAIL', name, flush=True)


def refuses(f, *a, **k):
    try:
        f(*a, **k)
        return False
    except S.Refuse:
        return True


# ---------------------------------------------------------------- 門禁
S.check_prereg(); check('PREREG 雜湊＝定版 d43036929f05', True)
d = S.check_data(keys=['REV-N0 tw_revenue.csv', 'REV-U1 gz', 'PANEL A panel_cs.npz（成品）', 'PANEL A innov.npz（成品）', 'PANEL B panel_cs.npz（成品）',
                       'PANEL B innov.npz（成品）', 'K2 nav_strict_2006_10_20.csv.gz', 'K2 trades_strict.csv.gz', 'SB2_RULE.txt'])
check('① 成品面板 A／B（panel、innov）與 K2 參考檔雜湊相符', len(d) == 10)
er = S.check_eng_raw()
check('① 原料面板 eng/cache/panel_cs.npz＝e88c2642…', er['sha256'] == S.ENG_RAW_SHA)
check('⑤ VALIDATION_WINDOW_LOG 只記錄、不擋（雜湊不同也不拒跑）', 'sha256_now' in d['VALIDATION_WINDOW_LOG'] and d['VALIDATION_WINDOW_LOG']['sha256_prereg'] == S.VWL_PREREG_SHA)
tmp = Path(tempfile.mkdtemp())
try:
    (tmp / 'x.txt').write_text('a'); (tmp / 'CODE.sha256').write_text('0' * 64 + '  x.txt\n')
    old = S.H; S.H = tmp
    check('CODE.sha256 不符 → 拒跑', refuses(S.check_code))
    S.H = old
finally:
    shutil.rmtree(tmp)
old = S.DATA_FILES['SB2_RULE.txt']; S.DATA_FILES['SB2_RULE.txt'] = (old[0], '0' * 64)
check('3.8 附表任一雜湊不符 → 拒跑', refuses(S.check_data, keys=['SB2_RULE.txt']))
S.DATA_FILES['SB2_RULE.txt'] = old
check('K5 程式不含禁讀路徑字串', not S.grep_forbidden([H / 'survlib.py', H / 'surv.py', H / 'test_surv.py']))
tmpf = Path(tempfile.mkdtemp()) / 'R.json'; tmpf.write_text('{}')
check('K6 結果檔已存在 → 拒跑', refuses(S.refuse_if_exists, tmpf)); shutil.rmtree(tmpf.parent)
lg = Path(tempfile.mkdtemp()) / 'RUN_LOG.jsonl'
S.run_log_start('x', log=lg)
check('RUN_LOG：有開始沒結束 → 拒跑', refuses(S.run_log_start, 'x', log=lg))
S.run_log_end('x', [lg], log=lg)
check('RUN_LOG：已完成 → 拒跑；結束列可讀', refuses(S.run_log_start, 'x', log=lg) and 'RUN_LOG.jsonl' in S.run_log_end_of('x', log=lg)); shutil.rmtree(lg.parent)

# MON A6、A13、A14：獨立複核門禁、前後步驟同一版程式、彙整核輸出檔雜湊
oldI = S.INDEP; S.INDEP = Path(tempfile.mkdtemp()) / 'X.json'
check('MON A6：獨立複核比對檔不存在 → 拒跑', refuses(S.indep_gate, H / 'PREREG.txt')); shutil.rmtree(S.INDEP.parent); S.INDEP = oldI
tmp = Path(tempfile.mkdtemp())
oldlog = S.RUN_LOG; S.RUN_LOG = tmp / 'RUN_LOG.jsonl'
(tmp / 'A.json').write_text(json.dumps(dict(step='sa', ok=True, provenance=dict(CODE_sha256='x', DEPS_sha256='y')))); S.run_log_end('sa', [tmp / 'A.json'])
oldc = S.committed; S.committed = lambda p_: True
check('MON A13：前一步由不同版程式產生（CODE／DEPS 雜湊不同）→ 拒跑', refuses(S.step_gate, tmp / 'A.json'))
pv_ = S.provenance(); (tmp / 'B.json').write_text(json.dumps(dict(step='sb', ok=True, provenance=dict(CODE_sha256=pv_['CODE_sha256'], DEPS_sha256=pv_['DEPS_sha256']))))
S.run_log_end('sb', [tmp / 'B.json'])
S.step_gate(tmp / 'B.json'); check('MON A13：同一版程式、雜湊等於 RUN_LOG → 放行', True)
(tmp / 'B.json').write_text(json.dumps(dict(step='sb', ok=True, x=1, provenance=dict(CODE_sha256=pv_['CODE_sha256'], DEPS_sha256=pv_['DEPS_sha256']))))
check('MON R6：JSON 內容與 RUN_LOG 結束列所記雜湊不同 → 拒跑', refuses(S.step_gate, tmp / 'B.json'))
(tmp / 'n.csv.gz').write_text('a'); S.run_log_end('st', [tmp / 'n.csv.gz'])
ok1 = S.verified_file('st', tmp / 'n.csv.gz') == tmp / 'n.csv.gz'
(tmp / 'n.csv.gz').write_text('b')
check('MON A14：讀入檔雜湊等於 RUN_LOG 結束列才放行；被改過 → 拒跑', ok1 and refuses(S.verified_file, 'st', tmp / 'n.csv.gz'))
S.RUN_LOG = oldlog; S.committed = oldc; shutil.rmtree(tmp)
check('MON A12：DEPS.sha256 存在且全部相符', bool(S.check_deps(strict_modules=False)))
_dl = S.DEPS.read_text(encoding='utf-8')
check('MON R5：DEPS 含 s154lib 以文字載入的兩檔；DATA_FILES 含 trading_days.txt', all(t in _dl for t in S.TEXT_LOADED) and 'B-VOL trading_days.txt' in S.DATA_FILES)
bad_, zero_ = S.w_bad_months({'2008-08': ['1101'], '2008-09': ['1102'], '2008-10': []}, {'2008-08': [], '2008-10': []})
check('MON R1：B0 為 0 檔的月份不算失敗（另列）；B0 名單完全沒有該月才算失敗', bad_ == ['2008-09'] and zero_ == ['2008-08'])
check('MON R3、R7：繼受代號第一天在終止月前後 1 個月內才算新掛牌；第一天＝資料起始日不算',
      S.new_listing_successor('2007-01-15', '2006-12-01', '2007-01-02') and not S.new_listing_successor('2007-01-02', '2006-12-01', '2007-01-02')
      and not S.new_listing_successor('2003-01-02', '2006-12-01', '2007-01-02') and not S.new_listing_successor(None, '2006-12-01', '2007-01-02'))

# R2 門禁
tmp = Path(tempfile.mkdtemp())
check('R2 門禁：R2008 結果不存在 → 拒跑', refuses(S.r2_gate, base=tmp, committed_fn=lambda p: True))
for f in S.R2008_RESULTS:
    (tmp / f).write_text('{}')
(tmp / 'FROZEN.txt').write_text('FROZEN=A2-B1-C3-D2\n'); (tmp / 'FROZEN.sha256').write_text(S.sha(tmp / 'FROZEN.txt') + '  FROZEN.txt\n')
check('R2 門禁：未 commit → 拒跑', refuses(S.r2_gate, base=tmp, committed_fn=lambda p: False))
check('R2 門禁：凍結格不是「無」而缺 P_SEG → 拒跑', refuses(S.r2_gate, base=tmp, committed_fn=lambda p: True))
(tmp / 'P_SEG_RESULTS.json').write_text('{}')
check('R2 門禁：全部已 commit → 回傳凍結格', S.r2_gate(base=tmp, committed_fn=lambda p: True) == 'A2-B1-C3-D2')
shutil.rmtree(tmp)
check('R2 計畫：無 → 不適用；現行格 → 引用 B0／M1-A；其他 → 照跑',
      not S.r2_plan(None)['run'] and not S.r2_plan('A1-B1-C3-D1')['run'] and S.r2_plan('A2-B1-C3-D2')['run'])

# 帳本（MT_SUPPLEMENT_v3 戊.3 (b)：讀帳尾、不寫死）
nf, last, mine = S.ledger_N('S-SURV'); nu, last2 = S.ledger_N_upper()
check('帳尾 N、N_upper 自讀（值不寫死）：N_upper ≥ N、末序一致、本題已入帳', nu >= nf and last == last2 and int(mine) == 398)
print('   帳尾 N', nf, 'N_upper', nu, '序', last)
base = [dict(序='1', 累計N='100', 對帳備註='N_upper：12,000→12,370'), dict(序='2', 累計N='100', 對帳備註='N_upper：12,370→12,370')]
r3 = []
for e in ('N_upper：12,370→12,380（R2008 的 N_upper 增量 127→137）', 'N_upper：12,370→12,380（更正序 401 所記 N_upper：12,220→12,222）', 'N_upper 由 12,370 更正為 12,380'):
    try:
        r3.append(S.ledger_N_upper(rows=base + [dict(序='3', 累計N='100', 對帳備註=e)], start=1))
    except S.Refuse:
        r3.append('Refuse')
check('ledger_N_upper：MON M2 三例不回傳錯值', r3 == [(12380, '3'), (12380, '3'), 'Refuse'])

# ---------------------------------------------------------------- 營收版本（K4、L2）
wd = S.WORK / 'test_rev'
vers = {v: S.rev_version_file(v, workdir=wd) for v in ('UDEL_A', 'UALL_A', 'UDEL_B')}
check('營收版本：補值列數＝DATAVER（DEL 3,872、ALL 8,470）', vers['UDEL_A'].n_fill == 3872 and vers['UALL_A'].n_fill == 8470 and vers['UDEL_B'].n_fill == 3872)
check('K4：快取鍵兩兩不同、檔名含鍵', len({x.key for x in vers.values()}) == 3 and all(x.key in x.path.name for x in vers.values()))
again = S.rev_version_file('UDEL_A', workdir=wd)
check('K4：重讀快取檔雜湊相同', again.sha256 == vers['UDEL_A'].sha256)
kN = S.read_keys(S.REV_N0); kD = S.read_keys(vers['UDEL_A'].path); kB = S.read_keys(S.REV_EXT); kDB = S.read_keys(vers['UDEL_B'].path)
check('L1：N ⊆ V_U-DEL；新增鍵 3,872；A、B 兩份 DEL 的 2005-01 起補進鍵逐鍵相同', kN <= kD and len(kD - kN) == 3872 and (kD - kN) == (kDB - kB))

# ---------------------------------------------------------------- 自算 RT（MON ③ 5）：換營收版本，分數真的改變，且不同的格都追得到補進鍵
sys.path.insert(0, str(S.AG / 's75_continuous_2008_2026'))
import s75lib as K                                      # noqa: E402
z = np.load(S.DATA_FILES['PANEL A panel_cs.npz（成品）'][0], allow_pickle=True)
Pq = SimpleNamespace(COLS=np.array([str(c) for c in z['COLS']]), IDX=pd.DatetimeIndex(z['IDX'])); del z
nA = S.rev_version_file('N_A')
RTn = S.compute_rt(Pq, K.stlib, K.S71, nA, '2008-01')
RTu = S.compute_rt(Pq, K.stlib, K.S71, vers['UDEL_A'], '2008-01')
dc = S.score_diff_keys(RTn['S'], RTu['S'])
bad = S.traceable(dc, kD - kN)
check('MON ③ 5：換成 V_U-DEL，分數有改變的格 > 0，且全部追得到補進鍵', len(dc) > 0 and not bad)
print('   分數不同的格', len(dc), '追不到', len(bad))
check('K4：RT 旁記的營收檔雜湊＝版本雜湊；換版本 → assert_rt 拒跑', RTu['rev_sha256'] == vers['UDEL_A'].sha256 and refuses(S.assert_rt, RTn, vers['UDEL_A']))
check('stlib.REV_CSV 用完還原', K.stlib.REV_CSV == str(S.REV_N0))
fake = SimpleNamespace(**vars(vers['UDEL_A'])); fake.sha256 = '0' * 64
check('K4：營收檔雜湊與版本記錄不同 → compute_rt 拒跑', refuses(S.compute_rt, Pq, K.stlib, K.S71, fake, '2008-01'))
del RTn, RTu

# ---------------------------------------------------------------- Sb1（MON ④）、Sb2（SB2_RULE 第四節）
L = {'1111': pd.Timestamp('2015-06-15')}
keys = [('2014-05', '1111'), ('2014-06', '1111'), ('2015-06', '1111'), ('2015-07', '1111'), ('2015-01', '2222')]
r = S.sb1_delay(keys, L)
check('Sb1：L＝2015-06-15 → 2014-06～2015-06 共 13 個營收月延後；2014-05 不延後；晚於 L 當月也延後並另列；L 不存在不延後並另列',
      r['delay'] == [('2014-06', '1111'), ('2015-06', '1111'), ('2015-07', '1111')] and r['after_L'] == [('2015-07', '1111')] and r['no_L'] == [('2015-01', '2222')] and r['no_L_codes'] == 1)
bd = pd.DatetimeIndex(pd.bdate_range('2012-01-02', '2026-10-22'))
check('SB2 3.3：期限遇假日順延（2013Q2＝2013-09-02）；期限晚於截止日 → 不存在', S.sb2_deadline(2013, 2, bd) == pd.Timestamp('2013-09-02') and S.sb2_deadline(2026, 3, bd) is None)
U_ = {('3001', 2016, 1): pd.Timestamp('2016-06-01'), ('3002', 2016, 1): pd.Timestamp('2016-05-10')}
anyy = {('3001', 2016), ('3002', 2016), ('3003', 2016)}
Lz = {'3004': pd.Timestamp('2016-03-01')}
cls = S.sb2_classify([('2026-08', '3001'), ('2016-02', '3004'), ('2012-05', '3005'), ('2016-02', '3001'), ('2016-02', '3002'), ('2016-02', '3003'), ('2016-02', '3006')], Lz, U_, anyy, bd)
check('SB2 S1～S7 各判一例（LATE、MISSING 延後，其餘不延後）',
      [cls[k][0] for k in [('2026-08', '3001'), ('2016-02', '3004'), ('2012-05', '3005'), ('2016-02', '3001'), ('2016-02', '3002'), ('2016-02', '3003'), ('2016-02', '3006')]]
      == ['S1_NA_FUTURE', 'S2_NA_DELISTED', 'S3_NA_PRE2013', 'S4_LATE', 'S5_ONTIME', 'S6_MISSING', 'S7_NA_NO_YEAR_PAGE']
      and [cls[k][1] for k in cls] == [False, False, False, True, False, True, False])
Z = pd.DataFrame([[1.0, np.nan], [2.0, 3.0]], index=pd.PeriodIndex(['2015-01', '2015-02'], freq='M'), columns=['1111', '2222'])
Zm, n = S.mask_delayed(Z, [('2015-01', '1111'), ('2015-01', '2222'), ('2014-12', '1111')])
check('延後鍵遮蔽：只遮原訊號月 (m, c)，缺值不重算、其他月不動', n == 1 and np.isnan(Zm.iloc[0, 0]) and Zm.iloc[1, 0] == 2.0 and Zm.iloc[1, 1] == 3.0)
Zw = pd.DataFrame([[np.nan, np.nan, 0.5, np.nan]], index=pd.PeriodIndex(['2015-01'], freq='M'), columns=['2001', '1001', '3001', '4001'])
Zf, cnt = S.force_front(Zw, {pd.Period('2015-01', 'M'): np.array([True, True, True, False])}, {'2001': pd.Period('2016-01', 'M'), '1001': pd.Period('2015-01', 'M'),
                                                                                              '3001': pd.Period('2016-01', 'M'), '4001': pd.Period('2016-01', 'M')})
check('W：股池內算不出的後來下市公司置前，代號小者在前；已有分數、不在股池不動',
      cnt == {'2015-01': 2} and Zf.loc[pd.Period('2015-01', 'M'), '1001'] > Zf.loc[pd.Period('2015-01', 'M'), '2001'] > 0.5 and Zf.iloc[0, 2] == 0.5 and np.isnan(Zf.iloc[0, 3]))
Zw2 = pd.DataFrame([[np.nan, np.nan], [np.nan, np.nan]], index=pd.PeriodIndex(['2007-12', '2008-01'], freq='M'), columns=['2001', '1001'])
Zf2, cnt2 = S.force_front(Zw2, {m: np.array([True, True]) for m in Zw2.index}, {'2001': pd.Period('2016-01', 'M'), '1001': pd.Period('2016-01', 'M')})
check('MON A2：起始月（2008-01）以前不置前；2008-01 起照置前', np.isnan(Zf2.iloc[0]).all() and np.isfinite(Zf2.iloc[1]).all() and cnt2 == {'2008-01': 2})
lg627 = pd.DataFrame(dict(why=['rule'] * 619 + ['open_end'] * 8))
check('MON A1：K1 筆數＝全部 627 且已出場 619 才過；「已出場 627」不過',
      S.k1_counts_ok(lg627)[0] and not S.k1_counts_ok(pd.DataFrame(dict(why=['rule'] * 627)))[0] and not S.k1_counts_ok(pd.DataFrame(dict(why=['rule'] * 619)))[0])
E = S.delist_dates()
check('官方終止上市清單 267 筆、代號不重複、民國換西元', len(E) == 267 and all(isinstance(v, pd.Timestamp) for v in E.values()))
k_, bd_ = S.daily_k_dates(codes={'2432', '2381', '1101'})
L_ = S.last_trade_days(k_, E)
check('L(c)：只算到官方終止日（2432 代號重用 → L ≤ 終止日；2381 終止後轉上櫃 → 終止後的上櫃列不算；本機終止前無日 K 時 L 不存在）；營業日代理 ≤ 2026-10-22',
      L_['2432'] <= E['2432'] and (L_.get('2381') is None or L_['2381'] <= E['2381']) and L_['1101'] <= S.CUTOFF and bd_[-1] <= S.CUTOFF and len(bd_) > 4000)
Uf, ay = S.load_filing()
check('filing_dates：只取 AI1／AI2 的最小上傳日；(代號, 年) 集合非空', len(Uf) > 50000 and len(ay) > 10000 and all(isinstance(v, pd.Timestamp) for v in list(Uf.values())[:100]))
del k_, Uf, ay
sa = S.sa_targets()
check('S-a 對象：財務困難 42 家＋大類不明 2381、9922', len(sa) == 44 and {'2381', '9922'} <= sa)

# ---------------------------------------------------------------- 5.3～5.5（不算報酬）
cls, otc_after, succ = S.reason_table()
check('分類表：140 家、附檔上櫃交易 10 家、股份轉換繼受代號可解析', len(cls) == 140 and len(otc_after) == 10 and len(succ) >= 40 and succ.get('2394') == '2317')
kd_, _ = S.daily_k_dates()
names_ = S.daily_k_names(); excl_ = S.ky_f_codes(names_)
km_ = S.later_delisted_listed_months(kd_, E, excl_)
covN = S.coverage_by_year(km_, kN); covD = S.coverage_by_year(km_, kD); covU = S.coverage_by_year(km_, S.read_keys(vers['UALL_A'].path))
want = {2013: (672, 1.8, 48.7, 1.8, 44.6), 2018: (431, 2.8, 96.1, 2.8, 89.6), 2011: (714, 78.3, 89.5, 11.8, 82.5)}       # DATAVER-REV-U1 第 10 條表
got = {y: (covN[y]['n'], round(covN[y]['coverage'] * 100, 1), round(covU[y]['coverage'] * 100, 1), round(covN[y]['full37'] * 100, 1), round(covD[y]['full37'] * 100, 1)) for y in want}
print('   5.4 重算 vs DATAVER 第 10 條：', got)
check('5.4 涵蓋與 37 個月齊全：2011、2013、2018 三年逐格等於 DATAVER-REV-U1 第 10 條核定表', got == want)
Rv_ = K.S71.rev_table(sorted(set(km_['code'])))
kk_ = S.ifrs_k_missing(Rv_, K.S71, sorted(set(km_['code'])))
check('5.4 IFRS k 算不出家數：k1～k3 皆為 0～2013 年有營收家數之間的整數', all(0 <= kk_[f'k{n}_missing'] <= kk_['n_alive_2013'] for n in (1, 2, 3)))
print('   IFRS k（V_N）', kk_)
rej_ = pd.read_csv(S.DV / 'union_20261223' / 'rejected_values.csv', dtype=str)
km_all = kd_[kd_['mkt'] == 'sii'].assign(m=lambda x: x['date'].dt.to_period('M'))[['m', 'code']].drop_duplicates()
rows_, by_ = S.not_filled(km_all[km_all['m'] >= pd.Period('2005-01', 'M')], kD, cls, rej_, {'2432'}, excl_)
check('5.5 不補清單：每家缺月數＝各原因月數合計、類別屬五類、依五類合計一致',
      all(r['n_missing'] == sum(r['reasons'].values()) for r in rows_) and set(by_) <= set(S.FIVE) and sum(b['companies'] for b in by_.values()) == len(rows_))
print('   5.5 不補公司', len(rows_), by_)
fd_ = kd_.groupby('code')['date'].min().to_dict(); d0_ = kd_['date'].min()
nl_ = {o_: n_ for o_, n_ in succ.items() if S.new_listing_successor(fd_.get(n_), cls[o_]['term'], d0_)}
print('   新掛牌繼受：', len(nl_), '家原代號、', len(set(nl_.values())), '個繼受代號；資料起始日', d0_.date())
check('MON R7：真實資料恰為 13 家原代號、12 個繼受代號，且不含 2394（鴻海 2317）', len(nl_) == 13 and len(set(nl_.values())) == 12 and '2394' not in nl_)
del kd_, names_, km_, km_all, Rv_
cl2 = {'2001': dict(cls='財務困難'), '2002': dict(cls='被併購或私有化'), '1107': dict(cls='其他')}
tb = pd.DataFrame(dict(code=['1101', '2001', '1301'], ent_date=['2010-01-05', '2010-02-05', '2010-03-05'], cost=[100.0, 100.0, 100.0], proceeds=[110.0, 50.0, 120.0], why=['rule', 'delist', 'rule']))
tx = pd.DataFrame(dict(code=['1101', '2001', '2002', '1107'], ent_date=['2010-01-05', '2010-02-05', '2010-03-05', '2010-04-05'], cost=[100.0] * 4, proceeds=[110.0, 50.0, 130.0, 90.0], why=['rule', 'delist', 'rule', 'rule']))
mc = S.mechanism(tx, tb, fill_codes={'2001', '2002', '1107'}, new_codes={'2002'}, cls=cl2, otc_after={'1107'}, total_pnl_x=100.0)
check('5.3 機制：新選入 2 筆（新代號 1、既有代號補月 1）、被擠掉 1 筆；上櫃交易公司另列一欄；損益占比＝損益÷總損益',
      mc['new_in_X']['all']['n'] == 2 and mc['dropped_from_B0']['all']['n'] == 1 and mc['n_common'] == 2
      and mc['new_in_X']['by_kind']['新代號']['pnl'] == 30.0 and mc['new_in_X']['by_kind']['既有代號補月']['pnl'] == -10.0
      and '終止上市後仍有上櫃交易' in mc['new_in_X']['by_class'] and '其他' not in mc['new_in_X']['by_class']
      and abs(mc['new_in_X']['all']['share_of_total_pnl'] - 0.2) < 1e-12 and mc['dropped_from_B0']['by_class']['非下市公司']['pnl'] == 20.0)
check('MON R4 (a)：5.3 每格另列家數（不重複代號數）', mc['new_in_X']['all']['companies'] == 2 and mc['dropped_from_B0']['all']['companies'] == 1)
fb = S.filled_by_class(S._prov('U1'), cls)
check('MON R4 (b)：補進公司月依五類＝MON 實算（3,872 鍵、64 家）',
      fb == {'財務困難': dict(keys=1430, companies=20), '被併購或私有化': dict(keys=729, companies=16), '股份轉換續掛': dict(keys=1600, companies=24),
             '不明': dict(keys=112, companies=3), '其他': dict(keys=1, companies=1)})
rq = pd.DataFrame(dict(month=['2015-01-01', '2015-02-01'], code=['9001', '9001'], reason=['≤0 或非數字', '明顯異常：＜同代號']))
kmq = pd.DataFrame(dict(m=pd.PeriodIndex(['2015-01', '2015-02', '2015-03'], freq='M'), code=['9001'] * 3))
rq_rows, _ = S.not_filled(kmq, set(), {'9001': dict(cls='財務困難', term='2016-01-01', ky=False)}, rq, set(), set())
check('MON R4 (c)：不補原因分「營收 ≤ 0 或非數字」「明顯異常值不採」「所有來源皆無」',
      rq_rows[0]['reasons'] == {'營收 ≤ 0 或非數字': 1, '明顯異常值不採': 1, '所有來源皆無': 1})
check('5.3 下市時仍持有依五類計數', S.delist_held(tx, cl2) == {'財務困難': 1} and S.delist_held(tb, cl2) == {'財務困難': 1})

# ---------------------------------------------------------------- S-a 補丁：合成面板＋同一份 longtool 引擎（不涉真實價格）
sys.path.insert(0, str(S.AG / 'long_tool'))
import longtool as T                                    # noqa: E402  （只 import；不載入面板）
src = S.sa_source(T._SRC); G = dict(T._G); exec(compile(src, '<sa>', 'exec'), G)
check('S-a 補丁替換點唯一', True)
g = np.random.default_rng(398)
IDX = pd.bdate_range('2012-11-01', '2014-12-31'); Tn, Nn = len(IDX), 8; t0 = int(np.flatnonzero(IDX.year == 2012)[-1])
cl = 30 * np.exp(np.cumsum(g.normal(0, 0.01, (Tn, Nn)), axis=0)); prev = np.vstack([cl[:1], cl[:-1]])
e50 = 60 * np.exp(np.cumsum(g.normal(0, 0.01, Tn)))
P = SimpleNamespace(IDX=IDX, T=Tn, t0=t0, O=prev.copy(), C=cl, CF=cl, R=cl / prev - 1, REF=prev, AMT=np.full((Tn, Nn), 5e9), G=np.ones((Tn, Nn)),
                    LIMUP=prev * 1.1, LIMDN=prev * 0.9, MK=np.ones((Tn, Nn), int), COLS=np.array([f'S{j}' for j in range(Nn)]), E50=e50, E50O=e50, E50C_raw=e50, E50O_raw=e50)
sigk = [i - 1 for i, d_ in enumerate(IDX) if d_.day <= 7 and d_.weekday() == 2 and i - 1 > t0]
sig = np.zeros((Tn, Nn), bool); sig[sigk[0], :3] = True
Ss = dict(sig=sig, rank=g.random((Tn, Nn)), X=np.zeros((Tn, Nn), bool), max_hold=None, sigrows=np.isin(np.arange(Tn), sigk), info=[dict(k=k, n_tgt=3) for k in sigk])
kw = dict(cost=T.COSTS['strict'], capital=2e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
n0, lg0, _ = T.simulate_lt(P, Ss, np.ones((Tn, Nn), bool), **kw)
n1, lg1, _ = G['simulate_sa'](P, Ss, np.ones((Tn, Nn), bool), sa_last={}, **kw)
check('S-a 補丁：對象為空時與 simulate_lt 逐位相同', np.array_equal(n0.to_numpy(), n1.to_numpy()) and lg0.equals(lg1))
tL = sigk[3]
n2, lg2, _ = G['simulate_sa'](P, Ss, np.ones((Tn, Nn), bool), sa_last={1: tL}, **kw)
held_v = float(n0.iloc[tL + 1 - t0] - n2.iloc[tL + 1 - t0])
check('S-a 補丁：最後成交日之後部位記 0（之前逐位相同、之後淨值較低）', np.array_equal(n0.iloc[:tL + 1 - t0].to_numpy(), n2.iloc[:tL + 1 - t0].to_numpy()) and held_v > 0)

# ---------------------------------------------------------------- 描述統計
ix = pd.bdate_range('2010-01-04', periods=246)
nav = pd.Series(np.linspace(1, 1.1, 246), index=ix)
check('cagr245：245 個報酬日 → 年化＝總報酬', abs(S.cagr245(nav) - 0.1) < 1e-12)
try:
    S.paired({'a': nav}, {'b': nav}, nav); bad_ = False
except ValueError:
    bad_ = True
check('成對差：路徑集合不同 → ValueError', bad_)
rw = pd.Series(np.exp(np.cumsum(np.random.default_rng(7).normal(0, 0.01, 246))), index=ix)
pp = S.paired({'a': rw * 1.01}, {'a': rw}, nav)
check('成對差：同比例放大淨值 → 年化、MDD、Sharpe 差為 0（浮點 1e-9）', all(abs(v) < 1e-9 for v in pp['median'].values()))
shutil.rmtree(wd, ignore_errors=True)
n_fail = sum(not x for _, x in OK)
print(f'{len(OK) - n_fail}/{len(OK)} passed')
sys.exit(1 if n_fail else 0)
