#!/usr/bin/env python3
"""GOV-03：重寫 governance/FREEZE.sha256（MON-58 G14；D-016 G-L2 加 UTC）。先以 gov03_registry.verify 驗證帳本，不符即拒絕。
用法：python3 -I -B gov03_freeze.py
驗證：cd governance && grep -v '^#' FREEZE.sha256 | sha256sum -c ；python3 -I -B gov03_registry.py verify
"""
import datetime, hashlib, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

FILES = ['build_registry.py', 'mtlib.py', 'reconciliation.csv', 'strategy_families.csv', 'MULTIPLE_TESTING_SPEC.txt', 'demo_mtlib.py',
         'gov03_registry.py', 'gov03_freeze.py', 'registry_chain.txt', 'GOV03_RECON.txt',
         'test/test_mtlib.py', 'test/test_results.json', 'test/test_log.txt', 'test/demo_results.json',
         'test/test_gov03.py', 'test/gov03_test_results.json', 'test/gov03_test_log.txt']
OLD = [  # GOV-02 定版（2026-12-07T13:47:45Z）時的雜湊，保留為歷史
    '# GOV-02 3c61b34038e54bb4bcf425f2ca764e5ae5d5ef7f3522bff8c0fc31c65da3dead  build_registry.py',
    '# GOV-02 5fd02f086c94d80b0281cbb753907d5c1bb7ace4bf1ec4c0dc8016c31c17bdc0  mtlib.py',
    '# GOV-02 b7224f615409b93c015fa0a261fc1daf972a8cb0836c26161622a8616ed6967c  MULTIPLE_TESTING_SPEC.txt（v1.1；現逐字存於 v1.2 附錄 B）',
]


def main():
    v = GR.verify()
    lines = GR.raw_lines()
    full = hashlib.sha256(b''.join(lines)).hexdigest()
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    out = [
        f'# GOV-03 定版雜湊（D-013、D-019、MON-58 G9／G14）。寫入時間 UTC {now}。',
        "# 驗證：cd research/tw_stock_selection/governance && grep -v '^#' FREEZE.sha256 | sha256sum -c ；並執行 python3 -I -B gov03_registry.py verify（PREFIX＋逐列鏈）。",
        '# build_registry.py 已凍結且有 refuse_if_frozen() 防重跑（FREEZE 存在、已有 CORR 列、PREFIX 不符或鏈檔存在即拒絕）；更正一律以新增更正列（MT_SPEC v1.2 6.0、6.1）。',
        '# trial_registry.csv 只增不改，不列入 -c（之後追加會改變全檔雜湊）；以下 PREFIX 行各為前 n 行（含 CRLF）的 sha256，驗證：head -n <n> trial_registry.csv | sha256sum',
        f'# PREFIX {GR.PREFIX_SHA}  trial_registry.csv[行1-275]（GOV-02，表頭＋274 列）',
        f'# PREFIX {full}  trial_registry.csv[行1-{len(lines)}]（GOV-03 追加第 276～{len(lines) - 1} 列後全檔）',
        f'# CHAIN {v["chain_len"]} {v["head"]}  registry_chain.txt 最末鏈值（第 {v["chain_len"]} 行）',
        '# 歷史（已被取代，不納入 -c）：',
        *OLD,
    ]
    for f in FILES:
        p = HERE / f
        if not p.exists():
            raise SystemExit(f'缺檔：{f}')
        out.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {f}')
    (HERE / 'FREEZE.sha256').write_text('\n'.join(out) + '\n', encoding='utf8')
    print(f'FREEZE 寫入 {len(FILES)} 檔，UTC {now}，registry {len(lines)} 行')


if __name__ == '__main__':
    main()
