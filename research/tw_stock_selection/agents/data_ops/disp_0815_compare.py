#!/usr/bin/env python3
"""資料組 D-396 ④（一）、D-398 ②：換股日早上的「新增處置股」短表。只讀、不連網、不改選股與下單規則、不讀帳戶內容。
v2（依稽核部 MON_REBALANCE_0113_R2_REVIEW.txt 必改 P1～P5 與建議）：
  P1 兩種來源（C4-D 快照、08:52 開放資料原始 JSON）放在一起，每個市場取「抓取時間」最晚的一份，並標示來源。
  P2 第一行印三種狀態之一：「已更新，沒有新增處置股」「已更新，新增：○○」「還沒更新」。是否已更新只看上市來源的抓取時間
     是否在下單日台北 06:00 以後（不看公告日）。同一行印抓取時間（台北）、來源、名單中最新的公告日。「還沒更新」結束碼 3。
  P3 下單日讀不到（--exec-date 沒給、名單 json 的 exec_date 也是空的）→ 輸入錯誤，結束碼 1。
  P4 狀態與結束碼只看上市；上櫃缺資料或還沒更新另印一行，不蓋掉上市結果。
  P5 「下單日仍在處置期間」印出代號、名稱、在名單哪一塊，並標「昨晚應已提醒，請核對」。
  建議：只有買進、賣出兩塊有新增才算「新增」；續抱與前 20 名另列。公告日或期間解析失敗的筆數印出；上市有解析失敗時當「還沒更新」。
  Q1（MON_REBALANCE_0113_R3_REVIEW.txt）：上市名單抓到但是 0 列 → 「還沒更新」（結束碼 3），並印「上市名單是空的，請人工確認」。

讀哪些檔（總監 D-397 確認）：
  (1) C4-D 快照：--snap-dir 下 snapshots/<UTC 時戳>_<twse|tpex>.csv（c4d_disp_fetch.py 與 c4d_disp_openapi.py 同格式 12 欄）。可給多次。
  (2) 08:52 開放資料：--openapi-raw-dir（agents/c4d/disp_openapi/raw）下 <UTC 時戳>_twse_punish.json、<UTC 時戳>_tpex_disposal.json。
  (3) 名單：--list（agents/s18_live_list/lists/ 下當期的策略層名單 csv，只讀「區塊、代號、名稱」三欄；1 月用哪一份由執行時明寫，
      須含 F1／持股_賣出／持股_續抱 等區塊）；--list-json（同目錄 <月>.json，取 sig_date；exec_date 可用 --exec-date 覆寫）。
  正式下單表（xq_scripts/site/state 下）不讀。
用法：python3 -I -B disp_0815_compare.py --list-json L.json --list L.csv --snap-dir D1 [--snap-dir D2] [--openapi-raw-dir R] \
        --exec-date 2027-01-13 [--since 2027-01-12] --out out.json
結束碼：0 已更新、沒有新增；10 已更新、名單買進或賣出有新增處置股；3 還沒更新（上市沒有下單日 06:00 以後的資料、或上市有解析失敗）；
        1 輸入錯誤（缺下單日、名單讀不到等）。
"""
import argparse, csv, datetime as dt, glob, json, os, re, sys

TPE = dt.timezone(dt.timedelta(hours=8))

def roc_to_iso(s):
    s = re.sub(r'\D', '', str(s or ''))
    if len(s) != 7: return None
    try:
        return dt.date(int(s[:3]) + 1911, int(s[3:5]), int(s[5:7])).isoformat()
    except ValueError:
        return None

def parse_period(p):
    m = re.findall(r'(\d{3})/?(\d{2})/?(\d{2})', str(p or ''))
    if len(m) >= 2:
        try:
            f = lambda t: dt.date(int(t[0]) + 1911, int(t[1]), int(t[2])).isoformat()
            return f(m[0]), f(m[1])
        except ValueError:
            return None, None
    return None, None

def iso_ok(s):
    try:
        dt.date.fromisoformat(str(s)); return True
    except (ValueError, TypeError):
        return False

def ts_of(path):
    m = re.match(r'(\d{8}T\d{6})', os.path.basename(path))
    return m.group(1) if m else ''

def ts_to_tpe(ts):
    return dt.datetime.strptime(ts, '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).astimezone(TPE)

def candidates(snap_dirs, raw_dir):
    c = {'twse': [], 'tpex': []}
    for d in snap_dirs:
        for f in glob.glob(os.path.join(d, 'snapshots', '*_*.csv')):
            b = os.path.basename(f)
            if b.endswith('.extra.csv'): continue
            mk = b.rsplit('_', 1)[-1][:-4]
            if mk in c and ts_of(f): c[mk].append((ts_of(f), 'c4d_snapshot', f))
    if raw_dir:
        for mk, pat in (('twse', '*_twse_punish.json'), ('tpex', '*_tpex_disposal.json')):
            for f in glob.glob(os.path.join(raw_dir, pat)):
                if ts_of(f): c[mk].append((ts_of(f), 'openapi_raw', f))
    return c

def load(kind, f, mk):
    """回傳 (rows, n_parse_fail)。讀不到檔或格式不符就丟 ValueError。"""
    rows, bad = [], 0
    if kind == 'c4d_snapshot':
        with open(f, encoding='utf-8-sig') as fh:
            rd = csv.DictReader(fh)
            if not {'code', 'announce_date', 'start_date', 'end_date'} <= set(rd.fieldnames or []): raise ValueError(f'快照欄位不符：{f}')
            for r in rd:
                x = dict(market=mk, code=r['code'].strip(), name=r.get('name', ''), announce_date=r['announce_date'], start_date=r['start_date'], end_date=r['end_date'])
                if not (iso_ok(x['announce_date']) and iso_ok(x['start_date']) and iso_ok(x['end_date'])): bad += 1; x['parse_fail'] = True
                rows.append(x)
    else:
        data = json.load(open(f, encoding='utf-8'))
        if not isinstance(data, list): raise ValueError(f'開放資料格式不符：{f}')
        for r in data:
            s, e = parse_period(r.get('DispositionPeriod'))
            x = dict(market=mk, code=(r.get('Code') or r.get('SecuritiesCompanyCode') or '').strip(), name=(r.get('Name') or r.get('CompanyName') or '').strip(),
                     announce_date=roc_to_iso(r.get('Date')), start_date=s, end_date=e)
            if not (x['announce_date'] and s and e): bad += 1; x['parse_fail'] = True
            rows.append(x)
    return rows, bad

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
    try:
        L = json.load(open(o.list_json, encoding='utf-8')); lst = read_list(o.list)
    except Exception as e:
        print(f'輸入錯誤：名單讀不到（{e}）'); return 1
    since = o.since or L.get('sig_date'); exec_d = o.exec_date or L.get('exec_date')
    if not since or not iso_ok(since): print('輸入錯誤：沒有出名單日（--since 或名單 json 的 sig_date）'); return 1
    if not exec_d or not iso_ok(exec_d): print('輸入錯誤：沒有下單日（--exec-date 或名單 json 的 exec_date；2026-12 那份就是空的，請明寫 --exec-date）'); return 1
    fresh_from = dt.datetime.combine(dt.date.fromisoformat(exec_d), dt.time(6, 0), TPE)
    cands = candidates(o.snap_dir, o.openapi_raw_dir)
    markets = {}
    for mk in ('twse', 'tpex'):
        if not cands[mk]:
            markets[mk] = dict(status='missing'); continue
        ts, kind, f = max(cands[mk])
        try:
            rows, bad = load(kind, f, mk)
        except Exception as e:
            markets[mk] = dict(status='unreadable', source=f, error=str(e)[:200]); continue
        t = ts_to_tpe(ts)
        ann = [r['announce_date'] for r in rows if r.get('announce_date')]
        markets[mk] = dict(status='fresh' if t >= fresh_from else 'stale', source=os.path.relpath(f), kind=kind,
                           fetched_tpe=t.strftime('%Y-%m-%d %H:%M'), latest_announce=max(ann) if ann else None, rows=rows, parse_fail=bad)
    new_rows, other_new, in_period = [], [], []
    for mk, m in markets.items():
        for r in m.get('rows', []):
            hit = lst.get(r['code'])
            blocks = hit['區塊'] if hit else []
            if r.get('announce_date') and r['announce_date'] >= since:
                x = dict(r, 在名單='、'.join(blocks)); x.pop('parse_fail', None)
                (new_rows if set(blocks) & {'買進', '賣出'} else other_new).append(x)
            if hit and r.get('start_date') and r.get('end_date') and r['start_date'] <= exec_d <= r['end_date']:
                x = dict(r, 在名單='、'.join(blocks), 備註='昨晚應已提醒，請核對'); x.pop('parse_fail', None); in_period.append(x)
    key = lambda r: (r['market'], r['code'])
    new_rows.sort(key=key); other_new.sort(key=key); in_period.sort(key=key)
    tw = markets['twse']
    tw_new = [r for r in new_rows if r['market'] == 'twse']
    tw_empty = tw.get('status') in ('fresh', 'stale') and not tw.get('rows')          # Q1（MON R3）：抓到但上市名單是空的
    if tw.get('status') != 'fresh' or tw.get('parse_fail') or tw_empty:
        status, rc = '還沒更新', 3
    elif tw_new:
        status, rc = '已更新，新增：' + '、'.join(f"{r['code']} {r['name']}" for r in tw_new), 10
    else:
        status, rc = '已更新，沒有新增處置股', 0
    def src_line(mk, label):
        m = markets[mk]
        if m['status'] == 'missing': return f'{label}：沒有任何資料'
        if m['status'] == 'unreadable': return f'{label}：資料讀不到（{m["source"]}）'
        s = '下單日 06:00 以後' if m['status'] == 'fresh' else '下單日 06:00 以前（舊資料）'
        return f"{label}：抓取 {m['fetched_tpe']}（台北，{s}）、來源 {m['kind']}、名單中最新公告日 {m['latest_announce']}、解析失敗 {m['parse_fail']} 筆"
    head = f"【{status}】" + src_line('twse', '上市')
    tp = markets['tpex']
    tp_note = None if tp.get('status') == 'fresh' and not tp.get('parse_fail') else '上櫃另註：' + src_line('tpex', '上櫃') + '（不影響上方狀態；現行策略只買上市）'
    res = dict(status=status, exit_code=rc, since=since, exec_date=exec_d, fresh_from_tpe=fresh_from.strftime('%Y-%m-%d %H:%M'),
               list=o.list, list_json=o.list_json,
               markets={mk: {k: v for k, v in m.items() if k != 'rows'} for mk, m in markets.items()},
               new_buy_sell=new_rows, new_other_blocks=other_new, list_in_disposal_on_exec_date=in_period)
    json.dump(res, open(o.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(head)
    if tw_empty: print('上市名單是空的，請人工確認')
    if tp_note: print(tp_note)
    else: print(src_line('tpex', '上櫃'))
    print(f'新增處置股（公告日 ≥ {since}，名單買進或賣出）：{len(new_rows)} 筆')
    for r in new_rows: print(f"  {r['code']} {r['name']}（{r['market']}）公告 {r['announce_date']}、處置 {r['start_date']}～{r['end_date']}、在名單：{r['在名單']}")
    if other_new:
        print(f'另列（只在續抱或前 20 名，不需處理下單）：{len(other_new)} 筆')
        for r in other_new: print(f"  {r['code']} {r['name']}（{r['market']}）公告 {r['announce_date']}、在名單：{r['在名單'] or '不在名單'}")
    print(f'下單日 {exec_d} 仍在處置期間的名單股票（昨晚應已提醒，請核對）：{len(in_period)} 筆')
    for r in in_period: print(f"  {r['code']} {r['name']}（{r['market']}）處置 {r['start_date']}～{r['end_date']}、在名單：{r['在名單']}")
    return rc

if __name__ == '__main__':
    sys.exit(main())
