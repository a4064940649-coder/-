#!/usr/bin/env python3
"""MON-30 m5：PLEDGE（irb130）、PDSELL（insider_predeclare）原始檔獨立抽查。python3 -I -B m5_data.py > m5_out.txt
第二來源：證交所 OpenAPI t187ap11_L 原樣存檔（/home/user/trend-radar/trade-force-radar/app/data/insider-holdings/，資料月 2026-08～10；不在 DATA_MAP）。
  它逐人列出「目前持股、設質股數」，可加總成公司層級的董監持股與設質股數，對 irb130 的 ds_shares、ds_pledged_cum、ds_pledged_pct；
  也可用 holder_key＝sha1("<stock_id>|<姓名>") 前 12 碼，把事前申報的申報人對回 t187ap11_L 的同一人，核對身分與申報當時持股。
"""
import glob, json, hashlib, random
from pathlib import Path
import numpy as np, pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents')
META = AG.parent / 'raw/ext_ownership/upstream_tsd/data/meta'
OA = Path('/home/user/trend-radar/trade-force-radar/app/data/insider-holdings')

i130 = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(META / 'insider_holding/irb130_*.csv.gz')))])
i130 = i130[i130.market == 'sii'].copy()
print('irb130 sii rows', len(i130))


def num(s):
    s = str(s).replace(',', '').strip()
    try:
        return float(s)
    except ValueError:
        return np.nan


# ---------------------------------------------------------------- (1) t187ap11_L 對 irb130
print('\n=== (1) irb130 對證交所 OpenAPI t187ap11_L（董事、監察人本人列加總；同公司同名同持股去重）===')
OAR = {}
for f in sorted(OA.glob('t187ap11-L-*.json')):
    d = json.load(open(f))
    df = pd.DataFrame(d['rows'], columns=d['columns'])
    OAR[(d['dataMonth'], d['issuedOn'])] = df
use = {}
for (m, iss), df in OAR.items():
    use[m] = (iss, df)          # 同資料月取最後出表的那份
summary = []
SAMPLES = []
for m, (iss, df) in sorted(use.items()):
    df = df.copy()
    df['own'] = df['目前持股'].map(num); df['pl'] = df['設質股數'].map(num)
    t = df['職稱']
    d1 = df[(t.str.contains('董事') | t.str.contains('監察人')) & t.str.contains('本人') & ~t.str.contains('代表人')]
    d1 = d1.drop_duplicates(['公司代號', '姓名', 'own', 'pl'])
    g = d1.groupby('公司代號')[['own', 'pl']].sum()
    ir = i130[i130.data_ym == m].set_index('stock_id')
    common = g.index.intersection(ir.index)
    a = g.loc[common]; b = ir.loc[common]
    pct_oa = np.where(a['own'] > 0, a['pl'] / a['own'] * 100, 0)
    same_sh = (a['own'] == b['ds_shares']).mean(); same_pl = (a['pl'] == b['ds_pledged_cum']).mean()
    dp = np.abs(pct_oa - b['ds_pledged_pct'].values)
    print(f'  資料月 {m}（OpenAPI 出表 {iss}；irb130 published {ir.published.iloc[0]}）共同公司 {len(common)}：'
          f'董監持股相同 {same_sh:.3f}、累計設質相同 {same_pl:.3f}、設質比差 ≤0.01 {np.mean(dp <= 0.011):.3f}、差 ≤1pp {np.mean(dp <= 1):.3f}')
    summary.append((m, len(common), same_sh, same_pl))
    if m == '2026-10':
        rng = random.Random(20261206)
        nz = [c for c in common if b.loc[c, 'ds_pledged_cum'] > 0]
        z = [c for c in common if b.loc[c, 'ds_pledged_cum'] == 0]
        pick = sorted(rng.sample(nz, 10)) + sorted(rng.sample(z, 3)) + [c for c in ('2330', '2317', '1101') if c in common]
        for c in pick:
            SAMPLES.append(c)
            po = a.loc[c, 'pl'] / a.loc[c, 'own'] * 100 if a.loc[c, 'own'] > 0 else 0
            ok = (a.loc[c, 'pl'] == b.loc[c, 'ds_pledged_cum']) and abs(po - b.loc[c, 'ds_pledged_pct']) <= 0.011
            print(f'    {c} 2026-10：OpenAPI 持股 {a.loc[c, "own"]:,.0f} 設質 {a.loc[c, "pl"]:,.0f}（{po:.2f}%）｜irb130 持股 {b.loc[c, "ds_shares"]:,.0f} '
                  f'累計設質 {b.loc[c, "ds_pledged_cum"]:,.0f}（ds_pledged_pct {b.loc[c, "ds_pledged_pct"]:.2f}）→ {"相符" if ok else "不符"}')

# ---------------------------------------------------------------- (2) irb130 內部一致
print('\n=== (2) irb130 內部一致（上市，全期）===')
x = i130.sort_values(['stock_id', 'data_ym']).copy()
x['ym'] = pd.PeriodIndex(x['data_ym'], freq='M')
x['prev_cum'] = x.groupby('stock_id')['ds_pledged_cum'].shift(); x['prev_ym'] = x.groupby('stock_id')['ym'].shift()
adj = x[(x['ym'] - x['prev_ym']).map(lambda d: getattr(d, 'n', None)) == 1]
roll = (adj['prev_cum'] + adj['ds_pledge_set'] - adj['ds_pledge_release'] == adj['ds_pledged_cum'])
print(f'  上月累計＋本月設定−本月解除＝本月累計：{roll.mean():.4f}（{int(roll.sum())}／{len(roll)}；不等多半是董監改選、持股人變動）')
rp = np.where(x['ds_shares'] > 0, x['ds_pledged_cum'] / x['ds_shares'] * 100, 0)
dd = np.abs(rp - x['ds_pledged_pct'])
print(f'  ds_pledged_pct 與 累計設質÷持股 差 ≤0.011：{np.mean(dd <= 0.011):.4f}；差 >1pp 的列 {int((dd > 1).sum())}（多為 ds_shares＝0 或 >100% 截斷 99.99）')
print('  ds_pledged_pct 最大', x['ds_pledged_pct'].max(), '；>100 的列', int((x['ds_pledged_pct'] > 100).sum()))

# ---------------------------------------------------------------- (3) 事前申報
print('\n=== (3) 事前申報（上市、市場交易類）抽查 ===')
pdx = pd.concat([pd.read_csv(f, dtype={'stock_id': str, 'holder_key': str}) for f in sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))])
MK = {'general', 'block', 'afterhours', 'auction'}
pdx = pdx[(pdx.market == 'sii') & pdx['method'].fillna('').map(lambda s: all(q in MK for q in s.split('+')))].copy()
pdx['declare_date'] = pd.to_datetime(pdx['declare_date'])
print('  列數', len(pdx), pdx.declare_date.min().date(), '～', pdx.declare_date.max().date(), '；(申報日,代號,申報人,股數) 完全重複', int(pdx.duplicated(['declare_date', 'stock_id', 'holder_key', 'shares', 'method']).sum()))
c1 = (pdx['shares'] == pdx['plan_own'].fillna(0) + pdx['plan_trust'].fillna(0))
c2 = (pdx['hold_own'] - pdx['plan_own'] == pdx['after_own'])
c3 = pd.to_datetime(pdx['valid_start']) >= pdx['declare_date']
print(f'  內部一致：股數＝預定轉讓自有＋信託 {c1.mean():.4f}；目前自有−預定自有＝轉讓後自有 {c2.mean():.4f}；有效期間起日 ≥ 申報日 {c3.mean():.4f}')
# 對 t187ap11_L：holder_key 對回同一人（2026-09-01 以後的申報；用申報前最近一個已出表的資料月）
print('  對 t187ap11_L 同一人（holder_key＝sha1(代號|姓名) 前 12 碼）：')
keyidx = {}
for m, (iss, df) in sorted(use.items()):
    for r in df.itertuples(index=False):
        hk = hashlib.sha1(f'{r[2]}|{r[5]}'.encode('utf-8')).hexdigest()[:12]
        keyidx.setdefault((m, hk), []).append((r[4], num(r[7])))
rec = pdx[pdx.declare_date >= '2026-09-19']
matched = 0; tot = 0; rows = []
for r in rec.itertuples(index=False):
    d = r.declare_date
    m = '2026-10' if d >= pd.Timestamp('2026-11-20') else ('2026-09' if d >= pd.Timestamp('2026-10-20') else '2026-08')
    hit = keyidx.get((m, r.holder_key))
    tot += 1
    if hit:
        matched += 1
        rows.append((str(d.date()), r.stock_id, r.role, m, hit[0][0], int(r.hold_own) if pd.notna(r.hold_own) else None, hit[0][1], int(r.shares)))
print(f'    2026-09-19 起上市市場交易類申報 {tot} 筆，申報人在 t187ap11_L（申報前最近資料月）找得到同一人 {matched} 筆')
rng = random.Random(20261206)
for row in sorted(rng.sample(rows, min(12, len(rows)))):
    d, sid, role, m, oarole, hold, oahold, sh = row
    rel = (hold / oahold - 1) * 100 if oahold else float('nan')
    print(f'    {d} {sid} 申報身分「{role}」股數 {sh:,}｜申報目前自有持股 {hold:,}；t187ap11_L {m}「{oarole}」目前持股 {oahold:,.0f}（差 {rel:+.2f}%）')
same_hold = [abs(h / o - 1) < 0.005 for (_, _, _, _, _, h, o, _) in rows if h is not None and o]
print(f'    申報持股與 OpenAPI 月底持股差 <0.5%：{sum(same_hold)}／{len(same_hold)}（月底到申報日之間可能已有轉讓，不必全等）')

# 對 insider_transfer（事後月報）：≥100 萬股申報 → 申報月起 3 個月內同公司有轉讓事件（另抽 12 筆，種子不同於研究員）
tr = pd.read_csv(META / 'insider_monthly/insider_transfer.csv.gz', dtype={'stock_id': str})
tr = tr[tr.market == 'sii']; tr['ym'] = pd.PeriodIndex(tr['data_ym'], freq='M')
trs = set(zip(tr.stock_id, tr.ym))
big = pdx[(pdx.shares >= 1e6) & (pdx.declare_date <= '2026-07-31') & (pdx.declare_date >= '2008-01-01')].copy()
big['ym'] = big.declare_date.dt.to_period('M')
big['hit'] = [any((s, m + i) in trs for i in range(3)) for s, m in zip(big.stock_id, big.ym)]
print(f'  ≥100 萬股申報（2008-01～2026-07）{len(big)} 筆，申報月起 3 個月內同公司有事後轉讓事件 {big.hit.mean():.3f}')
smp = big.sample(12, random_state=30)
for r in smp.sort_values('declare_date').itertuples(index=False):
    print(f'    {r.declare_date.date()} {r.stock_id} {r.method} {int(r.shares):,} 股 → 事後月報 {"有" if r.hit else "無"}')
print(f'    抽 12 筆中有 {int(smp.hit.sum())} 筆')

# ---------------------------------------------------------------- (4) 完全重複的申報列（同日、同代號、同申報人、同股數、同方式）
print('\n=== (4) 事前申報完全重複列明細 ===')
dk = ['declare_date', 'stock_id', 'holder_key', 'shares', 'method']
dup = pdx[pdx.duplicated(dk, keep=False)].sort_values(dk)
print('  涉及列數', len(dup), '；組數', dup.groupby(dk).ngroups, '；逐欄全同的列', int(pdx.duplicated(keep=False).sum()))
print('  change_note 非空', int(dup.change_note.notna().sum()), '；年份分布', dup.declare_date.dt.year.value_counts().sort_index().to_dict())
print(dup[['declare_date', 'stock_id', 'role', 'method', 'shares', 'valid_period_raw', 'change_note']].head(12).to_string())

# ---------------------------------------------------------------- (5) 第二來源：證交所 OpenAPI t187ap12_L（事前申報－轉讓日報；DATA_MAP 第 129 行 raw/ext_daily_snapshot）
print('\n=== (5) 事前申報對 t187ap12_L 2026-12-04（官方 OpenAPI 日報；只存了這一天）===')
oa = pd.read_csv(AG.parent / 'raw/ext_daily_snapshot/twse_t187ap12_L/2026-12-04.csv.gz', dtype=str)
mine = pdx[pdx.declare_date == '2026-12-04']
print('  t187ap12_L 列數', len(oa), '；本機申報檔 2026-12-04 上市市場交易類列數', len(mine))
for r in oa.itertuples(index=False):
    sid = r[1].strip(); sh = int(r[6]); dm = int(r[7]); ho = int(r[9]); po = int(r[11]); ao = int(r[13])
    hk = hashlib.sha1(f'{sid}|{r[4]}'.encode('utf-8')).hexdigest()[:12]
    m = mine[(mine.stock_id == sid) & (mine.shares == sh)]
    ok = (len(m) == 1 and int(m.daily_max.iloc[0]) == dm and int(m.hold_own.iloc[0]) == ho and int(m.plan_own.iloc[0]) == po
          and int(m.after_own.iloc[0]) == ao and m.role.iloc[0] == r[3].strip() and m.holder_key.iloc[0] == hk)
    print(f'    {sid} {r[3].strip()} {r[5].strip()} 股數 {sh:,} 每日上限 {dm:,} 目前自有 {ho:,} 轉讓後 {ao:,} 期間 {r[15]} holder_key {hk} → 本機 {"相符" if ok else "不符"}'
          + (f'（本機方式 {m.method.iloc[0]}、期間 {m.valid_period_raw.iloc[0]}、holder_key {m.holder_key.iloc[0]}）' if len(m) else ''))
