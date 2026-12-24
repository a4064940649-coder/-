#!/usr/bin/env python3
"""資料組 D-385 ③：營收檔含不含 KY 的普查（任何基底營收檔更新時跑一次，結果寫進該資料版本的說明檔）。只讀、不連網。
KY 判定同 ky_alert_check.py（名稱含「KY」或以「F-」「F*」開頭；本程式只看營收檔自己的 name 欄）；營收 > 0 的列才算「有值」。
用法：python3 -I -B ky_rev_census.py <營收檔 csv（month, market, code, name, revenue_k_twd）> <輸出 json>
結束碼：0 完成；1 檔案讀不到或欄位不符（檢查失敗）。"""
import sys, json, hashlib, csv, collections
def is_ky(s):
    s = str(s or '').strip().upper(); return ('KY' in s) or s.startswith('F-') or s.startswith('F*')
def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    src, out = a[0], a[1]
    try:
        h = hashlib.sha256(open(src, 'rb').read()).hexdigest()
        rows = list(csv.DictReader(open(src, encoding='utf-8-sig')))
        need = {'month', 'market', 'code', 'name', 'revenue_k_twd'}
        if not rows or not need <= set(rows[0]): raise ValueError('欄位不符')
    except Exception as e:
        json.dump({'file': src, 'result': '檢查失敗', 'error': str(e)[:300]}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('檢查失敗：', e); return 1
    ky = collections.defaultdict(lambda: dict(rows=0, rows_pos=0, first=None, last=None, markets=set()))
    for r in rows:
        if not is_ky(r['name']): continue
        e = ky[r['code'].strip()]; m = r['month'][:7]; e['rows'] += 1; e['markets'].add(r['market'])
        try: pos = float(str(r['revenue_k_twd']).replace(',', '')) > 0
        except ValueError: pos = False
        if pos:
            e['rows_pos'] += 1; e['first'] = min(filter(None, [e['first'], m])); e['last'] = max(filter(None, [e['last'], m]))
    res = dict(file=src, sha256=h, rows=len(rows), ky_codes=len(ky), ky_rows=sum(v['rows'] for v in ky.values()),
               ky_rows_positive=sum(v['rows_pos'] for v in ky.values()),
               first_month=min((v['first'] for v in ky.values() if v['first']), default=None), last_month=max((v['last'] for v in ky.values() if v['last']), default=None),
               by_code={c: dict(v, markets=sorted(v['markets'])) for c, v in sorted(ky.items())}, result='完成')
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"KY 代號 {res['ky_codes']} 家、{res['ky_rows']} 列（營收 > 0 的 {res['ky_rows_positive']} 列），月份 {res['first_month']}～{res['last_month']}")
    return 0
if __name__ == '__main__':
    sys.exit(main())
