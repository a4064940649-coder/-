#!/usr/bin/env python3
"""GOV-03／GOV-05 單元測試（MON-58 G5～G9、G14；MON-58R H4～H6、H9、H10；D-018 Q4、D-019、D-023、D-024）。
只用合成資料與 governance/ 內檔案；另讀 o5 族群檔的 member_id／F_long 兩欄（p_adj_pipeline 的 trial_ids 綁定），不看任何候選報酬。
結果寫入本資料夾 gov03_test_results.json、gov03_test_log.txt（內容確定性：不含耗時，重跑雜湊不變）。
用法：python3 -I -B research/tw_stock_selection/governance/test/test_gov03.py
"""
import csv, hashlib, importlib.util, io, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
GOV = HERE.parent
sys.path.insert(0, str(GOV))
import mtlib as M  # noqa: E402
import gov03_registry as GR  # noqa: E402

RES, LOG = [], []


def check(name, ok, **info):
    clean = {}
    for k, v in info.items():
        if isinstance(v, (np.floating, float)): v = round(float(v), 10)
        elif isinstance(v, np.integer): v = int(v)
        clean[k] = v
    RES.append(dict(test=name, passed=bool(ok), **clean))
    line = f"[{'PASS' if ok else 'FAIL'}] {name} " + ' '.join(f'{k}={v}' for k, v in clean.items())
    LOG.append(line); print(line, flush=True)


def raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    return False


# ================================================================ 合成輸入
def ar_noise(rng, T, K, ar=0.2, sd=0.01):
    e = rng.standard_normal((T, K)) * sd
    for t in range(1, T):
        e[t] += ar * e[t - 1]
    return e


_MEM = list(csv.DictReader(M.MEMBERS_FILE.read_text(encoding='utf8').splitlines()))
IDS_T = [r['member_id'] for r in _MEM if r['F_long'] == 'True'][:8]
IDS_F = [r['member_id'] for r in _MEM if r['F_long'] == 'False'][:3]
TAIL = GR.tail()


def recore(judge, prereg=None):
    """補齊 BENCH v1.5 judge 核心欄位（合成值），重算 judge_core_sha256（D-026 錨點），並把 judge 指紋與版本清單寫入 prereg。"""
    judge.setdefault('spec_version', 'v1.5'); judge.setdefault('strategy_start', '2010-01-04'); judge.setdefault('strategy_sha256', 'y' * 64)
    judge.setdefault('windows', {'train': ['2009-12-31', '2017-12-29'], 'oos': ['2018-01-02', '2026-11-20']}); judge.setdefault('declared_sigma', None)
    for v, jv in judge.get('variants', {}).items():
        jv.setdefault('sigma_star', 0.15); jv.setdefault('sigma_source', 'realized_train')
    try:
        judge['judge_core_sha256'] = M.judge_core_sha256(judge)
    except (KeyError, TypeError, ValueError):
        judge.pop('judge_core_sha256', None)
    if prereg is not None:
        prereg['judge_sha256'] = M.judge_sha256(judge); prereg['variants'] = list(judge.get('variants', {}))
    return judge


def seal(judge, cand, prereg):
    """模擬 judge（BENCH-01 v1.5 契約）：sha256 欄記錄各版本基準與（合成測試用）候選序列指紋，算 judge_core_sha256，並寫入 prereg。"""
    sh = {}
    for v in judge.get('variants', {}):
        sh[f'{v}:bvol'] = 'x' * 64; sh[f'{v}:bvol_ref'] = 'x' * 64
        for X in M.BENCHES:
            cX = (cand.get(v) or {}).get(X) or {}
            for fk, suf in (('D', ''), ('M', '_M')):
                for t in ('d', 'dtilde'):
                    a = (cX.get(fk) or {}).get(t)
                    if a is not None:
                        sh[f'{v}:{t}{suf}:{X}'] = M.excess_sha256(a)
    judge['sha256'] = sh
    recore(judge, prereg)
    return judge, cand, prereg


def make_inputs(T=1200, K=8, seed=1, cand_mu=0.0, cand_mu_tilde=None, freq_m=False):
    rng = np.random.default_rng(seed)
    cand = {}
    for X in M.BENCHES:
        d = ar_noise(rng, T, 1)[:, 0] + cand_mu
        dt = ar_noise(rng, T, 1)[:, 0] + (cand_mu if cand_mu_tilde is None else cand_mu_tilde)
        cand[X] = {'D': {'d': d, 'dtilde': dt}}
    vers = {X: {'d': ar_noise(rng, T, K), 'dtilde': ar_noise(rng, T, K)} for X in M.BENCHES}
    fam = [dict(name='F_daily', freq='D', window='full', trial_ids=IDS_T[:5] + IDS_F[:K - 5], in_N=[i < 5 for i in range(K)], versions=vers)]
    if freq_m:
        fam.append(dict(name='F_month', freq='M', window='full', trial_ids=IDS_T[:K], in_N=[True] * K,
                        versions={X: {'d': ar_noise(rng, 60, K), 'dtilde': ar_noise(rng, 60, K)} for X in M.BENCHES}))
    judge = {'variants': {'realized': {'p_raw': {X: 0.004 for X in M.BENCHES},
                                       'detail': {X: {'h': 1.1, 'n_days': T} for X in M.BENCHES}}}}
    prereg = dict(V=0.25 / 252, B=10000, seed=7, alpha=0.05)
    J, C, P = seal(judge, {'realized': cand}, prereg)
    return J, C, fam, P


# ================================================================ G5：MT_SPEC v1.2 與 CORR-D016
spec = (GOV / 'MULTIPLE_TESTING_SPEC.txt').read_text(encoding='utf8')
MARK_C = '\n附錄 C：v1.2 原文（逐字保留，2026-12-07 GOV-03 定版；FREEZE 歷史 sha256 cabe976f…）\n'
body13 = spec[:spec.index(MARK_C)]
v12 = spec[spec.index(MARK_C) + len(MARK_C):]
body = v12[:v12.index('附錄 B：v1.1 原文')]          # v1.2 本文（G5-02、G5-03、G8-06 的歷史斷言沿用）
v11 = v12[v12.index('附錄 B：v1.1 原文'):].split('\n', 2)[2]
check('G5-01 MT_SPEC 現行版為 v1.3；v1.2 全文逐字在附錄 C（sha256＝v1.2 定版 cabe976f…）；v1.1 全文仍在其附錄 B（b7224f61…）',
      spec.startswith('GOV-02／GOV-03／GOV-05 多重測試與過度擬合檢定方法規格（MULTIPLE_TESTING_SPEC）v1.3')
      and hashlib.sha256(v12.encode('utf8')).hexdigest() == 'cabe976f76544a6104a14a3ca72a03980169035b6eeb9f14ee9b0a7a0ccb50f9'
      and hashlib.sha256(v11.encode('utf8')).hexdigest() == 'b7224f615409b93c015fa0a261fc1daf972a8cb0836c26161622a8616ed6967c')
check('G5-08 v1.3 本文：帳尾 6,334／11,734、GOV-04（＋612／＋901）與 GOV-05（＋46／＋92）增量、D-023(4) 模型內估計不計（1,624）',
      all(x in body13 for x in ('6,334', '6,341', '11,734', '＋612', '＋901', '＋46', '＋92', '1,624', 'D-023(4)', 'D-027')))
check('G5-09 H9：v1.3 本文不再有「回填 benchlib.evaluate」「evaluate(p_adj」「兩個檔」等舊敘述',
      not any(x in body13 for x in ('回填 benchlib.evaluate', 'evaluate(p_adj', '兩個檔')))
check('G5-02 v1.2 本文含 D-016 N_upper 9,857、現行 N 5,676／N_upper 10,741、BVOL_REF 三欄 p_adj、對數口徑 h、第十節管線',
      all(x in body for x in ('9,857', '5,676', '10,741', "{'BVOL', 'B0050', 'BVOL_REF'}", 'benchlib.vol_ratio_h', '十、一站式判定管線')))
check('G5-03 9.2「NaN 落入 L 分支」與 4.4c「交集版」舊敘述已標為 v1.2 BENCH 行為並更新',
      '已不適用' in body and 'BenchInputError' in body.split('  9.2 BENCH-01 evaluate()')[1][:400])
rows = list(csv.DictReader(io.StringIO((GOV / 'trial_registry.csv').read_bytes().decode('utf8'), newline='')))
byc = {r['題目代號']: r for r in rows}
r16 = byc.get('CORR-D016')
check('G5-04 registry 有 CORR-D016 更正列：N 增量 0、結論以「更正列：」開頭、對帳備註 9,654→9,857',
      r16 is not None and r16['計入試驗數'] == '0' and r16['結論'].startswith('更正列：') and '9,654→9,857' in r16['對帳備註'])
cum, ok_chain = 0, True
for r in rows:
    cum += int(r['計入試驗數']); ok_chain &= int(r['累計N']) == cum
check('G5-05 registry 逐列累計 N 無誤、序號連續；第 285 行（序 284，GOV-03 帳尾）快照＝5,676，帳尾 ≥ 5,676（D-023(1)）',
      ok_chain and int(rows[283]['累計N']) == 5676 and rows[283]['序'] == '284' and cum >= 5676
      and [int(r['序']) for r in rows] == list(range(1, len(rows) + 1)), N=cum, rows=len(rows))
nu, nu284, nu_ok = None, None, True
for r in rows[274:]:
    s = r['對帳備註']
    if 'N_upper：' in s:
        seg = s.split('N_upper：')[1].split('（')[0].split('；')[0]
        # 序 341（MIX-05-GOVADD，D-044）備註數值後直接接「。」；該列已被帳本雜湊鏈鎖定、只增不改，
        # 故只對此一序號以「。」截斷（D-144 ⑨、D-177 ⑤、D-181）。其他列不放寬。
        if r['序'] == '341':
            seg = seg.split('。')[0]
        a_, b_ = seg.split('→')
        a_, b_ = int(a_.replace(',', '')), int(b_.replace(',', ''))
        nu_ok &= (nu is None or a_ == nu) and b_ >= a_
        nu = b_
    if r['序'] == '284':
        nu284 = nu
check('G5-06 N_upper 鏈連續且只增不減；第 285 行快照＝10,741（＝9,857＋754＋14＋116），帳尾 ≥ 10,741（D-023(1)）',
      nu_ok and nu284 == 10741 == 9857 + 754 + 14 + 116 and nu >= 10741, N_upper=nu)
check('G5-10 gov03_registry.tail 讀出的帳尾＝逐列重算（N、N_upper）', TAIL['N'] == cum and TAIL['N_upper'] == nu, N=TAIL['N'], N_upper=TAIL['N_upper'])
gov03 = [r for r in rows if r['題目代號'].startswith('CORR-D018-')]
check('G5-07 GOV-03 更正列 8 列，計入合計 754、全部 帳上累計記錄值＝累計N', len(gov03) == 8 and sum(int(r['計入試驗數']) for r in gov03) == 754
      and all(r['帳上累計記錄值'] == r['累計N'] for r in gov03))

# ================================================================ G6：一站式管線
J, C, F, P = make_inputs()
out = M.p_adj_pipeline(J, C, F, P)
check('G6-01 完整輸入 → 定版、三欄 p_adj_final', out['status'] == '定版' and out['p_adj_final'] is not None
      and set(out['p_adj_final']) == set(M.BENCHES) and not out['reasons'], reasons=len(out['reasons']))
rec = out['per_variant']['realized']['BVOL']
check('G6-02 p_adj＝max(p_SPA, p_bonf, 1−min DSR)，且 p_bonf＝min(1, N_missing×p_raw＋p_SPA)',
      abs(rec['p_adj'] - max(rec['p_spa'], rec['p_bonf'], 1 - rec['dsr_min'])) < 1e-15
      and abs(rec['p_bonf'] - min(1, out['n_missing']['n_missing'] * 0.004 + rec['p_spa'])) < 1e-15,
      p_adj=rec['p_adj'], p_spa=rec['p_spa'], p_bonf=rec['p_bonf'])
dr = rec['dsr']
check('G6-03 DSR 兩口徑（N、N_upper）× d／d̃ 取最小；N_upper 較嚴',
      abs(rec['dsr_min'] - min(min(x['dsr_full'], x['dsr_upper']) for x in dr.values())) < 1e-15
      and all(x['dsr_upper'] <= x['dsr_full'] + 1e-15 for x in dr.values()))
check('G6-04 SPA 組合數＝族群 1×d／d̃ 2×近似 3×L 三檔 3＝18，且 L 為 0.5L／L／2L',
      rec['n_spa_runs'] == 18 and rec['p_spa'] >= 0, L_base=rec['p_spa_argmax']['L_base'])
# d／d̃ 取嚴：d 強正、d̃ 0 → 取到 d̃ 的較大 p
J2, C2, F2, P2 = make_inputs(cand_mu=0.004, cand_mu_tilde=0.0, seed=3)
o2 = M.p_adj_pipeline(J2, C2, F2, P2)
r2 = o2['per_variant']['realized']['BVOL']
check('G6-05 d／d̃ 取較大 p：候選只是多承擔風險（d 強、d̃ 無）時 p_SPA 取自 d̃', r2['p_spa_argmax']['version'] == 'dtilde' and r2['p_spa'] > 0.05,
      p_spa=r2['p_spa'])
# T<1000：用 max(p_c, p_u)
J3, C3, F3, P3 = make_inputs(T=600, seed=4)
o3 = M.p_adj_pipeline(J3, C3, F3, P3)
a3 = o3['per_variant']['realized']['B0050']['p_spa_argmax']
check('G6-06 評估窗 <1,000 日 → p_used＝max(p_c, p_u)', abs(a3['p_used'] - max(a3['p_c'], a3['p_u'])) < 1e-15 and a3['T'] == 600)
# 多 σ* 版本取最大
J4, C4, F4, P4 = make_inputs(T=400, seed=5)
J4['variants']['declared'] = json.loads(json.dumps(J4['variants']['realized'])); J4['variants']['declared']['p_raw'] = {X: 0.2 for X in M.BENCHES}
C4['declared'] = C4['realized']; seal(J4, C4, P4)
o4 = M.p_adj_pipeline(J4, C4, F4, P4)
check('G6-07 多個 σ* 版本（宣告／實現）→ 各欄取跨版最大', all(o4['p_adj_final'][X] == max(o4['per_variant'][v][X]['p_adj'] for v in o4['per_variant'])
                                                       for X in M.BENCHES) and o4['p_adj_final']['BVOL'] >= o4['per_variant']['declared']['BVOL']['p_adj'])
# D-021（BENCH v1.4）：variants＝declared／realized_preoos／ex_post；h 在 variant 層；ex_post 無 h 以 d 計；各版 excess 互入族群
J5, C5, F5, P5 = make_inputs(T=400, seed=8)
base5 = J5['variants']['realized']
J5['variants'] = {
    'declared': dict(p_raw=dict(base5['p_raw']), detail={X: {'n_days': 400} for X in M.BENCHES}, h={X: 1.2 for X in M.BENCHES}, sigma_source='declared'),
    'realized_preoos': dict(p_raw={X: 0.03 for X in M.BENCHES}, detail={X: {'n_days': 400} for X in M.BENCHES}, h={X: 0.9 for X in M.BENCHES}, sigma_source='realized_preoos'),
    'ex_post': dict(p_raw={X: 0.05 for X in M.BENCHES}, detail={X: {'n_days': 400} for X in M.BENCHES}, h=None, sigma_source='ex_post_oos')}
rng5 = np.random.default_rng(81)
C5 = {v: {X: {'D': {'d': ar_noise(rng5, 400, 1)[:, 0], 'dtilde': ar_noise(rng5, 400, 1)[:, 0]}} for X in M.BENCHES} for v in J5['variants']}
del C5['ex_post']['BVOL']['D']['dtilde']
seal(J5, C5, P5)
o5 = M.p_adj_pipeline(J5, C5, F5, P5)
ep = o5['per_variant']['ex_post']['BVOL']
check('G6-10 D-021：ex_post 無 h → 不暫定、h＝1、d̃＝d（兩版 DSR 相同）', o5['status'] == '定版' and ep['h_used'] == 1.0
      and ep['dsr']['d']['dsr_full'] == ep['dsr']['dtilde']['dsr_full'], reasons=len(o5['reasons']))
check('G6-11 D-021：每個 variant 的 excess 都進族群（每次 SPA 另含其他 2 版本欄）',
      all(o5['per_variant'][v][X]['p_spa_argmax']['n_sibling_variants'] == 2 for v in o5['per_variant'] for X in M.BENCHES))
check('G6-12 D-021：各基準鍵 p_adj 取三個 variants 的最大值',
      all(o5['p_adj_final'][X] == max(o5['per_variant'][v][X]['p_adj'] for v in o5['per_variant']) for X in M.BENCHES))
J6 = json.loads(json.dumps(J5)); J6['variants']['realized_preoos']['h'] = None; P6 = dict(P5); seal(J6, C5, P6)
check('G6-13 非 ex_post 版本缺 h 仍暫定', M.p_adj_pipeline(J6, C5, F5, P6)['status'] == '暫定')
Js = json.dumps(J, ensure_ascii=False)
check('G6-08 judge 以原始 JSON 字串輸入（prereg 記錄該字串的 sha256）結果相同',
      M.p_adj_pipeline(Js, C, F, dict(P, judge_sha256=hashlib.sha256(Js.encode('utf8')).hexdigest()))['p_adj_final'] == out['p_adj_final'])
# 暫定條件
prov = {}
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['B'] = 2000; prov['B<10000'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['alpha'] = 0.5; prov['alpha≠0.05'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['B'] = '10000'; prov['B 為字串'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['V'] = None; prov['缺 V'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Jx['variants']['realized']['p_raw']['BVOL_REF'] = float('nan'); seal(Jx, Cx, Px); prov['p_raw NaN'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Jx['variants']['realized']['detail']['B0050']['h'] = None; seal(Jx, Cx, Px); prov['缺 h'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); prov['族群為空'] = M.p_adj_pipeline(Jx, Cx, [], Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Fx[0]['versions']['BVOL_REF']; prov['族群缺 BVOL_REF 近似'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Cx['realized']['BVOL']['D']['d'][10] = np.nan; seal(Jx, Cx, Px); prov['候選含缺值'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Cx['realized']['BVOL']['D']['d'] = Cx['realized']['BVOL']['D']['d'][:-5]; seal(Jx, Cx, Px); prov['長度≠n_days'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Cx['realized']['BVOL_REF']; seal(Jx, Cx, Px); prov['候選缺 BVOL_REF'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6, freq_m=True); prov['月頻族群但候選缺月頻'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Fx[0]['trial_ids'] = Fx[0]['trial_ids'][:-1]; Fx[0]['in_N'] = Fx[0]['in_N'][:-1]; prov['trial_ids 不符'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
prov['judge 無 variants'] = M.p_adj_pipeline({}, C, F, dict(P, judge_sha256=M.judge_sha256({}), variants=[]))
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Jx['sha256'] = {k: v for k, v in Jx['sha256'].items() if ':d' not in k}
recore(Jx, Px); prov['judge 未記錄候選 sha（陣列輸入）'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Jx['judge_core_sha256']; Px = {k: v for k, v in Px.items() if k != 'judge_sha256'}
prov['judge 無 judge_core_sha256（非 v1.5 輸出）'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
for k, o in prov.items():
    check(f'G6-09 缺漏「{k}」→ 暫定且 p_adj_final＝None', o['status'] == '暫定' and o['p_adj_final'] is None and len(o['reasons']) >= 1,
          first_reason=o['reasons'][0] if o['reasons'] else '')

# ================================================================ G7：區塊長度與欄序無關
rng = np.random.default_rng(11)
d = np.column_stack([ar_noise(rng, 800, 1, ar=0.0)] + [ar_noise(rng, 800, 1, ar=a) for a in np.linspace(0, 0.9, 119)])
perm = np.r_[0, 1 + rng.permutation(119)]
L1, L2 = M.block_length(d), M.block_length(d[:, perm])
s1, s2 = M.spa(d, B=999, seed=3), M.spa(d[:, perm], B=999, seed=3)
check('G7-01 打亂欄序：block_length 完全相同', L1 == L2, L=L1)
check('G7-02 打亂欄序：SPA 的 L、p_l／p_c／p_u 完全相同', s1['mean_block'] == s2['mean_block'] and all(s1[k] == s2[k] for k in ('p_l', 'p_c', 'p_u')),
      p_c=s1['p_c'])
r1, r2_ = M.reality_check(d, B=999, seed=3), M.reality_check(d[:, perm], B=999, seed=3)
check('G7-03 打亂欄序：RC 的 L 與 p 完全相同', r1['mean_block'] == r2_['mean_block'] and r1['p'] == r2_['p'], p=r1['p'])
old_rule = lambda x: float(np.median([M.optimal_block_length(x[:, k]) for k in range(min(x.shape[1], 50))]))
check('G7-04 對照：v1.1 舊規則（前 50 欄）在同一矩陣打亂後 L 會變（重現 MON-58 缺陷）', old_rule(d) != old_rule(d[:, perm]),
      L_old_a=old_rule(d), L_old_b=old_rule(d[:, perm]))
Jp, Cp, Fp, Pp = make_inputs(seed=12)
o_a = M.p_adj_pipeline(Jp, Cp, Fp, Pp)
pk = np.random.default_rng(13).permutation(8)
Fp[0]['trial_ids'] = [Fp[0]['trial_ids'][i] for i in pk]; Fp[0]['in_N'] = [Fp[0]['in_N'][i] for i in pk]
Fp[0]['versions'] = {X: {t: v[:, pk] for t, v in Fp[0]['versions'][X].items()} for X in M.BENCHES}
o_b = M.p_adj_pipeline(Jp, Cp, Fp, Pp)
check('G7-05 打亂族群欄序：管線 p_adj 三欄完全相同', o_a['p_adj_final'] == o_b['p_adj_final'])
c = rng.standard_normal(800); c2 = np.zeros(800)
for t in range(1, 800): c2[t] = 0.9 * c2[t - 1] + c[t]
dd = np.column_stack([c2, rng.standard_normal((800, 20))])
check('G7-06 候選欄自相關大於族群中位數時，管線 L 取候選欄長度（較保守）', M.block_length(dd, cand_col=0) == M.optimal_block_length(dd[:, 0]) > M.block_length(dd),
      L_cand=M.block_length(dd, cand_col=0), L_med=M.block_length(dd))

# ================================================================ G8：N_missing 依公式
a = M.n_missing(4922, 9654, 3803, 3803 + 4553)
b = M.n_missing(4922, 9857, 3803, 3803 + 4553)
c_ = M.n_missing(4922, 9857, 3803, 3803 + 4553 + 200)
e = M.n_missing(5676, 10741, 3804, 3804 + 4553)
check('G8-01 v1.1 數字重現：N_upper 9,654 → 1,298', a['n_missing'] == 1298)
check('G8-02 MON-58：N_upper 9,857 → 1,501；LONG-S32 200 條入族群 → 1,301', b['n_missing'] == 1501 and c_['n_missing'] == 1301)
check('G8-03 v1.2 定版估計：N 5,676、N_upper 10,741、族群 3,804＋4,553 → 2,384（N_upper 口徑較嚴）',
      e['n_missing'] == 2384 and e['chosen'] == 'N_upper' and e['caliber_N'] == 1872)
check('G8-04 管線以實際 trial_ids 計算 N_missing（合成族群 8 條、其中 5 條屬 N）',
      out['n_missing']['n_missing'] == max(TAIL['N'] - 5, TAIL['N_upper'] - 8) and out['n_family_trials'] == 8 and out['n_family_trials_in_N'] == 5
      and out['N'] == TAIL['N'] and out['N_upper'] == TAIL['N_upper'])
check('G8-05 輸入矛盾報錯：N_upper<N、族群屬 N 數 > 總數', raises(lambda: M.n_missing(10, 5, 0, 0), ValueError) and raises(lambda: M.n_missing(10, 20, 5, 3), ValueError))
check('G8-06 MT_SPEC v1.2 寫明 1,298 停用、1,501 與 2,384', all(x in body for x in ('1,298 停用', '1,501', '2,384')))

# ================================================================ G9：防重跑與逐列鏈
tmp = Path(tempfile.mkdtemp(prefix='gov03_', dir=str(Path(tempfile.gettempdir()))))
try:
    cp = tmp / 'governance'; shutil.copytree(GOV, cp, ignore=shutil.ignore_patterns('test', '__pycache__'))
    before = (cp / 'trial_registry.csv').read_bytes()
    pr = subprocess.run([sys.executable, '-I', '-B', str(cp / 'build_registry.py')], capture_output=True, text=True, timeout=60)
    check('G9-01 凍結狀態下執行 build_registry.py → 結束碼 2、拒絕訊息、registry 位元組不變',
          pr.returncode == 2 and '拒絕執行' in pr.stderr and (cp / 'trial_registry.csv').read_bytes() == before, rc=pr.returncode)

    def load_br(path):
        sp = importlib.util.spec_from_file_location('br_copy', str(path)); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
    (cp / 'FREEZE.sha256').unlink()
    br = load_br(cp / 'build_registry.py')
    check('G9-02 刪掉 FREEZE 仍拒絕（已有更正列、逐列鏈存在）', raises(lambda: br.refuse_if_frozen(cp), br.FrozenRegistryError))
    (cp / 'registry_chain.txt').unlink()
    lines = before.split(b'\r\n')
    (cp / 'trial_registry.csv').write_bytes(b'\r\n'.join(lines[:275]) + b'\r\n')
    check('G9-03 只有原始 275 行、無 FREEZE、無鏈時才不拒絕（guard 本身不誤擋）', not raises(lambda: br.refuse_if_frozen(cp)))
    bad = bytearray(b'\r\n'.join(lines[:275]) + b'\r\n'); bad[5000] ^= 1
    (cp / 'trial_registry.csv').write_bytes(bytes(bad))
    check('G9-04 前 275 行被改 → guard 拒絕', raises(lambda: br.refuse_if_frozen(cp), br.FrozenRegistryError))
    # 逐列鏈
    shutil.copy(GOV / 'trial_registry.csv', cp / 'trial_registry.csv'); shutil.copy(GOV / 'registry_chain.txt', cp / 'registry_chain.txt')
    shutil.copy(GOV / 'FREEZE.sha256', cp / 'FREEZE.sha256')
    v = GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt')
    check('G9-05 正本 verify 通過（PREFIX＋全鏈）', v['prefix_ok'] and v['chain_ok'] and v['chain_len'] == v['lines'], lines=v['lines'])
    raw = (cp / 'trial_registry.csv').read_bytes(); L_ = raw.split(b'\r\n')
    L2 = list(L_); assert b',72,72,' in L2[277]; L2[277] = L2[277].replace(b',72,72,', b',71,72,')
    (cp / 'trial_registry.csv').write_bytes(b'\r\n'.join(L2))
    check('G9-06 改第 278 行（新增列，PREFIX 不涵蓋）→ 鏈式雜湊抓到', raises(lambda: GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt'), GR.RegistryError))
    (cp / 'trial_registry.csv').write_bytes(b'\r\n'.join(L_[:-2]) + b'\r\n')
    check('G9-07 刪最後一列 → 抓到', raises(lambda: GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt'), GR.RegistryError))
    shutil.copy(GOV / 'trial_registry.csv', cp / 'trial_registry.csv')
    dup = [dict(GR.gov03_rows()[0][1])]
    check('G9-08 重複題目代號追加 → 拒絕，檔案不變', raises(lambda: GR.append_rows(dup, cp / 'trial_registry.csv', cp / 'registry_chain.txt'), GR.RegistryError)
          and (cp / 'trial_registry.csv').read_bytes() == (GOV / 'trial_registry.csv').read_bytes())
    newr = dict(dup[0]); newr['題目代號'] = 'CORR-TEST-ONLY'; newr['計入試驗數'] = 3
    (head, n), seq, cumN = GR.append_rows([newr], cp / 'trial_registry.csv', cp / 'registry_chain.txt')
    v2 = GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt', allow_unfrozen_tail=True)
    check('G9-09 合法追加（副本）：累計 N＋3、鏈延長且驗證通過、舊行位元組不變',
          cumN == TAIL['N'] + 3 and v2['chain_len'] == n == v['lines'] + 1 and (cp / 'trial_registry.csv').read_bytes().startswith((GOV / 'trial_registry.csv').read_bytes()))
    check('G16-01 H5：追加後未執行 gov03_freeze → 嚴格 verify 拒絕（帳尾未凍結）',
          raises(lambda: GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt'), GR.RegistryError))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ================================================================ G15：H4 管線輸入綁定（MON-58R P3b／P3c／P4／P5／P6b／P7）
PE = M.PipelineInputError
Jb, Cb, Fb, Pb = make_inputs(T=300, seed=21)
ob = M.p_adj_pipeline(Jb, Cb, Fb, Pb)
check('G15-01 綁定完整 → 定版；N、N_upper 取自帳尾；輸出記錄 judge、prereg、候選、族群、帳本、族群檔、mtlib 的 sha',
      ob['status'] == '定版' and ob['N'] == TAIL['N'] and ob['N_upper'] == TAIL['N_upper']
      and ob['inputs_sha256']['judge'] == Pb['judge_sha256'] and ob['inputs_sha256']['registry']['sha256'] == TAIL['registry_sha256']
      and ob['inputs_sha256']['mtlib'] == hashlib.sha256((GOV / 'mtlib.py').read_bytes()).hexdigest()
      and len(ob['inputs_sha256']['candidate']) == 6 and 'F_daily' in ob['inputs_sha256']['families'] and ob['inputs_sha256']['members']['sha256'])
check('G15-02 MON-58R P5：prereg 填 N＝1 → 拒絕（PipelineInputError）', raises(lambda: M.p_adj_pipeline(Jb, Cb, Fb, dict(Pb, N=1)), PE))
check('G15-03 prereg 填 N_upper≠帳尾 → 拒絕；填與帳尾相同則照常', raises(lambda: M.p_adj_pipeline(Jb, Cb, Fb, dict(Pb, N_upper=10741)), PE)
      and M.p_adj_pipeline(Jb, Cb, Fb, dict(Pb, N=TAIL['N'], N_upper=TAIL['N_upper']))['p_adj_final'] == ob['p_adj_final'])
Fz = [dict(Fb[0])]; Tz = len(Cb['realized']['BVOL']['D']['d'])
Fz[0]['trial_ids'] = Fb[0]['trial_ids'] + [f'fake_{i}' for i in range(280)]; Fz[0]['in_N'] = Fb[0]['in_N'] + [True] * 280
Fz[0]['versions'] = {X: {t: np.column_stack([Fb[0]['versions'][X][t], np.full((Tz, 280), -0.05)]) for t in ('d', 'dtilde')} for X in M.BENCHES}
check('G15-04 MON-58R P6b：族群灌入 280 個假 trial_id → 拒絕', raises(lambda: M.p_adj_pipeline(Jb, Cb, Fz, Pb), PE))
Fw = [dict(Fb[0])]; Fw[0]['in_N'] = [True] * len(Fb[0]['in_N'])
Fd = [dict(Fb[0])]; Fd[0]['trial_ids'] = [Fb[0]['trial_ids'][0]] * len(Fb[0]['trial_ids'])
check('G15-05 真 trial_id 但 in_N 與族群檔 F_long 不符 → 拒絕；同族群重複 id → 拒絕',
      raises(lambda: M.p_adj_pipeline(Jb, Cb, Fw, Pb), PE) and raises(lambda: M.p_adj_pipeline(Jb, Cb, Fd, Pb), PE))
J7 = json.loads(json.dumps(Jb)); J7['variants']['realized']['p_raw']['BVOL'] = 0.01
check('G15-06 MON-58R P7：改 judge JSON 的 p_raw（sha 未變）→ 拒絕', raises(lambda: M.p_adj_pipeline(J7, Cb, Fb, Pb), PE))
Jv, Cv, Fv, Pv = make_inputs(T=300, seed=22)
Jv['variants']['declared'] = json.loads(json.dumps(Jv['variants']['realized'])); Cv['declared'] = {X: {'D': {k: a + 0.001 for k, a in Cv['realized'][X]['D'].items()}} for X in M.BENCHES}
seal(Jv, Cv, Pv)
Jdel = json.loads(json.dumps(Jv)); del Jdel['variants']['declared']; Cdel = {'realized': Cv['realized']}
check('G15-07 MON-58R P3b：刪 judge 一個 variant、只給剩下的候選（PREREG 不變）→ 拒絕', raises(lambda: M.p_adj_pipeline(Jdel, Cdel, Fv, Pv), PE))
Pdel = dict(Pv, judge_sha256=M.judge_sha256(Jdel), variants=['realized'])
check('G15-08 MON-58R P3c：刪 variant 並同步改 prereg 的 sha 與版本清單 → judge 自身 sha256 欄仍記錄被刪版本 → 拒絕',
      raises(lambda: M.p_adj_pipeline(Jdel, Cdel, Fv, Pdel), PE))
check('G15-09 judge variants 與 PREREG 凍結清單不同 → 拒絕', raises(lambda: M.p_adj_pipeline(Jv, Cv, Fv, dict(Pv, variants=['realized'])), PE))
C8 = json.loads(json.dumps({v: {X: {'D': {k: list(a) for k, a in Cb[v][X]['D'].items()}} for X in M.BENCHES} for v in Cb}))
C8['realized']['BVOL']['D']['d'][0] += 0.001
check('G15-10 MON-58R P4：候選超額序列與 judge 記錄的 sha 不同（長度相同）→ 拒絕', raises(lambda: M.p_adj_pipeline(Jb, C8, Fb, Pb), PE))
J9 = json.loads(json.dumps(Jb)); del J9['variants']['realized']['p_raw']['B0050']; P9 = dict(Pb); seal(J9, Cb, P9)
check('G15-11 judge 缺某基準的 p_raw 鍵 → 拒絕', raises(lambda: M.p_adj_pipeline(J9, Cb, Fb, P9), PE))
check('G15-12 D-026：輸出原樣抄錄 judge_core_sha256；prereg 不帶 judge_sha256 時以 judge_core_sha256 為錨點仍可定版',
      ob['judge_core_sha256'] == Jb['judge_core_sha256'] == M.judge_core_sha256(Jb) and ob['inputs_sha256']['judge_core'] == Jb['judge_core_sha256']
      and M.p_adj_pipeline(Jb, Cb, Fb, {k: v for k, v in Pb.items() if k != 'judge_sha256'})['status'] == '定版')
check('G15-13 D-026：prereg 記錄的 judge_core_sha256 與 judge 不符 → 拒絕', raises(lambda: M.p_adj_pipeline(Jb, Cb, Fb, dict(Pb, judge_core_sha256='0' * 64)), PE))
J14 = json.loads(json.dumps(Jb)); J14['variants']['realized']['detail']['BVOL']['n_days'] = 299; J14['sha256']['realized:bvol'] = 'z' * 64
P14 = dict(Pb); P14.pop('judge_sha256')
check('G15-14 D-026：改 judge 的 n_days 或序列 sha（prereg 不帶 judge_sha256）→ 與 judge_core_sha256 不符 → 拒絕',
      raises(lambda: M.p_adj_pipeline(J14, Cb, Fb, P14), PE))
J15 = json.loads(json.dumps(Jb)); del J15['variants']['realized']['sigma_star']
check('G15-15 judge 宣告 judge_core_sha256 但缺核心欄位 → 拒絕', raises(lambda: M.p_adj_pipeline(J15, Cb, Fb, P14), PE))

# ================================================================ G16：H5 鏈式雜湊洗白（MON-58R R2、R3）＋ G17：H6 逐列算術
tmp = Path(tempfile.mkdtemp(prefix='gov05_', dir=str(Path(tempfile.gettempdir()))))
try:
    cp = tmp / 'governance'; cp.mkdir()
    def fresh():
        for f in ('trial_registry.csv', 'registry_chain.txt', 'FREEZE.sha256'):
            shutil.copy(GOV / f, cp / f)
    R_, C_ = cp / 'trial_registry.csv', cp / 'registry_chain.txt'
    def mod_row(lineno, old=b',', new=b',', n=1):
        L = R_.read_bytes().split(b'\r\n'); L[lineno - 1] = L[lineno - 1].replace(old, new, n); R_.write_bytes(b'\r\n'.join(L))
    fresh()
    check('G16-02 副本未改 → verify 通過（含程式內錨點 285／325／337 與 FREEZE 錨點）', GR.verify(R_, C_)['anchors'] >= 6)
    fresh(); mod_row(281, b',6,6,', b',1,6,')
    txt = C_.read_text(encoding='utf8').splitlines(); C_.write_text('\n'.join(txt[:2 + 275]) + '\n', encoding='utf8')
    check('G16-03 R2：改第 281 行＋把鏈檔截到 275 行 → verify 拒絕', raises(lambda: GR.verify(R_, C_), GR.RegistryError))
    fresh(); txt = C_.read_text(encoding='utf8').splitlines(); C_.write_text('\n'.join(txt[:2 + 330]) + '\n', encoding='utf8')
    check('G16-04 只截短鏈檔（帳本未改）→ verify 拒絕', raises(lambda: GR.verify(R_, C_), GR.RegistryError))
    fresh(); mod_row(300, b'CORR-D022', b'CORR-D099'); C_.unlink()
    check('G16-05 R3：改列＋刪鏈檔＋write_chain 重建 → 拒絕（錨點）', raises(lambda: GR.write_chain(R_, C_), GR.RegistryError)
          and raises(lambda: GR.verify(R_, C_, require_chain=False), GR.RegistryError))
    # 完全洗白嘗試：改列、手工重建全鏈、重寫 FREEZE 的 PREFIX／CHAIN 錨點 → 程式內 ANCHORS 與 git 歷史仍抓到
    fresh(); mod_row(330, b'CORR-D023', b'CORR-D098')
    Lc = GR.raw_lines(R_); cc = GR.chain_of(Lc)
    C_.write_text('#\n#\n' + ''.join(f'{i + 1}\t{h}\n' for i, h in enumerate(cc)), encoding='utf8')
    fzt = [ln for ln in (cp / 'FREEZE.sha256').read_text(encoding='utf8').splitlines() if not ln.startswith(('# PREFIX', '# CHAIN'))]
    fzt += [f'# PREFIX {GR.PREFIX_SHA}  trial_registry.csv[行1-275]', f'# CHAIN {len(Lc)} {cc[-1]}  forged']
    (cp / 'FREEZE.sha256').write_text('\n'.join(fzt) + '\n', encoding='utf8')
    check('G16-06 改第 330 行＋重建全鏈＋重寫 FREEZE 錨點 → 程式內 ANCHORS 拒絕', raises(lambda: GR.verify(R_, C_), GR.RegistryError))
    hist = GR.git_history()
    Lg = GR.raw_lines(GOV / 'trial_registry.csv'); Lm = list(Lg); Lm[300] = Lm[300].replace(b'CORR-D022', b'CORR-D097', 1)
    check('G16-07 git 歷史：正本與各版一致；改任一已進版列 → check_history 拒絕',
          GR.check_history(Lg, GR.read_chain(GOV / 'registry_chain.txt'), GR.chain_of(Lg), hist) >= 3
          and raises(lambda: GR.check_history(Lm, list(enumerate(GR.chain_of(Lm), 1)), GR.chain_of(Lm), hist), GR.RegistryError))
    check('G16-08 正本 verify 有查 git 歷史（版本數 ≥ 3）', GR.verify()['git_versions'] >= 3)
    # G17：H6
    fresh(); bad = dict(GR.gov03_rows()[0][0]); bad['題目代號'] = 'CORR-TEST-NEG'; bad['計入試驗數'] = -700
    check('G17-01 R4b：append_rows 拒絕負的計入試驗數（檔案不變）', raises(lambda: GR.append_rows([bad], R_, C_), GR.RegistryError)
          and R_.read_bytes() == (GOV / 'trial_registry.csv').read_bytes())
    bad2 = dict(bad); bad2['計入試驗數'] = '3'
    check('G17-02 計入試驗數非整數型別（字串）→ 拒絕', raises(lambda: GR.append_rows([bad2], R_, C_), GR.RegistryError))
    fresh()
    import io as _io
    buf = _io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(['999', 'CORR-FAKE', '2026-12-07', '—', '—', '—', '', '-700', '0', '1', '1', '', '', '', '0', '', '', ''])
    with open(R_, 'ab') as fh:
        fh.write(buf.getvalue().encode('utf8'))
    check('G17-03 R4：手寫不一致列（序 999、計入 −700、累計N 1）→ write_chain 拒絕補鏈、verify 拒絕',
          raises(lambda: GR.write_chain(R_, C_), GR.RegistryError) and raises(lambda: GR.verify(R_, C_, allow_unfrozen_tail=True), GR.RegistryError))
    fresh(); mod_row(337, b',6334,6334,', b',6335,6335,')
    check('G17-04 累計N 與前列＋增量不符（第 337 行）→ 拒絕', raises(lambda: GR.check_rows(GR.raw_lines(R_)), GR.RegistryError))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ================================================================ G19：D-026 與 BENCH v1.5 judge 的整合（真 judge、合成策略；不看任何候選報酬）
import pandas as pd  # noqa: E402
_bspec = importlib.util.spec_from_file_location('benchlib', GOV.parent / 'benchmark' / 'benchlib.py')
BL = importlib.util.module_from_spec(_bspec); sys.modules['benchlib'] = BL; _bspec.loader.exec_module(BL)
_D = BL.Data(BL.START); _cal = _D.IDX
_r50 = pd.Series(np.r_[np.nan, _D.C[1:] / _D.C[:-1] - 1], index=_cal).loc['2010-01-04':'2026-11-20']
_rf = pd.Series(_D.rf, index=_cal)
S19 = (0.8 * _r50 + 0.2 * _rf.loc[_r50.index] + 0.0002 + np.random.default_rng(7).normal(0, 0.004, len(_r50))).astype(float)
W19 = ('2009-12-31', '2017-12-29', '2018-01-02', '2019-12-31')
def JB(s, w=W19, **k):
    return BL.judge(s, *w, strategy_start=s.index[0], strategy_sha256=BL.series_sha256(s), with_sensitivity=False, **k)
j0 = JB(S19)
v0 = j0['variants']['realized']
_base = _cal[int(np.searchsorted(_cal.values, np.datetime64(S19.index[0]))) - 1]
_Db = BL.Data(_base); RF19 = pd.Series(_Db.rf, index=_Db.IDX)
_win = lambda x: x[(x.index >= pd.Timestamp(W19[2])) & (x.index <= pd.Timestamp(W19[3]))]
BEN19 = {'realized': {'BVOL': _win(BL.b_vol(_Db, v0['sigma_star'])['ret'].iloc[1:]), 'B0050': _win(BL.b_0050(_Db)['ret'].iloc[1:]),
                      'BVOL_REF': _win(BL.b_vol(_Db, v0['sigma_ref'])['ret'].iloc[1:])}}
COMP19 = dict(strategy_ret=S19, rf=RF19, bench=BEN19)
c19 = M.candidate_from_components(j0, COMP19)
T19 = v0['detail']['BVOL']['n_days']
check('G19-01 components 重建的 d、d̃ 與 v1.5 judge 內部超額一致（年化均值差 <1e-12）；judge_core_sha256 由 mtlib 重算相同',
      all(abs(np.mean(c19['realized'][X]['D']['d']) * 252 - v0['detail'][X]['excess_ann_mean']) < 1e-12
          and abs(np.mean(c19['realized'][X]['D']['dtilde']) * 252 - v0['detail'][X]['excess_voladj_ann_mean']) < 1e-12 for X in M.BENCHES)
      and M.judge_core_sha256(j0) == j0['judge_core_sha256'] and j0['final'] is False, T=T19)
_rng19 = np.random.default_rng(19)
F19 = [dict(name='F_int', freq='D', window='oos', trial_ids=IDS_T[:5] + IDS_F[:3], in_N=[True] * 5 + [False] * 3,
            versions={X: {'d': ar_noise(_rng19, T19, 8), 'dtilde': ar_noise(_rng19, T19, 8)} for X in M.BENCHES})]
P19 = dict(V=0.25 / 252, B=10000, seed=20261207, alpha=0.05, variants=['realized'], judge_core_sha256=j0['judge_core_sha256'])
o19 = M.p_adj_pipeline(j0, {'components': COMP19}, F19, P19)
tmp19 = Path(tempfile.mkdtemp(prefix='gov05_int_'))
try:
    src = M.save_pipeline_output(o19, tmp19 / 'p_adj_pipeline.json')
    doc = json.loads((tmp19 / 'p_adj_pipeline.json').read_text(encoding='utf8'))
    check('G19-02 管線（components 綁定）→ 定版；輸出存檔含原樣 judge_core_sha256、三鍵 float；檔案 sha256 與回傳相同',
          o19['status'] == '定版' and doc['judge_core_sha256'] == j0['judge_core_sha256'] and doc['status'] == '定版'
          and all(isinstance(doc['p_adj_final'][X], float) for X in M.BENCHES)
          and src['sha256'] == hashlib.sha256((tmp19 / 'p_adj_pipeline.json').read_bytes()).hexdigest()
          and o19['inputs_sha256']['candidate_mode'].startswith('components'), reasons=len(o19['reasons']))
    j1 = JB(S19, p_adj=dict(o19['p_adj_final']), p_adj_source=src)
    check('G19-03 整合：管線定版 → v1.5 judge 定版（final＝True、p_adj_source verified）',
          j1['final'] is True and j1['p_adj_source']['verified'] is True and j1['judge_core_sha256'] == j0['judge_core_sha256'])
    pbad = dict(o19['p_adj_final']); pbad['BVOL'] = float(np.nextafter(pbad['BVOL'], 0))
    j2 = JB(S19, p_adj=pbad, p_adj_source=src)
    check('G19-04 p_adj 與管線 p_adj_final 差一個 ulp → judge 暫定', j2['final'] is False and j2['beat'] is None)
    d3 = dict(doc); d3['judge_core_sha256'] = '0' * 64
    f3 = tmp19 / 'forged_core.json'; f3.write_text(json.dumps(d3, ensure_ascii=False), encoding='utf8')
    j3 = JB(S19, p_adj=dict(o19['p_adj_final']), p_adj_source={'path': str(f3), 'sha256': hashlib.sha256(f3.read_bytes()).hexdigest()})
    check('G19-05 管線 JSON 的 judge_core_sha256 被改（檔案 sha 照實宣告）→ judge 暫定', j3['final'] is False)
    j4 = JB(S19, p_adj=dict(o19['p_adj_final']), p_adj_source={'path': src['path'], 'sha256': '1' * 64})
    check('G19-06 p_adj_source 宣告的檔案 sha256 不符 → judge 暫定', j4['final'] is False)
    o5_ = M.p_adj_pipeline(j0, {'components': COMP19}, F19, dict(P19, B=2000))
    src5 = M.save_pipeline_output(o5_, tmp19 / 'provisional.json')
    j5 = JB(S19, p_adj={X: float(o5_['p_adj_provisional'][X]) for X in M.BENCHES}, p_adj_source=src5)
    check('G19-07 管線暫定（B＜10,000）的輸出 → judge 暫定', o5_['status'] == '暫定' and j5['final'] is False)
    W19b = ('2009-12-31', '2017-12-29', '2018-01-02', '2019-06-28')
    j6 = JB(S19, w=W19b, p_adj=dict(o19['p_adj_final']), p_adj_source=src)
    check('G19-08 拿綁定另一個 judge（不同評估窗）的管線輸出 → judge 暫定', j6['final'] is False
          and j6['judge_core_sha256'] != j0['judge_core_sha256'])
finally:
    shutil.rmtree(tmp19, ignore_errors=True)
RFb = RF19.copy(); RFb.iloc[100] += 1e-6
BENb = {'realized': dict(BEN19['realized'])}; BENb['realized']['B0050'] = BENb['realized']['B0050'] * 1.0001
Sb = S19.copy(); Sb.iloc[-1] += 1e-9
check('G19-09 components 任一序列（strategy_ret、rf、基準）與 judge sha256 欄不符 → 管線拒絕',
      raises(lambda: M.candidate_from_components(j0, dict(COMP19, rf=RFb)), PE)
      and raises(lambda: M.candidate_from_components(j0, dict(COMP19, bench=BENb)), PE)
      and raises(lambda: M.candidate_from_components(j0, dict(COMP19, strategy_ret=Sb)), PE))
jt = json.loads(json.dumps(j0, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
jt['variants']['realized']['p_raw']['BVOL'] = 0.0001
check('G19-10 真 judge 輸出的 p_raw 被改 → 與 judge_core_sha256 不符 → 管線拒絕', raises(lambda: M.p_adj_pipeline(jt, {'components': COMP19}, F19, P19), PE))
oa = M.p_adj_pipeline(j0, c19, F19, dict(P19, B=10000))
check('G19-11 真 judge 輸出 ＋ 直接給陣列（judge 未記錄候選 sha）→ 只能暫定', oa['status'] == '暫定'
      and any('候選序列未綁定' in r for r in oa['reasons']))

# ================================================================ G20：D-027 B1 補充成員檔（FREEZE 所列才可用；只能增加成員）
mem20, info20 = M._members()
sup20 = list(csv.DictReader((GOV / 'supplementary_members.csv').read_text(encoding='utf8').splitlines()))
check('G20-01 正本：o5 6,872 條全在（sha＝凍結值）＋補充檔（FREEZE 所列、雜湊相符）14 個 C3 預留 id',
      info20['o5']['n'] == 6872 and info20['o5']['sha256'] == M.O5_MEMBERS_SHA256 and all(i in mem20 for i in (r['member_id'] for r in _MEM))
      and info20['supplementary']['n'] == 14 == info20['supplementary']['n_reserved'] and all(r['狀態'] == '預留' for r in sup20),
      n=len(mem20))
J20, C20, F20, P20 = make_inputs(T=300, seed=31, K=7)
F20[0]['trial_ids'] = [f'C3-H-{c}' for c in ('M1', 'M2', 'M3', 'M4', 'V', 'T2', 'T1')]; F20[0]['in_N'] = [True] * 7
o20 = M.p_adj_pipeline(J20, C20, F20, P20)
check('G20-02 C3 預留 7 個 trial_id 的模擬族群 → 可進管線但只能暫定（原因註明預留）', o20['status'] == '暫定'
      and any('預留' in r for r in o20['reasons']) and o20['inputs_sha256']['members']['supplementary']['sha256'] == info20['supplementary']['sha256'])
F20b = [dict(F20[0])]; F20b[0]['in_N'] = [False] * 7
check('G20-03 預留 id 的 in_N 與補充檔不符 → 拒絕', raises(lambda: M.p_adj_pipeline(J20, C20, F20b, P20), PE))
_g = dict(SUPP=M.SUPP_FILE, FZ=M.FREEZE_FILE, O5=M.O5_MEMBERS_SHA256)
tmp20 = Path(tempfile.mkdtemp(prefix='gov05_supp_'))
try:
    def put(rows, freeze=True):
        sp = tmp20 / 'supplementary_members.csv'
        buf = io.StringIO(newline=''); w = csv.DictWriter(buf, fieldnames=M.SUPP_COLS, lineterminator='\n'); w.writeheader(); w.writerows(rows)
        sp.write_text(buf.getvalue(), encoding='utf8')
        (tmp20 / 'FREEZE.sha256').write_text((f'{hashlib.sha256(sp.read_bytes()).hexdigest()}  supplementary_members.csv\n' if freeze else '# 空\n'), encoding='utf8')
        M.SUPP_FILE, M.FREEZE_FILE = sp, tmp20 / 'FREEZE.sha256'
        return sp
    res7 = [dict(trial_id=f'C3-SIM-{c}', 家族='F07_INDEX_TIMING', in_N='True', 題目代號='', 狀態='預留', 序列路徑='', 序列sha256='', 備註='模擬')
            for c in ('M1', 'M2', 'M3', 'M4', 'V', 'T2', 'T1')]
    put(res7)
    m_, i_ = M._members()
    check('G20-04 模擬補充檔（7 個預留 id，已列 FREEZE）→ 接受；成員＝o5＋7', len(m_) == 6872 + 7 and i_['supplementary']['n_reserved'] == 7)
    put(res7, freeze=False)
    check('G20-05 補充檔未列在 FREEZE → 拒絕', raises(M._members, PE) and raises(lambda: M.p_adj_pipeline(J20, C20, F20, P20), PE))
    sp = put(res7); sp.write_text(sp.read_text(encoding='utf8') + 'C3-SIM-X,F07_INDEX_TIMING,True,,預留,,,凍結後偷加\n', encoding='utf8')
    check('G20-06 凍結後改動補充檔（雜湊不符）→ 拒絕', raises(M._members, PE))
    put(res7 + [dict(res7[0], trial_id=IDS_T[0], in_N='False')])
    check('G20-07 補充檔覆寫 o5 成員（同 id 改 in_N）→ 拒絕（只能增加成員）', raises(M._members, PE))
    put(res7 + [dict(res7[0])])
    check('G20-08 補充檔內重複 id → 拒絕', raises(M._members, PE))
    ser = tmp20 / 'series.bin'; ser.write_bytes(b'synthetic-series')
    good = dict(trial_id='SUP-ON-LEDGER-1', 家族='F05_REGIME_OVERLAY', in_N='True', 題目代號='LONG-S134', 狀態='在帳', 序列路徑=str(ser),
                序列sha256=hashlib.sha256(ser.read_bytes()).hexdigest(), 備註='模擬在帳成員')
    put([good])
    J21, C21, F21, P21 = make_inputs(T=300, seed=32)
    F21[0]['trial_ids'] = F21[0]['trial_ids'][:-1] + ['SUP-ON-LEDGER-1']; F21[0]['in_N'] = F21[0]['in_N'][:-1] + [True]
    o21 = M.p_adj_pipeline(J21, C21, F21, P21)
    check('G20-09 「在帳」補充成員（題目代號在帳、序列 sha 相符、已凍結）→ 可定版', o21['status'] == '定版', reasons=len(o21['reasons']))
    put([dict(good, 序列sha256='0' * 64)])
    ok_a = raises(M._members, PE)
    put([dict(good, 題目代號='NO-SUCH-ROW')])
    ok_b = raises(M._members, PE)
    put([dict(good, 狀態='其他')])
    check('G20-10 「在帳」成員序列 sha 不符／題目代號不在帳／狀態不明 → 拒絕', ok_a and ok_b and raises(M._members, PE))
    put(res7); M.O5_MEMBERS_SHA256 = '1' * 64
    check('G20-11 o5 族群檔 sha 與凍結值不符（移除或改動 o5 成員）→ 拒絕', raises(M._members, PE))
finally:
    M.SUPP_FILE, M.FREEZE_FILE, M.O5_MEMBERS_SHA256 = _g['SUPP'], _g['FZ'], _g['O5']
    shutil.rmtree(tmp20, ignore_errors=True)

# ================================================================ G18：H10 只凍結決定性輸出
det_ok = True
for f in ('test/test_results.json', 'test/test_log.txt', 'test/demo_results.json'):
    t_ = (GOV / f).read_text(encoding='utf8')
    det_ok &= not any(x in t_ for x in ('"seconds"', ' 秒', 'elapsed', 'UTC'))
check('G18-01 H10：FREEZE 內 test_mtlib／demo 輸出不含耗時或時間戳（重跑逐位元相同）', det_ok)

# ================================================================ G14：FREEZE 涵蓋
fz = (GOV / 'FREEZE.sha256').read_text(encoding='utf8')
listed = {ln.split('  ', 1)[1] for ln in fz.splitlines() if ln and not ln.startswith('#')}
need = {'build_registry.py', 'mtlib.py', 'reconciliation.csv', 'strategy_families.csv', 'MULTIPLE_TESTING_SPEC.txt', 'demo_mtlib.py',
        'test/test_mtlib.py', 'test/test_results.json', 'test/test_log.txt', 'test/demo_results.json', 'test/test_gov03.py',
        'gov03_registry.py', 'registry_chain.txt', 'GOV03_RECON.txt', 'GOV05_append.py', 'GOV05_RECON.csv', 'GOV05_RECON.txt',
        'C3_PREREG_PARAMS.txt', 'supplementary_members.csv'}
check('G14-01 FREEZE 列入 MON-58 指出的 test/、demo_mtlib.py 與 GOV-03 新檔', need <= listed, missing=sorted(need - listed))
bad = []
for ln in fz.splitlines():
    if not ln or ln.startswith('#'): continue
    h, f = ln.split('  ', 1)
    if f.startswith('test/gov03_test_'):       # 本測試自身輸出，於寫檔後另以 sha256sum -c 驗
        continue
    if not (GOV / f).exists() or hashlib.sha256((GOV / f).read_bytes()).hexdigest() != h:
        bad.append(f)
check('G14-02 FREEZE 各檔 sha256 相符（本測試輸出檔除外）', not bad, mismatched=bad)
pre = [ln for ln in fz.splitlines() if 'PREFIX' in ln and 'trial_registry.csv[行1-' in ln]
lines_now = (GOV / 'trial_registry.csv').read_bytes().split(b'\r\n')
ok_pre = bool(pre)
for ln in pre:
    hh = ln.split('PREFIX ')[1].split()[0]; n = int(ln.split('[行1-')[1].split(']')[0])
    ok_pre &= hashlib.sha256(b''.join(x + b'\r\n' for x in lines_now[:n])).hexdigest() == hh
check('G14-03 FREEZE 的 PREFIX 行（275 行與 GOV-03 後全檔）都相符、含 UTC', ok_pre and 'UTC' in fz and 'CHAIN' in fz, n_prefix=len(pre))

summary = dict(n_tests=len(RES), n_passed=sum(r['passed'] for r in RES), numpy=np.__version__)
(HERE / 'gov03_test_results.json').write_text(json.dumps(dict(summary=summary, results=RES), ensure_ascii=False, indent=1), encoding='utf8')
(HERE / 'gov03_test_log.txt').write_text('\n'.join(LOG + [f"總結：{summary['n_passed']}/{summary['n_tests']} 通過"]) + '\n', encoding='utf8')
print(summary)
sys.exit(0 if summary['n_passed'] == summary['n_tests'] else 1)
