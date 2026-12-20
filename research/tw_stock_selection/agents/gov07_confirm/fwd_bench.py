#!/usr/bin/env python3
"""GOV07c 確認題　對照序列程式（B-0050 與 B-VOL；基準程式，提案列第一層——登記文件 1.3、4.1、D-197 ①）。
**與進入點分開的程式、分開的行程、分開的輸出目錄。**本程式不 import 引擎鏈、不讀判定序列的任何輸出；進入點也不讀本程式的輸出。
做法：import 登記鎖定的 benchlib（預設 benchmark/benchlib_v14.py；鎖哪一版待登記文件 4.3 定），只用其資料載入與兩個對照組函式：
  load_calendar_and_e50、load_rate_monthly、rf_daily、month_end_pos、b_0050、b_vol（及它們內部呼叫的 realized_vol、vol_target_weights、simulate、etf_trade_cost）。
  import 之後、做任何事之前，把 benchlib 內**其餘所有函式**（psr、hac、Sharpe 差、compare、judge、_evaluate、excess_*、metrics、risk_match、
  sigma_star_from_returns、vol_ratio_h…）換成「丟出例外並記一列 refused_judgement_call」的函式。這只改本行程內的模組屬性，不改 benchlib 檔。
  本程式不算任何超額、檢定量或績效指標；輸出只有兩條對照序列的每日淨值、曝險與波動估計。
輸入兩種（擇一）：
  --ext <清單 json>　正式：benchlib 預設的 0050 含息檔與交易日檔＋延伸清單（benchlib.load_extension 的規則：sha 相符、重疊段逐字相同、只在尾端加列）。
  --e50-file／--td-file／--rate-file　測試與替代方案：直接指定三個檔（0050 含息序列 date,adj；交易日每行一日；牌告利率檔）。合成資料測試走這條。
  兩種都把 benchlib.Data 的欄位照其 __init__ 的七行自己組起來（因為 Data.__init__ 的檔名是寫死的預設參數，無法由外部指定）；組法逐行相同。
σ*：--sigma-star-file 的 json {"sigma_star": 數值}（凍結格式待登記文件 4.2 定）；本程式只讀不算。
稽核掛鉤：本行程只能讀輸入檔、benchlib 檔、直譯器與套件目錄，只能寫輸出目錄；--deny 指定的目錄（判定序列輸出目錄）下任何檔一律打不開。
輸出（--out；必須不存在）：b0050_nav.csv（date,nav,x）、bvol_nav.csv（date,nav,x,vol_est）、BENCH_ENV.json。終端只印「written <止日> <雜湊>」或「error <碼> <名稱>」。
結束碼：2 參數或目錄錯；3 benchlib 的 sha256 與給定值不符；5 基期不是交易日或止日不符；7 載入了禁用模組或有被拒絕的呼叫；8 讀寫了不允許的檔；9 其他例外。
隔離的說法（登記文件 11.8）：鎖雜湊的程式＋逐行審＋11.2 的紀律；不是技術上算不出來。
用法：python3 -I -B fwd_bench.py --end D --out <目錄> --sigma-star-file <json> --benchlib-sha256 <登記值>
        (--ext <json> | --e50-file … --td-file … --rate-file …) [--start 2027-01-29] [--benchlib <檔>] [--deny <目錄>]"""
import sys, os, json, time, hashlib, argparse, resource, platform
from pathlib import Path

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_k] = '1'
HERE = Path(__file__).resolve().parent
BASE_DAY = '2027-01-29'
KEEP = ('file_sha256', 'series_sha256', '_read_lines', 'load_extension', '_fkey', 'load_calendar_and_e50', 'load_rate_monthly', 'rf_daily', 'realized_vol',
        'month_end_pos', 'vol_target_weights', 'etf_trade_cost', 'simulate', 'b_vol', 'b_0050', 'Data', 'BenchInputError')
REFUSED, VIOL = [], []


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        self.code, self.name, self.detail = code, name, detail


class RefusedJudgementCall(Exception):
    pass


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _refuser(name):
    def refused(*args, **kw):
        REFUSED.append(name)
        raise RefusedJudgementCall(name)
    return refused


def _make_audit():
    armed = []

    def audit(event, args):
        if not armed or event != 'open' or isinstance(args[0], int):
            return
        c = armed[0]; p = os.path.realpath(os.fsdecode(args[0])); mode = args[1]
        writing = any(ch in mode for ch in 'wax+') if isinstance(mode, str) else True
        under = lambda roots: any(p == r or p.startswith(r + os.sep) for r in roots)
        ok = under(c['write']) if writing else (p in c['files'] or under(c['read']) or under(c['write']))
        if under(c['deny']) or not ok:
            VIOL.append(('write ' if writing else 'read ') + p)
            raise PermissionError('GOV07C_BENCH_GUARD ' + p)

    def arm(cfg):
        if armed:
            raise PermissionError('already armed')
        armed.append(cfg)
    return audit, arm


_audit, _arm = _make_audit()


def run(a):
    import importlib.util
    import numpy as np, pandas as pd
    OUT = Path(a.out).resolve()
    if OUT.exists():
        raise Refuse(2, 'dir_exists')
    BL = Path(a.benchlib).resolve()
    if sha256_file(BL) != a.benchlib_sha256:
        raise Refuse(3, 'benchlib_sha_mismatch')
    files = [BL, Path(a.sigma_star_file).resolve(), Path(__file__).resolve()]
    if a.ext:
        ext = json.loads(Path(a.ext).read_text(encoding='utf-8'))
        files += [Path(a.ext).resolve()] + [Path(ext[k]['path']).resolve() for k in ('e50', 'trading_days') if k in ext]
    else:
        if not (a.e50_file and a.td_file and a.rate_file):
            raise Refuse(2, 'inputs_missing')
        files += [Path(a.e50_file).resolve(), Path(a.td_file).resolve(), Path(a.rate_file).resolve()]
    TMP = OUT.with_name(OUT.name + '.tmp')
    if TMP.exists():
        raise Refuse(2, 'dir_exists')
    plat = platform.platform()
    rp = lambda x: os.path.realpath(str(x))
    system = {rp(x) for x in (sys.prefix, sys.base_prefix, sys.exec_prefix, Path(np.__file__).parents[1], Path(pd.__file__).parents[1], '/usr', '/etc', '/proc', '/sys', '/dev', '/lib', '/lib64')}
    spec = importlib.util.spec_from_file_location('benchlib_locked', str(BL))
    benchlib = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(benchlib)                        # 由已驗過 sha256 的原始檔載入（不經 sys.path、不讀位元組碼快取）
    defaults = [benchlib.E50_FILE, benchlib.TD_FILE, benchlib.RATE_FILE] if a.ext else []
    _arm(dict(read=tuple(sorted(system)), files=frozenset(rp(f) for f in files + defaults), write=(rp(TMP),),
              deny=tuple(rp(d) for d in (a.deny or [str(HERE / 'forward' / 'outputs')]))))
    replaced = sorted(k for k, v in vars(benchlib).items() if callable(v) and getattr(v, '__module__', None) == 'benchlib_locked' and k not in KEEP)
    for k in replaced:
        setattr(benchlib, k, _refuser(k))
    sig = json.loads(Path(a.sigma_star_file).read_text(encoding='utf-8'))['sigma_star']
    if not (isinstance(sig, float) and 0.01 < sig < 1.0):
        raise Refuse(2, 'sigma_star_invalid')
    # ---- 以下七行＝benchlib.Data.__init__ 的內容（檔名改由參數給）
    D = benchlib.Data.__new__(benchlib.Data)
    D.ext = a.ext
    if a.ext:
        D.IDX, D.C, D.TRADED, D.e50 = benchlib.load_calendar_and_e50(ext=a.ext)
        D.rm = benchlib.load_rate_monthly()
    else:
        D.IDX, D.C, D.TRADED, D.e50 = benchlib.load_calendar_and_e50(e50_file=a.e50_file, td_file=a.td_file)
        D.rm = benchlib.load_rate_monthly(rate_file=a.rate_file)
    D.rf, D.rate_last = benchlib.rf_daily(D.IDX, D.rm)
    start, end = pd.Timestamp(a.start), pd.Timestamp(a.end)
    D.t0 = int(np.searchsorted(D.IDX.values, np.datetime64(start), 'left'))
    if not (D.t0 < len(D.IDX) and D.IDX[D.t0] == start):
        raise Refuse(5, 'base_not_trading_day')
    if D.IDX[-1] != end or not end > start:
        raise Refuse(5, 'end_mismatch', f'輸入最後一日 {D.IDX[-1].date()}')
    D.dec = np.unique(np.r_[D.t0, benchlib.month_end_pos(D.IDX, D.t0)]).astype(int)
    b0 = benchlib.b_0050(D)
    bv = benchlib.b_vol(D, sig)
    # ---- 輸出（只搬運；不做任何運算）
    TMP.mkdir(parents=True)
    dates = [str(d.date()) for d in b0.index]
    t0 = ''.join(['date,nav,x\n', *[f'{d},{float(n)!r},{float(x)!r}\n' for d, n, x in zip(dates, b0['nav'].to_numpy(), b0['x'].to_numpy())]])
    t1 = ''.join(['date,nav,x,vol_est\n', *[f'{d},{float(n)!r},{float(x)!r},{float(v)!r}\n' for d, n, x, v in
                                              zip(dates, bv['nav'].to_numpy(), bv['x'].to_numpy(), bv['vol_est'].to_numpy())]])
    (TMP / 'b0050_nav.csv').write_text(t0, encoding='utf-8'); (TMP / 'bvol_nav.csv').write_text(t1, encoding='utf-8')
    bad = sorted(m for m in sys.modules if m.split('.')[0] in ('mtlib', 'scipy', 'statsmodels', 's19lib', 's10lib', 'stlib', 'cslib', 'run_official', 'forward_entry'))
    if bad or REFUSED:
        raise Refuse(7, 'forbidden_module_or_refused_call', ','.join(bad + REFUSED))
    env = dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, platform=plat, benchlib=str(BL), benchlib_sha256=a.benchlib_sha256,
               bench_sha256=sha256_file(__file__), sigma_star=sig, sigma_star_hex=float(sig).hex(), sigma_star_file_sha256=sha256_file(a.sigma_star_file),
               start=a.start, end=a.end, mode='ext' if a.ext else 'files', input_sha256={str(f): sha256_file(f) for f in files[3:]}, rate_last=D.rate_last,
               n_days=len(dates), replaced_functions=replaced, kept_functions=list(KEEP), argv=list(sys.argv),
               secs=round(time.time() - T0, 2), peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    (TMP / 'BENCH_ENV.json').write_text(json.dumps(env, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    if VIOL:
        raise Refuse(8, 'file_access_not_allowed', ' | '.join(sorted(set(VIOL))[:6]))
    TMP.rename(OUT)
    return hashlib.sha256((t0 + t1).encode('utf-8')).hexdigest()


T0 = time.time()


def main():
    ap = argparse.ArgumentParser()
    for k in ('--end', '--out', '--sigma-star-file', '--benchlib-sha256'):
        ap.add_argument(k, required=True)
    ap.add_argument('--start', default=BASE_DAY); ap.add_argument('--benchlib', default=str(HERE.parents[1] / 'benchmark' / 'benchlib_v14.py'))
    ap.add_argument('--ext'); ap.add_argument('--e50-file'); ap.add_argument('--td-file'); ap.add_argument('--rate-file'); ap.add_argument('--deny', action='append')
    a = ap.parse_args()
    sys.addaudithook(_audit)
    try:
        h = run(a)
    except Refuse as e:
        print('error', e.code, e.name, e.detail); sys.exit(e.code)
    except Exception as e:
        if REFUSED:
            print('error', 7, 'refused_judgement_call', ','.join(REFUSED)); sys.exit(7)
        if VIOL:
            print('error', 8, 'file_access_not_allowed', ' | '.join(sorted(set(VIOL))[:6])); sys.exit(8)
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(f'{e!r:.400}\n'); sys.exit(9)
    print('written', a.end, h)


if __name__ == '__main__':
    main()
