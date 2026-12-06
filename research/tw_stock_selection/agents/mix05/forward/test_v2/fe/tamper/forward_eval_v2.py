#!/usr/bin/env python3
"""MIX-05 前推評估 v2（FWD-01；forward_eval.py 原檔不改，本檔 import 其 evaluate() 原樣計算）。判定規則（E1～E3、K1～K4、兩格擇一）完全不變，只補程序：
  1. 延期鎖定（PREREG 六-3「一旦在某評估日可評估，該日判定即為最終」）：
     評估日依序 2027-12-31（中期，只描述）→ 2028-12-31（主評估）→ 2029-12-31 → 2030-12-31（最終）。
     - 前一評估日的 v2 JSON 不存在、或其 sha 與 ledger 登記不符 → 拒跑後面的評估日（中期也必須先跑；中期窗末固定，晚跑結果相同）。
     - 前一評估日已定案（通過／不通過）的格：沿用原判定、不重算、不寫新數字；只有「無法評估」的格才在延期日重算。
     - 兩格都已定案 → 拒跑之後的評估日。
  2. 只跑一次：forward_eval_v2_ledger.csv（只追加）已有該評估日 written 紀錄、或 JSON 已存在 → 拒跑（刪 JSON 也不能重跑）。
     每次執行（含被拒）都追加一列 ledger（run_utc、狀態、原因、輸出 sha、輸入 sha）。輸出 JSON 只新建不覆寫。
  3. 窗末鎖定：窗末＝該年證交所最後交易日（fwdv2lib 市場層級日曆確認：日曆須已有下一年日期或含 12-31；不用 0050 日期）；
     資料結束日一律＝該日（載入層 END＝窗末，無操作彈性）；面板在 [2026-12-31, 窗末] 的日期必須與日曆逐日相同，否則拒跑。
  4. 真實資料一律經 loader_v2（只換路徑）載入，且須有 acceptance_check.py 對「同一組輸入檔 sha」的 PASS 紀錄，否則拒跑。
  5. 程式與依賴 sha 須與 forward/CODE_v2.sha256 相符，否則拒跑。
  6. 附註（不改判定）：E2 後半條（至少 1 個月底非多頭）實質失效、E3 為條件化評估，JSON 內寫明並分列 E2 兩半。
  7. 名單核對：評估 JSON 的季名單與 picks_<訊號日>.csv（當期留存的第 1 版）逐檔核對。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/forward_eval_v2.py --real --eval-date 2028-12-31 --panel-cache <延伸面板快取> --e50 <延伸含息檔> --acceptance <acceptance JSON>
  python3 -I -B -W ignore forward/forward_eval_v2.py --synthetic --eval-date 2023-12-31 --out-dir <測試資料夾>   （合成：評估年 2022～2025、起點 2021-12-31）
回傳碼：0＝已寫；5＝拒跑（未寫 JSON，ledger 已記）。"""
import sys, json, argparse
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path(__file__).resolve().parent if Path(__file__).resolve().parent.name == 'forward' else Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
sys.path.insert(0, str(FWD))
sys.path.insert(0, str(FWD.parent))
import fwdv2lib as F  # noqa: E402
import forward_eval as FE0  # noqa: E402  （凍結 evaluate，原樣呼叫）
import loader_v2 as LD  # noqa: E402
M = FE0.M; L = FE0.L; MX = FE0.MX

REAL_YEARS = (2027, 2028, 2029, 2030)            # 中期、主評估、延長 1、延長 2（最終）
SYN_YEARS = (2022, 2023, 2024, 2025)              # 合成測試用（起點 2021-12-31）
LEDGER_COLS = ['run_utc', 'eval_key', 'mode', 'status', 'reason', 'window_end', 'json_file', 'json_sha256', 'prev_json_sha256',
               'calendar_sha256', 'inputs_sha256', 'code_v2_sha256', 'script_sha256']
CELLS2 = ('M3', 'M4')
SETTLED = ('通過', '不通過')
NOTE_E = ('附註（FWD-01，不改判定）：E2 後半條「F 內至少 1 個月底判斷為非多頭」在前推以非多頭開始時第一個月即成立，實質失效，'
          '可評估實際只靠「切換 ≥3 次」與 E1、E3；E3 為條件化評估——結論須寫成「在 0050 出現 ≥15% 回撤的前推期內」。')


def keys_for(mode):
    yrs = SYN_YEARS if mode == 'synthetic' else REAL_YEARS
    return [f'{y}-12-31' for y in yrs], pd.Timestamp(f'{yrs[0] - 1}-12-31')


def ledger_path(out):
    return Path(out) / 'forward_eval_v2_ledger.csv'


def json_path(out, key):
    return Path(out) / f'forward_eval_v2_{key}.json'


def log_ledger(out, row):
    F.append_row(ledger_path(out), LEDGER_COLS, row)


def chain_check(out, key, keys):
    """回傳 (前一 JSON 內容 or None, 前一 JSON sha, 待評估格 list)；不符 → Refused。"""
    rows = F.read_rows(ledger_path(out))
    if any(r['eval_key'] == key and r['status'] == 'written' for r in rows) or json_path(out, key).exists():
        raise F.Refused(f'評估日 {key} 已執行過（ledger 有 written 紀錄或 JSON 已存在）；每個評估日只跑一次，刪檔也不得重跑')
    i = keys.index(key)
    if i == 0:
        return None, '', list(CELLS2)
    pk = keys[i - 1]
    pj = json_path(out, pk)
    rec = [r for r in rows if r['eval_key'] == pk and r['status'] == 'written']
    if not pj.exists() or not rec:
        raise F.Refused(f'前一評估日 {pk} 的 v2 JSON 或 ledger 紀錄不存在，拒跑 {key}（須依序執行）')
    psha = F.sha(pj)
    if psha != rec[-1]['json_sha256']:
        raise F.Refused(f'前一評估日 {pk} 的 JSON sha {psha[:16]}… 與 ledger 登記 {rec[-1]["json_sha256"][:16]}… 不符（檔案被改過），拒跑')
    prev = json.load(open(pj, encoding='utf-8'))
    if i == 1:
        return prev, psha, list(CELLS2)
    pending = [c for c in CELLS2 if prev['final'][c]['status'] == 'pending']
    if not pending:
        raise F.Refused(f'{pk} 時 M3、M4 都已定案（{ {c: prev["final"][c]["verdict"] for c in CELLS2} }），不得再評估')
    return prev, psha, pending


def check_window(D, cal, start, tE):
    IDX = D['IDX']
    if start not in IDX:
        raise F.Refused(f'起點 {start.date()} 不在面板日曆')
    if tE not in IDX or IDX[-1] != tE:
        raise F.Refused(f'面板最後一日 {IDX[-1].date()} ≠ 窗末 {tE.date()}（載入層 END 必須＝窗末且面板含該日）')
    a = IDX[(IDX >= start) & (IDX <= tE)]
    b = cal['dates'][(cal['dates'] >= start) & (cal['dates'] <= tE)]
    if not a.equals(b):
        raise F.Refused(f'面板日期與市場日曆在 [{start.date()}, {tE.date()}] 不同：面板缺 {[str(x.date()) for x in b.difference(a)][:5]}、多 {[str(x.date()) for x in a.difference(b)][:5]}')


def picks_audit(picks, pdir):
    out = {}
    for sd, lst in picks.items():
        p = Path(pdir) / f'picks_{sd}.csv'
        if not p.exists():
            out[sd] = dict(status='沒有當期留存檔', file=str(p)); continue
        rows = F.read_rows(p)
        v1 = [r for r in rows if r['version'] == '1']
        a = [(int(r['rank']), r['code']) for r in v1]
        b = [(x['rank'], x['code']) for x in lst]
        nv = len(set(r['version'] for r in rows))
        out[sd] = dict(status='相同' if a == b else '不同', n_versions=nv, file_sha256=F.sha(p),
                       snapshot_generated_utc=v1[0]['generated_utc'] if v1 else '',
                       only_in_snapshot=sorted(set(c for _, c in a) - set(c for _, c in b)), only_in_eval=sorted(set(c for _, c in b) - set(c for _, c in a)))
    return out


def finalize(R, key, keys, prev, pending):
    """依鎖定規則產生最終判定。已定案格沿用前一 JSON（不重算）；待評估格用本次 evaluate；最終日仍無法評估 → 未能驗證。"""
    i = keys.index(key)
    final = {}
    for c in CELLS2:
        if i == 0:
            final[c] = dict(status='interim', verdict='中期檢視：只描述，不判定', settled_on='')
        elif c not in pending:
            pf = prev['final'][c]
            final[c] = dict(status='settled', verdict=pf['verdict'], settled_on=pf['settled_on'], locked_from=keys[i - 1])
        else:
            v = R['cells'][c]['verdict']
            if v in SETTLED:
                final[c] = dict(status='settled', verdict=v, settled_on=key)
            elif i == len(keys) - 1:
                final[c] = dict(status='closed_unverified', verdict='未能驗證（結案，不宣稱有效）', settled_on=key)
            else:
                final[c] = dict(status='pending', verdict='無法評估（延至 ' + keys[i + 1] + '）', settled_on='')
    if i == 0:
        overall = '中期檢視：只描述，不判定、不對外發布'
    elif any(final[c]['status'] == 'pending' for c in CELLS2):
        overall = '暫定（' + '、'.join(f'{c} {final[c]["verdict"]}' for c in CELLS2) + '）；整體待延期格定案後合併'
    else:
        n_pass = sum(final[c]['verdict'] == '通過' for c in CELLS2)
        n_unv = sum(final[c]['status'] == 'closed_unverified' for c in CELLS2)
        overall = '成立' if n_pass == 2 else ('部分成立' if n_pass == 1 else ('未能驗證（不宣稱有效）' if n_unv == 2 else '不成立'))
        if n_unv == 1:
            overall += '（另一格未能驗證）'
    return final, overall


def run(mode, key, out, calendar=None, panel_cache=None, e50=None, acceptance=None, code_file=None, synth_end=None, synth_seed=5, D_synth=None):
    """D_synth：只限合成測試（測試程式直接傳入合成資料；正式資料夾一律拒絕）。"""
    out = Path(out)
    keys, start = keys_for(mode)
    official = F.same_path(out, F.FWD)
    base = dict(run_utc=F.utc_now(), eval_key=key, mode=mode)
    if official and (mode != 'real' or calendar is not None or code_file is not None or synth_end is not None or D_synth is not None):
        print(f'[{key}] 拒跑：正式輸出資料夾 forward/ 只接受 --real、預設日曆與預設 CODE_v2（未寫任何檔）')
        return 5
    try:
        if key not in keys:
            raise F.Refused(f'評估日只能是 {keys}')
        shas = F.verify_code(__file__, F.DEPS_ENGINE + ['forward/picks_snapshot.py', 'forward/acceptance_check.py'], code_file or F.CODE_V2)
        base.update(code_v2_sha256=shas['code_v2_sha256'], script_sha256=shas['script_sha256'])
        prev, psha, pending = chain_check(out, key, keys)
        base['prev_json_sha256'] = psha
        year = int(key[:4])
        if mode == 'synthetic':
            cal = F.load_calendar(calendar) if calendar else F._cal_from_list(list(pd.bdate_range('2007-01-02', '2026-10-22')), 'synthetic bdate 2007-01-02～2026-10-22')
            tE, why = F.year_last_trading_day(cal, year)
            if tE is None:
                raise F.Refused(f'無法以日曆確認 {year} 年最後交易日：{why}')
            dend = pd.Timestamp(synth_end) if synth_end else pd.Timestamp('2026-10-22')
            if dend < tE:
                raise F.Refused(f'資料最後一日 {dend.date()} 早於 {year} 年證交所最後交易日 {tE.date()}，拒跑')
            custom = D_synth is not None
            if D_synth is None:
                MX.END = MX.SL.END = pd.Timestamp('2026-10-22')      # 合成資料一律先產生到 2026-10-22 再截斷（各評估日資料相同）
                D_synth = L.make_synth(seed=synth_seed)
            D = F.truncate_synth(D_synth, tE)     # 合成資料截到窗末（等同載入層 END＝窗末）
            MX.END = MX.SL.END = tE
            inputs = {'synthetic_seed': str(synth_seed) if custom is False else 'custom D（測試程式傳入）', 'synthetic_end': str(tE.date())}
        else:
            cal = F.load_calendar(calendar)
            tE, why = F.year_last_trading_day(cal, year)
            if tE is None:
                raise F.Refused(f'無法以市場日曆確認 {year} 年證交所最後交易日：{why}（須等日曆出現 {year + 1} 年第一個交易日）')
            files = LD.input_files(panel_cache, e50)
            inputs = {k: F.sha(v) for k, v in files.items()}
            acc = json.load(open(acceptance, encoding='utf-8')) if acceptance and Path(acceptance).exists() else None
            if not acc or acc.get('status') != 'PASS' or acc.get('inputs_sha256') != inputs:
                raise F.Refused('沒有對同一組輸入檔（面板快取三檔＋含息檔 sha）的 acceptance_check PASS 紀錄，拒跑')
            last, _ = LD.panel_last_date(panel_cache)
            if last < tE:
                raise F.Refused(f'延伸面板最後一日 {last.date()} 早於 {year} 年證交所最後交易日 {tE.date()}，拒跑')
            D, _ = LD.load(panel_cache, e50, end=tE)
        base.update(calendar_sha256=cal['sha'], inputs_sha256=json.dumps(inputs, sort_keys=True), window_end=str(tE.date()))
        check_window(D, cal, start, tE)
        R = FE0.evaluate(D, tE, start=start, tracker=str(out / 'forward_tracker.csv') if mode == 'synthetic' else str(F.OFFICIAL_TRACKER),
                         interim=(keys.index(key) == 0))
        if R['window']['end'] != str(tE.date()):
            raise F.Refused(f'窗末 {R["window"]["end"]} ≠ {tE.date()}')
    except (F.Refused, F.DataError, ValueError) as e:
        print(f'[{key}] 拒跑：{e}')
        try:
            log_ledger(out, dict(base, status='refused', reason=str(e)))
        except F.Refused as e2:
            print(f'  （ledger 也拒寫：{e2}）')
        return 5
    final, overall = finalize(R, key, keys, prev, pending)
    for c in CELLS2:
        if final[c]['status'] == 'settled' and final[c].get('locked_from'):
            R['cells'][c] = dict(locked=True, note=f'已於 {final[c]["settled_on"]} 定案，本評估日不重算、不寫新數字')
        else:
            E = R['cells'][c]['evaluable']
            R['cells'][c]['E2_parts'] = dict(switch_ge3=bool(R['cells'][c]['n_switch'] >= 3), nonbull_ge1=bool(R['n_nonbull_decisions'] >= 1), E2=E['E2'])
    R['overall_v1_function'] = R.pop('overall')
    tk = F.read_rows(out / 'forward_tracker.csv' if mode == 'synthetic' else F.OFFICIAL_TRACKER)
    R['tracker_v2_issues'] = [dict(row_type=r['row_type'], decision_month=r.get('decision_month', ''), note=r['note']) for r in tk
                              if r['row_type'] in ('mismatch', 'mismatch_exec') and r.get('counted') == 'True']
    R.update(final=final, overall=overall, eval_key=key, window_end_rule='該年證交所最後交易日（市場層級日曆確認）',
             calendar=dict(src=cal['src'], sha256=cal['sha'], last=cal['last']), inputs_sha256=inputs, code=shas, prev_json_sha256=psha,
             notes=[NOTE_E, '中期檢視結果不對外發布（只存 forward/）。' if keys.index(key) == 0 else '',
                    'C_SEL 為對照、不判定。'], picks_audit=picks_audit(R['picks'], out), mode=mode, run_utc=base['run_utc'])
    fn = json_path(out, key)
    out.mkdir(parents=True, exist_ok=True)
    with open(fn, 'x', encoding='utf-8') as f:            # 'x'：已存在即失敗，不覆寫
        json.dump(R, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    log_ledger(out, dict(base, status='written', json_file=str(fn), json_sha256=F.sha(fn)))
    for c in CELLS2:
        x = R['cells'][c]
        if x.get('locked'):
            print(f'{c}：沿用 {final[c]["settled_on"]} 定案 → {final[c]["verdict"]}')
        else:
            print(f"{c}：{x['strict']['cagr']*100:.2f}%／{x['strict']['mdd']*100:.1f}%／{x['strict']['sharpe']:.3f}；切換 {x['n_switch']}；"
                  f"可評估 {x['evaluable']}；K {x['K']} → {final[c]['verdict']}")
    print(f"窗 {R['window']['start']}～{R['window']['end']}；0050 MDD {R['e50']['mdd']*100:.1f}%；整體 {overall} → {fn}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--real', action='store_true')
    g.add_argument('--synthetic', action='store_true')
    ap.add_argument('--eval-date', required=True)
    ap.add_argument('--out-dir', default=str(F.FWD))
    ap.add_argument('--calendar', default=None)
    ap.add_argument('--panel-cache', default=None)
    ap.add_argument('--e50', default=None)
    ap.add_argument('--acceptance', default=None)
    ap.add_argument('--code-file', default=None)
    ap.add_argument('--synth-end', default=None, help='合成測試：資料結束日（模擬資料未涵蓋窗末）')
    ap.add_argument('--synth-seed', type=int, default=5, help='合成測試：make_synth 種子')
    a = ap.parse_args()
    sys.exit(run('real' if a.real else 'synthetic', a.eval_date, a.out_dir, a.calendar, a.panel_cache, a.e50, a.acceptance, a.code_file,
                 a.synth_end, a.synth_seed))


if __name__ == '__main__':
    main()

# tampered
