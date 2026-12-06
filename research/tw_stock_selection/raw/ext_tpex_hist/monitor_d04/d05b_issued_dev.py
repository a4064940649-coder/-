# MON-D04：外資持股表發行股數 vs 日K發行股數 偏離 >50% 的代號日
import pandas as pd, glob, numpy as np, json
from pathlib import Path
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist'); RAW = H.parent
Q = pd.read_parquet(H/'tables/tpex_qfii_daily_early.parquet'); Q['date'] = Q.date.astype('datetime64[ns]')
P = pd.concat([pd.read_parquet(f, columns=['date','code','shares']) for f in glob.glob(str(H/'tables/daily/201[234]/*.parquet'))] +
              [pd.read_parquet(f, columns=['date','code','market','shares']).query("market=='tpex'").drop(columns='market') for y in (2015,2016,2017) for f in glob.glob(str(RAW/f'tsd_extra/daily/{y}/*.parquet'))])
P['date'] = pd.to_datetime(P.date).astype('datetime64[ns]')
x = Q.merge(P, on=['date','code']); x = x[x.shares > 0]
r = x.issued_shares/x.shares
dev = x[(r > 1.5) | (r < 1/1.5)]
o = {'matched_rows': len(x), 'dev_gt_50pct_rows': len(dev), 'dev_codes': dev.groupby('code').size().sort_values(ascending=False).head(15).to_dict(),
     'dev_pct_point_impact_median': float((dev.foreign_pct - 100*dev.foreign_shares/dev.shares).abs().median())}
print(json.dumps(o, ensure_ascii=False, indent=1)); json.dump(o, open(Path(__file__).with_name('out_d05b.json'),'w'), ensure_ascii=False, indent=1)
