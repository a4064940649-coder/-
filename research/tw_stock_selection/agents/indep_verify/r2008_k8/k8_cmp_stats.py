import json, sys, math
sys.path.insert(0, sys.argv[3])
import importlib.util
spec = importlib.util.spec_from_file_location('k8', sys.argv[3] + '/k8_stats.py'); k8 = importlib.util.module_from_spec(spec); spec.loader.exec_module(k8)
R = json.load(open(sys.argv[1])); M = json.load(open(sys.argv[2]))
code = {'-'.join(v): k for k, v in k8.CELLS.items()}
rel = lambda a, b: abs(a - b) / max(abs(a), abs(b), 1e-300)
out = {'bool_mismatch': [], 'int_mismatch': [], 'float_max_rel': {}, 'float_over': {}}
def f(name, a, b, cell):
    r = rel(a, b); out['float_max_rel'][name] = max(out['float_max_rel'].get(name, 0), r)
    if r > 1e-12: out['float_over'].setdefault(name, []).append((cell, a, b, r))
for dn, t in R['table'].items():
    g = code[dn]; m = M['cells'][g]; rc = R['report_cells'][dn]
    for q in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5'):
        if bool(t[q]) != bool(m[q]): out['bool_mismatch'].append((g, q, t[q], m[q]))
    if bool(t['ok']) != bool(m['qualified']): out['bool_mismatch'].append((g, 'ok', t['ok'], m['qualified']))
    if int(t['n_pos']) != int(m['n_pos_judge']): out['int_mismatch'].append((g, 'n_pos', t['n_pos'], m['n_pos_judge']))
    if sorted(code[x] for x in t['neighbors']) != sorted(m['neighbors']): out['int_mismatch'].append((g, 'neighbors'))
    if int(rc['sigma_days']) != int(m['sigma_days']): out['int_mismatch'].append((g, 'sigma_days', rc['sigma_days'], m['sigma_days']))
    f('s', t['s'], m['s'], g); f('s_tilde', t['s_tilde'], m['s_tilde'], g)
    f('q4_seg1', rc['s_seg1_median'], m['q4_seg1'], g); f('q4_seg2', rc['s_seg2_median'], m['q4_seg2'], g)
    f('sigma_star', rc['sigma_star'], m['sigma_star'], g); f('mdd_main', rc['mdd_main'], m['mdd_main'], g); f('mdd_bvol', rc['mdd_bvol'], m['mdd_bvol_main'], g)
    f('s_nw_se_main', rc['s_nw_se_main'], m['se_s_main_nw'], g)
    sv = rc['sharpe_vs_bvol_main']
    f('sharpe_diff', sv['diff'], m['sharpe_diff'], g); f('se_lw_hac', sv['se_lw_hac'], m['se_diff_lw_hac'], g)
    f('jk_memmel_z', sv['jk_memmel_z'], m['sharpe_diff'] / m['se_diff_jk_memmel'], g)
    out.setdefault('boot_ratio', []).append(sv['se_boot'] / m['se_diff_boot'])
    if bool(sv['not_significant']) != bool(m['not_significant']): out['bool_mismatch'].append((g, 'not_significant', sv['not_significant'], m['not_significant']))
    for pk, pv in R['report_paths'][dn].items():
        cap, sh = pk.split('|'); key = f"{int(cap.replace('萬',''))}_{int(sh.replace('+',''))}"
        mp = m['paths'][key]
        f('path_s', pv['s'], mp['s'], g + ' ' + key); f('path_s_seg1', pv['s_seg1'], mp['s_seg1'], g + ' ' + key); f('path_s_seg2', pv['s_seg2'], mp['s_seg2'], g + ' ' + key)
rk = [code[x] for x in R['ranking']]
out['ranking_equal'] = rk == M['qualified']; out['ranking'] = (rk, M['qualified'])
out['frozen_equal'] = (code.get(R['frozen'], R['frozen']) == M['frozen']); out['frozen'] = (R['frozen'], R.get('frozen_gid'), M['frozen'])
for k_, mk in (('second', 'frozen_vs_second'), ('current', 'frozen_vs_G01')):
    a = R['frozen_vs'][k_]; b = M[mk]
    if b is None: out.setdefault('pair', {})[k_] = ('mine None', a); continue
    out.setdefault('pair', {})[k_] = {'diff_rel': rel(a['diff'], b['diff']), 'lw_rel': rel(a['se_lw_hac'], b['se_lw_hac']), 'jk_z_rel': rel(a['jk_memmel_z'], b['diff'] / b['se_jk_memmel']),
                                     'boot_ratio': a['se_boot'] / b['se_boot'], 'not_sig_equal': bool(a['not_significant']) == bool(b['not_significant'])}
br = out.pop('boot_ratio'); out['boot_ratio_min_max'] = (min(br), max(br))
for k in out['float_over']: out['float_over'][k] = out['float_over'][k][:3] + [('n_over', len(out['float_over'][k]))]
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
