# MON-27 m1：處置名單核對（DISP_OFFICIAL_v2 vs DATA_MAP 登錄 disposal.csv.gz），2019 完整性、逐年、誤標、PIT 抽樣。不 import 研究員程式。
import hashlib, pandas as pd, numpy as np
R='/home/user/-/research/tw_stock_selection/'
fd=R+'agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv'
ft=R+'raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz'
for f in (fd,ft): print(hashlib.sha256(open(f,'rb').read()).hexdigest(), f)
d=pd.read_csv(fd,dtype={'code':str})
for c in ('announce','start','end'): d[c]=pd.to_datetime(d[c])
t=pd.read_csv(ft,dtype={'stock_id':str})
for c in ('announce_date','start_date','end_date'): t[c]=pd.to_datetime(t[c])
print('DISP', d.shape, d.announce.min().date(), d.announce.max().date(), d.src.value_counts().to_dict())
print('TSD', t.shape, t.announce_date.min().date(), t.announce_date.max().date(), t.source.value_counts().to_dict())
print('TSD market x sec_kind', t.groupby(['market','sec_kind']).size().to_dict())
lo,hi=pd.Timestamp('2010-12-13'),pd.Timestamp('2026-10-20')
tw=t[(t.market=='twse')&(t.announce_date>=lo)&(t.announce_date<=hi)]
dd=d[(d.announce>=lo)&(d.announce<=hi)]
print('DISP 2010-12-13～2026-10-20 rows', len(dd), 'TSD twse all kinds rows', len(tw), 'TSD twse 普通股', int((tw.sec_kind=='普通股').sum()))
A={(r.code,r.start):r for r in dd.itertuples()}
for lab,tt in (('普通股',tw[tw.sec_kind=='普通股']),('全部twse',tw)):
    B={(r.stock_id,r.start_date):r for r in tt.itertuples()}
    com=set(A)&set(B)
    print(f'[{lab}] DISP {len(A)} TSD {len(B)} common {len(com)}  DISP→TSD {len(com)/len(A):.4f}  TSD→DISP {len(com)/len(B):.4f}')
    print('   announce diff', sum(A[k].announce!=B[k].announce_date for k in com), 'end diff', sum(A[k].end!=B[k].end_date for k in com))
    onlyA=sorted(set(A)-set(B)); onlyB=sorted(set(B)-set(A))
    print('   DISP only:', [(k[0],str(k[1].date()),str(A[k].announce.date()),str(A[k].end.date()),A[k].kind) for k in onlyA])
    cat=pd.Series([('91xx' if k[0].startswith('91') else ('0開頭' if k[0].startswith('0') else ('非4碼' if len(k[0])!=4 else '其他4碼'))) for k in onlyB]).value_counts().to_dict()
    print('   TSD only n', len(onlyB), cat)
    o4=[(k[0],str(k[1].date()),B[k].name,B[k].sec_kind) for k in onlyB if not k[0].startswith('91') and not k[0].startswith('0')]
    print('   TSD only 非 91xx/0 開頭:', o4[:20])
    print('   TSD only 0開頭:', [(k[0],B[k].name) for k in onlyB if k[0].startswith('0')])
    # DISP only: does same code exist in TSD with near start?
    for k in onlyA:
        near=tt[(tt.stock_id==k[0])&((tt.start_date-k[1]).abs()<=pd.Timedelta(days=10))][['stock_id','announce_date','start_date','end_date','sec_kind']]
        print('     near', k[0], k[1].date(), near.to_dict('records'))
# 逐年（依 start 年）
B={(r.stock_id,r.start_date):r for r in tw[tw.sec_kind=='普通股'].itertuples()}
yA=pd.Series([k[1].year for k in A]).value_counts().sort_index(); yB=pd.Series([k[1].year for k in B]).value_counts().sort_index()
yBnot=pd.Series([k[1].year for k in B if not k[0].startswith('91') and not k[0].startswith('0')]).value_counts().sort_index()
print('逐年 start 年: DISP / TSD普通股 / TSD普通股去91xx與0開頭'); print(pd.concat([yA,yB,yBnot],axis=1).fillna(0).astype(int).T.to_string())
# 依 announce 年 DISP 全檔
print('DISP 依公告年 regular nth1 / 全部:'); print(pd.concat([d[(d.kind=='regular')&(d.nth==1)].announce.dt.year.value_counts().sort_index(), d.announce.dt.year.value_counts().sort_index()],axis=1).fillna(0).astype(int).T.to_string())
# 2019 月別
for y in (2018,2019,2020):
    print(y,'月別 DISP', dd[dd.start.dt.year==y].start.dt.month.value_counts().sort_index().to_dict())
    tb=tw[(tw.sec_kind=='普通股')&(tw.start_date.dt.year==y)&~tw.stock_id.str.startswith('91')&~tw.stock_id.str.startswith('0')]
    print(y,'月別 TSD ', tb.start_date.dt.month.value_counts().sort_index().to_dict())
# TSD 上櫃 2019 對照（市場整體活動度）
tp=t[t.market=='tpex']
print('TSD tpex 依 start 年', tp.start_date.dt.year.value_counts().sort_index().to_dict())
# PIT
print('DISP 全檔 announce<start', int((d.announce<d.start).sum()), '/', len(d), ' announce==start', int((d.announce==d.start).sum()))
print('TSD twse announce<start', int((tw.announce_date<tw.start_date).sum()), '/', len(tw))
# 91xx（存託憑證）兩邊逐年
d2=dd.copy(); d2['y']=d2.start.dt.year; d2['dr']=d2.code.str.startswith('91')
t2=tw[tw.sec_kind=='普通股'].copy(); t2['y']=t2.start_date.dt.year; t2['dr']=t2.stock_id.str.startswith('91')
print('DISP 91xx 逐年', d2[d2.dr].y.value_counts().sort_index().to_dict(), '合計', int(d2.dr.sum()))
print('TSD普通股 91xx 逐年', t2[t2.dr].y.value_counts().sort_index().to_dict(), '合計', int(t2.dr.sum()))
print('TSD 其他 sec_kind 是否含 91xx', int(tw[(tw.sec_kind!='普通股')].stock_id.str.startswith('91').sum()))
# 2011 起進場股池相關：非 91xx 非 0 開頭的 DISP 記錄 vs TSD
nA={k for k in A if not k[0].startswith('91') and not k[0].startswith('0')}
nB={(r.stock_id,r.start_date) for r in tw[tw.sec_kind=='普通股'].itertuples() if not r.stock_id.startswith('91') and not r.stock_id.startswith('0')}
print('非91xx/0 開頭：DISP', len(nA), 'TSD', len(nB), '交集', len(nA&nB), 'DISP only', sorted((k[0],str(k[1].date())) for k in nA-nB), 'TSD only', len(nB-nA))
