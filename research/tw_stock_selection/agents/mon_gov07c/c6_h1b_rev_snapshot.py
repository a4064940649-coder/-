#!/usr/bin/env python3
"""MON　歷史重播驗收 C6（T13，H1b）比對程式（MON_PRE_REVIEW 第八節；D-211 ⑥）。數據稽核部撰寫。
要回答的問題：前推用的「逐訊號月快照、只取該月那一列」這條路徑，在輸入相同時，是否與回測的「單一檔一次呼叫」逐位元相同。
做法：只 import 引擎鏈並呼叫凍結的 s19lib.rev_std 一個函式；**不呼叫 load()、不建面板、不經模擬、不產生淨值、不讀任何價格欄。**
  欄位清單（引擎的 P.COLS）直接取自日 K 檔：以 git ls-tree／cat-file（--no-optional-locks、GIT_NO_LAZY_FETCH=1）讀倉庫內檔名日期 ≤ --end 的每個日檔，
  只取 stock_id、market 兩欄，收四碼且首碼非 0、市場為 twse／tpex 的代號，排序去重（與 stlib.build_panel 的取法相同）。
  A＝整個營收檔呼叫一次 rev_std；B(m)＝把營收檔截到月份 ≤ m（或 --snap-dir 內的 rev_snap_<m>.csv）再呼叫一次，只取第 m 列。
  對 --first-month～營收檔最後一個月的每個 m，比 A 的第 m 列與 B(m) 的第 m 列是否逐位元相同（含缺值的位元樣式）。
  另做一項欄位檢查：抽掉約七分之一的欄再整檔呼叫一次，其餘欄須與 A 逐位元相同（新代號插入不影響舊欄）。
只輸出：相同／不同、比了幾個月、不同的月數與格數、第一個不同的月份與代號。**不輸出任何分數或營收數值。**
啟動時核對引擎鏈 12 個模組檔的 sha256 等於登記值；位元組碼一律不讀（指到暫存目錄下的空目錄）。
結束碼：0 全部相同；1 有不同；2 參數、檔案或雜湊錯。
用法：python3 -I -B c6_h1b_rev_snapshot.py --repo <日 K git 倉庫> --end YYYY-MM-DD --revenue <營收檔> --tmp <全新暫存目錄>
                                          [--first-month 2016-01] [--snap-dir <目錄>] [--engine-root <agents 目錄>] [--report <json>]"""
import sys, os, io, re, csv, json, hashlib, argparse, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = (('6fbcd82850e5fc7cdf9eea5a1717ac034fadfad365eb127bddf97678f9bac381', 's19_xq_threshold/s19lib.py'),
          ('bcefa250c1d154fcf21e530b195c6e3ffda3f9d8e58c7c8067b01b4b6d49696e', 's10_exit_details/s10lib.py'),
          ('bbd341fe09bd4e9c6a028ef7acfbe917bc90ea968504104e4a2d9e484c7f36d8', 's9_signal_timing/s9lib.py'),
          ('70b2ab38028939c979a2b286d74d7bc5f4ee8704ea264e768a6e102f4a0caa06', 's8_drawdown_cap/s8lib.py'),
          ('a8efbc8c47db2fec7546c047d3ff6f1b50171d9ab01150652dcdb5fe3f9242c7', 's7_locked_base/s7lib.py'),
          ('52f89cd1971938e7738aa7e38c693243201a732815345eb4bd00c388cbcbb4ee', 's6_satellite_sizing/s6lib.py'),
          ('916296ad357d5dcc84f0962558c24eeae6c926ece78262264e99d72970e20e22', 's5_core_satellite/s5lib.py'),
          ('792c711e6dfca82e620b328d4d3329f423d4eb8b5f158f0d3cf5300bf6e5c483', 's4_e3_purity/s4lib.py'),
          ('cb439f9c984c30a82002dfec7d75c5b9c887333f421caa2d100b121a5d83817f', 's3_winners_momentum/s3lib.py'),
          ('c1636326d0817bab9c9480513d40b7443506c5a678bd1104d0a60e0ea6fed130', 's2_surge_strict_details/s2lib.py'),
          ('58f71b220d4af98baca5e80ef876b53986ebf66c9445423aed2e1318ffe71d03', 's1_shortterm_leaderboard/stlib.py'),
          ('201e9a101bbf269f15987bea3054afddad7a231108c289391f153e1405cf0358', 'o_ext_canslim_xs/cslib.py'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def codes_from_repo(repo, end):
    """日 K 倉庫 HEAD 的 data/universe/daily/ 下、檔名日期 ≤ end 的各檔 → 排序去重的代號清單（只取 stock_id、market 兩欄）。"""
    env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1', LC_ALL='C')
    base = ['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(repo)]
    ls = subprocess.run(base + ['ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, check=True, env=env).stdout
    items = []
    for l in ls.strip().split('\n'):
        meta, path = l.split('\t'); name = path.rsplit('/', 1)[-1]
        if name.endswith('.csv') and name[:10] <= end:
            items.append((meta.split()[2], name))
    p = subprocess.Popen(base + ['cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
    codes = set(); nfiles = 0
    for s, name in items:
        p.stdin.write((s + '\n').encode()); p.stdin.flush()
        hdr = p.stdout.readline().decode().split()
        if len(hdr) < 3 or hdr[1] != 'blob':
            raise RuntimeError(f'讀不到日 K 檔 {name}')
        data = p.stdout.read(int(hdr[2])); p.stdout.read(1)
        rd = csv.reader(io.StringIO(data.decode('utf-8'))); h = next(rd)
        i, j = h.index('stock_id'), h.index('market'); nfiles += 1
        for r in rd:
            if len(r) > max(i, j) and r[j] in ('twse', 'tpex'):
                c = r[i]
                if re.fullmatch(r'[1-9]\d{3}', c, re.ASCII):
                    codes.add(c)
    p.stdin.close(); p.wait()
    return sorted(codes), nfiles


def main():
    ap = argparse.ArgumentParser()
    for k in ('--repo', '--end', '--revenue', '--tmp'):
        ap.add_argument(k, required=True)
    ap.add_argument('--first-month', default='2016-01'); ap.add_argument('--snap-dir'); ap.add_argument('--engine-root'); ap.add_argument('--report')
    a = ap.parse_args()
    TMP = Path(a.tmp)
    AG = Path(a.engine_root).resolve() if a.engine_root else HERE.parent
    try:
        if TMP.exists():
            raise RuntimeError('暫存目錄必須不存在')
        bad = [rel for s, rel in ENGINE if not (AG / rel).is_file() or sha(AG / rel) != s]
        if bad:
            raise RuntimeError('引擎檔 sha256 與登記值不符：' + ','.join(bad))
        TMP.mkdir(parents=True)
        cols, nfiles = codes_from_repo(a.repo, a.end)
        if len(cols) < 50:
            raise RuntimeError('代號清單過少')
        sys.dont_write_bytecode = True; sys.pycache_prefix = str(TMP / '_no_bytecode')
        sys.path.insert(0, str(AG / 's19_xq_threshold'))
        import numpy as np, pandas as pd
        import s19lib
        from s19lib import stlib
        if [Path(m.__file__).resolve() for m in (s19lib, stlib)] != [(AG / ENGINE[0][1]).resolve(), (AG / ENGINE[10][1]).resolve()] or (TMP / '_no_bytecode').exists():
            raise RuntimeError('載入的不是登記的引擎檔')
        text = Path(a.revenue).read_text(encoding='utf-8').split('\n')
        head, body = text[0], [x for x in text[1:] if x]
        if head != 'month,market,code,name,revenue_k_twd':
            raise RuntimeError('營收檔欄名不符')

        class FakeP:
            pass

        def call(path, columns):
            P = FakeP(); P.COLS = np.array(columns); stlib.REV_CSV = str(path)
            Z, _ = s19lib.rev_std(P)
            return Z

        bits = lambda x: np.ascontiguousarray(np.asarray(x, dtype=np.float64)).view(np.int64)
        A = call(a.revenue, cols)
        months = [m for m in A.index if str(m) >= a.first_month]
        n_bad_m = 0; n_bad_c = 0; first = None; n_fin = 0
        for m in months:
            if a.snap_dir:
                f = Path(a.snap_dir) / f'rev_snap_{m}.csv'
                if not f.is_file():
                    raise RuntimeError(f'缺快照 {f.name}')
            else:
                f = TMP / 'trunc.csv'; lim = str(m) + '-99'
                f.write_text(head + '\n' + ''.join(x + '\n' for x in body if x[:10] <= lim), encoding='utf-8')
            B = call(f, cols)
            if m not in B.index or B.index.max() != m:                      # 與進入點相同的檢查
                raise RuntimeError(f'快照沒有 {m} 那一列或含更晚月份')
            x, y = bits(A.loc[m].to_numpy()), bits(B.loc[m].to_numpy())
            d = np.flatnonzero(x != y); n_fin += int(np.isfinite(A.loc[m].to_numpy()).sum())
            if len(d):
                n_bad_m += 1; n_bad_c += int(len(d))
                if first is None:
                    first = dict(month=str(m), code=str(cols[int(d[0])]))
            del B
        sub = [c for i, c in enumerate(cols) if i % 7 != 3]
        Zs = call(a.revenue, sub)
        col_same = bool(np.array_equal(bits(A[sub].to_numpy()), bits(Zs.to_numpy())))
        rep = dict(format='MON-C6-1', end=a.end, n_daily_files=nfiles, n_codes=len(cols), codes_sha256=hashlib.sha256(','.join(cols).encode()).hexdigest(),
                   revenue_sha256=sha(a.revenue), snap_dir=bool(a.snap_dir), first_month=str(months[0]) if months else None, last_month=str(months[-1]) if months else None,
                   n_months=len(months), n_months_diff=n_bad_m, n_cells_diff=n_bad_c, first_diff=first, n_finite_cells_compared=n_fin,
                   column_subset_same=col_same, n_columns_subset=len(sub), env=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__))
        rep['all_same'] = bool(len(months) > 0 and n_bad_m == 0 and col_same and n_fin > 0)
    except Exception as e:
        print('error 2', type(e).__name__, str(e)[:200]); sys.exit(2)
    print('C6', '全部相同' if rep['all_same'] else '有不同', json.dumps({k: v for k, v in rep.items() if k not in ('env',)}, ensure_ascii=False, sort_keys=True))
    if a.report:
        Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    sys.exit(0 if rep['all_same'] else 1)


if __name__ == '__main__':
    main()
