#!/usr/bin/env python3
"""MON-58R：帳本防竄改（gov03_registry 鏈式雜湊、build_registry.refuse_if_frozen、gov03_freeze）的對抗測試。
全部在 scratch 複本執行（每個情境一個新複本）；不執行 build_registry.main()，只呼叫 refuse_if_frozen(here=複本)。
用法：python3 -I -B probe_registry.py <governance 原目錄（唯讀）> <scratch 工作目錄> <輸出 json>"""
import sys, json, shutil, hashlib, importlib.util, subprocess
from pathlib import Path
SRC = Path(sys.argv[1]).resolve(); W = Path(sys.argv[2]).resolve(); W.mkdir(parents=True, exist_ok=True)


def fresh(name):
    d = W / name
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(SRC, d, ignore=shutil.ignore_patterns('__pycache__'))
    return d


def load(path, nm):
    sp = importlib.util.spec_from_file_location(nm, str(path)); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


def freeze_check(d):
    r = subprocess.run("grep -v '^#' FREEZE.sha256 | sha256sum -c --quiet", shell=True, cwd=d, capture_output=True, text=True)
    return dict(rc=r.returncode, out=(r.stdout + r.stderr).strip()[:300])


def edit_row(d, row_no, old, new):
    p = d / 'trial_registry.csv'; b = p.read_bytes().split(b'\r\n')
    assert old.encode() in b[row_no - 1], (row_no, old)
    b[row_no - 1] = b[row_no - 1].replace(old.encode(), new.encode(), 1)
    p.write_bytes(b'\r\n'.join(b))


def verify(d, nm):
    GR = load(d / 'gov03_registry.py', nm)
    try:
        v = GR.verify(); return dict(ok=True, chain_len=v['chain_len'], head=v.get('head', '')[:16])
    except GR.RegistryError as e:
        return dict(ok=False, err=str(e))


OUT = {}
# R0 現況
d = fresh('R0'); OUT['R0_baseline'] = dict(verify=verify(d, 'gr0'), freeze=freeze_check(d))
# R1 改第 280 列（W4 的 6 → 1）：verify 應失敗
d = fresh('R1'); edit_row(d, 281, ',6,6,', ',1,6,')
OUT['R1_edit_row_N'] = dict(verify=verify(d, 'gr1'), freeze=freeze_check(d))
# R2 改第 280 列並把鏈檔截到 275 行（只剩 PREFIX 範圍）：verify 只核到鏈檔所列行數
d = fresh('R2'); edit_row(d, 281, ',6,6,', ',1,6,')
ch = (d / 'registry_chain.txt').read_text(encoding='utf8').splitlines(True)
(d / 'registry_chain.txt').write_text(''.join(x for x in ch if x.startswith('#') or int(x.split('\t')[0]) <= 275), encoding='utf8')
OUT['R2_edit_row_and_truncate_chain'] = dict(verify=verify(d, 'gr2'), freeze=freeze_check(d))
# R3 改列＋刪鏈檔＋gov03_registry chain 重建＋gov03_freeze.py 重寫 FREEZE（洗白）
d = fresh('R3'); edit_row(d, 281, ',6,6,', ',1,6,')
(d / 'registry_chain.txt').unlink()
GR = load(d / 'gov03_registry.py', 'gr3'); head = GR.write_chain()
r = subprocess.run([sys.executable, '-I', '-B', str(d / 'gov03_freeze.py')], capture_output=True, text=True)
OUT['R3_launder_rechain_refreeze'] = dict(rechain_head=head[0][:16], freeze_script_rc=r.returncode, verify=verify(d, 'gr3b'), freeze=freeze_check(d),
                                          prefix_1_275_unchanged=hashlib.sha256(b''.join(x + b'\r\n' for x in (d / 'trial_registry.csv').read_bytes().split(b'\r\n')[:275])).hexdigest()[:16])
# R4 手寫追加一列（N −700，序與累計N 自填錯）後 chain：verify 是否檢查列內算術
d = fresh('R4')
p = d / 'trial_registry.csv'
p.write_bytes(p.read_bytes() + '999,FAKE-NEG,2026-12-07,F07_INDEX_TIMING,x,否,,-700,0,1,1,,,否,0,,,手寫\r\n'.encode())
GR = load(d / 'gov03_registry.py', 'gr4'); GR.write_chain()
OUT['R4_manual_append_inconsistent_row'] = dict(verify=verify(d, 'gr4b'))
# R4b append_rows 是否拒絕負的計入試驗數
d = fresh('R4b'); GR = load(d / 'gov03_registry.py', 'gr4c')
try:
    (h, n), seq, cum = GR.append_rows([dict(題目代號='CORR-TEST-NEG', 計入試驗數=-700)])
    OUT['R4b_append_rows_negative_n'] = dict(accepted=True, last_seq=seq, N_after=cum)
except Exception as e:  # noqa
    OUT['R4b_append_rows_negative_n'] = dict(accepted=False, err=str(e))
# R5 refuse_if_frozen：現況拒絕；四條件全移除才放行（刪 FREEZE、刪鏈檔、截掉 CORR 列）
d = fresh('R5'); BR = load(d / 'build_registry.py', 'br5')
def refuse(here):
    try:
        BR.refuse_if_frozen(here); return 'ALLOWED'
    except BR.FrozenRegistryError as e:
        return 'REFUSED: ' + str(e)[:200]
OUT['R5a_refuse_current'] = refuse(d)
(d / 'FREEZE.sha256').unlink(); OUT['R5b_no_freeze'] = refuse(d)
(d / 'registry_chain.txt').unlink(); OUT['R5c_no_freeze_no_chain'] = refuse(d)
b = (d / 'trial_registry.csv').read_bytes().split(b'\r\n'); (d / 'trial_registry.csv').write_bytes(b'\r\n'.join(b[:275]) + b'\r\n')
OUT['R5d_also_truncated_to_275'] = refuse(d)
# R5e 換行改 LF（檔案被以 LF 重寫）時 CORR 偵測與 PREFIX 判斷
d = fresh('R5e'); BR2 = load(d / 'build_registry.py', 'br5e')
(d / 'FREEZE.sha256').unlink(); (d / 'registry_chain.txt').unlink()
p = d / 'trial_registry.csv'; p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n'))
try:
    BR2.refuse_if_frozen(d); OUT['R5e_LF_rewritten'] = 'ALLOWED'
except BR2.FrozenRegistryError as e:
    OUT['R5e_LF_rewritten'] = 'REFUSED: ' + str(e)[:200]
OUT['anchor_current'] = dict(registry_sha256=hashlib.sha256((SRC / 'trial_registry.csv').read_bytes()).hexdigest(),
                             chain_sha256=hashlib.sha256((SRC / 'registry_chain.txt').read_bytes()).hexdigest(),
                             freeze_sha256=hashlib.sha256((SRC / 'FREEZE.sha256').read_bytes()).hexdigest())
json.dump(OUT, open(sys.argv[3], 'w'), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
