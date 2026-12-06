# -*- coding: utf-8 -*-
"""MON-43 雜項查核（不 import 研究員程式）：
(a) E3 有而本表無的 96 則：instrument 分類與主旨抽樣（驗證「多為特別股」）。
(b) 被排除字刪掉的私募普通股董事會主旨：抽「應募人／價格／說明／調整／變更／取得」型，看是否為真正的首次決議（漏收）。
(c) 誤收：主旨為「不辦理」型 4 則是否進入任何格的交易。
(d) Q5：2010-12 前選中格交易是否落在 DISP_OFFICIAL_v2（證交所處置年檔封存，2002-12 起，上市；DATA_MAP 未登錄）處置期間。
輸出 misc_check.txt。"""
import glob, re, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)

EVo = pd.read_csv(RS / 'agents/new09/events_pp.csv', dtype={'stock_id': str})
N = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz')))], ignore_index=True)
N['s'] = N.subject.fillna('').str.replace(r'\s+', '', regex=True)
E = pd.read_csv(RAW / 'ext_events/events/ev_takeover.csv.gz', dtype=str); E3 = E[E['class'] == 'E3'].copy(); E3['d'] = pd.to_datetime(E3.date)
# 自寫全期事件（同 mon43_events 規則）：直接用 events_check 的重建結果太繁，這裡用正式表全期無法涵蓋 2008 前；改以主旨規則再建
sys.path.insert(0, str(HERE))
import importlib.util
spec = importlib.util.spec_from_file_location('ev', HERE / 'mon43_events.py')
EXCL = re.search(r"EXCL = \((.*?)\)\n", (HERE / 'mon43_events.py').read_text(encoding='utf-8'), re.S).group(1)
EXCL = ''.join(re.findall(r"'([^']*)'", EXCL))
PP, BOARD, ACT, EQ = '私募', '董事會', '決議|通過|擬', '普通股|現金增資|現增|新股|有價證券|策略性?投資人|增資'
M = N[N.stock_id.str.match(r'^\d{4}$') & N.market.isin(['sii', 'otc', 'pub'])].copy()
base = M.s.str.contains(PP) & (M.s.str.contains(BOARD) | M.s.str.contains('擬')) & M.s.str.contains(ACT) & M.s.str.contains(EQ)
ex = M.s.str.contains(EXCL); pref = M.s.str.contains('特別股') & ~M.s.str.contains('普通股')
mine = M[base & ~ex & ~pref].copy(); mine['d'] = pd.to_datetime(mine.date)
bd = mine.groupby('stock_id').d.apply(lambda s: s.values).to_dict()
hit = np.array([c in bd and (np.abs((bd[c] - np.datetime64(x)) / np.timedelta64(1, 'D')) <= 3).any() for c, x in zip(E3.stock_id, E3.d)])
miss = E3[~hit]
P(f'(a) E3 不在本表（±3 日同代號、以 30 日去重前全部命中主旨比）{len(miss)} 則；instrument {miss.instrument.value_counts().to_dict()}；'
  f'主旨含特別股 {int(miss.subject.str.contains("特別股").sum())}、只寫特別股無普通股 {int((miss.subject.str.contains("特別股") & ~miss.subject.str.contains("普通股")).sum())}')
for r in miss[~miss.subject.str.contains('特別股')].head(25).itertuples():
    P(f'    {r.stock_id} {r.date} [{r.instrument}] {r.subject}')
# (b) 漏收抽樣
cand = M[M.s.str.contains(PP) & M.s.str.contains('普通股|現金增資') & M.s.str.contains(BOARD) & M.s.str.contains('決議|通過') & ex & ~pref].copy()
cand['w'] = cand.s.map(lambda s: re.search(EXCL, s).group(0))
for w in ('應募人', '價格', '說明', '調整', '變更', '取得', '執行', '投資', '提高', '減少'):
    x = cand[cand.s.str.contains(w)]
    P(f'(b) 排除字「{w}」：{len(x)} 則；例：' + '；'.join((x.stock_id + ' ' + x.date + ' ' + x.s.str.slice(0, 50)).head(6)))
# 估計真漏收：主旨像「董事會決議（通過）辦理私募普通股」且排除字只因「應募人／策略性投資人說明」等附加字
gen = cand[cand.s.str.contains(r'董事會(決議|通過).{0,12}(辦理|發行|以).{0,6}私募') & ~cand.s.str.contains(r'定價|訂價|價格訂定|不繼續|不辦理|股東.{0,4}會.{0,4}通過|更正|補充|修正|代子|參與|認購|擇一|或私募|私募或|補辦|撤銷|停止|取消|終止|基準日|可轉換|公司債|剩餘期限|延長|執行|完成|繳款|收足|生效|子公司')]
gen = gen[pd.to_datetime(gen.date) >= '2007-11-01']
P(f'(b) 粗估「看似首次董事會決議、只因附加字被刪」2007-11 起 {len(gen)} 則；排除字 {gen.w.value_counts().head(10).to_dict()}')
for r in gen.head(20).itertuples():
    P(f'    {r.stock_id} {r.market} {r.date} [{r.w}] {r.s[:70]}')
gen[['stock_id', 'market', 'date', 'time', 'w', 'subject']].to_csv(HERE / 'events_missed_likely.csv', index=False)
# (c) 不辦理型
neg = EVo[EVo.subject.str.replace(r'\s+', '', regex=True).str.contains('不辦理')]
T = pd.read_csv(RS / 'agents/new09/trades_all_cells.csv.gz', dtype={'code': str})
for r in neg.itertuples():
    cid = f'{r.stock_id}_{r.date}'
    x = T[T.case_id == cid]
    P(f'(c) {cid} new12={r.new12} first36={r.first36} tradable={r.tradable}｜{r.subject}｜交易：' + ('；'.join(f'{a} {b:+.2%} {c:,.0f}' for a, b, c in zip(x.cell, x.ret, x.pnl)) or '無'))
# (d) Q5 處置
DO = pd.read_csv(RS / 'agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv', dtype={'code': str})
for c in ('announce', 'start', 'end'):
    DO[c] = pd.to_datetime(DO[c])
sel = T[(T.cell == 'FIRST_H20')].copy(); sel['ent_date'] = pd.to_datetime(sel.ent_date)
cal = pd.DatetimeIndex(sorted(set(pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date']).date.astype(str)))).map(pd.Timestamp)
early = sel[sel.ent_date < '2010-12-13']
hits = []
for r in early.itertuples():
    k = cal.searchsorted(r.ent_date); sig = cal[k - 1]
    z = DO[(DO.code == r.code) & (((DO.announce <= sig) & (DO.end >= sig)) | ((DO.announce <= r.ent_date) & (DO.start <= r.ent_date) & (DO.end >= r.ent_date)))]
    if len(z):
        hits.append((r.case_id, r.ret, r.pnl, z.announce.min().date(), z.end.max().date()))
P(f'(d) 選中格 2010-12-13 前進場 {len(early)} 筆（上市 {int(early.code.isin(set(DO.code)).sum())} 檔次曾在 DISP 名單出現過）；訊號日或進場日在 DISP_OFFICIAL_v2 處置期間 {len(hits)} 筆：{hits}')
(HERE / 'misc_check.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
