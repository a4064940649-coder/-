import sys, json, hashlib, pandas as pd
RS = sys.argv[1]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
LP = RS + '/agents/s_surv_bias/series/LISTS_UDEL_A.json'; TP = RS + '/agents/indep_verify/s_surv/SB_table_A.csv.gz'
d = json.load(open(LP)); T = pd.read_csv(TP, dtype=str, keep_default_na=False)
M = d['main']
res = {'LISTS_UDEL_A_sha256': sha(LP), 'SB_table_A_sha256': sha(TP), 'checks': {}}
for v, col in (('Sb1', 'sb1_delay'), ('Sb2', 'sb2_delay')):
    V = d['variants'][v]
    DEL = {}
    for m, c in zip(T[T[col] == '1'].month, T[T[col] == '1'].code): DEL.setdefault(m, set()).add(c)
    c1 = []; c2 = []; c3 = []; removed_total = 0; removed_months = set()
    months = sorted(set(M['computable']) | set(V['computable']))
    for m in months:
        mf = set(M['computable'].get(m, {}).get('fill_codes', [])); vf = set(V['computable'].get(m, {}).get('fill_codes', []))
        dm = DEL.get(m, set())
        exp = mf - dm
        if vf != exp: c1.append({'month': m, 'only_variant': sorted(vf - exp), 'missing_in_variant': sorted(exp - vf)})
        rem = len(mf & dm); removed_total += rem
        if rem: removed_months.add(m)
        mn = M['computable'].get(m, {}).get('n'); vn = V['computable'].get(m, {}).get('n')
        if mn is not None and vn != mn - rem: c2.append({'month': m, 'main_n': mn, 'variant_n': vn, 'removed': rem})
        bad = sorted(set(V['lists'].get(m, [])) & dm)
        if bad: c3.append({'month': m, 'codes': bad})
    chg = sorted(m for m in set(M['lists']) | set(V['lists']) if M['lists'].get(m, []) != V['lists'].get(m, []))
    c4 = sorted(set(chg) - removed_months)
    note = V.get('note', '')
    try:
        nd = eval(note) if isinstance(note, str) else note
    except Exception:
        nd = {}
    mc = nd.get('masked_cells'); keys = nd.get('keys')
    exp_keys = 441 if v == 'Sb1' else 170
    res['checks'][v] = {
        '1_fill_codes_equal_main_minus_delayed': {'pass': not c1, 'n_months_mismatch': len(c1), 'mismatches': c1[:20]},
        '2_n_equal_main_minus_removed': {'pass': not c2, 'n_months_mismatch': len(c2), 'mismatches': c2[:20]},
        '3_delayed_not_in_list': {'pass': not c3, 'violations': c3[:20]},
        '4_list_changed_only_in_removed_months': {'pass': not c4, 'list_changed_months': chg, 'changed_without_removal': c4},
        '5_note_keys_and_masked_cells': {'pass': keys == exp_keys and mc is not None and mc >= removed_total, 'note_keys': keys, 'expected_keys': exp_keys,
                                         'masked_cells': mc, 'removed_total_from_check1': removed_total, 'difference': (mc - removed_total) if mc is not None else None,
                                         'my_delayed_keys': int((T[col] == '1').sum())},
        'months_with_removal': len(removed_months)}
    res['checks'][v]['all_pass'] = all(res['checks'][v][k]['pass'] for k in res['checks'][v] if k[0].isdigit())
# C2 獨立計數：主版名單中被選入的（月, 代號）
sel = [(m, c) for m, l in M['lists'].items() for c in l]
res['C2'] = {'n_selections_all': len(sel)}
for v, col in (('Sb1', 'sb1_delay'), ('Sb2', 'sb2_delay')):
    K = set(zip(T[T[col] == '1'].month, T[T[col] == '1'].code))
    byc = {}
    for m, c in K: byc.setdefault(c, set()).add(m)
    cur = [(m, c) for m, c in sel if (m, c) in K]
    win = []
    for m, c in sel:
        lo = (pd.Period(m, 'M') - 36).strftime('%Y-%m')
        if any(lo <= x <= m for x in byc.get(c, ())): win.append((m, c))
    res['C2'][v] = {'selected_is_delayed_key': len(cur), 'selected_with_delayed_key_in_37m_window': len(win), 'examples': win[:10]}
fill = set(zip(T.month, T.code))
byf = {}
for m, c in fill: byf.setdefault(c, set()).add(m)
res['C2']['selected_with_any_fill_key_in_37m_window'] = sum(1 for m, c in sel if any((pd.Period(m, 'M') - 36).strftime('%Y-%m') <= x <= m for x in byf.get(c, ())))
res['C2']['selected_codes_in_V_U_DEL'] = sum(1 for m, c in sel if c in byf)
res['all_pass'] = all(res['checks'][v]['all_pass'] for v in ('Sb1', 'Sb2'))
print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
