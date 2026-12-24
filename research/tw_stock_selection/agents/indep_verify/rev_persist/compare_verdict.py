#!/usr/bin/env python3
"""判定、逐年、統計比對。數值絕對差 ≤ 1e-10（R3）；判定、年份清單、月數、家數完全相同。"""
import json, math
import numpy as np, pandas as pd
MD = 'agents/indep_verify/rev_persist/out/'; TD = 'agents/industry/2026-12/rev_persist/out/'
M = json.load(open(MD + 'VERDICT_indep.json')); V = json.load(open(TD + 'VERDICT.json'))
rows = []
def cmp(tag, a, b, kind='num'):
    if kind == 'eq': ok = a == b
    elif a is None or b is None: ok = a is None and b is None
    else: ok = abs(float(a) - float(b)) <= 1e-10
    rows.append([tag, a, b, bool(ok)])
MAP = [('diff', 'diff'), ('se', 'se_welch'), ('rho_raw', 'rho_raw'), ('rho', 'rho_used'), ('se_adj', 'se_adj'), ('mean_A', 'mean_A'), ('mean_B', 'mean_B'), ('median_B', 'median_B'),
       ('mean_B1', 'mean_B1'), ('mean_B2', 'mean_B2'), ('diff_vs_B1', 'diff_vs_B1'), ('diff_vs_B2', 'diff_vs_B2')]
EQ = [('n_A', 'n_A'), ('n_B', 'n_B'), ('n_above_median', 'n_above'), ('need_above', 'need_above'), ('A_years', 'years_A'), ('B_years', 'years_B')]
def cmp_stats(tag, s, t):
    for a, b in MAP: cmp(f'{tag}|{a}', s.get(a), t.get(b))
    for a, b in EQ: cmp(f'{tag}|{a}', s.get(a), t.get(b), 'eq')
for k in ('N0|P1_k3', 'N0|P2_k3', 'U1|P1_k3', 'U1|P2_k3'):
    cmp_stats(k, M[k]['stats'], V['judge'][k]); cmp(f'{k}|verdict', M[k]['verdict'], V['judge'][k]['verdict'], 'eq')
    for sg, v in M[k]['segments'].items(): cmp(f'{k}|seg|{sg}', v, V['segments'][k][sg])
cmp('overall', M['overall'], V['overall'], 'eq')
# 產業兩組、固定公司
for tag in ('N0', 'U1'):
    R = json.load(open(MD + f'report_{tag}.json')); S = json.load(open(TD + f'stats_{tag}.json'))
    for grp, src in (('電子相關', R['industry']['電子相關']), ('其他', R['industry']['其他']), ('固定公司', R['fixed'])):
        for col in ('P1_k3', 'P2_k3'):
            k = f'{tag}|{grp}|{col}'
            cmp_stats(k, src[col]['stats'], V['extra'][k])
            for sg, v in src[col]['segments'].items(): cmp(f'{k}|seg|{sg}', v, V['segments'][k][sg])
    cmp(f'{tag}|固定公司家數', R['fixed']['n_F'], S['fixed_set_size'], 'eq')
    cmp(f'{tag}|固定公司年份', M[f'{tag}|P1_k3']['included'], S['fixed_set_years'], 'eq')
    cmp(f'{tag}|σ判零差異 全體', R['s2lib_more_scores']['all'], S['sigma_rule_diff_all'], 'eq')
    cmp(f'{tag}|σ判零差異 上市', R['s2lib_more_scores']['sii'], S['sigma_rule_diff_in_sii'], 'eq')
    rows.append([f'{tag}|產業別缺代號（我：母體內曾出現；研究員：口徑見其檔）', R['industry_missing_codes_in_population'], S['codes_without_industry'], None])
    rows.append([f'{tag}|代號數', R['n_codes'], S['n_codes'], R['n_codes'] == S['n_codes']])
    if tag == 'U1':
        rows.append(['U1|推算補回列數', R['u1_estimated_rows'], S.get('estimated_rows', S.get('u1_estimated_rows')), None])
    # 逐年
    my = pd.read_csv(MD + f'yearly_{tag}.csv'); th = pd.read_csv(TD + f'yearly_{tag}.csv')
    my['measure'] = my['measure'].str.replace('TOP20_', 'P2_top20_')
    m = my.merge(th, on=['measure', 'year'], how='outer', suffixes=('_m', '_t'), indicator=True)
    cmp(f'{tag}|逐年 研究員有、我沒有的列', int((m['_merge'] == 'right_only').sum()), 0, 'eq')
    lo = m[m['_merge'] == 'left_only']
    cmp(f'{tag}|逐年 我多出的列皆為 0 個月', bool((lo['n_months'] == 0).all()), True, 'eq')
    rows.append([f'{tag}|逐年 我多出的列數（0 個月的年份）', int(len(lo)), sorted(lo['year'].unique().tolist()), None])
    m = m[m['_merge'] == 'both']
    for _, r in m.iterrows():
        a, b = r['value_m'], r['value_t']
        ok = (pd.isna(a) and pd.isna(b)) or (not pd.isna(a) and not pd.isna(b) and abs(a - b) <= 1e-10)
        rows.append([f'{tag}|y|{r["measure"]}|{r["year"]}|value', a, b, bool(ok)])
        rows.append([f'{tag}|y|{r["measure"]}|{r["year"]}|months', r['n_months'], r['months'], int(r['n_months']) == int(r['months'])])
        rows.append([f'{tag}|y|{r["measure"]}|{r["year"]}|eligible', bool(r['n_months'] >= 9), bool(r['eligible']), bool(r['n_months'] >= 9) == bool(r['eligible'])])
    # 產業／固定公司逐年
    te = pd.read_csv(TD + f'yearly_extra_{tag}.csv')
    for grp, src in (('電子相關', R['industry']['電子相關']), ('其他', R['industry']['其他']), ('固定公司', R['fixed'])):
        for col in ('P1_k3', 'P2_k3'):
            sub = te[(te['group'] == grp) & (te['measure'] == col)]
            for _, r in sub.iterrows():
                y = src[col]['yearly'].get(str(int(r['year'])))
                a = None if y is None else y['value']; mo = None if y is None else y['n_months']
                ok = (a is None and pd.isna(r['value'])) or (a is not None and not pd.isna(r['value']) and abs(a - r['value']) <= 1e-10)
                rows.append([f'{tag}|ye|{grp}|{col}|{int(r["year"])}', a, r['value'], bool(ok)])
                rows.append([f'{tag}|ye|{grp}|{col}|{int(r["year"])}|months', mo, int(r['months']), mo == int(r['months'])])
bad = [r for r in rows if r[3] is False]; info = [r for r in rows if r[3] is None]
json.dump({'n': len(rows), 'n_bad': len(bad), 'bad': bad, 'info': info}, open('agents/indep_verify/rev_persist/COMPARE_VERDICT.json', 'w'), ensure_ascii=False, indent=0, default=str)
print('compared', len(rows), 'bad', len(bad)); [print(' ', b) for b in bad[:30]]; [print(' info', i) for i in info]
