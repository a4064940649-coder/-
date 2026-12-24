#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R2008 容量檢核簽核用的核對小程式（交易研究員）。照 SIGNOFF_CRITERIA_r2.md 的 F1～F7 與旗標重算。

  python3 -I -B signoff_check.py                 讀 agents/r2008_redo/CAPCHECK.json、CAPCHECK.sha256，印逐項結果，並寫簽核檔草稿
  python3 -I -B signoff_check.py --cap X --sha Y --ref-dir D --out 草稿路徑 --no-git

只做比對與計數：
  - 讀的內容只有容量檔與它的雜湊檔。為了 F3、F4、F7，另外對 PREREG.txt、PERIODS.txt、CODE.sha256、DEPS.sha256 取雜湊，
    讀 PERIODS.txt 的 DEV_START／DEV_END 兩行，並用 ast 取出 capcheck.py 的檔頭文字（不執行、不 import 任何 r2008 程式）。
  - 不讀任何報酬、淨值、名單；不改任何檔（只寫 --out 指定的草稿）。
  - 草稿不是簽核檔。簽核檔 agents/r2008_redo/CAPCHECK_SIGNOFF.txt 由交易研究員看過結果後另外寫。
門檻只用 PREREG 四之二：#3 中位數 ≥ 60% 且 ≥60% 日數占比 ≥ 2/3；#4 (A)、(B) 兩個中位數都 ≥ 80%（D-338）；#9 D1 格 ≥ 2/3、D2 不適用；
判定路徑＝200／300／500 萬 × 位移 0～3。結果分三種：過、不過（對應準則第五節，不簽）、提問（要先問稽核部，不是門檻）。"""
import argparse, ast, hashlib, json, math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REF_DEFAULT = os.path.normpath(os.path.join(HERE, '..', '..', 'r2008_redo'))
CAPS = (100, 150, 200, 300, 500); SHIFTS = (0, 1, 2, 3); JUDGE = (200, 300, 500)
pkey = lambda c, s: f'{c}萬|+{s}'
ALL_PATHS = [pkey(c, s) for s in SHIFTS for c in CAPS]
JUDGE_PATHS = [pkey(c, s) for s in SHIFTS for c in CAPS if c in JUDGE]
CELLS = [f'{a}-{b}-{c}-{d}' for a in ('A1', 'A2', 'A3') for b in ('B1', 'B2') for c in ('C3', 'C2', 'C1') for d in ('D1', 'D2')]
TH3_MED, TH3_SHARE, TH4, TH9 = 0.6, 2 / 3, 0.8, 2 / 3
BAD_KEY = re.compile(r'nav|return|cagr|sharpe|mdd|drawdown|pnl|報酬|淨值|損益|名單代號|代號', re.I)
REQUIRED = ['#1_target_per_stock', '#2_lot_value', '#3_fill_ratio', '#3_pass', '#4_held_over_nominal', '#4b_in_list', '#4a_pass', '#4b_pass', '#4_pass',
            '#5_amt_lt_10m_share', '#6_participation', '#7_limits', '#8_disposal_hits', '#8_full_delivery', '#11_min_fee', '#9_pass',
            'n_buy_attempts', 'n_exec_days', 'excluded_from_3']
SUB = {'#1_target_per_stock': ['min', 'median', 'c_account_ratio_median', 'c_account_ratio_min'], '#2_lot_value': ['median', 'p75', 'p90'],
       '#3_fill_ratio': ['all', 'seg1', 'seg2'], '#4_held_over_nominal': ['median', 'min', 'n'],
       '#4b_in_list': ['median', 'min', 'n', 'n_months_offlist_full_not_counted'], '#5_amt_lt_10m_share': ['all', 'seg1', 'seg2'],
       '#6_participation': ['share_amt_over_1pct', 'share_amt_over_0_34pct'],
       '#7_limits': ['blk_limup', 'sell_defer_limdn', 'sell_defer_noopen', 'max_defer_days', 'q4_2008_deferred_sells', 'q4_2008_max_defer_days'],
       '#11_min_fee': ['n_lt_50125', 'n_lt_23392', 'fee_share_28', 'fee_share_60'], 'excluded_from_3': ['noslot', 'noopen', 'limup']}


def sha_file(p):
    with open(p, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class Rep:
    def __init__(self): self.rows = []
    def add(self, item, status, msg): self.rows.append((item, status, msg))
    def ok(self, item, cond, good, bad): self.add(item, '過' if cond else '不過', good if cond else bad)
    def n(self, s): return sum(1 for r in self.rows if r[1] == s)


def recalc_path(p, is_d1):
    """照 PREREG 門檻從數字重算 (#3, #4a, #4b, #4, #9) 五個旗標。"""
    r3 = (p.get('#3_fill_ratio') or {}).get('all') or {}
    p3 = bool(num(r3.get('median')) and num(r3.get('share_ge60')) and r3['median'] >= TH3_MED and r3['share_ge60'] >= TH3_SHARE)
    a = p.get('#4_held_over_nominal') or {}; b = p.get('#4b_in_list') or {}
    pa = bool(num(a.get('median')) and (a.get('n') or 0) > 0 and a['median'] >= TH4)
    pb = bool(num(b.get('median')) and (b.get('n') or 0) > 0 and b['median'] >= TH4)
    if is_d1:
        s9 = p.get('#9_e50_lot_share'); p9 = bool(num(s9) and (p.get('#9_n_days_with_price') or 0) > 0 and s9 >= TH9)
    else:
        p9 = True
    return p3, pa, pb, bool(pa and pb), p9


def walk_keys(o, path=''):
    if isinstance(o, dict):
        for k, v in o.items():
            yield path + '/' + str(k), k, v
            yield from walk_keys(v, path + '/' + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk_keys(v, path + f'[{i}]')


def check(cap, cap_sha, sha_line, ref=None, definitions_src=None, window=None, git_order=None):
    """cap＝容量檔內容（dict）；cap_sha＝容量檔實際雜湊；sha_line＝CAPCHECK.sha256 第一欄；ref＝dict(PREREG, PERIODS, CODE, DEPS 的現行雜湊)。回傳 (Rep, 摘要 dict)。"""
    R = Rep(); S = {}
    # ---------------- 第三節：檔案本身
    R.ok('F1', cap.get('dry') is False, '不是乾跑', f"dry＝{cap.get('dry')!r}")
    R.ok('F2', bool(sha_line) and cap_sha == sha_line, '容量檔雜湊與 CAPCHECK.sha256 相同', f'容量檔 {cap_sha[:12]}… 對 sha 檔 {str(sha_line)[:12]}…')
    if ref is None:
        R.add('F3', '提問', '沒有給現行雜湊，未核（需人工核對 PREREG／PERIODS／CODE／DEPS）')
    else:
        pv = cap.get('provenance') or {}
        pairs = [('PREREG', cap.get('PREREG_sha256')), ('PERIODS', cap.get('PERIODS_sha256')), ('CODE', pv.get('CODE_sha256')), ('DEPS', pv.get('DEPS_sha256'))]
        bad = [k for k, v in pairs if not v or v != ref.get(k)]
        R.ok('F3', not bad, 'PREREG、PERIODS、CODE、DEPS 雜湊都與現行相同', '不同：' + '、'.join(bad))
    cells = cap.get('cells') or {}
    f4 = []
    if set(cells) != set(CELLS): f4.append(f'格數 {len(cells)}，缺 {sorted(set(CELLS) - set(cells))[:3]}，多 {sorted(set(cells) - set(CELLS))[:3]}')
    badp = [c for c, v in cells.items() if set((v.get('paths') or {})) != set(ALL_PATHS)]
    if badp: f4.append(f'路徑不是 20 條（100／150／200／300／500 萬 × 位移 0～3）的格：{badp[:3]} 等 {len(badp)} 格')
    if window is not None and list(cap.get('window') or []) != list(window): f4.append(f"window {cap.get('window')} 不等於 PERIODS 的 {list(window)}")
    if window is None: f4.append('沒有給 PERIODS 的開發窗，window 未核')
    R.add('F4', '過' if not f4 else ('提問' if f4 == ['沒有給 PERIODS 的開發窗，window 未核'] else '不過'), '36 格 × 20 條，開發窗相符' if not f4 else '；'.join(f4))
    hits = [p for p, k, v in walk_keys(cap) if BAD_KEY.search(str(k)) and not p.startswith('/definitions')]
    code_like = [p for p, k, v in walk_keys(cap) if isinstance(v, str) and re.fullmatch(r'\d{4,6}', v)]
    R.ok('F5', not hits and not code_like, '沒有報酬、淨值、代號類的欄位', f'可疑欄位 {hits[:5]}；像股票代號的值 {code_like[:5]}')
    if git_order is None: R.add('F6', '提問', '沒有查 git 紀錄（需人工核對 capcheck.py 的 commit 早於 CAPCHECK.json）')
    else: R.ok('F6', git_order[0], git_order[1], git_order[1])
    if definitions_src is None: R.add('F7', '提問', '沒有給 capcheck.py 檔頭，未核')
    else: R.ok('F7', (cap.get('definitions') or '').strip() == definitions_src.strip(), 'definitions 與 capcheck.py 檔頭相同', 'definitions 與 capcheck.py 檔頭不同')

    # ---------------- 第四節：逐項
    miss, rng, mism, empty_pass, cnt_bad = [], [], [], [], []
    stat = dict(n5_over10=0, n_judge_paths=0, max6_1=None, max6_034=None, sum_limup=0, sum_limdn=0, sum_noopen_sell=0, max_defer=0, q4_n=0, q4_max=0,
                disp=0, ex_noslot=0, ex_noopen=0, ex_limup=0, n_lt_50125=0, n_lt_23392=0, max_exec_days=0, n_empty_paths=0, n4a_over1=0)
    recalc_flag = {}
    for c in CELLS:
        if c not in cells: continue
        is_d1 = c.endswith('D1'); pv = cells[c].get('paths') or {}; fails, f4a, f4b, n100 = [], [], [], []
        for k in ALL_PATHS:
            p = pv.get(k)
            if p is None: continue
            tag = f'{c} {k}'; judge = k in JUDGE_PATHS
            emptyp = not p.get('n_buy_attempts')
            if emptyp:
                stat['n_empty_paths'] += 1
                if p.get('#3_pass') or p.get('#4_pass'): empty_pass.append(tag)
            else:
                for f in REQUIRED:
                    if f not in p: miss.append(f'{tag} {f}')
                    else:
                        for sk in SUB.get(f, []):
                            if not isinstance(p[f], dict) or sk not in p[f]: miss.append(f'{tag} {f}.{sk}')
                if is_d1:
                    for f in ('#9_e50_lot_share', '#9_n_days_with_price'):
                        if f not in p: miss.append(f'{tag} {f}')
                r3 = p.get('#3_fill_ratio') or {}
                for seg in ('all', 'seg1', 'seg2'):
                    d = r3.get(seg) or {}
                    for f in ('median', 'min', 'share_ge60'):
                        v = d.get(f)
                        if v is not None and (not num(v) or v < -1e-12 or v > 1 + 1e-9): rng.append(f'{tag} #3.{seg}.{f}＝{v}')
                    if seg == 'all' and not all(f in d for f in ('median', 'min', 'share_ge60', 'n_days')): miss.append(f'{tag} #3.all 欄位')
                a = p.get('#4_held_over_nominal') or {}; b = p.get('#4b_in_list') or {}
                for f in ('median', 'min'):
                    if a.get(f) is not None and (not num(a[f]) or a[f] < -1e-12): rng.append(f'{tag} #4(A).{f}＝{a[f]}')      # (A) 可以大於 1
                    if b.get(f) is not None and (not num(b[f]) or b[f] < -1e-12 or b[f] > 1 + 1e-9): rng.append(f'{tag} #4(B).{f}＝{b[f]}')
                if num(a.get('median')) and a['median'] > 1: stat['n4a_over1'] += 1
                for f, d in (('#5', p.get('#5_amt_lt_10m_share') or {}), ('#6', p.get('#6_participation') or {})):
                    for kk, v in d.items():
                        if v is not None and (not num(v) or v < -1e-12 or v > 1 + 1e-9): rng.append(f'{tag} {f}.{kk}＝{v}')
                s9 = p.get('#9_e50_lot_share')
                if s9 is not None and (not num(s9) or s9 < 0 or s9 > 1): rng.append(f'{tag} #9＝{s9}')
                ints = dict(p.get('#7_limits') or {}); ints.update({'disp': p.get('#8_disposal_hits'), 'n_exec_days': p.get('n_exec_days'), 'n_buy': p.get('n_buy_attempts')})
                ints.update(p.get('excluded_from_3') or {}); ints.update({k2: v for k2, v in (p.get('#11_min_fee') or {}).items() if k2.startswith('n_')})
                for kk, v in ints.items():
                    if v is not None and (not num(v) or v < 0): cnt_bad.append(f'{tag} {kk}＝{v}')
                if judge:
                    stat['n_judge_paths'] += 1
                    v5 = (p.get('#5_amt_lt_10m_share') or {}).get('all')
                    if num(v5) and v5 > 0.10: stat['n5_over10'] += 1
                    for kk, sk in (('max6_1', 'share_amt_over_1pct'), ('max6_034', 'share_amt_over_0_34pct')):
                        v = (p.get('#6_participation') or {}).get(sk)
                        if num(v): stat[kk] = v if stat[kk] is None else max(stat[kk], v)
                    L7 = p.get('#7_limits') or {}; E = p.get('excluded_from_3') or {}; F = p.get('#11_min_fee') or {}
                    for sk, kk in (('blk_limup', 'sum_limup'), ('sell_defer_limdn', 'sum_limdn'), ('sell_defer_noopen', 'sum_noopen_sell'), ('q4_2008_deferred_sells', 'q4_n')):
                        stat[kk] += int(L7.get(sk) or 0)
                    stat['max_defer'] = max(stat['max_defer'], int(L7.get('max_defer_days') or 0)); stat['q4_max'] = max(stat['q4_max'], int(L7.get('q4_2008_max_defer_days') or 0))
                    stat['disp'] += int(p.get('#8_disposal_hits') or 0)
                    for sk in ('noslot', 'noopen', 'limup'): stat['ex_' + sk] += int(E.get(sk) or 0)
                    stat['n_lt_50125'] += int(F.get('n_lt_50125') or 0); stat['n_lt_23392'] += int(F.get('n_lt_23392') or 0)
                    stat['max_exec_days'] = max(stat['max_exec_days'], int(p.get('n_exec_days') or 0))
            p3, pa, pb, p4, p9 = recalc_path(p, is_d1)
            for f, mine in (('#3_pass', p3), ('#4a_pass', pa), ('#4b_pass', pb), ('#4_pass', p4), ('#9_pass', p9)):
                if bool(p.get(f)) != mine or not isinstance(p.get(f), bool): mism.append(f'{tag} {f}：檔 {p.get(f)!r}、重算 {mine}')
            okp = p3 and p4 and p9
            if judge:
                if not okp: fails.append(k)
                if not pa: f4a.append(k)
                if not pb: f4b.append(k)
            if k.startswith('100萬') and not okp: n100.append(k)
        cv = cells[c]; recalc_flag[c] = bool(fails)
        for f, mine in (('failed_judge_paths', fails), ('failed_judge_paths_4a', f4a), ('failed_judge_paths_4b', f4b), ('note_100w_fail', n100)):
            if f not in cv: miss.append(f'{c} {f}')
            elif sorted(cv[f]) != sorted(mine): mism.append(f'{c} {f}：檔 {cv[f]}、重算 {mine}')
        if cv.get('capacity_unexecutable') is not bool(fails): mism.append(f"{c} capacity_unexecutable：檔 {cv.get('capacity_unexecutable')!r}、重算 {bool(fails)}")
    flag = [c for c in CELLS if recalc_flag.get(c)]
    sm = cap.get('summary') or {}
    d1 = sum(c.endswith('D1') for c in flag); d2 = sum(c.endswith('D2') for c in flag)
    mine_sm = dict(n_flagged=len(flag), flagged=sorted(flag), flagged_D1=d1, flagged_D2=d2, D2_2_a_condition=(d1 - d2) >= 3, all_36_flagged=(len(flag) == 36),
                   flagged_by_4a=sorted(c for c in CELLS if c in cells and any(not recalc_path(cells[c]['paths'][k], c.endswith('D1'))[1] for k in JUDGE_PATHS if k in cells[c].get('paths', {}))),
                   flagged_by_4b=sorted(c for c in CELLS if c in cells and any(not recalc_path(cells[c]['paths'][k], c.endswith('D1'))[2] for k in JUDGE_PATHS if k in cells[c].get('paths', {}))))
    sm_bad = []
    for k, v in mine_sm.items():
        if k not in sm: sm_bad.append(f'summary 缺 {k}')
        else:
            fv = sorted(sm[k]) if isinstance(sm[k], list) else sm[k]
            if fv != v: sm_bad.append(f'summary.{k}：檔 {sm[k]!r}、重算 {v!r}')
    top_need = ['definitions', 'odd_lot', 'hashes', 'provenance', 'e50raw_pre2015_source', 'n_e50raw_pre2015', 'window', 'summary']
    top_miss = [k for k in top_need if k not in cap]
    R.ok('必報欄位', not miss and not top_miss, '每條非空路徑的 13 項與九點欄位都在', f'缺 {len(miss) + len(top_miss)} 處：{(top_miss + miss)[:6]}')
    R.ok('#3 #4 #9 過關旗標重算', not mism, '逐路徑旗標、各格被標路徑與 capacity_unexecutable 都與重算相同', f'不一致 {len(mism)} 處：{mism[:6]}')
    R.ok('summary 重算', not sm_bad, 'n_flagged、flagged、D1／D2、(a) 條件、flagged_by_4a／4b、all_36_flagged 都與重算相同', '；'.join(sm_bad[:6]))
    R.ok('數值範圍', not rng and not cnt_bad, '比例都在 0～1（#4 的 (A) 口徑可大於 1），次數沒有負數', f'{(rng + cnt_bad)[:6]}（共 {len(rng) + len(cnt_bad)} 處）')
    R.ok('空路徑', not empty_pass, '沒有「沒有任何買進卻標過關」的路徑', f'{empty_pass[:6]}')
    ol = str(cap.get('odd_lot') or '')
    R.ok('#10 零股口徑', '整股' in ol, f'有寫明：{ol}', '沒有寫明零股口徑')
    defs = str(cap.get('definitions') or '')
    R.ok('#7 漲跌停幅度', ('7%' in defs and '3.5%' in defs), '定義寫明用當時制度（7%、3.5%）', '定義文字看不到 7%／3.5%，可能全期用 10%')
    fd = {str(p.get('#8_full_delivery')) for c in cells.values() for p in (c.get('paths') or {}).values() if p.get('n_buy_attempts')}
    R.ok('#8 全額交割', all('未排除' in x for x in fd) and bool(fd), '寫「未排除」', f'值為 {sorted(fd)[:3]}')
    hs = cap.get('hashes') or {}
    R.ok('#9 2015 年前 0050 價格來源', bool(cap.get('e50raw_pre2015_source')) and bool(hs.get('e50raw_series_sha256')), '來源與序列雜湊有寫', '來源或雜湊缺')
    months = None
    if window:
        y0, m0 = int(window[0][:4]), int(window[0][5:7]); y1, m1 = int(window[1][:4]), int(window[1][5:7]); months = (y1 - y0) * 12 + (m1 - m0) + 1
        if stat['max_exec_days'] > months * 1.5: R.add('執行日數', '提問', f"判定路徑最多 {stat['max_exec_days']} 個執行日，開發窗只有 {months} 個月，先問稽核部執行日的定義")
        else: R.add('執行日數', '過', f"判定路徑最多 {stat['max_exec_days']} 個執行日，開發窗 {months} 個月")
    S.update(stat, flagged=flag, n_flagged=len(flag), flagged_D1=d1, flagged_D2=d2, D2_2_a=(d1 - d2) >= 3, all36=(len(flag) == 36), n_cells=len(cells),
             n100_cells=sum(1 for c in cells.values() if c.get('note_100w_fail')), months=months)
    return R, S


def draft(R, S, cap_sha, ref, crit_sha, date):
    ok = R.n('不過') == 0
    g = {r[0]: r for r in R.rows}
    ln = lambda k: f"{k} {g[k][1]}：{g[k][2]}" if k in g else f'{k} 未核'
    L = ['R2008 容量檢核簽核（草稿，由 signoff_check.py 產生；交易研究員看過後才另存成簽核檔）', '職位：交易研究員', f'日期：{date}',
         '容量檔：agents/r2008_redo/CAPCHECK.json', f'容量檔 sha256：{cap_sha}',
         f"PREREG sha256：{(ref or {}).get('PREREG', '未取')}", f"PERIODS sha256：{(ref or {}).get('PERIODS', '未取')}", f"CODE.sha256 檔的 sha256：{(ref or {}).get('CODE', '未取')}",
         f'簽核準則：agents/trading/r2008_capcheck/SIGNOFF_CRITERIA_r2.md，sha256 {crit_sha or "未取"}（原版 commit 8807f303 保留；差異依 D-338）',
         '簽核：' + ('通過' if ok else '不通過') + ('' if R.n('提問') == 0 else f"　※ 草稿另有 {R.n('提問')} 項「提問」要先處理，處理完才可定稿"), '',
         '一、檔案檢查'] + [ln(f'F{i}') for i in range(1, 8)] + ['', '二、逐項',
         '#1 有報（只核格式，不評論格間大小）', '#2 有報', ln('#3 #4 #9 過關旗標重算'), f"#3 分母（C1）：判定路徑合計排除 名額已滿 {S['ex_noslot']} 次、無開盤價 {S['ex_noopen']} 次、開盤漲停 {S['ex_limup']} 次",
         '#4：(A) 現行算法與 (B) 名單內口徑兩個中位數都 ≥ 80% 才過（D-338 ①）；(A) 中位數大於 1 的路徑 ' + str(S['n4a_over1']) + ' 條（定義上可能，不是錯）',
         f"#5 有報：判定路徑中成交值 < 1,000 萬名額占比超過 10% 的有 {S['n5_over10']}／{S['n_judge_paths']} 條（結論須說明）",
         f"#6 有報：判定路徑「超過當日成交值 1%」金額占比最高 {S['max6_1']}；0.34% 那一欄最高 {S['max6_034']}（後者僅供參考）",
         ln('#7 漲跌停幅度') + f"；判定路徑合計 開盤漲停不買 {S['sum_limup']} 次、跌停順延 {S['sum_limdn']} 次、最長順延 {S['max_defer']} 天；2008 年第四季順延 {S['q4_n']} 次、最長 {S['q4_max']} 天",
         f"#8：處置命中（判定路徑合計）{S['disp']} 次，範圍＝官方名單、上市、2003 起；" + ln('#8 全額交割') + f"；停牌「未排除」（2008～2018 本機沒有停牌名單）。另列「無開盤價而未買（含停牌與當日無成交）」{S['ex_noopen']} 次與 #7「無開盤價而賣不掉」{S['sum_noopen_sell']} 次，不是停牌檢查",
         ln('#9 2015 年前 0050 價格來源') + '；利率＝0 情境不在容量檔，依 D-338 ② 由 dev.py 報', ln('#10 零股口徑'),
         f"#11 有報：判定路徑合計 < 50,125 元 {S['n_lt_50125']} 筆、< 23,392 元 {S['n_lt_23392']} 筆。六折門檻用 23,392 元，與 PREREG 字面 5 萬不同；占比分母為Σ目標金額，比衛星金額小，數字偏保守（D-338 ③）",
         '#12：判定路徑 12 條（200／300／500 萬 × 位移 0～3）；100、150 萬只報告', '#13：' + g['F2'][1], ln('必報欄位'), ln('數值範圍'), ln('空路徑')] + ([ln('執行日數')] if '執行日數' in g else []) + ['',
         '三、旗標重算', f"被標「容量不可執行」的格數：{S['n_flagged']}／{S['n_cells']}（我重算；與程式是否相同見上「summary 重算」）", ln('summary 重算'),
         f"D1 被標掉 {S['flagged_D1']} 格、D2 被標掉 {S['flagged_D2']} 格；D2-2 (a) 條件 {'成立' if S['D2_2_a'] else '不成立'}", f"36 格全部被標掉：{'是' if S['all36'] else '否'}",
         f"100 萬路徑不過而加註的格數：{S['n100_cells']}（不淘汰）", '',
         '四、不簽的理由（簽通過時寫「無」）'] + ([f'{r[0]}：{r[2]}' for r in R.rows if r[1] == '不過'] or ['無']) + ['', '五、要先問稽核部的事'] + ([f'{r[0]}：{r[2]}' for r in R.rows if r[1] == '提問'] or ['無']) + ['',
         '六、結論須說明的事項與附帶意見：由交易研究員對照準則第六節另寫（程式不代寫）', '',
         '七、我沒有做的事', '沒有讀任何報酬或淨值；沒有改 CAPCHECK.json；沒有評論 #1 的格間大小；稽核部抽核另行。']
    return '\n'.join(L) + '\n'


def docstring_of(py):
    with open(py, encoding='utf-8') as fh:
        return ast.get_docstring(ast.parse(fh.read()), clean=False)


def git_order(ref_dir):
    try:
        def first(f):
            o = subprocess.run(['git', '-c', 'gc.auto=0', 'log', '--format=%H %ct', '--', f], cwd=ref_dir, capture_output=True, text=True, timeout=60).stdout.split('\n')
            return [x.split() for x in o if x.strip()]
        code = first('capcheck.py'); capj = first('CAPCHECK.json')
        if not capj: return (False, 'CAPCHECK.json 還沒有 commit')
        if not code: return (False, 'capcheck.py 沒有 commit 紀錄')
        tj = int(capj[-1][1]); tc = int(code[0][1])                 # 容量檔第一次 commit 對 程式最後一次 commit
        return (tc < tj and code[0][0] != capj[-1][0], f'capcheck.py 最後一次 commit {code[0][0][:8]}，CAPCHECK.json 第一次 commit {capj[-1][0][:8]}' + ('' if tc < tj else '（程式不早於結果）'))
    except Exception as e:                                           # noqa: BLE001
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description='R2008 容量檢核簽核用核對')
    ap.add_argument('--cap'); ap.add_argument('--sha'); ap.add_argument('--ref-dir', default=REF_DEFAULT)
    ap.add_argument('--out', default=os.path.join(HERE, 'CAPCHECK_SIGNOFF_DRAFT.txt')); ap.add_argument('--no-git', action='store_true'); ap.add_argument('--date', default='')
    a = ap.parse_args(argv)
    capf = a.cap or os.path.join(a.ref_dir, 'CAPCHECK.json'); shaf = a.sha or os.path.join(a.ref_dir, 'CAPCHECK.sha256')
    if not os.path.exists(capf): raise SystemExit(f'找不到 {capf}（容量檢核還沒跑完或還沒提交）')
    with open(capf, encoding='utf-8') as fh: cap = json.load(fh)
    sha_line = open(shaf, encoding='utf-8').read().split()[0] if os.path.exists(shaf) else ''
    ref = {}
    for k, f in (('PREREG', 'PREREG.txt'), ('PERIODS', 'PERIODS.txt'), ('CODE', 'CODE.sha256'), ('DEPS', 'DEPS.sha256')):
        p = os.path.join(a.ref_dir, f); ref[k] = sha_file(p) if os.path.exists(p) else None
    window = None; pp = os.path.join(a.ref_dir, 'PERIODS.txt')
    if os.path.exists(pp):
        kv = dict(l.strip().split('=', 1) for l in open(pp, encoding='utf-8') if re.match(r'^(DEV_START|DEV_END)=', l.strip()))
        if len(kv) == 2: window = [kv['DEV_START'], kv['DEV_END']]
    cpy = os.path.join(a.ref_dir, 'capcheck.py'); dsrc = docstring_of(cpy) if os.path.exists(cpy) else None
    crit = os.path.join(HERE, 'SIGNOFF_CRITERIA_r2.md')
    R, S = check(cap, sha_file(capf), sha_line, ref=ref, definitions_src=dsrc, window=window, git_order=None if a.no_git else git_order(a.ref_dir))
    for it, stt, msg in R.rows: print(f'[{stt}] {it}：{msg}')
    print(f"合計：過 {R.n('過')}、不過 {R.n('不過')}、提問 {R.n('提問')}")
    txt = draft(R, S, sha_file(capf), ref, sha_file(crit) if os.path.exists(crit) else None, a.date)
    with open(a.out, 'w', encoding='utf-8') as fh: fh.write(txt)
    print('草稿已寫：', a.out)
    return 0 if R.n('不過') == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
