# 12/15 工程距離原型：獨立新片驗證

2026-11-07。使用者選擇「保留12/15，先驗證工程距離原型」。本輪驗證現有自動查詢、數值比較及觀看結果。G1 完整性仍未解；G1 舊試驗封存，原 MVP 未評估，產品排名保持關閉。

## 現況與素材

已準備批次入口、20 項清單、來源排除表，以及 E01–E08 八個本機錯誤測試檔。現有交付索引共 13 批 62 球：44 球與已用來源重疊；原先餘 15 右投／3 左投，保留一批 3 球的來源給錯誤案例後，正例候選餘 12 右投／3 左投。左投 Kershaw 批次的不同場次尚未確認；正例候選未匯入、人工接受或分析。

**清單就緒 8/20：合規新片 0/12、錯誤案例 8/8；真片查詢 0。** 尚缺六支自拍及六支經覆核的轉播。E01–E05 為本機合成的損壞檔、格式、超長、變格率、無人；E06–E08 由一支 SHA 核對的唯讀本地副本製作雙等大前景、下身出框、靜止無投球。這三個是同來源的錯誤測試檔，並非三個獨立人物。其整個原來源 `YWXd-ZXNkcc` 排除在正例之外。8/8 指檔案備齊，尚未驗證系統能否正確拒絕。

請先交 [素材需求檔](video_requests/20261107_prototype_independent_inputs.md) 給供片端。自拍放 `D:/project/pitch-query-handoff/prototype_independent_20261107/`，轉播沿用唯讀 v2 交付。先確認已有左投候選的來源，避免重找右投或整批重交。

## 凍結與執行

原規劃的 12＋8 組成保持。選定前只核對原片條件、左右投、來源及場次，並保存本地 SHA 綁定副本。未知或未確認獨立者保留候選，不填進已接受的測試名單。這些資料用於離線評分；實際查詢只傳 MP4、固定六人庫及輸出位置。

- [空白清單](../config/prototype_evaluation/independent_cases.template.json) 留作版本化格式；本機進行中的清單在 `analysis_results/prototype_independent_20261107_01/independent_cases.pending.json`，已有 E01–E08。
- 清單全部就緒才凍結 20 案、固定參考版本 `native-six-pitchers-v1-20261106`、模型／runtime 與分析程式 SHA。當前檔案僅供準備；尚未凍結或執行真片。
- 每案只走一次現有自動流程，保留實際狀態、投球側、模型呼叫數、缺值分母、原因及輸出證據。續跑跳過已完成案例，中斷案例保留失敗紀錄、不自動重跑。
- 報告同手三人有足夠工程距離的數量，分開列自拍及轉播；錯手、少於三人或任一人少於三顆可比較球均不算數值完整。錯誤案例須有預先指定的具體拒絕原因，不能拿完整性未知或程式崩潰湊數。主計畫第 7 節數字保持，數值結果只供原型評估，不改原成功狀態。
- 耗時為每案完整流程的實測牆鐘時間，包含該案解碼、模型工作程序和距離計算，不包含啟動外層 Python。保存全部成功與失敗耗時；快取結果不算冷跑。
- 用現有介面載入左右投成功案例的 `pipeline/distances/` 保存結果，核對固定名單、分項、原片／骨架播放與限制提示，並覆核追蹤仍屬正確投手。失敗案例保留實際拒絕原因。這項回看不重跑模型，也不冒稱已實測瀏覽器上傳有效影片的冷跑。
- 六支自拍仍規劃兩位覆核者的 18 題盲評。題目與參考影片先固定，覆核者看不到距離或排序；不要求逐格 GT。待新片齊備再準備題目，不用已看的開發片替代。

在專案根目錄檢查現況：

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py check analysis_results/prototype_independent_20261107_01/independent_cases.pending.json
```

`not_ready` 及非零退出是缺檔時的預期結果。收齊與核對後，才將已填清單凍結並執行：

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py freeze analysis_results/prototype_independent_20261107_01/independent_cases.pending.json --output analysis_results/prototype_independent_20261107_01/freeze.json
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py run analysis_results/prototype_independent_20261107_01/freeze.json --output analysis_results/prototype_independent_20261107_01/run
```

## 本輪驗證邊界

新增 8 項合成測試，涵蓋缺片／來源重疊、SHA 變更、錯手／部分距離、預期拒絕、排名阻擋、不得用另一案保存結果冒充冷跑，以及 20 案只呼叫一次與續跑不重複。這些合成測試沒有真人推論。既有查詢、模型、追蹤、窗口、門檻、相似度方法、人工 GT 和正式六人庫均未修改。這輪不重跑無變更的完整套件，最近完整結果仍 1,617 passed／0 failed／2 skipped。
