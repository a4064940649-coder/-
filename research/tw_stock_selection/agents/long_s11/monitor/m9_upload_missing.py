# MON-28 m9：買進名單中缺上傳日的筆數（PREREG「上傳日缺值的公司只用原條件」的實際影響）
import pickle, glob, pandas as pd
RAW = '/home/user/-/research/tw_stock_selection/raw/tsd_extra/'
SIG = pickle.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/signals.pkl', 'rb'))
fd = pd.concat([pd.read_parquet(p, columns=['code', 'year', 'season']) for p in glob.glob(RAW + 'filing_dates/*/*.parquet')])
have = set(zip(fd.code, fd.year * 4 + fd.season - 1))
n = miss = 0; ex = []
for (ds, s, leg), S in SIG.items():
    for x in S['info']:
        for c in x['targets']:
            n += 1
            if (c, x['kq']) not in have:
                miss += 1; ex.append((ds, s, leg, x['fq'], c))
print('targets', n, 'without upload record', miss, ex[:10])
