#!/usr/bin/env python3
"""S112 步驟 0：從研究中心封存的官方日 K（raw/jb7k6295r7-bot_tw-stock-data，git HEAD，只讀、不上網）抽出 0050 的原始 OHLC，
再用正式 0050 含息序列（raw/e50_tr_official/etf_0050_tr.csv）的「還原收盤 ÷ 原始收盤」倍數還原開盤價。
輸出 e50_ohlc.csv（date, open, close, adj_close, factor, adj_open）。
用法：python3 -I -B build_e50.py"""
import io, os, subprocess, hashlib, json
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = Path('/home/user/-/research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data')
E50TR = Path('/home/user/-/research/tw_stock_selection/raw/e50_tr_official/etf_0050_tr.csv')


def blobs(sub):
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    ls = subprocess.run(['git', '-C', str(RAW), 'ls-tree', 'HEAD', sub + '/'], capture_output=True, text=True, check=True, env=env).stdout
    items = [(l.split()[2], l.split('\t')[1]) for l in ls.strip().split('\n') if l.endswith('.csv')]
    p = subprocess.Popen(['git', '-C', str(RAW), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
    for sha, path in items:
        p.stdin.write((sha + '\n').encode()); p.stdin.flush()
        hdr = p.stdout.readline().decode().split()
        if len(hdr) < 3 or hdr[1] != 'blob':
            yield path, None; continue
        n = int(hdr[2]); data = p.stdout.read(n); p.stdout.read(1)
        yield path, data
    p.stdin.close(); p.wait()


def main():
    rows, bad = [], []
    for path, data in blobs('data/universe/daily'):
        if data is None:
            bad.append(path); continue
        for line in data.decode('utf-8', 'replace').splitlines():
            parts = line.split(',')
            if len(parts) > 8 and parts[2] == '0050':
                rows.append(dict(date=parts[1], open=parts[5], close=parts[8])); break
    df = pd.DataFrame(rows)
    df['date'] = pd.to_datetime(df['date'])
    for c in ['open', 'close']:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    df = df.dropna().drop_duplicates('date').set_index('date').sort_index()
    tr = pd.read_csv(E50TR, parse_dates=['date']).set_index('date')['adj']
    j = df.join(tr.rename('adj_close'), how='inner')
    j['factor'] = j['adj_close'] / j['close']
    j['adj_open'] = j['open'] * j['factor']
    j.round(8).to_csv(HERE / 'e50_ohlc.csv')
    info = dict(rows=int(len(j)), rows_raw_0050=int(len(df)), unreadable_blobs=len(bad), first=str(j.index[0].date()), last=str(j.index[-1].date()),
                only_in_raw=int(len(df.index.difference(tr.index))), only_in_tr=int(len(tr.index.difference(df.index))),
                raw_head=subprocess.run(['git', '-C', str(RAW), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
                e50_tr_sha256=hashlib.sha256(E50TR.read_bytes()).hexdigest(),
                out_sha256=hashlib.sha256((HERE / 'e50_ohlc.csv').read_bytes()).hexdigest())
    (HERE / 'e50_build_info.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    print(info)


if __name__ == '__main__':
    main()
