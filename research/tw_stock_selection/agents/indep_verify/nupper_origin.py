"""N_upper 鏈起點 9,654 的重算（只讀 governance/trial_registry.csv 序 1～275；不改帳本）。"""
import csv, hashlib, sys
P = 'governance/trial_registry.csv'
print('sha256', hashlib.sha256(open(P, 'rb').read()).hexdigest())
R = list(csv.reader(open(P, encoding='utf-8'))); h = R[0]; ix = {k: i for i, k in enumerate(h)}
def num(s):
    s = s.replace(',', '').strip()
    return int(s) if s.isdigit() else None
rows = [x for x in R[1:] if x[0].isdigit() and int(x[0]) <= 275]
assert [int(x[0]) for x in rows] == list(range(1, 276))
N = sum(num(x[ix['計入試驗數']]) or 0 for x in rows)
print('正式N（序1～275 計入合計）', N, '｜序275 累計N', rows[-1][ix['累計N']])
gap = [(x[0], x[1], num(x[ix['實跑格數']]), num(x[ix['計入試驗數']]) or 0) for x in rows
       if num(x[ix['實跑格數']]) is not None and num(x[ix['實跑格數']]) > (num(x[ix['計入試驗數']]) or 0)]
for g in gap: print('實跑>計入', g, '差', g[2] - g[3])
G = sum(a - b for _, _, a, b in gap); print('帳欄可得差額合計', G)
blank = [(x[0], x[1]) for x in rows if x[1] in ('S71', 'S82', 'S83')]
print('S71/S82/S83 列（實跑欄空白）', blank, [rows[int(r) - 1][ix['實跑格數']] for r, _ in blank])
spec = dict(正式N=4922, S5S6=14, S38=16, S108=80, S126=9, S71_82_83=60, 族群外=4553)
print('MT_SPEC 2.7 組成合計', sum(spec.values()))
print('帳欄重算＝N＋差額', N + G, '；＋S71/82/83 估 60', N + G + 60, '；−S51 3（列 276 才納入）', N + G + 60 - 3)
