#!/usr/bin/env python3
"""T4（GOV_ADDENDUM_PREREG v2.2 第十一節、7.2）：各評估日的 MANIFEST_D（benchlib v1.5 延伸資料清單）產生、核對與合成演練。
MANIFEST_D 格式（BENCHMARK_SPEC v1.5 2.1）：{"version": "MIX05GOVADD_<D>", "e50": {"path","sha256"}, "trading_days": {"path","sha256"}, "halt_days": [...]}。
7.2 規定：(a) e50 版本檔 sha256＝G_D 的延伸含息檔（同一份檔，不得另做；G_D 的檔與 sha 由 T1 紀錄 T1_RECORD_<D>.json 提供）；
          (b) 延伸交易日須與引擎 IDX 在 (2026-11-20, oos_end] 逐日相同（引擎日期由 T1 紀錄 engine_idx_ext 提供）；
          (c) 經 benchlib.load_extension 全部檢查（任一不符 BenchInputError）。任一不符 → 未完成（輸入不符）（8.4）。
期限：評估日後 10 個交易日內交付（A-B1(d)）；逾期照收、記 late，不使報告免檢（期間該格「未完成（輸入不符）」）。
本工具只寫 gov_addendum/（正式）或使用者指定的合成資料夾（演練）；不改 e50_spliced.csv、trading_days.txt 原檔。

檔名（D-062 B2）：gov_addendum/MANIFEST_MIX05GOVADD_<D>_v<k>.json，k＝1, 2, …；每版只新建一次，舊版全部保留；清單內 version 欄仍為 MIX05GOVADD_<D>（7.2）。
用法：
  產生：python3 -I -B agents/mix05/tools/govadd_t4_manifest.py --build --eval-date 2027-12-31 --rev <k> --trading-days <延伸交易日版本檔> [--halt-day YYYY-MM-DD ...]
        （e50 版本檔一律取 T1 紀錄中的 G_D 延伸含息檔；k 必須＝現有最大版本＋1）
  核對：python3 -I -B agents/mix05/tools/govadd_t4_manifest.py --check --eval-date 2027-12-31 --rev <k>
  正式模式（--build／--check）須 CODE_GOVADD.sha256 相符，且 T1_RECORD_<D>.json 已 commit 並推到 origin（D-062 m5）。
  演練：python3 -I -B agents/mix05/tools/govadd_t4_manifest.py --drill <資料夾>      （合成延伸資料，日期不超過 2026-11-30；供 MON 核格式）
回傳碼：0＝通過；3＝未完成（輸入不符）；5＝拒跑。
"""
import sys
import argparse
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import govadd_common as C  # noqa: E402
import pandas as pd  # noqa: E402

MANIFEST_KEYS = {'version', 'e50', 'trading_days', 'halt_days'}


def manifest_name(E, k=1):
    return C.manifest_version_name(E, k)


def existing_revs(out, E):
    rx = C.version_regex('manifest', E)
    names = os.listdir(out.root) if out.root.is_dir() else []
    return sorted(int(rx.fullmatch(n).group(1)) for n in names if rx.fullmatch(n))


def version_of(E):
    return f'MIX05GOVADD_{E}'


def _rel(p):
    """清單內路徑：在 research/tw_stock_selection 之下者寫相對路徑（BENCH 2.1），其他寫絕對路徑。"""
    p = Path(p).resolve()
    try:
        return str(p.relative_to(C.RS.resolve()))
    except ValueError:
        return str(p)


def manifest_dict(E, e50_path, td_path, halt_days=()):
    halts = sorted(str(pd.Timestamp(h).date()) for h in halt_days)
    return {'version': version_of(E),
            'e50': {'path': _rel(e50_path), 'sha256': C.sha_file(e50_path)},
            'trading_days': {'path': _rel(td_path), 'sha256': C.sha_file(td_path)},
            'halt_days': halts}


def validate_manifest(B, manifest_path, E, t1_record, oos_end=None):
    """7.2 全部檢查。回傳 dict(ok, status, errors, info)；不丟例外（呼叫端依 status 決定）。"""
    errs, info = [], {}
    mp = Path(manifest_path)
    if not mp.is_file():
        return dict(ok=False, status=C.ST_INC_INPUT, errors=[f'MANIFEST_D 未備妥：{mp}'], info=info)
    info['manifest'] = str(mp)
    info['manifest_sha256'] = C.sha_file(mp)
    try:
        m = json.loads(mp.read_text(encoding='utf-8'))
    except ValueError as e:
        return dict(ok=False, status=C.ST_INC_INPUT, errors=[f'MANIFEST_D 不是有效 JSON：{e}'], info=info)
    if not isinstance(m, dict):
        return dict(ok=False, status=C.ST_INC_INPUT, errors=['MANIFEST_D 必須是 JSON 物件'], info=info)
    if set(m) != MANIFEST_KEYS:
        errs.append(f'MANIFEST_D 欄位須恰為 {sorted(MANIFEST_KEYS)}（7.2：e50、trading_days 版本檔路徑與 sha256，halt_days），實為 {sorted(m)}')
    if m.get('version') != version_of(E):
        errs.append(f'version＝{m.get("version")!r}，須為 {version_of(E)!r}')
    if not isinstance(m.get('halt_days'), list):
        errs.append('halt_days 必須是清單（無停牌時為空清單）')
    try:
        X = B.load_extension(mp)
        info['load_extension'] = X['info']
    except Exception as e:                       # noqa: BLE001 — benchlib 任何例外都 fail-closed
        st, msg = C.classify_bench_error(e)
        errs.append(f'benchlib.load_extension：{msg}')
        return dict(ok=False, status=C.ST_INC_INPUT, errors=errs, info=info)
    want = ((t1_record or {}).get('g_d') or {}).get('e50_sha256')
    got = (m.get('e50') or {}).get('sha256')
    if not want:
        errs.append('T1 紀錄沒有 G_D 延伸含息檔 sha（須先完成 T1）')
    elif got != want:
        errs.append(f'7.2：MANIFEST_D 的 e50 sha {str(got)[:16]}… ≠ G_D 延伸含息檔 {want[:16]}…（須為同一份檔，不得另做）')
    try:
        IDX, _, _, _ = B.load_calendar_and_e50(ext=str(mp))
    except Exception as e:                       # noqa: BLE001
        st, msg = C.classify_bench_error(e)
        errs.append(f'benchlib 日曆載入：{msg}')
        return dict(ok=False, status=C.ST_INC_INPUT, errors=errs, info=info)
    oe = pd.Timestamp(oos_end or (t1_record or {}).get('oos_end') or E)
    lo = pd.Timestamp(C.EXT_ORIG_END)
    bench = [str(d.date()) for d in IDX if lo < d <= oe]
    eng = (((t1_record or {}).get('engine_idx_ext')) or {}).get('dates')
    info.update(bench_last=str(IDX[-1].date()), oos_end=str(oe.date()), n_bench_ext=len(bench), n_engine_ext=None if eng is None else len(eng))
    if IDX[-1] < oe:
        errs.append(f'benchlib 日曆（含延伸）只到 {IDX[-1].date()}，未涵蓋 oos_end {oe.date()}')
    if eng is None:
        errs.append('T1 紀錄沒有引擎 IDX（engine_idx_ext）')
    elif bench != list(eng):
        a, b = set(bench), set(eng)
        errs.append(f'7.2／13.7：延伸交易日與引擎 IDX 在 (2026-11-20, {oe.date()}] 不同：只在 benchlib {sorted(a - b)[:5]}、只在引擎 {sorted(b - a)[:5]}')
    ok = not errs
    return dict(ok=ok, status=None if ok else C.ST_INC_INPUT, errors=errs, info=info)


def delivery_lag(B, manifest_path, E, today=None):
    """A-B1(d)：評估日後第幾個交易日交付（以清單內延伸交易日計；日曆未涵蓋今天時記 None）。只記錄，不阻擋。"""
    try:
        IDX, _, _, _ = B.load_calendar_and_e50(ext=str(manifest_path))
        td = pd.DatetimeIndex(sorted(set(IDX) | set(pd.DatetimeIndex(B.load_extension(manifest_path)['td_days']))))
    except Exception:                           # noqa: BLE001
        return dict(lag_trading_days=None, late=None)
    t = pd.Timestamp(today) if today else pd.Timestamp.now('UTC').tz_localize(None).normalize()
    if td[-1] < t:
        return dict(lag_trading_days=None, late=None, note='交易日檔未涵蓋交付日，無法計算落後日數')
    lag = int(((td > pd.Timestamp(E)) & (td <= t)).sum())
    return dict(lag_trading_days=lag, late=bool(lag > C.MANIFEST_DEADLINE_TD))


def build(out, E, td_path, halt_days, t1_record, B, rev):
    """寫 gov_addendum/MANIFEST_MIX05GOVADD_<D>_v<rev>.json（只新建；rev 須＝現有最大版本＋1），再跑全部核對。e50 版本檔取 T1 紀錄中的 G_D 延伸含息檔。"""
    rev = int(rev)
    have = existing_revs(out, E)
    if rev != (have[-1] + 1 if have else 1) or have != list(range(1, len(have) + 1)):
        raise C.Refused(f'--rev {rev} 不合法：現有版本 {have}，新版須為 {(have[-1] + 1) if have else 1}（D-062：版本序號自 1 連續、只新建）')
    gd = (t1_record or {}).get('g_d') or {}
    e50 = gd.get('e50')
    if not e50:
        raise C.Refused('T1 紀錄沒有 G_D 延伸含息檔路徑；須先完成 T1')
    e50p = Path(e50)
    e50p = e50p if e50p.is_absolute() else C.MIX5 / e50p
    m = manifest_dict(E, e50p, td_path, halt_days)
    sha = out.write_new(manifest_name(E, rev), json.dumps(m, ensure_ascii=False, indent=1) + '\n')
    v = validate_manifest(B, out.root / manifest_name(E, rev), E, t1_record)
    v['manifest_sha256'] = sha
    v['manifest_file'] = manifest_name(E, rev)
    v['delivery'] = delivery_lag(B, out.root / manifest_name(E, rev), E)
    return v


# ================================================================ 合成演練（評估日前；MON 核格式）
DRILL_END = '2026-11-30'          # 合成延伸只到 2026-11-30（不產生任何 2026-12 之後的報酬）


def _synthetic_files(B, folder, drop=None, bad_iso=False):
    """原檔逐字複製＋合成新增列（2026-11-20 之後、≤2026-11-30 的市場交易日；價格為決定性合成值，與真實市場無關）。"""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    e50_lines = B.E50_FILE.read_text(encoding='utf-8').splitlines()
    td_lines = B.TD_FILE.read_text(encoding='utf-8').splitlines()
    td = [pd.Timestamp(x.strip()) for x in td_lines if x.strip()]
    lo, hi = pd.Timestamp(C.EXT_ORIG_END), pd.Timestamp(DRILL_END)
    new_days = [d for d in td if lo < d <= hi]
    last = float(e50_lines[-1].split(',')[1])
    rows = []
    for i, d in enumerate(new_days):
        last *= 1.0 + 0.001 * ((i % 3) - 1)
        if drop is not None and d == pd.Timestamp(drop):
            continue
        ds = d.strftime('%Y/%m/%d') if (bad_iso and i == 0) else str(d.date())
        rows.append(f'{ds},{last:.10f}')
    e50 = folder / 'e50_spliced_synthetic_ext.csv'
    e50.write_text('\n'.join(e50_lines + rows) + '\n', encoding='utf-8')
    tdf = folder / 'trading_days_synthetic_ext.txt'
    tdf.write_text('\n'.join(td_lines) + '\n', encoding='utf-8')
    return e50, tdf, [str(d.date()) for d in new_days]


def drill(folder, B=None):
    """以合成延伸資料演練 benchlib v1.5 延伸檢查與 7.2 規則（正常、漏交易日、停牌明列、sha 不符、非 ISO、e50 非 G_D、引擎日曆不同、版本字串錯、未涵蓋 oos_end）。"""
    B = B or C.load_benchlib()
    folder = Path(folder)
    E = '2027-12-31'                                 # 只作 version 字串；資料日期全在 2026-11
    res = []

    def case(name, expect_ok, sub, drop=None, bad_iso=False, halt=(), tamper=None, gd_sha=None, eng_extra=None, version=None, oos_end=DRILL_END):
        d = folder / sub
        e50, td, days = _synthetic_files(B, d, drop=drop, bad_iso=bad_iso)
        m = manifest_dict(E, e50, td, halt)
        if version:
            m['version'] = version
        if tamper == 'sha':
            m['e50']['sha256'] = '0' * 64
        mp = d / manifest_name(E, 1)
        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        eng = list(days) + ([eng_extra] if eng_extra else [])
        rec = dict(g_d=dict(e50=str(e50), e50_sha256=gd_sha or C.sha_file(e50)), engine_idx_ext=dict(dates=sorted(eng)), oos_end=oos_end)
        v = validate_manifest(B, mp, E, rec, oos_end=oos_end)
        res.append(dict(case=name, expect_ok=expect_ok, ok=v['ok'], status=v['status'], errors=v['errors'], pass_=(v['ok'] == expect_ok),
                        manifest_sha256=v['info'].get('manifest_sha256')))
        return v

    case('正常（無停牌）', True, 'ok')
    case('漏交易日 2026-11-25 未列停牌', False, 'missing', drop='2026-11-25')
    case('2026-11-25 停牌並明列 halt_days', True, 'halt', drop='2026-11-25', halt=('2026-11-25',))
    case('清單 sha 不符', False, 'sha', tamper='sha')
    case('非 ISO 日期列', False, 'iso', bad_iso=True)
    case('e50 不是 G_D 的延伸含息檔', False, 'gd', gd_sha='f' * 64)
    case('引擎 IDX 多一日（日曆不一致）', False, 'eng', eng_extra='2026-11-29')
    case('version 字串錯', False, 'ver', version='MIX05GOVADD_2028-12-31')
    case('延伸未涵蓋 oos_end', False, 'cover', oos_end='2026-12-03')
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--build', action='store_true')
    g.add_argument('--check', action='store_true')
    g.add_argument('--drill', default=None)
    ap.add_argument('--eval-date', default=None)
    ap.add_argument('--trading-days', default=None)
    ap.add_argument('--halt-day', action='append', default=[])
    ap.add_argument('--rev', type=int, default=None, help='清單版本序號 k（D-062 B2；--build 時須＝現有最大版本＋1）')
    a = ap.parse_args()
    try:
        if a.drill:
            B = C.load_benchlib()
            r = drill(a.drill, B)
            print(C.dumps(r))
            sys.exit(0 if all(x['pass_'] for x in r) else 3)
        sys.exit(run_official(a.eval_date, a.rev, a.build, a.trading_days, a.halt_day))
    except C.Refused as e:
        print(f'拒跑：{e}')
        sys.exit(5)


def run_official(E, rev, do_build, trading_days, halt_days, git=None):
    if E not in C.EVAL_DATES:
        raise C.Refused(f'評估日只能是 {C.EVAL_DATES}')
    if not rev or rev < 1:
        raise C.Refused('須指定 --rev k（k ≥ 1；D-062 B2）')
    if do_build and not trading_days:
        raise C.Refused('--build 需要 --trading-days')
    out = C.OutDir(C.GOVADD, official=True)
    C.verify_code_govadd(official=True)                                       # D-062 m5
    run_utc = C.utc_now()
    try:
        git = git or C.GitRepo()
        recb, _ = C.require_committed_and_pushed(git, out.root / f'T1_RECORD_{E}.json', f'T1_RECORD_{E}.json')     # D-062 m5
        t1 = C.json_loads_strict(recb, f'T1_RECORD_{E}.json')
        B = C.load_benchlib()
        if do_build:
            v = build(out, E, trading_days, halt_days, t1, B, rev)
        else:
            v = validate_manifest(B, out.root / manifest_name(E, rev), E, t1)
    except C.Refused as e:
        C.write_refusal(out, 'T4', E, run_utc, e)
        raise
    except C.GovAddError as e:
        print(f'未完成：{e}')
        return 3
    print(C.dumps(v))
    return 0 if v['ok'] else 3


if __name__ == '__main__':
    main()
