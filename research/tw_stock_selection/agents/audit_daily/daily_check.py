#!/usr/bin/env python3
"""每日回測回歸檢查（數據稽核部）—— v2（資料組，2026-12-25；2026-12-26 換上，D-427 ④；依 agents/mon_gov07c/MON_DAILY_CHECK_SPEC.txt，commit 46d03104）。
v1 留在 git 歷史（sha256 cdfcf10e32a5…）。用法不變：python3 -I -B daily_check.py <今天 YYYY-MM-DD>

和 v1 的差別（只改「381」那一項與紀錄欄，其餘判準不動）：
  1. 已出場筆數直接讀 res['strats']['E0|W10_70']['std']['n_trades_closed']，必須是整數且等於 381，寫進 trades 欄。
     v1 是在整份結果文字裡找「381」，而結果檔本身存了 acceptance.target.n_trades_closed＝381，所以永遠找得到，等於沒有作用。
  2. 同時核 n_trades_all＝389，寫進新欄 trades_all。
  3. 全期年化寫進新欄 official_full_cagr（基準 34.46）。
  4. 基準值集中在檔頭 EXPECT；以後改版只改這裡，並註明決策編號。
  5. 任何一個鍵讀不到：判 FAIL，備註寫缺哪個鍵；不用 '?' 帶過，也不讓程式中途死掉而沒寫紀錄（整段包在 try 裡，例外也寫一列 FAIL）。
  6. 備註逐項寫哪個數字不符、期望多少、實際多少。
不動：逐日淨值差必須是 0；三個說明欄（N、reduce_info、exright_info）不同仍視為通過；正式管線與網站檔不碰。
log.csv：舊列不改寫；新欄 trades_all、official_full_cagr 加在最後。表頭若還是舊的，先只改寫第一行表頭再附加新列，以免錯位。
判斷抽成 judge(res, ref, nav_site, nav_new)，可用假資料測試（test_daily_check_v2.py）。"""
import sys, json, subprocess, time, re, csv, shutil
from pathlib import Path

# ---- 基準值（2026-11-21 起：正式管線多開減資復牌修正與 0050 官方含息序列；改版前 48.76／34.40／46.40，見 official_nav/run_official_v1_pre_reduce.py）
EXPECT = {
    'cagr_since2019_pct': 48.86,   # std.cagr_since2019 ×100，四捨五入到小數 2 位
    'cagr_full_pct': 34.46,        # std.cagr_full
    'paths_median_pct': 46.42,     # paths_summary.cagr19_median
    'n_trades_closed': 381,        # std.n_trades_closed（整數）
    'n_trades_all': 389,           # std.n_trades_all（整數）
}
STRAT = 'E0|W10_70'
INFO_KEYS = {'N', 'reduce_info', 'exright_info'}   # 產品擁有者 2026-12-01（N）、2026-12-05（reduce_info／exright_info）決定：不同視為通過
FIELDS = ['date', 'official_2019_cagr', 'trades', 'nav_diff_max', 'paths_median', 'site_total_ok', 'exright_ok', 'last_day',
          'result', 'note', 'trades_all', 'official_full_cagr']


def _strip(o):                                  # 去掉執行時間、記憶體等每次會變的欄位（同 v1）
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if not re.search(r'sec|rss|time|elapsed|clock|peak_mb|exright_info', k, re.I)}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def _get(d, path, missing):
    cur = d
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            missing.append('.'.join(path)); return None
        cur = cur[k]
    return cur


def judge(res, ref, nav_site, nav_new):
    """res／ref：新跑與存檔的 res_official.json（dict）；nav_site／nav_new：pandas DataFrame。回傳 (欄位 dict, ok, 備註 list)。"""
    import pandas as pd
    f = dict(official_2019_cagr='', trades='', nav_diff_max='', paths_median='', trades_all='', official_full_cagr='')
    note, ok = [], True
    # 逐日淨值（MON_DAILY_CHECK_V2_REVIEW 必改 2：空值位置、非數字欄、沒有數字欄都要核；v1 會跳過空值）
    same_shape = nav_site.shape == nav_new.shape and list(nav_site.columns) == list(nav_new.columns)
    dmax = float('nan')
    if same_shape:
        num = [c for c in nav_site.columns if pd.api.types.is_numeric_dtype(nav_site[c]) and pd.api.types.is_numeric_dtype(nav_new[c])]
        oth = [c for c in nav_site.columns if c not in num]
        if not num:
            note.append('淨值檔沒有數字欄'); ok = False
        else:
            na_a, na_b = nav_site[num].isna().to_numpy(), nav_new[num].isna().to_numpy()
            if (na_a != na_b).any():
                note.append('淨值空值位置不同（%d 格）' % int((na_a != na_b).sum())); ok = False
            dmax = float((nav_site[num] - nav_new[num]).abs().max().max())
            if dmax != dmax: dmax = 0.0 if na_a.all() else dmax      # 全部是空值時 max 為 NaN；已由上一條判 FAIL
            if dmax != 0:
                note.append('逐日淨值差 %s（期望 0）' % dmax); ok = False
        for c in oth:
            a_c, b_c = nav_site[c].astype(object).where(nav_site[c].notna(), None), nav_new[c].astype(object).where(nav_new[c].notna(), None)
            bad = int((a_c.to_numpy() != b_c.to_numpy()).sum())
            if bad:
                note.append('非數字欄 %s 有 %d 列不同' % (c, bad)); ok = False
    else:
        note.append('淨值檔形狀不同'); ok = False
    f['nav_diff_max'] = dmax
    # 四項數字＋總筆數：逐鍵讀，缺鍵判 FAIL
    missing = []
    base = ['strats', STRAT]
    c19 = _get(res, base + ['std', 'cagr_since2019'], missing)
    cfull = _get(res, base + ['std', 'cagr_full'], missing)
    pmed = _get(res, base + ['paths_summary', 'cagr19_median'], missing)
    ntc = _get(res, base + ['std', 'n_trades_closed'], missing)
    nta = _get(res, base + ['std', 'n_trades_all'], missing)
    if missing:
        note.append('缺鍵：' + ','.join(missing)); ok = False

    def pct(name, v, field):
        nonlocal ok
        if v is None: return
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            note.append('%s 不是數字（%r）' % (name, v)); ok = False; return
        got = round(v * 100, 2); f[field] = got
        if got != EXPECT[name]:
            note.append('%s 不符：期望 %.2f，實際 %.2f' % (name, EXPECT[name], got)); ok = False

    def cnt(name, v, field):
        nonlocal ok
        if v is None: return
        f[field] = v
        if not isinstance(v, int) or isinstance(v, bool):
            note.append('%s 不是整數（%r）' % (name, v)); ok = False
        elif v != EXPECT[name]:
            note.append('%s 不符：期望 %d，實際 %d' % (name, EXPECT[name], v)); ok = False

    pct('cagr_since2019_pct', c19, 'official_2019_cagr')
    pct('cagr_full_pct', cfull, 'official_full_cagr')
    pct('paths_median_pct', pmed, 'paths_median')
    cnt('n_trades_closed', ntc, 'trades')
    cnt('n_trades_all', nta, 'trades_all')
    # 結果檔其餘內容與存檔相同（同 v1）
    note.insert(0, '除權息封存到 %s' % (res.get('exright_info') or {}).get('twt49u_last'))
    a_, b_ = _strip(res), _strip(ref)
    if a_ != b_:
        diff_keys = {k for k in set(a_) | set(b_) if a_.get(k) != b_.get(k)}
        note.append('不同的頂層鍵：' + ','.join(sorted(diff_keys)))
        if diff_keys <= INFO_KEYS:
            if diff_keys - {'N'}: note.append('封存說明欄不同（產品擁有者 2026-12-05 決定視為通過；數字與逐日淨值相同）')
            note.append('只有 N 不同（產品擁有者 2026-12-01 決定視為通過）')
        else:
            note.append('res_official.json 與存檔不同'); ok = False
    return f, ok, note


def site_checks(site_dir):
    st = json.loads((site_dir / 'data' / 'status.json').read_text(encoding='utf-8'))['rows'][0]
    lv = json.loads((site_dir / 'data' / 'live.json').read_text(encoding='utf-8'))['rows'][-1]
    warn = [v for k, v in st.items() if '除權息警告' in k]
    return dict(site_total_ok=int(st['目前總資產'] == lv['策略']), last_day=st['資料最後一天'],
                exright_ok='' if not warn else int(str(warn[0]) in ('False', 'false', '無', '')))


def append_log(log, row):
    """舊列不改寫（位元組原樣保留，含 CRLF）；表頭是舊的就只換第一行表頭（新欄在最後），再附加。"""
    if log.exists():
        raw = log.read_bytes()
        i = raw.find(b'\n')
        first = raw if i < 0 else raw[:i]
        eol = b'\r\n' if first.endswith(b'\r') else b'\n'
        head = next(csv.reader([first.rstrip(b'\r').decode('utf-8')]))
        if head != FIELDS:
            if head != FIELDS[:len(head)]:
                raise SystemExit('log.csv 表頭和預期不同，拒寫：%s' % head)
            rest = b'' if i < 0 else raw[i + 1:]
            log.write_bytes(','.join(FIELDS).encode('utf-8') + eol + rest)
        new = False
    else:
        new = True
    with open(log, 'a', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new: w.writeheader()
        w.writerow(row)


TRIAL = False       # 試跑時設 True，備註前加「v2 試跑」；2026-12-26 換上正式檔時改為 False


def main():
    HERE = Path(__file__).resolve().parent
    AG = HERE.parent
    SITE = Path('/home/user/-/xq_scripts/site')
    TMP = Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/audit_daily')
    today = sys.argv[1]
    row = {k: '' for k in FIELDS}; row.update(date=today, result='FAIL')
    note, ok, secs = [], False, 0
    try:
        import pandas as pd                      # MON 必改 3：放進 try，套件不見時也會留下一列 FAIL
        TMP.mkdir(parents=True, exist_ok=True); (TMP / 'site').mkdir(exist_ok=True); (TMP / 'out').mkdir(exist_ok=True)
        src = (AG / 'official_nav' / 'run_official.py').read_text(encoding='utf-8')
        src = src.replace("HERE = Path(__file__).resolve().parent", f"HERE = Path({str(AG / 'official_nav')!r})")
        src = src.replace("SITE = Path('/home/user/-/xq_scripts/site')", f"SITE = Path({str(TMP / 'site')!r})")
        src = src.replace("OUT = HERE / 'out'; OUT.mkdir(exist_ok=True)", f"OUT = Path({str(TMP / 'out')!r})")
        assert str(TMP / 'site') in src and str(TMP / 'out') in src
        for f in SITE.glob('navs_*.csv.gz'):
            if f.name != 'navs_official.csv.gz':
                shutil.copy(f, TMP / 'site' / f.name)
        (TMP / 'run_copy.py').write_text(src, encoding='utf-8')
        t0 = time.time()
        r = subprocess.run([sys.executable, '-I', '-B', str(TMP / 'run_copy.py')], capture_output=True, text=True,
                           env={'GIT_NO_LAZY_FETCH': '1', 'PATH': '/usr/bin:/bin:/usr/local/bin', 'HOME': '/root'})
        secs = round(time.time() - t0)
        if r.returncode != 0:
            note.append('run_official rc=%d %s' % (r.returncode, (r.stderr or r.stdout)[-300:].replace('\n', ' ')))
        else:
            res = json.loads((TMP / 'out' / 'res_official.json').read_text(encoding='utf-8'))
            ref = json.loads((AG / 'official_nav' / 'out' / 'res_official.json').read_text(encoding='utf-8'))
            a = pd.read_csv(SITE / 'navs_official.csv.gz'); b = pd.read_csv(TMP / 'site' / 'navs_official.csv.gz')
            fields, ok, n2 = judge(res, ref, a, b)
            row.update(fields); note += n2
        sc = site_checks(SITE); row.update(sc)
        if not sc['site_total_ok']: ok = False; note.append('status 總資產≠live 最後一筆')
    except Exception as e:                       # 任何例外都寫一列 FAIL，不讓紀錄消失
        ok = False; note.append('檢查程式例外：%s: %s' % (type(e).__name__, str(e)[:200].replace('\n', ' ')))
    row['result'] = 'PASS' if ok else 'FAIL'
    row['note'] = ('v2 試跑 ' if TRIAL else '') + ('%ds ' % secs) + '；'.join(note)
    append_log(HERE / 'log.csv', row)
    print(json.dumps(row, ensure_ascii=False))
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == '__main__':
    main()
