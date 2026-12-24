#!/usr/bin/env python3
"""S-SURV 主程式（PREREG.txt，d43036929f05…；寫程式前五問判定 MON_SSURV_CODE_Q.txt、D-343）。一律 nice -n 19 python3 -I -B surv.py <步驟> [選項]。
程式寫好送 MON 審，**審過才跑**（D-343）。每一步寫 RUN_LOG（已完成 → 拒跑；有開始沒結束 → 拒跑）；結果檔已存在 → 拒跑；前一步結果 commit 才准下一步。

執行順序（寫死；PREREG 第〇、六節；MON 附帶提醒）：
  1. precheck                 不算報酬、不載入面板：門禁（3.8 附表、兩層面板、DATAVER、分類表、SB2_RULE、CODE）；建營收版本檔（K4）；
                              L1（獨立集合差）、L2（逐行相同）、L3（讀入層）、K3（排除與旁檔計數）、Sb1 鍵（MON ④）、Sb2 判定表（SB2_RULE 第四、五節）
                              → PRECHECK.json；→ commit
  2. lists --ver V            每個營收版本一個獨立程序（MON ③ 3）：載入面板、自算 RT、只產每月名單與可算家數，不模擬、不算報酬
                              V＝N_A、N_B、UDEL_A（另產 Sb1、Sb2、W 名單）、UDEL_B、UALL_A → series/LISTS_<V>.json；→ commit
  3. counts                   不算報酬：L4、L6、C1、C2（Sb1 同一定義）、5.4 可算率、5.5 不補清單、5.6 2018-11 → COUNTS.json；→ commit
  4. accept --ver N_A         K1（long_base_v3 逐日、627 筆、23.50%／−49.91%）＋ B0-A 20 條；L5（見 accept_l5）
     accept --ver N_B         K2（MON ②：rep_s154c 逐日 4,916 日 < 0.01 元、697 筆逐筆、23.82%／−51.69%／71,827,454.58；
                              開張日改回 2006-01-02 對 S154 nav_ext V_BRIDGE 逐日 ≤ 0.01 元）＋ B0-B 20 條 → ACCEPT_<V>.json；→ commit
  5. run --ver UDEL_A         M1-A（20 條）、Sa-U、Sb1、Sb2、W（主跑 A）
     run --ver UDEL_B         M1-B（20 條）
     run --ver UALL_A         Sc
     run --ver N_A            Sa-N                                       → series/RUN_<V>.json、navs、trades；→ commit
  6. r2 --ver N_A｜UDEL_A     R2-N、R2-U（R2008 全部結果 commit 之後；凍結格「無」或＝現行格 → 不跑，照 PREREG 記）
  7. report                   第五節（5.1～5.7，含 B-VOL 對照）描述（不判定）→ RESULTS.json
  8. report_r2                R2-N、R2-U 都跑完（或依凍結格免跑）後，5.8 → RESULTS_R2.json（MON A11）
  --mkdeps：產生 DEPS.sha256（MON A12；送審後鎖定）。
  MON A1～A14（MON_SSURV_CODE.txt，commit 1678fe34）已併入：K1 筆數全部 627／已出場 619；W 起始月與排除 KY、DR；L1、L3、L5、K3 比對；C2 子集；
  獨立複核門禁；L5 引擎層；驗收不過即停；B-VOL；5.3～5.5；report_r2；DEPS；前後步驟同一版程式；彙整核輸出檔雜湊。
  --dry：accept、run、r2、report 換成亂數淨值（固定種子、獨立暫存目錄 scratchpad/s_surv/dry/<步驟>_<程序號>），跑完檢查結構後刪除。
  --selftest：只檢查 S-a 引擎補丁替換點（不載入面板）。
不改任何既有檔；暫存放 scratchpad/s_surv；單檔 ≤ 5 MB。"""
import sys, json, time, resource, gc, shutil, functools
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import survlib as S                                     # noqa: E402

ARGS = sys.argv[1:]
STEP = ARGS[0] if ARGS else '--help'
DRY = '--dry' in ARGS
VER = ARGS[ARGS.index('--ver') + 1] if '--ver' in ARGS else None
SER = H / 'series'
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUT = {'precheck': H / 'PRECHECK.json', 'counts': H / 'COUNTS.json', 'report': H / 'RESULTS.json'}
LISTS_VERS = ('N_A', 'N_B', 'UDEL_A', 'UDEL_B', 'UALL_A')
ACCEPT_VERS = ('N_A', 'N_B')
RUN_PLAN = {'UDEL_A': ('M1-A', 'Sa-U', 'Sb1', 'Sb2', 'W'), 'UDEL_B': ('M1-B',), 'UALL_A': ('Sc',), 'N_A': ('Sa-N',)}
R2_PLAN = {'N_A': 'R2-N', 'UDEL_A': 'R2-U'}
ACCT_OF = {'N_A': 'A', 'N_B': 'B', 'UDEL_A': 'A', 'UDEL_B': 'B', 'UALL_A': 'A'}
FM = {'A': '2008-01', 'B': '2006-01'}                  # MON ③ 2：起始月 A 用 2008-01，B 用 2006-01
EXRIGHT_N0_A = 10505                                    # DIV-N0 在 S75 連續面板的除權息修正格數（事前記錄值；MON 建議 2）
D20 = pd.Timestamp('2006-10-20')


def jdump(path, obj):
    if isinstance(obj, dict) and 'provenance' not in obj:
        obj['provenance'] = {k: v for k, v in S.provenance().items() if k != 'data'}     # MON A13：每個輸出記 CODE、DEPS 雜湊
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
    if Path(path).stat().st_size > 5 * 2 ** 20:
        raise RuntimeError(f'{Path(path).name} 超過 5MB')


def gates(decompressed=True):
    S.check_prereg(); S.check_code(); S.check_deps(strict_modules=False)
    hits = S.grep_forbidden([H / f for f in ('survlib.py', 'surv.py')])
    if hits:
        raise S.Refuse(f'K5：程式含禁讀路徑字串 {hits}')
    return S.check_data(decompressed=decompressed)


# ================================================================ 1. precheck（不算報酬、不載入面板）
def precheck():
    out = OUT['precheck']
    S.refuse_if_exists(out)
    data = gates()
    S.run_log_start('precheck')
    res = dict(step='precheck', PREREG_sha256=S.PREREG_SHA, data=data, ledger=dict(zip(('N', 'last_seq', 'my_seq'), S.ledger_N('S-SURV'))),
               N_upper=dict(zip(('N_upper', 'last_seq'), S.ledger_N_upper())))
    vers = {v: S.rev_version_file(v) for v in S.VERSIONS}
    res['versions'] = {v: dict(path=str(x.path), key=x.key, sha256=x.sha256, n_fill=x.n_fill, dataver=x.dataver) for v, x in vers.items()}
    res['K4_keys_distinct'] = bool(len({x.key for x in vers.values() if x.key}) == 3 and all(x.key in Path(x.path).name for x in vers.values() if x.key))
    # L1：複核員口徑的獨立集合差（只讀 N 與 V_U，不看旁檔）
    kN = S.read_keys(S.REV_N0); kU = S.read_keys(vers['UALL_A'].path)
    add = kU - kN
    pv = S._prov('U1'); pv['m7'] = pv['month'].str[:7]
    pk = set(zip(pv['m7'], pv['code']))
    res['L1'] = dict(N_subset_U=bool(kN <= kU), n_added=len(add), n_added_equals_dataver=bool(len(add) == S.N_FILL['ALL']), added_equals_provenance=bool(add == pk),
                     by_source={k: int(v) for k, v in pv['source'].value_counts().items()},
                     by_year={str(k): int(v) for k, v in pv['m7'].str[:4].value_counts().sort_index().items()},
                     by_market={str(k): int(v) for k, v in pv['market'].fillna('（空白）').value_counts().items()})
    ui = json.loads(S.DATA_FILES['union_info.json'][0].read_text())
    yr_src = {str(y): {k_: int(v) for k_, v in g['source'].value_counts().items()} for y, g in pv.groupby(pv['m7'].str[:4])}
    res['L1']['by_year_source_equals_union_info'] = bool(yr_src == {y: {k_: int(v) for k_, v in d_.items()} for y, d_ in ui['fill_by_year_source'].items()})
    Uf = pd.read_csv(vers['UALL_A'].path, dtype=str).iloc[N_BASE_ROWS():]
    mk_file = {str(k): int(v) for k, v in Uf['market'].fillna('（空白）').value_counts().items()}
    res['L1']['by_market_file'] = mk_file
    res['L1']['by_market_equals_file'] = bool(mk_file == res['L1']['by_market'])
    res['L1']['market_blank_rows'] = int(mk_file.get('（空白）', 0))
    del Uf
    kB = S.read_keys(S.REV_EXT); kUB = S.read_keys(vers['UDEL_B'].path)
    addB = kUB - kB; addA_del = S.read_keys(vers['UDEL_A'].path) - kN
    res['L1']['B'] = dict(N_subset_U=bool(kB <= kUB), n_added=len(addB), del_keys_same_as_A=bool(addB == addA_del))
    # L2：已在 rev_version_file 逐行核（U 檔前 n 行＝基底）；這裡另核：U 中屬於 N 的鍵整列相同（以 DataFrame 比）
    N = pd.read_csv(S.REV_N0, dtype=str); U = pd.read_csv(vers['UALL_A'].path, dtype=str)
    res['L2'] = dict(base_rows_identical=bool(U.iloc[:len(N)].reset_index(drop=True).equals(N)), n_base=len(N), n_u=len(U))
    del N, U; gc.collect()
    # L3：讀入層（s71lib.rev_table 讀 N 與 V_U，在 N 的鍵上逐格相同）
    sys.path.insert(0, str(S.AG / 's75_continuous_2008_2026'))
    import s75lib as K
    stlib, S71 = K.stlib, K.S71

    def table(path):
        old = stlib.REV_CSV; stlib.REV_CSV = str(path)
        try:
            return S71.rev_table(cols)
        finally:
            stlib.REV_CSV = old
    res['L3'] = {}
    for acc, base_, uver, pk_ in (('A', S.REV_N0, 'UDEL_A', 'PANEL A panel_cs.npz（成品）'), ('B', S.REV_EXT, 'UDEL_B', 'PANEL B panel_cs.npz（成品）')):   # MON A4：A、B 各一次
        cols = list(np.load(S.DATA_FILES[pk_][0], allow_pickle=True)['COLS'])
        TN = table(base_); TU = table(vers[uver].path).reindex(index=TN.index, columns=TN.columns)
        m = TN.notna().to_numpy()
        res['L3'][acc] = dict(equal_on_N_keys=bool(np.array_equal(TN.to_numpy()[m], TU.to_numpy()[m])), n_cells=int(m.sum()),
                              n_new_cells_in_panel_cols=int((~m & TU.notna().to_numpy()).sum()))
        del TN, TU; gc.collect()
    # L5 檔案層（引擎層另在 accept 跑一次，MON A7）：刪掉 L1 自算的新增鍵後，檔案與基底逐位元組相同
    res['L5_file'] = {acc: l5_file(uver, sorted(addA_del))[1] for acc, uver in (('A', 'UDEL_A'), ('B', 'UDEL_B'))}
    # K3：排除清單與旁檔計數（DATAVER-REV-U1 第 6、9 條）
    f = U_fill = pd.read_csv(vers['UALL_A'].path, dtype=str).iloc[len(pd.read_csv(S.REV_N0, usecols=['code'])):]
    res['K3'] = dict(fill_rows=len(U_fill), no_DR=bool(not f['code'].str.startswith('91').any() and not f['name'].fillna('').str.endswith('DR').any()),
                     no_KY_F=bool(not f['name'].fillna('').str.contains('KY').any() and not f['name'].fillna('').str.match(r'^F[-*]').any()),
                     estimated=int((pv['estimated'] == 1).sum()), market_known_0=int((pv['market_known'] == 0).sum()), fill_del=int((pv['fill_del'] == 1).sum()),
                     new_code_rows=int((pv['new_code'] == 1).sum()), new_codes=int(pv.loc[pv['new_code'] == 1, 'code'].nunique()),
                     union_info=dict(rejected_n=ui.get('rejected_n'), excluded_KY_codes=(len(ui['excluded_KY_codes']) if isinstance(ui.get('excluded_KY_codes'), list) else ui.get('excluded_KY_codes')),
                                     excluded_DR_codes=(len(ui['excluded_DR_codes']) if isinstance(ui.get('excluded_DR_codes'), list) else ui.get('excluded_DR_codes')),
                                     skipped=ui.get('skipped'), code_reuse=ui.get('code_reuse')))
    want = dict(estimated=189, market_known_0=463, fill_del=3872, new_code_rows=665, new_codes=15)
    rej = pd.read_csv(S.DV / 'union_20261223' / 'rejected_values.csv', dtype=str)
    sk = ui.get('skipped', {})
    res['K3']['checks'] = dict(                                                     # MON A4：處理筆數納入通過與否
        rejected_128=bool(len(rej) == 128 and ui.get('rejected_n') == 128),
        KY_17624_keys_150_codes=bool(sk.get('KY') == 17624 and ui.get('excluded_KY_codes') == 150),
        DR_178_keys_30_codes=bool(sk.get('DR') == 178 and ui.get('excluded_DR_codes') == 30),
        emerging_not_in_fill=bool(not f['code'].isin(['3659', '6618']).any() and sorted(ui.get('excluded_emerging_codes', [])) == ['3659', '6618']),
        code_reuse_2432_not_after_2008_09=bool((f.loc[f['code'] == '2432', 'month'].str[:7] <= '2008-09').all()),
        counts=all(res['K3'][k] == v for k, v in want.items()),
        by_source=bool(res['L1']['by_source'] == {'A': 4144, 'F': 3431, 'T': 634, 'R': 189, 'L': 72}))
    res['K3']['ok'] = bool(res['K3']['no_DR'] and res['K3']['no_KY_F'] and all(res['K3']['checks'].values()))
    del f, U_fill; gc.collect()
    # 最後交易日 L(c)、Sb1（MON ④）、Sb2（SB2_RULE 第四節）——判定對象＝V_U-DEL(A) 的補進鍵
    E = S.delist_dates()
    del_keys = sorted(addA_del)
    k, bdays = S.daily_k_dates(codes={c for _, c in del_keys})
    L = S.last_trade_days(k, E)
    sb1 = S.sb1_delay(del_keys, L)
    Ufil, any_year = S.load_filing()
    sb2 = S.sb2_classify(del_keys, L, Ufil, any_year, bdays)
    S.WORK.mkdir(parents=True, exist_ok=True)
    kd = S.WORK / 'keys'; kd.mkdir(exist_ok=True)
    f1 = kd / 'sb1_delay.csv'; pd.DataFrame(sb1['delay'], columns=['month', 'code']).to_csv(f1, index=False)
    f2 = kd / 'sb2_table.csv'
    pd.DataFrame([dict(month=m, code=c, y=pd.Period(m, 'M').year, q=(pd.Period(m, 'M').month - 1) // 3 + 1, code_sb2=v[0], delay=int(v[1]), D=v[2], U=v[3],
                       L=(str(L[c].date()) if c in L else None)) for (m, c), v in sb2.items()]).to_csv(f2, index=False)
    f3 = kd / 'del_added_keys.csv'; pd.DataFrame(del_keys, columns=['month', 'code']).to_csv(f3, index=False)
    f4 = kd / 'last_trade_day.csv'; pd.DataFrame(sorted((c, str(d.date())) for c, d in L.items()), columns=['code', 'L']).to_csv(f4, index=False)
    t2 = pd.read_csv(f2, dtype=str)
    late = t2[t2['code_sb2'] == 'S4_LATE']; miss = t2[t2['code_sb2'] == 'S6_MISSING']
    res['Sb1'] = dict(rule='營收月 m ≥ L(c) 所在月往前 12 個月（含 L(c) 當月共 13 個營收月；MON ④，在任何報酬產生之前定）',
                      n_delay=len(sb1['delay']), n_after_L=len(sb1['after_L']), n_no_L=len(sb1['no_L']), no_L_codes=sb1['no_L_codes'],
                      codes=len({c for _, c in sb1['delay']}))
    res['Sb2'] = dict(by_code={k_: int(v) for k_, v in t2['code_sb2'].value_counts().items()}, n_delay=int(t2['delay'].astype(int).sum()),
                      codes_by_code={k_: int(g['code'].nunique()) for k_, g in t2.groupby('code_sb2')},                     # MON A6：鍵數與代號數
                      by_year_codes={y: {k_: int(g2['code'].nunique()) for k_, g2 in g.groupby('code_sb2')} for y, g in t2.groupby(t2['month'].str[:4])},
                      by_year={y: {k_: int(v) for k_, v in g['code_sb2'].value_counts().items()} for y, g in t2.groupby(t2['month'].str[:4])},
                      delay_within_sb1_window=int(len(set(map(tuple, t2.loc[t2['delay'] == '1', ['month', 'code']].values)) & set(sb1['delay']))),
                      accept=dict(one_code_each=bool(len(t2) == len(del_keys)), late_has_U_gt_D=bool((late['U'].notna() & (late['U'] > late['D'])).all()),
                                  missing_same_year_rows=bool(all((c, int(m[:4])) in any_year for m, c in zip(miss['month'], miss['code'])))))
    res['key_files'] = {p.name: S.sha(p) for p in (f1, f2, f3, f4)}
    kc = SER / 'keys'; kc.mkdir(parents=True, exist_ok=True)                                      # MON R2 建議 2：鍵檔副本隨 PRECHECK 一起 commit
    for p_ in (f1, f2, f3, f4):
        shutil.copy(p_, kc / p_.name)
    res['ok'] = bool(res['K4_keys_distinct'] and res['L1']['N_subset_U'] and res['L1']['n_added_equals_dataver'] and res['L1']['added_equals_provenance']
                     and res['L1']['B']['N_subset_U'] and res['L1']['B']['del_keys_same_as_A'] and res['L1']['by_year_source_equals_union_info']
                     and res['L1']['by_market_equals_file'] and res['L2']['base_rows_identical'] and all(v['equal_on_N_keys'] for v in res['L3'].values())
                     and all(v['equals_base'] for v in res['L5_file'].values()) and res['K3']['ok'] and all(res['Sb2']['accept'].values()))
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    jdump(out, res)
    S.run_log_end('precheck', [out] + [kc / p_.name for p_ in (f1, f2, f3, f4)], ok=res['ok'])
    print(json.dumps({k_: res[k_] for k_ in ('ok', 'L1', 'L3', 'K3', 'Sb1', 'runtime_s')}, ensure_ascii=False, default=str)[:3000])


def N_BASE_ROWS():
    return int(sum(1 for _ in open(S.REV_N0, encoding='utf-8')) - 1)


def l5_file(uver, added):
    """L5：把 V_U-DEL 的新增鍵（L1 由集合差自算）刪掉後的檔（寫 scratchpad/s_surv/rev/L5_<版本>.csv）。回傳 (版本物件, 結果)；結果 equals_base＝與基底逐位元組相同。"""
    rev = S.rev_version_file(uver)
    base_sha = S.DATA_FILES[S.BASE_KEY[S.VERSIONS[uver]['base']]][1]
    keys = set(map(tuple, added))
    lines = Path(rev.path).read_text(encoding='utf-8').splitlines(keepends=True)
    hdr = lines[0].rstrip('\n').split(','); im, ic = hdr.index('month'), hdr.index('code')
    kept = [ln for i, ln in enumerate(lines) if i == 0 or (ln.split(',')[im][:7], ln.split(',')[ic]) not in keys]
    f = S.WORK / 'rev' / f'L5_{uver}.csv'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(''.join(kept), encoding='utf-8')
    h = S.sha(f)
    return SimpleNamespace(ver=f'L5_{uver}', path=f, key=None, sha256=h, n_fill=0, dataver='L5'), dict(removed=len(lines) - len(kept), sha256=h, equals_base=bool(h == base_sha))


# ================================================================ 引擎（每個營收版本一個獨立程序）
_E = {}


def engine(acct):
    """A：longtool.panel()（S75 v3 連續面板、v3 漲跌停）；B：S154 延伸面板（照 s154 run_ext.py load() 逐行；起日 2006-01-02），再套 v3 漲跌停。
       兩者都用 longtool._signal 與 longtool.simulate_lt（不用 surge_rt、不用 run()；MON ③）。除權息一律 DIV-N0（cslib.TWT49U_DIR 預設值）。"""
    if 'T' in _E:
        raise RuntimeError('同一程序只載入一份面板')
    sys.path.insert(0, str(S.AG / 'long_tool')); sys.path.insert(0, str(S.AG / 's154_long_horizon'))
    import longtool as T
    from longtool import cslib, K
    assert Path(cslib.TWT49U_DIR) == S.RS / 'raw' / 'twt49u' / 'twse-exright', '除權息不是 DIV-N0'
    if acct == 'A':
        P, U = T.panel(); T._set_version('v3')
        assert str(P.IDX[P.t0].date()) == '2008-01-02'
    else:
        import s154lib as X
        assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
        cslib.E50_SOURCE = X.V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
        K.R.point_cache(S.SCR / 's154' / 'cache_ext'); K.stlib.START = pd.Timestamp('2006-01-02')
        assert cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK
        P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P); U = K.stlib.universe(P, 'twse') & ~INNOV
        K.s17lib.e50_fix_suspension(P)
        for a in ('H', 'L', 'VOL', 'HF', 'VOLF', 'adjH', 'HI240', 'IDXC', 'NEARHI', 'F_HI'):
            if hasattr(P, a):
                delattr(P, a)
        assert str(P.IDX[0].date()) == '2005-01-03' and str(P.IDX[P.t0].date()) == '2006-01-02' and str(P.IDX[-1].date()) == '2026-10-22'
        X.set_v3_limits(P)
    S.check_data(keys=[k for k in S.DATA_FILES if k.startswith(f'PANEL {acct}')])       # ① 成品：載入後再核一次（引擎真正讀的檔）
    nx = int((P.exright_info or {}).get('n_twt49u', -1))
    if acct == 'A' and nx != EXRIGHT_N0_A:
        raise S.Refuse(f'主跑 A 除權息修正格數 {nx} ≠ DIV-N0 事前記錄 {EXRIGHT_N0_A}（MON 建議 2）')
    sys.path.insert(0, str(S.AG / 'long_s17')); import s17long  # noqa: F401  （R2 用；先載入以便 DEPS 嚴格核對）
    sys.path.insert(0, str(S.RS / 'benchmark')); import benchlib  # noqa: F401
    S.check_deps(strict_modules=True)                                                     # MON A12：載入的倉庫內模組都要在 DEPS.sha256
    _E.update(T=T, P=P, U=U, cslib=cslib, K=K, acct=acct, exright_n=nx)
    return T, P, U


def sim_path(T, P, U, RT, cap, shift, sat_w=0.7, selector=None, sim=None, **kw):
    """一條路徑：longtool._signal（E0）→ simulate_lt（W10、嚴成本、5% 成交值上限、空位 0050）。回傳 (nav, lg, st, S2)。"""
    S2, _, sg = T._signal(P, U, RT, shift, selector); del sg
    nav, lg, st = (sim or T.simulate_lt)(P, S2, U, cost=T.COSTS['strict'], capital=cap, cap_pct=0.05, sat_w=sat_w, sizing='W10', lock=False, band=0.10,
                                         slots=10, ndiv=None, idle='e50', H=None, **kw)
    return nav, lg, st, S2


def month_lists(S2, P):
    return {str(x['month']): list(x['targets']) for x in S2['info']}


def rt_for(ver, P):
    """營收版本 ver 的 RT（自算；K4 旁記雜湊）。版本檔雜湊須等於 PRECHECK.json 所記。"""
    pre = json.loads(OUT['precheck'].read_text())
    rev = S.rev_version_file(ver)
    if pre['versions'][ver]['sha256'] != rev.sha256:
        raise S.Refuse(f'K4：{ver} 營收檔雜湊與 PRECHECK 所記不同')
    RT = S.compute_rt(P, _E['K'].stlib, _E['K'].S71, rev, FM[ACCT_OF[ver]])
    S.assert_rt(RT, rev)
    return RT, rev


def key_file(name):
    pre = json.loads(OUT['precheck'].read_text())
    f = S.WORK / 'keys' / name
    if not f.exists() and (SER / 'keys' / name).exists():                                          # 暫存被清：由已 commit 的副本放回，雜湊仍由 PRECHECK 核
        f.parent.mkdir(parents=True, exist_ok=True); shutil.copy(SER / 'keys' / name, f)
    if not f.exists() or S.sha(f) != pre['key_files'][name]:
        raise S.Refuse(f'{name} 不存在或與 PRECHECK 所記雜湊不同（重跑 precheck 需總監同意）')
    return pd.read_csv(f, dtype=str)


def variant_rts(RT, P, U):
    """UDEL_A 上的 Sb1、Sb2、W 三種分數表（第四節；名單與模擬共用）。回傳 {代號: (RT', 附註)}。"""
    out = {}
    d1 = key_file('sb1_delay.csv'); Z1, n1 = S.mask_delayed(RT['S'], zip(d1['month'], d1['code']))
    out['Sb1'] = (dict(RT, S=Z1), dict(masked_cells=n1, keys=len(d1)))
    t2 = key_file('sb2_table.csv'); d2 = t2[t2['delay'] == '1']
    Z2, n2 = S.mask_delayed(RT['S'], zip(d2['month'], d2['code']))
    out['Sb2'] = (dict(RT, S=Z2), dict(masked_cells=n2, keys=len(d2)))
    E = S.delist_dates(); excl = S.ky_f_codes()
    ld_all = {c: pd.Period(e, 'M') for c, e in E.items() if len(c) == 4 and c[0] in '123456789'}
    ld = {c: v for c, v in ld_all.items() if c not in excl and not c.startswith('91')}           # MON A3：排除 KY、F-、F*、91 開頭
    U_rows = {m: U[RT['av'][m]] for m in RT['S'].index if RT['av'][m] < P.T}
    ZW, cnt = S.force_front(RT['S'], U_rows, ld, start=FM['A'])                                  # MON A2：營收月 ≥ 2008-01 才置前
    first = {c: (pd.Period(P.IDX[np.flatnonzero(np.isfinite(P.C[:, P.ci[c]]))[0]], 'M') if c in P.ci and np.isfinite(P.C[:, P.ci[c]]).any() else None) for c in ld}
    young = 0; tot = 0; cells = []
    A_ = ZW.to_numpy(); A0 = RT['S'].to_numpy(); ci_ = {c: j for j, c in enumerate(ZW.columns)}
    for i, m in enumerate(ZW.index):
        for c in ld:
            j = ci_.get(c)
            if j is not None and np.isfinite(A_[i, j]) and not np.isfinite(A0[i, j]):
                tot += 1; cells.append([str(m), c])
                if first[c] is not None and (m - first[c]).n + 1 < 37:
                    young += 1
    out['W'] = (dict(RT, S=ZW), dict(front_by_month=cnt, front_codes=sorted(ld), excluded_KY_F_DR=sorted(set(ld_all) - set(ld)),
                                      front_cells=tot, front_cells_listed_lt_37m=young, front_cell_list=cells,
                                      note_young='置前公司月中「上市（面板第一個有成交日）不滿 37 個月」而算不出者另列；其餘為缺營收（MON 建議 4）'))
    return out


# ================================================================ 2. lists（不模擬、不算報酬）
def lists():
    assert VER in LISTS_VERS, f'--ver 須為 {LISTS_VERS}'
    out = SER / f'LISTS_{VER}.json'
    S.refuse_if_exists(out); S.step_gate(OUT['precheck'])
    gates(decompressed=False)
    T, P, U = engine(ACCT_OF[VER])
    S.run_log_start(f'lists_{VER}')
    RT, rev = rt_for(VER, P)
    fillc = set(key_file('del_added_keys.csv')['code'])
    E = S.delist_dates(); excl = S.ky_f_codes()
    ldj = {c: (P.ci[c], pd.Period(e, 'M')) for c, e in E.items() if c in P.ci and c[0] in '123456789' and len(c) == 4 and c not in excl and not c.startswith('91')}
    _, _, succ = S.reason_table()
    sj = {c: P.ci[c] for c in set(succ.values()) if c in P.ci}

    def one(rt):
        S2, _, sg = T._signal(P, U, rt, 0, None); del sg
        comp = {}
        for m in rt['S'].index:
            k0 = rt['av'][m]
            if k0 < P.T:
                s = rt['S'].loc[m].to_numpy(); ok = U[k0] & np.isfinite(s)
                ldu = [j for c, (j, em) in ldj.items() if m <= em and U[k0][j]]          # 5.4：股池內的後來下市上市公司
                comp[str(m)] = dict(n=int(ok.sum()), fill_codes=sorted(str(P.COLS[j]) for j in np.flatnonzero(ok) if str(P.COLS[j]) in fillc),
                                    ld_univ=len(ldu), ld_comp=int(sum(bool(ok[j]) for j in ldu)),
                                    succ={c: [bool(U[k0][j]), bool(ok[j])] for c, j in sj.items()})          # 5.3 股份轉換類：繼受代號的在股池／可算
        return dict(lists=month_lists(S2, P), computable=comp)
    res = dict(step=f'lists_{VER}', ver=VER, rev=dict(sha256=rev.sha256, key=rev.key, dataver=rev.dataver), RT_rev_sha256=RT['rev_sha256'], main=one(RT))
    if VER == 'UDEL_A':
        res['variants'] = {}
        for k, (rt, note) in variant_rts(RT, P, U).items():
            res['variants'][k] = dict(note=note, **one(rt))
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    SER.mkdir(exist_ok=True); jdump(out, res)
    S.run_log_end(f'lists_{VER}', [out])
    print(VER, 'lists ok', res['runtime_s'], 's', res['maxrss_mb'], 'MB')


# ================================================================ 3. counts（不算報酬）
def counts():
    out = OUT['counts']
    S.refuse_if_exists(out)
    fl = [SER / f'LISTS_{v}.json' for v in LISTS_VERS]
    S.step_gate(OUT['precheck'], *fl)
    gates(decompressed=False)
    S.run_log_start('counts')
    X = {v: json.loads(S.verified_file(f'lists_{v}', SER / f'LISTS_{v}.json').read_text()) for v in LISTS_VERS}     # MON A14
    res = dict(step='counts')

    def diff_months(a, b):
        ks = sorted(set(a) | set(b))
        return [m for m in ks if sorted(a.get(m, [])) != sorted(b.get(m, []))]
    for acc, (vn, vu) in (('A', ('N_A', 'UDEL_A')), ('B', ('N_B', 'UDEL_B'))):
        cn, cu = X[vn]['main']['computable'], X[vu]['main']['computable']
        more = [m for m in cu if cu[m]['n'] > cn.get(m, {'n': 0})['n']]
        dm = diff_months(X[vn]['main']['lists'], X[vu]['main']['lists'])
        early = {m: sorted(set(cu[m]['fill_codes']) - set(cn.get(m, {'fill_codes': []})['fill_codes'])) for m in cu if m < '2010-01'}
        early = {m: v for m, v in early.items() if v}
        res[f'L4_{acc}'] = dict(months_more_computable=len(more), months_list_differs=len(dm), list_differs_months=dm, ok=bool(len(more) > 0 and len(dm) > 0))
        res[f'L6_{acc}'] = dict(pre2010_new_computable=early, note='逐筆列出、說明來源（見 provenance 旁檔）；沒有現存公司可算的月份不得出現名單',
                                months_list_without_existing=[m for m, v in X[vu]['main']['lists'].items() if v and cn.get(m, {'n': 0})['n'] == 0])
    # C1：L 與 F 重疊鍵的數值是否相同（檢查重編）
    pv = S._prov('U1'); U = pd.read_csv(S.rev_version_file('UALL_A').path, dtype={'code': str, 'month': str})
    U['m7'] = U['month'].str[:7]; pv['m7'] = pv['month'].str[:7]
    Lk = pv[pv['source'] == 'L'][['m7', 'code']].merge(U[['m7', 'code', 'revenue_k_twd']], on=['m7', 'code'])
    F = pd.read_csv(S.F_DELISTED, dtype={'stock_id': str, 'period': str}).rename(columns={'stock_id': 'code', 'period': 'm7'})
    j = Lk.merge(F[['code', 'm7', 'revenue_k']], on=['code', 'm7'])
    res['C1'] = dict(L_rows=len(Lk), overlap_with_F=len(j), equal_within_1k=int((abs(j['revenue_k_twd'].astype(float) - j['revenue_k'].astype(float)) <= 1).sum()))
    # C2：M1 名單用到「Sb1 定義（MON ④，同一函式）」延後鍵的選入筆數；其中 Sb2 延後的筆數；延後後名單改變的月數
    d1 = set(map(tuple, key_file('sb1_delay.csv')[['month', 'code']].values))
    t2 = key_file('sb2_table.csv'); d2 = set(map(tuple, t2.loc[t2['delay'] == '1', ['month', 'code']].values))

    def uses(keys, m, c):
        pm = pd.Period(m, 'M')
        return any((str(pm - i), c) in keys for i in range(0, 37))      # SURGE(m) 用營收月 m 與前 36 個月
    m1 = X['UDEL_A']['main']['lists']
    sel = [(m, c) for m, cs in m1.items() for c in cs]
    def uses_both(m, c):
        pm = pd.Period(m, 'M')
        ks = {(str(pm - i), c) for i in range(0, 37)} & d1
        return bool(ks) and bool(ks & d2)
    res['C2'] = dict(n_selections=len(sel), n_use_sb1_keys=sum(uses(d1, m, c) for m, c in sel), n_use_sb2_keys=sum(uses(d2, m, c) for m, c in sel),
                     n_use_sb1_keys_of_which_late_or_missing=sum(uses_both(m, c) for m, c in sel),                   # MON A5 (a)：其中
                     n_current_month_key_is_sb1_key=sum((m, c) in d1 for m, c in sel),                               # MON A5 (b)：當月的鍵本身就是延後鍵
                     n_current_month_key_is_sb2_key=sum((m, c) in d2 for m, c in sel),
                     months_changed_sb1=len(diff_months(m1, X['UDEL_A']['variants']['Sb1']['lists'])),
                     months_changed_sb2=len(diff_months(m1, X['UDEL_A']['variants']['Sb2']['lists'])),
                     definition='Sb1 鍵＝survlib.sb1_delay（營收月 ≥ L(c) 所在月往前 12 個月）；C2 與 Sb1 同一定義（MON ④ 3）')
    wl = X['UDEL_A']['variants']['W']['lists']; b0l = X['N_A']['main']['lists']
    bad, zero = S.w_bad_months(wl, b0l)                                                                             # MON A2、R1
    res['W_check_no_list_where_B0_has_none'] = bad
    res['W_months_B0_zero_but_W_has_list'] = zero
    res['W_front'] = dict(by_month=X['UDEL_A']['variants']['W']['note']['front_by_month'],
                          selected_front=(lambda fr: sum(1 for m, cs in wl.items() for c in cs if (m, c) in fr))({tuple(v) for v in X['UDEL_A']['variants']['W']['note']['front_cell_list']}),
                          front_cells=X['UDEL_A']['variants']['W']['note']['front_cells'], front_cells_listed_lt_37m=X['UDEL_A']['variants']['W']['note']['front_cells_listed_lt_37m'],
                          excluded_KY_F_DR=X['UDEL_A']['variants']['W']['note']['excluded_KY_F_DR'])
    # 5.4 可算率（股池內 SURGE 可算家數，逐年平均）；5.6 2018-11 訊號受影響檔數
    res['5.4_computable_by_year'] = {v: {y: float(np.mean([d['n'] for m, d in X[v]['main']['computable'].items() if m[:4] == y]))
                                         for y in sorted({m[:4] for m in X[v]['main']['computable'] if m[:4] >= '2008'})} for v in ('N_A', 'UDEL_A', 'UALL_A')}
    l18 = {v: set(X[v]['main']['lists'].get('2018-11', [])) for v in ('N_A', 'UDEL_A', 'UALL_A')}
    res['5.6_2018_11'] = dict(lists={v: sorted(s_) for v, s_ in l18.items()}, n_diff_vs_N={v: len(l18[v] ^ l18['N_A']) for v in ('UDEL_A', 'UALL_A')})
    # 5.4：後來下市上市公司的營收涵蓋、37 個月齊全（DATAVER-REV-U1 第 10 條口徑）、股池內 SURGE 可算率、IFRS k 算不出的家數
    E = S.delist_dates(); cls, otc_after, succ = S.reason_table()
    kd, _ = S.daily_k_dates()
    excl = S.ky_f_codes(S.daily_k_names())
    km = S.later_delisted_listed_months(kd, E, excl)
    keys = {v: S.read_keys(S.rev_version_file(v).path) for v in ('N_A', 'UDEL_A', 'UALL_A')}
    res['5.4'] = dict(definition='母體＝當月日 K 有上市列的四碼普通股（排除 KY、F-、DR），官方終止日晚於該月最後一天；37 個月齊全＝營收月 m 與前 36 個月都有營收（未套 IFRS 斷點、未限股池）',
                      coverage={v: S.coverage_by_year(km, keys[v]) for v in keys},
                      univ_computable={v: {y: (lambda a, b: (a / b if b else None))(sum(d['ld_comp'] for m, d in X[v]['main']['computable'].items() if m[:4] == y),
                                                                                 sum(d['ld_univ'] for m, d in X[v]['main']['computable'].items() if m[:4] == y))
                                           for y in sorted({m[:4] for m in X[v]['main']['computable'] if m[:4] >= '2008'})} for v in ('N_A', 'UDEL_A', 'UALL_A')})
    sys.path.insert(0, str(S.AG / 's75_continuous_2008_2026'))
    import s75lib as K
    cols = sorted(set(km['code']))
    kk = {}
    for v in keys:
        old = K.stlib.REV_CSV; K.stlib.REV_CSV = str(S.rev_version_file(v).path)
        try:
            Rv = K.S71.rev_table(cols)
        finally:
            K.stlib.REV_CSV = old
        kk[v] = S.ifrs_k_missing(Rv, K.S71, cols)
    res['5.4']['filled_by_class'] = S.filled_by_class(S._prov('U1'), cls)                                             # MON R4 (b)
    res['5.4']['ifrs_k_missing'] = dict(note='2013 年 IFRS 校正係數 k 算不出的後來下市上市公司家數（避免誤讀為營收沒補到，MON S2）', **kk)
    # 5.5：不補的公司清單（分類表 140 家；逐家原因；依五類計數）
    km_all = kd[(kd['mkt'] == 'sii')].assign(m=lambda x: x['date'].dt.to_period('M'))[['m', 'code']].drop_duplicates()
    ui = json.loads(S.DATA_FILES['union_info.json'][0].read_text())
    rej = pd.read_csv(S.DV / 'union_20261223' / 'rejected_values.csv', dtype=str)
    rows, by = S.not_filled(km_all[km_all['m'] >= pd.Period('2005-01', 'M')], keys['UDEL_A'], cls, rej, set(ui.get('code_reuse', {})), excl)
    rc = {}
    for r in rows:
        for k_, v_ in r['reasons'].items():
            rc[k_] = rc.get(k_, 0) + v_
    res['5.5_not_filled'] = dict(companies=rows, by_class=by, by_reason_months=rc, emerging_companies=int(sum(c in ('3659', '6618') for c in cls)),
                                 note='逐月缺值以 V_U-DEL(A) 為準；2005-01 以前不在主跑 A 範圍；興櫃（3659、6618）不在分類表內時寫 0')
    # 5.3 股份轉換類：繼受代號掛牌（第一次進股池）後 12 個月內 SURGE 算不出的月數（V_U-DEL(A)）
    comp = X['UDEL_A']['main']['computable']; months = sorted(comp)
    fd = kd.groupby('code')['date'].min().to_dict(); d0 = kd['date'].min()
    sc = {}
    for old_c, new_c in succ.items():
        if not S.new_listing_successor(fd.get(new_c), cls[old_c]['term'], d0):                       # MON R3：只算新掛牌的繼受公司
            sc[old_c] = dict(successor=new_c, first_daily_k=(str(fd[new_c].date()) if new_c in fd else None), note='繼受方為既有上市公司，不適用'); continue
        inu = [m for m in months if comp[m]['succ'].get(new_c, [False, False])[0]]
        if not inu:
            sc[old_c] = dict(successor=new_c, first_daily_k=str(fd[new_c].date()), note='新掛牌但不在股池（主跑 A 期間）', months_not_computable_12m=None); continue
        first = pd.Period(inu[0], 'M'); w = [m for m in months if first <= pd.Period(m, 'M') < first + 12]
        sc[old_c] = dict(successor=new_c, first_daily_k=str(fd[new_c].date()), first_in_universe=inu[0],
                         months_not_computable_12m=int(sum(not comp[m]['succ'].get(new_c, [False, False])[1] for m in w)))
    per_succ = {}                                                                                   # MON R7 (3)：依繼受代號去重（例：2448、3698 → 富采 3714）
    for v in sc.values():
        if v.get('months_not_computable_12m') is not None:
            per_succ[v['successor']] = v['months_not_computable_12m']
    res['5.3_share_conversion'] = dict(by_company=sc, total_months_not_computable_12m=int(sum(per_succ.values())),
                                       n_new_listing_original_codes=int(sum('first_in_universe' in v or v.get('note', '').startswith('新掛牌') for v in sc.values())),
                                       n_new_listing_successors=len({v['successor'] for v in sc.values() if 'first_in_universe' in v or v.get('note', '').startswith('新掛牌')}),
                                       data_start=str(pd.Timestamp(d0).date()))
    res['5.3_months_list_differs'] = dict(A=res['L4_A']['months_list_differs'], B=res['L4_B']['months_list_differs'])
    res['ok'] = bool(res['L4_A']['ok'] and res['L4_B']['ok'] and not res['L6_A']['months_list_without_existing'] and not res['L6_B']['months_list_without_existing']
                     and not res['W_check_no_list_where_B0_has_none'])
    res['runtime_s'] = round(time.time() - t_all, 1)
    jdump(out, res)
    S.run_log_end('counts', [out], ok=res['ok'])
    print(json.dumps({k: res[k] for k in ('ok', 'C1', 'C2')}, ensure_ascii=False))


# ================================================================ 4～6. 有報酬的步驟（真跑／乾跑共用輸出結構）
def save_navs(cell, navs, od):
    f = od / f'navs_{cell}.csv.gz'
    pd.DataFrame(navs).to_csv(f, float_format='%.17g')
    if f.stat().st_size > 5 * 2 ** 20:
        raise RuntimeError(f'{f.name} 超過 5MB')
    return f


def save_trades(cell, lg, od):
    f = od / f'trades_{cell}.csv.gz'
    cols = [c for c in ('code', 'sig_date', 'ent_date', 'exit_date', 'shares', 'cost', 'proceeds', 'pnl', 'why') if c in lg.columns]
    lg[cols].to_csv(f, index=False)
    return f


def paths_run(T, P, U, RT, sat_w=0.7, sim=None, skip_main=False, **kw):
    navs, keep = {}, None
    for cap, s in S.PATHS:
        if skip_main and (cap, s) == S.MAIN:
            continue
        nav, lg, st, S2 = sim_path(T, P, U, RT, cap, s, sat_w=sat_w, sim=sim, **kw)
        navs[S.pkey(cap, s)] = nav
        if (cap, s) == S.MAIN:
            keep = (lg, st, S2)
        else:
            del lg, st, S2
        gc.collect()
    return navs, keep


def same_run(a, b):
    """淨值與交易逐位相同（L5 引擎層、主路徑對 K2）。"""
    (na, la), (nb, lb) = a, b
    cols = [c for c in ('j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares') if c in la.columns]
    return bool(na.index.equals(nb.index) and np.array_equal(na.to_numpy(), nb.to_numpy()) and la[cols].reset_index(drop=True).equals(lb[cols].reset_index(drop=True)))


def accept():
    """MON A8：先跑主路徑與 K1／K2、L5（引擎層，MON A7）；任一不過 → 只寫驗收結果並停，不跑其他路徑、不存淨值與成績。"""
    assert VER in ACCEPT_VERS
    od = S.dry_dir(f'accept_{VER}') if DRY else SER
    out = od / f'ACCEPT_{VER}.json'
    res = dict(step=f'accept_{VER}', dry=DRY, ver=VER)
    files = []
    if not DRY:
        S.refuse_if_exists(out)
        S.step_gate(OUT['precheck'], OUT['counts'], *[SER / f'LISTS_{v}.json' for v in LISTS_VERS])
        S.indep_gate(OUT['precheck'])
        gates(decompressed=False)
        T, P, U = engine(ACCT_OF[VER])
        S.run_log_start(f'accept_{VER}')
        RT, rev = rt_for(VER, P)
        e50 = pd.Series(P.E50, index=P.IDX)
        uver = 'UDEL_A' if VER == 'N_A' else 'UDEL_B'
        rev5, l5f = l5_file(uver, key_file('del_added_keys.csv')[['month', 'code']].values)
        RT5 = S.compute_rt(P, _E['K'].stlib, _E['K'].S71, rev5, FM[ACCT_OF[VER]])
        res['exright_n_twt49u'] = _E['exright_n']
    else:
        T = P = U = RT = None; e50 = dry_e50()
    if VER == 'N_A':
        if not DRY:
            nav, lg, st, S2 = sim_path(T, P, U, RT, *S.MAIN)
            ref = pd.read_csv(S.DATA_FILES['K1 base_daily_v3.csv.gz'][0], parse_dates=['date']).set_index('date')['navC']
            same_idx = bool(ref.index.equals(nav.index))
            dmax = float((nav - ref).abs().max()) if same_idx else None
            okc, n_all, n_closed = S.k1_counts_ok(lg)                                                 # MON A1：全部 627、已出場 619
            k1 = dict(same_index=same_idx, max_abs_diff=dmax, n_all=n_all, n_closed=n_closed, cagr_cal_pct=round(S.cagr_cal(nav) * 100, 2), mdd_pct=round(S.mdd(nav) * 100, 2))
            k1['ok'] = bool(same_idx and dmax is not None and dmax < 0.01 and okc and k1['cagr_cal_pct'] == 23.50 and k1['mdd_pct'] == -49.91)
            n5, l5, _, _ = sim_path(T, P, U, RT5, *S.MAIN)
            res['L5'] = dict(file=l5f, engine_identical=same_run((n5, l5), (nav, lg)))
            res['L5']['ok'] = bool(l5f['equals_base'] and res['L5']['engine_identical'])
            del n5, l5
        else:
            k1 = dict(ok=True, dry=True); res['L5'] = dict(ok=True, dry=True)
            navs, (lg, st, S2) = dry_paths('B0-A'); nav = navs[S.pkey(*S.MAIN)]
        res['K1'] = k1
        res['ok'] = bool(k1['ok'] and res['L5']['ok'])
        cell = 'B0-A'
    else:
        if not DRY:
            S2, _, sg = T._signal(P, U, RT, 0, None); del sg
            kw = dict(cost=T.COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
            n06, lg06, _ = T.simulate_lt(P, S2, U, **kw)                       # ② 第 4 道：開張 2006-01-02，對 S154 原淨值
            ref06 = pd.read_csv(S.DATA_FILES['K2b S154 nav_ext_2006_2026.csv.gz'][0], parse_dates=['date']).set_index('date')['V_BRIDGE']
            n06 = n06.loc[P.IDX[P.t0]:]
            si = bool(ref06.index.equals(n06.index))
            c4 = dict(same_index=si, max_abs_diff=float((n06.round(2) - ref06).abs().max()) if si else None)
            c4['ok'] = bool(si and c4['max_abs_diff'] <= 0.01 + 1e-9)                    # MON ⑤：≤ 0.01＋1e-9
            del n06, lg06
            P.t0 = int(P.IDX.searchsorted(D20)); assert P.IDX[P.t0] == D20
            ns, lgs, _ = T.simulate_lt(P, S2, U, **kw)                          # ② K2：開張 2006-10-20（同一份名單）
            ref = pd.read_csv(S.DATA_FILES['K2 nav_strict_2006_10_20.csv.gz'][0], parse_dates=['date']).set_index('date')['strict_nav']
            rt_ = pd.read_csv(S.DATA_FILES['K2 trades_strict.csv.gz'][0], dtype={'code': str})
            key = lambda d: sorted(zip(pd.to_datetime(d['ent_date']).dt.strftime('%Y-%m-%d'), pd.to_datetime(d['exit_date']).dt.strftime('%Y-%m-%d'), d['code'].astype(str), d['shares'].astype(int)))
            same_idx = bool(ref.index.equals(ns.index))
            k2 = dict(n_days=len(ns), same_index=same_idx, max_abs_diff=float((ns - ref).abs().max()) if same_idx else None, n_trades=int(len(lgs)),
                      trades_identical=bool(key(lgs) == key(rt_)), cagr_cal=S.cagr_cal(ns), mdd=S.mdd(ns), final=float(ns.iloc[-1]))
            k2['ok'] = bool(same_idx and len(ns) == 4916 and k2['max_abs_diff'] < 0.01 and len(lgs) == 697 and k2['trades_identical']
                            and round(k2['cagr_cal'] * 100, 2) == 23.82 and round(k2['mdd'] * 100, 2) == -51.69 and abs(k2['final'] - 71827454.58) < 0.01)
            nav, lg, st, S2m = sim_path(T, P, U, RT, *S.MAIN)                  # MON A8：20 條的主路徑須與 K2 淨值逐位相同
            k2['main_path_identical_to_K2'] = same_run((nav, lg), (ns, lgs))
            k2['ok'] = bool(k2['ok'] and k2['main_path_identical_to_K2'])
            n5, l5, _, _ = sim_path(T, P, U, RT5, *S.MAIN)
            res['L5'] = dict(file=l5f, engine_identical=same_run((n5, l5), (nav, lg)))
            res['L5']['ok'] = bool(l5f['equals_base'] and res['L5']['engine_identical'])
            res['K2'] = k2; res['K2b_open_2006_01_02'] = c4
            del ns, lgs, n5, l5; gc.collect()
        else:
            res['K2'] = dict(ok=True, dry=True); res['K2b_open_2006_01_02'] = dict(ok=True, dry=True); res['L5'] = dict(ok=True, dry=True)
            navs, (lg, st, S2) = dry_paths('B0-B'); nav = navs[S.pkey(*S.MAIN)]
        res['ok'] = bool(res['K2']['ok'] and res['K2b_open_2006_01_02']['ok'] and res['L5']['ok'])
        cell = 'B0-B'
    if not res['ok']:                                                                          # MON A8：不過即停、不輸出成績
        res['stopped'] = '驗收不過：停止，不報任何成績（PREREG 第六節）；回報總監'
        jdump(out, res)
        if not DRY:
            S.run_log_end(f'accept_{VER}', [out], ok=False)
        print(VER, 'accept FAILED → stop'); return od, out
    if not DRY:
        navs, _ = paths_run(T, P, U, RT, skip_main=True)
        navs[S.pkey(*S.MAIN)] = nav
    fe = od / f'e50_{ACCT_OF[VER]}.csv.gz'                                         # 0050 含息（引擎面板 P.E50），report 用
    (e50.loc[D20:] if ACCT_OF[VER] == 'B' else e50.loc['2008-01-02':]).rename('e50').to_csv(fe, float_format='%.17g')
    res[cell] = {k: S.stats51(v, e50) for k, v in navs.items()}
    files += [fe, save_navs(cell, navs, od), save_trades(cell, lg, od)]
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    jdump(out, res)
    if not DRY:
        S.run_log_end(f'accept_{VER}', [out] + files, ok=True)
    print(VER, 'accept', res['ok'], res['runtime_s'], 's')
    return od, out


def run():
    assert VER in RUN_PLAN
    od = S.dry_dir(f'run_{VER}') if DRY else SER
    out = od / f'RUN_{VER}.json'
    if not DRY:
        S.refuse_if_exists(out)
        S.step_gate(OUT['precheck'], OUT['counts'], SER / 'ACCEPT_N_A.json', SER / 'ACCEPT_N_B.json')
        S.indep_gate(OUT['precheck'])
        gates(decompressed=False)
        T, P, U = engine(ACCT_OF[VER])
        S.run_log_start(f'run_{VER}')
        RT, rev = rt_for(VER, P)
        e50 = pd.Series(P.E50, index=P.IDX)
    else:
        T = P = U = RT = None; e50 = dry_e50()
    res = dict(step=f'run_{VER}', dry=DRY, ver=VER, cells={}); files = []
    var = variant_rts(RT, P, U) if (VER == 'UDEL_A' and not DRY) else {}
    if not DRY and ACCT_OF[VER] == 'B':
        P.t0 = int(P.IDX.searchsorted(D20)); assert P.IDX[P.t0] == D20      # 主跑 B＝帳戶 2006-10-20 開張（同 B0-B；名單與 t0 無關）
    for cell in RUN_PLAN[VER]:
        if cell.startswith('M1'):
            navs, (lg, st, S2) = paths_run(T, P, U, RT) if not DRY else dry_paths(cell)
        elif cell.startswith('Sa'):
            if not DRY:
                src = S.sa_source(T._SRC); G = dict(T._G); exec(compile(src, '<simulate_sa>', 'exec'), G)
                tg = S.sa_targets()
                sa = S.sa_last_index(P, tg)
                nav, lg, st, S2 = sim_path(T, P, U, RT, *S.MAIN, sim=G['simulate_sa'], sa_last=sa)
                navs = {S.pkey(*S.MAIN): nav}
                z = lg[[int(j) in sa and int(e) <= sa[int(j)] < int(x) for j, e, x in zip(lg['j'], lg['ent_t'], lg['exit_t'])]]   # MON 建議 3
                res['cells'][cell] = dict(sa_targets=len(tg), sa_targets_in_panel=len(sa),
                                          sa_targets_not_in_panel=sorted(c for c in tg if c not in {str(P.COLS[j]) for j in sa}),
                                          n_zeroed=int(len(z)), zeroed=[dict(code=str(P.COLS[int(j)]), from_date=str(P.IDX[sa[int(j)] + 1].date())) for j in z['j']])
            else:
                navs, (lg, st, S2) = dry_paths(cell, main_only=True)
        else:
            if not DRY:
                rt = RT if cell == 'Sc' else var[cell][0]
                nav, lg, st, S2 = sim_path(T, P, U, rt, *S.MAIN)
                navs = {S.pkey(*S.MAIN): nav}
                if cell in var:
                    nt = dict(var[cell][1])
                    if cell == 'W':
                        fr = {tuple(v) for v in nt['front_cell_list']}                                     # MON R2：只數真正置前的（月, 代號）
                        nt['selected_front'] = sum(1 for x in S2['info'] for c in x['targets'] if (str(x['month']), c) in fr)
                        nt.pop('front_codes'); nt.pop('front_cell_list')
                    res['cells'].setdefault(cell, {})['note'] = nt
            else:
                navs, (lg, st, S2) = dry_paths(cell, main_only=True)
        res['cells'].setdefault(cell, {})['stats51'] = {k: S.stats51(v, e50) for k, v in navs.items()}
        files += [save_navs(cell, navs, od)]
        if lg is not None:
            files += [save_trades(cell, lg, od)]
        gc.collect()
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    jdump(out, res)
    if not DRY:
        S.run_log_end(f'run_{VER}', [out] + files)
    print(VER, 'run done', res['runtime_s'], 's')
    return od, out


def r2():
    assert VER in R2_PLAN
    cell = R2_PLAN[VER]
    od = S.dry_dir(f'r2_{VER}') if DRY else SER
    out = od / f'R2_{VER}.json'
    files = []
    if not DRY:
        S.refuse_if_exists(out)
        S.step_gate(OUT['precheck'], OUT['counts'], SER / 'ACCEPT_N_A.json', SER / 'ACCEPT_N_B.json')
        fz = S.r2_gate()
        plan = S.r2_plan(fz)
        res = dict(step=f'r2_{VER}', cell=cell, frozen=fz, plan=plan)
        if not plan['run']:
            S.run_log_start(f'r2_{VER}'); jdump(out, res); S.run_log_end(f'r2_{VER}', [out]); print(cell, plan['note']); return od, out
        gates(decompressed=False)
        T, P, U = engine('A')
        S.run_log_start(f'r2_{VER}')
        RT, rev = rt_for(VER, P)
        a, b, c, d = fz.split('-')
        import s17long as SL
        stlib = _E['K'].stlib; old = stlib.REV_CSV; stlib.REV_CSV = str(rev.path)
        try:
            F = SL.family(P, 'B2', defs=['STD', 'NOMU', 'SM3'])
        finally:
            stlib.REV_CSV = old
        sel = S.r2_selector(F['S'][S.A_DEF[a]], P, U, b, c, _E['cslib'], SL)
        nav, lg, st, S2 = sim_path(T, P, U, RT, *S.MAIN, sat_w=S.D_SATW[d], selector=sel)
        navs = {S.pkey(*S.MAIN): nav}; e50 = pd.Series(P.E50, index=P.IDX)
    else:
        res = dict(step=f'r2_{VER}', cell=cell, frozen='A2-B1-C3-D2（乾跑假設）', plan=dict(run=True, note='乾跑'), dry=True)
        navs, (lg, st, S2) = dry_paths(cell, main_only=True); e50 = dry_e50()
    res['stats51'] = {k: S.stats51(v, e50) for k, v in navs.items()}
    files = [save_navs(cell, navs, od)]
    jdump(out, res)
    if not DRY:
        S.run_log_end(f'r2_{VER}', [out] + files)
    print(cell, 'done')
    return od, out


# ---------------------------------------------------------------- 乾跑資料（固定種子；不載入面板）
def dry_idx():
    idx = pd.DatetimeIndex(pd.read_csv(S.DATA_FILES['K1 base_daily_v3.csv.gz'][0], usecols=['date'], parse_dates=['date'])['date'])
    return idx


def dry_e50():
    idx = dry_idx()
    return pd.Series(1e6 * np.exp(np.r_[0, np.cumsum(S.dry_seed(0, 0).normal(0.0003, 0.012, len(idx) - 1))]), index=idx)


def dry_paths(cell, main_only=False):
    idx = dry_idx(); ci = list(S.CELLS).index(cell) + 1; navs = {}
    for cap, s in ([S.MAIN] if main_only else S.PATHS):
        g = S.dry_seed(ci, S.PATHS.index((cap, s)) + 1)
        navs[S.pkey(cap, s)] = pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(0.0006, 0.014, len(idx) - 1))]), index=idx)
    return navs, (dry_trades(ci, idx), None, None)


def dry_trades(ci, idx):
    """乾跑的假交易明細（固定種子）：代號一半取自分類表（含新代號與既有代號補月）、一半取 1101～1199；B0 與 M1 共用前一半交易，其餘不同。"""
    cls, _, _ = S.reason_table()
    g0 = S.dry_seed(500); pool = sorted(cls)[:40] + [str(c) for c in range(1101, 1141)]
    base = pd.DataFrame(dict(code=g0.choice(pool, 120), ent=g0.integers(10, len(idx) - 40, 120)))
    g = S.dry_seed(600, ci)
    own = pd.DataFrame(dict(code=g.choice(pool, 60), ent=g.integers(10, len(idx) - 40, 60)))
    t = pd.concat([base, own], ignore_index=True)
    ext = t['ent'] + g.integers(5, 30, len(t)); cost = g.uniform(5e4, 1.5e5, len(t))
    return pd.DataFrame(dict(code=t['code'], sig_date=idx[t['ent'] - 1].strftime('%Y-%m-%d'), ent_date=idx[t['ent']].strftime('%Y-%m-%d'), exit_date=idx[ext].strftime('%Y-%m-%d'),
                             shares=1000, cost=cost, proceeds=cost * np.exp(g.normal(0.01, 0.15, len(t))), why=np.where(g.uniform(size=len(t)) < 0.03, 'delist', 'rule')))


# ================================================================ 7. report（只描述）
FILE_STEP = {'B0-A': 'accept_N_A', 'e50_A': 'accept_N_A', 'B0-B': 'accept_N_B', 'e50_B': 'accept_N_B', 'M1-A': 'run_UDEL_A', 'Sa-U': 'run_UDEL_A',
             'Sb1': 'run_UDEL_A', 'Sb2': 'run_UDEL_A', 'W': 'run_UDEL_A', 'M1-B': 'run_UDEL_B', 'Sc': 'run_UALL_A', 'Sa-N': 'run_N_A',
             'R2-N': 'r2_N_A', 'R2-U': 'r2_UDEL_A'}


def _reader(base):
    """MON A14：真跑時每個讀入檔須已 commit，且雜湊等於 RUN_LOG 該步驟結束列所記；乾跑只讀。"""
    def f(name, kind):
        path = base / (f'{kind}_{name}.csv.gz' if kind != 'e50' else f'e50_{name}.csv.gz')
        if not DRY:
            S.verified_file(FILE_STEP[name if kind != 'e50' else f'e50_{name}'], path)
        return path
    nav = lambda c: pd.read_csv(f(c, 'navs'), index_col=0, parse_dates=True)
    trades = lambda c: pd.read_csv(f(c, 'trades'), dtype={'code': str})
    e50 = lambda a: pd.read_csv(f(a, 'e50'), index_col=0, parse_dates=True)['e50']
    return nav, trades, e50


def bvol_ref(nav_main_A, starts):
    """MON A9（PREREG 3.7）：B-VOL（benchlib v1.5）；σ*＝V_N 主跑 A 全期簡單日報酬（benchlib.sigma_star_from_returns，√252）；各版共用同一個 σ*，只報告。
       starts：{帳戶: 起日}；回傳 dict(sigma_star, nav={帳戶: B-VOL 淨值（對齊策略日，遇缺沿用前值）})。"""
    sys.path.insert(0, str(S.RS / 'benchmark'))
    import benchlib as B
    n = pd.Series(nav_main_A, dtype=float)
    sig, nd = B.sigma_star_from_returns(n.pct_change().dropna(), str(n.index[0].date()), str(n.index[-1].date()))
    out = dict(sigma_star=float(sig), sigma_days=int(nd), nav={})
    for a, (st, idx) in starts.items():
        D = B._truncate_data(B.Data(start=pd.Timestamp(st)), idx[-1])
        bn = B.b_vol(D, sig)['nav']
        out['nav'][a] = bn.reindex(bn.index.union(idx)).ffill().reindex(idx)
    return out


def report(base=None):
    """第五節（只描述，不判定）：5.1 成對差（20 條中位數）與 B-VOL 對照、5.2 分段與逐年、5.3 機制拆解、5.4、5.5、5.7 敏感度與 S-a 2×2；固定措辭（第七節）。
       R2 兩格另由 report_r2 寫 RESULTS_R2.json（MON A11）。"""
    base = Path(base or SER)
    out = (base / 'RESULTS.json') if DRY else OUT['report']
    if not DRY:
        S.refuse_if_exists(out)
        gates(decompressed=False)                                                    # MON A14
        S.step_gate(OUT['precheck'], OUT['counts'], *[base / f'ACCEPT_{v}.json' for v in ACCEPT_VERS], *[base / f'RUN_{v}.json' for v in RUN_PLAN])
        S.run_log_start('report')
    rd, rt_, ee = _reader(base)
    E = {a: ee(a) for a in ('A', 'B')}
    res = dict(step='report', dry=DRY, N=S.ledger_N('S-SURV')[0], N_upper=S.ledger_N_upper()[0],
               wording='以部分補回的下市公司營收重算的部分偏誤估計；剩餘缺漏（2013～2018 為主）的影響方向與大小未知，所以不是下界，也不是上界。'
                       '2006～2010 的缺口不在本次量測內；2011～2012 只量到推算補回（R）的部分。')
    k0 = S.pkey(*S.MAIN)
    nbA = rd('B0-A')[k0]
    bv = bvol_ref(nbA, {'A': ('2008-01-02', nbA.index), 'B': (str(D20.date()), rd('B0-B')[k0].index)})
    res['B-VOL'] = dict(sigma_star=bv['sigma_star'], sigma_days=bv['sigma_days'], note='σ* 取 V_N 主跑 A 全期波動，各版共用同一條；只報告（PREREG 3.7）',
                        levels={a: S.stats51(bv['nav'][a], E[a]) for a in ('A', 'B')})

    def vs_bvol(n, a):
        x, y = S.stats51(n, E[a]), S.stats51(bv['nav'][a], E[a])
        return dict(cagr_diff=x['cagr'] - y['cagr'], sharpe_diff=x['sharpe'] - y['sharpe'], mdd_diff=x['mdd'] - y['mdd'])
    for acc, (b0, m1) in (('A', ('B0-A', 'M1-A')), ('B', ('B0-B', 'M1-B'))):
        nb, nm = rd(b0), rd(m1)
        res[f'5.1_{acc}'] = S.paired({k: nm[k] for k in nm.columns}, {k: nb[k] for k in nb.columns}, E[acc])
        res[f'5.1_{acc}']['main_levels'] = dict(B0=S.stats51(nb[k0], E[acc]), M1=S.stats51(nm[k0], E[acc]))
        res[f'5.1_{acc}']['vs_BVOL_main'] = dict(B0=vs_bvol(nb[k0], acc), M1=vs_bvol(nm[k0], acc))
        res[f'5.2_{acc}'] = dict(M1=S.stats52(nm[k0], E[acc], with_b_head=(acc == 'B')), B0=S.stats52(nb[k0], E[acc], with_b_head=(acc == 'B')))
    res['5.7'] = {}
    for c in ('Sa-N', 'Sa-U', 'Sb1', 'Sb2', 'Sc', 'W'):
        n = rd(c)[k0]
        res['5.7'][c] = dict(levels=S.stats51(n, E['A']), diff_vs_B0=S.paired({k0: n}, {k0: nbA}, E['A'])['median'], seg=S.stats52(n, E['A']), vs_BVOL=vs_bvol(n, 'A'))
    m1 = rd('M1-A')[k0]; sau = rd('Sa-U')[k0]
    res['5.7']['Sa_2x2'] = dict(note='年化（245 日）差：補資料效果＝M1-A − B0-A；出場估值效果（V_N 上）＝Sa-N − B0-A；出場估值效果（V_U-DEL 上）＝Sa-U − M1-A；兩者合併＝Sa-U − B0-A',
                                data_effect=S.paired({k0: m1}, {k0: nbA}, E['A'])['median']['cagr'],
                                exit_effect_on_N=res['5.7']['Sa-N']['diff_vs_B0']['cagr'],
                                exit_effect_on_U=S.paired({k0: sau}, {k0: m1}, E['A'])['median']['cagr'],           # MON A9
                                both=res['5.7']['Sa-U']['diff_vs_B0']['cagr'])
    # 5.3 機制拆解（主跑；交易明細）
    cls, otc_after, succ = S.reason_table()
    pv = S._prov('U1'); fill_codes = set(pv.loc[pv['fill_del'] == 1, 'code']); new_codes = set(pv.loc[(pv['fill_del'] == 1) & (pv['new_code'] == 1), 'code'])
    res['5.3'] = {}
    for acc, (b0, m1c) in (('A', ('B0-A', 'M1-A')), ('B', ('B0-B', 'M1-B'))):
        tx, tb = rt_(m1c), rt_(b0)
        nm = rd(m1c)[k0]
        res['5.3'][acc] = dict(mechanism=S.mechanism(tx, tb, fill_codes, new_codes, cls, otc_after, float(nm.iloc[-1] - nm.iloc[0])),
                               delist_held=dict(M1=S.delist_held(tx, cls), B0=S.delist_held(tb, cls)))
    cf = base / 'COUNTS.json' if DRY else OUT['counts']
    if cf.exists():
        cx = json.loads(cf.read_text())
        res['5.3']['months_list_differs'] = cx.get('5.3_months_list_differs'); res['5.3']['share_conversion'] = cx.get('5.3_share_conversion')
        res['5.4'] = cx.get('5.4'); res['5.5'] = cx.get('5.5_not_filled', {}).get('by_class'); res['5.6'] = cx.get('5.6_2018_11')
    elif not DRY:
        raise S.Refuse('COUNTS.json 不存在')
    res['W_wording'] = '若仍算不出的後來下市公司全部排在最前，年化會是 Y（極端情境，不是估計值，也不得稱為最壞或界限）'
    jdump(out, res)
    if not DRY:
        S.run_log_end('report', [out])
    print('report done')
    return out


def report_r2(base=None):
    """MON A11：5.8 另一步。R2-N、R2-U 都已跑（或依凍結格「無」／現行格免跑）之後才寫 RESULTS_R2.json；不得比較兩條規則誰較好（第四節）。"""
    base = Path(base or SER)
    out = base / 'RESULTS_R2.json'
    if not DRY:
        S.refuse_if_exists(out)
        gates(decompressed=False)
        S.step_gate(OUT['report'], base / 'R2_N_A.json', base / 'R2_UDEL_A.json')
        S.run_log_start('report_r2')
    rd, _, ee = _reader(base)
    eA = ee('A'); k0 = S.pkey(*S.MAIN)
    res = dict(step='report_r2', dry=DRY, note='R2-N、R2-U 只報告；不得用來支持或否定 R2008 的判定；R2-N 用 DIV-N0，不等於 R2008 凍結格（DIV-U1）的數字，不得直接相減', cells={})
    for c, v in (('R2-N', 'N_A'), ('R2-U', 'UDEL_A')):
        x = json.loads((base / f'R2_{v}.json').read_text())
        d = dict(plan=x.get('plan'), frozen=x.get('frozen'))
        if x.get('plan', {}).get('run'):
            n = rd(c)[k0]
            d.update(stats51=S.stats51(n, eA), seg=S.stats52(n, eA))
        res['cells'][c] = d
    if all(res['cells'][c].get('stats51') for c in ('R2-N', 'R2-U')):
        res['R2_U_minus_R2_N'] = S.paired({k0: rd('R2-U')[k0]}, {k0: rd('R2-N')[k0]}, eA)['median']
    jdump(out, res)
    if not DRY:
        S.run_log_end('report_r2', [out])
    return out


def mkdeps():
    """MON A12：產生 DEPS.sha256（兩種帳戶、R2、B-VOL 會載入的倉庫內模組；只 import，不載入面板）。送審後鎖定，之後每一步嚴格核對。"""
    for d in ('long_tool', 's154_long_horizon', 'long_s17', 's75_continuous_2008_2026'):
        sys.path.insert(0, str(S.AG / d))
    sys.path.insert(0, str(S.RS / 'benchmark'))
    import longtool, s154lib, s17long, s75lib, benchlib  # noqa: F401
    mods = sorted(set(S.dep_modules()) | set(S.TEXT_LOADED))
    S.DEPS.write_text(''.join(f'{S.sha(S.RS / m)}  {m}\n' for m in mods), encoding='utf-8')
    print('DEPS.sha256', len(mods), 'modules', S.sha(S.DEPS))


# ================================================================ 入口
def selftest():
    sys.path.insert(0, str(S.AG / 'long_tool'))
    import longtool as T                               # 只 import，不載入面板
    src = S.sa_source(T._SRC)
    compile(src, '<simulate_sa>', 'exec')
    print('selftest ok: S-a patch points unique', S.sha_stream([src.encode()])[:12])


def dry_all():
    """乾跑：accept（N_A、N_B）、run（四個版本）、r2（兩個）→ 合到一個目錄 → report；檢查結構後刪除。"""
    global VER
    od = S.dry_dir('all')
    for v in ACCEPT_VERS:
        VER = v; d, f = accept(); [shutil.copy(x, od / x.name) for x in d.iterdir()]; shutil.rmtree(d)
    for v in RUN_PLAN:
        VER = v; d, f = run(); [shutil.copy(x, od / x.name) for x in d.iterdir()]; shutil.rmtree(d)
    for v in R2_PLAN:
        VER = v; d, f = r2(); [shutil.copy(x, od / x.name) for x in d.iterdir()]; shutil.rmtree(d)
    rf = report(od)
    rr = report_r2(od)
    assert set(json.loads(rr.read_text())['cells']) == {'R2-N', 'R2-U'}
    x = json.loads(rf.read_text())
    assert set(x['5.1_A']['by_path']) == {S.pkey(c, s) for c, s in S.PATHS} and x['5.1_B']['n'] == 20
    assert set(x['5.7']) >= {'Sa-N', 'Sa-U', 'Sb1', 'Sb2', 'Sc', 'W', 'Sa_2x2'}
    assert 'B-VOL' in x and x['B-VOL']['sigma_star'] > 0 and 'exit_effect_on_U' in x['5.7']['Sa_2x2']
    assert all(x['5.3'][a]['mechanism']['new_in_X']['all']['n'] > 0 and x['5.3'][a]['mechanism']['dropped_from_B0']['all']['n'] > 0 for a in ('A', 'B'))
    for f in od.iterdir():
        assert f.stat().st_size <= 5 * 2 ** 20
    summ = dict(M1A_minus_B0A_cagr_median=x['5.1_A']['median']['cagr'], M1B_minus_B0B_cagr_median=x['5.1_B']['median']['cagr'],
                n_files=len(list(od.iterdir())), content_sha256=S.sha(rf))
    print('DRY SUMMARY', json.dumps(summ, ensure_ascii=False))
    shutil.rmtree(od, ignore_errors=True)
    print('dry ok (output removed)')


if __name__ == '__main__':
    if STEP == '--selftest':
        selftest()
    elif STEP == '--dry' or (DRY and STEP in ('accept', 'run', 'r2', 'report', 'report_r2', 'all')):
        dry_all()
    elif STEP == 'precheck':
        precheck()
    elif STEP == 'lists':
        lists()
    elif STEP == 'counts':
        counts()
    elif STEP == 'accept':
        accept()
    elif STEP == 'run':
        run()
    elif STEP == 'r2':
        r2()
    elif STEP == 'report':
        report()
    elif STEP == 'report_r2':
        report_r2()
    elif STEP == '--mkdeps':
        mkdeps()
    else:
        print(__doc__)
