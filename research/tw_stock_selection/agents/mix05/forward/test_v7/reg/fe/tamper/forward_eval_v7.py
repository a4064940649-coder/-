#!/usr/bin/env python3
"""MIX-05 前推評估 v7（FWD-06；forward_eval.py、forward_eval_v2.py～v6.py 原檔不改；本檔原樣呼叫凍結 forward_eval.evaluate()）。
判定規則（E1～E3、K1～K4、兩格擇一、延期）完全不變（keys_for、chain_check、check_window、picks_audit、finalize 等與 v4／v5／v6 逐 AST 相同，見 test_v7）。
v6 的程序全部保留，另修 MON-57（首次正式使用 2027-12-31；須 F1～F3 修好並經 MON-58 稽核）：
  F1／F5  閘門重建快照時以 --full-history 檢查每一個定案版本（合併 commit 不能繞過），並核對 tsd commit 時間；
  F2      定案後修正、分支倒帶的放行須 ERRATA 固定章節＋單獨 commit＋本次命令列 --accept；用到的放行寫入評估 JSON 的 releases；
  F3      A6 含息檔的除權息事件須與 tsd 相符、息事件須 TWT49U 有該日。
  forward_tracker.csv 與 v3～v6 共用：凍結 evaluate 讀 decision 列（不分 tool_version）。輸入組登錄／驗收沿用 v6 檔名（v6 寫的列照讀，以 v7 規則重做核對）。
  紀錄檔名：forward_eval_v7_ledger.csv、forward_eval_v7_<評估日>.json（v2～v6 檔名只鎖定）。
期限（FORWARD_SPEC_v7 三-3）：窗末後第 20 個交易日內執行；逾期照跑，JSON 記 late＝true 並須揭露。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/v7/forward_eval_v7.py --real --eval-date 2027-12-31 [--accept <id 前綴>] 2>&1 | tee -a forward/forward_eval_v7_log.txt
  測試：python3 -I -B -W ignore forward/v7/forward_eval_v7.py --synthetic --eval-date 2022-12-31 --out-dir <測試資料夾> [--anchor-sim <模擬提交資料夾>]
回傳碼：0＝已寫；5＝拒跑（未寫 JSON）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v7_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import hashlib as _hl
from pathlib import Path as _P
_SELF_SHA = _hl.sha256(_P(__file__).read_bytes()).hexdigest()   # D16：主程式啟動時讀到的位元組
import builtins as _bi
import json, argparse, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')   # 寫死正式路徑（輸出資料夾）
V7 = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward/v7')   # 寫死正式路徑（v7 程式所在）


def _lib():
    """D16：fwdv7lib 讀一次位元組，先與 CODE_v7 登記 sha 比對（有登記時），再以同一份位元組編譯執行。"""
    p = V7 / 'fwdv7lib.py'
    m = sys.modules.get('fwdv7lib')
    if m is None:
        b = p.read_bytes(); h = _hl.sha256(b).hexdigest()
        cf = V7.parent / 'CODE_v7.sha256'
        if cf.exists():
            reg = {x.split()[1]: x.split()[0] for x in cf.read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#') and len(x.split()) >= 2}
            if reg.get('forward/v7/fwdv7lib.py') not in (None, h):
                print(f'拒絕：fwdv7lib.py sha {h[:16]}… 與 CODE_v7 登記不符（D14／D16）'); sys.exit(5)
        m = type(sys)('fwdv7lib'); m.__file__ = str(p); m.__builtins__ = _bi
        sys.modules['fwdv7lib'] = m
        exec(compile(b, str(p), 'exec', dont_inherit=True), m.__dict__)
        m._LOADED_SHA['fwdv7lib'] = h
    if Path(m.__file__).resolve() != p:
        print(f'拒絕：fwdv7lib 載入自 {m.__file__}，不是正式路徑'); sys.exit(5)
    return m


F = _lib()
try:
    F.import_guard()
except F.Refused as _e:
    print(f'拒絕：{_e}'); sys.exit(5)
LD = F.load_module('loader_v7')
FE0 = F.load_frozen('forward_eval')            # 凍結 evaluate，原樣呼叫
M = FE0.M; L = FE0.L; MX = FE0.MX

REAL_YEARS = (2027, 2028, 2029, 2030)
SYN_YEARS = (2022, 2023, 2024, 2025)
LEDGER = 'forward_eval_v7_ledger.csv'
LEDGER_COLS = ['run_utc', 'eval_key', 'mode', 'status', 'reason', 'window_end', 'json_file', 'json_sha256', 'prev_json_sha256',
               'calendar_sha256', 'cross_calendar_sha256', 'set_id', 'manifest_sha256', 'anchor', 'code_v6_sha256', 'script_sha256', 'lag_trading_days', 'late', 'tool_version']
CELLS2 = ('M3', 'M4')
SETTLED = ('通過', '不通過')
DEADLINE_TD = 20
NOTE_E = ('附註（FWD-01，不改判定）：E2 後半條「F 內至少 1 個月底判斷為非多頭」在前推以非多頭開始時第一個月即成立，實質失效，'
          '可評估實際只靠「切換 ≥3 次」與 E1、E3；E3 為條件化評估——結論須寫成「在 0050 出現 ≥15% 回撤的前推期內」。')


def keys_for(mode):
    yrs = SYN_YEARS if mode == 'synthetic' else REAL_YEARS
    return [f'{y}-12-31' for y in yrs], pd.Timestamp(f'{yrs[0] - 1}-12-31')


def ledger_path(out):
    return Path(out) / LEDGER


def json_name(key):
    return f'forward_eval_v7_{key}.json'


def json_path(out, key):
    return Path(out) / json_name(key)


def chain_check(out, anchor, key, keys):
    """回傳 (前一 JSON 內容 or None, 前一 JSON sha, 待評估格)。check_records 已確認工作目錄＝HEAD、歷史只追加。"""
    hist_rows = F.ever_rows(anchor, LEDGER)
    if (any(r['eval_key'] == key and r['status'] == 'written' for r in hist_rows) or json_path(out, key).exists()
            or any(b is not None for _, b in anchor.history(json_name(key)))):
        raise F.Refused(f'評估日 {key} 已執行過（git 歷史或工作目錄有 written 紀錄／JSON）；每個評估日只跑一次，刪檔、刪列後重跑一律拒絕')
    i = keys.index(key)
    if i == 0:
        return None, '', list(CELLS2)
    pk = keys[i - 1]
    rec = [r for r in F.committed_rows(out, anchor, LEDGER) if r['eval_key'] == pk and r['status'] == 'written']
    hb = anchor.head(json_name(pk))
    if hb is None or not rec:
        raise F.Refused(f'前一評估日 {pk} 的 v3 JSON 或 ledger written 列未 commit／不存在，拒跑 {key}（須依序執行且每次執行後由總監 commit）')
    psha = F.sha_bytes(hb)
    if psha != rec[-1]['json_sha256'] or F.sha(json_path(out, pk)) != psha:
        raise F.Refused(f'前一評估日 {pk} 的 JSON sha {psha[:16]}… 與 ledger 登記 {rec[-1]["json_sha256"][:16]}… 不符，拒跑')
    prev = json.loads(hb.decode('utf-8'))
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
                       snapshot_generated_utc=v1[0]['generated_utc'] if v1 else '', late=v1[0].get('late', '') if v1 else '',
                       only_in_snapshot=sorted(set(c for _, c in a) - set(c for _, c in b)), only_in_eval=sorted(set(c for _, c in b) - set(c for _, c in a)))
    return out


def finalize(R, key, keys, prev, pending):
    """同 v2。"""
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


def run(mode, key, out, calendar=None, code_file=None, synth_end=None, synth_seed=5, D_synth=None, anchor_sim=None, cross_calendar=None, now_utc=None, accept=()):
    """D_synth：只限合成測試（測試程式直接傳入合成資料；正式資料夾一律拒絕）。accept：命令列 --accept（F2 放行確認）。"""
    F.set_operator(accept)
    out = Path(out)
    keys, start = keys_for(mode)
    official = F.is_official_dir(out)
    base = dict(run_utc=now_utc or F.utc_now(), eval_key=key, mode=mode, tool_version='forward_eval_v7')
    if mode == 'real' and not official:
        print(f'[{key}] 拒跑：真實模式只准輸出到正式資料夾 forward/（不得在其他資料夾預覽前推結果；勘誤 4）')
        return 5
    if official and (mode != 'real' or calendar is not None or cross_calendar is not None or code_file is not None or synth_end is not None
                     or D_synth is not None or anchor_sim is not None or now_utc is not None):
        print(f'[{key}] 拒跑：正式輸出資料夾 forward/ 只接受 --real、預設日曆／交叉日曆、預設 CODE_v7（未寫任何檔）')
        return 5
    can_log = False
    seg = None
    try:
        if key not in keys:
            raise F.Refused(f'評估日只能是 {keys}')
        anchor = F.make_anchor(out, anchor_sim, official)
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor, script_sha=_SELF_SHA)
        base.update(code_v6_sha256=shas['code_v6_sha256'], script_sha256=shas['script_sha256'], anchor=anchor.desc())
        F.check_records(out, anchor)
        can_log = not official
        prev, psha, pending = chain_check(out, anchor, key, keys)
        base['prev_json_sha256'] = psha
        year = int(key[:4])
        if mode == 'synthetic':
            cal = F.load_calendar(calendar) if calendar else F.synth_calendar()
            cal2 = F.load_calendar_file(cross_calendar) if cross_calendar else F.synth_calendar()
        else:
            cal = F.load_calendar(None)
            cal2 = F.load_calendar_file(F.SECONDARY_CAL)
        tE, why = F.year_last_trading_day(cal, year)
        if tE is None:
            raise F.Refused(f'無法以市場日曆確認 {year} 年證交所最後交易日：{why}（須等日曆出現 {year + 1} 年第一個交易日）')
        sec = F.cross_check(cal, cal2, start, tE, pd.Timestamp(f'{year}-12-31'), per=pd.Period(f'{year}-12', 'M'))
        base.update(calendar_sha256=cal['sha'], cross_calendar_sha256=cal2['sha'], window_end=str(tE.date()))
        if mode == 'synthetic':
            dend = pd.Timestamp(synth_end) if synth_end else pd.Timestamp('2026-10-22')
            if dend < tE:
                raise F.Refused(f'資料最後一日 {dend.date()} 早於 {year} 年證交所最後交易日 {tE.date()}，拒跑')
            custom = D_synth is not None
            if D_synth is None:
                MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
                D_synth = L.make_synth(seed=synth_seed)
            D = F.truncate_synth(D_synth, tE)
            MX.END = MX.SL.END = tE
            inputs = {'synthetic_seed': str(synth_seed) if not custom else 'custom D（測試程式傳入）', 'synthetic_end': str(tE.date())}
            set_row = None
        else:
            ref = F.load_hist_ref()
            set_row, acc_row, accJ, seg = LD.real_gate(out, anchor, tE, ref)
            D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=tE)
            LD.verify_loaded_set(meta, set_row)
            LD.verify_hist(set_row['panel_cache'], set_row['e50'], ref)
            D, meta = LD.load(set_row['panel_cache'], set_row['e50'], end=tE)       # verify_hist 改過 END，重新載入窗末版本
            LD.verify_loaded_set(meta, set_row)
            inputs = dict(set_id=set_row['set_id'], manifest_sha256=set_row['manifest_sha256'], n_files=set_row['n_files'],
                          acceptance_json=acc_row['json_file'], acceptance_json_sha256=acc_row['json_sha256'],
                          fwdseg=dict(end=seg['end'], n_days=seg['n_days'], n_cmp=seg['n_cmp'], skipped=seg['skipped'],
                                     tsd_snapshot_sha256=set_row.get('tsd_snapshot_sha256', ''), a6=seg['a6'][:200],
                                     tsd_revisions=seg['revisions'][1]))
            base.update(set_id=set_row['set_id'], manifest_sha256=set_row['manifest_sha256'])
        check_window(D, cal, start, tE)
        R = FE0.evaluate(D, tE, start=start, tracker=str(out / 'forward_tracker.csv') if mode == 'synthetic' else str(F.OFFICIAL_TRACKER),
                         interim=(keys.index(key) == 0))
        if R['window']['end'] != str(tE.date()):
            raise F.Refused(f'窗末 {R["window"]["end"]} ≠ {tE.date()}')
    except (F.Refused, F.DataError, ValueError) as e:
        print(f'[{key}] 拒跑：{e}')
        if can_log:
            try:
                F.append_row(ledger_path(out), LEDGER_COLS, dict(base, status='refused', reason=str(e)))
            except F.Refused as e2:
                print(f'  （ledger 也拒寫：{e2}）')
        return 5
    lag = F.trading_lag(cal, tE, base['run_utc'])
    late = bool(mode == 'real' and lag > DEADLINE_TD)
    final, overall = finalize(R, key, keys, prev, pending)
    for c in CELLS2:
        if final[c]['status'] == 'settled' and final[c].get('locked_from'):
            R['cells'][c] = dict(locked=True, note=f'已於 {final[c]["settled_on"]} 定案，本評估日不重算、不寫新數字')
        else:
            E = R['cells'][c]['evaluable']
            R['cells'][c]['E2_parts'] = dict(switch_ge3=bool(R['cells'][c]['n_switch'] >= 3), nonbull_ge1=bool(R['n_nonbull_decisions'] >= 1), E2=E['E2'])
    R['overall_v1_function'] = R.pop('overall')
    tk = F.read_rows(out / 'forward_tracker.csv' if mode == 'synthetic' else F.OFFICIAL_TRACKER)
    R['tracker_issues'] = [dict(row_type=r['row_type'], decision_month=r.get('decision_month', ''), note=r['note']) for r in tk
                              if r['row_type'] in ('mismatch', 'mismatch_exec') and r.get('counted') == 'True']
    R.update(final=final, overall=overall, eval_key=key, window_end_rule='該年證交所最後交易日（市場層級日曆確認＋交叉日曆核對）',
             calendar=dict(src=cal['src'], sha256=cal['sha'], last=cal['last'], cross=sec, cross_sha256=cal2['sha']), inputs=inputs, code=shas,
             prev_json_sha256=psha, anchor=anchor.desc(), deadline=dict(rule=f'窗末後第 {DEADLINE_TD} 個交易日內', lag_trading_days=lag, late=late),
             notes=[NOTE_E, '中期檢視結果不對外發布（只存 forward/）。' if keys.index(key) == 0 else '', 'C_SEL 為對照、不判定。',
                    '逾期執行（late）：結果照寫，須在 ERRATA／FINDINGS 揭露。' if late else ''],
             picks_audit=picks_audit(R['picks'], out), mode=mode, run_utc=base['run_utc'], tool='forward_eval_v7')
    R['releases'] = list(F.RELEASES_USED)                              # F2：本次用到的放行
    fn = json_path(out, key)
    out.mkdir(parents=True, exist_ok=True)
    js = F.write_json_new(fn, R)
    F.append_row(ledger_path(out), LEDGER_COLS, dict(base, status='written', json_file=fn.name, json_sha256=js, lag_trading_days=lag, late=late))
    nrev = 0
    if seg is not None and seg['revisions'][0]:                       # D5：tsd 事後修正只記錄、不阻擋
        nrev = F.record_revisions(out, anchor, seg['revisions'][0], set_row['set_id'], seg['snapshot'], 'forward_eval_v7', base['run_utc'], seg.get('tg_head', ''))
        print(f'D5 事後修正：新記 {nrev} 列（tsd_revisions_v6.csv）')
    for c in CELLS2:
        x = R['cells'][c]
        if x.get('locked'):
            print(f'{c}：沿用 {final[c]["settled_on"]} 定案 → {final[c]["verdict"]}')
        else:
            print(f"{c}：{x['strict']['cagr']*100:.2f}%／{x['strict']['mdd']*100:.1f}%／{x['strict']['sharpe']:.3f}；切換 {x['n_switch']}；"
                  f"可評估 {x['evaluable']}；K {x['K']} → {final[c]['verdict']}")
    print(f"窗 {R['window']['start']}～{R['window']['end']}；0050 MDD {R['e50']['mdd']*100:.1f}%；整體 {overall} → {fn}（sha256 {js}）" +
          ('；請總監立即 commit 評估 JSON、ledger 與 log' + ('、tsd_revisions_v6.csv' if nrev else '') if official else ''))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--real', action='store_true')
    g.add_argument('--synthetic', action='store_true')
    ap.add_argument('--eval-date', required=True)
    ap.add_argument('--out-dir', default=str(F.FWD))
    ap.add_argument('--calendar', default=None, help='只限合成測試')
    ap.add_argument('--cross-calendar', default=None, help='只限合成測試')
    ap.add_argument('--code-file', default=None, help='只限測試')
    ap.add_argument('--anchor-sim', default=None, help='只限測試：以快照資料夾模擬 git 提交歷史')
    ap.add_argument('--synth-end', default=None, help='合成測試：資料結束日')
    ap.add_argument('--synth-seed', type=int, default=5, help='合成測試：make_synth 種子')
    ap.add_argument('--accept', action='append', default=[], help='F2：確認放行（ERRATA 已有的 FWD7-ACCEPT 記號 id 前綴；可多次）')
    a = ap.parse_args()
    sys.exit(run('real' if a.real else 'synthetic', a.eval_date, a.out_dir, a.calendar, a.code_file, a.synth_end, a.synth_seed,
                 anchor_sim=a.anchor_sim, cross_calendar=a.cross_calendar, accept=a.accept))


if __name__ == '__main__':
    main()

# tampered
