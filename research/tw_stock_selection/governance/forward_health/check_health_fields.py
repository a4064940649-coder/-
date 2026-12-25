#!/usr/bin/env python3
"""前推監測線健康檔欄位檢查（資料組，2026-12-25；規格 governance/FORWARD_LINES_HEALTH_SPEC.txt r3 第四節 4，D-410）。
草稿：稽核部看過才用。

只核欄位名稱、型別與格式，拒絕多出的欄位；不讀任何淨值，不開健康檔以外的檔，也不連網。
用法：python3 -I -B check_health_fields.py <HEALTH 資料夾或單一 json 檔> [...]
結束碼：0＝全部通過；1＝任一份不通過（多一欄、少一欄、型別或格式不符、檔名與線代號不符、讀不到或不是 JSON）。
不通過的檔整份退回，程式只印「哪一份、哪一欄、為什麼」，不印欄位的值。

健康檔格式（JSON 物件，恰好下列七個鍵，不多不少）：
  線代號          字串，須是規格第五節列出的線代號之一，且等於檔名（<線代號>.json）
  最後成功時間    字串，ISO 8601 含時區，例 2026-12-28T07:05:00+08:00；沒有成功過寫 null
  MANIFEST 鏈頭   字串，64 碼小寫十六進位（sha256）；沒有輸入包寫 null
  前綴檢查結果    字串，只能是「通過」「不通過」「未實作」
  檔名            字串陣列：只列輸入包與 MANIFEST，不列淨值檔與判定檔（檔名含禁用字樣即退回）
  sha256          字串陣列：和「檔名」一一對應，每個都是 64 碼小寫十六進位
  成功或失敗      字串，只能是「成功」「失敗」
"""
import json, os, re, sys

LINES = ('SURGE-LIVE', 'MIX-05', 'C4-A', 'C4-B', 'C4-D', 'GOV07c', 'NEW-10', 'S158')   # 規格第五節
FIELDS = ('線代號', '最後成功時間', 'MANIFEST 鏈頭', '前綴檢查結果', '檔名', 'sha256', '成功或失敗')
HEX64 = re.compile(r'^[0-9a-f]{64}$')
ISO = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$')
# 產出檔只列輸入包與 MANIFEST（規格第四節 4）：檔名含下列字樣一律退回
BANNED = re.compile(r'nav|淨值|judge|判定|eval|評估|ret(urn)?s?[._]|報酬|pnl|損益|position|部位|holding|持股|account|帳戶|owner|verdict', re.I)


def check_obj(obj, fname):
    """回傳錯誤訊息清單（空＝通過）。訊息只含欄名與原因，不含值。"""
    errs = []
    if not isinstance(obj, dict):
        return ['最上層不是 JSON 物件']
    keys = list(obj.keys())
    extra = [k for k in keys if k not in FIELDS]
    missing = [k for k in FIELDS if k not in obj]
    if extra: errs.append('多出欄位（整份退回）：%s' % '、'.join(extra))
    if missing: errs.append('缺欄位：%s' % '、'.join(missing))
    if extra or missing:
        return errs
    line = obj['線代號']
    if not isinstance(line, str) or line not in LINES:
        errs.append('線代號 不是規格第五節的線代號')
    elif os.path.basename(fname) != line + '.json':
        errs.append('檔名和線代號不符（應為 <線代號>.json）')
    t = obj['最後成功時間']
    if t is not None and (not isinstance(t, str) or not ISO.match(t)):
        errs.append('最後成功時間 不是含時區的 ISO 8601 字串或 null')
    m = obj['MANIFEST 鏈頭']
    if m is not None and (not isinstance(m, str) or not HEX64.match(m)):
        errs.append('MANIFEST 鏈頭 不是 64 碼小寫十六進位或 null')
    if obj['前綴檢查結果'] not in ('通過', '不通過', '未實作'):
        errs.append('前綴檢查結果 只能是 通過／不通過／未實作')
    if obj['成功或失敗'] not in ('成功', '失敗'):
        errs.append('成功或失敗 只能是 成功／失敗')
    names, shas = obj['檔名'], obj['sha256']
    if not isinstance(names, list) or not all(isinstance(x, str) and x for x in names):
        errs.append('檔名 不是非空字串的陣列')
        names = None
    if not isinstance(shas, list) or not all(isinstance(x, str) and HEX64.match(x) for x in shas):
        errs.append('sha256 不是 64 碼小寫十六進位字串的陣列')
        shas = None
    if names is not None and shas is not None and len(names) != len(shas):
        errs.append('檔名 與 sha256 個數不同')
    if names is not None:
        bad = [i for i, x in enumerate(names) if BANNED.search(x)]
        if bad: errs.append('檔名 第 %s 個含淨值、判定或帳戶類字樣（只准列輸入包與 MANIFEST）' % '、'.join(str(i + 1) for i in bad))
    if obj['成功或失敗'] == '成功' and obj['最後成功時間'] is None:
        errs.append('成功或失敗 寫成功，但最後成功時間是 null')
    return errs


def check_file(path):
    try:
        with open(path, encoding='utf-8') as fh:
            obj = json.load(fh, object_pairs_hook=_no_dup)
    except _Dup as e:
        return ['同一個鍵出現兩次：%s' % e]
    except Exception as e:
        return ['讀不到或不是 JSON（%s）' % type(e).__name__]
    return check_obj(obj, path)


class _Dup(Exception):
    pass


def _no_dup(pairs):
    seen = set()
    for k, _ in pairs:
        if k in seen: raise _Dup(k)
        seen.add(k)
    return dict(pairs)


def main(argv):
    if not argv:
        print(__doc__); return 1
    files = []
    for a in argv:
        if os.path.isdir(a):
            files += sorted(os.path.join(a, f) for f in os.listdir(a) if f.endswith('.json'))
        else:
            files.append(a)
    if not files:
        print('沒有健康檔可核'); return 1
    bad = 0
    for p in files:
        errs = check_file(p)
        if errs:
            bad += 1
            print('退回 %s：%s' % (p, '；'.join(errs)))
        else:
            print('通過 %s' % p)
    print('%d 份通過、%d 份退回' % (len(files) - bad, bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
