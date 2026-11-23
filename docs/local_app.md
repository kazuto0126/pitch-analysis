# 本機分析介面

更新於 2026-11-20。新結果已接入使用者選定的完整單球輸入前提；系統完整性仍未知，產品排名關閉，正式 MVP 為 `NOT_EVALUATED`。舊結果分開標示，不改寫歷史驗收。

### 新舊結果的適用範圍

11/20起新執行的比較工作會保存`scope=input_conditioned_single_pitch_v1`與獨立版本的`query-result-contract-v1`。完整準備至收尾是輸入前提，系統沒有確認影片完整；截短影片仍可能產生工程距離。比較有效性及整批cold-query速度仍未通過驗收，產品排名保持關閉。單動作歧義、技術、選人、側別與品質拒絕全部沿用；沒有新增checkbox、選框或事件填寫。

此契約從工作開始就保存，因此提前拒絕與失敗也能追查範圍。新工作與比較檔的範圍須一致；未知版本、宣稱完整性已確認或開啟排名的紀錄會拒絕顯示。沒有新欄位的舊結果仍標成「舊版結果」，不繼承當前服務設定；原SHA綁定檔案與舊`motion_completeness_unresolved`保留。新範圍則把完整性列為未驗證輸入條件，另保留`comparison_validity_not_validated`及`cold_query_latency_not_validated`發佈阻斷；未發布參考庫的阻斷也保持。

以已保存的350格示範骨架重算一份新結果，11支有效參考、全部投手／單球距離、六組分項、分母與查詢特徵逐值相同；494筆受保護來源SHA保持。新增人物偵測／pose皆0，這次確實重算特徵及DTW，**不是MP4冷跑或速度改善證據**。背景瀏覽器已核對新範圍與舊版標籤。[本機核對結果](../analysis_results/input_conditioned_scope_20261120_01/verification_final.json) · [結果畫面](../analysis_results/input_conditioned_scope_20261120_01/current_scope.jpg)

本包相關Python66項、JavaScript32項通過，0失敗／0跳過。HTTP測試首次受沙箱loopback權限阻擋，改在允許本機連線的環境同組27項全過；不是產品測試失敗被跳過。這不是重新執行完整suite，既有全套交付數字仍屬當時版本。

其後同一版本另完成一次真實上傳冷跑，350格／人物偵測350次／pose350次，上傳至結果181.244秒；座標、overlay與比較數字保持。這次有新增推論，與上段僅重用保存骨架的接線核對分開記錄；不錄影、Google保持，僅支援單支開發片的速度可行性，不代表正式整批達標。[完整計時與資源](g1_query_latency_20261108.md#1120-最新新結果契約的單次開發冷跑)

## 使用方式

在 Windows 檔案總管雙擊 [`scripts/start_local_app.cmd`](../scripts/start_local_app.cmd)，會啟動本機服務並開啟瀏覽器。若從 PowerShell 執行，可從專案根目錄用以下指令。

```powershell
.\scripts\start_local_app.cmd
```

服務僅在這台電腦上使用。若瀏覽器未自動開啟，把視窗中的 `url` 貼到本機瀏覽器即可。要自行開啟網址，可執行 `start_local_app.cmd /no-browser`。如果啟動時找不到專案 Python 或固定參考庫，視窗會顯示缺少的項目。Python 的安裝步驟見 [README](../README.md)。

1. 選擇或拖入一支 MP4，先確認預覽是要分析的影片。
2. 按「開始處理」。系統自動選定投手、擷取骨架、判斷投球側並與固定版本比較；不需要選框、標事件、選左右投或填 JSON。
3. 查看處理狀態與原因。處理結束不等於影片已通過產品驗收；格式錯誤、追蹤不足或無法比較均保留實際結果。
4. 「比較結果」先顯示投球側及有工程距離的同側投手數，或直接顯示停止原因。表格依固定名單排列，逐列顯示工程距離、有效參考球數及可展開的六組分項。「查看完整六人名單」可查另一側的適用狀態。按「查看影片證據」可跳至原片和可用的骨架影片。

影片需符合[輸入需求](INPUT_REQUIREMENTS.md)。無法判斷動作完整時仍明確標示限制，不能把數值當成已驗證的動作相似度。

### 同步動作對照

開啟有三位同側投手工程距離的結果，按「同步動作對照」。左邊是本次影片，右邊是同側中位工程距離最小投手的一支參考影片，該球在這位投手的可比較單球中距離最小。

按「同步慢放」或拖曳滑桿，依同一段動作的配對影格前進。可按「上一組」和「下一組」逐組核對，兩片各自顯示原始格號。原片與自身骨架仍可從「查看影片證據」開啟。

11/18 以保存結果驗證 Q02 的 Tarik Skubal（202 組）及 Q04 的 Tyler Glasnow（180 組）。Chrome 確認了兩片實際呈現的配對影格，並測過慢放、暫停和切換工作。兩支參考片的影片起點各有一格時間偏移，播放按各自的時間軸定位。

### 比較依據與角度讀值

11/19使用者要求在比較結果加入可理解的依據。本機介面現說明實際方法：比較共同可用的雙側肩、肘、腕、髖、膝、踝位置，以髖中心對齊、軀幹長度統一人物大小，再依動作進度配對影格；每位參考投手的距離以有效單球的中位數彙總。距離方法、權重、門檻與原結果保持。

「同步動作對照」新增角度表，隨上一組／下一組、拖曳與慢放更新：

- 投球側肘角：肩－肘－腕夾角。
- 前導膝角：反側髖－膝－踝夾角。
- 各列顯示本次影片、參考投手及絕對差，單位為度；較接近只描述這一組影格的投影角度。

讀值來自同一組配對原格的已保存模型像素座標，使用原圖長寬比例；沒有新增推論、插值、平滑或人工答案。有座標仍不代表真人可見或關節可靠；遮擋與錯點可能影響數字。缺座標、畫外與退化幾何顯示缺值／原因，不補成0。這是2D模型投影，未加入整體距離權重，也不是實際3D生物力學角度。舊結果無對應骨架或來源／時軸不符時仍可看影片，角度保持未提供。

已交付基線`a821d14`與11/19交付清單保留。本次角度說明在獨立`codex/comparison-angle-evidence`分支開發，是使用者要求的介面補充；不恢復新增G1試驗，也不改MVP驗收狀態。

### 選擇範本與差異提示（11/23，開發中）

**目前頁面（12/15 demo範圍）只啟用範本選擇**：區塊標題為「選擇範本選手」，選定後下方「同步動作對照」改用該投手並排，角度表照常顯示；差異卡片不顯示（`app.js`以`showDifferences: false`掛載）。原因：差異量值以畫面水平線為基準，收尾時上半身前彎會使角度翻轉，連轉播鏡位的卡片也多為假差異（見[鏡位差異方案](view_mismatch_proposal_20261123.md)第8節）。下列卡片計算仍保留在伺服器與測試中，待demo後重新設計。

完成比較的結果頁有「與範本的差異」區塊。使用者從同慣用手的三位投手中自選一位當範本（沒有完整比較結果的投手為停用選項）；未選前不顯示差異，距離列表與產品排名關閉不變。選擇後頁面以`/api/jobs/<job>?template=<pitcher_id>`重新讀取，同步動作對照改用所選投手中對齊距離最小的一球（`/media/<job>/reference.mp4?template=<pitcher_id>`）。

兩個2D量值（原圖像素、度）：

- 兩肩傾斜＝`atan2(投球側肩.y − 前導側肩.y, |水平差|)`；正值＝投球側肩膀較低。
- 投球手肘高度＝`atan2(投球側肩.y − 投球側肘.y, |水平差|)`；正值＝手肘高於肩膀。

兩肩在畫面上的水平距離小於軀幹長（兩肩中點到兩髖中點）的0.3倍時，兩肩傾斜不判定（`shoulders_overlap`），避免兩肩重疊時1–2像素的點位誤差造成大角度跳動；手肘高度不受影響。差異區塊固定提醒「只適用於站在投手正後方拍攝的影片；斜後方拍攝時，差異可能來自鏡位而非動作」。這兩項依11/23核准的[鏡位差異方案](view_mismatch_proposal_20261123.md)加入。

使用者每一格與範本每顆球的對齊配對各取該球的中位數值；至少2顆球有值才判定。使用者值超出範本各球的最小～最大範圍，且超出量大於門檻（兩肩5°、手肘10°）才算差異；連續差異格合成一段，最多顯示3段。每段卡片有描述、範本範圍、代表格號與「跳到這一刻」（把同步並排播放器移到該組配對）。文字只描述差異，不判斷好壞、傷害或該如何修正。只供顯示：`used_in_distance: false`、`pointwise_reliability: "unknown"`，不寫回任何保存檔。

**已知限制（11/23開發檢查實看）**：以保存的Q03（L03）與Q04（R01）在瀏覽器檢查，功能流程正確。這六支提供者原錄影是**固定後方、但明顯偏向一側**的鏡位（供片端紀錄為`Fixed rear, offset laterally`，畫面可見投手背號），參考投手則是沿投球方向置中的中外野後方轉播。兩種鏡位的水平偏角不同，2D投影下的兩肩傾斜與手肘高度會系統性不同；Q03對Snell的第1張卡片為+72°對範本−27°～−7°，畫面上同時是Q03抬腿對Snell跨步，配對到的動作時刻也不同，屬假差異。（同日稍早曾誤記為「側面拍攝」，已更正。）現行卡片在這類輸入上會誤導，不得把本批結果拿來調門檻；處理方案見[鏡位差異方案](view_mismatch_proposal_20261123.md)。

### 判讀中途停止的結果

「偵測到多段身體活動」代表系統找到數段動作，還無法選定足以比較的一次完整投球。若骨架已能判定左投或右投，結果頁會保留該側別，並提供已有的原片和骨架供回看。若側別也無法判定，頁面會顯示「無法分辨投球側」。尚未計算距離時，距離表會隱藏。

例如 Q01 判為左投，Logan Starnes 判為右投，兩案都因多段活動而停止。Starnes 的全身活動分為第 0–160 與 176–351 格。先前在第 263–270 格看見球向捕手移動，第 330–334 格則看見回球。兩者都落在第二段全身活動內。另存的三段手臂活動僅供覆核，現行流程依全身活動分段決定是否進行距離比較。[原片核對](g1_release_image_evidence_plan_20261115.md#單次結果)

## 同步回看原片與骨架

從比較結果按「查看影片證據」。有配對時間軸時，可用「同步播放」、拖曳影格滑桿，或按「上一格」／「下一格」停在同一原始影格。格號從 0 起算。要操作各自的播放器，可按「分開播放」，再按「返回同步回看」從原片目前的格號對齊。

只有原片且時間軸已核對時，顯示單片播放和逐格控制。缺少可核對的時間軸時，仍可用原生播放器觀看。瀏覽器若無法回報實際呈現的影格，會標示「依播放時間估計影格」。

Chrome 實測 Q02（306 格）與 Q04（275 格）的首格、相鄰格、第 105 格及末格能在兩個播放器呈現同一原始格，並確認播放、暫停與切換控制。使用 Q10 的保存拒絕紀錄驗證原片模式，285 格的首格與末格可定位。Q10 仍從展示步驟的覆核連結開啟。

這輪執行 JavaScript 測試 40 項與本機服務測試 20 項，全數通過。瀏覽器驗證前後七筆本機保存工作 SHA 一致，新增推論 0 次。

## 保存與重新開啟

首頁的「查看已保存工作」可重新顯示同一固定參考版本的工作，不會重新分析。新工作保存在 `analysis_results/local_app/jobs/<job_id>/`，包含原始上傳副本、既有 pipeline 輸出及介面工作紀錄。

為了展示已有的開發結果，管理者可在啟動時另加一個或多個 `--saved-result <既有distance工作資料夾>`。這只讀取已保存結果，不執行模型，也不把它當成新影片 cold run 的耗時證據。一般使用者選檔不需要這個參數。

一次只處理一個新工作。若要關閉服務，在啟動視窗按 Ctrl+C。若仍有工作執行，服務會等待它結束。再次啟動可恢復結果顯示；未完成的歷史工作列為中斷，不會自動重跑。

若顯示「工作狀態無法儲存」，代表最新的工作清單狀態未能寫入，現有影片與分析輸出仍保留。確認儲存空間與檔案存取恢復後，可提交另一支影片，系統不會自動重跑原分析。若重新啟動後該工作顯示中斷，是因為只能恢復最後一次成功儲存的狀態；可用的分析檔案仍在原工作資料夾。

預設模式會在服務的第一筆距離比較完整驗證並衍生固定參考庫。同一服務程序後續可重用已驗證的參考特徵。比較前後仍會核對來源 SHA-256 及路徑，來源有變動時不發布該筆距離。用已保存的骨架資料實測，首次距離階段 339.501 秒，第二筆 11.457 秒。[量測範圍與結果](g1_reference_reuse_plan_20261107.md)

## 重啟服務後重用固定參考庫

在這台電腦的專案資料夾開啟 PowerShell，執行以下短指令即可選用已驗證的固定參考庫。啟動器會開啟瀏覽器，並帶入已保存的資格路徑與可信 SHA-256。

```powershell
.\scripts\start_local_app.cmd /reuse-qualified
```

加上 `/no-browser` 可只啟動服務，兩個選項的順序皆可。直接雙擊啟動器時，沿用第一筆比較完整載入參考庫的模式。重用模式若缺少資格檔、來源異動或驗證環境不符，會顯示錯誤並結束。依下方說明恢復資格紀錄，或自行以原模式重新啟動。

11/18 從腳本所在子目錄使用這兩個選項啟動成功。首頁 HTTP 200，固定名單 6 位、保存工作 7 筆可讀。啟動器、本機服務及資格檢查共 37 項測試通過，涵蓋含空格的專案路徑、兩種參數順序、缺資格、錯誤選項及 CLI 失敗退出碼。新增推論 0 次，這次只驗證啟動接線。

完整 CLI 指令如下。兩個資格參數須一起提供。SHA-256 取自已保存的完整載入驗證紀錄，須保留該紀錄與原有資料路徑。

```powershell
.venv-analysis/Scripts/python.exe -B -c "from pitch_analysis.cli import main; main()" serve-local-app `
  --reference-release analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json `
  --reference-qualification analysis_results/g1_reference_qualification_20261115_01/qualification.json `
  --reference-qualification-sha256 b845f76521cea1c6e18971060262052f3851779a798508da0c0654ff5cd79f7a `
  --open-browser
```

只有固定版 `native-six-pitchers-v1-20261106` 支援這個模式。資格、來源或驗證環境核對失敗時，服務會顯示原因。可用「使用方式」的指令重新啟動原模式。驗證程式、schema 或 Python 環境有變更時，須重新完成完整驗證並取得新的資格紀錄。保存的 Cook 查詢在新程序中用 10.946 秒完成距離比較，服務初始化另用 1.407 秒。上傳新片仍需先完成追蹤和骨架擷取。[接入驗收](g1_reference_reuse_plan_20261107.md#1113-接入結果)

## 可選的四執行緒人物偵測

從專案根目錄執行下列指令，會同時啟用固定參考庫重用與四執行緒 CPU 人物偵測。之後照常在網頁選 MP4 並開始處理。

```powershell
.\scripts\start_local_app.cmd /reuse-qualified /four-thread-detector
```

也可單用 `/four-thread-detector`，或加 `/no-browser`；三個選項可交換順序。未提供此選項時維持原本的單執行緒。完整服務 CLI 對應參數為 `--detector-threads 4`，可選值為 1 或 4；其他分析 CLI 入口維持原有選項。

這個設定只調整相同人物偵測模型的 CPU 執行緒數；姿態模型、選人、門檻與比較方法沿用現行流程。正常新工作記為 `adopted_runtime`。啟動輸出和 `/api/config` 顯示設定，每筆新工作記錄 `detector_threads`；每個偵測分段的 `worker_metadata.json` 保存 worker 核對後的實際 4／1 執行緒設定。該工作另有 `query/preparation/detector_runtime.json`，綁定新 worker、傳輸介面及原有設定與來源 SHA；舊設定檔與歷史結果保留。

開發片 Q06 使用相同四執行緒計算完成整趟流程為 260.656 秒，原始輸出、overlay 及距離均與基線相同。新入口另用同一保存影格核對一次偵測，原始輸出逐位元組相同，並驗證骨架階段可重新讀取衍生設定。這些是開發證據，其他新片的整趟時間與 G1 動作完整性仍須依主計畫驗收。[量測、來源及限制](g1_query_latency_20261108.md#1119-四執行緒接入本機服務)

## 12/15 工程原型展示

1. 執行 [本機啟動指令](#重啟服務後重用固定參考庫)，再按首頁的「查看已保存工作」。
2. 依序選 `Q02 · 左投 · 已保存` 與 `Q04 · 右投 · 已保存`，按「開啟結果」。查看工程距離與分項後，按「同步動作對照」拖曳至中段，再示範慢放和逐組查看。
3. 開啟 [Q10 原片覆核](../analysis_results/prototype_independent_20261107_01/overlay_review/index.html#Q10)，展示「前景人物不唯一」的案例。最後說明全批驗證數字與限制。

| 展示案例 | 核對項目 |
|---|---|
| Q02 左投 | 田嶋大樹牛棚原片與骨架、三位左投的工程距離及六組分項。同步對照 Tarik Skubal，共 202 組 |
| Q04 右投 | `P-CL01` 牛棚原片與骨架、三位右投的工程距離及六組分項。同步對照 Tyler Glasnow，共 180 組 |
| Q10 拒絕比較 | [Q10 原片覆核](../analysis_results/prototype_independent_20261107_01/overlay_review/index.html#Q10)及「前景人物不唯一」的理由 |

若兩筆保存工作都缺，但固定庫與冷跑輸出仍在，從專案根目錄執行下列指令一次。若只有一筆缺失，只保留該筆的 `--saved-result`。每個 `--saved-result` 都會建立一筆介面工作紀錄。

```powershell
.venv-analysis/Scripts/python.exe -B -c "from pitch_analysis.cli import main; main()" serve-local-app `
  --reference-release analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json `
  --saved-result analysis_results/prototype_independent_run_20261107_01/Q02/pipeline/distances `
  --saved-result analysis_results/prototype_independent_run_20261107_01/Q04/pipeline/distances `
  --open-browser
```

固定參考庫為 `native-six-pitchers-v1-20261106`，六位各五球，共 30 球，其中 22 球可供數值比較。參考庫 JSON 的 SHA-256 為 `b54d78f843f5db26cbea4a037fd5fdf1da08601303962ac9a072d4ba6905134d`。回看所需的參考庫、結果、影片、骨架及來源檔保存在本機 `analysis_results/`，需保留原有相對路徑。

2026-11-10 從既有啟動入口檢查通過。Q02、Q04 均讀到同側三人、六組分項，以及可供瀏覽器分段讀取的原片與骨架，共四個影片端點回傳 HTTP 206。Q10 的覆核頁與原片均在，保存結果為 `ambiguous_foreground_subjects`。七筆既有介面工作檔案 SHA 不變，新推論 0 次。四段影片播放至末尾的證據來自 11/7 的瀏覽器回看。

2026-11-13 以 Chrome 核對新版介面。Q02、Q04 可從首頁開啟，先看到同側三人、工程距離與六組分項，再展開完整六人名單。390 像素寬的視窗可完整顯示數值。Q10 使用原有拒絕紀錄在暫時的測試服務呈現，顯示「證據不足 · 前景人物不唯一」和原片，展示時仍由上方覆核連結開啟。七筆保存工作 SHA 一致。JavaScript 36 項和本機服務 19 項回歸測試通過，新增推論 0 次。

全批 12 支原片有 9 支完成工程比較。8 支錯誤片都停止比較，其中 7 支符合預期拒絕原因。左右投盲評都未達原定門檻。新 MP4 走完整自動流程，耗時與品質須以獨立冷跑評估。[全部 20 案與原型限制](prototype_independent_evaluation.md#原型結果)

### 展示前核對檔案

11/18 以 `f763e61` 固定展示版本，核對 42 筆展示檔案引用與 442 筆參考庫引用。使用空白工作資料夾復原 Q02／Q04，兩案的原片、骨架與參考片共六個媒體端點均回傳 HTTP 206。Q10 的展示影片完整解碼 285 格，保存結果為「前景人物不唯一」。七筆既有介面紀錄的 SHA-256 一致，新增推論 0 次。[11/18 凍結清單](dataset_selections/engineering_demo_freeze_20261118.json) · [11/15 歷史清單](dataset_selections/engineering_demo_freeze_20261115.json)

11/19 工程原型交付採用[本次交付清單](dataset_selections/engineering_prototype_delivery_20261119.json)，程式基線為 `9b966e1`。舊11/18清單中的啟動器、CLI、app.js、server.py雜湊早於四執行緒入口與狀態寫入修正，因此保留舊清單，另綁定本次已測試的四個檔案；影片與442筆參考來源均未改動。新清單42筆直接引用核對成功，Q02／Q04的6個影片端點均為HTTP206，7筆既有工作未改動，未提交新分析。下方指令以本次交付版本為準。[交付入口與限制](ENGINEERING_PROTOTYPE.md)

在專案根目錄執行以下保存資料／參考來源檢查。交付清單同時綁定舊介面程式；新增角度功能的分支會有不同入口程式SHA，下方排除這些入口，仍核對原資料及參考庫封存來源。程式版本由對應Git commit還原，不把新程式改回舊SHA來湊核對。缺少資料或雜湊不同時，按清單把原檔還原到原本的相對路徑，再用上方 `--saved-result` 恢復缺少的介面紀錄。`analysis_results/` 需要本機資料副本，Git checkout只會取得程式和清單。

```powershell
@'
from pathlib import Path
from pitch_analysis.native_pose_io import BoundReader, read_json

root = Path.cwd()
manifest = read_json(root / 'docs/dataset_selections/engineering_prototype_delivery_20261119.json')
direct = [ref for ref in manifest['required_refs']
          if not ref['path'].startswith(('src/', 'scripts/'))]
reader = BoundReader(root, direct)
catalog = reader.json(manifest['reference_release_ref'])
refs = [*direct, *catalog['closure_refs']]
reader = BoundReader(root, refs)
for ref in refs:
    try:
        reader.path(ref)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{ref['path']} | {error}") from error
print(f'OK | {len(direct)} saved data files | {len(catalog["closure_refs"])} catalog references')
'@ | .venv-analysis/Scripts/python.exe -B -
```

## 11/6 介面驗證紀錄

已用保存的左右投結果實際檢查同側分組、六組分項及原片／overlay播放；另以無效 MP4 確認失敗原因，模型呼叫為0。預覽使用的小型 H.264 測試片只用於介面檢查，不是投手資料或驗收樣本。

本輪沒有重跑既有參考庫或新的真人 MP4 推論。完整新影片 cold run 的泛化、動作完整性、耗時與相似度偏好，仍依主計畫的 G1／G5處理。既有模型、追蹤、窗口、特徵、距離、門檻、raw 與人工 GT 保持。

[本輪紀錄](dataset_selections/g4_local_app_20261106.json)
