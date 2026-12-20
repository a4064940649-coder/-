#!/usr/bin/env python3
"""MON　C5 附帶統計：(1) 三個較早止日的輸出是否為 C2 輸出的逐位元前段（本部自己的簡單核對，不靠 fwd_prefix）；
(2) 「缺席後又出現」的次數——只讀日 K 檔的 stock_id、market 兩欄（是否有這一列），不讀任何價格；持股區間取自 C2 的交易明細（代號、進出場日）。
資料統計，不是績效；不輸出任何淨值或損益。用法：python3 -I -B c5_gap_stats.py <S 根目錄> <報告 json>"""
import sys, os, io, re, csv, json, subprocess
from pathlib import Path
S = Path(sys.argv[1]); out = {}
def lines(p): return Path(p).read_text(encoding='utf-8').split('\n')
pre = {}
for E in ('2026-09-30', '2025-12-31', '2023-06-30'):
    r = {}
    for f in ('nav.csv', 'state.csv', 'l1.csv'):
        a = [x for x in lines(S / f'C5_{E}_out' / f) if x]; b = [x for x in lines(S / 'C2_out' / f) if x]
        r[f] = dict(n=len(a) - 1, is_prefix=a == b[:len(a)], last_date=a[-1][:10])
    fa = [x for x in lines(S / f'C5_{E}_out' / 'fills.csv') if x]; fb = [x for x in lines(S / 'C2_out' / 'fills.csv') if x]
    r['fills.csv'] = dict(n=len(fa) - 1, same_as_c2_upto_E=fa == [fb[0]] + [x for x in fb[1:] if x[:10] <= E])
    pre[E] = r
out['prefix_check'] = pre
# ---- 日 K 是否有列
env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1', LC_ALL='C')
base = ['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(S / 'W1' / 'daily_repo')]
ls = subprocess.run(base + ['ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, check=True, env=env).stdout.strip().split('\n')
items = sorted((l.split('\t')[1].rsplit('/', 1)[-1][:10], l.split()[2]) for l in ls)
p = subprocess.Popen(base + ['cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
days = [d for d, _ in items]; present = {}
for t, (d, s) in enumerate(items):
    p.stdin.write((s + '\n').encode()); p.stdin.flush()
    hdr = p.stdout.readline().decode().split(); data = p.stdout.read(int(hdr[2])); p.stdout.read(1)
    rd = csv.reader(io.StringIO(data.decode('utf-8'))); h = next(rd); i, j = h.index('stock_id'), h.index('market')
    for r in rd:
        if len(r) > max(i, j) and r[j] in ('twse', 'tpex') and re.fullmatch(r'[1-9]\d{3}', r[i], re.ASCII):
            present.setdefault(r[i], []).append(t)
p.stdin.close(); p.wait()
T = len(days); di = {d: t for t, d in enumerate(days)}
# 全市場：代號在第一次與最後一次出現之間缺席的「段」數與日數
ep = 0; epd = 0; codes_gap = 0; lens = []
gaps = {}
for c, ts in present.items():
    g = [(a + 1, b - 1) for a, b in zip(ts, ts[1:]) if b - a > 1]
    if g:
        codes_gap += 1; ep += len(g); epd += sum(b - a + 1 for a, b in g); lens += [b - a + 1 for a, b in g]; gaps[c] = g
lens.sort()
out['market_wide'] = dict(n_days=T, n_codes=len(present), n_codes_with_gap=codes_gap, n_gap_episodes=ep, n_gap_days=epd,
                          gap_len_median=(lens[len(lens) // 2] if lens else None), gap_len_max=(lens[-1] if lens else None),
                          n_episodes_1day=sum(1 for x in lens if x == 1), n_episodes_le10days=sum(1 for x in lens if x <= 10))
# 持股：C2 交易明細每一筆的持有區間（進場日, 出場日] 內缺席又出現的段
rows = list(csv.DictReader(io.StringIO((S / 'C2_out' / 'trades.csv').read_text(encoding='utf-8'))))
held = []
for r in rows:
    a, b = di[r['ent_date'][:10]], di[r['exit_date'][:10]]
    for g0, g1 in gaps.get(r['code'], []):
        if g0 > a and g1 < b:
            held.append(dict(code=r['code'], ent_date=r['ent_date'][:10], exit_date=r['exit_date'][:10], gap_first=days[g0], gap_last=days[g1], gap_days=g1 - g0 + 1, why=r['why']))
dl = [r for r in rows if r['why'] == 'delist']
out['holdings'] = dict(n_trades=len(rows), n_delist_trades=len(dl),
                       delist_trades=[dict(code=r['code'], exit_date=r['exit_date'][:10], reappears_by_panel_end=any(t >= di[r['exit_date'][:10]] for t in present.get(r['code'], []))) for r in dl],
                       n_gap_episodes_while_held=len(held), gap_episodes_while_held=held)
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, sort_keys=True))
