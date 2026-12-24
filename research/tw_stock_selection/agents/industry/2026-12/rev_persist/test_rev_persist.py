# -*- coding: utf-8 -*-
"""rev_persist.py 的自我檢查：全部用自造的合成營收表與手算答案。不讀任何真實營收檔。
用法：python3 -B test_rev_persist.py   （或 python3 -I -B rev_persist.py --selftest）"""
import sys, math, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import rev_persist as rp

RES = []


def check(name, cond):
    RES.append((name, bool(cond)))
    print(('通過' if cond else '**失敗**'), name)


def close(a, b, tol=1e-12):
    return (a is not None and b is not None and abs(a - b) <= tol * max(1.0, abs(b)))


def mk_df(rows):
    return pd.DataFrame(rows, columns=['month', 'market', 'code', 'name', 'revenue_k_twd'])


def months(a, b):
    return [str(p) + '-01' for p in pd.period_range(a, b, freq='M')]


def rev_from_D(start_year, base, Dseq):
    """第一年每月營收 base；之後每月＝去年同月＋Dseq 依序的值。回傳 {月份字串: 營收}。"""
    ms = months(f'{start_year}-01', f'{start_year}-12')
    rev = {m: float(base) for m in ms}
    allm = months(f'{start_year + 1}-01', f'{start_year + 1 + (len(Dseq) - 1) // 12}-12')[:len(Dseq)]
    for m, d in zip(allm, Dseq):
        prev = str(pd.Period(m[:7], 'M') - 12) + '-01'
        rev[m] = rev[prev] + d
    return rev


def main():
    P = lambda s: pd.Period(s, 'M')
    # ---- T1 分數的手算答案：24 個 D 交錯 +1、−1（平均 0、平方和 24），第 25 個 D＝5
    r = rev_from_D(2005, 1000, [1, -1] * 12 + [5])
    df = mk_df([(m, 'sii', '1101', 'x', v) for m, v in r.items()])
    Rv, MK = rp.build_tables(df); S, D = rp.surge_table(Rv)
    check('T1 SURGE(2008-01)＝5÷√(24/23)', close(S.loc[P('2008-01'), '1101'], 5 / math.sqrt(24 / 23)))
    check('T1 2007-12 以前沒有分數（視窗不足 24 個）', S.loc[:P('2007-12'), '1101'].isna().all())
    # ---- T1b 視窗不含當月：把當月 D 換成很大的值，μ、σ 不變
    r2 = rev_from_D(2005, 1000, [1, -1] * 12 + [500])
    S2, _ = rp.surge_table(rp.build_tables(mk_df([(m, 'sii', '1101', 'x', v) for m, v in r2.items()]))[0])
    check('T1b 視窗不含當月', close(S2.loc[P('2008-01'), '1101'], 500 / math.sqrt(24 / 23)))
    # ---- T2 σ 判零：24 個 D 全相同 → 沒有分數；相對門檻以下也沒有
    r3 = rev_from_D(2005, 1000, [3] * 24 + [10])
    S3, _ = rp.surge_table(rp.build_tables(mk_df([(m, 'sii', '1101', 'x', v) for m, v in r3.items()]))[0])
    check('T2 σ＝0 沒有分數', np.isnan(S3.loc[P('2008-01'), '1101']))
    r4 = rev_from_D(2005, 1e12, [1e9] * 23 + [1e9 + 1e-3] + [2e9])
    S4, _ = rp.surge_table(rp.build_tables(mk_df([(m, 'sii', '1101', 'x', v) for m, v in r4.items()]))[0])
    check('T2 σ 低於相對門檻（1e-9×|D|平均）沒有分數', np.isnan(S4.loc[P('2008-01'), '1101']))
    r5 = rev_from_D(2005, 1000, [3] * 23 + [4] + [10])
    S5, _ = rp.surge_table(rp.build_tables(mk_df([(m, 'sii', '1101', 'x', v) for m, v in r5.items()]))[0])
    mu5 = (3 * 23 + 4) / 24; s5 = math.sqrt((23 * (3 - mu5) ** 2 + (4 - mu5) ** 2) / 23)
    check('T2 σ 很小但高於門檻仍有分數', close(S5.loc[P('2008-01'), '1101'], (10 - mu5) / s5, 1e-9))
    # ---- T3 2013 年遮蔽：2013-01～2015-12 沒有分數，2016-01 起有
    rng = np.random.default_rng(7)
    r6 = rev_from_D(2008, 5000, list(rng.integers(-50, 60, size=9 * 12).astype(float)))
    S6, D6 = rp.surge_table(rp.build_tables(mk_df([(m, 'sii', '2330', 'x', v) for m, v in r6.items()]))[0])
    check('T3 2013 年的 D 全缺', D6.loc[P('2013-01'):P('2013-12'), '2330'].isna().all())
    check('T3 2013-01～2015-12 沒有分數', S6.loc[P('2013-01'):P('2015-12'), '2330'].isna().all())
    check('T3 2016-01 有分數、2012-12 有分數', np.isfinite(S6.loc[P('2016-01'), '2330']) and np.isfinite(S6.loc[P('2012-12'), '2330']))
    # ---- T4 上市優先、母體逐月看市場別、歷史不分市場；缺月
    rows = []
    for m, v in r.items():
        if m < '2008-01-01':
            rows.append((m, 'otc', '3000', 'x', v))            # 早期在上櫃
        else:
            rows.append((m, 'otc', '3000', 'x', 999999.0)); rows.append((m, 'sii', '3000', 'x', v))   # 同月兩列：上市優先
    RvA, MKA = rp.build_tables(mk_df(rows)); SA, _ = rp.surge_table(RvA)
    check('T4 同月兩列取上市那一列', close(RvA.loc[P('2008-01'), '3000'], r['2008-01-01']))
    check('T4 上櫃時期的營收進歷史（2008-01 有分數）', close(SA.loc[P('2008-01'), '3000'], 5 / math.sqrt(24 / 23)))
    UA = rp.universe(SA, MKA)
    check('T4 母體只收當月市場別為 sii 者', len(UA[P('2008-01')]) == 1 and MKA.loc[P('2007-12'), '3000'] == 'otc')
    rows_gap = [(m, 'sii', '1101', 'x', v) for m, v in r.items() if m != '2007-06-01']
    Sg, _ = rp.surge_table(rp.build_tables(mk_df(rows_gap))[0])
    check('T4 缺一個月 → 視窗不齊、沒有分數', np.isnan(Sg.loc[P('2008-01'), '1101']))
    rows_bad = [(m, 'sii', '1101', 'x', (0.0 if m == '2007-06-01' else v)) for m, v in r.items()]
    check('T4 營收 ≤ 0 當缺值', np.isnan(rp.build_tables(mk_df(rows_bad))[0].loc[P('2007-06'), '1101']))
    # ---- T5 代號過濾
    dfc = mk_df([('2008-01-01', 'sii', c, 'x', 1.0) for c in ('1101', '9105', '0050', '12345', '911616', '2330')])
    check('T5 只留四碼、1～9 開頭、非 91 開頭', list(rp.build_tables(dfc)[0].columns) == ['1101', '2330'])
    # ---- T6 前 5% 家數
    check('T6 n＝max(10, floor(0.05N＋0.5))', [rp.top_n_count(x) for x in (30, 199, 250, 450, 470, 1000)] == [10, 10, 13, 23, 24, 50])
    # ---- T7 同分排序
    s = pd.Series({'2002': 3.0, '1101': 3.0, '1301': 5.0, '2330': 1.0})
    check('T7 同分依代號由小到大', rp.top_set(s, 3) == ['1301', '1101', '2002'])
    # ---- T8 等級相關
    from scipy.stats import spearmanr
    x = [1, 2, 2, 4, 5, 5, 7]; y = [3, 1, 1, 6, 6, 8, 9]
    check('T8 Spearman（含同分）與 scipy 相同', close(rp.spearman(x, y), float(spearmanr(x, y)[0])))
    check('T8 完全同序＝1、反序＝−1', close(rp.spearman([1, 2, 3], [10, 20, 30]), 1.0) and close(rp.spearman([1, 2, 3], [3, 2, 1]), -1.0))
    # ---- T9 逐月四個量（手造母體：40 家）
    codes = [str(1000 + i) for i in range(1, 41)]
    m1, m2, m3, m4 = P('2010-01'), P('2010-02'), P('2010-03'), P('2010-04')
    idx = [m1, m2, m3, m4]
    U = {m1: pd.Series({c: float(40 - i) for i, c in enumerate(codes)}),          # 1001 最高
         m2: pd.Series({c: float(40 - i) for i, c in enumerate(codes)}),          # 同序
         m3: pd.Series({c: float(i - 19.5) for i, c in enumerate(codes)}),        # 反序；前 20 家為負
         m4: pd.Series({c: 1.0 for c in codes[:29]})}                             # 只有 29 家
    MKt = pd.DataFrame('sii', index=idx, columns=codes)
    Yt = pd.DataFrame(0.1, index=idx, columns=codes)
    Yt.loc[m2, codes[:4]] = -0.2; Yt.loc[m2, codes[4]] = np.nan; MKt.loc[m2, codes[5]] = 'otc'
    mon = rp.monthly_measures(U, MKt, Yt, ks=(1, 2, 3)).set_index('month')
    check('T9 N＝40、n＝10', mon.loc['2010-01', 'N'] == 40 and mon.loc['2010-01', 'n'] == 10)
    check('T9 同序：P1＝1、P2＝1、P3＝1', close(mon.loc['2010-01', 'P1_k1'], 1.0) and mon.loc['2010-01', 'P2_k1'] == 1.0 and mon.loc['2010-01', 'P3_k1'] == 1.0)
    check('T9 反序：P1＝−1、P2＝0、P3＝0', close(mon.loc['2010-01', 'P1_k2'], -1.0) and mon.loc['2010-01', 'P2_k2'] == 0.0 and mon.loc['2010-01', 'P3_k2'] == 0.0)
    check('T9 P4：前 10 家扣 1 家無年增率、1 家非上市，分母 8，其中 4 家為負 → 0.5', mon.loc['2010-01', 'den_P4_k1'] == 8 and close(mon.loc['2010-01', 'P4_k1'], 0.5))
    check('T9 m+k 月母體不到 30 家：P1、P2 缺值', np.isnan(mon.loc['2010-01', 'P1_k3']) and np.isnan(mon.loc['2010-01', 'P2_k3']))
    check('T9 m 月母體不到 30 家：整月不算', np.isnan(mon.loc['2010-04', 'P1_k1']) and pd.isna(mon.loc['2010-04', 'n']) and mon.loc['2010-04', 'N'] == 29)
    check('T9 m+k 超出資料尾端：缺值', np.isnan(mon.loc['2010-03', 'P1_k2']))
    U2 = dict(U); U2[m2] = pd.Series({c: float(i) for i, c in enumerate(codes[6:] + ['9001', '9002', '9003', '9004', '9005', '9006'])})
    mon2 = rp.monthly_measures(U2, MKt, Yt, ks=(1,)).set_index('month')
    check('T9 留存率分母不到 5 家：缺值（前 10 家只剩 4 家仍在母體）', mon2.loc['2010-01', 'den_P2_k1'] == 4 and np.isnan(mon2.loc['2010-01', 'P2_k1']))
    check('T9 前 20 名版另計', mon.loc['2010-01', 'P2_top20_k1'] == 1.0 and mon.loc['2010-01', 'den_top20_k1'] == 20)
    # ---- T10 年值與部分年度
    mm = pd.DataFrame({'month': [f'2020-{i:02d}' for i in range(1, 13)] + [f'2021-{i:02d}' for i in range(1, 13)],
                       'P': [1.0] * 9 + [np.nan] * 3 + [2.0] * 8 + [np.nan] * 4})
    yv = rp.yearly_values(mm, 'P').set_index('year')
    check('T10 年值＝有值月份的平均；9 個月列入、8 個月不列入', yv.loc[2020, 'value'] == 1.0 and bool(yv.loc[2020, 'eligible']) and not bool(yv.loc[2021, 'eligible']))

    def yvf(d, months_=12):
        return pd.DataFrame({'year': list(d), 'value': list(d.values()), 'months': [months_ if not isinstance(months_, dict) else months_.get(y, 12) for y in d],
                             'eligible': [(months_ if not isinstance(months_, dict) else months_.get(y, 12)) >= 9 for y in d]})
    # ---- T11 Welch、逐年相關、截斷、調整後標準誤（手算）
    j = rp.judge(yvf({2008: 0.0, 2009: 2.0, 2019: 1.0, 2020: 3.0}))
    check('T11 差距 1、Welch 標準誤 √2', close(j['diff'], 1.0) and close(j['se_welch'], math.sqrt(2)))
    check('T11 ρ 原始值 −1 → 取下限 0.3', close(j['rho_raw'], -1.0) and j['rho_used'] == 0.3)
    check('T11 調整後標準誤＝√2×√(1.3/0.7)；差距 ≤ 1 倍 → 沒有看到差異', close(j['se_adj'], math.sqrt(2) * math.sqrt(1.3 / 0.7)) and j['verdict'] == '沒有看到差異')
    j2 = rp.judge(yvf({2008: 0.0, 2009: 1.0, 2010: 2.0, 2011: 3.0, 2019: 10.0, 2020: 11.0, 2021: 12.0, 2022: 13.0}))
    step = [0.0, 0.0, 0.0, 0.0, 10.0, 10.0, 10.0, 10.0]
    jh = rp.judge(yvf({**dict(zip(range(2008, 2016), step)), **dict(zip(range(2019, 2027), step))}))
    check('T11 ρ 原始值 5/7 高於上限 → 取 0.7', close(jh['rho_raw'], 5 / 7) and jh['rho_used'] == 0.7)
    e = [-1.5, -0.5, 0.5, 1.5]; num = 2 * (e[0] * e[1] + e[1] * e[2] + e[2] * e[3]); a2 = 2 * (e[0] ** 2 + e[1] ** 2 + e[2] ** 2); b2 = 2 * (e[1] ** 2 + e[2] ** 2 + e[3] ** 2)
    check('T11 ρ 手算相同（組內相鄰年份對、兩組合併）', close(j2['rho_raw'], num / math.sqrt(a2 * b2)))
    j3 = rp.judge(yvf({2008: 1.0, 2009: 1.0, 2019: 2.0, 2020: 2.0}))
    check('T11 分母為 0 → ρ 取 0.3', j3['rho_raw'] is None and j3['rho_used'] == 0.3)
    j4 = rp.judge(yvf({2008: 0.0, 2010: 2.0, 2019: 1.0, 2021: 3.0}))
    check('T11 年份不相鄰 → 沒有年份對 → ρ 取 0.3', j4['rho_raw'] is None and j4['rho_used'] == 0.3)
    # ---- T12 三種判定與三個條件
    B = {2008: 0.50, 2009: 0.52, 2010: 0.49, 2011: 0.51, 2012: 0.50, 2016: 0.51, 2017: 0.50, 2018: 0.52}
    A = {2019: 0.70, 2020: 0.72, 2021: 0.69, 2022: 0.71, 2023: 0.70, 2024: 0.72, 2025: 0.71}
    jj = rp.judge(yvf({**B, **A}))
    check('T12 明顯較高 → 看到差異（三個條件都成立、7 取 6）', jj['verdict'] == '看到差異' and jj['need_above'] == 6 and jj['n_above'] == 7 and jj['cond3'])
    A2 = dict(A); A2[2026] = 9.99
    jj2 = rp.judge(yvf({**B, **A2}, months_={2026: 6}))
    check('T12 2026 只有 6 個月：只列出、不列入判定', 2026 not in jj2['years_A'] and 2026 in jj2['not_eligible'] and close(jj2['mean_A'], jj['mean_A']))
    Bx = {2008: 0.10, 2009: 0.12, 2010: 0.09, 2011: 0.11, 2012: 0.10, 2016: 0.80, 2017: 0.81, 2018: 0.79}
    jj3 = rp.judge(yvf({**Bx, **A}))
    check('T12 高於「之前」合計但低於 2016～2018 → 條件③不成立、不得判看到差異', (not jj3['cond3']) and jj3['verdict'] != '看到差異' and jj3['diff_vs_B2'] < 0 < jj3['diff_vs_B1'])
    Am = {2019: 0.512, 2020: 0.572, 2021: 0.482, 2022: 0.592, 2023: 0.502, 2024: 0.582, 2025: 0.532}
    jj4 = rp.judge(yvf({**B, **Am}))
    check('T12 差距介於 1～2 倍調整後標準誤 → 分不出來', jj4['se_adj'] < jj4['diff'] <= 2 * jj4['se_adj'] and jj4['verdict'] == '分不出來')
    jj5 = rp.judge(yvf({**B, **{y: v - 0.3 for y, v in A.items()}}))
    check('T12 差距為負 → 沒有看到差異', jj5['diff'] < 0 and jj5['verdict'] == '沒有看到差異')
    check('T12 n_A 不是 7 時的換算：5→5、3→3、8→7', [int(math.ceil(6 * n / 7)) for n in (5, 3, 8)] == [5, 3, 7]
          and rp.judge(yvf({**B, 2019: .7, 2020: .7, 2021: .71, 2022: .72, 2023: .7}))['need_above'] == 5)
    check('T12 年值不足 2 個 → 分不出來', rp.judge(yvf({2008: 1.0, 2019: 2.0}))['verdict'] == '分不出來')
    check('T12 中位數：偶數個取中間兩個平均', rp.median([4, 1, 3, 2]) == 2.5 and rp.median([3, 1, 2]) == 2)
    # ---- T12b 段值：只用列入判定的年份；沒有年值的段回傳 None（產業分組與固定公司版也用這個函式）
    sg = rp.segments(yvf({2008: 1.0, 2010: 3.0, 2016: 5.0, 2019: 7.0, 2020: 9.0}, months_={2020: 6}))
    check('T12b 段值手算：2008～2012＝2、2013～2018＝5、2019～2026＝7（2020 只有 6 個月不計）',
          sg == {'2008～2012': 2.0, '2013～2018': 5.0, '2019～2026': 7.0})
    sg0 = rp.segments(yvf({2008: 1.0, 2009: 2.0}))
    check('T12b 沒有年值的段回傳 None', sg0['2008～2012'] == 1.5 and sg0['2013～2018'] is None and sg0['2019～2026'] is None)
    # ---- T13 總判定四格邏輯
    S_, N_, X_ = '看到差異', '沒有看到差異', '分不出來'
    check('T13 四個都看到差異才算', rp.overall([S_] * 4) == S_ and rp.overall([S_, S_, S_, X_]) == X_ and rp.overall([S_, S_, S_, N_]) == X_)
    check('T13 四個都沒有看到差異才算', rp.overall([N_] * 4) == N_ and rp.overall([N_, N_, N_, S_]) == X_)
    check('T13 不足四個一律分不出來', rp.overall([S_] * 3) == X_)
    # ---- T14 產業分組與固定公司
    ind = pd.DataFrame({'code': ['2330', '2330', '1101', '2317'], 'start': ['2004-01-01', '2010-01-01', '2004-01-01', '2004-01-01'],
                        'end': ['2009-12-31', None, None, None], 'industry': ['其他業', '半導體業', '水泥工業', '其他電子業']})
    el, ot, nn = rp.industry_groups(ind, ['2330', '1101', '2317', '9999'])
    check('T14 電子相關九類、無產業別歸其他並計數', el == {'2330', '2317'} and ot == {'1101', '9999'} and nn == 1)
    Uf = {P(f'{y}-{mth:02d}'): pd.Series({'1101': 1.0, **({'2330': 1.0} if not (y == 2020 and mth > 5) else {})}) for y in (2019, 2020) for mth in range(1, 13)}
    check('T14 固定公司：每個列入判定的年份都至少 6 個月在母體', rp.fixed_set(Uf, [2019, 2020]) == {'1101'})
    # ---- T15 門禁：沒有放行檔就拒絕；雜湊不符即停
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        def refused(**kw):
            try:
                rp.require_release(home=td, check_commit=False, **kw); return False
            except rp.Refuse:
                return True
        check('T15 沒有放行檔 → 拒絕', refused())
        dec = td / 'DEC.md'
        dec.write_text('| 2026-12-25 | D-999 | 放行執行：REV-PERSIST rev_persist。 | 總監 |\n', encoding='utf-8')
        (td / 'RELEASE_rev_persist.txt').write_text('PROGRAM=rev_persist\nDECISION=D-999\nPLAN_SHA256=aaa\nPLAN_SUPP_SHA256=sss\nCODE_SHA256=bbb\n', encoding='utf-8')
        check('T15 放行檔齊全且雜湊相符 → 通過', not refused(decisions=dec, code_sha='bbb', plan_sha='aaa'))
        check('T15 補充檔雜湊相符 → 通過', not refused(decisions=dec, code_sha='bbb', plan_sha='aaa', supp_sha='sss'))
        check('T15 補充檔雜湊不符 → 拒絕', refused(decisions=dec, code_sha='bbb', plan_sha='aaa', supp_sha='ttt'))
        check('T15 計畫雜湊不符 → 拒絕', refused(decisions=dec, code_sha='bbb', plan_sha='zzz'))
        check('T15 程式雜湊不符 → 拒絕', refused(decisions=dec, code_sha='ccc', plan_sha='aaa'))
        dec.write_text('| 2026-12-25 | D-999 | 不放行執行：REV-PERSIST rev_persist | 總監 |\n', encoding='utf-8')
        check('T15 決策列寫「不放行執行」→ 拒絕', refused(decisions=dec, code_sha='bbb', plan_sha='aaa'))
        dec.write_text('| 2026-12-25 | D-999 | 放行執行：REV-PERSIST rev_persist2 | 總監 |\n', encoding='utf-8')
        check('T15 程式名不完全相同 → 拒絕', refused(decisions=dec, code_sha='bbb', plan_sha='aaa'))
    try:
        rp.check_hash('x', 'a' * 64, 'b' * 64); ok = False
    except rp.Refuse:
        ok = True
    check('T15 資料檔雜湊不符即停', ok)
    # ---- T16 整段流程在合成資料上跑得完、結果可重現（不讀真實檔）
    rng = np.random.default_rng(20261225)
    rows = []
    for i in range(60):
        code = str(1100 + i); base = float(rng.integers(1000, 9000))
        seq = list(rng.normal(20, 60, size=20 * 12))
        rr = rev_from_D(2005, base, seq)
        rows += [(m, 'sii' if i % 6 else 'otc', code, 'x', max(v, 1.0)) for m, v in rr.items()]
    dfs = mk_df(rows)
    r1 = rp.analyse(dfs, ind); r2_ = rp.analyse(dfs, ind)
    check('T16 合成資料：整段流程跑完且兩次相同', r1['monthly'].equals(r2_['monthly']) and len(r1['monthly']) > 200)
    check('T16 合成資料：2013-02～2015-12 的 P1 全缺、2016 起有值', r1['monthly'].set_index('month').loc['2013-02':'2015-12', 'P1_k3'].isna().all()
          and np.isfinite(r1['monthly'].set_index('month').loc['2016-06', 'P1_k3']))
    jv = rp.judge(r1['yearly']['P1_k3'])
    check('T16 合成資料：判定欄有值且列入判定的年份不含不到 9 個月者', jv['verdict'] in (S_, N_, X_) and all(y not in jv['years_A'] + jv['years_B'] for y in jv['not_eligible']))
    bad = [n for n, okk in RES if not okk]
    print(f'\n共 {len(RES)} 項，失敗 {len(bad)} 項')
    if bad:
        print('失敗項：', bad); sys.exit(1)


if __name__ == '__main__':
    main()
