# MON-45：重現 NEW-10 乾跑（合成）抽樣次數。注意：本檔為「重現」用，import 研究員 eval_post／u23lib（不寫入 agents/new10）。
# 執行：python3 -I -B mon45_dry_repro.py <scenario> <seed> <reps 逗號分隔>
import json, sys, time
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/new10')
import u23lib as U
import eval_post as E
sc, seed, reps = sys.argv[1], int(sys.argv[2]), [int(x) for x in sys.argv[3].split(',')]
for f in ['load_taiex', 'load_tsd', 'load_asoul', 'load_events', 'load_industry_pit', 'calendar']:
    setattr(U, f, E._forbid_real)
# 確認：任何真實讀檔函式呼叫即報錯
for f in ['load_taiex', 'load_tsd', 'load_events', 'load_industry_pit', 'calendar']:
    try:
        getattr(U, f)(U.BASE_END) if f != 'load_industry_pit' else U.load_industry_pit()
        print('未攔截', f)
    except RuntimeError as e:
        print('攔截 OK', f, e)
ref = json.load(open(f'/home/user/-/research/tw_stock_selection/agents/new10/dry/synthetic_{sc}.json'))
out = {}
for r in reps:
    t0 = time.time()
    taiex, px, ind, cal = E.synth_world(seed * 100000 + r, sc)
    frame = E.build_all(taiex, px, None, ind, cal)
    res = {w: E.evaluate(frame, w, E.FROZEN['cells'], cal, do_placebo=(r == 0), boot_reps=999, seed=r) for w in ['3m', '6m']}
    v6 = {k: c['verdict'] for k, c in res['6m']['cells'].items()}
    v3 = {k: c['verdict'] for k, c in res['3m']['cells'].items()}
    out[r] = dict(v6=v6, v3=v3, overall=res['6m']['overall_6m'])
    print('rep', r, v6, res['6m']['overall_6m'], '3m', v3, f'{time.time()-t0:.0f}s', flush=True)
    if r == 0:
        fr = ref['first_rep_detail']
        mx = 0
        for w in ['3m', '6m']:
            for k, c in res[w]['cells'].items():
                d = abs(c['main']['t'] - fr[w]['cells'][k]['main']['t']) if c['main']['t'] == c['main']['t'] else 0
                mx = max(mx, d)
                print('  rep0', k, 't 重算', round(c['main']['t'], 6), 'json', round(fr[w]['cells'][k]['main']['t'], 6),
                      'R4 p', c['R4_boot']['p_wrong_sign'], fr[w]['cells'][k]['R4_boot']['p_wrong_sign'], c['verdict'], fr[w]['cells'][k]['verdict'])
        print('  rep0 主檢定 t 最大差', mx)
json.dump(out, open(f'/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/dry_repro_{sc}.json', 'w'), ensure_ascii=False, indent=1)
