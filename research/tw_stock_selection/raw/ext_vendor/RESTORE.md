# ext_vendor：研究倉庫外的必要資料檔備份與還原（D-303 ③，資料組，2026-12-23）

## 為什麼有這個目錄

現行程式會直接讀幾個不在研究倉庫裡的檔，例如 `stlib.REV_CSV` 寫死 `/home/user/niklavsd/...`。這些位置不是 git 倉庫、也沒有遠端，雲端環境一回收就會消失。

這裡把那些檔**原樣**收進研究倉庫：
- 位元組完全相同，路徑保留「/home/user/ 之後」的相對路徑。
- 不改任何程式的讀取路徑。
- 原檔沒有動。

清單與 sha256 見 `MANIFEST.csv`。

## 環境重建後怎麼放回原路徑

在研究倉庫根目錄（`/home/user/-`）執行：

```bash
V=research/tw_stock_selection/raw/ext_vendor
# 1) 單檔：照相對路徑複製回 /home/user/
for f in jonatw/finlab-txd/data/raw/etf_0050.csv jonatw/finlab-txd/data/raw/taiex_twii.csv \
         stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv \
         chijiun/tuc-6274-financial-forecast/data/raw/mops_monthly/t21sc03_107_10_0.html; do
  [ -e "/home/user/$f" ] && { echo "已存在，不覆蓋：/home/user/$f"; continue; }
  mkdir -p "/home/user/$(dirname "$f")" && cp -p "$V/$f" "/home/user/$f"
done
# 2) 分割檔：照編號串接還原（超過 5 MB 的檔用 split -b 4000000 切過）
f=niklavsd/bottleneck-signals/data/processed/tw_revenue.csv
if [ -e "/home/user/$f" ]; then echo "已存在，不覆蓋：/home/user/$f"
else mkdir -p "/home/user/$(dirname "$f")" && cat "$V/$f".part0[0-3] > "/home/user/$f"; fi
# 3) 驗證：每一列都要印 OK
( cd /home/user && sha256sum -c - ) <<'SUMS'
02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898  niklavsd/bottleneck-signals/data/processed/tw_revenue.csv
771fabfbe0a3165cd1729f8023992acff7bb61a16f078fa082f027ae422bcdab  jonatw/finlab-txd/data/raw/etf_0050.csv
648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20  jonatw/finlab-txd/data/raw/taiex_twii.csv
6edf1116538ee9d811710fe9f46a01009e5c948fcc7b77b170481afdb8046489  stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv
1fb55c7bf25c6d17fd3e249a3733f7746c37f97f333c1e99ed544ba83d38f9ab  chijiun/tuc-6274-financial-forecast/data/raw/mops_monthly/t21sc03_107_10_0.html
SUMS
```

- 腳本**不覆蓋**已存在的檔。原路徑若已有檔、但 sha256 不符，代表那是另一個版本：先停下來回報，不要直接換掉。
- 月營收檔另有 gzip 封存版 `raw/revenue_strategy/tw_revenue_ae3126d.csv.gz`，解壓後的 sha256 與上表相同，可以互相核對。

## 不在這一批的倉庫外檔

研究題用到、但現行程式不用的倉庫外檔，例如 chijiun 的 274 頁上櫃彙總頁、leochen 的 MOPS 頁、tw-stock-screener 的 extras，見 `agents/data_ops/EXT_PATHS_20261223.md`。要不要收，由總監裁示。
