# MON-18：FINDINGS.txt 表格數字對 results.json（D1）
import json,re,numpy as np
H='/home/user/-/research/tw_stock_selection/agents/long_s46/'
r=json.load(open(H+'results.json')); F=open(H+'FINDINGS.txt',encoding='utf-8').read().splitlines()
bad=[]
for ln in F:
    m=re.match(r'^(g\d+_L\d+_D\d+)\s+(.*)$',ln)
    if not m: continue
    k=m.group(1); c=r['cells'][k]; o=r['orig_s46']['cells'][k]
    nums=re.findall(r'[-+]?\d+\.\d+|[-+]?\d+',m.group(2).replace('→',' ').replace('/',' '))
    nums=[float(x) for x in nums]
    exp=[c['path_median']['train'],c['path_median']['valid'],c['path_median']['A_0801_1506'],c['path_median']['B_1507_1812'],c['path_median']['full'],c['path_median_cal']['full'],
         c['maxdd_median']['train'],c['maxdd_median']['valid'],c['maxdd_median']['full']]
    exp=[x*100 for x in exp]
    vt=c['vs_current']['train'];vv=c['vs_current']['valid']
    exp+= [vt['n_pos'],vt['median_pp'],vv['n_pos'],vv['median_pp'],c['avg_npos_median'],o['orig_rank'],o['long_valid_rank'],o['long_train_rank']]
    for i,(a,b) in enumerate(zip(nums,exp)):
        tol=0.0051 if i not in (9,11,14,15,16) else 0.5
        if i in (9,11,14,15,16): tol=0.0001 if True else 0
        if abs(a-round(b,2 if i<14 else 0))>0.0051 and not (i in (9,11) and abs(a-b)<1e-9): bad.append((k,i,a,b))
print('table rows checked; mismatches:',bad[:20],len(bad))
# 平均持股是主路徑還是 20 條中位數？
print('avg_npos current: 20-path median',r['cells']['g10_L20_D10']['avg_npos_median'],'main path',r['paths']['g10_L20_D10']['100萬|+0']['avg_npos'])
# 敏感度表
for key,v in r['sensitivity'].items():
    print(key,[ (s,round(v[s]['p3_pp'],2),v[s]['rank']) for s in ('train','valid','full','A_0801_1506','B_1507_1812')])
for key in ('v2|strict|B2','v3|x2|B2','v3|strict|MASK'):
    c=r['sensitivity'][key]['cells']['g10_L20_D10']; print(key,'main', [round(c[s]['CAGR']*100,2) for s in ('train','valid','full')], c.get('equals_nohook_base'))
print('orig label counts',r['orig_s46']['orig_label_counts'])
print('2018 family shallowest',max(r['paths'],key=lambda k:r['paths'][k]['100萬|+0']['bears']['2018']))
print('best/worst main path?',r['families']['train']['main45']['best'],r['families']['train']['main45']['worst'],r['families']['valid']['main45']['worst'],r['families']['full']['main45']['worst'])
print('label counts',r['label_counts'],'verdict',r['verdict'])
