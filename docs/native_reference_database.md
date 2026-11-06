# 六投手參考庫：G3 候選整理

更新2026-11-06。使用者已核准比較與資料庫先行，完整性仍阻擋產品正式發佈。

## 固定參考版本入口

2026-11-06已建立本機版本 `native-six-pitchers-v1-20261106`，發布指令退出0。六位各5球、共30球／7224格，22球有特徵／8球排除；原開發庫與排除理由保持。442個來源SHA綁定包括原生輸入、raw點、影片、追蹤、overlay、覆核與特徵。26球有原球號／批次／來源區段，舊山本四球來源未知，全部session未知；沒有把來源影片當成session或獨立性證明。[發布紀錄](dataset_selections/g3_reference_release_20261106.json)。

`publish-native-reference-release` 將已接受的開發庫建立為本機固定版本，並不對外上傳。設定列出開發庫的 SHA 與每球來源 mapping；沿用嚴格 native loader，要求六人各5球、各至少3球具備既有規則下的特徵，保留所有排除球。這裡沒有新增關節分數或品質門檻。

```text
pitch-analysis publish-native-reference-release config/native_similarity/reference_release_v1_20261106.json
```

輸出固定在 `analysis_results/native_reference_releases/<release_version>/native_reference_release.json`。相同版本目錄已存在便拒絕，不覆寫、不自動挑最新版本；查詢必須指定版本。讀取時重新核對來源 SHA、原生接受紀錄及既有特徵，來源或發布內容改變便拒絕，不退回其他資料庫。

manifest 保留影片／原生點／overlay／review／特徵與方法版本，另列原始 pitch／batch ID、來源影片區段、已知或未知 session。來源及 batch 不代替 session，也不當成獨立測試來源的證明。歷史 development manifest、候選狀態、正式 Phase 1 素材、raw 與人工 GT 不修改。

`formal_release=true` 只表示此參考目錄已固定並完成資料庫資格檢查；`product_release_approved=false`、逐點可靠性 unknown、usable_for_analysis=null 保持。使用這個版本只解除 `reference_bank_not_released`，不解除動作完整性限制，不提供產品排名或 MVP 通過宣告。

## 前一檢查點：六人各五球已接受並完成原生接入

HSU在本機完整overlay與「骨架持續屬於山本、手腳整體對位」清單後回覆「正確」，新Y01的整片定性接受已保存，沒有新增逐點XY／可見性／可靠性GT。449原格／7633原生關節槽透過既有嚴格loader保持原值；已接受來源達六位各5球，共30球／7224格。Y01原生輸入位於analysis_results/g3_yamamoto_fifth_native_input_20261105_01/Y01/，設定為config/analysis_inputs/yamamoto_fifth_seeded_20261105.json。既有29球不重跑，003保持排除，新overlay依HSU選擇只在本機觀看。

開發bank v5位於analysis_results/g3_thirty_reference_admission_20261105_01/development_bank/，設定為config/native_similarity/development_references_v5_thirty_20261105.json。30來源中22有特徵／8排除；山本4、大谷4、Glasnow3、Snell4、Kershaw4、Skubal3。Y01 ready，原29球動作／特徵／排除原因不變；不新增「30球皆需features-ready」條件，也不修改窗口或門檻。

兩份保存query續算皆退出0，左右投各11球對齊、各涵蓋三位同慣用手投手。新增Y01後，山本有效參考從3增至4球、中位工程距離為0.27675594646044305；其餘五位的距離與分母保持。[完整數值](native_similarity.md)另列，產品排名仍關閉。

三十球人工接受與開發接入已完成；G3正式參考manifest／固定發布版本的資格尚未評估，不能把development_only／formal_release=false改寫為正式六人版已發布。已知供片ID／範圍在來源綁定sidecar，舊四支山本原來源／session仍unknown，不能猜填或宣稱獨立性。下一步依主計畫完成正式參考版本與manifest，G1完整性、產品排名關閉、Phase2自動可靠性NOT_PASSED與MVP NOT_EVALUATED保持。

本輪完整Python suite含8個junction補跑後為1535 passed／0 failed／2 skipped；兩項因Windows檔案symlink能力限制跳過，正式五片MediaPipe E2E實際執行。完整逐項報告successful=true，但完整程序退出碼-1073741816，原因未解；junction補跑退出0，未改寫成完整命令退出0。Node22項及34項event helper斷言通過，均退出0。本輪無新模型呼叫、追蹤重放或核心／GT更動。[本輪接入、比較及測試證據](dataset_selections/g3_thirty_reference_admission_20261105.json)。以下保留歷史檢查點。

## 前一檢查點：山本Y01骨架完成，等待整片覆核

HSU明確回覆「1號框正確，繼續處理 p01」，已保存來源綁定的1號初始化種子。Y01沿用固定runtime、模型、預處理與追蹤政策各格執行一次，449格／448次新人物偵測／449次pose，首格偵測重用1次，447.184秒；追蹤seeded1／linked448，中斷及missing0，插值0。這是追蹤與座標產生紀錄，不是逐點位置或可見性GT。

完整H.264／yuv420p、1280×720、60000/1001 FPS overlay與12格原片／骨架對照已生成。本機觀看頁位於analysis_results/g3_yamamoto_fifth_skeleton_20261105_01/review/index.html；4個資源引用有效，449格來源像素／時間及overlay時間皆核對，最大時間差9.094947017729282e-13 ms，第0格0／shift0。後處理新增推論0。RIGHT肩／肘／腕與LEFT髖／膝／踝各449格有座標、0缺值，僅表示模型座標可用性，可靠性仍unknown。[本輪骨架與覆核證據](dataset_selections/g3_yamamoto_fifth_skeleton_20261105.json)。

HSU整片overlay接受尚未填，未接入accepted native或開發bank。HSU後續選擇「不上傳，改用電腦本機觀看」，新overlay與對照圖採本機覆核；此選擇不代表整片骨架接受。accepted仍29球／6775格、v4bank29來源／21有特徵／8排除，山本003保持排除；Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED、完整性及未發布bank阻斷保持。既有來源、core、模型／政策與GT保持，未重跑suite。

## 前一檢查點：山本Y01來源接受，首格待人工選投手

HSU在p01原片及身分、不重複與完整來源條件清單後回覆「正確」，已在原candidate review保存七項各一筆pass，另存獨立不重複確認。前一pending紀錄另存annotations/input_reviews/yoshinobu_yamamoto/HSU_20261105/p01_before_review.json；原MP4／JSON／provenance／timeline保持。舊四球原影片ID／場次／起訖仍未知，未用人工確認猜填這些欄位。

原來源p01映射為Y01／pitch_id yamamoto_y01；依實際覆核建立input/g3_reference_candidates_20261105/yoshinobu_yamamoto/工作副本與合法pitch-input-v1，season2025，team／pitch_type／session保持null，opponent／game_id未知留在mapping。既有prepare-skeleton完成449格時間核對及首格1次人物偵測（attempted＝completed＝1），14個候選、pose0、未選seed，狀態awaiting_operator_seed。輸出位於analysis_results/g3_yamamoto_fifth_source_acceptance_20261105_01/；下步只需HSU確認候選圖1號投手初始化，再沿用固定逐格流程並重用首格。尚未執行整片骨架。[本輪來源接受與首格證據](dataset_selections/g3_yamamoto_fifth_source_acceptance_20261105.json)。

來源接受與首格候選不代表整片overlay接受或正式入庫。accepted仍29球／6775格、v4bank29來源／21有特徵／8排除；003排除、Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED、完整性及未發布bank阻斷保持。未改核心、raw或GT，未重跑suite。

## 前一交付檢查點：山本p01原片與兩圖已公開，當時等待來源覆核

使用者明確回覆「核准這三份附件公開上傳」，原MP4與兩張對照圖已成功發布至[GitHub來源覆核頁](https://github.com/kazuto0126/pitch-analysis/releases/tag/g3-yamamoto-fifth-source-review-20261105-01)。先前原片公開發布的授權阻擋已解決，以下拒絕紀錄保留為歷史；公開觀看不代表素材接受。p01維持449格／60000/1001 FPS、1280×720、H.264／yuv420p；既有timeline最大PTS差0.000666667 ms，第0格仍為0，未以container_start平移。[本輪交付與技術紀錄](dataset_selections/g3_yamamoto_fifth_delivery_20261105.json)。

HSU對p01身分、不重複及七項來源條件的覆核仍pending。未建立pitch-input-v1、未跑人物偵測／pose、未選seed；須先補必要來源覆核，才能沿用既有骨架入口。accepted仍29球／6775格、v4bank仍29來源／21有特徵／8排除，山本003保持排除；Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED、完整性與未發布bank阻斷不變。本輪僅交付、技術紀錄及文件更新，原程式與資料保持，未重跑相同suite。

## 前一準備檢查點：山本p01原片已備妥

八支既有山本候選尚待輸入覆核；先依原來源順序提議p01，不建立品質排名。已準備449格／60000/1001 FPS的原片位元相同副本（約2.2 MiB）、舊四球與候選首格總覽、p01十二格抽樣對照；影片內仍無新骨架。初看球衣／打者組合與舊素材不同，但舊四球沒有原影片ID／起訖／場次對照，不能只靠不同SHA或抽樣圖宣稱不重複。仍需HSU完整觀看後確認投手、不同投球、連續單球後方鏡頭、無明顯重播／慢動作、未鏡像、全身及準備／收尾完整。

手機用三份附件位於analysis_results/g3_yamamoto_fifth_preparation_20261105_01/。公開上傳尚未執行：自動審核指出先前授權只涵蓋十球overlay ZIP，新增原片與對照圖需要明確核准。原40份來源SHA保持，模型／GT／門檻不變；accepted仍29球／6775格，山本003不恢復，也未自動接受p01。[本輪準備紀錄](dataset_selections/g3_yamamoto_fifth_preparation_20261105.json)。

## 最新進度：Kershaw／Skubal十球人工接受並接入原生入口

HSU完整觀看[GitHub手機ZIP](https://github.com/kazuto0126/pitch-analysis/releases/tag/g3-kershaw-skubal-overlay-review-20261105-01)的K01–K05、S01–S05十支overlay後回覆「都正確」，接受範圍僅為這十球整片定性骨架，不建立逐格XY、可見性或可靠性GT。兩份來源綁定接受紀錄位於annotations/skeleton_reviews/HSU_20261105/kershaw_shared_skeleton_acceptance.json及skubal_shared_skeleton_acceptance.json。

2689原格／45713原生關節槽沿用既有嚴格native loader接入；輸入分別位於analysis_results/g3_kershaw_native_input_20261105_01/及analysis_results/g3_skubal_native_input_20261105_01/，設定為config/analysis_inputs/kershaw_seeded_20261105.json及skubal_seeded_20261105.json。已接受native共29球／6775格：山本4、大谷5、Glasnow5、Snell5、Kershaw5、Skubal5。山本003保持排除，仍缺一顆已確認不重複的第五球。

新development bank v4設定為config/native_similarity/development_references_v4_left_cohort_20261105.json，bank及兩份保存query續算結果集中於analysis_results/g3_kershaw_skubal_admission_20261105_01/。v4共29來源／21有特徵／8排除，舊19球的動作／特徵及排除狀態與原因均保持。K01–K04、S02／S04／S05有特徵；K05、S01／S03皆以no_single_automatic_activity_window及multiple_activity_windows排除，不以人工接受覆蓋自動窗口結果。各投手有特徵數為山本3、大谷4、Glasnow3、Snell4、Kershaw4、Skubal3。沿用固定窗口與比較規則，不補人工事件、不調參；素材仍candidate，正式提升0，產品排名與正式六人庫發布保持關閉。G1完整性及未發布bank阻斷、Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED保持。新模型呼叫與追蹤重放0，產品碼／模型／追蹤／門檻／raw／GT保持，未重跑相同完整suite；最近1535 passed／0 failed／2 skipped與外層退出1的既有異常沿用10/30紀錄。

兩份保存query唯讀續算皆exit0、numerical_coverage_status=compared，六組共同mask保持：right_001對齊山本3／大谷4／Glasnow3共10球，left_001對齊Snell4／Kershaw4／Skubal3共11球。左右各三位現可取得開發工程距離；原三位右投及Snell中位距離／各組有效分母保持。左投中位工程距離依名單順序為Snell0.29409971523662265、Kershaw0.2859691671447331、Skubal0.330621121664863，不能當成已驗收的相似度或正式排名。產品ranking=null、product_ranking_available=false、formal_acceptance=false；motion_completeness_unresolved及reference_bank_not_released保持。145個來源綁定refs的SHA比對通過。下步從既有候選補山本一顆已確認不同的第5球，003不恢復，不新增搜片或調整規則。
[本輪接受、來源與比較證據](dataset_selections/g3_kershaw_skubal_admission_20261105.json)。

## 前一檢查點：Kershaw／Skubal十球骨架完成，等待整片覆核

HSU對兩張首格候選圖回覆「都正確」，確認K01–K05＝1／1／2／2／1、S01–S05＝1／1／1／2／1。已保存十份來源綁定seed及兩份cohort設定；這次只確認初始投手，不延伸為整片接受或逐點GT。

| 新輸出 | 來源格數 | 新人物偵測 | pose | 追蹤中斷／缺值 |
|---|---:|---:|---:|---|
| Kershaw K01–K05 | 1702 | 1697 | 1702 | 0／0 |
| Skubal S01–S05 | 987 | 982 | 987 | 0／0 |

各片只執行一次，兩組平行、組內單工；重用十份首格偵測，未重試、重抓、插值或修改政策。2689格原時間／source像素／SHA及十支H.264 overlay核對完成。Codex逐片抽看12格原片／overlay，共120組，抽樣未見明顯整體換人；模型有座標不等於逐點可見或可靠，分數仍未校準。

合併觀看入口：analysis_results/g3_kershaw_skubal_review_20261105_01/index.html，含十支原片／overlay及抽樣圖；40個媒體／圖片連結已核對。個別輸出位於analysis_results/g3_kershaw_skeleton_20261105_01/及analysis_results/g3_skubal_skeleton_20261105_01/。Kershaw未知球季仍為null，左投／右側前導關節語義保持。

下一步是HSU完整觀看K01–K05、S01–S05後確認整片骨架；尚未接入accepted native或開發bank。已接受原生資料仍19球／4086格，bank v3仍19來源／14有特徵／5排除；前輪來源及bank綁定檔案SHA保持，沒有重跑已接受球。山本仍需一顆不重複補球，完整性及未發布bank的阻斷保持。
[十球執行、覆核頁與來源證據](dataset_selections/g3_kershaw_skubal_skeleton_20261105.json)。本輪產品碼／模型／門檻／raw／GT不變，未重跑相同完整suite；最近1535 passed／0 failed／2 skipped及外層退出碼異常沿用10/30紀錄。

## 前一檢查點：Glasnow五球人工接受並接入開發庫

HSU回覆「都正確」，接受G03／G05／G06／G07／G08完整overlay；來源綁定紀錄位於annotations/skeleton_reviews/HSU_20261105/glasnow_shared_skeleton_acceptance.json。舊G01／G02／G04不在接受範圍，問題輸出保留。五球1021原格／17357關節槽透過既有嚴格loader接入，逐值與raw一致；整片定性接受不建立逐點可見性或可靠性GT。

新分析輸入位於analysis_results/g3_glasnow_native_input_20261105_01/，設定為config/analysis_inputs/glasnow_seeded_20261105.json。已接受native合計19球／4086格（山本4、大谷5、Snell5、Glasnow5），本輪新增模型呼叫及追蹤重放皆0。

開發bank v3沿用原14來源與固定規則，新增五球後共19來源／14有特徵／5排除。Glasnow G03／G05／G08有特徵；G06／G07因multiple_activity_windows排除，不補人工事件或改門檻。原14球的動作／特徵保持。右投保存query與山本3／大谷4／Glasnow3球完成10次對齊，首次具備三位右投數值；產品排名仍關閉，完整性及正式bank未發布的阻斷保持。

canonical bank的source_video_id仍為null，已知供片ID／原球號／批次／時間／球季保留在來源綁定sidecar；session未建立，不猜填或手改manifest。這是開發庫進度，尚未發布正式六人版，素材正式提升0。
[本輪接受、來源與比較證據](dataset_selections/g3_glasnow_admission_20261105.json)。其後十球首格確認及新骨架進度見上段；山本仍需確認一顆不重複補球。

## 前一檢查點：Glasnow三備選完成，五球合併等待覆核

使用者在候選圖及G06＝1／G07＝5／G08＝3初始化提案後回覆「繼續」，已依此操作指示保存三份來源綁定seed；原話與解讀範圍保留，不把初始化指令當整片正確或逐點GT。固定YOLOX＋RTMPose流程各跑一次，共549來源格、546次新人物偵測、549次pose；三份既有首格直接沿用，無重試、插值或門檻修改。

| 五球覆核組 | 模型骨架／來源格數 | 本輪執行 |
|---|---:|---|
| G03 | 350／350 | 沿用，0次新推論 |
| G05 | 122／122 | 沿用，0次新推論 |
| G06 | 164／164 | 新處理一次 |
| G07 | 215／215 | 新處理一次 |
| G08 | 170／170 | 新處理一次 |

五球共1021格，追蹤紀錄皆未報中斷／missing；這是座標與追蹤紀錄，不代表逐點正確率。新三球各抽看12格，未見明顯整體換人；舊兩球的抽樣圖與前輪SHA相同，沿用既有抽樣紀錄。五支完整overlay位於analysis_results/g3_glasnow_spares_skeleton_20261105_01/review/index.html，等待HSU完整觀看，尚無整片接受或正式提升。
舊G01／G02／G04的21份問題輸出SHA保持；問題不刪除、不修寫，Snell開發bank也保持原SHA。已接受native仍為14球／3065格；Kershaw／Skubal十球仍待操作人選首格投手。沒有新投手、模型、產品碼、閾值或GT修改，也未重跑相同完整suite。
[本輪三球執行與五球覆核證據](dataset_selections/g3_glasnow_spares_skeleton_20261105.json)。六人庫／完整性發佈阻斷仍保留。

## 前一檢查點：Snell五球人工接受並接入開發庫

HSU在完整觀看N01–N05 overlay的請求後回覆「都正確」，已保存獨立skeleton-overlay-review-v1：annotations/skeleton_reviews/HSU_20261104/snell_shared_skeleton_acceptance.json。這是五球整片定性接受，不建立逐格XY、可見性或可靠性GT；Glasnow G03／G05不在此次接受範圍。
五球共904格透過既有嚴格native loader建立分析輸入，逐格原始資料一致，保留15368個原生關節槽及unknown/null語義；人物偵測、pose、追蹤重放皆0。輸入位於analysis_results/g3_snell_native_input_20261104_01/N01–N05，設定為config/analysis_inputs/snell_seeded_20261104.json。
新開發庫g3_development_native_v2_20261104_snell沿用原九球及固定六人roster，增加Snell五球，共14來源／11支有特徵／3支排除。Snell N01／N02／N04／N05可比較；N03因multiple_activity_windows保留排除，不借人工事件或改窗口。舊九球方法／特徵與原兩支排除保持；資料庫為development_only，素材仍candidate，未發布正式六人版。
保存左投query首次與Snell四球對齊，中位工程距離0.29409971523662265；僅1／3左投參考、排名關閉。既有右投query的山本／大谷距離及各組有效分母完全不變。這不是相似度百分比、準確率或完整性驗收。新bank與續算位於analysis_results/g3_snell_admission_20261104_01/；初次選錯外層工作紀錄遭入口拒絕的紀錄亦保留，其後依query_ref取正確內層query續算，沒有放寬檢查或重跑推論。
canonical builder的source_video_id仍為null；已知供片ID、原球號／批次、原片時間與球季在來源綁定source_mapping及本輪紀錄保存，不猜session或手改manifest。
已接受原生骨架合計14球／3065格（山本4、大谷5、Snell5）；舊描述性報告仍為原九球，未新增profile。Kershaw／Skubal／Glasnow備選13球仍待選框；Glasnow舊問題、G03／G05待整片覆核及完整性發佈阻斷保持。
[本輪接受與比較證據](dataset_selections/g3_snell_admission_20261104.json)。產品碼／模型／門檻／raw／GT保持，未重跑相同完整suite。

## 前一檢查點：Snell輸出與其餘13球首格準備

HSU已確認Snell首格框號1／3／1／1／1，N01–N05各執行既有流程一次。五球分別182／185／221／161／155格，共904來源格；899次新人物偵測、5次既有首格沿用、904次pose，完整時間軸、原片SHA、五支H.264 overlay及20個觀看頁資源皆驗證完成。無追蹤中斷或缺值，沒有自動重試、插值、改動模型或門檻。
Codex每球抽看12格原片／overlay，共60組，抽樣骨架維持投手附近，未見明顯整體換人；未逐格驗證身分或關節準確率。LEFT投球側使用左肩／肘／腕與右髖／膝／踝，座標存在不代表關節可見或正確。HSU的整片overlay接受仍未填，不自動入庫。
觀看入口：analysis_results/g3_snell_skeleton_20261104_01/review/index.html。

HSU另已明確確認K01–K05、S01–S05及Glasnow備選G06–G08的七項原片條件，新增91筆覆核。共13球已建立工作副本／metadata並各做一次首格偵測；pose／人工種子／正式提升皆0。Kershaw1702格、LEFT、60000/1001，球季未知保持null；Skubal987格、LEFT、30000/1001、球季2026；Glasnow備選549格、RIGHT、30000/1001、球季2026。相應候選圖位於analysis_results/g3_kershaw_preparation_20261104_01/、g3_skubal_preparation_20261104_01/、g3_glasnow_spares_preparation_20261104_01/下的seed_candidates_all.png。
Glasnow備選使用獨立_spares輸入／覆核位置，原五球17份工作／archive／mapping SHA保持，原三球問題輸出不覆寫、不重跑。26支新候選目前23支原片覆核完成、3支備選N06／K06／K07仍pending，共161筆HSU項目紀錄；78份原始影片／JSON／provenance SHA保持。所有新球仍candidate，整片骨架接受與正式提升皆0。
[本輪Snell結果與其餘首格準備紀錄](dataset_selections/g3_snell_skeleton_remaining_preparations_20261104.json)。既有九球與Glasnow五球未重新推論；產品碼／模型／門檻／raw／GT保持，未重跑相同完整suite。完整性仍是正式發佈阻斷項。

## 前一檢查點：Glasnow五球輸出與Snell首格準備

HSU已確認Glasnow首格框號1／1／1／7／1，五球各執行既有流程一次，共1609來源格、1604次新人物偵測（首格5次沿用）、977次pose。完整時間軸與五支H.264 overlay均通過既有逐格技術驗證；沒有自動重試、插值或改動門檻。

| 球號 | 有模型骨架／來源格數 | 首次追蹤中斷（0起算） | 目前問題 |
|---|---:|---:|---|
| G01 | 194／317 | 194 | 後123格missing |
| G02 | 191／365 | 191 | 後174格missing；另抽樣第188格骨架落在捕手附近，第189格回到投手 |
| G03 | 350／350 | 無 | 待HSU完整overlay覆核 |
| G04 | 120／455 | 120 | 後335格missing，包含實際投球動作 |
| G05 | 122／122 | 無 | 待HSU完整overlay覆核 |

有模型座標不等於有效／正確pose；G02的linked紀錄不能當作追對人的證明。Codex每片抽看12格原片／overlay，另檢視G01／G02中斷附近七格；這不是HSU整片接受或逐點GT。G01／G02／G04暫不直接入庫，也沒有為其降低門檻或再試新規則。
觀看入口：analysis_results/g3_glasnow_skeleton_20261104_01/review/index.html。先完成G03／G05的整片覆核；三球問題輸出保留，Glasnow另有三支尚未覆核備選。

HSU另明確回覆「N01–N05 七項全部符合」，已保存Snell五球35筆原片覆核；LEFT、球季2026、30000/1001 FPS共904格。各執行一次首格偵測（5次），pose／人工種子／正式提升皆0；候選圖位於analysis_results/g3_snell_preparation_20261104_01/seed_candidates_all.png，等待逐片框號確認。
26支新候選合計10支輸入覆核完成、16支仍pending；正式參考提升0。山本補第五球的來源對照頁亦已備妥：analysis_results/g3_yamamoto_reference_completion_20261104_01/index.html；舊四球缺原片ID／時間，因此八候選雜湊不同仍不能直接證明不同球，待人工選擇，003保持排除。
[本輪骨架、抽樣問題與Snell準備紀錄](dataset_selections/g3_glasnow_skeleton_snell_preparation_20261104.json)。本輪沒有產品碼修改，不重跑相同完整suite；最近測試數字及外層退出碼異常仍沿用10/30紀錄。

## 前一檢查點：Glasnow五球原片覆核與首格準備

HSU在要求觀看G01–G05後回覆「全部都正確」，已依頁面七項素材清單保存五球共35筆輸入覆核；範圍不延伸到其餘三位。可追查的原回答、範圍與轉錄時間保存在annotations/input_reviews/tyler_glasnow/HSU_20261104/；未聲稱精確觀看時間。
五球已建立來源SHA一致的本地工作副本及pitch-input-v1，G01–G04球季沿用2025、G05沿用2026；未知球隊、球種與session保持null，不把供片能量點當事件。
沿用固定runtime完成五次首格人物偵測，產生五張編號候選圖；pose呼叫0、人工種子0、整片overlay接受0、正式提升0。其餘21支新候選的覆核仍pending且原紀錄未動。
下一步只需HSU確認各片投手框號，再使用同一人物框追蹤＋RTMPose流程。候選圖位於analysis_results/g3_glasnow_preparation_20261104_01/seed_candidates_all.png；不預先替操作人選框。
[本次來源、覆核及首格準備紀錄](dataset_selections/g3_glasnow_preparation_20261104.json)。本次沒有產品碼或模型修改，沒有重跑相同完整suite，最近測試數字與外層退出碼異常沿用10/30紀錄。

## 已完成的素材準備

| 投手 | 本地交付候選數 | 已接受原生骨架可沿用 | 本次離線覆核 |
|---|---:|---:|---|
| 山本由伸 | 8 | 5 | 原001／002／004／005加新Y01已接受接入；4球有特徵；003不恢復 |
| 大谷翔平 | 10 | 5 | 沿用已接受五球，不重跑 |
| Tyler Glasnow | 8 | 5 | G03／G05／G06–G08已接受及native接入；3球有特徵、G06／G07多窗口排除；舊三球問題保留 |
| Blake Snell | 6 | 5 | N01–N05已接受及native接入；4球有特徵、N03排除；另1球備選 |
| Clayton Kershaw | 7 | 5 | K01–K05已整片接受及native接入；K01–K04有特徵、K05多窗口排除；另2球備選，索引另3球未匯入 |
| Tarik Skubal | 5 | 5 | S01–S05已整片接受及native接入；S02／S04／S05有特徵，S01／S03多窗口排除 |

兩個數量欄不是相加的獨立影片數；既有骨架與候選來源可能重疊。
本次五個索引批次新增26候選、6591來源格，26成功／0拒收；ledger從3批18球增至8批44球。重跑26全跳過，批次／球數維持8／44。
完整解碼、SHA與分數FPS逐格時間驗證均由既有v2讀取器完成；交付資料夾只讀，未依賴供片端程式碼或內部output。
Glasnow需兩批4球湊可供五球覆核的來源；Kershaw先取單批7球。每位依來源順序列前五球，屬覆核順序，不是品質排名；不合適時可換備選，不能以重複球湊數。

## 現在怎麼覆核

本機入口：analysis_results/g3_native_reference_intake_20261030_01/review/index.html。
頁面包含四位各五球完整原片與起／中／末三張定位縮圖，20個影片與20張圖片路徑均已核對。縮圖不能替代完整播放。

每球只需一次素材覆核：正確投手、確有投球、無明顯重播／慢動作、未鏡像、主要全身可判讀、準備與收尾完整。
字幕、正常自身遮擋及輕微構圖限制可註記，不一律淘汰；不確定可保留不確定，不強迫全pass。
可直接用G01–G05、N01–N05、K01–K05、S01–S05回覆問題球號與原因，不需要填JSON、逐格標關節或事件。
這是參考庫的一次性離線資料管理，不是使用者每次上傳query的步驟；查詢端仍要求全自動。

## 後續固定流程

候選原片輸入覆核 → 來源綁定metadata／首格投手選擇 → 已採用YOLOX框追蹤＋RTMPose17點 → 整片overlay接受 → 原生資料入口 → 同一凍結比較特徵／六人manifest。
既有山本四球與大谷五球直接讀保存結果；只處理新加入或缺少輸出的來源，不重跑完整舊骨架。
每位至少五顆接受來源才算六人版完成，左右各三人，不新增投手或改變模型政策。

26球皆仍是candidate；其中23球輸入覆核完成，N06／K06／K07仍pending。Glasnow八支、Snell五支、Kershaw五支及Skubal五支已有完整時間軸輸出；Glasnow原三支有缺口，其中一支有錯人影格，保留排除。Glasnow新五球組、Snell五球及Kershaw／Skubal十球均已人工接受及native接入。正式素材提升仍0，沒有自動猜填人工結論。
六人庫尚未完成；原Yamamoto Phase1檔案、舊GT、raw及003排除決策保持。

本機證據：analysis_results/g3_native_reference_intake_20261030_01/的inventory.json、import_result.json、dedup_check.json及review_queue.json。
26候選中11支為60000/1001 FPS、15支為30000/1001 FPS，逐格PTS最大偏差0.000666667ms；沒有重複MP4 SHA。檢查的54個交付檔案SHA／修改時間在匯入與重跑後保持。10/30快照的人工覆核全pending、history為空；11/4五球覆核另存上方新紀錄，未覆寫歷史快照。
[本輪匯入、覆核佇列及G2結果紀錄](dataset_selections/g2_g3_checkpoint_20261030.json)。
