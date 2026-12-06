# -*- coding: utf-8 -*-
"""MON-43 事件表查核（不 import 研究員程式）。
1) 依 SELECTION／phase1_feas 第 2 版的文字規則自寫重建 events_pp.csv，逐件比對（去重、new12、first36、可得日、進場日、訊號日）。
2) 抽樣 ≥20 則：主旨、是否普通股私募、去重、三年內首次（用全歷史分類表核對前 1,095 日）。
3) 全表疑似誤收（特別股、公司債、子公司、他公司、股東會、定價…）與疑似漏收（含私募＋普通股＋董事會但被排除字刪掉）掃描。
4) Q2：E3 與本表比對；803 則 pub 是否全不在 E3；pub 事件中有多少曾上市櫃（有價格）、多少從未上市櫃。
5) PIT：avail_date 依 COVERAGE 規則（交易日 09:00 前當日、其餘次一交易日）以市場日曆重算。
輸出 events_check.txt、event_sample.csv、events_suspect.csv、events_missed.csv。"""
import glob, re, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon43_panel as MP  # noqa
RAW = MP.RAW; N9 = MP.N9
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)

PP, BOARD, ACT = '私募', '董事會', '決議|通過|擬'
EQ = '普通股|現金增資|現增|新股|有價證券|策略性?投資人|增資'
EXCL = ('公司債|可轉換|轉換公司|存託|海外|子公司|孫公司|代子|代.{0,10}公告|參與|認購|投資[^人者]|收購|定價|價格|價款|基準日|繳款|不繼續|不再|不在繼續|'
        '撤銷|撤回|停止|終止|取消|更正|修正|補充|擇一|召開|股東.{0,6}會.{0,4}通過|換發|收回|註銷|提高|股數由|變更|應募人|剩餘期限|未能|延長|'
        '資金用途|執行|情形|完成|收足|生效|核准|重整|說明|澄清|媒體|報導|減少|調整|次數|股東臨時會通過|股東常會通過|'
        '補辦|訂價|取得|或私募|私募或|兩者|搭配|登錄|申請上市|申請上櫃')

N = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz')))], ignore_index=True)
N['s'] = N.subject.fillna('').str.replace(r'\s+', '', regex=True)
N = N[N.stock_id.str.match(r'^\d{4}$') & N.market.isin(['sii', 'otc', 'pub'])].copy()
base = N.s.str.contains(PP) & (N.s.str.contains(BOARD) | N.s.str.contains('擬')) & N.s.str.contains(ACT) & N.s.str.contains(EQ)
ex = N.s.str.contains(EXCL)
pref = N.s.str.contains('特別股') & ~N.s.str.contains('普通股')
ev = N[base & ~ex & ~pref].copy()
ev['d'] = pd.to_datetime(ev.date)
ev = ev.sort_values(['stock_id', 'd', 'time'], kind='mergesort')
# 去重與旗標（自寫：逐代號）
recs = []
for c, g in ev.groupby('stock_id', sort=False):
    lk = None
    for i, d in zip(g.index, g.d):
        if lk is not None and (d - lk).days <= 30:
            recs.append((i, False, False, False)); continue
        recs.append((i, True, lk is None or (d - lk).days > 365, lk is None or (d - lk).days > 1095)); lk = d
F = pd.DataFrame(recs, columns=['i', 'keep', 'new12', 'first36']).set_index('i')
ev = ev.join(F)
evk = ev[ev.keep].copy()
P(f'自寫重建：分類命中 {len(ev)}，30 日去重後 {len(evk)}，市場別 {evk.market.value_counts().to_dict()}')

EVo = pd.read_csv(N9 / 'events_pp.csv', dtype={'stock_id': str})
IDX = MP.calendar(); iv = IDX.values
evk['te'] = np.searchsorted(iv, pd.to_datetime(evk.avail_date).values, 'left')
evk = evk[evk.te < len(IDX)]
evk['entry_date'] = [str(IDX[t].date()) for t in evk.te]
evk['signal_date'] = [str(IDX[t - 1].date()) if t >= 1 else '' for t in evk.te]
mine = evk[(evk.entry_date >= '2008-01-02') & (evk.entry_date <= '2026-10-22')].copy()
mine['date'] = mine.d.dt.strftime('%Y-%m-%d')
m = mine.merge(EVo, on=['stock_id', 'date', 'time'], how='outer', suffixes=('', '_o'), indicator=True)
P(f'期間內 {len(mine)}（正式 {len(EVo)}）；只在自寫 {int((m._merge == "left_only").sum())}、只在正式 {int((m._merge == "right_only").sum())}')
b = m[m._merge == 'both']
for c in ('new12', 'first36', 'avail_date', 'entry_date', 'signal_date', 'subject'):
    P(f'  欄 {c} 不同：{int((b[c].astype(str) != b[c + "_o"].astype(str)).sum())}')
P(f'  正式表 new12 {int(EVo.new12.sum())}、first36 {int(EVo.first36.sum())}；first36 ⊂ new12：{bool((~EVo.first36 | EVo.new12).all())}')
# 同代號同日重複
P(f'  正式表同代號同日重複 {int(EVo.duplicated(["stock_id", "date"]).sum())}；保留事件同代號最小間隔 '
  f'{int(pd.to_datetime(EVo.sort_values(["stock_id","date"]).date).groupby(EVo.sort_values(["stock_id","date"]).stock_id).diff().dt.days.min())} 日')

# ---- PIT：可得日重算
cal = pd.read_csv(RAW / 'ext_events/../tsd_extra/../ext_events/COVERAGE.txt', nrows=0) if False else None
d = pd.to_datetime(EVo.date); tm = EVo.time.fillna('99:99:99')
isday = d.isin(IDX)
pre = isday & (tm < '09:00:00')
exp = []
for dd, p_ in zip(d, pre):
    k = np.searchsorted(iv, np.datetime64(dd), 'left' if p_ else 'right')
    exp.append(str(IDX[k].date()) if k < len(IDX) else '')
EVo['avail_mine'] = exp
diff = EVo[EVo.avail_mine != EVo.avail_date]
P(f'PIT：可得日依 COVERAGE 規則以市場日曆重算，不同 {len(diff)} 則；盤前（<09:00 交易日）公告 {int(pre.sum())} 則；進場日≠可得日起第一個交易日 '
  f'{int((EVo.entry_date != [str(IDX[np.searchsorted(iv, np.datetime64(x), "left")].date()) for x in EVo.avail_date]).sum())}；進場日 ≤ 公告日 '
  f'{int((pd.to_datetime(EVo.entry_date) < d).sum())}；盤中／盤後公告卻同日進場 {int(((pd.to_datetime(EVo.entry_date) == d) & ~pre).sum())}')
if len(diff):
    P(diff[['stock_id', 'date', 'time', 'avail_date', 'avail_mine']].head(20).to_string())

# ---- 誤收／漏收掃描
sus_pat = {'特別股': '特別股', '公司債/轉換': '公司債|轉換|CB|ECB', '股東會': '股東.{0,4}會', '他公司/參與': '參與|認購|取得|投資', '子公司': '子公司',
           '撤銷/不辦理': '撤銷|不辦理|終止|取消|停止', '定價/訂價': '定價|訂價|價格', '補辦/上市': '補辦|上市|上櫃', '海外/GDR': '海外|存託|GDR'}
sus = []
for k, p in sus_pat.items():
    x = EVo[EVo.subject.str.replace(r'\s+', '', regex=True).str.contains(p)]
    P(f'正式表主旨含「{k}」：{len(x)} 則（可交易 {int(x.tradable.sum())}）')
    for r in x.head(8).itertuples():
        P(f'    {r.stock_id} {r.date} {r.subject}')
    sus.append(x.assign(flag=k))
pd.concat(sus).to_csv(HERE / 'events_suspect.csv', index=False)
# 漏收：含私募＋普通股（或現金增資）＋董事會＋決議／通過，非特別股、非可轉債，但被排除字刪掉者
cand = N[N.s.str.contains(PP) & N.s.str.contains('普通股|現金增資') & N.s.str.contains(BOARD) & N.s.str.contains('決議|通過') & ex & ~pref]
def first_ex(s):
    m_ = re.search(EXCL, s); return m_.group(0) if m_ else ''
cand = cand.assign(ex_word=cand.s.map(first_ex))
P(f'含私募＋普通股/現增＋董事會＋決議但被排除字刪除：{len(cand)} 則；排除字分布前 25：{cand.ex_word.value_counts().head(25).to_dict()}')
cand.to_csv(HERE / 'events_missed.csv', index=False, columns=['stock_id', 'date', 'time', 'market', 'name', 'ex_word', 'subject'])

# ---- 抽樣 24 則（可交易 first36 12、new12 非 first36 6、被去重／非首次 6）
rng = np.random.default_rng(43)
tr = EVo[EVo.tradable]
s1 = tr[tr.first36].sample(12, random_state=43); s2 = tr[tr.new12 & ~tr.first36].sample(6, random_state=43)
s3 = EVo[~EVo.new12].sample(6, random_state=43)
S = pd.concat([s1.assign(grp='first36可交易'), s2.assign(grp='new12非first36'), s3.assign(grp='非new12')])
allc = ev.assign(date=ev.d.dt.strftime('%Y-%m-%d'))
rows = []
for r in S.itertuples():
    dd = pd.Timestamp(r.date)
    h = allc[(allc.stock_id == r.stock_id) & (allc.d < dd)]
    h_any = h[h.d >= dd - pd.Timedelta(days=1095)]
    hk = h[h.keep]
    last_keep = hk.d.max()
    gap = (dd - last_keep).days if pd.notna(last_keep) else None
    # 原始主旨（全部私募主旨，不論分類）前 1,095 日
    raw_pp = N[(N.stock_id == r.stock_id) & N.s.str.contains(PP) & (pd.to_datetime(N.date) < dd) & (pd.to_datetime(N.date) >= dd - pd.Timedelta(days=1095))]
    rows.append(dict(grp=r.grp, stock_id=r.stock_id, name=r.name, market=r.news_market, date=r.date, time=r.time, avail=r.avail_date, entry=r.entry_date,
                     new12=r.new12, first36=r.first36, gap_last_kept=gap, n_cls_prev1095=len(h_any), n_raw_pp_prev1095=len(raw_pp),
                     ok_new12=(gap is None or gap > 365) == r.new12, ok_first36=(gap is None or gap > 1095) == r.first36, subject=r.subject,
                     prev_raw_pp=' | '.join((raw_pp.date + ' ' + raw_pp.s.str.slice(0, 40)).tail(3))))
SM = pd.DataFrame(rows); SM.to_csv(HERE / 'event_sample.csv', index=False)
P(f'抽樣 {len(SM)} 則：new12 判定一致 {int(SM.ok_new12.sum())}、first36 一致 {int(SM.ok_first36.sum())}')
for r in SM.itertuples():
    P(f'  [{r.grp}] {r.stock_id} {r.name} {r.market} {r.date} {r.time} 進場 {r.entry} new12={r.new12} first36={r.first36} 距上次保留 {r.gap_last_kept} 日；'
      f'前 1095 日原始私募主旨 {r.n_raw_pp_prev1095} 則｜{r.subject}')

# ---- Q2：E3 比對
E = pd.read_csv(RAW / 'ext_events/events/ev_takeover.csv.gz', dtype=str)
E3 = E[E['class'] == 'E3'].copy(); E3['d'] = pd.to_datetime(E3.date)
P(f'E3 {len(E3)} 則，市場別 {E3.market.value_counts().to_dict()}，instrument {E3.instrument.value_counts().to_dict()}')
def near(a, b, tol=3):
    bd = b.groupby('stock_id').d.apply(lambda s: s.values).to_dict()
    return np.array([c in bd and (np.abs((bd[c] - np.datetime64(x)) / np.timedelta64(1, 'D')) <= tol).any() for c, x in zip(a.stock_id, a.d)])
si = evk[evk.market.isin(['sii', 'otc'])]; pu = evk[evk.market == 'pub']
P(f'自寫（全期，30 日去重）sii/otc {len(si)}：在 E3 {int(near(si, E3).sum())}；E3 在自寫 {int(near(E3, si).sum())}；pub {len(pu)}：在 E3（±3 日同代號）{int(near(pu, E3).sum())}；'
  f'pub 代號出現在 E3 任何日期 {int(pu.stock_id.isin(set(E3.stock_id)).sum())}')
# pub 事件：是否曾上市櫃（有任何價格列）
P_ = MP.prices(); codes_px = set(P_.code)
pu_any = pu.stock_id.isin(codes_px)
fp = P_.groupby('code').date.agg(['min', 'max'])
pu2 = pu.join(fp, on='stock_id')
listed_at = (pu2['min'] <= pu2.d) & (pu2['max'] >= pu2.d)
P(f'pub 803 則（全期）：代號曾有上市櫃價格 {int(pu_any.sum())}、從未有 {int((~pu_any).sum())}；公告當時在價格期間內（已上市櫃、後來下市）{int(listed_at.sum())}；'
  f'2008-01～2026-10 進場窗內 pub {int(((pu.entry_date >= "2008-01-02") & (pu.entry_date <= "2026-10-22")).sum()) if "entry_date" in pu else "?"}')
w = pu2[(pu2.d >= '2007-12-01')]
P(f'  其中公告日 2007-12 起 {len(w)} 則：公告時在價格期間內 {int(((w["min"] <= w.d) & (w["max"] >= w.d)).sum())}；從未上市櫃 {int(w["min"].isna().sum())}；'
  f'公告時尚未上市櫃（之後才有價格）{int((w["min"] > w.d).sum())}；公告時已無價格（早已下市）{int((w["max"] < w.d).sum())}')
(HERE / 'events_check.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
