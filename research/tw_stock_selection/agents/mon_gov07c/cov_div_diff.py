import sys,bisect
exec(open('agents/mon_gov07c/cov_div_main.py').read().split("\ne=pq(N+'daily_early")[0])
c=['date','code','market','close','change']
for p,cut in((N+'daily_early/*/*.parquet','2014-12-31'),('raw/tsd_extra/daily/*/*.parquet','2026-10-22')):
    e=pq(p,c);e=prep(e[(e.market=='twse')&(e.date.astype(str).str[:10]<=cut)]);days=sorted(e.d.unique());D=set(days);src={}
    for d,k in E:
        if d not in D and days[0]<=d<=days[-1]:src[(days[bisect.bisect_left(days,d)],k)]=d
    z=e[(e.pi==e.i-1)&e.mis&~e.E&~e.R&(e.change==0)];print([(d,k,src.get((d,k),'官方表無此事件')) for d,k in zip(z.d,z.code)])
    q={d:sorted({x for (t,k),x in src.items() if t==d}) for d in ['2004-08-26','2024-07-26']};print(q,[x for x in days if '2004-08-20'<=x<='2004-08-30'],{x:sum(v==x for v in src.values()) for v0 in [0] for x in q['2004-08-26']})
    print('2004-08-20~31官方表四檔',sorted((d,k) for d,k in E if '2004-07-01'<=d<='2004-12-31' and k in('1308','1531','2376','2884')))
    h=e[e.pi.notna()]
    for y,g in h.groupby('y'):
        if not('2008'<=y<='2014'):continue
        m=g[g.mis&(g.pi==g.i-1)&~(g.R&~g.E)];ey={k for d,k in E if d[:4]==y};mv=g[((g.close-g.pc).abs()>1e-6)&(g.pi!=g.i-1)];nod=set(mv.code)-ey;yes=set(mv[mv.mis&~(mv.R&~mv.E)].code)-ey;w=set(mv[~(mv.R&~mv.E)].code)-ey
        L=g[(g.change==0)&((g.close/g.pc-1).abs()>.105)];print(y,'下界加家數 扣減資',len(yes),'不扣',len(nod),'只扣減資不限價差',len(w),f'{100*m.E.sum()/(len(m)+len(nod)):.1f}% | 中間無成交≥4日',int((L.i-L.pi>=5).sum()),'≥5日',int((L.i-L.pi>=6).sum()),'恰4日 上/下',int(((L.i-L.pi==5)&(L.close>L.pc)).sum()),int(((L.i-L.pi==5)&(L.close<L.pc)).sum()),'≥5日上',int(((L.i-L.pi>=6)&(L.close>L.pc)).sum()))
