# scratchpad/eng/cache 備份（2026-12-23，D-307）

來源：/tmp/claude-0/-home-user--/<session>/scratchpad/eng/cache（只存在暫存區）。主跑 A、B 自 2015 年起的官方日 K 快取，是 23.50%、23.82% 的輸入。
大於 4.5 MB 的檔以 `split -b 4000000 -d -a 3` 分割成 <檔名>.part.NNN。

還原：
    mkdir -p <目標>/eng/cache && cd raw/ext_vendor/scratchpad_eng_cache
    for f in $(cut -d, -f1 MANIFEST.csv | tail -n +2); do
      if ls $f.part.* >/dev/null 2>&1; then cat $f.part.* > <目標>/eng/cache/$f; else cp $f <目標>/eng/cache/$f; fi
    done
還原後逐檔 sha256sum 須與 MANIFEST.csv 相同。
