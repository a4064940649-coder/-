#!/usr/bin/env python3
"""兩來源比對（每日例行第 3 步）改到交易日 09:12 之後跑的外包程式。只決定今天能不能連網，再呼叫原程式 daily_source_check.py；原程式不改。
在 research/tw_stock_selection 下：python3 -I -B agents/data_ops/source_check_late/run_source_check.py --tsd <tsd> [--dry]
順序：
 1. 台北 09:00～18:00 才跑（C4-D 08:15 與 08:52 留底之後）；其他時間結束碼 4。
 2. 非交易日不跑、不連網，結束碼 9。判斷和 C4-D 相同（週一到週五扣證交所公告的休市日）。
 3. 今天已經連過網就不再跑，結束碼 0。
 4. 看今天有沒有主機被擋（三個地方）：C4-D 08:15 的 runs.jsonl、08:52 留底的 MANIFEST.csv、STOPPED_HOSTS.txt。
    寫 waf、403、429、任何 3xx、擋人的頁面才算被擋；http=curl_ 開頭（逾時、斷線）、5xx、invalid 不算。
    openapi.twse.com.tw 或 www.tpex.org.tw 被擋，或 08:15、08:52 都沒有那一站今天的紀錄，就加 --no-fetch（原程式不能只停一站，所以三發都不連）。
    2027-01-07、2027-01-13 固定 --no-fetch（D-512 ⑤）。
 5. 跑原程式。這次有主機被擋就在 STOPPED_HOSTS.txt 追加一列，讓當天後面的程式看得到（D-534 ②）。
結束碼：0 做完；4 時間不對；9 非交易日；10 做完，但有主機被擋或今天沒連網（回報寫一句）；1 原程式沒有留下今天的紀錄。"""
import argparse, csv, datetime as dt, json, re, subprocess, sys
from pathlib import Path
TPE = dt.timezone(dt.timedelta(hours=8)); T, X, M = 'openapi.twse.com.tw', 'www.tpex.org.tw', 'www.twse.com.tw'
NOFETCH = {'2027-01-07', '2027-01-13'}


def is_block(text):
    """一列 STOPPED_HOSTS 的說明，或一個狀態碼，算不算被擋。"""
    return bool(re.search(r'(?<![a-z])waf(?![a-z])|\bblocked\b|被擋|遇擋|(?:^|http=|HTTP )(?:403|429|3\d\d)\b', str(text), re.I))


def rows(p):
    return list(csv.DictReader(open(p, encoding='utf-8', newline=''))) if p.exists() else []


def host_state(S, day):
    """回 (被擋的主機 → 出處, 今天早上有紀錄的主機)。"""
    stop, seen = {}, set()
    p = S / 'agents/c4d/disp_openapi_pipeline/runs.jsonl'
    for l in (open(p, encoding='utf-8') if p.exists() else []):
        r = json.loads(l) if l.strip() else {}
        if r.get('asof') != day or r.get('slot') != '08:15': continue
        seen.add(r.get('host'))
        if r.get('status') in ('hard_blocked', 'blocked'): stop[r['host']] = 'C4-D 08:15'
    for r in rows(S / 'agents/c4d/disp_openapi/MANIFEST.csv'):
        u = dt.datetime.strptime(r['utc'], '%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc).astimezone(TPE)
        if u.strftime('%Y-%m-%d') != day or r['tag'] != '0852': continue
        h = r['url'].split('/')[2]; seen.add(h)
        if is_block(r['http']) or (r['http'] == '200' and r['valid_json'] == '0'): stop.setdefault(h, '08:52 留底')
    p = S / f'raw/official/openapi_daily/{day}/STOPPED_HOSTS.txt'
    for l in (p.read_text(encoding='utf-8').splitlines() if p.exists() else []):
        h, _, rest = l.partition(' ')
        if h and is_block(rest): stop.setdefault(h, 'STOPPED_HOSTS')
    return stop, seen


def trading_day(S, day):
    sys.path.insert(0, str(S / 'agents/c4d/tools'))
    import c4d_disp_fetch as F
    t = dt.date.fromisoformat(day); h, _ = F.load_holidays([t.year, t.year + 1]); return F.is_bd(t, h)


def main(argv, S=Path(__file__).resolve().parents[3], now=None, bd=trading_day, call=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--tsd', required=True); ap.add_argument('--dry', action='store_true'); a = ap.parse_args(argv)
    now = now or dt.datetime.now(TPE); day = now.strftime('%Y-%m-%d')
    if not 9 <= now.hour < 18: print(f'停：台北 {now:%H:%M}，只在 09:00～18:00 跑'); return 4
    if not bd(S, day): print(f'{day} 非交易日：不跑、不連網'); return 9
    L = S / 'agents/audit_daily/source_check_log.csv'; today = lambda: [r for r in rows(L) if r['date'] == day]
    if any(r['official_status'] not in ('', '未連網') for r in today()): print(f'{day} 今天已經連過網，不再跑'); return 0
    stop, seen = host_state(S, day); why = []
    if day in NOFETCH: why.append('這天固定不連網（D-512 ⑤）')
    for h in (T, X):
        if h in stop: why.append(f'{h} 今天被擋（{stop[h]}）')
        elif h not in seen: why.append(f'{h} 今天早上沒有紀錄，當成被擋')
    if M in stop: why.append(f'{M} 今天被擋（{stop[M]}）')
    print('今天不連網：' + '；'.join(why) if why else '三個主機今天都沒有被擋，照常連網')
    cmd = [sys.executable, '-I', '-B', str(S / 'agents/eng_official_second_source/daily_source_check.py'), '--tsd', a.tsd] + (['--no-fetch'] if why else [])
    if a.dry: print('只試不跑：' + ' '.join(cmd[3:])); return 0
    n = len(today()); (call or (lambda c: subprocess.run(c, timeout=900)))(cmd); r = today()
    if len(r) <= n: print('不過：原程式沒有留下今天的紀錄'); return 1
    st = dict(x.split(':', 1) for x in r[-1]['official_status'].split() if ':' in x); hit = []
    for k, h in (('twse', T), ('tpex', X), ('twt49u', M)):
        if st.get(k, '').startswith('blocked'):
            p = S / f'raw/official/openapi_daily/{day}/STOPPED_HOSTS.txt'; p.parent.mkdir(parents=True, exist_ok=True); hit.append(h)
            with open(p, 'a', encoding='utf-8') as f: f.write(f"{h} {dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} daily_source_check blocked http={st[k].partition('/')[2]}\n")
    print('這次被擋：' + '、'.join(hit) + '，已記 STOPPED_HOSTS，今天所有程式都不再碰' if hit else '這次沒有主機被擋')
    return 10 if hit or why else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
