import sys, re, json, csv, hashlib
p = sys.argv[1]
rows = list(csv.reader(open(p, encoding='utf-8')))
h = rows[0]; R = rows[1:]
ix = {k: h.index(k) for k in h}
res = {'sha256': hashlib.sha256(open(p, 'rb').read()).hexdigest(), 'n_rows': len(R), 'header': h}
def num(x):
    x = x.replace(',', '').strip()
    try: return float(x)
    except ValueError: return None
tot = 0; badN = []; nonnum = []
prevN = None
for r in R:
    c = num(r[ix['計入試驗數']]); n = num(r[ix['累計N']]); rec = num(r[ix['帳上累計記錄值']])
    if c is None: nonnum.append((r[0], r[ix['計入試驗數']]))
    else: tot += c
    if prevN is not None and c is not None and n is not None and abs(prevN + c - n) > 1e-9: badN.append((r[0], prevN, c, n))
    if n is not None: prevN = n
res['sum_counted'] = tot; res['last_cumN'] = prevN; res['cumN_chain_breaks'] = badN[:20]; res['n_cumN_breaks'] = len(badN); res['nonnumeric_counted'] = nonnum[:20]
# N_upper 鏈
pat = re.compile(r'N_upper：\s*([0-9,，]+)\s*→\s*([0-9,，]+)')
chain = []
for r in R:
    m = pat.search(r[-1])
    if m:
        a = int(m.group(1).replace(',', '').replace('，', '')); b = int(m.group(2).replace(',', '').replace('，', ''))
        chain.append((r[0], a, b, len(pat.findall(r[-1]))))
brk = [(chain[i - 1], chain[i]) for i in range(1, len(chain)) if chain[i][1] != chain[i - 1][2]]
dec = [c for c in chain if c[2] < c[1]]
res['nupper_rows'] = len(chain); res['nupper_first'] = chain[0] if chain else None; res['nupper_last'] = chain[-1] if chain else None
res['nupper_breaks'] = brk[:20]; res['nupper_decreases'] = dec[:20]; res['nupper_multi_arrow_rows'] = [c for c in chain if c[3] > 1][:20]
sel = [r for r in R if r[0].isdigit() and 414 <= int(r[0]) <= 426]
res['rows_414_426'] = [{'seq': r[0], 'code': r[1], 'counted': r[ix['計入試驗數']], 'run_cells': r[ix['實跑格數']], 'cumN': r[ix['累計N']], 'rec': r[ix['帳上累計記錄值']], 'nupper_in_note': bool(pat.search(r[-1]))} for r in sel]
res['rows_414_426_all_zero'] = all(num(r[ix['計入試驗數']]) == 0 and num(r[ix['實跑格數']]) in (0, None) for r in sel) and len(sel) == 13
seqs = [int(r[0]) for r in R if r[0].isdigit()]
res['seq_contiguous'] = seqs == list(range(seqs[0], seqs[0] + len(seqs)))
res['seq_first_last'] = (seqs[0], seqs[-1])
print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
