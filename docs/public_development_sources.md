# 網路開發素材

更新：2026-10-29。依使用者新授權，分析端可自行搜尋及取得公開開發候選，詳見[主計畫變更紀錄](PROJECT_PLAN.md)。
本輪補查詢端的後方自攝來源；不擴充六位參考投手名單，也不建立產品內搜尋／下載功能。

## 已取得並整理的兩支候選

| 本地編號 | 公開來源 | 取用影格 | 下載來源的編碼規格 | 資格 |
|---|---|---|---|---|
| public_left_001 | [Zac Grand pitching mechanics (back view) Class of 2017 LHP](https://www.youtube.com/watch?v=VQRsF_d_3AE) | 全片0–121，122格 | 1920×1080、24/1 FPS、約5.08秒 | 室內後方、全身單球；低格率開發候選，沒有補成30 FPS |
| public_right_002 | [Baily Bethke RHP Back view bullpen](https://www.youtube.com/watch?v=szAi9WKDMh4) | 原片第一球0–150，151格 | 1280×720、30/1 FPS、約5.03秒 | 室內後方單球；發布標題與描述明載RHP；準備時帽頂接近畫面上緣，保留構圖限制 |

兩段經助理畫面篩選，均保留準備至收尾；看起來為正常速度，選取區段無切鏡。左投標題明載LHP，右投標題／描述明載RHP，另看原片核對；來源左右投資訊沒有傳給自動query。
這是公開牛棚自攝來源，不是使用者親自拍攝／原始裝置檔；原始攝影格率、是否鏡像與拍攝裝置未由發布者另外確認。
低格率左投符合目前技術入口，但未達主計畫建議的29.97／30 FPS；保留此限制，不補幀、不降低或修改既有門檻。

原檔在 input/public_development_20261029_01/youtube_originals/，可用副本在 clips/。
左投副本是位元完全相同的MP4。右投由已核對CFR的原格逐格送入編碼器一次，保留原解析度與FPS；151格皆保留對回原片的索引與decoded-source SHA。分析程式沒有修改。

### 已撤回的初始左右投分類

最初另取[Baseball Northwest影片](https://www.youtube.com/watch?v=NDrkZdToyBU)的259格區段，以暫定ID public_right_001執行；該ID只是助理當時的分類，未經充分核對。
原始query實際輸出LEFT。重新看原片後，原先RIGHT來源聲明依據不足；同名公開名單無法獨立證明此影片身分，因此撤回RIGHT，來源側保留未知，不反向用模型結果當真值。
這輪執行、原始manifest及暫定檔名均保留，另存source_side_review.json更正紀錄；它不計入左右投正確性比較，也不算已補足右投。
後來才另取明載RHP的Baily來源，並於新推論前寫定來源紀錄。未修改任何raw、人工GT、模型或判斷政策。

這支未確認側的259格截取，首次匯出也曾產生錯誤平均FPS標頭，已被既有技術檢查拒絕；失敗副本保留。修正後259格PTS與原片所選區段差異最大0ms，但不因此提升其左右投資格。

## 權利與資料保存

保留發布頁、發布者、發布日期、下載格式、來源／副本SHA及轉換範圍。
本輪YouTube metadata沒有提供明確開放授權，因此記為未核實再散布權限；影片只留本機開發目錄，不隨Git或可攜ZIP散布。這不是宣稱影片為CC或公有領域。
素材是開發候選，沒有自動成為正式reference、人工接受或新的逐格GT；本輪選過／看過的影片排除於G5最終獨立驗收集合。

## 篩選時排除的來源

- Commons Gant Windup：CC0、完整投球，但人物太小且為看台斜角，不適用本輪後方查詢開發。
- Commons Hyun-jin Ryu Pitching motion：CC-BY-SA4.0，但正／側面且含兩球。
- Justin Tonge Back View：後方影片確有左投，但多段腳部出框。
- William St. Leger Back View：鏡頭有移動及腳部出框。
- Justin Topa Back View：直幅嵌黑邊、逆光，第一格已抬腿；未選為本輪主要候選。
- OpenBiomechanics：已保存官方授權與shot list，僅取八鏡位預覽；本輪未選為query，未下載整包資料或把實驗室預覽當自拍驗收。
- 需登入／無法公開播放的候選保持未取得，不以其他存取方式繞過限制。

本機證據與自動執行結果集中於analysis_results/g1_public_sources_20261029_01/。
版本化數字見[本輪素材紀錄](dataset_selections/g1_public_sources_20261029.json)。G1仍需初步距離、完整性判斷與後續獨立資料驗收。

## 本輪自動執行結果

| 候選 | 原格數 | 從MP4自動執行秒數 | 自動投球側 | 結果 |
|---|---:|---:|---|---|
| public_left_001 | 122 | 123.754 | LEFT | motion_prepared |
| public_right_002 | 151 | 143.447 | RIGHT | motion_prepared |

沒有傳入人工框、左右投標籤、review或事件；來源側只供事後核對。兩支結果皆與發布來源標示一致，這是兩個開發案例的符合，不是通用準確率。
各產生同格數H.264 overlay，抽看各九格骨架維持在主要投手附近；沒有宣告逐點皆正確或建立human_accepted。
兩片活動窗口都觸及片段邊界，完整性未知警示保留；活動窗口不是精確生物力學事件。
主候選新人物／pose各273次；另一次分類未確認候選各259次，合計本輪各532次，沒有重跑已完成的主要候選。
查詢程式／既有模型／門檻／政策沒有修改，11個先前程式／設定SHA均保持；本輪沒有重跑相同完整suite，僅執行上述新來源的實際開發流程。
