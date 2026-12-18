"""MON 獨立手寫解析（不 import 資料組任何模組）：讀 raw/ 開放資料 API 回應 → 名單鍵與欄位；與工具 --dump-dir 輸出逐欄比對。"""
import json, re, csv, sys, os, glob, datetime as dt
HOL_DIR = '/home/user/-/research/tw_stock_selection/raw/official/twse_holiday'
def holidays():
    h = set()
    for f in glob.glob(os.path.join(HOL_DIR, '*', 'twse_holidaySchedule_*.json')):
        for r in json.load(open(f, encoding='utf-8'))['data']:
            if '交易日' not in r[1]: h.add(r[0][:10])
    return h
HOL = holidays()
def bd_count(a, b):
    x, n = dt.date.fromisoformat(a), 0
    while x <= dt.date.fromisoformat(b):
        if x.weekday() < 5 and x.isoformat() not in HOL: n += 1
        x += dt.timedelta(1)
    return n
def roc(y, m, d): return f'{int(y)+1911:04d}-{int(m):02d}-{int(d):02d}'
def compact(s):
    s = s.strip(); return roc(s[:len(s)-4], s[-4:-2], s[-2:])
D = dict(zip('〇零一二三四五六七八九', [0,0,1,2,3,4,5,6,7,8,9]))
def zh(s):   # 手寫：以位值累加
    s = s.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    if s.isdigit(): return int(s)
    val = 0; digit = None
    for ch in s:
        if ch in D: digit = D[ch]
        elif ch == '百': val += (1 if digit is None else digit) * 100; digit = None
        elif ch == '十': val += (1 if digit is None else digit) * 10; digit = None
    return val + (digit or 0)
def parse(market, path):
    data = json.load(open(path, encoding='utf-8-sig'))
    out = {}
    for r in data:
        if market == 'twse':
            code = r['Code'].strip()
            a = compact(r['Date'])
            p = re.findall(r'(\d+)/(\d+)/(\d+)', r['DispositionPeriod'])
            s, e = roc(*p[0]), roc(*p[1])
            det = r.get('Detail', '')
            m = re.search(r'自(?:民國)?([一二三四五六七八九十百〇零]+)年([一二三四五六七八九十]+)月([一二三四五六七八九十]+)日起至([一二三四五六七八九十百〇零]+)年([一二三四五六七八九十]+)月([一二三四五六七八九十]+)日', det)
            xs = (roc(zh(m[1]), zh(m[2]), zh(m[3])), roc(zh(m[4]), zh(m[5]), zh(m[6]))) if m else None
            nb = re.search(r'﹝([一二三四五六七八九十]+)個營業日', det)
            nbd = zh(nb[1]) if nb else None
            name, cum = r['Name'].strip(), r['NumberOfAnnouncement'].strip()
        else:
            code = r['SecuritiesCompanyCode'].strip()
            a = compact(r['Date'])
            p = r['DispositionPeriod'].split('~'); s, e = compact(p[0]), compact(p[1])
            c = r['DisposalCondition']
            m = re.search(r'處置起訖期間：自(\d+)年(\d+)月(\d+)日起(\d+)個營業日\((\d+)年(\d+)月(\d+)日至(\d+)年(\d+)月(\d+)日\)', c)
            xs = (roc(m[5], m[6], m[7]), roc(m[8], m[9], m[10])) if m else None
            nbd = int(m[4]) if m else None
            ca = re.search(r'公布日期：(\d+)/(\d+)/(\d+)', c); assert roc(*ca.groups()) == a, (code, 'announce xcheck')
            name, cum = r['CompanyName'].strip(), ''
        sup = int('督導會報' in json.dumps(r, ensure_ascii=False).replace(' ', '').replace('　', ''))
        assert xs == (s, e), (code, xs, s, e)
        assert nbd is None or nbd == bd_count(s, e), (code, nbd, bd_count(s, e))
        k = (market, code, a, s, e)
        assert k not in out, ('dup', k)
        out[k] = dict(name=name, cumulative=cum, n_bd=nbd, sup=sup)
    return out
if __name__ == '__main__':
    raw, dump = sys.argv[1], sys.argv[2]
    bad = 0; total = 0
    for f in sorted(glob.glob(os.path.join(raw, '*.json'))):
        mk = 'twse' if 'twse_punish' in f else 'tpex'
        mine = parse(mk, f)
        stem = os.path.join(dump, os.path.basename(f)[:-5])
        tool = {(r['market'], r['code'], r['announce_date'], r['start_date'], r['end_date']): r for r in csv.DictReader(open(stem + '.csv', encoding='utf-8'))}
        tex = {(r['market'], r['code'], r['announce_date'], r['start_date'], r['end_date']): r for r in csv.DictReader(open(stem + '.extra.csv', encoding='utf-8'))}
        if set(mine) != set(tool): bad += 1; print('KEYSET DIFF', f, set(mine) ^ set(tool))
        for k, v in mine.items():
            total += 1
            t, x = tool.get(k), tex.get(k)
            if not t: continue
            diffs = [n for n, a, b in (('name', v['name'], t['name']), ('cum', v['cumulative'], t['cumulative']),
                                       ('n_bd', str(v['n_bd']), x['n_bd_text']), ('sup', str(v['sup']), x['supervisory_hit']),
                                       ('xcheck', 'ok', x['xcheck'])) if a != b]
            if diffs: bad += 1; print('DIFF', k, diffs)
        print(os.path.basename(f), mk, 'rows', len(mine), 'tool', len(tool))
    print('MON 獨立解析：列', total, '不符', bad)
