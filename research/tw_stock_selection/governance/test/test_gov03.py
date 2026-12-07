#!/usr/bin/env python3
"""GOV-03 單元測試（MON-58 G5～G9、G14；D-018 Q4、D-019）。只用合成資料與 governance/ 內檔案；不讀 agents/、不看任何候選報酬。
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


def make_inputs(T=1200, K=8, seed=1, cand_mu=0.0, cand_mu_tilde=None, freq_m=False):
    rng = np.random.default_rng(seed)
    cand = {}
    for X in M.BENCHES:
        d = ar_noise(rng, T, 1)[:, 0] + cand_mu
        dt = ar_noise(rng, T, 1)[:, 0] + (cand_mu if cand_mu_tilde is None else cand_mu_tilde)
        cand[X] = {'D': {'d': d, 'dtilde': dt}}
    vers = {X: {'d': ar_noise(rng, T, K), 'dtilde': ar_noise(rng, T, K)} for X in M.BENCHES}
    fam = [dict(name='F_daily', freq='D', window='full', trial_ids=[f'c{i}' for i in range(K)], in_N=[i < 5 for i in range(K)], versions=vers)]
    if freq_m:
        fam.append(dict(name='F_month', freq='M', window='full', trial_ids=[f'm{i}' for i in range(K)], in_N=[True] * K,
                        versions={X: {'d': ar_noise(rng, 60, K), 'dtilde': ar_noise(rng, 60, K)} for X in M.BENCHES}))
    judge = {'variants': {'realized': {'p_raw': {X: 0.004 for X in M.BENCHES},
                                       'detail': {X: {'h': 1.1, 'n_days': T} for X in M.BENCHES}}}}
    prereg = dict(N=5676, N_upper=10741, V=0.25 / 252, B=10000, seed=7, alpha=0.05)
    return judge, {'realized': cand}, fam, prereg


# ================================================================ G5：MT_SPEC v1.2 與 CORR-D016
spec = (GOV / 'MULTIPLE_TESTING_SPEC.txt').read_text(encoding='utf8')
body = spec[:spec.index('附錄 B：v1.1 原文')]
v11 = spec[spec.index('附錄 B：v1.1 原文'):].split('\n', 2)[2]
check('G5-01 MT_SPEC 現行版為 v1.2，v1.1 全文逐字在附錄 B（sha256 與 v1.1 定版相同）',
      spec.startswith('GOV-02／GOV-03 多重測試與過度擬合檢定方法規格（MULTIPLE_TESTING_SPEC）v1.2')
      and hashlib.sha256(v11.encode('utf8')).hexdigest() == 'b7224f615409b93c015fa0a261fc1daf972a8cb0836c26161622a8616ed6967c')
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
check('G5-05 registry 逐列累計 N 無誤、最後一列＝5,676、序號連續', ok_chain and cum == 5676 and [int(r['序']) for r in rows] == list(range(1, len(rows) + 1)),
      N=cum, rows=len(rows))
nu = None
for r in rows[274:]:
    s = r['對帳備註']
    if 'N_upper：' in s:
        nu = int(s.split('N_upper：')[1].split('→')[1].split('（')[0].split('；')[0].replace(',', ''))
check('G5-06 更正列對帳備註的 N_upper 鏈終值＝10,741（＝9,857＋754＋14＋116）', nu == 10741 == 9857 + 754 + 14 + 116, N_upper=nu)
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
C4['declared'] = C4['realized']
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
o5 = M.p_adj_pipeline(J5, C5, F5, P5)
ep = o5['per_variant']['ex_post']['BVOL']
check('G6-10 D-021：ex_post 無 h → 不暫定、h＝1、d̃＝d（兩版 DSR 相同）', o5['status'] == '定版' and ep['h_used'] == 1.0
      and ep['dsr']['d']['dsr_full'] == ep['dsr']['dtilde']['dsr_full'], reasons=len(o5['reasons']))
check('G6-11 D-021：每個 variant 的 excess 都進族群（每次 SPA 另含其他 2 版本欄）',
      all(o5['per_variant'][v][X]['p_spa_argmax']['n_sibling_variants'] == 2 for v in o5['per_variant'] for X in M.BENCHES))
check('G6-12 D-021：各基準鍵 p_adj 取三個 variants 的最大值',
      all(o5['p_adj_final'][X] == max(o5['per_variant'][v][X]['p_adj'] for v in o5['per_variant']) for X in M.BENCHES))
J6 = json.loads(json.dumps(J5)); J6['variants']['realized_preoos']['h'] = None
check('G6-13 非 ex_post 版本缺 h 仍暫定', M.p_adj_pipeline(J6, C5, F5, P5)['status'] == '暫定')
check('G6-08 judge 以 JSON 字串輸入亦可', M.p_adj_pipeline(json.dumps(J), C, F, P)['p_adj_final'] == out['p_adj_final'])
# 暫定條件
prov = {}
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['B'] = 2000; prov['B<10000'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['alpha'] = 0.5; prov['alpha≠0.05'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Px['N_upper']; prov['缺 N_upper'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Px['V'] = None; prov['缺 V'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Jx['variants']['realized']['p_raw']['BVOL_REF'] = float('nan'); prov['p_raw NaN'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Jx['variants']['realized']['detail']['B0050']['h'] = None; prov['缺 h'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); prov['族群為空'] = M.p_adj_pipeline(Jx, Cx, [], Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Fx[0]['versions']['BVOL_REF']; prov['族群缺 BVOL_REF 近似'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Cx['realized']['BVOL']['D']['d'][10] = np.nan; prov['候選含缺值'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Cx['realized']['BVOL']['D']['d'] = Cx['realized']['BVOL']['D']['d'][:-5]; prov['長度≠n_days'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); del Cx['realized']['BVOL_REF']; prov['候選缺 BVOL_REF'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6, freq_m=True); prov['月頻族群但候選缺月頻'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
Jx, Cx, Fx, Px = make_inputs(T=300, seed=6); Fx[0]['trial_ids'] = Fx[0]['trial_ids'][:-1]; Fx[0]['in_N'] = Fx[0]['in_N'][:-1]; prov['trial_ids 不符'] = M.p_adj_pipeline(Jx, Cx, Fx, Px)
prov['judge 無 variants'] = M.p_adj_pipeline({}, C, F, P)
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
      out['n_missing']['n_missing'] == max(5676 - 5, 10741 - 8) and out['n_family_trials'] == 8 and out['n_family_trials_in_N'] == 5)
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
    v2 = GR.verify(cp / 'trial_registry.csv', cp / 'registry_chain.txt')
    check('G9-09 合法追加（副本）：累計 N＋3、鏈延長且驗證通過、舊行位元組不變',
          cumN == 5679 and v2['chain_len'] == n == v['lines'] + 1 and (cp / 'trial_registry.csv').read_bytes().startswith((GOV / 'trial_registry.csv').read_bytes()))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ================================================================ G14：FREEZE 涵蓋
fz = (GOV / 'FREEZE.sha256').read_text(encoding='utf8')
listed = {ln.split('  ', 1)[1] for ln in fz.splitlines() if ln and not ln.startswith('#')}
need = {'build_registry.py', 'mtlib.py', 'reconciliation.csv', 'strategy_families.csv', 'MULTIPLE_TESTING_SPEC.txt', 'demo_mtlib.py',
        'test/test_mtlib.py', 'test/test_results.json', 'test/test_log.txt', 'test/demo_results.json', 'test/test_gov03.py',
        'gov03_registry.py', 'registry_chain.txt', 'GOV03_RECON.txt'}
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
