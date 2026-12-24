#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R2008-FULL（2008～2026 全期版）容量檢核簽核用的核對程式。照同目錄 SIGNOFF_CRITERIA.md。
  python3 -I -B signoff_check_full.py [--ref-dir agents/r2008_full] [--out 草稿] [--no-git] [--date ...]
只讀 CAPCHECK_FULL.json 與 CAPCHECK_FULL.sha256；另對 PREREG.txt、CODE.sha256 取雜湊，用 ast 取 capcheck_full.py 檔頭（不執行、不 import r2008 程式）。
不讀任何報酬。只 import agents/trading/r2008_capcheck/signoff_check.py 的共用小工具，不改那一支。
門檻照事前登記 3.6：#3 全期中位數 ≥ 60% 且 ≥60% 日數占比 ≥ 2/3；#4 (A)、(B) 兩個中位數都 ≥ 80%；#9 D1 格只算 2020-10-26 以前、≥ 2/3；判定路徑 12 條。"""
import argparse, importlib.util, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
_sp = importlib.util.spec_from_file_location('signoff_check', os.path.join(HERE, '..', 'r2008_capcheck', 'signoff_check.py'))
SC = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(SC)
REF_DEFAULT = os.path.normpath(os.path.join(HERE, '..', '..', 'r2008_full'))
WINDOW = ['2008-01-02', '2026-10-22']; MONTHS = 226
CELLS, ALL_PATHS, JUDGE_PATHS, num, Rep = SC.CELLS, SC.ALL_PATHS, SC.JUDGE_PATHS, SC.num, SC.Rep
ERAS = ('pre_2020_10_26', 'from_2020_10_26'); FB = ('#3', '#4a', '#4b', '#9')
REQUIRED = ['#3_fill_ratio', '#3_pass', '#3_by_oddlot_era', '#4_held_over_nominal', '#4b_in_list', '#4a_pass', '#4b_pass', '#4_pass', '#9_pass']
NOT_REPORTED = ['#1_target_per_stock', '#2_lot_value', '#5_amt_lt_10m_share', '#6_participation', '#7_limits', '#8_disposal_hits', '#11_min_fee']


def recalc_path(p, is_d1):
    r3 = p.get('#3_fill_ratio') or {}
    p3 = bool(num(r3.get('median')) and num(r3.get('share_ge60')) and (r3.get('n_days') or 0) > 0 and r3['median'] >= 0.6 and r3['share_ge60'] >= 2 / 3)
    a = p.get('#4_held_over_nominal') or {}; b = p.get('#4b_in_list') or {}
    pa = bool(num(a.get('median')) and (a.get('n') or 0) > 0 and a['median'] >= 0.8)
    pb = bool(num(b.get('median')) and (b.get('n') or 0) > 0 and b['median'] >= 0.8)
    if is_d1:
        s9 = p.get('#9_e50_lot_share'); p9 = bool(num(s9) and (p.get('#9_n_days_pre_oddlot') or 0) > 0 and s9 >= 2 / 3)
    else:
        p9 = True
    return {'#3': p3, '#4a': pa, '#4b': pb, '#4': bool(pa and pb), '#9': p9}


def check(cap, cap_sha, sha_line, ref=None, definitions_src=None, git_order=None):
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
    hits = [p for p, k, v in SC.walk_keys(cap) if SC.BAD_KEY.search(str(k)) and not p.startswith('/definitions')]
    code_like = [p for p, k, v in SC.walk_keys(cap) if isinstance(v, str) and re.fullmatch(r'\d{4,6}', v)]
    R.ok('F5', not hits and not code_like, '沒有報酬、淨值、代號類的欄位', f'可疑欄位 {hits[:5]}；像代號的值 {code_like[:5]}')
    if git_order is None: R.add('F6', '提問', '沒有查 git 紀錄（需人工核對 capcheck_full.py 的 commit 早於容量檔）')
    else: R.ok('F6', git_order[0], git_order[1], git_order[1])
    if definitions_src is None: R.add('F7', '提問', '沒有給 capcheck_full.py 檔頭，未核')
    else: R.ok('F7', (cap.get('definitions') or '').strip() == definitions_src.strip(), 'definitions 與 capcheck_full.py 檔頭相同', 'definitions 與檔頭不同')

    miss, rng, mism, era_bad, masked = [], [], [], [], []
    has4seg = False; reported = set(); flagc = {}; fbc = {k: [] for k in FB}; max_days = 0; n9 = []
    for c in CELLS:
        if c not in cells: continue
        d1 = c.endswith('D1'); pv = cells[c].get('paths') or {}; fails = []; fb = {k: [] for k in FB}; n100 = []
        for k in ALL_PATHS:
            p = pv.get(k)
            if p is None: continue
            tag = f'{c} {k}'; judge = k in JUDGE_PATHS
            for f in REQUIRED:
                if f not in p: miss.append(f'{tag} {f}')
            for f in NOT_REPORTED:
                if f in p: reported.add(f)
            if any('#4' in kk and 'era' in kk for kk in p): has4seg = True
            r3 = p.get('#3_fill_ratio') or {}
            for f in ('median', 'share_ge60'):
                v = r3.get(f)
                if v is not None and (not num(v) or v < -1e-12 or v > 1 + 1e-9): rng.append(f'{tag} #3.{f}＝{v}')
            for f in ('median', 'share_ge60', 'n_days'):
                if f not in r3: miss.append(f'{tag} #3.{f}')
            era = p.get('#3_by_oddlot_era') or {}; nd = 0
            for e in ERAS:
                d = era.get(e)
                if not isinstance(d, dict) or 'median' not in d or 'n_days' not in d: miss.append(f'{tag} #3_by_oddlot_era.{e}'); continue
                nd += int(d.get('n_days') or 0)
                if d['median'] is not None and (not num(d['median']) or d['median'] < -1e-12 or d['median'] > 1 + 1e-9): rng.append(f'{tag} #3.{e}＝{d["median"]}')
            if all(isinstance(era.get(e), dict) for e in ERAS) and nd != int(r3.get('n_days') or 0): era_bad.append(f'{tag} 兩段日數 {nd} ≠ 全期 {r3.get("n_days")}')
            a = p.get('#4_held_over_nominal') or {}; b = p.get('#4b_in_list') or {}
            for f in ('median', 'min'):
                if a.get(f) is not None and (not num(a[f]) or a[f] < -1e-12): rng.append(f'{tag} #4(A).{f}＝{a[f]}')
                if b.get(f) is not None and (not num(b[f]) or b[f] < -1e-12 or b[f] > 1 + 1e-9): rng.append(f'{tag} #4(B).{f}＝{b[f]}')
            for f in ('n',):
                if f not in a: miss.append(f'{tag} #4(A).n')
            for f in ('n', 'n_months_offlist_full_not_counted'):
                if f not in b: miss.append(f'{tag} #4(B).{f}')
            if d1:
                for f in ('#9_e50_lot_share', '#9_n_days_pre_oddlot'):
                    if f not in p: miss.append(f'{tag} {f}')
                s9 = p.get('#9_e50_lot_share')
                if s9 is not None and (not num(s9) or s9 < 0 or s9 > 1): rng.append(f'{tag} #9＝{s9}')
                if judge and num(p.get('#9_n_days_pre_oddlot')): n9.append(p['#9_n_days_pre_oddlot'])
            mine = recalc_path(p, d1)
            for kk in ('#3', '#4a', '#4b', '#4', '#9'):
                if p.get(f'{kk}_pass') is not mine[kk]: mism.append(f"{tag} {kk}_pass：檔 {p.get(f'{kk}_pass')!r}、重算 {mine[kk]}")
            okp = mine['#3'] and mine['#4'] and mine['#9']
            if judge:
                max_days = max(max_days, int(r3.get('n_days') or 0))
                if not okp: fails.append(k)
                for kk in FB:
                    if not mine[kk]: fb[kk].append(k)
                pre = (era.get(ERAS[0]) or {}).get('median')
                if mine['#3'] and num(pre) and pre < 0.6: masked.append(tag)
            if k.startswith('100萬') and not okp: n100.append(k)
        cv = cells[c]; flagc[c] = bool(fails)
        for kk in FB:
            if fb[kk]: fbc[kk].append(c)
        if sorted(cv.get('failed_judge_paths', ['?'])) != sorted(fails): mism.append(f'{c} failed_judge_paths')
        if sorted(cv.get('note_100w_fail', ['?'])) != sorted(n100): mism.append(f'{c} note_100w_fail')
        for kk in FB:
            if sorted((cv.get('failed_by') or {}).get(kk, ['?'])) != sorted(fb[kk]): mism.append(f'{c} failed_by.{kk}')
        if cv.get('capacity_unexecutable') is not bool(fails): mism.append(f'{c} capacity_unexecutable')
    flag = [c for c in CELLS if flagc.get(c)]; d1n = sum(c.endswith('D1') for c in flag); d2n = sum(c.endswith('D2') for c in flag)
    sm = cap.get('summary') or {}; sm_bad = []
    for k, v in dict(n_flagged=len(flag), flagged=sorted(flag), flagged_D1=d1n, flagged_D2=d2n, all_36_flagged=(len(flag) == 36)).items():
        fv = sorted(sm[k]) if isinstance(sm.get(k), list) else sm.get(k, '缺')
        if fv != v: sm_bad.append(f'summary.{k}：檔 {sm.get(k, "缺")!r}、重算 {v!r}')
    for kk in FB:
        if sorted((sm.get('flagged_by') or {}).get(kk, ['?'])) != sorted(fbc[kk]): sm_bad.append(f'summary.flagged_by.{kk}')
    R.ok('必報欄位（判定三項）', not miss, '每條路徑的 #3（含零股時代前後兩段）、#4 兩口徑、#9 欄位都在', f'缺 {len(miss)} 處：{miss[:6]}')
    R.ok('過關旗標重算', not mism, '逐路徑旗標、各格 failed_judge_paths／failed_by／capacity_unexecutable／100 萬加註都與重算相同', f'不一致 {len(mism)} 處：{mism[:6]}')
    R.ok('summary 重算', not sm_bad, 'n_flagged、flagged、flagged_by、D1／D2、all_36_flagged 都與重算相同', '；'.join(sm_bad[:6]))
    R.ok('數值範圍', not rng, '比例都在 0～1（#4 的 (A) 口徑可大於 1）', f'{rng[:6]}（共 {len(rng)} 處）')
    R.ok('#3 兩段日數', not era_bad, '零股時代前後兩段的日數相加等於全期', f'{era_bad[:4]}（共 {len(era_bad)} 處）')
    R.add('#4 分段', '過' if has4seg else '提問', '#4 有分 2020-10-26 前後' if has4seg else '事前登記 3.6 寫 #3、#4 都分兩段另報；容量檔的 #4 沒有分段欄位（準則第三節問題 1，須總監裁定）')
    nr = [f for f in NOT_REPORTED if f not in reported]
    R.add('只報告項目', '過' if not nr else '提問', '只報告項目都有' if not nr else '全期版沒有報：' + '、'.join(x.split('_')[0] for x in nr) + '（準則第三節問題 2，須總監裁定）')
    R.add('執行日數', '過' if max_days <= MONTHS * 1.5 else '提問', f'判定路徑最多 {max_days} 個執行日，全期約 {MONTHS} 個月')
    S.update(flagged=flag, n_flagged=len(flag), flagged_D1=d1n, flagged_D2=d2n, D2_2_a=(d1n - d2n) >= 3, all36=(len(flag) == 36), n_cells=len(cells), flagged_by={k: len(v) for k, v in fbc.items()},
             masked_paths=masked, masked_cells=sorted({m.split(' ')[0] for m in masked}), n100_cells=sum(1 for c in cells.values() if c.get('note_100w_fail')),
             n9_days=(min(n9), max(n9)) if n9 else None)
    return R, S


def draft(R, S, cap_sha, ref, crit_sha, date):
    ok = R.n('不過') == 0 and R.n('提問') == 0
    L = ['R2008-FULL（2008～2026 全期版）容量檢核簽核（草稿，由 signoff_check_full.py 產生）', '職位：交易研究員', f'日期：{date}', '容量檔：agents/r2008_full/CAPCHECK_FULL.json', f'容量檔 sha256：{cap_sha}',
         f"PREREG sha256：{(ref or {}).get('PREREG', '未取')}", f"CODE.sha256 檔的 sha256：{(ref or {}).get('CODE', '未取')}",
         f'簽核準則：agents/trading/r2008_full_capcheck/SIGNOFF_CRITERIA.md，sha256 {crit_sha or "未取"}',
         '簽核：' + ('通過' if ok else '不通過') + ('' if ok else f"　※ 不過 {R.n('不過')} 項、提問 {R.n('提問')} 項；提問要先由總監或稽核部處理，處理完才可定稿"),
         '性質：全期版沒有未看過的資料，結果一律是樣本內描述（D-375 ③）；簽的是容量檔可用，不是驗證。', '', '一、逐項'] + [f'{a} {b}：{c}' for a, b, c in R.rows] + ['',
         '二、旗標重算', f"被標「容量不可執行」：{S['n_flagged']}／{S['n_cells']} 格；D1 {S['flagged_D1']} 格、D2 {S['flagged_D2']} 格；D2-2 (a) 條件（我自己算）{'成立' if S['D2_2_a'] else '不成立'}；36 格全被標：{'是' if S['all36'] else '否'}",
         f"各項標掉的格數：{S['flagged_by']}；100 萬路徑不過而加註的格數：{S['n100_cells']}（不淘汰）", f"#9 只算 2020-10-26 以前；D1 判定路徑可用日數（最少, 最多）：{S['n9_days']}", '',
         '三、揭露（不改變旗標）', f"全期 #3 過關、但整股時代（2020-10-26 以前）#3 中位數低於 60% 的判定路徑：{len(S['masked_paths'])} 條，涉及 {len(S['masked_cells'])} 格 {S['masked_cells'][:12]}", '',
         '四、不簽的理由'] + ([f'{a}：{c}' for a, b, c in R.rows if b == '不過'] or ['無']) + ['', '五、要先裁定或先問的事'] + ([f'{a}：{c}' for a, b, c in R.rows if b == '提問'] or ['無']) + ['',
         '六、結論須說明的事項與附帶意見：由交易研究員對照準則第五節另寫', '', '七、我沒有做的事', '沒有讀任何報酬或淨值；沒有改容量檔；稽核部抽核另行；簽核後不看 full.py 的輸出。']
    return '\n'.join(L) + '\n'


def git_order(ref_dir):
    try:
        def log(f):
            o = subprocess.run(['git', '-c', 'gc.auto=0', 'log', '--format=%H %ct', '--', f], cwd=ref_dir, capture_output=True, text=True, timeout=60).stdout.split('\n')
            return [x.split() for x in o if x.strip()]
        code = log('capcheck_full.py'); capj = log('CAPCHECK_FULL.json')
        if not capj: return (False, 'CAPCHECK_FULL.json 還沒有 commit')
        if not code: return (False, 'capcheck_full.py 沒有 commit 紀錄')
        okk = int(code[0][1]) < int(capj[-1][1]) and code[0][0] != capj[-1][0]
        return (okk, f'capcheck_full.py 最後一次 commit {code[0][0][:8]}，容量檔第一次 commit {capj[-1][0][:8]}' + ('' if okk else '（程式不早於結果）'))
    except Exception:                                                # noqa: BLE001
        return None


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
    crit = os.path.join(HERE, 'SIGNOFF_CRITERIA.md')
    R, S = check(cap, SC.sha_file(capf), sha_line, ref=ref, definitions_src=dsrc, git_order=None if a.no_git else git_order(a.ref_dir))
    for it, stt, msg in R.rows: print(f'[{stt}] {it}：{msg}')
    print(f"合計：過 {R.n('過')}、不過 {R.n('不過')}、提問 {R.n('提問')}")
    with open(a.out, 'w', encoding='utf-8') as fh: fh.write(draft(R, S, SC.sha_file(capf), ref, SC.sha_file(crit) if os.path.exists(crit) else None, a.date))
    print('草稿已寫：', a.out)
    return 0 if R.n('不過') == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
