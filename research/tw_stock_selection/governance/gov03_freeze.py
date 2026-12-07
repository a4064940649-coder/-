#!/usr/bin/env python3
"""GOV-03／GOV-05：更新 governance/FREEZE.sha256（MON-58 G14；MON-58R H5、H10；D-016 G-L2 加 UTC；D-024 K4）。

用法：python3 -I -B gov03_freeze.py --label '<本次更新說明>' [--changed f1,f2,…] [--add f1,f2,…]
  --changed：本次預期會變的已凍結檔（其餘已凍結檔若與舊 FREEZE 不符即拒絕，避免順手洗白）
  --add    ：新納入凍結的檔
驗證：cd governance && grep -v '^#' FREEZE.sha256 | sha256sum -c ；python3 -I -B gov03_registry.py verify

規則（GOV-05 起）
- 先以 gov03_registry.verify(allow_unfrozen_tail=True, git=True) 驗證帳本：PREFIX、逐列算術、全鏈、程式內與舊 FREEZE 的全部錨點、git 歷史。
  舊 FREEZE 不存在、沒有 CHAIN 錨點、或任何錨點不連續 → 拒絕（鏈檔被截短或刪除重建時，verify 已先失敗）。
- 錨點只增不刪：保留舊 FREEZE 的全部「# PREFIX」「# CHAIN」行，帳尾有新增列時加一組新的 PREFIX（全檔）與 CHAIN（最末鏈值）；
  程式內 ANCHORS 若尚未寫入 FREEZE，一併補上。
- 只凍結決定性輸出（MON-58R H10）：各測試與示範輸出不含耗時、時間戳，重跑逐位元相同；trial_registry.csv 只增不改，以 PREFIX 行代替 -c。
"""
import argparse, datetime, hashlib, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

FILES = ['build_registry.py', 'mtlib.py', 'reconciliation.csv', 'strategy_families.csv', 'MULTIPLE_TESTING_SPEC.txt', 'demo_mtlib.py',
         'gov03_registry.py', 'gov03_freeze.py', 'registry_chain.txt', 'GOV03_RECON.txt',
         'test/test_mtlib.py', 'test/test_results.json', 'test/test_log.txt', 'test/demo_results.json',
         'test/test_gov03.py', 'test/gov03_test_results.json', 'test/gov03_test_log.txt']
ALWAYS_CHANGES = {'registry_chain.txt'}


def sha(f):
    return hashlib.sha256((HERE / f).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', required=True)
    ap.add_argument('--changed', default='')
    ap.add_argument('--add', default='')
    a = ap.parse_args()
    changed = {x for x in a.changed.split(',') if x} | ALWAYS_CHANGES
    added = [x for x in a.add.split(',') if x]
    fz = HERE / 'FREEZE.sha256'
    if not fz.exists():
        raise SystemExit('拒絕：舊 FREEZE.sha256 不存在（錨點不可重建）')
    v = GR.verify(allow_unfrozen_tail=True, git=True)
    old = fz.read_text(encoding='utf8').splitlines()
    fpre, fch = GR.freeze_anchors('\n'.join(old))
    comments, pre_lines, ch_lines, hashes = [], [], [], {}
    for s in old:
        if s.startswith('# PREFIX '):
            pre_lines.append(s)
        elif s.startswith('# CHAIN '):
            ch_lines.append(s)
        elif s.startswith('#'):
            comments.append(s)
        elif s:
            h, f = s.split('  ', 1)
            hashes[f] = h
    bad = [f for f, h in hashes.items() if f not in changed and ((not (HERE / f).exists()) or sha(f) != h)]
    if bad:
        raise SystemExit(f'拒絕：下列已凍結檔與舊 FREEZE 不符，且未以 --changed 宣告：{bad}')
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    have_pre = {n for n, _ in fpre}; have_ch = {n for n, _ in fch}
    for n, head, psha in GR.ANCHORS:
        if n not in have_pre:
            pre_lines.append(f'# PREFIX {psha}  trial_registry.csv[行1-{n}]（gov03_registry.ANCHORS；補記於 UTC {now}）')
        if n not in have_ch:
            ch_lines.append(f'# CHAIN {n} {head}  registry_chain.txt 第 {n} 行鏈值（gov03_registry.ANCHORS；AUDIT_MON58R 2.5 節與其後各次追加）')
        have_pre.add(n); have_ch.add(n)
    lines = GR.raw_lines()
    if len(lines) not in have_pre:
        pre_lines.append(f'# PREFIX {hashlib.sha256(b"".join(lines)).hexdigest()}  trial_registry.csv[行1-{len(lines)}]（{a.label}；UTC {now}）')
    if len(lines) not in have_ch:
        ch_lines.append(f'# CHAIN {v["chain_len"]} {v["head"]}  registry_chain.txt 最末鏈值（第 {v["chain_len"]} 行；{a.label}）')
    key = lambda s: int(s.split('[行1-')[1].split(']')[0]) if s.startswith('# PREFIX') else int(s.split()[2])
    pre_lines.sort(key=key); ch_lines.sort(key=key)
    files = list(dict.fromkeys(FILES + list(hashes) + added))
    for f in files:
        if not (HERE / f).exists():
            raise SystemExit(f'拒絕：缺檔 {f}')
    note = f'# 更新 UTC {now}：{a.label}（gov03_freeze.py；錨點只增不刪；只凍結決定性輸出）'
    out = comments + [note] + pre_lines + ch_lines + [f'{sha(f)}  {f}' for f in files]
    fz.write_text('\n'.join(out) + '\n', encoding='utf8')
    GR.verify(git=True)
    print(f'FREEZE 更新：{len(files)} 檔，PREFIX {len(pre_lines)}，CHAIN {len(ch_lines)}，registry {len(lines)} 行，UTC {now}')


if __name__ == '__main__':
    main()
