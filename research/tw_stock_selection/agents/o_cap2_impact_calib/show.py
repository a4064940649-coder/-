import json
R=json.load(open('results.json')); M=R['MAIN']; print('0050', R['e50'], R['period'])
f=lambda x:f'{x*100:6.2f}'
for tn in M:
    print('==',tn, 'breakeven_m', M[tn].get('breakeven_m'))
    for k,c in M[tn].items():
        if k.endswith('_verdict') or k=='breakeven_m': continue
        d=c['0']
        v=M[tn].get(k+'_verdict',{})
        print(f"{k:10s} c19 {f(d['c19'])} full {f(d['cfull'])} t19 {d['t19']:5.2f} tfull {d['tfull']:5.2f} mdd {f(d['mdd'])} ret {d.get('retention',1):5.2f} dt {d.get('dt19_vs_zero',0):5.2f} pair_t {d.get('pair_t_full',float('nan')):6.2f} nbuy {d['n_buy']} cap {d['blk_cap']}/{d['sell_partial_cap']} min {d['blk_min']} miss {d['n_missing']}",
              'buyimp(p50,75,90,95,mean)bp', [round(x*1e4,1) for x in d['buy_imp']] if d.get('buy_imp') else '', 'OA>10/20/100%', [round(d.get(a,0),2) for a in ('share_buy_OA_gt10','share_buy_OA_gt20','share_buy_OA_gt100')] if d.get('buy_imp') else '',
              ('| med4 %s min4 %s t_med %.2f PASS %s'%(f(v['c19_median4']),f(v['c19_min4']),v['t19_median4'],v['passed'])) if v else '')
