# DATAVER_REV_RECHECK：REV-U1／REV-U2 併檔獨立驗收（第 1、2 層並延伸；獨立複核研究員）

台北 2026-12-23 19:53～20:05 執行。

**沒有看 agents/data_ops/build_rev_union.py。** 依據的文字只有兩份：
- S-SURV v4（agents/s_surv_bias/PREREG_DRAFT.txt，commit ce7eb831）第三節；
- REV-U1／U2 DATAVER.txt 第 6 條的規則文字。

各來源檔路徑取自 union_20261223/sources.csv。S154 延伸檔用 agents/data_ops/rebuild_tw_revenue_ext.py 重建，這支是資料組的重建程式，總監指定可用，不是被驗收的程式。

執行條件：只算筆數與營收數值，不涉任何報酬。nice 19，峰值記憶體 2,810 MB，一次執行約 60 秒，不連網。禁讀路徑一律沒有開，runs.jsonl 沒有讀。程式碼附在文末。

## 結論

- **第 1 層（新增鍵）全部相符。** U1 相對 N0 新增 8,503 鍵，與資料組相同。
  - 我依規則文字從各來源重建的補值鍵集合，與 U1 的新增鍵**逐鍵相同**（差集兩邊都是 0）。
  - 各來源補進鍵數相同：A 4,144、F 3,431、T 663、R 193、L 72。
  - 每一列的值都和所記來源的值相同（0 筆不符），旁檔的來源代號也逐列相同（0 筆不符）。
  - 新代號 17 家 698 列，相同。
- **第 2 層（既有列不動）全部相符。**
  - U1 前 398,585 列與 N0 逐行位元組相同，前綴 sha256＝N0 的 sha256（02657e7c…）。
  - U2 前 426,405 列與重建的 S154 延伸檔逐行位元組相同，延伸檔重建 sha256＝7f6df7de…，相符。
  - 順序也相同：比的是逐行，不是集合。
  - 市場欄、名稱欄都包在逐行位元組比對內。
- **U1、U2 的補值逐鍵相同。**
  - 兩檔尾端的 8,503 行逐位元組相同。
  - U2 在 2003～2004 沒有任何補值。
  - 補值月份從 2010-05 到 2026-09。
- **規則文字與實作有四處對不上。** 其中一處會影響主口徑 V_U-DEL，要先裁定；其餘三處不影響補進哪些鍵、補進什麼值。詳見下節。
- **另有一個發現：L 不是當月抓取。** 50 個 L 頁的「出表日期」全部是 115/07/02～115/07/04，也就是 2026 年 7 月重新產生的頁面，不是 2024～2026 各月當時抓下來的（見第 5 點）。

## 對不上的地方

1. **【影響主口徑，請裁定】V_U-DEL 篩選旗標比 PREREG 文字窄。**
   - PREREG 3.3 寫 V_U-DEL「只補後來下市的上市公司（官方終止清單內、終止前為上市）的鍵」。
   - 旁檔的 later_delisted_twse 只在「該月日 K 市場別為上市」時才是 1。
   - 結果：同樣是官方終止清單、終止日晚於該月的公司，有 191 個補進鍵（14 個代號，2011～2021）旗標是 0，會被 V_U-DEL 排除。
   - 這 191 鍵都是「該月沒有日 K」的月份，多半是停牌月：
     - F 150 鍵：市場欄取 F 標記 sii；
     - A 26 鍵、R 14 鍵：市場欄空白；
     - T 1 鍵：市場欄 otc。
   - 這些月份本身不在涵蓋率的分母裡，所以「涵蓋」不受影響。但「37 個月齊全」要往前看 36 個月，所以下降：

     | 年 | U1（ALL） | V_U-DEL |
     |---|---|---|
     | 2015 | 51.3% | 44.2% |
     | 2016 | 55.9% | 47.6% |
     | 2017 | 65.3% | 58.1% |
     | 2019 | 90.7% | 84.0% |

     逐年見下表欄 6。
   - DATAVER 第 10 條的「37 個月齊全：U」是 V_U-ALL 的數字，不是主口徑 V_U-DEL 的數字。S-SURV 揭露時若引用，要另列 V_U-DEL 那一欄。
   - 要裁定的是：旗標照實作（要求當月日 K 為上市），或改照 PREREG 文字（只看官方終止清單與終止日；終止前曾為上市）。我傾向照文字。理由是停牌月的營收在復牌後會進入 D 鏈；排除它們等於在主口徑裡人為製造缺口。
2. **市場欄空白 145 列，其中 R 的 80 列與規則文字不一致。**
   - DATAVER 6(4) 寫：「該月沒有日 K 時取來源標記」。
   - T、F 照做：T 81 列、F 237 列取來源檔的市場。
   - R 是由 T 推算的，T 檔有市場別，但 R 的 80 列留空白。
   - A 本身沒有市場欄，65 列空白，符合文字。
   - 請 MON 確認引擎讀到 market 空白時怎麼處理（例如同月同代號 sii 優先的邏輯）。
3. **代號重用與轉上櫃的分類，有 5 個代號照文字應判轉上櫃，實作判成重用。補值 0 影響。**
   - 照 DATAVER 6(5)「終止日後同代號仍出現在日 K 或基底檔；只在上櫃、且在終止次月內出現＝轉上櫃」，我判：
     - 轉上櫃 13 個：1107、1408、1462、1807、2326、2341、2381、2396、2410、2479、3053、3142、6423；
     - 重用 4 個：1224、1458、2301、2432。
   - 資料組判轉上櫃 8 個、重用 9 個。差在 1408、1462、1807、2326、2410 五個代號：
     - 它們在 N0 終止次月就以上櫃出現。例如 1462 東雲終止 2005-07-05，N0 2005-08 起有上櫃營收；2410 鼎大終止 2007-03-19，N0 2007-04 起上櫃。
     - 本機上櫃日 K 從 2007-07 才開始，所以只看日 K 會晚於次月。
     - 推斷實作在判「次月內出現」時只看日 K，沒有看基底檔。這是推斷，沒有讀程式。
   - 兩種分類下「代號重用而跳過的補值鍵」都是 0，所以 U1、U2 內容不受影響。
   - 但這份清單會被引用：S-SURV 3.5 與 MON 逐家核對都用到，其中 2410 本身就在 10 家「終止後仍有上櫃交易」名單內。請資料組更正清單，或在文字中注明判定只看日 K。
4. **不採值與「沒有任何有效值」的鍵數差 63，補值結果不受影響。**
   - 我列出不採值 191 筆（≤0 共 185 筆、低於 1% 共 6 筆），資料組 128 筆。
   - 資料組的 128 筆全部在我的清單內。多出的 63 筆都是 R、都在 2012-12：它們由 2013-01 的 T 檔「上月營收」欄推回，值是 0 或空白。
   - 推斷資料組的 R 沒有用 2013-01 檔去推 2012-12。這也是推斷，沒有讀程式。
   - 這 63 鍵本來就不會補（無論算不算，都沒有有效值），所以我「沒有任何有效值的鍵」是 174 = 111 + 63。
   - 異常值規則中，「前後 12 個月」含不含當月本身，兩種讀法結果相同。
   - 建議 DATAVER 6(1) 寫明 R1 的月份範圍：2011-01～2012-11，或到 2012-12。
5. **L（leochen 頁）不是當月抓取（新發現）。**
   - 50 個國內彙總頁（上市 25、上櫃 25，2024-05～2026-05）頁內「出表日期」全部是 115/07/02～115/07/04。
   - 也就是說，這些頁是 MOPS 在 2026-07 重新產生的，不是各月當時的版本。檔名中的 20240617 等日期不是 MOPS 的出表日期。
   - 影響：
     - S-SURV v4 把 L 排在 F 前面，理由是「當月抓取」；我在 12-24 POSITION 1.4 第 1 點建議用 L 量偷看風險，前提也是 L 為當月版本。這兩點的前提都不成立。
     - 依上游 README 的說法，MOPS 彙總頁會用產生當下的公司清單重繪。2026-07 以前就下市的公司，可能已經不在這些頁上。
   - L 只補了 72 列，影響小。但 PREREG 與我 POSITION 中「L＝當月抓取」的說法要改。我的 POSITION 會另行加更正註記。
6. **排除計數的口徑差（不影響補值）：**

   | 項目 | 本檔 | 資料組 | 說明 |
   |---|---|---|---|
   | KY 代號 | 145 個 | 146 個 | 跳過的鍵 17,595 對 17,591，差 4；排除順序不同所致 |
   | 存託憑證代號 | 14 個（含非四碼） | 26 個 | 跳過的鍵 178 對 178，相同 |
   | 範圍外 | 29,856 鍵 | 30,048 鍵 | 我先限四碼代號才計數；資料組另含非普通股代號 |

   補進的鍵集合逐鍵相同，所以這些計數差不影響結果。

## 「後來下市的上市公司」逐年涵蓋與 37 個月齊全（自算）

口徑：
- 母體：當月日 K 有列的四碼代號（同月兩市場時算上市），且屬上市；
- 後來下市：官方終止日晚於該月最後一天；
- 排除 KY 與存託憑證：KY＝任一來源、N0 或日 K 名稱含「KY」；存託憑證＝代號 91 開頭，或名稱以 DR 結尾；
- 37 個月齊全：該月與前 36 個月都有營收鍵。

欄 2～6 是本檔數字，欄 7～8 是資料組與 MON 的數字，欄 9 是不排除 KY／DR 時的分母。

| 年 | 分母（排除 KY／DR） | N0 涵蓋 | U1 涵蓋 | 37 齊全 U1（ALL） | 37 齊全 V_U-DEL（照旁檔旗標） | 資料組 DATAVER 第 10 條（分母：N0 → U；37 齊全 U） | MON_COVERAGE_UNION 第二節（分母：併檔；37 齊全 現用 → 併檔） | 不排除 KY／DR 的分母 |
|---|---|---|---|---|---|---|---|---|
| 2007 | 895 | 771/895=86.1% | 771/895=86.1% | 0/895=0.0% | 0/895=0.0% | 931：82.8% → 82.8%；37 齊全 0.0% | — | 931 |
| 2008 | 835 | 788/835=94.4% | 788/835=94.4% | 698/835=83.6% | 698/835=83.6% | 864：91.2% → 91.2%；37 齊全 80.8% | — | 864 |
| 2009 | 838 | 745/838=88.9% | 745/838=88.9% | 639/838=76.3% | 639/838=76.3% | 871：85.5% → 85.5%；37 齊全 73.4% | — | 878 |
| 2010 | 797 | 618/797=77.5% | 627/797=78.7% | 554/797=69.5% | 554/797=69.5% | 833：74.2% → 75.3%；37 齊全 66.5% | — | 869 |
| 2011 | 738 | 559/738=75.7% | 663/738=89.8% | 589/738=79.8% | 580/738=78.6% | 762：73.4% → 87.0%；37 齊全 77.3% | 738：77.9%；37 齊全 13.7→13.7% | 807 |
| 2012 | 716 | 573/716=80.0% | 601/716=83.9% | 562/716=78.5% | 548/716=76.5% | 735：78.0% → 81.8%；37 齊全 76.5% | 716：79.5%；37 齊全 10.1→10.1% | 825 |
| 2013 | 698 | 12/698=1.7% | 327/698=46.8% | 300/698=43.0% | 288/698=41.3% | 707：1.7% → 46.3%；37 齊全 42.4% | 698：46.8%；37 齊全 2.6→12.0% | 815 |
| 2014 | 676 | 12/676=1.8% | 343/676=50.7% | 301/676=44.5% | 298/676=44.1% | 676：1.8% → 50.7%；37 齊全 44.5% | 676：50.7%；37 齊全 1.8→33.9% | 800 |
| 2015 | 643 | 12/643=1.9% | 430/643=66.9% | 330/643=51.3% | 284/643=44.2% | 643：1.9% → 66.9%；37 齊全 51.3% | 643：66.9%；37 齊全 1.9→48.5% | 797 |
| 2016 | 576 | 12/576=2.1% | 428/576=74.3% | 322/576=55.9% | 274/576=47.6% | 576：2.1% → 74.3%；37 齊全 55.9% | 576：74.5%；37 齊全 2.1→55.7% | 736 |
| 2017 | 496 | 12/496=2.4% | 432/496=87.1% | 324/496=65.3% | 288/496=58.1% | 496：2.4% → 87.1%；37 齊全 65.3% | 496：87.1%；37 齊全 2.4→65.3% | 669 |
| 2018 | 431 | 12/431=2.8% | 414/431=96.1% | 386/431=89.6% | 376/431=87.2% | 431：2.8% → 96.1%；37 齊全 89.6% | 431：96.1%；37 齊全 2.8→89.1% | 591 |
| 2019 | 356 | 12/356=3.4% | 343/356=96.3% | 323/356=90.7% | 299/356=84.0% | 356：3.4% → 96.3%；37 齊全 90.7% | — | 495 |
| 2020 | 315 | 12/315=3.8% | 306/315=97.1% | 290/315=92.1% | 269/315=85.4% | 315：3.8% → 97.1%；37 齊全 92.1% | — | 428 |
| 2021 | 238 | 12/238=5.0% | 236/238=99.2% | 222/238=93.3% | 218/238=91.6% | 238：5.0% → 99.2%；37 齊全 93.3% | — | 316 |
| 2022 | 174 | 12/174=6.9% | 170/174=97.7% | 160/174=92.0% | 148/174=85.1% | 174：6.9% → 97.7%；37 齊全 92.0% | — | 210 |
| 2023 | 135 | 12/135=8.9% | 130/135=96.3% | 111/135=82.2% | 99/135=73.3% | 135：8.9% → 96.3%；37 齊全 82.2% | 135：96.3%；37 齊全 8.9→82.2% | 147 |
| 2024 | 108 | 20/108=18.5% | 103/108=95.4% | 83/108=76.9% | 73/108=67.6% | 108：18.5% → 95.4%；37 齊全 76.9% | 108：95.4%；37 齊全 18.5→77.8% | 120 |
| 2025 | 82 | 24/82=29.3% | 75/82=91.5% | 59/82=72.0% | 59/82=72.0% | 82：29.3% → 91.5%；37 齊全 72.0% | 82：91.5%；37 齊全 29.3→73.2% | 94 |
| 2026 | 24 | 9/24=37.5% | 21/24=87.5% | 16/24=66.7% | 16/24=66.7% | 24：37.5% → 87.5%；37 齊全 66.7% | — | 28 |

### 分母差異的說明

- **與資料組比：分子完全相同，只有分母不同。**
  - 我的分子＝資料組比例 × 資料組分母（四捨五入後）。例如：
    - 2011 年 U 涵蓋：762 × 87.0% ≈ 663，等於本檔 663/738；
    - 2011 年 37 個月齊全：762 × 77.3% ≈ 589，等於本檔 589/738；
    - 2013 年：707 × 42.4% ≈ 300，等於本檔 300/698。
  - 分母差（資料組 − 本檔）：2007 年 36、2008 年 29、2009 年 33、2010 年 36、2011 年 24、2012 年 19、2013 年 9；2014 年起為 0。
  - 差額正好是代號 91 開頭、但名稱不以 DR 結尾的存託憑證。例如 9101 福雷電、9102 東亞科、9104 萬宇科、9151 旺旺：2007 年被排除的 36 個公司月全是這類；2013 年的 9 個是 9151 旺旺（2013-10 終止）。
  - 這些代號在 N0 沒有任何營收，所以資料組的分母較大、比例較低。
  - 推斷：資料組的涵蓋表只用「名稱以 DR 結尾」排除，沒有套用自己 6(6) 寫的「代號 91 開頭」。補值規則本身有套用（跳過的鍵 178 相同）。
  - 建議涵蓋表改用與補值相同的排除口徑。改了以後，2011～2013 的比例會略高，就是本檔欄 2～5。
- **與 MON 比：**
  - MON 2011～2018 的分母（738、716、698、676、643、576、496、431）和本檔逐年相同。
  - 涵蓋比例：2013 年 46.8%、2014 年 50.7%、2015 年 66.9%、2017 年 87.1%、2018 年 96.1% 相同。
  - 2011、2012、2016 不同。MON 的數字是 R（推算值）加入之前、而且用的是 D-299 當時的併檔組合：2011 年 77.9% 對本檔 89.8%，2016 年 74.5% 對本檔 74.3%。
  - 37 個月齊全的 74.8／76.7／45.0／42.6%（MON 第四節第 4 點）是 MON 加入 R 後的推算值。本檔 2011～2014 是 79.8／78.5／43.0／44.5%（ALL）。兩者的來源集合與排除口徑都不同，不能逐位對照。
  - MON 第二節表內的 37 個月齊全，2011～2012「13.7→13.7、10.1→10.1」是 R 加入前的併檔，和現在的 U1 也不是同一版本。
- **與我 12-23 COVERAGE_RECHECK（N0、不排除 KY／DR）比：** 「不排除」欄的分母 931、864、878、869、807、825、815、800 …，和當時逐年相同。

## 驗收項目清單

| 項目 | 結果 |
|---|---|
| N0 sha256 | 02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898（相符） |
| U1 解壓後 sha256 | ab734b2c693a69f22198e2adbad923a9f536ffc2e7ea70da20e3e99f0440a0bb（與 DATAVER 相同） |
| U2 解壓後 sha256（兩個分割檔串接後解壓） | ad43668c033a5395c801f137349d0a4fe583be2db1d4403dad126eb3b06150d8（與 REV-U2 DATAVER 相同） |
| S154 延伸檔重建 sha256 | 7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6（相符） |
| 重複鍵 | N0、U1、U2、延伸檔全部 0 |
| N0 ⊆ U1、延伸檔 ⊆ U2 | 是 |
| 新增鍵 | U1 8,503；U2 8,503；兩集合相同；U2 新增鍵早於 2005 的 0 個 |
| 既有列逐行位元組相同、順序相同 | U1 對 N0：是；U2 對延伸檔：是 |
| U1、U2 尾端補值行逐位元組相同 | 是 |
| 依規則重建的補值鍵集合＝U1 新增鍵 | 是（差集 0／0） |
| 補值的值＝所記來源的值 | 8,503／8,503 |
| 來源代號＝旁檔 | 8,503／8,503 |
| 市場欄取當月日 K | 8,040 列可由日 K 決定，全部相同；其餘 463 列見上節第 2 點 |
| 新代號 | 17 家 698 列（相同） |
| later_delisted_twse＝1 | 3,714 列（與旁檔相同）；但照 PREREG 文字應為 3,905 列，見上節第 1 點 |

## 附：程式

scratchpad 版 recheck_union.py，sha256 前 16 碼 68da0727ea842407。

用法：`nice -n 19 python3 -I -B recheck_union.py <research 目錄> <重建的 tw_revenue_ext.csv> out.json`。

本文的 later_delisted_twse 3,905／3,714 對照與 191 鍵細分、市場欄空白 145 列的來源細分（R 80、A 65）、5 個轉上櫃代號的逐家查核，是另外用一次性命令列檢查算出的，沒有收進這支程式。程式內的 market_mismatch 計數同樣是 145，但它的來源細分不可用：A 列沒有來源標記，程式誤把空值當成有標記，所以把這 65 列歸到 A 的方式不對。

```python
"""DATAVER REV-U1/U2 獨立驗收（不看 build_rev_union.py）。只算筆數與數值。
python3 -I -B recheck_union.py <research 目錄> <ext 檔> <輸出 json>
"""
import sys, os, re, glob, json, gzip, hashlib, io, resource
import pandas as pd, numpy as np
RS, EXT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
R = lambda p: os.path.join(RS, p)
res = {}
sha = lambda b: hashlib.sha256(b).hexdigest()

# ---------- 讀檔（位元組） ----------
n0b = gzip.decompress(open(R('raw/revenue_strategy/tw_revenue_ae3126d.csv.gz'), 'rb').read())
u1b = gzip.decompress(open(R('agents/data_ops/dataver/REV-U1/tw_revenue_U1.csv.gz'), 'rb').read())
u2b = gzip.decompress(b''.join(open(f, 'rb').read() for f in sorted(glob.glob(R('agents/data_ops/dataver/REV-U2/tw_revenue_U2.csv.gz.part*')))))
extb = open(EXT, 'rb').read()
res['sha'] = {'N0': sha(n0b), 'U1': sha(u1b), 'U2': sha(u2b), 'EXT': sha(extb)}

# ---------- L2：既有列前綴逐位元組相同、順序相同 ----------
def prefix_check(base, full):
    bl = base.split(b'\n'); fl = full.split(b'\n')
    if bl[-1] == b'': bl = bl[:-1]
    if fl[-1] == b'': fl = fl[:-1]
    same = fl[:len(bl)] == bl
    pre = b'\n'.join(fl[:len(bl)]) + b'\n'
    return {'base_lines': len(bl), 'full_lines': len(fl), 'prefix_lines_identical': same,
            'prefix_sha_equals_base_sha': sha(pre) == sha(base), 'added_lines': len(fl) - len(bl)}, fl[len(bl):]
res['L2_U1_vs_N0'], u1_tail = prefix_check(n0b, u1b)
res['L2_U2_vs_EXT'], u2_tail = prefix_check(extb, u2b)
res['tails_identical_U1_U2'] = (u1_tail == u2_tail)

rd = lambda b: pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False)
N0, U1, U2, EX = rd(n0b), rd(u1b), rd(u2b), rd(extb)
for nm, d in (('N0', N0), ('U1', U1), ('U2', U2), ('EXT', EX)):
    d['m'] = d['month'].str[:7]
    res.setdefault('dup_keys', {})[nm] = int(d.duplicated(['m', 'code']).sum())
key = lambda d: set(zip(d['m'], d['code']))
kN0, kU1, kU2, kEX = key(N0), key(U1), key(U2), key(EX)
add1 = kU1 - kN0; add2 = kU2 - kEX
res['L1'] = {'N0_subset_U1': kN0 <= kU1, 'EXT_subset_U2': kEX <= kU2, 'added_U1': len(add1), 'added_U2': len(add2),
             'added_sets_equal': add1 == add2, 'added_U2_before_2005': sum(1 for m, c in add2 if m < '2005-01'),
             'added_U1_min_month': min(m for m, c in add1), 'added_U1_max_month': max(m for m, c in add1)}
A1 = U1.iloc[len(N0):].copy(); A2 = U2.iloc[len(EX):].copy()
res['L1']['added_rows_values_identical_U1_U2'] = bool((A1[['month', 'market', 'code', 'name', 'revenue_k_twd']].reset_index(drop=True)
                                                       == A2[['month', 'market', 'code', 'name', 'revenue_k_twd']].reset_index(drop=True)).all().all())

# ---------- 來源（依 PREREG v4 3.2 與 DATAVER 6 文字自行解析） ----------
rows = []  # (src, m, code, value(str), name, srcmkt)
T = {}
for f in sorted(glob.glob(R('raw/tsd_extra/revenue_raw/first/early/revenue/*.csv.gz')) + glob.glob(R('raw/tsd_extra/revenue_raw/first/mops/revenue_hist/*.csv.gz'))):
    if 'esb' in f: continue
    d = pd.read_csv(f, dtype=str, keep_default_na=False)
    mk = {'twse': 'sii', 'tpex': 'otc'}[os.path.basename(f).split('_')[1].split('.')[0]]
    ym = os.path.basename(f)[:7]
    T[(ym, mk)] = d
    for c, n, v in zip(d['stock_id'], d['name'], d['當月營收']):
        rows.append(('T', ym, c, v, n, mk))
nxt = lambda ym: (pd.Period(ym, 'M') + 1).strftime('%Y-%m')
# R：2011～2012
for p in pd.period_range('2011-01', '2012-12', freq='M'):
    ym = p.strftime('%Y-%m')
    for mk in ('sii', 'otc'):
        got = {}
        d1 = T.get((nxt(ym), mk))
        if d1 is not None:
            for c, n, v in zip(d1['stock_id'], d1['name'], d1['上月營收']):
                got.setdefault(c, ('R1', v, n))
        if ym.endswith('-01'):
            d2 = T.get((nxt(ym), mk)); d3 = T.get((nxt(nxt(ym)), mk))
            if d2 is not None:
                for c, n, a, b in zip(d2['stock_id'], d2['name'], d2['當月累計營收'], d2['當月營收']):
                    try: got.setdefault(c, ('R2', str(float(a) - float(b)), n))
                    except ValueError: pass
            if d3 is not None:
                for c, n, a, b, e in zip(d3['stock_id'], d3['name'], d3['當月累計營收'], d3['當月營收'], d3['上月營收']):
                    try: got.setdefault(c, ('R3', str(float(a) - float(b) - float(e)), n))
                    except ValueError: pass
        for c, (sub, v, n) in got.items():
            rows.append(('R', ym, c, v, n, mk))
A = pd.read_csv(R('agents/o_rev_survivorship/src_taiwanan.csv'), dtype=str, keep_default_na=False)
for c, n, ym, v in zip(A['code'], A['name'], A['ym'], A['rev']):
    rows.append(('A', ym, c, v, n, None))
LD = '/home/user/leochen0727/tdcc-weekly-report/data/monthly_revenue_history/raw/mops_html'
lprint = {}
for f in sorted(glob.glob(LD + '/monthly_revenue_html_*_0_*.html')):
    t = open(f, 'rb').read().decode('cp950', 'replace')
    mk = 'sii' if '_listed_0_' in f else 'otc'
    yyyymm = f[-11:-5]; ym = yyyymm[:4] + '-' + yyyymm[4:]
    mm = re.search(r'出表日期：\s*([0-9/]+)', t); lprint[os.path.basename(f)] = mm.group(1) if mm else None
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', t, flags=re.S | re.I):
        c = [re.sub(r'<[^>]+>', '', x).replace('&nbsp;', '').strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', r, flags=re.S | re.I)]
        if len(c) >= 3 and re.fullmatch(r'\d{4}', c[0]):
            rows.append(('L', ym, c[0], c[2].replace(',', ''), c[1], mk))
res['L_print_dates'] = sorted(set(lprint.values()))
F = pd.read_csv(R('raw/alt/upstream_revenue_delisted/20261223/revenue_delisted.csv'), dtype=str, keep_default_na=False)
for c, n, mk, ym, v in zip(F['stock_id'], F['name'], F['market'], F['period'], F['revenue_k']):
    rows.append(('F', ym, c, v, n, {'twse': 'sii', 'tpex': 'otc'}.get(mk, 'emerging')))
S = pd.DataFrame(rows, columns=['src', 'm', 'code', 'v', 'name', 'smkt'])
del rows
S['val'] = pd.to_numeric(S['v'], errors='coerce')
res['src_rows_raw'] = S.src.value_counts().to_dict()

# ---------- 日 K：每月市場、名稱、首末 ----------
dk = []
a = pd.read_csv(R('raw/pre2015/asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype={'code': str})
a = a[a.date < '2015-01-01']; a['mkt'] = 'sii'; a['name'] = ''; dk.append(a)
for f in glob.glob(R('raw/ext_tpex_hist/tables/daily/*/*.parquet')):
    o = pd.read_parquet(f, columns=['date', 'code', 'name']); o['date'] = o['date'].astype(str); o = o[o.date < '2015-01-01']; o['mkt'] = 'otc'; dk.append(o)
for f in glob.glob(R('raw/tsd_extra/daily/*/*.parquet')):
    t = pd.read_parquet(f, columns=['date', 'code', 'name', 'market']); t = t[t.market.isin(['twse', 'tpex'])]
    t['date'] = t['date'].astype(str); t['mkt'] = t.market.map({'twse': 'sii', 'tpex': 'otc'}); dk.append(t[['date', 'code', 'name', 'mkt']])
DK = pd.concat(dk, ignore_index=True); del dk
DK = DK[DK.code.str.fullmatch(r'[1-9]\d{3}')]
DK['m'] = DK.date.str[:7]
dkm = DK[['m', 'code', 'mkt']].drop_duplicates()
mk_by = dkm.groupby(['m', 'code']).mkt.agg(lambda s: ','.join(sorted(set(s)))).to_dict()
dk_names = DK.groupby('code').name.agg(lambda s: set(s)).to_dict()

# ---------- 規則 ----------
okc = S.code.str.fullmatch(r'[1-9]\d{3}')
allnames = {}
for c, n in zip(S.code, S.name): allnames.setdefault(c, set()).add(n)
for c, n in zip(N0.code, N0.name): allnames.setdefault(c, set()).add(n)
for c, ns in dk_names.items(): allnames.setdefault(c, set()).update(ns)
KY = {c for c, ns in allnames.items() if any('KY' in (x or '') for x in ns)}
DR = {c for c, ns in allnames.items() if c.startswith('91') or any((x or '').strip().endswith('DR') for x in ns)}
dl = json.load(open(R('raw/official/twse_openapi_delist/20261223/suspendListing.json'), encoding='utf-8'))
def roc(s):
    y, mo, d = s.split('/'); return f'{int(y)+1911:04d}-{mo}-{d}'
E = {e['Code']: roc(e['DelistingDate']) for e in dl}
# 代號重用：終止日後同代號仍出現（日 K 或基底），只在上櫃且終止次月內出現＝轉上櫃；其餘＝重用
after = {}
DKe = DK[DK.code.isin(set(E))]
for c, e in E.items():
    em = e[:7]
    dd = DKe[(DKe.code == c) & (DKe.date > e)]
    nb = N0[(N0.code == c) & (N0.m > em)]
    if len(dd) == 0 and len(nb) == 0: continue
    mk = set(dd.mkt) | set(nb.market)
    first = min(list(dd.m) + list(nb.m))
    after[c] = ('transfer' if mk == {'otc'} and first <= nxt(em) else 'reuse', e)
res['code_after_delist'] = {'transfer': sorted(c for c, (k, _) in after.items() if k == 'transfer'),
                            'reuse': sorted(c for c, (k, _) in after.items() if k == 'reuse')}
reuse = {c: e[:7] for c, (k, e) in after.items() if k == 'reuse'}

sc = S[okc].copy()
excl = {}
inN = set(zip(N0.m, N0.code))
sc['inN'] = [(m, c) in inN for m, c in zip(sc.m, sc.code)]
cand = sc[~sc.inN]
lo, hi = '2005-01', N0.m.max()
excl['out_of_range_keys'] = len(set(zip(cand[(cand.m < lo) | (cand.m > hi)].m, cand[(cand.m < lo) | (cand.m > hi)].code)))
cand = cand[(cand.m >= lo) & (cand.m <= hi)]
k = lambda d: set(zip(d.m, d.code))
excl['emerging_F_keys'] = len(k(cand[cand.smkt == 'emerging']) - k(cand[cand.smkt != 'emerging']))
cand = cand[cand.smkt != 'emerging']
excl['KY_codes_total'] = len(KY); excl['KY_keys'] = len(k(cand[cand.code.isin(KY)])); excl['KY_codes_hit'] = int(cand[cand.code.isin(KY)].code.nunique())
cand = cand[~cand.code.isin(KY)]
excl['DR_codes_total'] = len(DR); excl['DR_keys'] = len(k(cand[cand.code.isin(DR)])); excl['DR_codes_hit'] = int(cand[cand.code.isin(DR)].code.nunique())
cand = cand[~cand.code.isin(DR)]
ru = np.array([(c in reuse and m <= reuse[c]) for m, c in zip(cand.m, cand.code)])
excl['reuse_keys'] = len(k(cand[ru])); cand = cand[~ru]
res['exclusions'] = excl

# 異常值：參考＝同代號、m±12（不含 m）的所有來源（含 N0）值；中位數；≥3 個
ref = pd.concat([sc[['m', 'code', 'val']], pd.DataFrame({'m': N0.m, 'code': N0.code, 'val': pd.to_numeric(N0.revenue_k_twd, errors='coerce')})])
ref = ref[ref.val > 0]
refd = {}
for c, g in ref.groupby('code'):
    refd[c] = g.groupby('m').val.apply(list).to_dict()
def refmed(c, m, variant):
    d = refd.get(c, {}); p = pd.Period(m, 'M'); vals = []
    for i in range(-12, 13):
        if i == 0 and variant == 'excl_m': continue
        vals += d.get((p + i).strftime('%Y-%m'), [])
    return (np.median(vals), len(vals)) if vals else (None, 0)
pri = {'T': 0, 'R': 1, 'A': 2, 'L': 3, 'F': 4}
cand = cand.assign(p=cand.src.map(pri)).sort_values(['m', 'code', 'p'])
out = {}
for variant in ('excl_m', 'incl_m'):
    chosen, rejected, none_keys = {}, [], 0
    for (m, c), g in cand.groupby(['m', 'code'], sort=False):
        got = None
        for src, v, val, n, smk in zip(g.src, g.v, g.val, g.name, g.smkt):
            if not (val > 0):
                rejected.append((m, c, src, 'le0')); continue
            md, nref = refmed(c, m, variant)
            if nref >= 3 and val < 0.01 * md:
                rejected.append((m, c, src, 'lt1pct')); continue
            got = (src, val, n, smk); break
        if got: chosen[(m, c)] = got
        else: none_keys += 1
    out[variant] = (chosen, rejected, none_keys)
    res.setdefault('fill', {})[variant] = {'filled_keys': len(chosen), 'rejected_values': len(rejected),
        'rejected_by_reason': pd.Series([r[3] for r in rejected]).value_counts().to_dict() if rejected else {},
        'keys_with_no_valid_value': none_keys,
        'by_source': pd.Series([v[0] for v in chosen.values()]).value_counts().to_dict(),
        'keyset_equals_U1_added': set(chosen) == add1,
        'only_mine': len(set(chosen) - add1), 'only_U1': len(add1 - set(chosen))}

# 與 U1 補值列逐鍵比對（以 excl_m 為主）
chosen = out['excl_m'][0]
pv = pd.read_csv(R('agents/data_ops/dataver/REV-U1/provenance_U1.csv.gz'), dtype=str, keep_default_na=False)
pv['m'] = pv.month.str[:7]
psrc = dict(zip(zip(pv.m, pv.code), pv.source))
res['provenance_by_source'] = pv.source.value_counts().to_dict()
A1['m'] = A1.month.str[:7]
vmis = smis = mmis = 0; ex_v = []
mk_known = 0
for m, c, v, mk in zip(A1.m, A1.code, A1.revenue_k_twd, A1.market):
    g = chosen.get((m, c))
    if g is None: continue
    if abs(float(v) - g[1]) > 1e-6:
        vmis += 1
        if len(ex_v) < 10: ex_v.append([m, c, v, g[0], g[1]])
    if psrc.get((m, c)) != g[0]: smis += 1
    dm = mk_by.get((m, c))
    exp_mk = dm if dm in ('sii', 'otc') else (g[3] if g[3] else None)
    if dm in ('sii', 'otc'): mk_known += 1
    if exp_mk is not None and mk != exp_mk: mmis += 1
res['U1_rowcheck'] = {'value_mismatch': vmis, 'value_mismatch_examples': ex_v, 'source_mismatch_vs_provenance': smis,
                      'market_mismatch': mmis, 'market_from_dailyk_rows': mk_known,
                      'market_dailyk_two_markets_rows': sum(1 for (m, c) in add1 if mk_by.get((m, c), '').count(',') == 1)}

# ---------- 涵蓋：後來下市上市公司（終止日晚於該月最後一天）、排除 KY／DR；37 個月齊全 ----------
pop = dkm.copy()
pop = pop.sort_values('mkt', ascending=False).drop_duplicates(['m', 'code'])
pop = pop[(pop.m <= hi)]
def nextmonth1(m): return (pd.Period(m, 'M') + 1).strftime('%Y-%m-01')
pop['ld'] = [(c in E and E[c] >= nextmonth1(m)) for m, c in zip(pop.m, pop.code)]
pop = pop[(pop.mkt == 'sii') & pop.ld]
setN = kN0; setU = kU1
def full37(S_, m, c):
    p = pd.Period(m, 'M')
    return all(((p - i).strftime('%Y-%m'), c) in S_ for i in range(37))
cov = {}
for variant, ex in (('no_excl', set()), ('excl_KY_DR', KY | DR)):
    q = pop[~pop.code.isin(ex)]
    for y, g in q.groupby(q.m.str[:4]):
        if y < '2007': continue
        keys = list(zip(g.m, g.code))
        cov.setdefault(variant, {})[y] = {'den': len(keys), 'N0': sum(k_ in setN for k_ in keys), 'U1': sum(k_ in setU for k_ in keys),
                                          'full37_N0': sum(full37(setN, m, c) for m, c in keys), 'full37_U1': sum(full37(setU, m, c) for m, c in keys)}
res['coverage_later_delisted_twse'] = cov
res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
print('ok')

# ---- 診斷：2007、2013 被排除的上市後來下市代號 ----
diag = {}
for y in ('2007', '2009', '2011', '2013'):
    q = pop[(pop.m.str[:4] == y) & pop.code.isin(KY | DR)]
    diag[y] = {'KY': sorted(set(q.code) & KY), 'DR': sorted(set(q.code) & DR - KY), 'cm_KY': int(q.code.isin(KY).sum()), 'cm_DR_only': int((q.code.isin(DR) & ~q.code.isin(KY)).sum())}
res['diag_excluded'] = diag
res['DR_list'] = sorted(DR); res['KY_sample_names'] = {c: sorted(x for x in allnames[c] if x and 'KY' in x)[:2] for c in sorted(diag['2007']['KY'])[:20]}
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
rej = out['excl_m'][1]
rv = pd.read_csv(R('agents/data_ops/dataver/union_20261223/rejected_values.csv'), dtype=str)
theirs = set(zip(rv.month, rv.code, rv.source))
mine = set((m, c, s) for m, c, s, _ in rej)
res['rej_cmp'] = {'mine': len(rej), 'mine_unique': len(mine), 'theirs': len(rv), 'both': len(mine & theirs),
                  'only_mine_by_src': pd.Series([s for m, c, s in mine - theirs]).value_counts().to_dict(),
                  'only_theirs_by_src': pd.Series([s for m, c, s in theirs - mine]).value_counts().to_dict(),
                  'only_mine_examples': sorted(mine - theirs)[:12], 'only_theirs_examples': sorted(theirs - mine)[:12],
                  'theirs_reason': rv.reason.value_counts().to_dict()}
# 補值列 market 不符的例子
ex = []
for m, c, mk in zip(A1.m, A1.code, A1.market):
    g = chosen.get((m, c)); dm = mk_by.get((m, c))
    exp = dm if dm in ('sii', 'otc') else (g[3] if g and g[3] else None)
    if exp is not None and mk != exp: ex.append((m, c, mk, exp, dm, g[0] if g else None))
res['mkt_mis'] = {'n': len(ex), 'by_src': pd.Series([e[5] for e in ex]).value_counts().to_dict(), 'dk_known': sum(1 for e in ex if e[4]), 'ex': ex[:8]}
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
pv2 = pv[pv.later_delisted_twse == '1']
setDEL = kN0 | set(zip(pv2.m, pv2.code))
q = pop[~pop.code.isin(KY | DR)]
dd = {}
for y, g in q.groupby(q.m.str[:4]):
    if y < '2007': continue
    keys = list(zip(g.m, g.code))
    dd[y] = {'den': len(keys), 'DEL': sum(k_ in setDEL for k_ in keys), 'full37_DEL': sum(full37(setDEL, m, c) for m, c in keys)}
res['coverage_V_U_DEL'] = dd
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
```
