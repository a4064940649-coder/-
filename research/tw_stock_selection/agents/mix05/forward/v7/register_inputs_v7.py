#!/usr/bin/env python3
"""MIX-05 前推輸入組登錄 v7（FWD-06；register_inputs_v4～v6 原檔不改）。程序同 v6（FORWARD_SPEC_v7 三-1）：
資料組每交付一組延伸輸入，研究席以本程式登錄：以 loader_v7 載入（END＝面板可用最後一日），記錄實際解析的每一個輸入檔路徑與 sha（manifest；D16），
新建 forward/tsd_snapshot_v6_<組號>.parquet 與 forward/inputs_manifest_v6_<組號>.json，追加 forward/inputs_registry_v6.csv 一列（組號接續 v6；檔名與 v6 共用，
tool_version＝register_inputs_v7；code_v6_sha256 欄記 CODE_v7 的 sha）；總監立即 commit。
E1＋F1＋F5＋F7（MON-57）：快照範圍＝2026-10-23～max(面板可用最後一日, 含息檔最後一日)，只由 git HEAD 已 commit 的 tsd blob 建立：
  快照涵蓋的 tsd 月檔（另加下一個月）工作目錄必須＝HEAD（未 commit／被暫改 → rc5；只多出 HEAD 最後市場日之後的列＝每日例行尚未 commit → rc2）；
  終點須已定案（HEAD 的 tsd 在終點之後已有 2 個市場日，否則 rc2）；
  每一日的列必須＝git 歷史（--full-history）中該日的每一個定案版本（定案後被改 → rc5，除非依 F2 放行）；tsd commit 含晚於 commit 時間的市場日 → rc5。
F2：放行＝ERRATA「==== FWD7 放行 ====」章節的整行記號＋只改 ERRATA 的單獨 commit＋本次命令列 --accept <摘要前 16 碼>；
    rc5 訊息只給摘要前 16 碼；完整摘要與差異明細以同一指令加 --explain 印出（不寫檔）。
用法（在 agents/mix05/ 下；執行前 git status --porcelain research/tw_stock_selection/raw/tsd_extra/daily 須為空）：
  python3 -I -B -W ignore forward/v7/register_inputs_v7.py --panel-cache <延伸面板快取> --e50 <延伸含息檔> [--note <資料組交付說明>] [--accept <前 16 碼>] [--explain]
      2>&1 | tee -a forward/register_inputs_v7_log.txt
回傳碼：0＝已登錄；2＝tsd 未 commit 到足夠日期／終點未定案／每日例行尚未 commit（未寫）；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v7_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import hashlib as _hl
from pathlib import Path as _P
_SELF_SHA = _hl.sha256(_P(__file__).read_bytes()).hexdigest()   # D16：主程式啟動時讀到的位元組
import builtins as _bi
import argparse, importlib.util
from pathlib import Path
import pandas as pd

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

REG = LD.REG
REG_COLS = ['set_id', 'run_utc', 'panel_cache', 'e50', 'panel_last_date', 'innov_last_date', 'e50_last_date', 'n_files', 'manifest_sha256',
            'manifest_file', 'manifest_file_sha256', 'tsd_snapshot_file', 'tsd_snapshot_sha256', 'tsd_git_commit', 'code_v6_sha256', 'script_sha256', 'note', 'tool_version']


def run(panel_cache, e50, out_dir=None, note='', code_file=None, anchor_sim=None, tsd_daily=None, tsd_sim=None, tsd_git_repo=None, accept=(), explain=False):
    """tsd_daily、tsd_sim、tsd_git_repo：只限測試（替代 tsd 資料夾、模擬 tsd 提交歷史、另一個暫存 git repo；見 fwdv7lib.make_tsd_git）。
    accept：命令列 --accept（F2 放行確認）；explain：--explain（印出定案後修正明細與完整摘要，不寫檔）。"""
    F.set_operator(accept, explain)
    out = Path(out_dir) if out_dir else F.FWD
    official = F.is_official_dir(out)
    try:
        if official and (code_file is not None or anchor_sim is not None or tsd_daily is not None or tsd_sim is not None or tsd_git_repo is not None):
            raise F.Refused('正式資料夾 forward/ 不接受 --code-file／--anchor-sim／--tsd-daily／--tsd-sim／--tsd-git-repo')
        anchor = F.make_anchor(out, anchor_sim, official)
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor, script_sha=_SELF_SHA)
        F.check_records(out, anchor)
        pc = Path(panel_cache).resolve(); e = Path(e50).resolve()
        info = LD.panel_info(pc)
        last = LD.usable_last(pc)
        e_raw, e_sha = F.read_once(e)
        e50 = F.read_strict(e, ['adj'], data=e_raw)
        D, meta = LD.load(pc, e, last)
        del D
        man = meta['manifest']
        if man['files'].get(str(e)) != e_sha:                          # D16：解析的含息檔位元組＝manifest 記錄
            raise F.Refused(f'含息檔 {e} 在登錄期間被改動（兩次讀取 sha 不同），未寫；待資料組確認檔案不再變動後重跑')
        info2 = LD.panel_info(pc)
        if info2['panel_last'] != info['panel_last'] or info2['innov_last'] != info['innov_last']:
            raise F.Refused('面板在登錄期間被改動（日期軸不同），未寫；待資料組確認後重跑')
        if any(r['manifest_sha256'] == man['manifest_sha256'] for r in F.ever_rows(anchor, REG)):
            raise F.Refused(f'同一 manifest {man["manifest_sha256"][:16]}… 已登錄過，不重複登錄')
        sid = str(max([int(r['set_id']) for r in F.ever_rows(anchor, REG)] + [0]) + 1)
        snap_end = max(last, e50.index[-1])
        snap_raw, snap_meta = (None, {})
        if snap_end >= F.FWD_SEG_START:                                # D5＋E1：登錄時由 git HEAD 已 commit 的 tsd 建快照
            tg = F.make_tsd_git(anchor, official, tsd_sim, tsd_daily, tsd_git_repo)
            snap_raw, snap_meta = F.make_tsd_snapshot(tg, F.FWD_SEG_START, snap_end, LD.panel_cols(pc))
    except F.NotReady as ex:
        print(f'未寫（資料不足）：{ex}'); return 2
    except (F.Refused, F.DataError) as ex:
        print(f'拒絕：{ex}'); return 5
    out.mkdir(parents=True, exist_ok=True)
    mf = out / f'inputs_manifest_v6_{sid}.json'
    sf = out / F.snapshot_name(sid)
    for x in (mf, sf):
        if x.exists() or F.is_symlink(x):
            print(f'拒絕：{x} 已存在（只新建）'); return 5
    made = []
    try:
        ss = ''
        if snap_raw is not None:
            ss = F.write_bytes_new(sf, snap_raw); made.append(sf)
            if ss != snap_meta['sha256']:
                raise F.Refused('tsd 快照寫入後 sha 與記憶體內容不同')
        ms = F.write_json_new(mf, dict(set_id=sid, created_utc=F.utc_now(), panel_cache=str(pc), e50=str(e), load_end=str(last.date()),
                                       panel_last_date=str(info['panel_last'].date()), innov_last_date=str(info['innov_last'].date()),
                                       e50_last_date=str(e50.index[-1].date()), **man, note=note,
                                       tsd_snapshot=dict(snap_meta, file=sf.name) if snap_raw is not None else {},
                                       tool='register_inputs_v7', releases=list(F.RELEASES_USED)))
        made.append(mf)
        F.append_row(out / REG, REG_COLS, dict(set_id=sid, run_utc=F.utc_now(), panel_cache=str(pc), e50=str(e), panel_last_date=str(info['panel_last'].date()),
                                               innov_last_date=str(info['innov_last'].date()), e50_last_date=str(e50.index[-1].date()), n_files=man['n_files'],
                                               manifest_sha256=man['manifest_sha256'], manifest_file=mf.name, manifest_file_sha256=ms,
                                               tsd_snapshot_file=sf.name if snap_raw is not None else '', tsd_snapshot_sha256=ss,
                                               tsd_git_commit=snap_meta['tsd_git']['head_commit'] if snap_raw is not None else '',
                                               code_v6_sha256=shas['code_v6_sha256'], script_sha256=shas['script_sha256'], note=note,
                                               tool_version='register_inputs_v7'))
    except (F.Refused, F.DataError, OSError) as ex:
        for x in made:                                                 # 只刪本次新建的檔
            try:
                x.unlink()
            except OSError:
                pass
        print(f'拒絕：{ex}（本次新建的檔已刪除）'); return 5
    print(f'已登錄輸入組 #{sid}：面板到 {info["panel_last"].date()}（innov 到 {info["innov_last"].date()}）、含息檔到 {e50.index[-1].date()}、'
          f'{man["n_files"]} 檔、manifest {man["manifest_sha256"][:16]}…'
          + (f'、tsd 快照 {sf.name}（{snap_meta["start"]}～{snap_meta["end"]}，{snap_meta["n_rows"]} 列，sha {ss[:16]}…；E1：tsd＝{snap_meta["tsd_git"]["src"]}，'
             f'定案核對 {len(snap_meta["market_days"])} 日、{snap_meta["tsd_git"]["history_commits"]} 個 commit'
             + (f'、已放行定案後修正 {snap_meta["tsd_git"]["late_n"]} 筆' if snap_meta['tsd_git']['late_n'] else '') + '）' if snap_raw is not None else '、前推區段為空（無快照）')
          + f' → {out / REG}' + ('；請總監立即 commit（registry、manifest JSON、tsd 快照三檔）' if official else ''))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--panel-cache', required=True)
    ap.add_argument('--e50', required=True)
    ap.add_argument('--note', default='')
    ap.add_argument('--out-dir', default=None, help='預設 forward/（正式）；其他資料夾＝測試')
    ap.add_argument('--code-file', default=None, help='只限測試')
    ap.add_argument('--anchor-sim', default=None, help='只限測試')
    ap.add_argument('--tsd-daily', default=None, help='只限測試：替代 tsd 上市日 K 資料夾（模擬工作目錄）')
    ap.add_argument('--tsd-sim', default=None, help='只限測試：模擬 tsd 提交歷史資料夾（c0001、c0002…）')
    ap.add_argument('--tsd-git-repo', default=None, help='只限測試：另一個暫存 git repo（tsd 資料夾＝--tsd-daily）')
    ap.add_argument('--accept', action='append', default=[], help='F2：確認放行（ERRATA 已有的 FWD7-ACCEPT 記號 id 前 16 碼以上；可多次）')
    ap.add_argument('--explain', action='store_true', help='F2：定案後修正時印出明細與完整摘要（不寫檔）')
    a = ap.parse_args()
    sys.exit(run(a.panel_cache, a.e50, a.out_dir, a.note, a.code_file, a.anchor_sim, a.tsd_daily, a.tsd_sim, a.tsd_git_repo, a.accept, a.explain))


if __name__ == '__main__':
    main()
