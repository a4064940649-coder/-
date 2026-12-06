#!/usr/bin/env python3
"""MIX-05 前推輸入組登錄 v4（FWD-03；register_inputs_v3.py 原檔不改）。程序同 v3（FORWARD_SPEC_v4 三-1 (a)）：
資料組每交付一組延伸輸入，研究席當天以本程式登錄：以 loader_v4 載入（END＝面板可用最後一日），記錄實際讀到的每一個輸入檔路徑與 sha（manifest），
追加 forward/inputs_registry_v4.csv 一列（組號 1, 2, 3…）並新建 forward/inputs_manifest_v4_<組號>.json；總監立即 commit。
v4 差異：紀錄檔名改 v4（v3 的 inputs_registry.csv 只鎖定、不再使用）；載入方式 N11；git 錨點 N7～N9、N13。
用法（在 agents/mix05/ 下）：
  python3 -I -B -W ignore forward/register_inputs_v4.py --panel-cache <延伸面板快取> --e50 <延伸含息檔> [--note <資料組交付說明>] 2>&1 | tee -a forward/register_inputs_v4_log.txt
回傳碼：0＝已登錄；5＝拒絕（未寫）。"""
import sys
sys.pycache_prefix = '/nonexistent/fwd_v4_no_pyc'          # 不讀任何舊 .pyc（只從原始碼編譯）
import argparse, importlib.util
from pathlib import Path
import pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')   # 寫死正式路徑


def _lib():
    p = FWD / 'fwdv4lib.py'
    m = sys.modules.get('fwdv4lib')
    if m is None:
        s = importlib.util.spec_from_file_location('fwdv4lib', str(p))
        m = importlib.util.module_from_spec(s); sys.modules['fwdv4lib'] = m; s.loader.exec_module(m)
    if Path(m.__file__).resolve() != p:
        print(f'拒絕：fwdv4lib 載入自 {m.__file__}，不是正式路徑'); sys.exit(5)
    return m


F = _lib()
try:
    F.import_guard()
except F.Refused as _e:
    print(f'拒絕：{_e}'); sys.exit(5)
LD = F.load_module('loader_v4')

REG = LD.REG
REG_COLS = ['set_id', 'run_utc', 'panel_cache', 'e50', 'panel_last_date', 'innov_last_date', 'e50_last_date', 'n_files', 'manifest_sha256',
            'manifest_file', 'manifest_file_sha256', 'code_v4_sha256', 'script_sha256', 'note', 'tool_version']


def run(panel_cache, e50, out_dir=None, note='', code_file=None, anchor_sim=None):
    out = Path(out_dir) if out_dir else F.FWD
    official = F.is_official_dir(out)
    try:
        if official and (code_file is not None or anchor_sim is not None):
            raise F.Refused('正式資料夾 forward/ 不接受 --code-file／--anchor-sim')
        anchor = F.make_anchor(out, anchor_sim, official)
        shas = F.verify_code(__file__, code_file, official=official, anchor=anchor)
        F.check_records(out, anchor)
        pc = Path(panel_cache).resolve(); e = Path(e50).resolve()
        info = LD.panel_info(pc)
        last = LD.usable_last(pc)
        e50 = F.read_strict(e, ['adj'])
        D, meta = LD.load(pc, e, last)
        del D
        man = meta['manifest']
        if any(r['manifest_sha256'] == man['manifest_sha256'] for r in F.ever_rows(anchor, REG)):
            raise F.Refused(f'同一 manifest {man["manifest_sha256"][:16]}… 已登錄過，不重複登錄')
    except (F.Refused, F.DataError) as ex:
        print(f'拒絕：{ex}'); return 5
    sid = str(max([int(r['set_id']) for r in F.ever_rows(anchor, REG)] + [0]) + 1)
    out.mkdir(parents=True, exist_ok=True)
    mf = out / f'inputs_manifest_v4_{sid}.json'
    if mf.exists() or F.is_symlink(mf):
        print(f'拒絕：{mf} 已存在'); return 5
    ms = F.write_json_new(mf, dict(set_id=sid, created_utc=F.utc_now(), panel_cache=str(pc), e50=str(e), load_end=str(last.date()),
                                   panel_last_date=str(info['panel_last'].date()), innov_last_date=str(info['innov_last'].date()),
                                   e50_last_date=str(e50.index[-1].date()), **man, note=note, tool='register_inputs_v4'))
    F.append_row(out / REG, REG_COLS, dict(set_id=sid, run_utc=F.utc_now(), panel_cache=str(pc), e50=str(e), panel_last_date=str(info['panel_last'].date()),
                                           innov_last_date=str(info['innov_last'].date()), e50_last_date=str(e50.index[-1].date()), n_files=man['n_files'],
                                           manifest_sha256=man['manifest_sha256'], manifest_file=mf.name, manifest_file_sha256=ms,
                                           code_v4_sha256=shas['code_v4_sha256'], script_sha256=shas['script_sha256'], note=note,
                                           tool_version='register_inputs_v4'))
    print(f'已登錄輸入組 #{sid}：面板到 {info["panel_last"].date()}（innov 到 {info["innov_last"].date()}）、含息檔到 {e50.index[-1].date()}、'
          f'{man["n_files"]} 檔、manifest {man["manifest_sha256"][:16]}… → {out / REG}' + ('；請總監立即 commit' if official else ''))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--panel-cache', required=True)
    ap.add_argument('--e50', required=True)
    ap.add_argument('--note', default='')
    ap.add_argument('--out-dir', default=None, help='預設 forward/（正式）；其他資料夾＝測試')
    ap.add_argument('--code-file', default=None, help='只限測試')
    ap.add_argument('--anchor-sim', default=None, help='只限測試')
    a = ap.parse_args()
    sys.exit(run(a.panel_cache, a.e50, a.out_dir, a.note, a.code_file, a.anchor_sim))


if __name__ == '__main__':
    main()
