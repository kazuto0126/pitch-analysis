# 12/15 工程距離原型：獨立新片驗證

2026-11-07。使用者選擇「保留12/15，先驗證工程距離原型」。本輪驗證現有自動查詢、數值比較及觀看結果。G1 完整性仍未解；G1 舊試驗封存，原 MVP 未評估，產品排名保持關閉。

## 現況與素材

已備妥批次入口、20 項清單、來源排除表與 E01–E08。本輪從已交付素材挑出下列六支轉播候選，保存逐檔 SHA 綁定副本。Kershaw 候選與參考庫的日期及對手均已核對。這六支來自兩位投手、兩場比賽，結果會按素材來源解讀。

| 案例 | 投手與場次 | 各支解碼格數 | 原生 FPS |
|---|---|---|---|
| Q07–Q09 | Paul Skenes，右投，2026-07-19 海盜客場對守護者 [MLB 824411](https://www.mlb.com/video/game/824411) | 188／200／191 | 30000/1001 |
| Q10–Q12 | Clayton Kershaw，左投，2025-09-28 道奇客場對水手 [MLB 776139](https://www.mlb.com/video/game/776139) | 285／351／293 | 60000/1001 |

參考庫的 Kershaw 來自 2025-09-19 道奇主場對巨人。六支原片的 SHA、解碼格數與交付紀錄一致，逐格最大 PTS 誤差均為 0.000667 ms。HSU 已確認六支轉播原片資格。[Kershaw 參考場 MLB 776256](https://www.mlb.com/video/game/776256)

非轉播 Q01–Q03 為田嶋大樹左投，Q04–Q06 為代號 `P-CL01` 的右投。六支來自兩場牛棚錄影，交付檔與原片切段共核對 1,874 格，與已知開發及參考來源沒有重疊。六支均為 1920×1080、60/1 FPS，最大逐格 PTS 誤差約 0.000333 ms。畫面抽查各 12 格，Q03、Q05 收尾較短，留待完整播放判讀。

**20/20 已完成單次冷跑，兩份 18 題盲評答卷已完成對照。** 凍結清單包含 12 支原片與 8 支錯誤案例。HSU 已確認 Q01–Q06 非轉播與 Q07–Q12 轉播原片符合資格。E01–E05 為本機合成的損壞檔、格式、超長、變格率、無人；E06–E08 由一支 SHA 核對的唯讀本地副本製作雙等大前景、下身出框、靜止無投球。E06–E08 源於同一支影片，原來源 `YWXd-ZXNkcc` 排除在正例之外。

兩組原片覆核頁在 `analysis_results/prototype_independent_20261107_01/` 下的 `nonbroadcast_review/index.html` 和 `broadcast_review/index.html`，同層各有來源紀錄。非轉播技術報告為 `nonbroadcast_review/technical_preflight.json`。[素材需求](video_requests/20261107_prototype_independent_inputs.md)

## 凍結與執行

原規劃的 12＋8 組成保持。選定前只核對原片條件、左右投、來源及場次，並保存本地 SHA 綁定副本。未知或未確認獨立者保留候選，不填進已接受的測試名單。這些資料用於離線評分；實際查詢只傳 MP4、固定六人庫及輸出位置。

- 本機清單 `analysis_results/prototype_independent_20261107_01/independent_cases.pending.json` 已綁定 Q01–Q12 和 E01–E08。版本化格式見 [空白清單](../config/prototype_evaluation/independent_cases.template.json)。
- `freeze.json` 已綁定 20 案清單、固定參考版本 `native-six-pitchers-v1-20261106` 與 33 筆程式／模型／runtime SHA。冷跑輸出在同層獨立目錄 `analysis_results/prototype_independent_run_20261107_01/`，位於原片與盲評服務的根目錄以外。
- 每案只走一次現有自動流程，保留實際狀態、投球側、模型呼叫數、缺值分母、原因及輸出證據。續跑跳過已完成案例，中斷案例保留失敗紀錄、不自動重跑。
- 報告同手三人有足夠工程距離的數量，分開列自拍及轉播；錯手、少於三人或任一人少於三顆可比較球均不算數值完整。錯誤案例須有預先指定的具體拒絕原因，不能拿完整性未知或程式崩潰湊數。主計畫第 7 節數字保持，數值結果只供原型評估，不改原成功狀態。
- 耗時為每案完整流程的實測牆鐘時間，包含該案解碼、模型工作程序和距離計算，不包含啟動外層 Python。保存全部成功與失敗耗時；快取結果不算冷跑。
- 用現有介面回看左右投成功案例的 `pipeline/distances/` 保存結果。瀏覽器核對固定名單、分項、原片／骨架播放與限制提示。此項只回看保存證據，另保存整片投手身分覆核。
- 六支非轉播片的 18 題盲評已備妥。每位參考投手從固定版本按 `pitch_id` 排序取第一支就緒原片。每支查詢比較三組同手參考，每位參考各出現在 A、B 一次。盲評只使用每人一支原片作為人工比對素材，工程距離仍使用原本的參考庫。兩位覆核者各自選 A、B 或 U（無法分辨），觀看頁沒有模型距離或排序。
- 盲評題序與原片 SHA 已存入 `blind_review_20261107_01/blind_plan.json`，並綁定到本機清單。觀看頁與空白答卷在其 `reviewer/` 子目錄。兩份答卷各 18/18 題有效，原檔與接收紀錄存放在覆核服務目錄之外。第二份的署名與作答日期原欄留空，接收紀錄使用本地代號 `peer_01`。

在專案根目錄檢查現況：

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py check analysis_results/prototype_independent_20261107_01/independent_cases.pending.json
```

`not_ready` 及非零退出是缺檔時的預期結果。本批 `check` 已回傳 `ready`，依下列指令凍結與啟動。既有凍結檔與執行輸出留作同一輪證據。

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py freeze analysis_results/prototype_independent_20261107_01/independent_cases.pending.json --output analysis_results/prototype_independent_20261107_01/freeze.json
.venv-analysis/Scripts/python.exe -B scripts/run_prototype_independent_evaluation.py run analysis_results/prototype_independent_20261107_01/freeze.json --output analysis_results/prototype_independent_run_20261107_01
```

## 原型結果

兩人選同一個明確的 A 或 B 才進入符合率分母。模型距離缺值或相等時，該一致題保留在分母。原定每側至少 6/9 題人工一致，且模型至少符合一致題的 75%（題數向上取整）。

| 投球側 | 人工明確一致 | 意見相反 | 至少一人選 U | 模型符合 | 模型方向相反 | 模型無判定 |
|---|---:|---:|---:|---:|---:|---:|
| 左投 | 3/9 | 3 | 3 | 0/3 | 1 | 2 |
| 右投 | 6/9 | 0 | 3 | 4/6（66.7%） | 2 | 0 |
| 合計 | 9/18 | 3 | 6 | 4/9（44.4%） | 3 | 2 |

| 查詢片 | 人工一致題數 | 模型符合 | 模型方向相反 | 模型無判定 |
|---|---:|---:|---:|---:|
| Q01 左 | 2 | 0 | 0 | 2 |
| Q02 左 | 0 | — | — | — |
| Q03 左 | 1 | 0 | 1 | 0 |
| Q04 右 | 2 | 2 | 0 | 0 |
| Q05 右 | 2 | 1 | 1 | 0 |
| Q06 右 | 2 | 1 | 1 | 0 |

**本批偏好門檻未達。** 左投一致題數不足。右投達一致題數要求，模型符合 4 題，原定需至少 5 題。這批結果限兩位覆核者對六支查詢片及固定參考片的肉眼偏好。逐題證據與答卷保存在 `analysis_results/prototype_independent_private_reviews_20261107_01/blind_comparison.json` 及同目錄的接收紀錄。

冷跑程序退出碼 0。12 支原片有 **9/12 完成工程距離**，非轉播 5/6，轉播 4/6。Q01 偵測到多個活動窗口，Q10 有多個難以區分的前景人物，Q11 投球側不明。八支錯誤案均停止比較，其中 **7/8 符合預定原因**。E07 因前景人物歧義停止，未取得原定的身體出框或覆蓋不足證據。最慢完整案例 Q06 為 **614.454 秒**，原定時間門檻 300 秒。產品排名關閉，正式 MVP 維持 `NOT_EVALUATED`。

### 耗時落在哪裡

由已保存的工作時間拆解。9 支完整比較耗時 **397.733–614.454 秒**，全部超過 300 秒。距離階段（含重驗參考庫與對齊）各用 **222.395–271.764 秒**。Q02、Q04、Q05、Q06 在完成自動查詢、尚未算距離時就已超時。

Q06 的自動查詢用 **388.476 秒**，距離階段用 **225.901 秒**。人物偵測與主體準備約 343 秒，由保存檔寫入時間估算。程式每次比較會從固定來源重新衍生參考庫。既有紀錄尚未分開計時參考庫驗證與對齊，也未分開計時解碼、傳輸和人物偵測。要恢復正式效能驗收，需分別量測查詢與距離階段。

## 已保存結果回看

本機介面回看已完成。取凍結序中首支產生完整比較的非轉播左投 Q02、右投 Q04。瀏覽器實際播放兩案的原片及骨架，共四段均播放至末尾，且每案顯示同手三人、六組分項、固定名單順序與完整性限制。保存工作清單把兩筆都顯示為 `distances · 已保存`，辨識時需看投球側與影片。證據在 `analysis_results/prototype_independent_run_20261107_01/ui_review/saved_result_ui_review.json`。

12 支原片與 11 支骨架已解碼核對。11 支骨架共 **3,097 格**，格數及時間對應一致，追蹤紀錄沒有中斷。抽看 **128 格**均未見整組骨架明顯換人。Q10 因前景人物歧義沒有骨架。Q11 投球側訊號仍不足。頁面與檢查紀錄在 `analysis_results/prototype_independent_20261107_01/overlay_review/`。新增推論 0 次。

HSU 完成整片覆核，確認有骨架的 **11/11 支均無整組換人或明顯中斷**。Q10 因未選定投手，沒有骨架可覆核。**Q07–Q09 後半段右手偏移，Q11–Q12 片尾左手偏移**，偏移時肩、髖與腿仍跟著投手。這項覆核的範圍是整片主體連續性，手部偏移保留為品質限制。原始回報、補充與整片覆核各自綁定影片 SHA，保存於覆核目錄，最終紀錄為 `hsu_whole_clip_subject_review_20261107.json`。

**本輪原型驗證結案，原定門檻未達。** 冷跑、盲評、骨架覆核與介面回看合併記錄於 `analysis_results/prototype_independent_private_reviews_20261107_01/engineering_closeout.json`。G1 完整性仍未解，正式 G5 尚未啟動，MVP 為 `NOT_EVALUATED`。12/15 範圍維持工程距離與影片證據。

### 11/20 保存結果診斷：單片刺激與投手聚合

本段是事後開發診斷，不重評或替換以上分數。人工每投手只看一支固定刺激片；模型題目方向使用該投手3–4支有效球的中位距離。已對9題人工一致中的7題有距離題，直接核對刺激片SHA與保存單球對齊，未重算DTW；只有B14的方向隨比較對象改變。

Q05／B14人工看Glasnow `glasnow_g03`與山本`pitch_001`，兩人均選Glasnow。原投手中位數為0.473242／0.360055，方向為山本；同兩支刺激片的保存距離為0.265450／0.345108，方向為Glasnow。這表示原任務的人工素材與聚合目標不同，不能把它當成新模型符合率。Q03／B07與Q06／B16依刺激片仍與人工相反，成因未證明。Q01另外2題沒有距離，保存原因為`multiple_activity_windows`，人物與pose已完成。

下一個評估工作包先固定人工與模型的完整參考集合及聚合定義，不把舊題拿來調權重或補答；原4/9、右投4/6及原資料均保持。[新範圍契約與診斷證據](MVP_NEXT_STAGE_PLAN_20261120.md#7-新範圍契約與第一個比較有效性工作包)

## 本輪驗證邊界

新增 8 項合成測試，涵蓋缺片／來源重疊、SHA 變更、錯手／部分距離、預期拒絕、排名阻擋、不得用另一案保存結果冒充冷跑，以及 20 案只呼叫一次與續跑不重複。這些合成測試沒有真人推論。既有查詢、模型、追蹤、窗口、門檻、相似度方法、人工 GT 和正式六人庫均未修改。這輪不重跑無變更的完整套件，最近完整結果仍 1,617 passed／0 failed／2 skipped。

## 11/20 新版多球參考盲評工具

已新增`scripts/prepare_cohort_blind_review.py`，以固定catalog的全部`ready`影片建立每位投手的參考組，先凍結集合再核對模型實際用球。現行庫各組4／4／3與4／4／3，共22球；另外8球的排除原因留在私有計畫，不挑模型距離最小的一支替代整組。

觀看頁提供查詢與A／B兩組播放器，每組可依固定順序切換全部球。頁面只含匿名素材代號，不提供模型距離、方向、投手映射或私有原始路徑；影片本身可能辨認球員，並非身分雙盲。舊的B01–B18不沿用，新題號為CB01–CB18，空白CSV另外綁定包含實際影片SHA及聚合定義的`review_id`。工具不讀入答卷、不產生人工答案、不評分。

### 準備與集合核對

```powershell
.venv-analysis/Scripts/python.exe -B scripts/prepare_cohort_blind_review.py prepare <版本化清單.json> --output analysis_results/<新的觀看目錄>
.venv-analysis/Scripts/python.exe -B scripts/prepare_cohort_blind_review.py check analysis_results/<新的觀看目錄>/plan.json --case-id Q02 --comparison <保存的comparison.json> --output analysis_results/<新的觀看目錄>/check_Q02.json
```

輸入清單沿用`prototype-independent-evaluation-manifest-v1`，工具只取六項`self_recorded`、左右各三支作素材編排；**不替代20案資格檢查、來源／session獨立性或正式自拍資格審查**。只準備素材，不啟動pipeline。輸出必須是新目錄，不覆寫舊計畫或觀看資料。

`check`核對全30筆來源、實際`compared/aligned`的身分＋pitch_id＋影片SHA集合、有效球數、保存中位數及關節分項分母；不只比個數。缺球、替換同數量影片或聚合不符時回報`mismatched`並列差異，缺完整數值時為`unavailable`，CLI退出2；不依查詢結果偷偷縮小人工素材。實際HTML、JS、空白CSV與影片亦綁定驗證，不能只改畫面而讓集合核對照樣通過。這些都是評估工具檢查，不修改正式查詢的拒絕條件。

只分享`reviewer/`，不要提供其上層的`plan.json`、集合檢查或模型結果。可直接開本機HTML；若使用HTTP，僅服務`reviewer/`目錄並限制本機。填答時另存下載的CSV，不修改綁定的原空白模板。

### 本次實際工具檢查，尚未開始新盲評

- 使用已看過的Q01–Q06及固定庫，產生6查詢、22參考影片、18題空白模板，共28份原位元組副本，90,291,162 bytes；無重編碼。
- [本機檢查頁](../analysis_results/cohort_blind_review_toolcheck_20261120_01/package_02/reviewer/index.html)是開發展示，**不需要現在重填答案，也不能作新G5**。`package/`是修正前工具檢查輸出，已由`package_02/`取代；舊原型資料與答案未改。
- Q02–Q06五份既有比較全部`matched`；Q01沒有保存的完整comparison，不憑空補造距離。9份原盲評／答卷接收／比較檔SHA保持。
- 隱藏瀏覽頁確認三支影片可載入、A第4球播放、下一題轉為4球／3球組。未控制使用者桌面；這不是新的整片pose人工覆核。
- 新增22項合成測試與原評估器8項回歸全過，0 failed／0 skipped；JavaScript語法檢查通過。未重跑整套suite，未新增推論、特徵擷取、DTW、偏好評分或人工標籤，排名仍關閉。

本機最終回執為`analysis_results/cohort_blind_review_toolcheck_20261120_01/verification_02.json`。[程式、素材計畫與結果SHA清單](dataset_selections/cohort_blind_review_toolcheck_20261120.json)

## 11/20 新範圍執行入口

新入口為`scripts/run_input_conditioned_evaluation.py`；上方舊原型程式及其凍結／分數保留，**新契約不再由舊runner執行**。本輪只完成程式接線與合成回歸，未啟動正式G5、真人推論或新盲評。

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_input_conditioned_evaluation.py check config/prototype_evaluation/input_conditioned_cases_20261120.template.json
```

目前回報`not_ready`、0/20、退出2，因素材尚未備齊。新入口沿用既有12＋8組成、來源排除與數值比較條件；6支自行拍攝另需`recording_origin`為`direct_recording`或`provided_original_recording`，及SHA綁定的`recording_provenance_ref`指向拍攝／提供者來源說明。這由分析端依實際交付與既有獨立性覆核記錄，不是新增一套骨架GT，也不由程式猜測；未提供就保持未確認。一般使用者上傳仍只有MP4。

只有來源、原片與上述資格已完成、並達到主計畫正式執行前提時，才使用新目錄凍結：

```powershell
.venv-analysis/Scripts/python.exe -B scripts/run_input_conditioned_evaluation.py freeze <已完成的新清單.json> --output analysis_results/<新驗收>/freeze.json --reference-qualification analysis_results/g1_reference_qualification_20261115_01/qualification.json --reference-qualification-sha256 b845f76521cea1c6e18971060262052f3851779a798508da0c0654ff5cd79f7a
.venv-analysis/Scripts/python.exe -B scripts/run_input_conditioned_evaluation.py run analysis_results/<新驗收>/freeze.json --output analysis_results/<新驗收>/run
```

凍結會綁定完整結果契約、來源／覆核證據、模型／runtime／程式SHA、四執行緒、固定庫資格與`PinnedReferenceReuse`。每案以新的本機服務經真正HTTP上傳，只傳原MP4與檔名；離線左右投、來源資格與答案不送進pipeline。上傳至終態回應為同次計時，啟動／資格另列。每案新服務避免把同程序已載入的參考快取冒充cold query；明確標為注入依賴的測試不列cold。

預設真實執行每案使用原W2私有Windows程序監控，原1024MiB啟動／512MiB執行中可用RAM保護線及600秒資源期限不變，並綁定監控程式。600秒是資源停止上限，**正式成功最慢一支≤300秒要求保持**。資源停止會保留案例並停止後續上傳，不關Google或其他應用程式；有另一個queued／running本機分析時，啟動前即拒絕，不改它的狀態。

回執保存在指定驗收目錄；正常服務的實際pipeline仍在`analysis_results/local_app/jobs/<新job_id>/pipeline/`，以job ID、上傳SHA及同工作兄弟檔綁定。已有的同SHA工作也不能冒充新cold query。E02非MP4副檔名保留原名，僅精確對應正常服務的HTTP415拒收可計預期拒絕，不改名繞過入口、不把任意HTTP錯誤當成成功。

每案上傳前保存開始標記，收到202即保存工作ID。重跑會讀取已完成的綁定證據並重新核對評分，不重新上傳；中斷或未明提交保留失敗／未知。真實案例缺少監控終態回執時，即使數值已完成也保持`resource_guard_unknown`、不列cold成功。跨範圍或出現產品排名宣稱會停止後續上傳。

數值與冷跑摘要**不會宣告MVP通過**。新版多球盲評、整片主體覆核與正式所有門檻仍需另有證據；預設`formal_acceptance=false`、`mvp_status=NOT_EVALUATED`、排名關閉。合成測試及實際缺片拒絕記錄見[本輪接線回執](dataset_selections/input_conditioned_evaluation_wiring_20261120.json)。

## 11/21 新交付候選原片覆核

**本批原片覆核已全部完成，不需再看一次。** HSU對C01–C03回覆「都正確」，再明確確認S01–S03及L01–L03／R01–R03七項皆符合。C組27筆、S組21筆既有review項目pass，公開6支各保存原片接受紀錄；保留三次原句、問題、影片SHA、登錄時間及轉播review前後快照。沒有骨架／GT／來源獨立性接受或正式提升，最新正式清單仍0/20就緒，沒有啟動分析或G5。[C組回執](dataset_selections/independent_delivery_C_original_review_20261121.json) · [S組回執](dataset_selections/independent_delivery_S_original_review_20261121.json) · [公開六支與合計回執](dataset_selections/independent_delivery_public_original_review_20261121.json)

[本機原片頁](../analysis_results/independent_delivery_intake_20261120_01/reviewer/index.html)保留供回看。點影片播放；下方圖表每片8張抽格，顯示零起算frame index與`frame_index / 分數fps`時間。抽格不是事件標註，不能代替整片確認準備、收尾、鏡頭與速度。若HTML未正常開啟，可直接到同目錄`assets/`開啟對應MP4或各自的`_frames.jpg`。觀看頁為收片時的固定素材快照，不顯示即時覆核結果，以本節及最新回執為準。

本輪已確認的七項為：投手身分與單次投球、固定連續後方鏡頭、正常速度無重播／慢動作、未鏡像、全身與揮臂可判讀、準備完整、follow-through與恢復平衡完整。隱藏關節不需猜位置。這次是**原片**覆核，還沒有新骨架或盲評分數，也不是人工骨架GT。

本次共12候選：C01–C03左投轉播、S01–S03右投轉播、L01–L03／R01–R03公開牛棚。3441格技術檢查符合、6球v2匯入／0拒收、重跑6跳過；初次收片時12份原片狀態皆pending，現在12支完成／0支待看。牛棚6支不等於正式自拍；L組原片已曾開發篩選，獨立資格仍未確認。供片場次另存，不改原JSON或六人庫；正式清單0/20就緒、G5未啟動。本機瀏覽器工具仍未完成頁內播放檢查，人工覆核僅依HSU的實際回覆保存，不代替成工具已看過。

本輪只有收片、技術／來源核對及觀看資料，沒有新推論、特徵、DTW、GT、人工代答或產品碼變更，未重跑測試套件；先前43項相關通過為歷史結果。[收片回執](dataset_selections/independent_delivery_intake_20261121.json)

原片覆核結束後，下一項仍是[既有需求](video_requests/20261120_independent_comparison_inputs.md)的來源資格與素材缺口：實際自行拍攝來源尚缺6支，不能以這6支公開候選代填正式自拍欄位；轉播獨立性與人員對照也保持未確認。不再要求使用者重複這12支的原片判讀，不自行開模型分析、放寬資格或凍結正式驗收集。新人工JSON與前後快照使用限定路徑的`-text`屬性，避免Git換行轉換改變其SHA。

### 11/21 來源資格續處理

驗收用人員代號已依HSU確認補齊，每位投手的三球共用一個代號，紀錄在`config/prototype_evaluation/person_aliases_20261121.json`，不改匯入map、provenance或參考名單。最新清單為`analysis_results/independent_source_qualification_20261121_01/independent_cases.pending.json`；唯讀check已消除六個`unknown_person_or_throwing_side`問題。轉播剩餘的合併提示`missing_original_or_independence_review`在本批實際只指獨立性待確認，六份原片接受紀錄已存在；正式清單仍0/20，未凍結或開G5。

逐球來源表保留原片ID、供片場次宣告與起訖。Crochet原長片本機SHA與宣告相符，其來源格數範圍與三份交付一致；逐格對齊是供片方證明，本輪沒有重跑。佐佐木來源秒數保留既有精度，不猜來源格號；原長片SHA與精確來源格號屬可用時補充的追查資訊，不新增為拒收門檻。已知來源排除未命中不代表未知舊session已被排除，獨立性仍pending。

補片只保留[六支實際拍攝來源](video_requests/20261121_remaining_independent_inputs.md)，新交付位置`D:/project/pitch-query-handoff/input_conditioned_independent_20261121/`；公開候選與已收六支轉播不重交，也不再做原片七項覆核。[欄位、來源與檢查回執](dataset_selections/independent_source_qualification_20261121.json)


## 11/21 學院提供原錄影六支候選收片

已從新交付目錄讀入左投3支／右投3支，共6支機構提供的實拍單球，綁到新版本候選清單Q01–Q06。兩位投手為穩定代號AHH-W47及AHH-T11；來源為Alfredo Harp Helú Baseball Academy提供給BaseballCV、由官方列示HF固定版本分發的原錄影。日期、個人攝影者、相機直出／轉碼世代及影片授權維持unknown；原檔ID與session追溯代號、提供者證據及SHA均另存，沒有把公開提供鏈直接改成正式來源資格接受。

6支專案內複本的SHA均與交付相符，既有query技術檢查6/6為`ready_for_detection`，共1,012格，原生1920×1080、30000/1001 FPS。Q01–Q06已補`provided_original_recording`與SHA綁定的`recording_provenance_ref`；兩人及左右投為供片宣告／穩定外觀代號，原片與獨立性正式覆核皆保留pending。

新清單為`analysis_results/independent_recorded_intake_20261121_01/independent_cases.pending.json`。新契約check已消除這六案的`missing_input`，目前各案只餘`missing_original_or_independence_review`；整體仍`not_ready`、0/20。原Q07–Q12的原片接受紀錄及獨立性pending均保持，E01–E08仍待分析端另行準備。既有已收12片不重看或重交；原20案及舊回執保留。

[新六支原片覆核頁](../analysis_results/independent_recorded_intake_20261121_01/reviewer/index.html) · [覆核清單](../analysis_results/independent_recorded_intake_20261121_01/review_checklist.md) · [收片回執](dataset_selections/independent_recorded_intake_20261121.json)

觀看頁6個影片與來源連結均已驗證指向本批專案內檔案；尚未另行驗證瀏覽器播放。本輪只有收片、技術檢查、來源證據與候選清單，沒有代填人工答案、新推論、特徵、DTW、凍結、正式G5或產品碼變更；未重跑完整測試套件。供片資料夾、原批次、來源排除表、person aliases與既有原片覆核檔皆保持。


## 11/21 新六支原片與來源資格接受

使用者對新六支Q01–Q06的七項原片條件，以及可確認機構提供來源／未參與本專案開發、示範、參考庫的獨立性，兩個明確問題均回覆「可以」。已逐片綁定影片SHA及原始問題／回答，登錄原片與獨立性accepted。覆核者以本輪穩定代號`user_20261121`記錄，不推定真名；UTC欄為回覆轉錄時間，不宣稱實際觀看時間。拍攝日期、個人攝影者、相機直出／轉碼世代及影片授權仍unknown，沒有補成已知。

最新清單為`analysis_results/independent_recorded_review_20261121_01/independent_cases.pending.json`。新契約check已為Q01–Q06清除全部缺項，自行拍攝類別（提供者原片）6/6就緒；整體為6/20、`not_ready`，尚有6支轉播來源獨立性pending及8支錯誤案例待分析端準備。原14案欄位與原片接受紀錄保持，舊候選觀看頁的pending文字為收片時快照；本段與新回執為最新狀態。

[本輪接受回執](dataset_selections/independent_recorded_review_20261121.json) · [最新覆核狀態](../analysis_results/independent_recorded_review_20261121_01/review_status.md)

本次只轉錄實際使用者覆核及執行唯讀來源check，沒有新骨架、特徵、DTW、逐格GT、盲評作答、正式凍結／G5或產品碼變更。整體正式驗收仍未完成。


## 11/21 二十案素材與來源就緒

六支轉播已按既有Codex source verification流程完成本分析專案範圍的來源獨立性核對。Crochet為2025-07-12 TB@BOS／777144，與已記錄的參考、開發與舊原型來源不同；9/23供片工具取材保留為供片聲明，不宣稱從未被外部工具使用。佐佐木為2025-10-01 CIN@LAD／813068，11/7曾列入來源盤點與候選資格預檢，但未被納入當時凍結／query／比較案例。對照圖上六份已用參考影片SHA均與固定release綁定相符，場景與本次比賽不同；四份舊山本父影片ID及日期仍unknown，不補造，也不以零排除命中單獨當作接受依據。HSU既有七項原片接受紀錄保持。

E01–E08已依既定八種錯誤條件重新生成：損毀、非MP4、31秒、變格率、空畫面、合成等大雙前景、主要身體裁切、靜止無投球。使用既有負例專用原錄影YWXd-ZXNkcc衍生視覺負例，來源排除標記保留；不是重用舊fixture檔或舊答案，也未用新六支正例生成開發資料。E01–E04的技術檢查符合預定錯誤，E05–E08可通過技術入口；E06–E08構造畫面及E08唯一解碼格已核對。構造review由Codex fixture preparation記錄，只確認已生成的物理條件，未宣稱實際query或模型已拒絕。

最新清單為`analysis_results/independent_preflight_ready_20261121_01/independent_cases.ready.json`，新契約check為`ready`、20/20，組成為提供者原錄影6、轉播6、錯誤8。此次就緒指素材／來源與清單資格；尚未凍結、執行新推論／DTW、啟動正式G5或宣稱驗收通過。參考名單、門檻、既有人工答案、來源排除表與供片資料夾不改。

[二十案就緒回執](dataset_selections/independent_preflight_ready_20261121.json)

## 11/21 素材凍結與新多球盲評包

最新素材清單為`analysis_results/independent_preflight_ready_20261121_02/independent_cases.ready.json`，既有check仍為20/20 ready、pipeline calls 0。`_02`只更正E07的構造說明：保留頭、軀幹與部分上緣褲部，主要下半身受到裁切，支撐腿／腳無法連續完整判讀；follow-through時局部腿／鞋仍可能入框。影片、錯誤類型、預期原因及其他19案皆不變。初次`_01`素材、freeze及盲評包保留為被取代的快照，不覆寫。[更正紀錄](../analysis_results/independent_preflight_ready_20261121_02/metadata_correction.json)

已用新範圍入口凍結`analysis_results/input_conditioned_independent_20261121_02/freeze.json`，綁定46份程式／設定及67份來源／覆核引用、固定庫資格與四執行緒HTTP計時／資源政策。當時程式commit為`99ebb8737f8f5c060d5b31bd00193f97ae698e8a`，產品程式沒有未提交變更；本次只增加素材、證據及文件。新增限定路徑的Git屬性，保留本次六支使用者確認JSON及凍結包回執的位元組，避免換行轉換破壞已綁定SHA。

新盲評包包含這批Q01–Q06及固定庫全部22支ready參考，共28份MP4原位元組副本、342,606,444 bytes，18題左右各9。8支排除參考保留在私有計畫，不按結果換片。答卷18列全部留白；review_id為`09ff193344433ea092a860f73ecd7918ceb05182cb0888104bc16ee6aaea3d73`，與初次包相同，因本次更正未改動任何盲評刺激或聚合定義。

[新盲評觀看頁](../analysis_results/independent_cohort_blind_review_20261121_02/reviewer/index.html) · [完整觀看素材ZIP](../analysis_results/independent_cohort_blind_review_20261121_02/reviewer_package.zip) · [作答與分享說明](../analysis_results/independent_cohort_blind_review_20261121_02/README.md) · [凍結與交付回執](dataset_selections/independent_frozen_review_package_20261121_02.json)

變更前安排為兩位實際覆核者各自完成18題A／B／U，另存答卷，不討論答案、不看模型結果，也不沿用舊18題；本批後續改採單人，見下方使用者決定。只分享`reviewer/`或ZIP；上層plan、來源映射及模型輸出不交給覆核者。原片七項接受不代表這次動作偏好答案。

本次既有plan驗證器、所有SHA綁定、素材／題目集合、空白CSV及ZIP內32項檔案位元組一致性均通過。觀看頁程式與先前已驗證的工具相同；本新包未另外做瀏覽器實播，不登錄為已實播。打包當時沒有新推論、特徵、DTW、盲評作答或正式cold query；沒有重跑無變更的完整suite。當時正式G5安排仍要求兩位盲評及其他進入條件／最終檢查；本批最新覆核人數以下方變更為準。20/20素材ready與凍結不代表比較有效性／效能或MVP通過，產品排名保持關閉。

### 11/21 新盲評第一份答卷接收

已接收使用者提供的`Downloads/answers_template.csv`，署名HSU，18/18題有效。protocol、review_id、CB01–CB18順序均與本批`_02/plan.json`相符，沒有缺題、重複題或非法選項。原始CSV逐位元組保存於`analysis_results/input_conditioned_private_reviews_20261121_01/HSU_01/original_answers.csv`，SHA為`899b419480b4e8553ce6560c14b4e22696711a56eaf1dce20b2a97414c76178f`；答卷及逐題解析均在可分享的`reviewer/`及ZIP之外。

原檔BOM、CRLF、日期空白與空尾列保留。第20列全空，僅於解析時忽略；第5列日期有前導空白。`reviewed_at_utc`實際只填2026/11/21，因此另記日期精度及精確時間／時區unknown，不補造UTC觀看時間。接收回執的UTC欄只代表本次登錄時間。

接收當時實際收到1/2位覆核者，各18題，另一份獨立答卷尚未收到；未將同一份複製為第二人，也未重用11/7舊答案。本次核對149組凍結／觀看素材引用不變，未改Downloads原檔、空白答卷、影片、清單、凍結或舊答案；未計算兩人一致性／偏好符合率，沒有新推論、特徵、DTW或正式cold query。[答卷接收回執](dataset_selections/independent_cohort_answer_intake_20261121_01.json)

### 11/21 本批改採一份單人覆核

使用者明確決定「算了只要一份就夠了」。本批只採HSU這一份有效18題，所需／收到覆核者為1/1，作答18/18已收齊，**不再等待第二份**。上方雙人安排及1/2接收回執保留為變更前狀態。此變更只適用review_id `09ff193344433ea092a860f73ecd7918ceb05182cb0888104bc16ee6aaea3d73`，不複製答案或生造第二位覆核者。[本批單人範圍決定與最新狀態](dataset_selections/independent_cohort_single_reviewer_20261121.json)

後續人工對照須標示單人偏好；雙人一致性不適用，不能將單人的明確答案題數改稱雙人一致題數或宣告原雙人驗收通過。尚未建立本批模型偏好符合率，也未另設單人通過門檻。原MVP歷史契約、11/7結果、原答卷、凍結、觀看包與模型／距離設定皆保持；本次僅記錄範圍決定，151組受保護引用核對不變，沒有新推論、特徵、DTW或正式cold query。

## 11/21批次冷跑結果，11/22完成整理

本批20案已依凍結版本完成一次執行，**工程比較目標未達**。使用者確認本批採HSU單人答卷，並允許關閉Chrome及原已詢問的嗶哩嗶哩／手機連結以滿足RAM保護；未錄影、未改模型、追蹤、窗口、距離或數值門檻。執行入口為新範圍runner，原11/7分數及原MVP契約保持。

|項目|本批結果|既定工程條件|
|---|---:|---|
|完整工程比較|2/12，Q03、Q04|至少10/12，未達|
|提供者原錄影|2/6|至少5/6，未達|
|轉播|0/6|失敗／拒絕保留分母|
|錯誤案符合預定拒絕原因|6/8|8/8，未達|
|最慢完整cold query|95.786秒，僅2支完整案例|成功案例最慢≤300秒；不代表整批比較已過|

10支正例未取得完整比較：片尾主體追蹤中斷3支、多活動窗口3支、投球側不明2支、前景人物歧義2支。這些是已接受原片在現有自動流程的結果，不改原片接受，也不事後換片、縮短窗口或放寬門檻。

E02保留`.mkv`原檔名，實際發生`ConnectionAbortedError / WinError 10053`，沒有可綁定的HTTP415終態回覆，故列傳輸／證據錯誤，不補算成預期拒絕；根因尚未證明。E07確有主要身體裁切，但實際因`ambiguous_foreground_subjects`停止，未取得原定出框／覆蓋原因，列`unexpected_outcome`。其餘六案符合預定拒絕，未補跑任何已上傳案例。

HSU的18題保留全部題目：16題明確A／B中，2題符合、3題相反、11題缺完整模型結果；另2題U。左右分別為1符合／1相反／5缺模型／2U，以及1符合／2相反／6缺模型。Q03、Q04的完整同側11球集合、全30筆來源清單與中位數／分項分母均通過既有cohort核對；其他查詢不以刪參考球取得方向。這是單人描述性對照，未另設單人通過門檻，雙人一致性不適用。

正常服務產生19個新job ID；E02僅保留傳輸錯誤，模型次數unknown。其餘可核對的偵測3,123次、pose1,515次均完成。20案皆有資源監控、冷跑無資源停止，原1024／512MiB與每案600秒資源上限保持。重新讀取全20案的保存結果及評分後，140份執行檔案SHA不變，新增上傳0；執行程序退出0只代表案例流程結束，不代表工程目標通過。

8份新骨架影片共1,515格，嚴格解碼、原生時間軸、格數與格率對應均通過；其中7份來自正例、1份為靜止負例。結果頁20個本機媒體／文字連結已驗證。沒有另做本結果頁的瀏覽器實播，整片主體身分覆核仍pending，逐點可靠性unknown；不將工程距離當作已接受的人體點位或相似度排名。

凍結候選完整測試集合1907個ID已分段核對：**Python1905 passed／0 failed／2個Windows符號連結權限skip；JavaScript55 passed；pip check正常**。首次沙箱HTTP受限及512MiB資源停止、281項補完與12項權限補驗各自保留，未重跑已保留通過項目。詳見[測試紀錄](TEST_PLAN.md#1121批次凍結候選完整回歸1122整理)。

[結果與原片／骨架回看](../analysis_results/input_conditioned_independent_20261121_02/delivery_report_01/index.html) · [逐案文字結果](../analysis_results/input_conditioned_independent_20261121_02/delivery_report_01/summary.md) · [本批交付回執](dataset_selections/independent_cold_run_20261121.json)

本輪受限工程評估已完成且目標未達；產品排名保持關閉，原MVP仍`NOT_EVALUATED`，未宣告正式驗收通過，也未用本批結果調參。

## 11/23 E02傳輸錯誤診斷（開發分析）

本節是看過本批結果後的開發分析，不改寫上方冷跑結果：E02仍為`runtime_or_evidence_failure`，不補算預期拒絕、不重送、不改`known_findings.json`或任何`run/`檔案。產品碼、模型、追蹤、窗口與門檻均未變更。

### 保存證據

- `run/E02/`只有`started.json`、`worker_entered.json`、`process_watchdog.json`、`case_worker.log`與`result.json`；**沒有`submission.json`／`terminal_response.json`**，即用戶端在取得任何HTTP回覆前就失敗。對照E01（62位元組損壞MP4）有202提交與`probe_failed`終態。
- 監控退出0、無資源停止、全程2.843秒、最低可用RAM 2087.52MiB，排除資源保護中止。
- 輸入為1,538,861位元組的`E02_unsupported.mkv`（SHA `25b055b4…a809`）。

### 根因

1. 伺服器`do_POST`在讀取上傳內容前呼叫`JobManager.submit`；`submit`先檢查檔名，副檔名非`.mp4`即拋`TypeError`（`src/pitch_analysis/local_app/server.py`，`submit`開頭），**未讀取任何請求本文**。
2. `do_POST`隨即回覆415並結束請求；連線關閉時接收緩衝仍有未讀的上傳內容，Windows回送RST。
3. 評估用戶端`_HttpSession.upload`以**檔案物件**作為本文，`http.client`分段（8KiB）持續送出；伺服器已關閉時，下一次送出即得`ConnectionAbortedError / WinError 10053`，415回覆無從讀取。

### 重現（開發診斷，不屬本批結果）

以既有`tests/test_local_app.py`的`LocalAppTests`測試夾具啟動真正的本機伺服器（假runner，無模型呼叫），依`_HttpSession.upload`相同方式（檔案物件本文＋明確`Content-Length`）各送20次：

|上傳內容|檔名|20次結果|
|---|---|---|
|真實E02檔案，1,538,861位元組|`E02_unsupported.mkv`|20次`WinError 10053`，0次取得HTTP回覆|
|62位元組|`tiny.mkv`|20次HTTP415|
|同大小但以單一bytes本文送出（5次）|`E02_unsupported.mkv`|5次HTTP415|

錯誤可穩定重現，且只在「提前拒絕＋大型串流本文」同時成立時發生。既有測試未覆蓋：`test_local_app`的非MP4案例只送4位元組，評估器測試直接注入415回覆。

### 影響範圍

凡是在讀完本文前就拒絕的路徑都有相同風險，不只E02：

- 非`.mp4`副檔名（415）、`Content-Type`不符（415）、無效檔名或長度（400）；
- **已有工作處理中時再上傳（409）**：使用者在處理期間送出一般大小MP4，可能只看到連線中斷，而非「目前已有工作正在處理」。

拒絕判斷本身正確（沒有啟動pipeline、沒有寫入檔案）；錯誤在於拒絕訊息送不到用戶端。

### 最小修正方案（11/23使用者核准並實作，見下節）

只動傳輸層，不涉及模型、追蹤、窗口、距離、gate或門檻：

1. **伺服器**：在`do_POST`的提前拒絕分支（409／415／400）回覆前，依`Content-Length`把剩餘本文讀取丟棄，設固定丟棄上限（目前伺服器沒有上傳大小限制，上限值需另定）並沿用現有30秒逾時；超過上限則回覆後加`Connection: close`並關閉。正常202路徑不變。
2. **回歸測試**：在`tests/test_local_app.py`新增以檔案物件串流約1.5MB本文的案例，涵蓋非MP4（415）與忙碌中（409），要求用戶端取得正確狀態碼與錯誤訊息且pipeline呼叫為0。修正前此測試應失敗。
3. **評估器不改判定**：`_result_from_transport`的E02精確比對保持；修正後若要確認E02，只能作為開發驗證另行標示，不改寫11/21批次的6/8。

修正後先跑受影響的`test_local_app`與`test_input_conditioned_evaluation`；依TEST_PLAN，最終候選固定後才跑完整套件。

### 11/23 實作與受影響測試

- `src/pitch_analysis/local_app/server.py`：`do_POST`以計數讀取器包裝本文；409／415／400拒絕改由`_refuse_upload`回覆，先依`Content-Length`扣除已讀量、丟棄剩餘本文（上限`_REFUSAL_DRAIN_LIMIT`＝256MiB，沿用30秒逾時）再回覆。長度無效、超過上限或丟棄時連線錯誤，則回覆加`Connection: close`並結束連線。202正常路徑、拒絕條件、錯誤訊息與狀態碼均不變。
- `tests/test_local_app.py`新增兩項：以檔案物件串流1,538,861位元組的`E02_unsupported.mkv`連送3次須得415與原訊息；工作處理中串流同大小MP4須得409與原訊息；pipeline呼叫皆為0。**修正前兩項皆以`WinError 10053`失敗，修正後通過。**
- 受影響模組：`test_input_conditioned_evaluation`23、`test_local_app`29、`test_local_app_angle_sources`4、`test_local_app_angles`9、`test_local_app_comparison_evidence`4、`test_query_result_contract`12、`test_local_app_launcher`6，共87項通過。launcher測試在代理環境需清除`NoDefaultCurrentDirectoryInExePath`才能讓`cmd.exe`執行當前目錄的`.cmd`；未修改前的主目錄在同一環境亦同樣失敗，屬執行環境而非本修正。
- 未跑完整套件；未重送E02，11/21批次結果（E02為`runtime_or_evidence_failure`、錯誤案6/8）不變。本修正不屬於該批凍結候選`99ebb87`，日後若以修正版重驗E02，只能標為開發驗證。

## 11/23 片尾主體追蹤中斷診斷（開發分析）

本節只讀11/21批次已保存的`person_boxes.jsonl`與`subject_track.jsonl`（Q01 job `9aa97bdd…`、Q02 `26866b1b…`、Q07 `1d69dc1e…`），沒有模型呼叫、沒有重跑或改寫保存檔；本批已看過答案與結果，以下只作開發分析。Q01／Q02／Q07仍為`terminal_subject_track_break`，2/12不變。

### 判定規則

- `query/subject.py`：自動選定投手後，以`associate_saved_boxes`對整片關聯；**任一格未連上即整案回`terminal_subject_track_break`**。
- `native_seeded_track.py`：只使用分數≥`FINAL_SCORE_THRESHOLD`（0.7）的eligible人框；相鄰格需正IoU、唯一最大且雙向互選才連上；**一旦斷開，後續各格都不再重新取得主體**（設計即如此，非程式錯誤）。

### 保存證據

|案例|中斷格|上一格投手框|中斷格的投手偵測（皆未達0.7）|下一格|
|---|---|---|---|---|
|Q07|39/122（32%）|`[517,331,690,610]`，0.88|#20 分數0.48、IoU 0.93；#12 分數0.67、IoU 0.44|#1 分數0.86、IoU 0.93；其後44格有eligible框與原框IoU≥0.5|
|Q02|150/190（79%）|`[510,563,1057,1022]`，0.82|#1 分數0.69、IoU 0.72；#10 分數0.14、IoU 0.86；當格eligible僅1框且與投手IoU 0|#2 分數0.77、IoU 0.58|
|Q01|100/159（63%）|`[493,567,1034,1024]`，0.85|#5 分數0.69、IoU 0.43；#14 分數0.18、IoU 0.82；eligible框與投手最大IoU 0.049，非雙向互選|#2 分數0.85、IoU 0.32（框寬由541px縮為213px）|

IoU均以中斷前一格的投手框計算。三案共同點：**投手在中斷格仍被偵測到，只是分數單格落在0.7以下**；下一格即回到門檻以上。Q07為片中段單格掉分，前後框幾乎相同；Q01／Q02發生在片後段，前後投手框由約540px寬縮至約200–330px，推測與出手至收尾的姿勢變化有關，**尚未以原片確認**。

### 根因

單格偵測分數下滑＋不可重新取得的終止式追蹤規則：一格掉分即讓整案失去比較結果。這是追蹤政策的限制，不是實作錯誤；修改即屬正式tracking核心變更，依主計畫須先提方案並獲核准。

### 修改方案（待核准，尚未實作或模擬）

只動「已選定投手之後的逐格關聯」，不改人物偵測模型、0.7初始選人門檻、選人規則、pose、窗口、距離或其他gate：

1. **方向A：已追蹤主體的低分延續。** 對已連上的投手，若當格沒有eligible延續，可改用分數低於0.7、但與上一格投手框IoU達固定下限（例如≥0.5）且唯一、雙向互選的框延續；低分延續格另行標記，連續低分格設上限（例如≤2格），超過仍判中斷。三案中斷格均有符合此條件的候選（Q07 #20、Q02 #10／#1、Q01 #14）。
2. **方向B：有限跳格後重新接回。** 允許至多N格（例如1–2格）無延續，之後以中斷前最後投手框對新eligible框做同樣的唯一互選關聯；跳過格的骨架標為缺值，不補值。
3. **兩者共同的限制：** Q01／Q02中斷後投手框明顯變形（Q01下一格IoU僅0.32），即使跨過中斷格，後續能否追到片尾、選到的是否仍是投手、骨架是否可用，**目前都未驗證**。

### 建議的驗證順序（核准後才執行）

1. 先以保存人框離線模擬A／B（純函式、模型呼叫0），報告三案能否追到片尾，以及Q03／Q04與其他已完成案例的追蹤是否完全不變。
2. 對Q01／Q02斷點後的投手框，以原片或既有overlay人工確認身分，避免把旁人接成投手。
3. 確定方案後補合成回歸測試（單格掉分、跳格、相鄰旁人競爭、超過上限仍中斷），再跑受影響測試。
4. 本批只能作開發佐證；要宣稱比較能力提升，需另一批未看過的獨立案例，不在本批改名重跑。

## 11/23 Q01–Q06鏡位標註

使用者11/23核准[鏡位差異方案](view_mismatch_proposal_20261123.md)的A＋C。依方案，Q01–Q06（L01–L03、R01–R03）另標為`rear_offset`（固定後方、明顯偏向一側；供片端紀錄`Fixed rear, offset laterally`），與參考庫置中的中外野後方轉播鏡位不同。

- 11/21依七項條件（含「固定後方連續鏡頭」）的原片接受、獨立性接受、SHA、冷跑終態與2/12等結果**全部不改**；本標註只說明後續解讀限制。
- 這六支的工程距離與範本差異提示，都可能混有鏡位造成的系統性差異；不得據此調整距離、權重、門檻或C規則的0.3。
- 是否要求新的置中後方錄影來驗證，尚未決定。

**同日撤回：** 上述`rear_offset`標註依據的「捕手是否位於投手正後方」條件，對參考庫轉播本身也不成立，已撤回（見[鏡位差異方案](view_mismatch_proposal_20261123.md)第8節）。Q01–Q06維持11/21的接受與結果，不另加鏡位類別。
