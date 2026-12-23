# 公開資訊觀測站上櫃月營收彙總頁（chijiun 的 repo 內的原始頁）備份（D-308 ①，資料組，2026-12-23）

**來源**
- 本機 /home/user/chijiun/tuc-6274-financial-forecast（研究倉庫外）的 data/raw/mops_monthly/：274 頁 MOPS 上櫃國內彙總頁，民國 92-12～115-09。
- 同層 data/raw/manifest.csv 記了每頁的官方網址、抓取時間與 sha256。
- 該 repo 的 git remote 是 https://github.com/ChiJiun/tuc-6274-financial-forecast，本機 HEAD 為 83701d22c08f（2026-10-11）。
- 274 頁的 sha256 與該 manifest 逐頁相符（D-293 已驗）。

**存法**
- 每檔 `gzip -n -9`，不記檔名與時間，所以重做會得到同樣位元組。
- 保留「/home/user/chijiun/tuc-6274-financial-forecast/」之後的相對路徑，檔名加 .gz。
- 共 275 檔，全部 < 5 MB，合計約 9.9 MB。
- MANIFEST.csv 列出每檔的原始路徑、原始位元組數、原始 sha256、gz 的 sha256、官方網址。

**還原（不覆蓋已存在的檔）**
```bash
V=research/tw_stock_selection/raw/ext_vendor/chijiun_mops_monthly; D=/home/user/chijiun/tuc-6274-financial-forecast
cd /home/user/- && for g in $(cd $V && find data -name '*.gz'); do
  o="$D/${g%.gz}"; [ -e "$o" ] && continue; mkdir -p "$(dirname "$o")"; gzip -dc "$V/$g" > "$o"; done
# 驗證：MANIFEST.csv 第 1 欄是原路徑、第 4 欄是原 sha256
tail -n +2 $V/MANIFEST.csv | awk -F, '{print $4"  "$1}' | sha256sum -c - | grep -v ': OK$' || echo 全部 OK
```
