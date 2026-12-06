# MON-45：抽樣重跑乾跑的 6m 判定 vs run_log 印出的 rep 0,10,...,90；rep0 主檢定 t vs dry/*.json。執行：python3 -I -B mon45_dry_compare.py
import ast, json, re
O = '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/'
logs = {'null': open('/home/user/-/research/tw_stock_selection/agents/new10/dry/log_null.txt').read(),
        'effect': open('/home/user/-/research/tw_stock_selection/agents/new10/dry/log_effect.txt').read()}
for sc in ['null', 'effect']:
    mine = json.load(open(O + f'dry_repro_{sc}.json'))
    orig = {int(m.group(1)): (ast.literal_eval(m.group(2)), m.group(3).strip()) for m in re.finditer(r'^rep (\d+) (\{.*?\}) (.*)$', logs[sc], re.M)}
    same = 0
    for r, v in mine.items():
        o = orig[int(r)]
        eq = (o[0] == v['v6']) and (o[1] == v['overall'])
        same += eq
        if not eq:
            print(sc, r, '不同', o, v['v6'], v['overall'])
    print(sc, '抽樣', len(mine), '次，6m 六格判定＋綜合完全相同', same, '次')
    tally = {}
    for v in mine.values():
        for k, x in list(v['v3'].items()) + list(v['v6'].items()):
            tally.setdefault(k, {}).setdefault(x, 0); tally[k][x] += 1
    print(sc, '抽樣 10 次計數', json.dumps(tally, ensure_ascii=False))
