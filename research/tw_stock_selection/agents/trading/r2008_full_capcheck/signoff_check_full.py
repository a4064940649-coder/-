#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R2008-FULL（2008～2026 全期版）容量檢核簽核用的核對程式。照同目錄 SIGNOFF_CRITERIA_r4.md；欄位對齊 capcheck_full.py（事前登記 v3）。
  python3 -I -B signoff_check_full.py [--ref-dir agents/r2008_full] [--out 草稿] [--no-git] [--date ...]
只讀 CAPCHECK_FULL.json、CAPCHECK_FULL.sha256、RUN_LOG.jsonl 的 capcheck_full 結束列；另對 PREREG.txt、CODE.sha256 取雜湊，
用 ast 取 capcheck_full.py 檔頭（不執行、不 import r2008 程式）。不讀任何報酬，不讀原始資料。
只 import agents/trading/r2008_capcheck/signoff_check.py 的共用小工具，不改那一支。
門檻照事前登記 3.6：#3 全期中位數 ≥ 60% 且 ≥60% 日數占比 ≥ 2/3；#4 (A)、(B) 全期中位數都 ≥ 80%；#9 D1 格只算 2020-10-26 以前、≥ 2/3；判定路徑 12 條。
結果三種：過、不過（不簽）、提問（先問稽核部，不是門檻）。"""
import argparse, importlib.util, json, os, re, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
_sp = importlib.util.spec_from_file_location('signoff_check', os.path.join(HERE, '..', 'r2008_capcheck', 'signoff_check.py'))
SC = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(SC)
REF_DEFAULT = os.path.normpath(os.path.join(HERE, '..', '..', 'r2008_full'))
WINDOW = ['2008-01-02', '2026-10-22']; MONTHS = 226; ODD = '2020-10-26'
EARLY_LIST_SHA = '847b68112cafa6e9662aac87128aeb32d1fc1968a9ea913325694694ab3111cc'
E50_TO_2018_SHA = 'dcf0722dbb57df309e7d5276787fc1a3bb80a987014ffc2bd0837038119fbcc6'
CELLS, ALL_PATHS, JUDGE_PATHS, num, Rep = SC.CELLS, SC.ALL_PATHS, SC.JUDGE_PATHS, SC.num, SC.Rep
ERA = ('pre_2020_10_26', 'from_2020_10_26'); SEG3 = ('y2008_2012', 'y2013_2018', 'y2019_2026'); SEGS = ERA + SEG3; ALLSEG = ('all',) + SEGS
FB = ('#3', '#4a', '#4b', '#9')
REQUIRED = ['#1_target_per_stock', '#2_lot_value', '#3_fill_ratio', '#3_by_segment', '#3_pass', '#4_held_over_nominal', '#4b_in_list', '#4_by_segment', '#4a_pass', '#4b_pass', '#4_pass',
            '#5_amt_lt_10m_share', '#6_participation', '#7_limits', '#8_disposal_hits', '#8_full_delivery', '#11_min_fee', '#9_pass', '#E50_near0_share',
            'n_buy_attempts', 'n_exec_days', 'excluded_from_3', 'pre_era_alone', 'post_era_alone']
SUB = {'#1_target_per_stock': ['min', 'median', 'c_account_ratio_median', 'c_account_ratio_min'], '#2_lot_value': ['median', 'p75', 'p90'],
       '#3_fill_ratio': ['median', 'min', 'share_ge60', 'n_days'], '#3_by_segment': list(SEGS), '#4_held_over_nominal': ['median', 'min', 'n'],
       '#4b_in_list': ['median', 'min', 'n', 'n_months_offlist_full_not_counted'], '#4_by_segment': list(SEGS), '#5_amt_lt_10m_share': list(ALLSEG), '#6_participation': list(ALLSEG),
       '#7_limits': ['blk_limup', 'sell_defer_limdn', 'sell_defer_noopen', 'max_defer_days', 'q4_2008_deferred_sells', 'q4_2008_max_defer_days'],
       '#11_min_fee': ['n_lt_50125', 'n_lt_23392', 'fee_share_28', 'fee_share_60'], '#E50_near0_share': list(ALLSEG), 'excluded_from_3': ['noslot', 'noopen', 'limup'],
       'pre_era_alone': ['#3_pass', '#4_pass'], 'post_era_alone': ['#3_pass', '#4_pass']}


def r3_pass(x):
    x = x or {}
    return bool((x.get('n_days') or 0) > 0 and num(x.get('median')) and num(x.get('share_ge60')) and x['median'] >= 0.6 and x['share_ge60'] >= 2 / 3)


def ab_pass(d):
    d = d or {}
    return bool(num(d.get('median')) and (d.get('n') or 0) > 0 and d['median'] >= 0.8)


def recalc_path(p, is_d1):
    pa = ab_pass(p.get('#4_held_over_nominal')); pb = ab_pass(p.get('#4b_in_list'))
    if is_d1:
        s9 = p.get('#9_e50_lot_share'); p9 = bool(num(s9) and (p.get('#9_n_days_pre_oddlot') or 0) > 0 and s9 >= 2 / 3)
    else:
        p9 = True
    return {'#3': r3_pass(p.get('#3_fill_ratio')), '#4a': pa, '#4b': pb, '#4': bool(pa and pb), '#9': p9}


def era_alone(p, e):
    """某一時代單獨看：#3 用該段數字照同一門檻；#4 用該段兩口徑。回傳 (#3, #4, 程式自己記的兩口徑旗標是否與數字一致)。"""
    s3 = (p.get('#3_by_segment') or {}).get(e); s4 = (p.get('#4_by_segment') or {}).get(e) or {}
    a, b = ab_pass(s4.get('A')), ab_pass(s4.get('B'))
    return r3_pass(s3), bool(a and b), (s4.get('pass_A') is a and s4.get('pass_B') is b)


def rng(v):
    v = [x for x in v if num(x)]
    return None if not v else (round(min(v), 4), round(statistics.median(v), 4), round(max(v), 4))


def check(cap, cap_sha, sha_line, ref=None, definitions_src=None, git_order=None, runlog=None, sha_file_sha=None):
    """runlog＝RUN_LOG 的 capcheck_full 結束列 outputs（dict：檔名→雜湊）；None＝沒給。sha_file_sha＝CAPCHECK_FULL.sha256 這個檔本身的雜湊。"""
    R = Rep(); S = {}
    R.ok('F1', cap.get('dry') is False, '不是乾跑', f"dry＝{cap.get('dry')!r}")
    R.ok('F2', bool(sha_line) and cap_sha == sha_line, '容量檔雜湊與 CAPCHECK_FULL.sha256 相同', '容量檔雜湊與 sha 檔不同')
    if ref is None: R.add('F3', '提問', '沒有給現行雜湊，未核')
    else:
        bad = [k for k, v in (('PREREG', cap.get('PREREG_sha256')), ('CODE', (cap.get('provenance') or {}).get('CODE_sha256'))) if not v or v != ref.get(k)]
        R.ok('F3', not bad, 'PREREG、CODE 雜湊都與現行相同（PERIODS 不適用於全期版）', '不同：' + '、'.join(bad))
    cells = cap.get('cells') or {}; f4 = []
    if set(cells) != set(CELLS): f4.append(f'格數 {len(cells)}')
    badp = [c for c, v in cells.items() if set(v.get('paths') or {}) != set(ALL_PATHS)]
    if badp: f4.append(f'路徑不是 20 條的格 {len(badp)} 個')
    if list(cap.get('window') or []) != WINDOW: f4.append(f"window {cap.get('window')} 不是 {WINDOW}")
    R.ok('F4', not f4, '36 格 × 20 條，期間 2008-01-02～2026-10-22', '；'.join(f4))
    skip = ('/definitions', '/odd_lot', '/hashes', '/provenance', '/note_1', '/summary/all_36_flagged_rule')
    hits = [p for p, k, v in SC.walk_keys(cap) if SC.BAD_KEY.search(str(k)) and not p.startswith(skip)]
    code_like = [p for p, k, v in SC.walk_keys(cap) if isinstance(v, str) and re.fullmatch(r'\d{4,6}', v) and not p.startswith(skip)]
    R.ok('F5', not hits and not code_like, '沒有報酬、淨值、代號類的欄位', f'可疑欄位 {hits[:5]}；像代號的值 {code_like[:5]}')
    if git_order is None: R.add('F6', '提問', '沒有查 git 紀錄（需人工核對 capcheck_full.py 的 commit 早於容量檔）')
    else: R.ok('F6', git_order[0], git_order[1], git_order[1])
    if definitions_src is None: R.add('F7', '提問', '沒有給 capcheck_full.py 檔頭，未核')
    else: R.ok('F7', (cap.get('definitions') or '').strip() == definitions_src.strip(), 'definitions 與 capcheck_full.py 檔頭相同', 'definitions 與檔頭不同')
    hs = cap.get('hashes') or {}
    if runlog is None: R.add('F8', '提問', '沒有給 RUN_LOG 的 capcheck_full 結束列，未核')
    else:
        bad = []
        if runlog.get('CAPCHECK_FULL.json') != cap_sha: bad.append('容量檔')
        if sha_file_sha is not None and runlog.get('CAPCHECK_FULL.sha256') != sha_file_sha: bad.append('.sha256 檔')
        if not hs.get('e50raw_series_sha256') or runlog.get('capcheck_full_e50raw.csv') != hs.get('e50raw_series_sha256'): bad.append('0050 序列檔')
        R.ok('F8', not bad, '容量檔、.sha256 檔、0050 序列檔的雜湊都等於 RUN_LOG 結束列', '與 RUN_LOG 結束列不同：' + '、'.join(bad))
    f9 = [k for k in ('e50raw_series_sha256', 'e50raw_to_2018_12_28_sha256', 'early_daily_files_sha256_of_list', 'e50_ohlc_sha256') if not hs.get(k)]
    if hs.get('early_daily_files_sha256_of_list') and hs['early_daily_files_sha256_of_list'] != EARLY_LIST_SHA: f9.append('早期日 K 檔案清單雜湊不等於 R2008 記錄值')
    if hs.get('e50raw_to_2018_12_28_sha256') and hs['e50raw_to_2018_12_28_sha256'] != E50_TO_2018_SHA: f9.append('截到 2018-12-28 的序列雜湊不等於 R2008 記錄值')
    R.ok('F9', not f9, '0050 早期價格的四個雜湊都有記；檔案清單與截到 2018-12-28 的序列都等於 R2008 記錄值', '；'.join(map(str, f9)))
    ol = cap.get('odd_lot') or {}
    R.ok('F10', isinstance(ol, dict) and str(ol.get('boundary')) == ODD and str(ol.get('engine_cslib_ODD_DATE'))[:10] == ODD, '整股時代邊界與引擎值都是 2020-10-26', f'odd_lot＝{ol!r}'[:200])

    miss, rng_bad, mism, seg_bad = [], [], [], []
    flagc = {}; fbc = {k: [] for k in FB}; pre_c, post_c = [], []; max_days = 0; n_empty = 0; zero_era = []
    agg = dict(p6_all=[], p6_2019=[], p6_034_2019=[], e50_d2=[], e50_d1=[], n5=0, n5_2019=0, nj=0, limup=[], limdn=[], noopen_sell=[], maxdefer=[], q4n=[], q4max=[], disp=[],
               ex_noslot=[], ex_noopen=[], ex_limup=[], lt50=0, lt23=0, n9=[], m3=[], s3=[], m3_pre=[], m3_post=[], bn=[])
    for c in CELLS:
        if c not in cells: continue
        d1 = c.endswith('D1'); pv = cells[c].get('paths') or {}; fails = []; fb = {k: [] for k in FB}; n100 = []; npre = []; npost = []
        for k in ALL_PATHS:
            p = pv.get(k)
            if p is None: continue
            tag = f'{c} {k}'; judge = k in JUDGE_PATHS; empty = not p.get('n_buy_attempts')
            mine = recalc_path(p, d1)
            for kk in ('#3', '#4a', '#4b', '#4', '#9'):
                if p.get(f'{kk}_pass') is not mine[kk]: mism.append(f"{tag} {kk}_pass：檔 {p.get(f'{kk}_pass')!r}、重算 {mine[kk]}")
            okp = mine['#3'] and mine['#4'] and mine['#9']
            if empty:
                n_empty += 1
            else:
                for f in REQUIRED:
                    if f not in p: miss.append(f'{tag} {f}'); continue
                    for sk in SUB.get(f, []):
                        if not isinstance(p[f], dict) or sk not in p[f]: miss.append(f'{tag} {f}.{sk}')
                if d1:
                    for f in ('#9_e50_lot_share', '#9_n_days_pre_oddlot'):
                        if f not in p: miss.append(f'{tag} {f}')
                r3 = p.get('#3_fill_ratio') or {}; seg3 = p.get('#3_by_segment') or {}; seg4 = p.get('#4_by_segment') or {}
                for nm, d in [('all', r3)] + [(e, seg3.get(e) or {}) for e in SEGS]:
                    for f in ('median', 'min', 'share_ge60', 'n_days'):
                        if f not in d: miss.append(f'{tag} #3.{nm}.{f}')
                    for f in ('median', 'min', 'share_ge60'):
                        v = d.get(f)
                        if v is not None and (not num(v) or v < -1e-12 or v > 1 + 1e-9): rng_bad.append(f'{tag} #3.{nm}.{f}＝{v}')
                nd = lambda e: int((seg3.get(e) or {}).get('n_days') or 0)
                if all(isinstance(seg3.get(e), dict) for e in SEGS):
                    if nd(ERA[0]) + nd(ERA[1]) != int(r3.get('n_days') or 0): seg_bad.append(f'{tag} #3 兩時代日數相加 ≠ 全期')
                    if sum(nd(e) for e in SEG3) != int(r3.get('n_days') or 0): seg_bad.append(f'{tag} #3 三年代日數相加 ≠ 全期')
                for nm, A, B in [('all', p.get('#4_held_over_nominal') or {}, p.get('#4b_in_list') or {})] + [(e, (seg4.get(e) or {}).get('A') or {}, (seg4.get(e) or {}).get('B') or {}) for e in SEGS]:
                    if nm != 'all':
                        for f in ('A', 'B', 'pass_A', 'pass_B'):
                            if f not in (seg4.get(nm) or {}): miss.append(f'{tag} #4.{nm}.{f}')
                    for f in ('median', 'min'):
                        if A.get(f) is not None and (not num(A[f]) or A[f] < -1e-12): rng_bad.append(f'{tag} #4(A).{nm}.{f}＝{A[f]}')
                        if B.get(f) is not None and (not num(B[f]) or B[f] < -1e-12 or B[f] > 1 + 1e-9): rng_bad.append(f'{tag} #4(B).{nm}.{f}＝{B[f]}')
                for e in ALLSEG:
                    v5 = (p.get('#5_amt_lt_10m_share') or {}).get(e)
                    if v5 is not None and (not num(v5) or v5 < 0 or v5 > 1): rng_bad.append(f'{tag} #5.{e}＝{v5}')
                    d6 = (p.get('#6_participation') or {}).get(e) or {}
                    for f in ('share_amt_over_1pct', 'share_amt_over_0_34pct'):
                        if f not in d6: miss.append(f'{tag} #6.{e}.{f}')
                        elif d6[f] is not None and (not num(d6[f]) or d6[f] < 0 or d6[f] > 1 + 1e-9): rng_bad.append(f'{tag} #6.{e}.{f}＝{d6[f]}')
                    de = (p.get('#E50_near0_share') or {}).get(e) or {}
                    for f in ('share', 'n_days'):
                        if f not in de: miss.append(f'{tag} #E50.{e}.{f}')
                    if de.get('share') is not None and (not num(de['share']) or de['share'] < 0 or de['share'] > 1): rng_bad.append(f'{tag} #E50.{e}＝{de.get("share")}')
                s9 = p.get('#9_e50_lot_share')
                if s9 is not None and (not num(s9) or s9 < 0 or s9 > 1): rng_bad.append(f'{tag} #9＝{s9}')
                ints = dict(p.get('#7_limits') or {}); ints.update(p.get('excluded_from_3') or {}); ints.update(disp=p.get('#8_disposal_hits'), n_exec_days=p.get('n_exec_days'))
                for kk, v in ints.items():
                    if v is not None and (not num(v) or v < 0): rng_bad.append(f'{tag} {kk}＝{v}')
                for e, fld in ((ERA[0], 'pre_era_alone'), (ERA[1], 'post_era_alone')):
                    a3, a4, cons = era_alone(p, e); rec = p.get(fld) or {}
                    if rec.get('#3_pass') is not a3 or rec.get('#4_pass') is not a4: mism.append(f'{tag} {fld}：檔 {rec!r}、重算 #3 {a3}、#4 {a4}')
                    if not cons: mism.append(f'{tag} #4_by_segment.{e} 的 pass_A／pass_B 與數字不一致')
                    if judge and okp and not (a3 and a4):
                        (npre if e == ERA[0] else npost).append(k)
                        if nd(e) == 0: zero_era.append(f'{tag} {e}')
                if judge:
                    agg['nj'] += 1; max_days = max(max_days, int(p.get('n_exec_days') or 0))
                    P6 = p.get('#6_participation') or {}; P5 = p.get('#5_amt_lt_10m_share') or {}; L7 = p.get('#7_limits') or {}; E = p.get('excluded_from_3') or {}; F11 = p.get('#11_min_fee') or {}
                    agg['p6_all'].append((P6.get('all') or {}).get('share_amt_over_1pct')); agg['p6_2019'].append((P6.get('y2019_2026') or {}).get('share_amt_over_1pct'))
                    agg['p6_034_2019'].append((P6.get('y2019_2026') or {}).get('share_amt_over_0_34pct'))
                    agg['e50_d1' if d1 else 'e50_d2'].append(((p.get('#E50_near0_share') or {}).get('all') or {}).get('share'))
                    if num(P5.get('all')) and P5['all'] > 0.10: agg['n5'] += 1
                    if num(P5.get('y2019_2026')) and P5['y2019_2026'] > 0.10: agg['n5_2019'] += 1
                    for a_, b_ in (('limup', 'blk_limup'), ('limdn', 'sell_defer_limdn'), ('noopen_sell', 'sell_defer_noopen'), ('maxdefer', 'max_defer_days'), ('q4n', 'q4_2008_deferred_sells'), ('q4max', 'q4_2008_max_defer_days')):
                        agg[a_].append(L7.get(b_))
                    agg['disp'].append(p.get('#8_disposal_hits'))
                    for sk in ('noslot', 'noopen', 'limup'): agg['ex_' + sk].append(E.get(sk))
                    agg['lt50'] += int(F11.get('n_lt_50125') or 0); agg['lt23'] += int(F11.get('n_lt_23392') or 0)
                    agg['m3'].append(r3.get('median')); agg['s3'].append(r3.get('share_ge60')); agg['m3_pre'].append((seg3.get(ERA[0]) or {}).get('median')); agg['m3_post'].append((seg3.get(ERA[1]) or {}).get('median'))
                    agg['bn'].append((p.get('#4b_in_list') or {}).get('n'))
                    if d1: agg['n9'].append(p.get('#9_n_days_pre_oddlot'))
            if judge:
                if not okp: fails.append(k)
                for kk in FB:
                    if not mine[kk]: fb[kk].append(k)
            if k.startswith('100萬') and not okp: n100.append(k)
        cv = cells[c]; flagc[c] = bool(fails)
        for kk in FB:
            if fb[kk]: fbc[kk].append(c)
        if npre: pre_c.append(c)
        if npost: post_c.append(c)
        for f, mine_l in (('failed_judge_paths', fails), ('note_100w_fail', n100), ('note_pre_era_alone_fail', npre), ('note_post_era_alone_fail', npost)):
            if f not in cv: miss.append(f'{c} {f}')
            elif sorted(cv[f]) != sorted(mine_l): mism.append(f'{c} {f}：檔 {cv[f]}、重算 {mine_l}')
        for kk in FB:
            if sorted((cv.get('failed_by') or {}).get(kk, ['?'])) != sorted(fb[kk]): mism.append(f'{c} failed_by.{kk}')
        if cv.get('capacity_unexecutable') is not bool(fails): mism.append(f'{c} capacity_unexecutable')
    flag = [c for c in CELLS if flagc.get(c)]; d1n = sum(c.endswith('D1') for c in flag); d2n = sum(c.endswith('D2') for c in flag)
    sm = cap.get('summary') or {}; sm_bad = []
    for k, v in dict(n_flagged=len(flag), flagged=sorted(flag), flagged_D1=d1n, flagged_D2=d2n, D2_2_a_condition=(d1n - d2n) >= 3, all_36_flagged=(len(flag) == 36),
                     n_cells_with_pre_era_alone_fail=len(pre_c), n_cells_with_post_era_alone_fail=len(post_c)).items():
        fv = sorted(sm[k]) if isinstance(sm.get(k), list) else sm.get(k, '缺')
        if fv != v or (isinstance(v, bool) and not isinstance(fv, bool)): sm_bad.append(f'summary.{k}：檔 {sm.get(k, "缺")!r}、重算 {v!r}')
    for kk in FB:
        if sorted((sm.get('flagged_by') or {}).get(kk, ['?'])) != sorted(fbc[kk]): sm_bad.append(f'summary.flagged_by.{kk}')
    top_miss = [k for k in ('definitions', 'odd_lot', 'hashes', 'provenance', 'window', 'summary', 'n_e50raw_pre2015') if k not in cap]
    R.ok('必報欄位', not miss and not top_miss, '每條非空路徑的判定三項、五段分段、只報告項目（#1、#2、#5～#8、#11、0050 接近 0）與時代單獨看兩組都在', f'缺 {len(miss) + len(top_miss)} 處：{(top_miss + miss)[:6]}')
    R.ok('過關旗標重算', not mism, '逐路徑旗標、時代單獨看旗標、各格 failed_judge_paths／failed_by／capacity_unexecutable／100 萬加註／兩個時代加註都與重算相同', f'不一致 {len(mism)} 處：{mism[:6]}')
    R.ok('summary 重算', not sm_bad, 'n_flagged、flagged、flagged_by、D1／D2、D2-2 (a)、兩個時代格數、all_36_flagged 都與重算相同', '；'.join(sm_bad[:6]))
    R.ok('數值範圍', not rng_bad, '比例都在 0～1（#4 的 (A) 口徑可大於 1），次數沒有負數', f'{rng_bad[:6]}（共 {len(rng_bad)} 處）')
    R.ok('#3 分段日數', not seg_bad, '兩時代日數相加、三年代日數相加都等於全期', f'{seg_bad[:4]}（共 {len(seg_bad)} 處）')
    fd = {str(p.get('#8_full_delivery')) for c in cells.values() for p in (c.get('paths') or {}).values() if p.get('n_buy_attempts')}
    R.ok('#8 全額交割', bool(fd) and all('未排除' in x for x in fd), '寫「未排除」', f'值為 {sorted(fd)[:3]}')
    defs = str(cap.get('definitions') or '')
    R.add('#7 漲跌停幅度', '過' if ('7%' in defs and '3.5%' in defs) else '提問', '定義寫明用當時制度（7%、3.5%）' if ('7%' in defs and '3.5%' in defs) else '全期版檔頭只寫「定義照 R2008 capcheck.py」，沒有直接寫 7%、3.5%；請稽核部確認引擎口徑與 R2008 相同（v3 口徑）')
    R.add('執行日數', '過' if max_days <= MONTHS * 1.5 else '提問', f'判定路徑最多 {max_days} 個執行日，全期約 {MONTHS} 個月')
    if zero_era: R.add('時代沒有執行日', '提問', f'被加註的路徑中，該時代日數為 0（是沒有資料，不是買不滿）：{zero_era[:6]}')
    S.update(flagged=flag, n_flagged=len(flag), flagged_D1=d1n, flagged_D2=d2n, D2_2_a=(d1n - d2n) >= 3, all36=(len(flag) == 36), n_cells=len(cells), flagged_by={k: len(v) for k, v in fbc.items()},
             pre_cells=pre_c, post_cells=post_c, n100_cells=sum(1 for c in cells.values() if c.get('note_100w_fail')), n_empty=n_empty, nj=agg['nj'], n5=agg['n5'], n5_2019=agg['n5_2019'],
             lt50=agg['lt50'], lt23=agg['lt23'], **{k: rng(v) for k, v in agg.items() if isinstance(v, list)})
    return R, S


def draft(R, S, cap_sha, ref, crit_sha, date):
    ok = R.n('不過') == 0 and R.n('提問') == 0
    L = ['R2008-FULL（2008～2026 全期版）容量檢核簽核（草稿，由 signoff_check_full.py 產生；交易研究員看過後才另存成簽核檔）', '職位：交易研究員', f'日期：{date}',
         '容量檔：agents/r2008_full/CAPCHECK_FULL.json', f'容量檔 sha256：{cap_sha}', f"PREREG sha256：{(ref or {}).get('PREREG', '未取')}", f"CODE.sha256 檔的 sha256：{(ref or {}).get('CODE', '未取')}",
         f'簽核準則：agents/trading/r2008_full_capcheck/SIGNOFF_CRITERIA_r4.md，sha256 {crit_sha or "未取"}',
         '簽核：' + ('通過' if ok else '不通過') + ('' if ok else f"　※ 不過 {R.n('不過')} 項、提問 {R.n('提問')} 項；提問要先由稽核部或總監處理，處理完才可定稿"),
         '性質：全期版沒有未看過的資料，結果一律是樣本內描述（D-375 ③）；簽的是容量檔可用，不是驗證。',
         '事前已知：滾動推進 2025 折 36 格都未被標（由稽核部回應得知），這次簽核不是盲的。', '', '一、逐項'] + [f'{a} {b}：{c}' for a, b, c in R.rows] + ['',
         '二、旗標重算', f"被標「容量不可執行」：{S['n_flagged']}／{S['n_cells']} 格；D1 {S['flagged_D1']} 格、D2 {S['flagged_D2']} 格；D2-2 (a) 條件 {'成立' if S['D2_2_a'] else '不成立'}；36 格全被標：{'是' if S['all36'] else '否'}",
         f"各項標掉的格數：{S['flagged_by']}；100 萬路徑不過而加註的格數：{S['n100_cells']}（不淘汰）；沒有任何買進的空路徑：{S['n_empty']} 條", '',
         '三、判定項的數字（判定路徑；最小／中位／最大；只是摘要，判定以旗標為準）', f"#3 全期中位數 {S['m3']}；達 60% 日數占比 {S['s3']}；整股時代中位數 {S['m3_pre']}；零股時代中位數 {S['m3_post']}",
         f"#4(B) 有效月數 {S['bn']}；#9 可用日數（D1，2020-10-26 以前）{S['n9']}", '',
         '四、揭露（不改變旗標）', f"全期過、但整股時代單獨看 #3 或 #4 不過：{len(S['pre_cells'])} 格 {S['pre_cells'][:12]}", f"全期過、但零股時代單獨看 #3 或 #4 不過：{len(S['post_cells'])} 格 {S['post_cells'][:12]}", '',
         '五、只報告項目的摘要（判定路徑；每條路徑的最小／中位／最大；合計數不是獨立事件，不列加總）',
         f"#5 成交值 < 1,000 萬名額占比超過 10% 的路徑：全期 {S['n5']}／{S['nj']} 條；2019～2026 {S['n5_2019']}／{S['nj']} 條",
         f"#6 買進金額超過當日成交值 1% 的占比：全期 {S['p6_all']}；2019～2026 {S['p6_2019']}；2019～2026 超過 0.34%（僅供參考）{S['p6_034_2019']}",
         f"#7 開盤漲停不買 {S['limup']} 次；跌停順延 {S['limdn']} 次；無開盤價而賣不掉 {S['noopen_sell']} 次；最長順延 {S['maxdefer']} 天；2008 年第四季順延 {S['q4n']} 次、最長 {S['q4max']} 天",
         f"#3 排除：名額已滿 {S['ex_noslot']}、無開盤價 {S['ex_noopen']}、開盤漲停 {S['ex_limup']} 次", f"#8 處置命中 {S['disp']} 次（上市官方名單）；全額交割、停牌：未排除",
         f"#11 小額筆數（判定路徑合計）：< 50,125 元 {S['lt50']} 筆、< 23,392 元 {S['lt23']} 筆；六折門檻與分母口徑同 R2008（D-338 ③）",
         f"0050 接近 0 的月份占比（全期）：D2 格 {S['e50_d2']}；D1 格（同欄照列，不解讀）{S['e50_d1']}", '#1、#2：有報，不評論格間大小', '',
         '六、不簽的理由'] + ([f'{a}：{c}' for a, b, c in R.rows if b == '不過'] or ['無']) + ['', '七、要先問的事'] + ([f'{a}：{c}' for a, b, c in R.rows if b == '提問'] or ['無']) + ['',
         '八、結論須說明的事項與附帶意見：由交易研究員對照準則第五節另寫', '', '九、我沒有做的事', '沒有讀任何報酬或淨值；沒有讀原始資料；沒有改容量檔；稽核部抽核另行；簽核後不看 full.py 的輸出。']
    return '\n'.join(L) + '\n'


LOCKED_BEFORE = ('capcheck_full.py', 'CODE.sha256', 'PREREG.txt')      # r4：定版的 CODE.sha256、PREREG.txt 也要早於容量結果（稽核部建議）


def order_verdict(logs, capj):
    """logs＝{檔名: git log 列（新到舊，每列 [commit, 時間]）}；capj＝容量檔的 git log 列。每個檔最後一次 commit 都要早於容量檔第一次 commit，且不是同一個 commit。"""
    first = capj[-1]; bad = []; msg = []
    for f, lg in logs.items():
        if not lg: bad.append(f'{f} 沒有 commit 紀錄'); continue
        msg.append(f'{f} {lg[0][0][:8]}')
        if not (int(lg[0][1]) < int(first[1]) and lg[0][0] != first[0]): bad.append(f'{f} 最後一次 commit {lg[0][0][:8]} 不早於容量檔')
    return (not bad, ('；'.join(bad) if bad else '最後一次 commit：' + '、'.join(msg) + f'；都早於容量檔第一次 commit {first[0][:8]}'))


def git_order(ref_dir):
    try:
        def log(f):
            o = subprocess.run(['git', '-c', 'gc.auto=0', 'log', '--format=%H %ct', '--', f], cwd=ref_dir, capture_output=True, text=True, timeout=60).stdout.split('\n')
            return [x.split() for x in o if x.strip()]
        capj = log('CAPCHECK_FULL.json')
        if not capj: return (False, 'CAPCHECK_FULL.json 還沒有 commit')
        return order_verdict({f: log(f) for f in LOCKED_BEFORE}, capj)
    except Exception:                                                # noqa: BLE001
        return None


def read_runlog(path, step='capcheck_full'):
    if not os.path.exists(path): return None
    ends = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line: continue
        try: r = json.loads(line)
        except ValueError: continue
        if r.get('step') == step and r.get('event') == 'end': ends.append(r.get('outputs') or {})
    return ends[0] if len(ends) == 1 else None


def main(argv=None):
    ap = argparse.ArgumentParser(description='R2008-FULL 容量檢核簽核用核對')
    ap.add_argument('--ref-dir', default=REF_DEFAULT); ap.add_argument('--out', default=os.path.join(HERE, 'CAPCHECK_FULL_SIGNOFF_DRAFT.txt'))
    ap.add_argument('--no-git', action='store_true'); ap.add_argument('--date', default='')
    a = ap.parse_args(argv)
    capf = os.path.join(a.ref_dir, 'CAPCHECK_FULL.json'); shaf = os.path.join(a.ref_dir, 'CAPCHECK_FULL.sha256')
    if not os.path.exists(capf): raise SystemExit(f'找不到 {capf}（全期容量檢核還沒跑完或還沒提交）')
    with open(capf, encoding='utf-8') as fh: cap = json.load(fh)
    sha_line = open(shaf, encoding='utf-8').read().split()[0] if os.path.exists(shaf) else ''
    ref = {k: (SC.sha_file(os.path.join(a.ref_dir, f)) if os.path.exists(os.path.join(a.ref_dir, f)) else None) for k, f in (('PREREG', 'PREREG.txt'), ('CODE', 'CODE.sha256'))}
    cpy = os.path.join(a.ref_dir, 'capcheck_full.py'); dsrc = SC.docstring_of(cpy) if os.path.exists(cpy) else None
    crit = os.path.join(HERE, 'SIGNOFF_CRITERIA_r4.md')
    R, S = check(cap, SC.sha_file(capf), sha_line, ref=ref, definitions_src=dsrc, git_order=None if a.no_git else git_order(a.ref_dir),
                 runlog=read_runlog(os.path.join(a.ref_dir, 'RUN_LOG.jsonl')), sha_file_sha=SC.sha_file(shaf) if os.path.exists(shaf) else None)
    for it, stt, msg in R.rows: print(f'[{stt}] {it}：{msg}')
    print(f"合計：過 {R.n('過')}、不過 {R.n('不過')}、提問 {R.n('提問')}")
    with open(a.out, 'w', encoding='utf-8') as fh: fh.write(draft(R, S, SC.sha_file(capf), ref, SC.sha_file(crit) if os.path.exists(crit) else None, a.date))
    print('草稿已寫：', a.out)
    return 0 if R.n('不過') == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
