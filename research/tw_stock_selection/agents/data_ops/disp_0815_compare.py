#!/usr/bin/env python3
"""資料組 D-396 ④（一）：換股日早上的「新增處置股」短表。只讀、不連網、不改選股與下單規則、不讀帳戶內容。

做什麼：
  讀 C4-D 官方處置名單的最新快照（上市、上櫃各取時間最晚的一份），找出公告日 ≥ --since（預設＝名單的訊號日，也就是出名單日）
  的處置公告，和當期名單的代號比對，輸出短表：代號、名稱、市場、公告日、處置起訖、在名單的哪一塊（買進／賣出／續抱／前 20 名）。
  另列「下單日仍在處置期間」的名單代號（不論公告日），供核對。

讀哪些檔（--snap-dir 可給多次，依序找；同市場取所有目錄中時間戳最晚的一份）：
  (1) C4-D 快照目錄的 snapshots/<UTC 時戳>_<twse|tpex>.csv（c4d_disp_fetch.py 與 c4d_disp_openapi.py 同一格式 12 欄：
      market,code,name,announce_date,start_date,end_date,…）。例：agents/c4d/disp_pipeline、agents/c4d/disp_openapi_pipeline。
  (2) 備援：--openapi-raw-dir（agents/c4d/disp_openapi/raw，snap.sh 的原始 JSON）：<UTC 時戳>_twse_punish.json（Date＝民國 YYYMMDD、
      Code、Name、DispositionPeriod＝115/12/18～115/12/24）、<UTC 時戳>_tpex_disposal.json（Date、SecuritiesCompanyCode、CompanyName、
      DispositionPeriod＝1151221~1151228）。只有 (1) 找不到該市場時才用。
  名單（--list）：預設 agents/s18_live_list/lists/<名單月>_backtest_holdings.csv（策略層名單，不是帳戶），只讀「區塊、代號、名稱」三欄：
      區塊 F1…＝買進、持股_賣出…＝賣出、持股_續抱…＝續抱、L_MA前20…＝前 20 名。名單月與訊號日讀 --list-json（lists/<名單月>.json 的 sig_date、exec_date）。
  這兩個名單檔都不在禁讀路徑；正式下單表（xq_scripts/site/state 下）不讀。

用法：python3 -I -B disp_0815_compare.py --list-json L.json --list L_backtest_holdings.csv --snap-dir D1 [--snap-dir D2] \
        [--openapi-raw-dir R] [--since YYYY-MM-DD] [--exec-date YYYY-MM-DD] --out out.json
結束碼：0 沒有新增處置股；10 有新增處置股（名單內）；2 某市場找不到任何快照（短表照出，標明缺哪個市場）；1 輸入錯誤。
"""
import argparse, csv, glob, json, os, re, sys

def roc_to_iso(s):
    s = re.sub(r'\D', '', str(s or ''))
    if len(s) != 7: return None
    return f'{int(s[:3]) + 1911}-{s[3:5]}-{s[5:7]}'

def parse_period(p):
    p = str(p or '')
    m = re.findall(r'(\d{3})/?(\d{2})/?(\d{2})', p)
    if len(m) >= 2:
        f = lambda t: f'{int(t[0]) + 1911}-{t[1]}-{t[2]}'
        return f(m[0]), f(m[1])
    return None, None

def ts_of(path):
    m = re.match(r'(\d{8}T\d{6})', os.path.basename(path))
    return m.group(1) if m else ''

def latest_snapshots(dirs):
    best = {}
    for d in dirs:
        for f in glob.glob(os.path.join(d, 'snapshots', '*_*.csv')):
            b = os.path.basename(f)
            if b.endswith('.extra.csv'): continue
            mk = b.rsplit('_', 1)[-1][:-4]
            if mk not in ('twse', 'tpex'): continue
            if mk not in best or ts_of(f) > ts_of(best[mk]): best[mk] = f
    out = {}
    for mk, f in best.items():
        with open(f, encoding='utf-8-sig') as fh:
            rows = list(csv.DictReader(fh))
        out[mk] = dict(source=f, ts=ts_of(f), kind='c4d_snapshot',
                       rows=[dict(market=mk, code=r['code'].strip(), name=r.get('name', ''), announce_date=r['announce_date'],
                                  start_date=r['start_date'], end_date=r['end_date']) for r in rows])
    return out

def latest_openapi_raw(d):
    out = {}
    if not d: return out
    for mk, pat in (('twse', '*_twse_punish.json'), ('tpex', '*_tpex_disposal.json')):
        fs = sorted(glob.glob(os.path.join(d, pat)), key=ts_of)
        for f in reversed(fs):
            try:
                data = json.load(open(f, encoding='utf-8'))
            except Exception:
                continue
            rows = []
            for x in data:
                code = (x.get('Code') or x.get('SecuritiesCompanyCode') or '').strip()
                s, e = parse_period(x.get('DispositionPeriod'))
                rows.append(dict(market=mk, code=code, name=(x.get('Name') or x.get('CompanyName') or '').strip(),
                                 announce_date=roc_to_iso(x.get('Date')), start_date=s, end_date=e))
            out[mk] = dict(source=f, ts=ts_of(f), kind='openapi_raw', rows=rows)
            break
    return out

def read_list(path):
    blk = {}
    with open(path, encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh):
            b = r.get('區塊', ''); c = (r.get('代號') or '').strip()
            if not c: continue
            if b.startswith('F1'): k = '買進'
            elif b.startswith('持股_賣出'): k = '賣出'
            elif b.startswith('持股_續抱'): k = '續抱'
            elif b.startswith('L_MA前20'): k = '前20名'
            else: continue
            e = blk.setdefault(c, {'名稱': r.get('名稱', ''), '區塊': []})
            if k not in e['區塊']: e['區塊'].append(k)
    return blk

def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument('--list-json', required=True); a.add_argument('--list', required=True)
    a.add_argument('--snap-dir', action='append', default=[]); a.add_argument('--openapi-raw-dir')
    a.add_argument('--since'); a.add_argument('--exec-date'); a.add_argument('--out', required=True)
    o = a.parse_args(argv)
    L = json.load(open(o.list_json, encoding='utf-8'))
    since = o.since or L.get('sig_date'); exec_d = o.exec_date or L.get('exec_date')
    if not since: print('沒有 --since，名單 json 也沒有 sig_date'); return 1
    lst = read_list(o.list)
    snaps = latest_snapshots(o.snap_dir)
    raw = latest_openapi_raw(o.openapi_raw_dir)
    used, missing = {}, []
    for mk in ('twse', 'tpex'):
        if mk in snaps: used[mk] = snaps[mk]
        elif mk in raw: used[mk] = raw[mk]
        else: missing.append(mk)
    new_rows, in_period = [], []
    for mk, s in used.items():
        for r in s['rows']:
            hit = lst.get(r['code'])
            if r['announce_date'] and r['announce_date'] >= since:
                new_rows.append(dict(r, 在名單=('、'.join(hit['區塊']) if hit else ''), 名單內=bool(hit)))
            if hit and exec_d and r['start_date'] and r['end_date'] and r['start_date'] <= exec_d <= r['end_date']:
                in_period.append(dict(r, 在名單='、'.join(hit['區塊'])))
    key = lambda r: (not r.get('名單內', True), r['market'], r['code'], r['announce_date'] or '')
    new_rows.sort(key=key); in_period.sort(key=key)
    res = dict(since=since, exec_date=exec_d, list=os.path.relpath(o.list), list_json=os.path.relpath(o.list_json),
               sources={mk: dict(source=os.path.relpath(s['source']), ts=s['ts'], kind=s['kind'], rows=len(s['rows'])) for mk, s in used.items()},
               missing_markets=missing, new_announcements=new_rows, list_in_disposal_on_exec_date=in_period,
               n_new_in_list=sum(1 for r in new_rows if r['名單內']))
    json.dump(res, open(o.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"公告日 ≥ {since} 的處置公告：{len(new_rows)} 筆，其中名單內 {res['n_new_in_list']} 筆；下單日 {exec_d} 仍在處置的名單代號 {len(in_period)} 筆")
    for mk, s in res['sources'].items(): print(f"  {mk}：{s['kind']} {s['ts']}（{s['rows']} 列）")
    if missing: print('  缺市場：' + '、'.join(missing))
    print('代號\t名稱\t市場\t公告日\t處置起\t處置迄\t在名單')
    for r in new_rows:
        if r['名單內']: print(f"{r['code']}\t{r['name']}\t{r['market']}\t{r['announce_date']}\t{r['start_date']}\t{r['end_date']}\t{r['在名單']}")
    if missing: return 2
    return 10 if res['n_new_in_list'] else 0

if __name__ == '__main__':
    sys.exit(main())
