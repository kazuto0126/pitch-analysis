# pitch-analysis

接收已整理好的單次投球影片，分析投手的姿勢、動作時序與特徵。
目前產品目標是六位參考投手資料庫，加上使用者自行傳入影片的全自動動作相似度比較。

## 目前主線（2026-11-26）

**11/28 demo準備定稿：** 新增各球範圍、demo工作名稱、載入提示、三步驟導引與鍵盤操作；投影機常見解析度（1280×720、1024×768）版面檢查無溢出；完整測試Python 1,964項通過（2項略過）、JavaScript 85項全過；備案錄影改為[11/28定稿版](docs/demo_recording_20261128_final.md)。demo前請用`scripts\backup_project.cmd`備份到隨身碟（[說明](docs/backup_and_restore.md)）。之後不再加新功能，只等排練。

**11/27：** 介面字體全面放大（最小14px），免責說明集中到頁面最下方「使用限制與說明」；11/28字體再放大（最小17px），備案錄影改為[11/28大字版](docs/demo_recording_20261128.md)。

**11/26新增：自選時刻的練習建議。** 在「同步動作對照」拖到想看的時刻，按「看這一刻的建議」，會比較前導膝角與所選範本各球在同一時刻的角度範圍；超出10°以上才給「可以試試看」的練習方向，否則顯示在範本範圍內。投球側肘角從後方拍攝易失真，只顯示數字不給方向。demo主線改為大聯盟投手Paul Skenes（Q07）與高中選手Logan Starnes，範本皆選Tyler Glasnow。一鍵啟動：雙擊`scripts\start_demo.cmd`（`/check`只檢查、`/backup`播放備案錄影）。[設計](docs/superpowers/specs/2026-11-26-pick-a-moment-suggestions-design.md) · [demo腳本](docs/demo_script_20261215.md) · [備案錄影](docs/demo_recording_20261126.md)

## 目前主線（2026-11-23）

**期末demo（12/15前完成）：** 範圍已凍結為「上傳單球 → 自動骨架 → 同慣用手三位職業投手的工程距離 → 自選範本選手並排對照（含肘角、膝角讀值）」，並示範不合格輸入的拒絕訊息。demo使用已保存結果回放：Q12（左投轉播）、Q07（右投轉播）、Q02／Q04（牛棚）。啟動：`.\scripts\start_local_app.cmd /reuse-qualified /four-thread-detector`，再按「查看已保存工作」。台上流程與備案見[demo腳本](docs/demo_script_20261215.md)，做／不做清單見[範圍凍結](docs/MVP_NEXT_STAGE_PLAN_20261120.md#1123-期末demo範圍凍結1215前完成)。差異卡片已實作但demo中隱藏（量值以畫面水平為基準，收尾前彎時會翻轉），列入demo後待辦。

**11/22最新：新一批20案受限工程冷跑已完成，工程比較目標未達。** 素材20/20就緒並凍結（不再缺片）。完整工程比較2/12（Q03、Q04；目標≥10/12），提供者原錄影2/6、轉播0/6，錯誤案符合預定拒絕6/8；最慢完整cold query 95.786秒，僅兩支完整案例，不代表整批效能通過。10支未完成正例為片尾追蹤中斷3、多活動窗口3、投球側歧義2、前景人物歧義2；E02傳輸中斷與E07非預期結果保留原狀。本批改採HSU單人盲評18/18題：16題明確A/B中2符合、3相反、11缺完整模型結果，另2題U；無單人通過門檻，此批後續僅作開發分析。正式MVP仍`NOT_EVALUATED`、產品排名關閉，12/15工程原型保持。[冷跑回執](docs/dataset_selections/independent_cold_run_20261121.json) · [逐案結果與限制](docs/prototype_independent_evaluation.md#1121批次冷跑結果1122完成整理) · [交接文件](docs/HANDOFF_20261123.md)

以下各段為11/19–11/20當時快照；其中「缺片」「0/20」「未執行」等待辦已由上段取代，不再是現行阻礙。

**12/15 交付範圍為本機工程距離原型。** 在 Windows 雙擊 [`scripts/start_local_app.cmd`](scripts/start_local_app.cmd) 開啟本機介面，可選 MP4 或直接回看已保存的左投 Q02 與右投 Q04。介面提供處理狀態、同側工程距離、分項、原片及骨架影片。[本機展示與操作](docs/local_app.md#1215-工程原型展示)

**11/19 已選定工程原型交付收尾，暫停新增 G1 試驗。** 啟動、展示、資料保存與完整限制集中在[工程原型交付入口](docs/ENGINEERING_PROTOTYPE.md)。正式 MVP 的完整性、偏好與整批效能仍未通過，不因工程原型可交付而改寫驗收。

**11/20已完成正式MVP下一階段規劃。** [完整計畫](docs/MVP_NEXT_STAGE_PLAN_20261120.md)只聚焦完整性、比較有效性與處理速度；11/28設可行性決策點，條件具備才進單輪正式驗收。這是使用者核准的規劃工作，新試驗尚未啟動、原門檻不變；12/15工程原型保持，完整MVP不預先保證。新片[背景操作錄影](docs/operation_demo_20261119.md)亦已交付。

**其後使用者已採用新範圍：完整單球作輸入前提，完整性未知保留提示，集中比較有效性與速度。** 不重開G1或立即開排名。第一項保存結果診斷已找到盲評「單片刺激」與模型「多球中位數」的對象差異，下一步先修正未來評估的一致性，不用舊題挑權重。[已選範圍與實際發現](docs/MVP_NEXT_STAGE_PLAN_20261120.md#7-新範圍契約與第一個比較有效性工作包)

新版多球盲評工具與新範圍結果接線均已完成。新結果明示完整性未經系統確認，舊結果另標舊版；既有數值、拒絕條件及排名關閉保持。其後同一350格開發片不錄影冷跑，上傳至結果181.244秒，人物偵測／pose各350次完成，原格座標、overlay與比較數字保持。僅單一開發案低於300秒，整批效能與比較有效性尚未驗收；下一項獨立比較素材資格與新版多球盲評準備。[新舊結果](docs/local_app.md#新舊結果的適用範圍) · [冷跑回執](docs/dataset_selections/w2_scope_cold_query_completed_20261120.json)

獨立素材盤點已完成：新排除表涵蓋91個已用SHA／22個原片與5個已知場次；現有62支轉播中56支來源重疊，6支佐佐木右投仍需來源確認，正式獨立正例尚為0。已備妥新20案空白清單與[可轉交的補片需求MD](docs/video_requests/20261120_independent_comparison_inputs.md)，先補6自拍＋3左投轉播並確認既有右投，不重用舊盲評或開始G5。

不依賴新影片的[新版驗收程式接線](docs/prototype_independent_evaluation.md#1120-新範圍執行入口)也已完成：新契約／四執行緒／固定庫資格納入凍結，以真正上傳API計時並沿用每案資源保護，中斷不重送。相關43項測試通過；實際資料仍0/20、凍結拒絕，未執行正式G5或新真人推論。

使用者後續要求補上[比較依據與角度讀值](docs/local_app.md#比較依據與角度讀值)：同步影格可查看投球側肘角、前導膝角及與參考球的差值。這是既有模型2D座標的補充說明，原距離方法保持；新增G1試驗仍暫停。已交付基線`a821d14`保留，本次介面補充位於`codex/comparison-angle-evidence`。

獨立驗證已結案。12 支原片中有 9 支產生完整工程距離，偏好盲評、拒絕原因與耗時仍有缺口。G1 動作完整性未解，產品排名關閉，正式 MVP 為 `NOT_EVALUATED`。[完整結果](docs/prototype_independent_evaluation.md#原型結果)

**後續依 [PROJECT_PLAN：六投手與全自動相似度主計畫](docs/PROJECT_PLAN.md) 執行，目標 2026-12-15。**
名單為山本、大谷、Tyler Glasnow、Blake Snell、Clayton Kershaw、Tarik Skubal；左右投分組比較。
查詢限定固定後方、全身完整的單球 MP4，包含自拍；不能要求選框、標事件或填 JSON。
G0 規劃完成，[G1 MP4-only原生骨架與動作證據入口](docs/automatic_query.md)已建立；完整性仍未解，新增試驗暫停。
使用者已核准先推進G2動作比較與G3六人資料庫；完整性仍是正式發佈阻斷項，品質門檻與驗收數字不變。
目前[G2比較結果基線](docs/native_similarity.md)已完成；[G3資料庫](docs/native_reference_database.md)已完成固定六位各5球的人工接受、原生接入與本機固定參考版本發布。查詢端仍全自動，參考庫的一次性離線覆核另外保存。

本機介面可選用固定參考庫重用及四執行緒人物偵測。Q06 單支開發片完整流程實測 260.656 秒，輸出與基線一致；正式新片的五分鐘驗收仍待完成。[啟動方式](docs/local_app.md#可選的四執行緒人物偵測)

G1的低資源語意模型路線及後續整片線性分類均已結案、不採用，不再開新試驗或上調預算。工程原型交付的完整測試集合為Python **1,835通過、0失敗、2項Windows符號連結權限跳過**（首段中斷後依test ID補完），JavaScript **48通過**，`pip check`無衝突。[目前狀態](docs/STATUS.md) · [交付測試與限制](docs/TEST_PLAN.md#工程原型交付收尾)

### 早期紀錄（依當時狀態保留）

下列「最新」「待接受」「待發布」及測試異常描述是當時紀錄，目前待辦以以上現況及主計畫執行表為準。

11/6最新：本機固定參考版本 `native-six-pitchers-v1-20261106` 已建立，六位各5球、共30來源／22有特徵／8排除；442個SHA綁定來源、26球交付來源可追溯、舊山本四球來源及全部session未知值保留。查詢可指定這個固定版本；資料庫資格與產品驗收分開，動作完整性仍阻擋產品排名。完整Python案例1558 passed／0 failed／2 skipped，完整程序的既有退出異常仍未解；Node22項及34項斷言通過。[固定版本與接入紀錄](docs/dataset_selections/g3_reference_release_20261106.json)。

11/5前一檢查點：HSU接受本機山本Y01完整overlay，六位各5球的人工接受與原生接入達30球／7224格。開發bank v5共30來源／22有特徵／8排除；原29球保持，無新推論。完整Python測試1535 passed／0 failed／2 skipped（實際含五片E2E），但完整程序退出-1073741816原因未解；Node22項與34項斷言通過。正式參考manifest／固定發布版本仍待完成，產品排名及MVP尚未驗收。[三十球紀錄](docs/dataset_selections/g3_thirty_reference_admission_20261105.json)。

11/5前一接受檢查點：HSU完整觀看GitHub手機ZIP的Kershaw K01–K05、Skubal S01–S05十支overlay後回覆「都正確」。2689原格／45713原生關節槽接入既有嚴格native loader，已接受native共29球／6775格，整片接受不當逐點GT；development bank v4有29來源／21有特徵／8排除，Kershaw4／Skubal3有特徵、K05及S01／S03多窗口排除，舊19球保持。兩份保存query續算皆exit0，右投10球／左投11球對齊，左右各三位現有開發工程距離；六組共同mask及原三位右投／Snell距離分母保持。素材仍candidate、正式提升0，產品排名仍關閉，完整性及未發布bank阻斷保持；山本003仍排除且缺第五球。新模型呼叫0，原模型／追蹤／門檻／raw／GT／人工事件及產品碼不變，未重跑相同完整suite。下步從既有候選補山本不同的第5球，003不恢復，不新增搜片或調規則。[接受與接入紀錄](docs/dataset_selections/g3_kershaw_skubal_admission_20261105.json)。以下同日骨架產生段落為接受前歷史。

11/5前一檢查點：HSU確認Kershaw框號1／1／2／2／1、Skubal1／1／1／2／1，十球已各跑一次，共2689格／2679次新人物偵測／2689次pose，追蹤紀錄無中斷或缺值。完整overlay及十球合併觀看頁已備妥，等待整片覆核；初始框確認不當成整片接受。已接受native仍19球／4086格，bank19來源／14有特徵／5排除，右投已有三人開發數值、產品排名仍關閉。山本補一球及完整性發佈阻斷保持，未發布正式六人庫。[本輪紀錄](docs/dataset_selections/g3_kershaw_skubal_skeleton_20261105.json)。
run-automatic-query可自動選人、追蹤、擷取17點及overlay、判斷投球側與活動窗口；山本005 cold實跑101格／118.110秒。
自動骨架步驟完成為motion_prepared；現另接上[開發用原生動作距離](docs/native_similarity.md)，可續用保存query，或以部署的開發bank從MP4執行到初步距離。
這段為早期技術距離紀錄。六人庫、本機選檔與左右投獨立查詢後續進度見本節頂端。
已取得[兩支公開後方牛棚開發候選](docs/public_development_sources.md)，左／右投各自實跑並產生overlay；低格率、構圖及來源資格限制另列，未當成最終自拍驗收。
10/30另收到左右投兩片1080p開發候選，各自動跑完195／168格骨架，279.3／245.0秒；右片已有初步距離，左片缺相容參考而明確拒比。窗口完整性仍未知，[新交付結果](docs/dataset_selections/g1_delivered_queries_20261030.json)與來源限制保留，G1尚未完成。
目前已接受的三十球骨架（固定六位各5球）仍屬人工初始化流程；參考庫接受與自動查詢驗收分別保存。
六人庫、獨立自拍與結果有效性依主計畫驗收；舊 Phase 狀態與歷史 gate 保留。

### 已完成、供主線沿用的描述性交付

**[投球動作描述第一版](docs/MOTION_ANALYSIS_V1.md)已交付**：大谷五球、山本啟用四球，
共2161格。沿用已接受的原生骨架，提供影片／曲線回看、人工五事件、四段時距與肘／膝模型XY讀值。
36段中33段可描述、3段事件未確認；逐點可靠性仍unknown，不能把座標完整當成精確度通過。

Phase 1 PASSED；原生資料介面接入PASSED；**Phase 2自動可靠性NOT PASSED**；
本批描述性交付COMPLETE，Phase 3整體尚未驗收。完整profile及跨投手動作相似度仍是後續目標；
現已提供獨立的[兩位投手人工事件時距對照](docs/native_timing_comparison.md)，保留來源與未知範圍。
兩組[完整模型曲線亦可同刻度並列回看](docs/native_cohort_curves.md)，以原樣本點連回影片；尚未計算動作相似度。

| 要做的事 | 入口 |
|---|---|
| 一個指令產生單投手報告與觀看入口 | [build-native-motion-report](docs/native_descriptive_profile.md#建議入口一個指令整合三步)：由已保存曲線＋人工事件產生事件報告、摘要、回看頁與START_HERE |
| 查看每段內部曲線的極值與發生格號 | [區段內模型讀值](docs/native_stage_curves.md)：所有合法事件選格、可能／共同影格、缺值分母及原格回看；整合指令可選加入 |
| 並列回看兩位投手的完整模型曲線 | [review-native-cohort-curves](docs/native_cohort_curves.md)：共用落地相對秒數／顯示刻度，保留全部人工原點與可點原樣本 |
| 一次開啟或分享目前全部描述性成果 | [可攜03整合包](docs/phase3_portable_review_20261026.md#最新整合交付03)：九球影片、整合報告、區段讀值、並列曲線、時距與全部回看頁；完整解壓後開START_HERE |
| 看單投手動作特徵草案 | [大谷五球](docs/profiles/shohei_ohtani_descriptive_v1.md)／[山本四球](docs/profiles/yoshinobu_yamamoto_descriptive_v1.md)：各自的可描述差異、選格影響與資料限制 |
| 自動產生單投手動作摘要 | [describe-native-profile](docs/native_descriptive_profile.md)：沿用原事件報告，輸出全部同投手時距配對及肘／膝端點差分組，適用後續投手 |
| 從單投手摘要回看影片證據 | [review-native-profile](docs/native_descriptive_profile.md#從摘要直接回看影片證據)：選區段與原球對，查看肘／膝端點差並跳回原事件界線 |
| 重跑兩位投手的人工時距對照 | [compare-native-timing](docs/native_timing_comparison.md)：分數秒、全部配對與缺值 |
| 從時距差值回看兩側影片 | [review-native-timing](docs/native_timing_comparison.md#直接從差值回看兩側影片)：選球／區段、人工事件界線定位與兩側獨立播放器 |
| 查看目前結果、解讀限制與下一步 | [動作描述第一版](docs/MOTION_ANALYSIS_V1.md) |
| 對照目前狀態與歷史進度 | [STATUS](docs/STATUS.md)／[詳細歷史紀錄](docs/current_status.md) |
| 準備新影片或交付素材 | [輸入需求](docs/INPUT_REQUIREMENTS.md)／[交付資料夾讀取器](docs/handoff_reader.md) |
| 產生新骨架 | [人工選定投手＋人物框追蹤＋RTMPose原生17點](docs/standard_skeleton_workflow.md) |
| 讀取已保存骨架並查看動作 | [原生資料入口](docs/native_analysis_input.md) → [2D曲線](docs/native_motion.md) → [人工事件與逐球報告](docs/native_motion_events.md) |
| 查輸入契約或重現舊33點流程 | [Phase 0契約](docs/phase0_contracts.md)／下方歷史相容指令 |

新骨架統一走`prepare-skeleton` → 人工確認首格投手 → `extract-skeleton`，
已接受骨架直接讀取保存結果。原生17點分數與舊MediaPipe33點的visibility／gate語義不同。
完整流程、固定runtime及新片人工確認方式見上列骨架文件。

本專案只接收已整理的影片；供片端搜尋、下載與剪輯不在本repo內。
交付資料夾唯讀，新匯入先列候選；現有大谷五球也不因骨架接受而自動升為正式reference。
`analysis_results/`影片與報告保存在本機，不包含在GitHub原始碼中。
最新可攜03包已整合當前單投手報告、區段讀值、並列曲線、時距與回看頁；01／02包作歷史快照保留。

## 安裝（Windows x64 / Python 3.12）

以下建立基本專案環境；原生骨架另使用[固定隔離runtime](docs/standard_skeleton_workflow.md)。

從專案根目錄執行：

```powershell
.\scripts\setup.ps1
```

預設用 `py -3.12` 建立 `.venv-analysis`。若沒有 Python launcher，指定可用的 Python 3.12：

```powershell
.\scripts\setup.ps1 -PythonExe "C:\path\to\Python312\python.exe"
```

腳本安裝 `requirements-lock.txt` 的全部固定版本，再以 editable mode 安裝本專案。
不需要手動設定 PYTHONPATH，也不需要啟用環境。舊 `.venv` 保留作歷史資料，不再作執行入口。
只安裝 `opencv-contrib-python`，避免兩個套件同時提供 cv2。FFmpeg 由 imageio-ffmpeg 提供。

## 舊33點流程的輸入與使用（歷史相容）

下列`analyze-pitch`使用MediaPipe33點及原品質gate，保留供歷史重現。
新骨架走上方共用原生17點流程；兩者的分數、輸出與人工事件核准方式不能直接互換。

```text
input/
  shohei_ohtani/
    pitch_001.mp4
    pitch_001.json
  yoshinobu_yamamoto/
    pitch_001.mp4
    pitch_001.json
```

複製 [metadata 範例](examples/pitch_001.json) 到 MP4 旁，再填寫真實投手與影片資訊。
每支檔案應是一個正常速度、未鏡像、連續鏡頭、全身入鏡的投球。
這些內容宣告仍需人工確認；驗證器不會辨識球員身分或計算影片內投球次數。

```powershell
.\.venv-analysis\Scripts\pitch-analysis.exe validate-pitch input/shohei_ohtani/pitch_001.mp4 input/shohei_ohtani/pitch_001.json
.\.venv-analysis\Scripts\pitch-analysis.exe validate-input-quality input/shohei_ohtani/pitch_001.mp4 input/shohei_ohtani/pitch_001.json --output analysis_results/input_quality_review.json
.\.venv-analysis\Scripts\pitch-analysis.exe analyze-pitch input/shohei_ohtani/pitch_001.mp4 input/shohei_ohtani/pitch_001.json
```

可加 `--output-root PATH` 選擇新輸出位置，或 `--model PATH` 指定本機 Pose Landmarker 模型。
預設模型為專案根目錄下 `models/pose_landmarker_full.task`。
`--standardize` 可建立 H.264/yuv420p 工作副本，保留原始 FPS、解析度與 frame count。
不會降為固定 30 FPS、不會切段、不會修改原始 MP4。Phase 0 接受 CFR；不支援 VFR、
帶 rotation metadata 或非正方形像素的影片。完整規則見 [contracts](docs/phase0_contracts.md)。

```text
analysis_results/<pitcher_id>/<pitch_id>/
  analysis.json             # 執行狀態、版本、hash、輸出索引
  input_manifest.json       # 原始 input metadata 快照
  video_metadata.json       # 整支 decode/probe/時間軸
  input_quality_preflight.json # pose 前的影片品質判定
  input_quality.json        # 最終 input 品質；明顯切鏡時與 preflight 相同
  keypoints.json            # 每幀位置、confidence、presence
  metrics.json              # 既有 2D 特徵摘要與原始 coverage
  phases.json               # Phase 0 待覆核事件快照，沒有偽造事件
  events.json               # 現有流程的人工標註入口
  pose_raw.csv
  pose_raw.capture.json
  pose_clean.csv
  pose_clean.clean.json
  features.csv
  features.quality.json
  metadata.json             # 舊分析流程 metadata，與 input metadata 不同
```

若 preflight 已拒絕，保留 input manifest、video metadata、品質報告與
`analysis.json`，不執行 pose、不產生 keypoints/overlay。無 pose 時保留 raw capture、
keypoints、metrics 與失敗狀態，不建立事件檔。
輸出目錄存在時拒絕覆寫。品質不足會回報 `quality_gate_failed`；不會自動成為 reference。

## 舊33點事件覆核與registry

人工檢查姿態與五個事件，在 `events.json` 填入從 0 開始的 clip frame index，
確認後設 `review_status=human_reviewed`，再執行：

```powershell
.\.venv-analysis\Scripts\pitch-analysis.exe revalidate-segment analysis_results/shohei_ohtani/pitch_001
.\.venv-analysis\Scripts\pitch-analysis.exe build-registry analysis_results analysis_results/registry.json
```

以上保留事件順序、原始 coverage、event-window quality gate 與 registry 設計。
`phases.json` 等新契約檔是首次 preparation 快照；舊 revalidate 指令不會更新這些快照，
實際核准狀態由 events.json 與 registry 決定。詳見 [契約與限制](docs/phase0_contracts.md)。

## 現有資料與 legacy

既有33點 canonical library 是 `data/pitcher_database/releases/v0.6/`，包含 5 位投手、12 個
provisional references；它不是目前已接受原生骨架九球的資料集。左投/右投 scaler、camera gate、phase DTW 及留一驗證仍可使用。
舊 v0.5 release 保留，但不是目前的使用範例。小樣本驗證不是跨影片泛化能力的證明。

舊單用途scripts與長影片收件命令見[deprecated清單](docs/legacy.md)。
新供片由外部專案提供，本專案不搜尋、下載或剪輯來源影片。

## 測試

Windows 可雙擊 `scripts/run_project_tests.cmd` 啟動快速或完整測試。影像模型試驗、展示與正式驗收步驟見[測試總表](docs/TEST_PLAN.md)。

```powershell
.\.venv-analysis\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv-analysis\Scripts\python.exe -m pip check
```

測試使用本機合成MP4、確定性pose fixture及既有本機素材；完整suite包含正式山本五球E2E。
最新產品程式紀錄為2026-10-28：**1379 passed／0 failed／2 skipped**，
包含38項新增G1查詢測試及正式五球E2E；八項junction環境案例已補跑，剩餘兩項為檔案符號連結能力限制。
原JS本輪未更動，最近Node **23 passed／0 failed**及34項既有事件helper斷言通過；新頁尚未作實際瀏覽器播放覆核。

## 接續開發

下一個未完成工作單位是 [PROJECT_PLAN 的 G1](docs/PROJECT_PLAN.md#8-固定順序里程碑與完成定義)：
新 MP4 自動選人、判斷投球側、取得動作窗口並接到初步比較。後續依 G2–G6，不再增加同類描述報表作主線。
完整順序、凍結方法、驗收數字、外部素材期限與失敗處理均以主計畫為準。

目前九球的描述性第一版已收束；[大谷五球草案](docs/profiles/shohei_ohtani_descriptive_v1.md)
及[山本四球草案](docs/profiles/yoshinobu_yamamoto_descriptive_v1.md)均已說明各自哪些階段差異在合法人工選格下仍成立、哪些受選格影響，附原片查核位置。
兩份單投手草案已完成本批交付；`describe-native-profile`可從原事件報告重現單投手摘要，
九球共64組同投手時距配對，56可比、8未定；肘／膝72筆摘要中66筆有可算端點、6筆事件未定。
`compare-native-timing`另提供跨投手80組時距對照（65可比／15未定）。新比較表示、凍結方式與驗收依上列主計畫，尚未實作。
Phase 2自動可靠性仍NOT PASSED，Phase 3整體尚未驗收。範圍見[第一版與後續工作](docs/MOTION_ANALYSIS_V1.md)。
