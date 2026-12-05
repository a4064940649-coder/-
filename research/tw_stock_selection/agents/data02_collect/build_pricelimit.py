#!/usr/bin/env python3
# DATA-02 資料席：每日漲跌停價（上市 data/universe/pricelimit、上櫃 data/universe/otcpricelimit）彙整成年檔 → raw/ext_macro/pricelimit/
# 來源：研究中心既有上游倉庫 jb7k6295r7-bot/tw-stock-data 的 blob:none 部分複製（git show 讀；沒下載過的檔 git 會向 GitHub 補抓一次）。
# 節流：每次需要向 GitHub 補抓（git show 花超過 0.15 秒）就再等 3 秒，符合「請求間隔 >= 3 秒」。
# 快取：scratchpad/d02_pl_cache/<twse|tpex>/<日期>.csv（可中斷續跑）；全部到齊後寫年檔 csv.gz。
# 用法：python3 -I -B build_pricelimit.py [--consolidate-only]
import os, sys, csv, io, gzip, time, subprocess, collections, json, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'raw', 'ext_macro', 'pricelimit')
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
CACHE = '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/d02_pl_cache'
SETS = [('twse', 'data/universe/pricelimit'), ('tpex', 'data/universe/otcpricelimit')]


def ls(path):
    out = subprocess.run(['git', '-C', TSD, 'ls-tree', '--name-only', 'HEAD', path + '/'], capture_output=True, text=True, check=True).stdout.split()
    return sorted(p for p in out if p.endswith('.csv') and os.path.basename(p)[:2] == '20')


def fetch():
    n = 0
    for mk, path in SETS:
        os.makedirs(os.path.join(CACHE, mk), exist_ok=True)
        files = ls(path)
        print(mk, len(files), flush=True)
        for p in files:
            c = os.path.join(CACHE, mk, os.path.basename(p))
            if os.path.exists(c): continue
            t0 = time.time()
            r = subprocess.run(['git', '-C', TSD, '-c', 'gc.auto=0', 'show', 'HEAD:' + p], capture_output=True)
            if r.returncode != 0:
                print('FAIL', p, r.stderr[:200], flush=True); sys.exit(3)
            open(c + '.part', 'wb').write(r.stdout); os.replace(c + '.part', c)
            n += 1
            if time.time() - t0 > 0.15: time.sleep(3.0)
            if n % 200 == 0: print(time.strftime('%H:%M:%S'), mk, n, p, flush=True)
    print('fetched', n, flush=True)


def consolidate():
    os.makedirs(OUT, exist_ok=True)
    stats = {}
    for mk, path in SETS:
        files = sorted(os.listdir(os.path.join(CACHE, mk)))
        files = [f for f in files if f.endswith('.csv')]
        byy = collections.defaultdict(list)
        for f in files: byy[f[:4]].append(f)
        hdr0 = None; tot = 0; empty = []; bad = 0
        for y, fs in sorted(byy.items()):
            rows = []
            for f in fs:
                txt = open(os.path.join(CACHE, mk, f), encoding='utf-8-sig').read()
                rd = list(csv.reader(io.StringIO(txt)))
                if not rd or len(rd) < 2: empty.append(f); continue
                hdr = rd[0]
                if hdr0 is None: hdr0 = hdr
                if hdr != hdr0: bad += 1
                rows.extend(rd[1:])
            p = os.path.join(OUT, '%s_pricelimit_%s.csv.gz' % (mk, y))
            with gzip.open(p + '.part', 'wt', encoding='utf-8', newline='', compresslevel=9) as g:
                w = csv.writer(g); w.writerow(hdr0); w.writerows(rows)
            os.replace(p + '.part', p)
            tot += len(rows)
        stats[mk] = dict(files=len(files), first=files[0][:10], last=files[-1][:10], rows=tot, header=hdr0, empty_files=empty, header_mismatch=bad)
        print(mk, stats[mk], flush=True)
    json.dump(stats, open(os.path.join(HERE, 'pricelimit_stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    if '--consolidate-only' not in sys.argv: fetch()
    consolidate()
