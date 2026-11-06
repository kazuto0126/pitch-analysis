# 全自動查詢：G1 原生骨架、動作證據與初步距離

更新：2026-11-06。範圍依 [PROJECT_PLAN](PROJECT_PLAN.md) 的 G1。

先前已取得的後方左右投候選、來源與限制見[公開開發素材](public_development_sources.md)，只作開發，不混入reference或G5獨立驗收。依最新指示，後續補片先寫需求，由使用者安排其他程式取得；不再自行搜尋或下載。

目前已實作 MP4-only 技術檢查、來源快照、全畫面人物偵測、自動初始化、固定幾何追蹤、已採用 RTMPose 原生17點、投球側與活動窗口。
另已接上[初步原生距離](native_similarity.md)，可指定固定參考版本或開發bank，也可從保存query續算。固定六人庫已建立，左右保存query各有三位同慣用手投手的開發數值；動作完整性與正式自拍驗收仍未完成，G1仍IN PROGRESS，產品排名保持關閉。
使用者已核准G2比較與G3六人庫先行；完整性保留為正式發佈阻斷項，不再為此重跑骨架或追加邊界小規則。

2026-11-06檢查結論：目前沒有發現凍結邊界規則與實作不符的錯誤。`motion_completeness_confirmed=null` 與候選窗口不參與距離是明定設計；把它們改為通過或直接用於比較，都屬新方法／資格政策，不能視為接線修復。G3只解決參考庫不足，兩份最新查詢仍保留 `motion_completeness_unresolved`。使用者其後核准主計畫第8節的最小G4本機介面先行；完整性阻斷與排名關閉保持。

## 新入口：自動走到原生骨架與動作證據

    pitch-analysis run-automatic-query input.mp4 --output analysis_results/automatic_queries/new_query

只需 MP4 與新輸出目錄，依序保存 preparation/、pose/、motion.json 與總 job.json；預設產生 pose/overlay.mp4。
不讀人工 seed、metadata、review、GT、事件檔或供片端能量錨點，不修改原片、既有 raw 或素材資格。
沿用已採用人物／pose模型、權重與預處理；pose每原格最多一次，失敗保存partial與嘗試／完成數，不自動重試。
擷取前會重新從完整候選重放自動選人，核對軌跡、分數FPS、來源SHA與逐格像素，拒絕被人工改寫的選框證據。

成功中間狀態是 motion_prepared，stage=awaiting_similarity_implementation；CLI此狀態退出0，其餘退出1。
這不等於 compared、參考庫接受或Phase2通過。輸出仍是 automatic_unreviewed、pointwise_reliability=unknown、usable_for_analysis=null。
原生逐格點沿用 native-keypoints-v1；封套使用獨立 automatic-query-native-v1，沒有捏造reviewer。
舊 native-pose-manifest-v1、人工接受與analysis input loader的檢查保持；舊入口不接受這個新封套。
下游必須從成功pose job及SHA綁定讀取，不能把失敗工作留下的partial或manifest當完成結果。

### 動作政策 revision 0

此未校準工程基線在真片實跑前寫定，沒有因本次結果調參：

- 以雙髖中心平移、有效軀幹長中位數縮放；不旋轉、不插值或補關節。
- 投球側：同側腕相對肩的相鄰速度，單位為軀幹長／秒；雙側肩／腕／髖同時有座標的原格覆蓋至少80%。兩側速度各取90百分位，較高側須至少為另一側1.25倍且大於0.15，否則不猜。
- 活動：十二關節相對雙髖中心的相鄰速度中位數；門檻=max(0.15,速度90百分位×0.15)。合併不超過0.25秒間隙，區段至少0.25秒，前後各保留0.2秒並受原片邊界限制。
- 零個／多個區段或投球側不明回insufficient_evidence；缺值與原格／相鄰區間分母另列。
- 活動窗口不是啟動、抬腿最高、落地、出手或收尾事件；觸邊只發出edge_truncation_warning，motion_completeness_confirmed仍null，不能據此宣稱完整投球。
- 有座標不是可見或正確；native score不轉成可見性、可靠性或準確率。這也尚未證明任意有活動影片就是投球。

### 附加邊界證據 revision 1（不改既有窗口／距離）

新query另寫boundaries.json及automatic_boundary_status；規則與單次重放結果見[邊界修正紀錄](g1_motion_boundary_revision1.md)。
它把速度訊號與前後支撐姿態作粗略核對，標bracketed_activity或unresolved，不是精確事件或人工完整性GT。
五支既有開發query有2支得到前後脈絡支持、3支未解；這不是準確率。本輪已停止調參，保留為附加證據，unresolved不新增拒絕。
建議窗口尚未用於比較，既有特徵／距離與來源不改寫；不得據此宣告G1或MVP通過。

已完成的query可唯讀續算，無新增模型呼叫：

```text
pitch-analysis assess-query-boundaries analysis_results/<completed_query> --output analysis_results/<fresh_boundary_output>
```

CLI退出0代表完成評估，JSON的unresolved仍保持未解，不當成比較成功。來源／SHA錯誤退出1；輸出不可覆寫。

### 2026-10-29 實跑

山本pitch_005只從原MP4進入，完整101格，各執行101次全畫面人物偵測與pose，118.110秒，產生101格H.264 overlay。
自動判右投；活動窗口0–100格（0–10/3秒），觸及片段邊界，完整性未知警示保留。
自動決策完成後才獨立核對歷史軌跡，101格選框差異0；原片SHA保持。抽看九格overlay，骨架維持投手附近；不是逐點GT或整片人工接受。
本次為既有右投開發片的cold路徑檢查，沒有當作獨立泛化／自拍／左投／相似度驗收，也沒有把新結果提升為正式素材。
本機輸出：analysis_results/g1_automatic_query_20261029_01/cold_yamamoto_005/。
新增38項測試；query相關共76項通過。完整1419項suite含八項junction補跑後為1417 passed／0 failed／2 skipped；兩項為檔案symlink能力限制。來源雜湊記於[本次檢查點](dataset_selections/g1_automatic_query_20261029.json)。
下一項仍是G1初步距離與左投／左右投自拍開發檢查；尚無完整六人參考庫或最終獨立驗收。
使用者10/29確認目前沒有自拍開發片，素材缺口保持；本次沒有用既有轉播片替代自拍結論。
執行器紀錄：完整suite的successful=true／OK報告與工具最後回報外層退出1不一致，原因尚未定位；junction補跑退出0。原始報告與外層狀態均保留。

## 保留的分段入口：只準備主體

    pitch-analysis prepare-automatic-query input.mp4 --output analysis_results/automatic_queries/new_query

只接受 MP4 路徑與新輸出位置，不需要 metadata、人工 seed、review 或事件檔；不接受額外 metadata 參數。
分段入口只做到subject_prepared，不會執行pose；完整中間路徑使用上方run-automatic-query。後續本機選檔介面會接同一查詢流程。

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

## 前一輪2026-10-28檢查（保留）

- 九片2161格MP4：9/9 ready_for_detection；PTS最大偏差大谷0.000667ms、山本0.000333ms。
- 八片1840格完整畫面候選：8/8自動起始框與先前人工接受框相同；幾何軌跡框差異0。
- 大谷002的321格舊候選使用人工crop與ROI，明確拒絕作全自動重放證據；其原片技術檢查仍通過，既有接受與素材狀態不變。
- 修正幾何欄位衝突的證據驗證後，只重放受影響的選人檢查：8選定／1不相容，選擇改變0；沒有調整基線參數或重做技術檢查。
- 這些是既有開發片的候選重放，不是新MP4完整cold query、自拍泛化或最終驗收；本輪新人物／pose模型呼叫均0。
- 38項新增測試涵蓋真小型H.264技術檢查、MP4-only串接、歧義／失聯、來源保留、partial與321格session邊界，模型串接使用明確的fake detector。

本機證據：analysis_results/g1_automatic_query_20261028_01/。
完整suite共1381項，八項junction補跑後1379 passed／0 failed／2 skipped，含正式五球E2E；skip仍為檔案symlink能力。
正式測試與來源SHA見[同輪版本化紀錄](dataset_selections/g1_automatic_query_20261028.json)。
其後原生pose、投球側與活動窗口已接入，見本頁上方。2026-10-30再接上[初步原生距離](native_similarity.md)：compare-automatic-query只讀已完成的query續算，run-automatic-query可選部署用開發bank。
沒有人工query框、事件或左右投參數；開發距離不出產品排名。動作完整性與左右投自拍資格仍待完成。
