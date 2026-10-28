# 全自動查詢：G1 技術入口與主體初始化

更新：2026-10-28。範圍依 [PROJECT_PLAN](PROJECT_PLAN.md) 的 G1。

目前已實作 MP4-only 技術檢查、來源快照、全畫面人物偵測、自動初始化與固定幾何追蹤。
這是中間步驟；尚未接 pose、左右投、動作窗口或相似度，不是完成的查詢產品。
成功狀態是 subject_prepared，不是 compared；G1 仍 IN PROGRESS。

## 開發入口

    pitch-analysis prepare-automatic-query input.mp4 --output analysis_results/automatic_queries/new_query

只接受 MP4 路徑與新輸出位置，不需要 metadata、人工 seed、review 或事件檔；不接受額外 metadata 參數。
目前透過 CLI 使用，後續本機選檔介面會呼叫同一執行入口。新片應先確認符合主計畫拍攝規範。

- 來源可在 repo 外，先完整技術檢查，通過後複製 input.mp4 到本專案新輸出目錄，複製前後比對 SHA。
- 輸出只能是專案 analysis_results 下的新位置，存在就拒絕；不覆寫原片、舊結果或參考庫。
- 沿用已採用 runtime／權重／預處理及 0.7 人物分數；逐格全畫面偵測，一格最多一次。超過321格拆成完成後接續的獨立 worker session，不是失敗重試。
- 偵測或執行失敗保存部分人物框、嘗試／完成數與原因；不自動重試或換人。
- 目前命令在 subject_prepared 時退出0，其餘拒絕／失敗狀態退出1；這只表示本中間步驟完成。

## 技術檢查與證據

inspect_query_video 使用既有完整 OpenCV／strict FFmpeg 解碼及獨立 ffprobe 原生 PTS。
查核 MP4／H.264／yuv420p、畫面方向、正方形像素、格數／尺寸一致、30秒內及 CFR 時間軸。
每格計算 (PTS-firstPTS)-frame_index/Fraction(fps)，絕對值必須嚴格小於1ms，不使用fps_float或container_start_time平移。
公開720p／29.97FPS建議沒有轉成舊素材的新增硬拒絕門檻。

技術狀態為 ready_for_detection、unsupported_input 或 failed；工具缺失／runtime錯誤與輸入不支援分開。
技術檢查不判斷球員、左右投、鏡位、真投球、鏡像或慢動作，也不把技術通過當成可比較。

主要輸出：job.json、technical.json、input.mp4、person_boxes.jsonl、subject_selection.json、subject_track.jsonl 與 detector_worker 證據。
job保存runtime、來源與執行程式SHA、參數、進度、原格數和失敗原因；注入測試依賴時另標 execution_mode，不能冒稱真模型執行。
來源為 automatic_unreviewed；human_overlay_review、throwing_side、motion_window、comparison及usable_for_analysis保持null，沒有reference提升。

## 自動初始化基線 revision 0

政策名稱：automatic_full_frame_height_dominance_v1。假設固定後方構圖下，投手是唯一具有明顯全身高度優勢的前景人物；它不是球員辨識或校準後的可靠性判斷。

| 設定 | 基線值 |
|---|---:|
| 初始觀察 | 0.5秒，至少3格 |
| 起始框高度／畫面高度 | 至少0.25 |
| 框高／框寬 | 1.2–5.0 |
| 允許框延伸畫面外比例 | 各方向最多0.02 |
| 觀察段同軌框覆蓋 | 至少0.8 |
| 最高中位框高／次高中位框高 | 至少1.2 |
| 人物原生分數 | 沿用0.7，非person不使用 |

從完整原生候選重新驗證數值／person／固定分數與畫面邊界；不使用舊 selected_*、eligible、人工框或已選人骨架決定新主體。
歷史crop／ROI僅用來檢查候選是否真為完整畫面；人工裁切候選不能拿來重放全自動初始化，兩個幾何欄位矛盾也拒絕。
先對合格候選用既有相鄰框 mutual unique positive IoU 關聯觀察，僅在有唯一高度優勢時選定，再對完整序列沿用原關聯政策。
完整序列出現terminal track break即回insufficient_evidence，不重抓人物；新軌跡的起始來源明記automatic，不複製operator_confirmed標籤。

這組參數在八片開發重放前已保存，沒有依其答案調參。適用於陌生構圖、左投與自拍的效果仍未驗證；畫面中較大的其他人可能使這個假設失效，需依主計畫的有限開發／獨立驗收決策，不能直接宣稱普遍選對。

## 這輪實際檢查

- 九片2161格MP4：9/9 ready_for_detection；PTS最大偏差大谷0.000667ms、山本0.000333ms。
- 八片1840格完整畫面候選：8/8自動起始框與先前人工接受框相同；幾何軌跡框差異0。
- 大谷002的321格舊候選使用人工crop與ROI，明確拒絕作全自動重放證據；其原片技術檢查仍通過，既有接受與素材狀態不變。
- 修正幾何欄位衝突的證據驗證後，只重放受影響的選人檢查：8選定／1不相容，選擇改變0；沒有調整基線參數或重做技術檢查。
- 這些是既有開發片的候選重放，不是新MP4完整cold query、自拍泛化或最終驗收；本輪新人物／pose模型呼叫均0。
- 38項新增測試涵蓋真小型H.264技術檢查、MP4-only串接、歧義／失聯、來源保留、partial與321格session邊界，模型串接使用明確的fake detector。

本機證據：analysis_results/g1_automatic_query_20261028_01/。
完整suite共1381項，八項junction補跑後1379 passed／0 failed／2 skipped，含正式五球E2E；skip仍為檔案symlink能力。
正式測試與來源SHA見[同輪版本化紀錄](dataset_selections/g1_automatic_query_20261028.json)。
下一段仍在G1：接入已採用RTMPose、判斷投球側、單動作窗口與初步距離；左右投自拍開發素材仍待提供，不改用人工query框或事件補足。
