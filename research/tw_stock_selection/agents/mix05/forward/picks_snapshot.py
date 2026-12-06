#!/usr/bin/env python3
"""MIX-05 季選股名單當期留存（FWD-01；實作 PREREG 八-4「選股名單由凍結規則在延伸面板上產生並寫入 forward/picks_<訊號日>.csv」）。
規則不變：名單＝凍結分數 mix04lib_copy.sel_scores(MX.prepare(D))（MIX-02 凍結格 P_TMVG_L200_M52_N10Q）在季底訊號日的前 10 名，
排序方式與 forward_eval.evaluate() 的 picks 完全相同（分數有限者依分數由高到低、穩定排序）。實際成交另受漲跌停／無開盤影響（引擎處理）。
程序：
  - 訊號日必須是 3、6、9、12 月的證交所最後交易日（市場層級日曆確認，須日曆已有下月日期或為月底最後日曆日；不接受人工假設），且 ≥ 2026-12-31。
  - 只用 ≤ 訊號日的資料：載入層 END＝訊號月最後一個日曆日＋1 日（訊號月完整納入、之後月份不產生訊號）；面板必須含訊號日，
    且訊號日前 300 個交易日的面板日期與市場日曆逐日相同。
  - 真實資料須有 acceptance_check 對同一組輸入檔 sha 的 PASS 紀錄。程式與依賴 sha 須與 CODE_v2.sha256 相符。
  - 只追加：picks_<訊號日>.csv 第一次寫 version 1；之後重跑結果相同 → 不寫；不同（資料修正）→ 追加 version n+1（rc 3），舊列不動。
    每次執行（含被拒）追加 picks_ledger.csv（產生時間、檔案 sha、與訊號日相隔天數）。名單產生時間晚於執行日須揭露（PREREG 六-2）。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/picks_snapshot.py --real --signal-date 2026-12-31 --panel-cache <延伸面板快取> --e50 <延伸含息檔> --acceptance <acceptance JSON>
回傳碼：0＝已寫或已存在且相同；3＝與既有版本不同（已追加新版本）；5＝拒絕（未寫）。"""
import sys, json, argparse
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path(__file__).resolve().parent if Path(__file__).resolve().parent.name == 'forward' else Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
sys.path.insert(0, str(FWD))
sys.path.insert(0, str(FWD.parent))
import fwdv2lib as F  # noqa: E402
import loader_v2 as LD  # noqa: E402
M = LD.M; L = LD.L; MX = LD.MX

COLS = ['version', 'generated_utc', 'signal_date', 'rank', 'code', 'score', 'n_scored', 'data_last_date', 'lag_days', 'inputs_sha256',
        'calendar_sha256', 'code_v2_sha256', 'script_sha256', 'mode', 'note']
LEDGER_COLS = ['run_utc', 'signal_date', 'mode', 'status', 'version', 'reason', 'file', 'file_sha256_after', 'inputs_sha256']
N_PICK = 10


def compute_picks(D, s):
    """凍結分數在訊號日 s 的前 10 名（與 forward_eval.evaluate 的 picks 同式）。"""
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    IDX = D['IDX']
    ks = [k for k, t in enumerate(P['S']) if IDX[t] == s]
    if not ks:
        raise F.Refused(f'{s.date()} 不在凍結訊號日序列（面板月份未完整或 END 設定錯）')
    sc = SC[ks[0]]; ok = np.isfinite(sc)
    order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')][:N_PICK]
    return [dict(rank=i + 1, code=str(D['COLS'][j]), score=float(sc[j])) for i, j in enumerate(order)], int(ok.sum())


def check_signal(cal, s, D=None):
    per = s.to_period('M')
    if per.month not in (3, 6, 9, 12):
        raise F.Refused(f'{s.date()} 不是季底月份')
    d, conf, why = F.month_last_trading_day(cal, per, assume_last=False)
    if d is None or d != s:
        raise F.Refused(f'{s.date()} 不是市場日曆確認的 {per} 最後交易日（{why or d.date()}）')
    if D is not None:
        IDX = D['IDX']
        if s not in IDX:
            raise F.Refused(f'面板不含訊號日 {s.date()}（面板最後一日 {IDX[-1].date()}）')
        c = cal['dates'][cal['dates'] <= s][-300:]
        a = IDX[(IDX >= c[0]) & (IDX <= s)]
        if not a.equals(c):
            raise F.Refused(f'面板日期與市場日曆在訊號日前 300 日不同：面板缺 {[str(x.date()) for x in c.difference(a)][:5]}、多 {[str(x.date()) for x in a.difference(c)][:5]}')
    return conf


def write_snapshot(picks, n_scored, s, out, meta, mode):
    """只追加。回傳 (rc, version, 說明)。"""
    p = Path(out) / f'picks_{s.date()}.csv'
    rows = F.read_rows(p)
    now = meta['run_utc']
    if rows:
        vmax = max(int(r['version']) for r in rows)
        last = [(int(r['rank']), r['code'], f"{float(r['score']):.10g}") for r in rows if int(r['version']) == vmax]
        new = [(x['rank'], x['code'], f"{x['score']:.10g}") for x in picks]
        if last == new:
            return 0, vmax, f'與既有第 {vmax} 版相同，不寫'
        ver, rc, note = vmax + 1, 3, f'與第 {vmax} 版不同（資料修正或面板改版）；舊版不動'
    else:
        ver, rc, note = 1, 0, '當期第一版'
    lag = (pd.Timestamp(now.replace('Z', '')).normalize() - s).days
    for x in picks:
        F.append_row(p, COLS, dict(version=ver, generated_utc=now, signal_date=str(s.date()), rank=x['rank'], code=x['code'], score=repr(x['score']),
                                   n_scored=n_scored, data_last_date=meta['data_last_date'], lag_days=lag, inputs_sha256=meta['inputs_sha256'],
                                   calendar_sha256=meta['calendar_sha256'], code_v2_sha256=meta['code_v2_sha256'], script_sha256=meta['script_sha256'],
                                   mode=mode, note=note))
    return rc, ver, note


def run(mode, signal_date, out, calendar=None, panel_cache=None, e50=None, acceptance=None, code_file=None, D=None, now_utc=None):
    s = pd.Timestamp(signal_date)
    out = Path(out)
    official = F.same_path(out, F.FWD)
    led = dict(run_utc=now_utc or F.utc_now(), signal_date=str(s.date()), mode=mode)
    if official and (mode != 'real' or calendar is not None or code_file is not None or D is not None or now_utc is not None):
        print(f'[{s.date()}] 拒絕：正式輸出資料夾 forward/ 只接受 --real、預設日曆與預設 CODE_v2（未寫任何檔）')
        return 5
    try:
        shas = F.verify_code(__file__, F.DEPS_ENGINE, code_file or F.CODE_V2)
        if mode == 'real' and s < M.FWD_START:
            raise F.Refused(f'訊號日 {s.date()} 早於前推起點 {M.FWD_START.date()}')
        end = s.to_period('M').end_time.normalize() + pd.Timedelta(days=1)
        if mode == 'synthetic':
            cal = F.load_calendar(calendar) if calendar else F._cal_from_list(list(pd.bdate_range('2007-01-02', '2026-10-22')), 'synthetic bdate 2007-01-02～2026-10-22')
            check_signal(cal, s)
            if D is None:
                MX.END = MX.SL.END = pd.Timestamp('2026-10-22')      # 合成資料一律先產生到 2026-10-22 再截斷（各次呼叫資料相同）
                D = L.make_synth()
            D = F.truncate_synth(D, end)
            MX.END = MX.SL.END = end
            inputs = {'synthetic': 'make_synth'}
        else:
            cal = F.load_calendar(calendar)
            check_signal(cal, s)
            files = LD.input_files(panel_cache, e50)
            inputs = {k: F.sha(v) for k, v in files.items()}
            acc = json.load(open(acceptance, encoding='utf-8')) if acceptance and Path(acceptance).exists() else None
            if not acc or acc.get('status') != 'PASS' or acc.get('inputs_sha256') != inputs:
                raise F.Refused('沒有對同一組輸入檔 sha 的 acceptance_check PASS 紀錄，拒絕')
            last, _ = LD.panel_last_date(panel_cache)
            D, _ = LD.load(panel_cache, e50, end=min(end, last))
            MX.END = MX.SL.END = end
        led['inputs_sha256'] = json.dumps(inputs, sort_keys=True)
        check_signal(cal, s, D)
        picks, n_scored = compute_picks(D, s)
        if len(picks) < N_PICK:
            raise F.Refused(f'有分數的股票只有 {n_scored} 檔，不足 {N_PICK}')
    except (F.Refused, F.DataError) as e:
        print(f'[{s.date()}] 拒絕：{e}')
        F.append_row(out / 'picks_ledger.csv', LEDGER_COLS, dict(led, status='refused', reason=str(e)))
        return 5
    meta = dict(run_utc=led['run_utc'], data_last_date=str(D['IDX'][-1].date()), inputs_sha256=led['inputs_sha256'], calendar_sha256=cal['sha'],
                code_v2_sha256=shas['code_v2_sha256'], script_sha256=shas['script_sha256'])
    rc, ver, note = write_snapshot(picks, n_scored, s, out, meta, mode)
    p = out / f'picks_{s.date()}.csv'
    F.append_row(out / 'picks_ledger.csv', LEDGER_COLS, dict(led, status={0: 'written_or_same', 3: 'new_version'}[rc], version=ver, reason=note,
                                                            file=str(p), file_sha256_after=F.sha(p)))
    print(f"[{s.date()}] 名單（第 {ver} 版；{note}）：" + '、'.join(f"{x['rank']}.{x['code']}" for x in picks))
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--real', action='store_true')
    g.add_argument('--synthetic', action='store_true')
    ap.add_argument('--signal-date', required=True)
    ap.add_argument('--out-dir', default=str(F.FWD))
    ap.add_argument('--calendar', default=None)
    ap.add_argument('--panel-cache', default=None)
    ap.add_argument('--e50', default=None)
    ap.add_argument('--acceptance', default=None)
    ap.add_argument('--code-file', default=None)
    a = ap.parse_args()
    sys.exit(run('real' if a.real else 'synthetic', a.signal_date, a.out_dir, a.calendar, a.panel_cache, a.e50, a.acceptance, a.code_file))


if __name__ == '__main__':
    main()
