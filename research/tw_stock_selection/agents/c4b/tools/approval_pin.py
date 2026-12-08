# C4-B 核准檔（agents/c4b/CODE_C4B.sha256）本身的 sha256（D-071 B1）。
# MON-C4B-B 複審通過、總監把核准檔 sha 記入 DECISIONS（與 CODE_C4B.sha256 同列）後，由總監填入下方常數。
# 空白或格式不符 → c4b_signal.verify_approval() 一律拒跑。
# 本檔不列入核准檔（若列入，核准檔與本常數會互相依賴，無法同時成立；見 OPEN_QUESTIONS OQ-11）。
APPROVAL_FILE_SHA256 = ''
