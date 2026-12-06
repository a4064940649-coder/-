#!/usr/bin/env python3
"""NEW-04 第一階段：現金減資董事會決議事件辨識、逐年計數、停止交易期與參考價資料齊全度。不算任何報酬。
python3 -I -B phase1_events.py → events_cash.csv、phase1_counts.json（只寫本資料夾）。
只看：重大訊息主旨（raw/ext_events/news_subjects）、上市減資恢復買賣表（raw/twse_reduce）、上櫃減資表（raw/tsd_extra/otc_reduce）、
價格面板的「有沒有成交」（MK、C 是否有值）與恢復買賣日的漲跌價差／前收（檢查參考價調整是否正確；不算任何持有報酬）。"""
import glob, json, re
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')

CASH_RE = '現金減資|退還股款|現金退還|返還股款|退還股東|現金返還|發還股款|退回股款'
BOARD_RE = '董事會'
ACT_RE = '決議|通過|擬'
EXCL_RE = ('彌補虧損|子公司|代.{0,12}公告|基準日|換股|換發|變更登記|債權人|調整|不繼續|撤銷|撤回|取消|終止|停止辦理|暫緩|延後|'
           '更正|補充|股東會|股東常會|股東臨時會|恢復買賣|停止買賣|庫藏|限制員工|註銷|投資公司|轉投資|被投資|孫公司|分公司|核准|生效|發放|計畫書|計劃書')


def load_news():
    L = []
    for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'time', 'market', 'name', 'subject', 'avail_date'])
        d = d[d['subject'].str.contains('減資', na=False)]
        L.append(d)
    d = pd.concat(L, ignore_index=True)
    d['s'] = d['subject'].str.replace(r'\s', '', regex=True)
    return d


def classify(d):
    s = d['s']
    cash = s.str.contains(CASH_RE) & s.str.contains(BOARD_RE) & s.str.contains(ACT_RE) & ~s.str.contains(EXCL_RE)
    loss = s.str.contains('彌補虧損') & s.str.contains(BOARD_RE)
    amb = s.str.contains(BOARD_RE) & s.str.contains('決議') & ~s.str.contains(CASH_RE) & ~s.str.contains('彌補虧損') & ~s.str.contains(EXCL_RE)
    return cash, loss, amb


def dedupe(e, days=180):
    e = e.sort_values(['stock_id', 'date', 'time']).copy()
    keep = []; last = {}
    for i, r in e.iterrows():
        dt = pd.Timestamp(r['date']); p = last.get(r['stock_id'])
        if p is None or (dt - p).days > days:
            keep.append(i); last[r['stock_id']] = dt
    return e.loc[keep]


def main():
    d = load_news()
    d = d[d['stock_id'].str.fullmatch(r'\d{4}')]
    cash, loss, amb = classify(d)
    ec = dedupe(d[cash]); el = dedupe(d[loss]); ea = dedupe(d[amb])
    ec = ec[ec['market'].isin(['sii', 'otc', 'pub', 'rotc'])]
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array(z['COLS']).astype(str); MK = z['MK']; C = z['C']; CHG = z['CHG']
    ci = {c: j for j, c in enumerate(COLS)}
    tr = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}, parse_dates=['date'])
    otc = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet')))], ignore_index=True)
    otc['date'] = pd.to_datetime(otc['date']); otc['code'] = otc['code'].astype(str)
    rows = []
    for _, r in ec.iterrows():
        av = pd.Timestamp(r['avail_date']); code = r['stock_id']
        k = int(np.searchsorted(IDX.values, np.datetime64(av), side='left'))
        listed = bool(code in ci and k < len(IDX) and MK[k, ci[code]] == 1 and av <= pd.Timestamp('2026-10-22'))
        # 恢復買賣（事後資料；只用來檢查資料齊全度，不當進場條件）
        m = tr[(tr['code'] == code) & (tr['date'] > av) & (tr['date'] <= av + pd.Timedelta(days=500))]
        mo = otc[(otc['code'] == code) & (otc['date'] > av) & (otc['date'] <= av + pd.Timedelta(days=500))]
        res_tw = m.iloc[0] if len(m) else None
        res_otc = mo.iloc[0] if len(mo) else None
        # 面板上的停止交易缺口（上市）：公告後 500 日內，連續 ≥2 個交易日沒有成交且前後都有成交的第一段
        gap_start = gap_end = None; gap_len = 0; chg_ok = None; ref_ratio = None
        if code in ci and k < len(IDX):
            j = ci[code]
            hasx = np.isfinite(C[:, j]) & (C[:, j] > 0)
            k2 = int(np.searchsorted(IDX.values, np.datetime64(av + pd.Timedelta(days=500)), side='right'))
            t = k
            while t < min(k2, len(IDX)):
                if not hasx[t] and t > 0 and hasx[t - 1]:
                    u = t
                    while u < len(IDX) and not hasx[u]:
                        u += 1
                    if u - t >= 2 and u < len(IDX):
                        gap_start, gap_end, gap_len = IDX[t], IDX[u], u - t
                        prevc = C[t - 1, j]; cu = C[u, j]; ch = CHG[u, j]
                        ref_ratio = float((cu - ch) / prevc) if np.isfinite(ch) else None
                        break
                    t = u
                t += 1
        rows.append(dict(stock_id=code, date=r['date'], time=r['time'], avail_date=r['avail_date'], market_now=r['market'], name=r['name'],
                         subject=r['subject'], listed_panel=listed,
                         twse_res_date=None if res_tw is None else str(res_tw['date'].date()),
                         twse_res_reason=None if res_tw is None else res_tw['reason'],
                         twse_ref=None if res_tw is None else float(res_tw['ref_price']),
                         twse_prev=None if res_tw is None else float(res_tw['prev_close']),
                         otc_res_date=None if res_otc is None else str(res_otc['date'].date()),
                         otc_reason=None if res_otc is None else res_otc['reason'],
                         gap_start=None if gap_start is None else str(gap_start.date()),
                         gap_end=None if gap_end is None else str(gap_end.date()), gap_len=gap_len,
                         panel_ref_over_prev=ref_ratio))
    E = pd.DataFrame(rows)
    E['year'] = E['date'].str[:4].astype(int)
    E.to_csv(HERE / 'events_cash.csv', index=False)
    out = dict(n_cash_board=len(E), n_loss_board=len(el), n_ambiguous_board=len(ea),
               by_year_all=E.groupby('year').size().to_dict(),
               by_year_listed=E[E['listed_panel']].groupby('year').size().to_dict(),
               by_market_now=E['market_now'].value_counts().to_dict())
    out = json.loads(json.dumps(out, default=int))
    (HERE / 'phase1_counts.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
