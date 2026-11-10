# G1 影像完整性可行性方案

2026-11-07（台灣）。**方案待核准。** 正式完整性仍是發佈阻斷，12/15 維持本機工程距離原型。這份方案只規劃一次開發檢查，採用決定另行提出。[主計畫](PROJECT_PLAN.md)

## 唯一候選方法

從投手的原始畫面找出依序可見的準備、投球與收尾。既有骨架速度／支撐規則與序列模板已各自封存。這次使用有序 RGB 影格，觀察投手是否在開始投球前已有可見準備、是否完成一次投球，以及投球後是否完成揮臂與恢復平衡。

- 候選固定為官方 `Qwen3-VL-2B-Instruct`，在隔離環境以本機 CPU 推論。官方權重約 4.26 GB，支援多影像輸入。本機耗時及棒球判讀能力待量測。[官方模型卡](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) · [官方檔案](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct/tree/main)
- 每個視圖等距取 **16 個原格**，保留首尾，等距位置取最近整數格。維持比例，長邊最多 448 像素。模型只收到有序影像與 0–15 的樣本編號。原格對照保存在程式外層，影片時長、檔名、手側、裁切格號及人工答案只供離線評分。
- 每支只做一次固定提示及決定性生成。輸出需指出同一位投手、一次投球，並用嚴格遞增的三個樣本編號指向可見的準備、主要投球動作與收尾。畫面不足、人物歧義、格式錯誤或索引無效，一律記 `unknown`。`supported` 只表示這三段有自動影像證據。樣本編號留作回看，既有比較窗口繼續使用原政策。
- 在第一筆推論前固定權重版本與 SHA、套件版本、CPU 執行設定、樣本規則、提示全文、輸出格式及判定數字。影片在本機處理，正式流程不載入這個候選。

## 執行上限與停止條件

| 關卡 | 資料和上限 | 事先判定 |
|---|---|---|
| 相容性 | 一次隔離環境準備，一次非真人合成輸入 | 模型可載入，合成輸出可解析，單支讀格至結果不超過 30 秒。資源或相容性不足即停。 |
| 既有開發視圖 | R01–R12，四個原來源，各有完整、缺準備、缺收尾視圖 | 四支完整片皆 `supported`，左右各兩支。八支截短片最多一支錯收。任何必要來源缺失或單支超過 30 秒即停。 |
| 長度交錯對照 | 既有右投事件紀錄的三個視圖，見下表 | 短的完整片要 `supported`，兩支較長的截短片都不能被判 `supported`。 |

R01–R12 的完整片至少 5.033 秒，截短片最長 4.238 秒，單看片長即可分開。因此它們只作初篩。固定樣本數與隱藏時間可減少直接洩漏，影像內容仍可能含有節奏線索。第三關用較長的截短片挑戰這個捷徑。

| 視圖 | 原格範圍（含首尾） | 原生長度 |
|---|---|---:|
| 山本 `pitch_004` 完整片 | 全片 | 3.800 秒 |
| 大谷 `supplement_001` 缺準備 | 43–334 | 4.872 秒 |
| 山本 `pitch_002` 缺收尾 | 0–155 | 5.200 秒 |

三個視圖沿用上一輪已固定的來源或事件截點。總上限 **1 次合成、15 次開發視圖推論、0 筆新增人工標註、0 次人物偵測或 pose 重跑**。每關達標才往下走。任何失敗即保存原因並封存本方法，本輪只使用一個模型、一套提示與一組樣本規則。

**三關通過只記為可行。** 既有左投開發視圖缺少長度交錯的對照，正式接入前須另提左投對照、轉播適用性與整合驗證的範圍。已看過的原型 Q01–Q12／E01–E08 排除於選擇與調整。正式 G5 另凍結獨立來源，維持第 7 節的發佈要求。

## 獨立的耗時量測

G3 已保存的左投開發查詢 `left_001` 已完成一次離線距離診斷，使用原固定參考庫及單調時鐘。人物偵測、pose 與影像模型呼叫均為 0。距離、同側分組、共同關節組、分母、狀態與來源綁定均與 G3 原始結果一致，特徵檔 SHA 一致。

| 階段 | 秒 |
|---|---:|
| 查詢證據與特徵準備 | 2.469 |
| 固定參考庫載入、重新衍生及驗證 | 250.558 |
| 來源 SHA 檢查與比較準備 | 0.782 |
| 對齊與彙總 | 1.436 |
| 保存及後續驗證 | 0.766 |
| 合計 | 256.012 |

本次約 97.9% 時間落在固定參考庫載入階段。下一個效能方案可先針對同一參考版本的重複衍生，保留來源變更拒絕及距離一致性。這是一次保存結果續算，正式 300 秒門檻仍以 MP4 冷跑量測。量測在 `analysis_results/g1_saved_distance_latency_20261107_01/latency_diagnostic.json`。

查詢階段的解碼、人物偵測、主體選擇、骨架、overlay 與動作證據須另做一次開發片量測。現有工作紀錄只保存 worker 請求起訖事件與 SHA，無法從保存資料拆開推論、傳輸和日誌耗時。

模型試驗需依主計畫第 8、10 節核准後才啟動。核准範圍是官方權重、隔離環境與上述一次可行性檢查。正式接入、效能優化與新驗收另定範圍。

## 2026-11-08 來源與取樣檢查

已核對 67 筆 SHA 來源引用。R01–R12 的 12 支覆核視圖、逐格對照及 HSU 答案均吻合，四支完整、四支缺準備、四支缺收尾。C01–C03 依序使用山本 `pitch_004` 第 0–113 格、大谷 `supplement_001` 第 43–334 格、山本 `pitch_002` 第 0–155 格。原片 SHA、格數、出手及裁切界線與既有事件紀錄吻合。大谷使用已確認事件完成的覆核紀錄，評分範圍為事件衍生的對照。

共七支原片、15 個開發視圖、240 個取樣位置。每視圖的第 `k` 個取樣是 `first + floor(k * (last - first) / 15 + 0.5)`，`k` 從 0 到 15。取樣的原始 BGR SHA 逐格與保存骨架的解碼 SHA 相同。將長邊超過 448 像素的畫面按比例以 OpenCV `INTER_AREA` 縮小，轉 RGB 並保存樣本雜湊。原格位置、來源資料及答案只存在評分側。取樣清單與 20 支凍結原型影片的檔案 SHA 無重疊，已知原始來源 ID 也無交集。舊素材的來源身分仍受原紀錄的缺值限制。

素材檢查已完成，模型、人物偵測與 pose 呼叫均為 0。本機證據為 `analysis_results/g1_visual_completeness_preflight_20261108_01/input_preflight.json`，SHA-256 為 `224854a47a20f5f20280cd1ba23af2d85b77e76d71efec6e2b3b47c602838586`。

## 可審閱的單次試驗設定

模型側使用中性的樣本編號及 RGB 畫面。評分程式才讀 R／C 識別碼、手側、視圖長度、來源及標註。下列為擬定的固定提示，正式執行前與套件、模型版本、權重 SHA、CPU 設定及解碼方式一起封存。

```text
The 16 images, numbered 0 through 15, are ordered from the beginning
to the end of one clip. Determine whether they visibly show the same
pitcher preparing before delivery, making exactly one delivery, and
completing the follow-through and recovery after delivery.
Return supported only when all three stages and the same pitcher are
visually clear. If the opening is already mid-delivery, the ending cuts
off recovery, or any stage, identity or pitch count is unclear, return
unknown. Use visible evidence only. Return one JSON object without prose.
Supported keys are status, same_pitcher, visible_pitch_count,
preparation_sample, delivery_sample, recovery_sample.
Unknown has only the key status.
```

只有合法 JSON 且 `status="supported"`、`same_pitcher=true`、`visible_pitch_count=1`（整數），並提供三個嚴格遞增的 0–15 整數索引時，才記為 `supported`。其餘輸出記為 `unknown` 並保存原始結果。依前述三關和單片 30 秒上限依序停止。

本機 7.34 GiB 實體記憶體，檢查當下可用 **0.91 GiB**。D 槽有約 204 GB 可用；既有分析環境目前沒有 Torch、Transformers 或 Safetensors，預設快取也未找到此模型。核准後先重新檢查可用記憶體，資源不足時在下載或載入前停止。權重約 4.26 GB 只供估計，還須給執行環境留空間，實際相容性和單片 30 秒仍由合成關判定。

## 2026-11-10 資源重查

依既定的單次本機試驗範圍重查。15:28（台灣）Windows 回報實體記憶體總量 7,879,069,696 bytes（7.34 GiB），可用 747,454,464 bytes（**0.696 GiB**），使用率 90%。D 槽可用約 203.4 GB，已設定的 Hugging Face 快取位置未找到候選模型。

可用實體記憶體低於權重估計大小，依預定條件停在下載前。本次模型呼叫數為 0，合成關尚待執行。後續可在資源符合時從合成相容性關開始，沿用已核對的 15 個開發視圖。
