#!/usr/bin/env python3
# DATA-02：ext_events 交叉核對
#   1. 官方庫藏股彙總表（ev_treasury_buyback）的董事會決議日 vs 主旨關鍵字 buyback_board：±3 天內同代號有沒有對上（兩個獨立來源）
#   2. 2015～2020 主旨關鍵字各類 vs 官方公告類別 AN_CODE 的分布（精確度旁證）
#   3. avail_date 規則抽查：盤前／盤中／盤後／假日各舉例
# 用法：python3 -I -B check_events.py
import os, csv, gzip, json, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.normpath(os.path.join(HERE, '..', '..', 'raw', 'ext_events', 'events'))


def rd(n):
    return list(csv.DictReader(gzip.open(os.path.join(EV, n), 'rt', encoding='utf-8')))


def main():
    out = {}
    kw = rd('ev_news_keyword.csv.gz')
    bb = rd('ev_treasury_buyback.csv.gz')
    kb = collections.defaultdict(list)
    for r in kw:
        if r['category'] == 'buyback_board': kb[r['stock_id']].append(datetime.date.fromisoformat(r['date']))
    hit = 0; miss = []
    for r in bb:
        d = datetime.date.fromisoformat(r['board_date'])
        if any(abs((x - d).days) <= 3 for x in kb.get(r['stock_id'], [])): hit += 1
        else: miss.append((r['stock_id'], r['board_date']))
    out['buyback_official_vs_kw'] = dict(official=len(bb), matched_within3d=hit, rate=round(hit / len(bb), 4), miss_sample=miss[:15])
    off = collections.defaultdict(list)
    for r in bb: off[r['stock_id']].append(datetime.date.fromisoformat(r['board_date']))
    k1 = [r for r in kw if r['category'] == 'buyback_board' and r['repeat30'] == '0' and r['date'] >= '2000-08-09']
    h2 = sum(1 for r in k1 if any(abs((x - datetime.date.fromisoformat(r['date'])).days) <= 3 for x in off.get(r['stock_id'], [])))
    out['buyback_kw_vs_official'] = dict(kw_events=len(k1), matched_within3d=h2, rate=round(h2 / len(k1), 4))
    dist = collections.defaultdict(collections.Counter)
    for r in kw:
        if '2015' <= r['date'][:4] <= '2020' and r['repeat30'] == '0': dist[r['category']][r['an_code'] or '（無對應）'] += 1
    out['kw_vs_ancode_2015_2020'] = {c: v.most_common(5) for c, v in dist.items()}
    ex = {}
    for r in rd('events_all.csv.gz'):
        t = r['time']
        k = 'pre_open' if t and t < '09:00:00' else ('intraday' if r['intraday'] == '1' else ('after_close' if t else 'no_time'))
        wd = datetime.date.fromisoformat(r['date']).weekday()
        if wd >= 5: k = 'weekend'
        if k not in ex and r['date'] >= '2015': ex[k] = {x: r[x] for x in ('stock_id', 'date', 'time', 'avail_date', 'intraday', 'category')}
        if len(ex) >= 5: break
    out['avail_examples'] = ex
    json.dump(out, open(os.path.join(HERE, 'events_check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])


if __name__ == '__main__':
    main()
