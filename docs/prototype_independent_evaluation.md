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
