#!/bin/bash
# safe_push.sh 的測試：全在暫存的小倉庫，不碰正式倉庫、不連網。bash test_safe_push.sh
P=$(cd "$(dirname "$0")" && pwd)/${1:-safe_push.sh}; [ -f "$P" ] || P=$1; T=$(mktemp -d); OK=0; NG=0
ck(){ if eval "$2"; then OK=$((OK+1)); echo "通過 $1"; else NG=$((NG+1)); echo "失敗 $1"; fi; }
new(){ D=$T/$1; mkdir -p $D; cd $D; git init -q --bare r.git; git init -q -b main a; cd a; cfg; for f in f g h "中文 檔"; do echo 1 > "$f"; done; seq 200 > big; printf 'research/raw/*\n' > .gitignore; git add .; git commit -qm 起點; git remote add origin $D/r.git; git push -q -u origin main; git clone -q $D/r.git $D/b 2>/dev/null; (cd $D/b; git checkout -q main; cfg); }
cfg(){ git config push.negotiate false; git config user.name 本機; git config user.email a@x; git config commit.gpgsign false; }
far(){ (cd $D/b; eval "$1"; git add -A; git commit -qm "遠端：${2:-改}"; git push -q); }
mine(){ eval "$1"; git add -- "$2"; git commit -q --only -m "${3:-我的}" -- "$2"; }
run(){ OUT=$(bash $P "$@" 2>&1); RC=$?; }
rem(){ git --git-dir=$D/r.git show "main:$1" 2>/dev/null; }

new 1; far 'echo 遠端 > g'; mine 'echo 我的 > f' f "第一個

第二行"; mine 'echo 新 > "新 檔"' "新 檔" 第二個; echo 別人寫到一半 > h; echo 沒追蹤 > u; DATE=$(git log -1 --format=%aI)
ck "先確認真的會被拒、也拉不下來" '! git push -q origin main 2>/dev/null && ! git pull -q --rebase origin main 2>/dev/null'
run; ck "有別人未提交的檔：推成功" '[ $RC = 0 ]'
ck "遠端有兩邊的內容" '[ "$(rem f)" = 我的 ] && [ "$(rem g)" = 遠端 ] && [ "$(rem "新 檔")" = 新 ]'
ck "別人寫到一半的檔一個字沒變，沒有被推上去" '[ "$(cat h)" = 別人寫到一半 ] && [ "$(rem h)" = 1 ] && [ "$(cat u)" = 沒追蹤 ]'
ck "本機拿到遠端的新內容，狀態只剩那兩個檔" '[ "$(cat g)" = 遠端 ] && [ "$(git status --porcelain | wc -l)" = 2 ]'
ck "本機與遠端同一版，沒有合併提交，沒有 stash" '[ $(git rev-parse HEAD) = $(git --git-dir=$D/r.git rev-parse main) ] && [ $(git rev-list --merges --count HEAD) = 0 ] && [ -z "$(git stash list)" ]'
ck "作者、時間、多行訊息、順序都保留" '[ "$(git log -1 --format=%aI)" = "$DATE" ] && [ "$(git log -1 --format=%an)" = 本機 ] && [ "$(git log --format=%s -3 | tr "\n" " ")" = "第二個 第一個 遠端：改 " ] && git log -2 --format=%b | grep -q 第二行'
run; ck "再跑一次：不用推" '[ $RC = 0 ] && [[ $OUT == *不用推* ]]'
new 2; far 'echo 遠端 > h'; mine 'echo 我的 > f' f; echo 別人寫到一半 > h; O=$(git rev-parse HEAD); run
ck "遠端改了別人正在改的同一個檔：推上去，本機不移、檔案不動，結束碼 3" '[ $RC = 3 ] && [ "$(rem f)" = 我的 ] && [ "$(cat h)" = 別人寫到一半 ] && [ $(git rev-parse HEAD) = $O ]'
mine 'echo 又一個 > f' f; run; ck "這時再提交再跑：只接新的，不重複" '[ $RC = 3 ] && [ "$(rem f)" = 又一個 ] && [ $(git --git-dir=$D/r.git rev-list --count main) = 4 ]'
git add h; git commit -qm 別人提交 --only -- h; run; ck "別人提交後真的衝突：停，不覆蓋遠端" '[ $RC = 1 ] && [ "$(rem h)" = 遠端 ] && [ "$(cat h)" = 別人寫到一半 ]'
new 3; far 'echo 遠端 > f'; mine 'echo 我的 > f' f; O=$(git rev-parse HEAD); Q=$(git --git-dir=$D/r.git rev-parse main); run
ck "同一個檔兩邊都改：停，什麼都沒動" '[ $RC = 1 ] && [ $(git rev-parse HEAD) = $O ] && [ $(git --git-dir=$D/r.git rev-parse main) = $Q ] && [ "$(cat f)" = 我的 ]'
new 4; far 'sed -i "s/^10$/遠端/" big'; mine 'sed -i "s/^190$/我的/" big' big; run; ck "同一個檔改不同地方：合得起來" '[ $RC = 0 ] && rem big | grep -q 遠端 && rem big | grep -q 我的'
new 5; far 'echo 遠端新檔 > u'; mine 'echo 我的 > f' f; echo 本機沒追蹤 > u; run; ck "遠端新增的檔，本機有同名的未追蹤檔：不蓋掉" '[ $RC = 3 ] && [ "$(cat u)" = 本機沒追蹤 ] && [ "$(rem f)" = 我的 ]'
new 6; far 'echo 遠端 > g'; mine 'git rm -q h; :' h 刪檔; mine 'printf "\0\1\2" > bin; chmod +x bin' bin 二進位; echo 暫存 > f; git add f; run; ck "刪檔、二進位、權限；別人已 git add 的檔內容還在" '[ $RC = 0 ] && ! rem h >/dev/null && [ "$(git ls-tree HEAD bin | cut -c1-6)" = 100755 ] && [ "$(cat f)" = 暫存 ] && [ "$(rem f)" = 1 ]'
new 7; mine 'echo 我的 > f' f; run; ck "遠端沒有新東西：直接推" '[ $RC = 0 ] && [ "$(rem f)" = 我的 ]'
new 8; far 'echo 遠端 > g'; mine 'echo 我的 > f' f; Q=$(git --git-dir=$D/r.git rev-parse main); O=$(git rev-parse HEAD); run --dry-run; ck "只試不推：遠端、本機都沒動" '[ $RC = 0 ] && [ $(git --git-dir=$D/r.git rev-parse main) = $Q ] && [ $(git rev-parse HEAD) = $O ]'
new 9; far 'echo 遠端 > g'; mine 'echo 我的 > f' f; printf '#!/bin/sh\nexit 1\n' > $D/r.git/hooks/pre-receive; chmod +x $D/r.git/hooks/pre-receive; O=$(git rev-parse HEAD); run; ck "一直被拒：3 次後停，本機沒動，結束碼 2" '[ $RC = 2 ] && [ $(git rev-parse HEAD) = $O ] && [ "$(cat f)" = 我的 ]'
new 10; far 'echo 遠端 > f'; mine 'echo 遠端 > f' f 內容一樣; run; ck "遠端已有同樣內容：不產生空提交" '[ $RC = 0 ] && [ $(git --git-dir=$D/r.git rev-list --count main) = 2 ]'
new 11; mine 'echo 我的 > f' f; mv $D/r.git $D/x.git; run; ck "連不上：停" '[ $RC = 1 ] && [ "$(cat f)" = 我的 ]'
new 12; far 'echo 遠端 > g'; mine 'echo 我的 > f' f; touch .git/index.lock; run; ck "別人的 git 正在用：已推，本機不移，結束碼 3" '[ $RC = 3 ] && [ "$(rem f)" = 我的 ] && [ -e .git/index.lock ]'; rm .git/index.lock; run; ck "放開後再跑：本機移過去" '[ $RC = 0 ] && [ $(git rev-parse HEAD) = $(git --git-dir=$D/r.git rev-parse main) ]'
new 13; far 'mkdir -p research/raw; echo 遠端 > research/raw/x; git add -f research/raw/x'; mine 'echo 我的 > f' f; mkdir -p research/raw; echo 本機原檔 > research/raw/x; run; ck "本機被忽略的同名檔：不蓋掉，結束碼 3" '[ $RC = 3 ] && [ "$(cat research/raw/x)" = 本機原檔 ] && [ "$(rem f)" = 我的 ] && [[ $OUT == *同名檔* ]]'
new 14; far 'echo 遠端 > g'; mine 'echo 我的 > f' f; GIT0=$(command -v git); mkdir $D/bin   # 假的 git：在移分支的前一刻先替別人提交一次
printf '#!/bin/bash\nif [[ " $* " == *" reset "* && ! -e %s/once ]]; then touch %s/once; echo 別人的 > h; %s commit -q --only -m 別人剛好提交 -- h; %s rev-parse HEAD > %s/lost; fi\nexec %s "$@"\n' $D $D $GIT0 $GIT0 $D $GIT0 > $D/bin/git; chmod +x $D/bin/git
OUT=$(PATH=$D/bin:$PATH bash $P 2>&1); RC=$?; X=$(cat $D/lost); ck "移分支的瞬間有人提交：結束碼 3，印出那個提交" '[ $RC = 3 ] && [[ $OUT == *${X:0:9}* ]] && [ "$(git show $X:h)" = 別人的 ]'
git cherry-pick $X >/dev/null 2>&1; ck "照印的編號救得回來" '[ "$(cat h)" = 別人的 ] && [ "$(cat g)" = 遠端 ]'
cd /; rm -rf $T; echo "$OK 過、$NG 不過"; [ $NG = 0 ]
