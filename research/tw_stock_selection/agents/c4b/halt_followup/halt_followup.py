#!/usr/bin/env python3
"""C4-B M2b「次一交易日補記」：執行日 x 當天 0050 在上游轉存的證交所日成交裡有沒有成交列（資料組，2026-12-26；D-423、
governance/C4B_LEDGER_TIMING_NOTE.txt r3 第 6.3 節）。
停牌時 0050 整列不見（不是量為 0）。本程式只寫「是／否」與該列原文的 sha256，不寫價格、成交量或任何報酬，不改訊號帳，不連網
（以 GIT_NO_LAZY_FETCH 讀本機日 K 倉庫；檔不在本機就算資料未到）。

用法（在 research/tw_stock_selection 下）：
  補記：python3 -I -B agents/c4b/halt_followup/halt_followup.py --repo <日K倉庫> --x <執行日> --check-date <今天，台北> [--note "<報告對象或揭露紀錄編號>"]
  到期判斷：python3 -I -B agents/c4b/halt_followup/halt_followup.py --due <今天，台北>
     印 DUE <x> 或 not due。到期＝今天晚於某個執行日 x（C4-B 日曆每月第 2 個市場交易日，自 2027-01-05 起），
     而補記檔裡該 x 還沒有最終結論（確認未停牌或疑似停牌）；從最早的 x 開始。漏跑一天也會持續到期。
輸出：agents/c4b/halt_followup/HALT_FOLLOWUP.csv（只追加；第一次寫時加欄名列），每次追加後重算 HALT_FOLLOWUP.csv.sha256。
欄位：written_utc,exec_month,x,check_date_taipei,upstream_head,market_has_data,e50_row_present,e50_row_sha256,conclusion,note
結論：確認未停牌（結束碼 0）／疑似停牌（10，當天報總監與稽核部，另立揭露紀錄）／資料未到（3，次日再查）；
      同一 x 連續 3 次補記都是資料未到（4，示警：報總監與稽核部，D-424 ③）；輸入錯 1。
r2（2026-12-26，MON_C4B_HALT_FOLLOWUP_REVIEW 必改 3 處＋建議 2 項＋D-424 ③）：漏跑後持續到期；上市列不足 500 判資料未到；
  0050 成交量為 0 或空白判疑似停牌；x 須是該月第 2 個交易日（日曆涵蓋的年份）；追加前核 .sha256；連續 3 次資料未到示警。"""
import argparse, csv, datetime, hashlib, io, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'HALT_FOLLOWUP.csv')
CAL = os.path.join(HERE, '..', 'calendar', 'trading_days_2027_v20261226.txt')
FIELDS = ['written_utc', 'exec_month', 'x', 'check_date_taipei', 'upstream_head', 'market_has_data', 'e50_row_present',
          'e50_row_sha256', 'conclusion', 'note']
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')
CODE = '0050'
MIN_TWSE_ROWS = 500          # 上市列至少這麼多才算「市場有資料」（MON_C4B_HALT_FOLLOWUP_REVIEW 必改 2）
FIRST_X = '2027-01-05'       # C4-B F 段首個執行日
FINAL = ('確認未停牌', '疑似停牌')
WARN_N = 3                   # 同一 x 連續 3 個交易日都是資料未到 → 示警（D-424 ③）


def git(repo, *a, check=True):
    r = subprocess.run(['git', '-C', repo, '--no-optional-locks', '-c', 'gc.auto=0'] + list(a), capture_output=True, env=ENV)
    if check and r.returncode != 0:
        raise RuntimeError('git %s 失敗：%s' % (' '.join(a[:2]), r.stderr.decode('utf-8', 'replace')[:200]))
    return r


def look(repo, x):
    """回 (upstream_head12, market_has_data, e50_row_present, e50_row_sha256, conclusion)。"""
    head = git(repo, 'rev-parse', 'HEAD').stdout.decode().strip()[:12]
    r = git(repo, 'show', 'HEAD:data/universe/daily/%s.csv' % x, check=False)
    if r.returncode != 0:
        return head, '否', '否', '', '資料未到'
    lines = r.stdout.decode('utf-8').splitlines()
    rows = list(csv.reader(lines))
    if not rows or 'stock_id' not in rows[0] or 'market' not in rows[0] or 'volume' not in rows[0]:
        return head, '否', '否', '', '資料未到'
    k, km, kv = rows[0].index('stock_id'), rows[0].index('market'), rows[0].index('volume')
    body = [(i, row) for i, row in enumerate(rows[1:], 1) if len(row) > max(k, km, kv)]
    # 必改 2：上市列不足 MIN_TWSE_ROWS（例如只有上櫃先到）→ 資料未到，不得判疑似停牌
    if sum(1 for _, row in body if row[km] == 'twse') < MIN_TWSE_ROWS:
        return head, '否', '否', '', '資料未到'
    hit = [(i, row) for i, row in body if row[k] == CODE]
    if not hit:
        return head, '是', '否', '', '疑似停牌'
    i, row = hit[0]
    sha = hashlib.sha256(lines[i].encode('utf-8')).hexdigest()
    # 必改 3：有列但成交量為 0 或空白 → 疑似停牌（不寫出數字）
    v = row[kv].strip().replace(',', '')
    try:
        traded = v != '' and float(v) > 0
    except ValueError:
        traded = False
    return head, '是', '是', sha, ('確認未停牌' if traded else '疑似停牌')


def load_days(path):
    out = []
    for ln in open(path, encoding='utf-8'):
        s = ln.split('#', 1)[0].strip()
        if s: out.append(s)
    return out


def exec_dates(cal):
    """日曆上每個月的第 2 個市場交易日（R-08）。"""
    by = {}
    for d in cal: by.setdefault(d[:7], []).append(d)
    return sorted(v[1] for v in by.values() if len(v) >= 2)


def final_xs(out):
    done = set()
    if os.path.exists(out):
        for r in csv.DictReader(open(out, encoding='utf-8')):
            if r['conclusion'] in FINAL: done.add(r['x'])
    return done


def due(today, out=OUT, cal_path=CAL):
    """必改 1：今天晚於 x、且該 x 還沒有最終結論（確認未停牌或疑似停牌）就到期；從最早的 x 開始。漏跑一天也會持續到期。"""
    done = final_xs(out)
    for x in exec_dates(load_days(cal_path)):
        if FIRST_X <= x < today and x not in done:
            return 'DUE', x
    return 'not due', ''


def nodata_streak(out, x):
    """該 x 從最後一列往前數，連續幾列是資料未到（每列是一次補記，各在不同的交易日）。"""
    rows = [r for r in csv.DictReader(open(out, encoding='utf-8')) if r['x'] == x] if os.path.exists(out) else []
    n = 0
    for r in reversed(rows):
        if r['conclusion'] != '資料未到': break
        n += 1
    return n


def sha_ok(out):
    """建議 2：追加前核 .sha256；檔不存在時視為新檔。"""
    if not os.path.exists(out): return not os.path.exists(out + '.sha256')
    if not os.path.exists(out + '.sha256'): return False
    return open(out + '.sha256', encoding='utf-8').read().split()[0] == hashlib.sha256(open(out, 'rb').read()).hexdigest()


def append(row, out=OUT):
    new = not os.path.exists(out)
    with open(out, 'a', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator='\n')
        if new: w.writeheader()
        w.writerow(row)
    h = hashlib.sha256(open(out, 'rb').read()).hexdigest()
    with open(out + '.sha256', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('%s  %s\n' % (h, os.path.basename(out)))
    return h


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo'); ap.add_argument('--x'); ap.add_argument('--check-date'); ap.add_argument('--note', default='')
    ap.add_argument('--due'); ap.add_argument('--out', default=OUT); ap.add_argument('--calendar', default=CAL)
    a = ap.parse_args(argv)
    try:
        if a.due:
            datetime.date.fromisoformat(a.due)
            s, x = due(a.due, a.out, a.calendar); print(s, x); return 0
        for v in (a.x, a.check_date):
            datetime.date.fromisoformat(v or '')
        if not a.repo: raise ValueError('要給 --repo')
        if a.check_date <= a.x: raise ValueError('--check-date 須晚於 x（次一交易日補記）')
        if any(ch.isdigit() for ch in a.note): raise ValueError('note 不寫數字（只寫報告對象或揭露紀錄名稱）')
        cal = load_days(a.calendar)
        if cal and cal[0][:4] <= a.x[:4] <= cal[-1][:4] and a.x not in exec_dates(cal):
            raise ValueError('x 不是該月第 2 個市場交易日（依 C4-B 日曆）')            # 建議 1
        if not sha_ok(a.out): raise ValueError('補記檔與 .sha256 不符，拒寫（請先查明）')   # 建議 2
        head, mkt, present, sha, concl = look(a.repo, a.x)
    except (ValueError, RuntimeError) as e:
        print('輸入錯誤：%s' % e); return 1
    row = dict(written_utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), exec_month=a.x[:7],
               x=a.x, check_date_taipei=a.check_date, upstream_head=head, market_has_data=mkt, e50_row_present=present,
               e50_row_sha256=sha, conclusion=concl, note=a.note)
    h = append(row, a.out)
    print('%s：x=%s 市場有資料=%s 0050 有列=%s（補記檔 sha256 %s）' % (concl, a.x, mkt, present, h[:12]))
    if concl == '資料未到' and nodata_streak(a.out, a.x) >= WARN_N:
        print('示警：x=%s 連續 %d 次補記都是資料未到，請報總監與稽核部（D-424 ③；只是示警，不改判法）' % (a.x, WARN_N))
        return 4
    return {'確認未停牌': 0, '疑似停牌': 10, '資料未到': 3}[concl]


if __name__ == '__main__':
    sys.exit(main())
