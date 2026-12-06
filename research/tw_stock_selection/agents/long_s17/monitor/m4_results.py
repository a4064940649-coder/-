# MON-19：用 results.json 原始逐條數字（paths、paths_minfrac、sensitivity、combos）自算判定與 FINDINGS 引用數字。python3 -I -B m4_results.py
import json, numpy as np, pandas as pd
H='/home/user/-/research/tw_stock_selection/agents/long_s17/'
r=json.load(open(H+'results.json'))
DEFS=['STD','W12','W36','RATE','SM3','NOMU','ROB']; CELLS=['W10_70','WN_70']
PK=r['path_keys']
lab=lambda n,m:'好' if n>=15 and m>=2 else ('差' if n<=5 and m<=-2 else '差不多')
# min_frac 標籤
print('== min_frac labels (train/valid) and NOMU sub-results')
for mf in ('0.45','0.55'):
    for cell in CELLS:
        for d in DEFS[1:]:
            o=[]
            for seg in ('train','valid','v_1901_2312','v_2401_2610'):
                df=[(r['paths_minfrac'][f'{d}|{cell}'][mf][p][seg]-r['paths_minfrac'][f'STD|{cell}'][mf][p][seg])*100 for p in PK]
                o.append((sum(x>1e-9 for x in df),round(float(np.median(df)),2)))
            l=(lab(*o[0]),lab(*o[1]))
            main=(r['vs_STD'][f'{d}|{cell}']['train']['label'],r['vs_STD'][f'{d}|{cell}']['valid']['label'])
            flag='' if l==main else '  <-- differs from main'
            if d=='NOMU' or flag: print(mf,cell,d,o,l,flag)
# 原 S17 規則套長期驗證段（NOMU）
# 20 條高於 0050（訓練）
e=r['e0050']; print('e0050 keys',list(e.keys()), e['tv'] if 'tv' in e else '')
NM=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True,usecols=['date','e0050'])['e0050']
def c245(nav,a,b):
    ix=nav.index; w=nav[(ix>=a)&(ix<=b)]; pre=nav[ix<a]; s=pd.concat([pre.iloc[-1:],w]); return (s.iloc[-1]/s.iloc[0])**(245/(len(s)-1))-1
e_tr=c245(NM,'2008-01-01','2018-12-31'); print('0050 train',e_tr)
for cell in CELLS:
    print(cell,'n paths train > 0050:',{d:sum(r['paths'][f'{d}|{cell}'][p]['train']['CAGR']>e_tr for p in PK) for d in DEFS},
          'results n_above:',{d:r['combos'][f'{d}|{cell}']['n_above_0050']['train'] for d in DEFS})
# 八項
for k,v in r['combos'].items(): print('eight',k,v['eight']['cls'],[i for i,b in v['eight']['items'].items() if not b],'top5',round(v['top5_share_median']*100,1))
# 敏感度：主路徑 P3、名次
print('== sensitivity main-path P3 (rank)')
NMa=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True)
SEGD={'train':('2008-01-01','2018-12-31'),'valid':('2019-01-01','2026-10-31'),'full':('2008-01-01','2026-10-31')}
row=[]
for cell in CELLS:
    for seg in ('train','valid','full'):
        med={d:c245(NMa[f'{d}|{cell}'],*SEGD[seg])*100 for d in DEFS}; fm=float(np.median(list(med.values()))); rk=1+sum(med[d]>med['STD'] for d in DEFS[1:])
        row.append(f"{cell[:3]} {seg} {med['STD']-fm:+.2f}({rk})")
print('main path from nav_main',' | '.join(row))
for sk,sv in r['sensitivity'].items():
    if 'cells' not in sv: continue
    row=[]
    for cell in CELLS:
        for seg in ('train','valid','full'):
            med={d:sv['cells'][f'{d}|{cell}'][seg]['CAGR']*100 for d in DEFS}
            fm=float(np.median(list(med.values()))); rk=1+sum(med[d]>med['STD'] for d in DEFS[1:])
            row.append(f"{cell[:3]} {seg} {med['STD']-fm:+.2f}({rk})")
    print(sk,' | '.join(row), ' STD==base:',[sv['cells'][f'STD|{c}'].get('equals_nohook_base') for c in CELLS])
# MASK20
m=r['mask20']
for seg in ('train','valid'):
    f=m[seg]; print('mask20',seg,'STD',round(f['STD_median']*100,2),'rank',f['STD_rank'],'P3',round(f['P3_pp'],2))
print('mask20 NOMU vs STD',{s:(m['vs_STD']['NOMU']['%s'%s]['n_pos'],round(m['vs_STD']['NOMU'][s]['median_pp'],2)) for s in ('train','valid')} if 'NOMU' in m['vs_STD'] else list(m['vs_STD'].keys()))
# 斷點 B2-MASK
print('B2-MASK ifrs pp:',{k:round(v['ifrs_1301_1512'],2) for k,v in r['ifrs_b2_minus_mask_pp'].items()})
print('no_rebalance W10:',{d:{s:len(v) for s,v in r['no_rebalance_months_W10'][d].items()} for d in DEFS})
print('ties:',r['score_ties_top21_W10'])
print('orig_s17:',json.dumps(r['orig_s17'],ensure_ascii=False)[:1200])
print('main report current DSR:',{k:round(v['dsr'],4) for k,v in r['main_report_current']['seg'].items()}, r['n_trials'])
