# 本機分析介面

更新於 2026-11-08。這是已核准的 G4 最小介面。G1 動作完整性仍未解，產品排名關閉，正式 MVP 為 `NOT_EVALUATED`。

## 使用方式

在專案根目錄啟動服務：

```powershell
.venv-analysis/Scripts/python.exe -B -c "from pitch_analysis.cli import main; main()" serve-local-app --reference-release analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json --open-browser
```

程式會印出 `http://127.0.0.1:<port>/`，並開啟瀏覽器。服務僅在這台電腦上使用。

1. 選擇或拖入一支 MP4，先確認預覽是要分析的影片。
2. 按「開始處理」。系統自動選定投手、擷取骨架、判斷投球側並與固定版本比較；不需要選框、標事件、選左右投或填 JSON。
3. 查看處理狀態與原因。處理結束不等於影片已通過產品驗收；格式錯誤、追蹤不足或無法比較均保留實際結果。
4. 查看原片、overlay、三位同側投手的工程距離與六組分項。另三位列不適用；表格依固定名單排列，沒有排名或相似度百分比。

影片需符合[輸入需求](INPUT_REQUIREMENTS.md)。無法判斷動作完整時仍明確標示限制，不能把數值當成已驗證的動作相似度。

## 保存與重新開啟

「查看本機已保存工作」可重新顯示同一固定參考版本的工作，不會重新分析。新工作保存在 `analysis_results/local_app/jobs/<job_id>/`；原始上傳副本、既有 pipeline 輸出與介面工作紀錄分開保存。

為了展示已有的開發結果，管理者可在啟動時另加一個或多個 `--saved-result <既有distance工作資料夾>`。這只讀取已保存結果，不執行模型，也不把它當成新影片 cold run 的耗時證據。一般使用者選檔不需要這個參數。

一次只處理一個新工作。關閉網頁不會停止背景分析；在啟動服務的 PowerShell 按 Ctrl+C 後停止服務，若仍有工作執行會等待它結束。再次啟動可恢復結果顯示；未完成的歷史工作列為中斷，不會自動重跑。

服務的第一筆距離比較會完整驗證並衍生固定參考庫。保持同一個服務執行，下一筆可重用已驗證的參考特徵。比較前後仍會核對來源 SHA-256 及路徑，來源有變動時不發布該筆距離。用已保存的骨架資料實測，首次距離階段 339.501 秒，第二筆 11.457 秒。新上傳 MP4 時服務仍會自動執行追蹤與骨架擷取，這次未量測整段耗時。[量測範圍與結果](g1_reference_reuse_plan_20261107.md)

## 12/15 工程原型展示

展示使用固定參考庫 `native-six-pitchers-v1-20261106` 及本機已保存的獨立查詢結果。可先從上方指令啟動，再按「查看本機已保存工作」和「開啟結果」。已驗證的兩筆工作都顯示為 `distances · 已保存`，可用結果上的投球側與原片區分。

| 展示案例 | 核對項目 |
|---|---|
| Q02 左投 | 田嶋大樹牛棚原片與骨架，三位左投的工程距離及六組分項 |
| Q04 右投 | `P-CL01` 牛棚原片與骨架，三位右投的工程距離及六組分項 |
| Q10 未產生比較 | 保存的拒絕理由為前景人物歧義。從原型結果回看這案與其他失敗案例 |

若固定參考庫與冷跑輸出都在，但缺少其中一筆介面工作，從專案根目錄執行下列指令一次。範例載入 Q02，右投則將路徑中的 `Q02` 換成 `Q04`。

```powershell
.venv-analysis/Scripts/python.exe -B -c "from pitch_analysis.cli import main; main()" serve-local-app `
  --reference-release analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json `
  --saved-result analysis_results/prototype_independent_run_20261107_01/Q02/pipeline/distances `
  --open-browser
```

回看需保留本機 `analysis_results/` 內的固定參考庫及已保存結果，以及它們綁定的原片、骨架與來源檔，並維持原有相對路徑。Git 儲存程式與文件，影片及結果資產由本機保存。使用新 MP4 時，仍會走完整自動流程，所需時間依影片及設備而異。[全部 20 案與原型限制](prototype_independent_evaluation.md#原型結果)

## 11/6 介面驗證紀錄

已用保存的左右投結果實際檢查同側分組、六組分項及原片／overlay播放；另以無效 MP4 確認失敗原因，模型呼叫為0。預覽使用的小型 H.264 測試片只用於介面檢查，不是投手資料或驗收樣本。

本輪沒有重跑既有參考庫或新的真人 MP4 推論。完整新影片 cold run 的泛化、動作完整性、耗時與相似度偏好，仍依主計畫的 G1／G5處理。既有模型、追蹤、窗口、特徵、距離、門檻、raw 與人工 GT 保持。

[本輪紀錄](dataset_selections/g4_local_app_20261106.json)
