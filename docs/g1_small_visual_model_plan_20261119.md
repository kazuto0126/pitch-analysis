# G1 單次提案：直接判讀整次投球是否完整

2026-11-19（台灣）。**提案，尚未核准或執行。** 本輪先完成既有素材與官方模型檔案的可用性檢查。新模型下載、安裝、載入及推論皆待確認。

## 要解決的問題

系統需要分辨「準備與收尾都保留」「缺準備」「缺收尾」「無法判斷」。依[主計畫第 7、8 節](PROJECT_PLAN.md#7-先寫定的-mvp-發佈門檻)，這不要求精確五事件或啟動／收尾定位到 ±0.15 秒。新的判讀結果仍須能拒絕截短片，不能把中間一小段動作當成完整投球。

舊試驗保持封存：序列模板校準無法分離、局部骨架與移動訊號反覆出現；11/18 短窗模型即使只看是否支持完整，也只有完整 1/9、截尾誤收 1/9。較大的 Qwen 影像語意模型則停在合成格式／時間限制，真人視圖未評分。因此本提案是另一個模型與執行環境的有界版本，不重判任何舊試驗成功。[短窗結果](TEST_PLAN.md#g1-全片動作辨識短窗) · [前次影像試驗](g1_visual_completeness_plan_20261107.md) · [結構化版本](g1_structured_output_plan_20261110.md)

## 一個固定候選

使用 Hugging Face 的 `SmolVLM2-256M-Video-Instruct`，以 ggml-org 提供的 Q8_0 語言模型與 Q8_0 影像投影檔，在官方 llama.cpp `b12521` 的 Windows x64 CPU 可攜版執行。原模型支援多影像／影片輸入，llama.cpp 列有這個模型及 CPU、JSON schema 輸出介面。這些只證明有候選入口，沒有證明棒球判讀能力、這台筆電的 RAM 或耗時。[原模型卡](https://huggingface.co/HuggingFaceTB/SmolVLM2-256M-Video-Instruct) · [官方量化檔](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/tree/main) · [固定 runtime 文件](https://github.com/ggml-org/llama.cpp/blob/b12521/tools/server/README.md)

| 固定下載項目 | 官方頁面顯示大小 | SHA-256 |
|---|---:|---|
| `SmolVLM2-256M-Video-Instruct-Q8_0.gguf` | 約 175 MB | `ab12ad7a42e2ed0e72e7f8136d0f71b190797f0c9834f0036c714ffb7b6617ed` |
| `mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf` | 約 104 MB | `05d5751132244a6ebd64cba9b34898c0d874b2cb78159d758e1d4da3aad91581` |
| `llama-b12521-bin-win-cpu-x64.zip` | 約 24.4 MB | `bd4e093bce292452248c318d4b176fbfebe1ca43a7f3779ebb3846fe7753653e` |

合計約 304 MB 是下載大小，**不是記憶體需求實測**。下載前後均驗固定 SHA，異動即停，不自動換版本、量化檔或模型。原模型卡的 GPU 記憶體數字不作為 Windows CPU RAM 證據。[語言模型 SHA](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/blob/main/SmolVLM2-256M-Video-Instruct-Q8_0.gguf) · [影像投影 SHA](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/blob/main/mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf) · [CPU 發布檔與 SHA](https://github.com/ggml-org/llama.cpp/releases/expanded_assets/b12521)

全部放在新的 `analysis_results/g1_small_visual_model_trial_<執行日期>_01/`。不安裝 Torch、不改現有 Python、PATH 或系統套件。推論只走本機 CPU、127.0.0.1，圖片不送到外部服務。

## 輸入、判讀與防止答案洩漏

- 沿用已覆核的 R01–R12、C01–C03，再用 L01–L04 檢查左投的片長交錯。共 19 個視圖、7 個完整、12 個截短；都是開發資料，非獨立 G5 素材。原片與同源裁切始終記為同組，不報成 19 個獨立人物。
- 每視圖固定 16 個等距原格，包含首尾。原格為 `first + floor(k * (last-first) / 15 + 0.5)`，`k=0..15`。不依事件挑格、不補幀。原圖解碼 SHA 與保存證據核對；少格或缺人框直接記為缺值／未知，不補跑偵測。
- 使用這 16 格既有投手人框的聯集，四邊各加聯集寬／高的 10%，裁到畫面內。16 格共用同一個 ROI，等比例縮放並置中於 512×512 黑底，不鏡像。它只減少背景並保留連續動作；不改 source、座標或追蹤。這一輪有「既有投手框正確」的前提，達標仍不等於自動選人已整合驗收。
- 模型只收到有序 RGB 圖片和樣本序號 0–15。檔名、投手姓名、手側、原格號、秒數、視圖標籤、GT 與切點不入 prompt。固定模型零樣本判讀，不訓練、不用這批答案挑提示或參數。
- 回傳四類之一：`complete`、`missing_preparation`、`missing_follow_through`、`unknown`。`complete` 另須提供三個嚴格遞增的樣本索引，指出模型認為可見的準備、投球與恢復；其他類別三欄皆為 null。這些是模型建議的觀看位置，不是生物力學事件或人工 GT。
- 用 JSON schema 約束生成，再做獨立格式／索引／順序驗證。格式錯誤、人物不明、多次投球、不可判讀、超時與資源中止皆保留實際原因；不清洗成成功、不再問第二次。全部原始回應保存後，評分程式才讀人工答案。

固定提示（圖片依序穿插，僅用中性樣本編號）：

```text
The 16 images numbered 0 through 15 show one clip in time order.
Judge whether the visible pitcher is shown preparing before beginning
the delivery and completing the follow-through and recovery afterwards.
Choose complete only if the same pitcher and all of these stages are
clearly visible in order. Starting mid-delivery is missing_preparation;
ending before recovery finishes is missing_follow_through. If both ends
are missing, the person or pitch count is unclear, or evidence is not
clear, choose unknown. Do not infer missing stages from the middle.
Return one JSON object with status, preparation_sample, delivery_sample,
and recovery_sample. For complete, choose three strictly increasing
integer sample numbers from 0 to 15 that show those stages.
For every other status, all three sample fields must be null.
```

## 一次執行與固定決策

### 已完成的來源預查

19 個視圖來自 11 支相異原 MP4，不代表 11 個獨立人物／session。右投為 3 完整、3 缺準備、3 缺收尾；左投為 4 完整、3 缺準備、3 缺收尾。91 筆保存來源引用 SHA 全部吻合，304/304 個取樣位置有合法既存人框，19 個視圖都可計算共用 ROI。等距格號與先前 R／C 及 L 的取格紀錄一致。

這次只讀 SHA 綁定的資料，解碼、裁圖、模型載入／推論、評分與 GT 修改均為 0；尚未實測裁圖內容、CPU 相容性或模型能力。預查輸出為 `analysis_results/g1_small_vlm_preflight_20261119_01/preflight.json`，SHA-256 為 `75eca72dec5e51967f9ad8d9039fe4f1a4db0b3c7b5a74c82b09e98bc4edbcff`；同目錄 `check_inputs.py` 保留可重現的來源核對方式，其 SHA-256 為 `50df7f2103f8747467d91f4ba62d543baabcc8d8b558890a3a06403c934441e2`。核准後凍結此清單與 prompt，逐格解碼／裁圖會在實際試驗內核對，不能跳過該關。

### 三關只跑一輪

| 關卡 | 上限 | 通過條件 |
|---|---|---|
| 可攜環境／合成相容性 | 一次，16 張無人物的合成圖 | 可啟動、輸出合法且為 `unknown`；單次冷啟動至結果不超過 30 秒，資源不超限 |
| R01–R12 與 C01–C03 | 15 次，各視圖一次 | R 的 4 支完整皆接受、8 支截短最多誤收 1 支；C01 短完整接受，C02／C03 較長截短均不接受 |
| 前關達標才評 L01–L04 | 4 次，各視圖一次 | L01／L02 完整皆接受；L03／L04 較長截短均不接受 |

沿用前次影像方案 R／C 的完整片與誤收數字，加入已有人工答案的左投長度對照。沒有精確事件定位門檻，不修改第 7 節的正式 10/12、自拍 5/6、偏好 75% 或五分鐘要求。`unknown` 的完整片仍算漏掉，不能靠全部拒絕達標。截短判成另一種截短雖未誤收，也必須在四類混淆表列為原因判錯。

每關評完依表決策；任一條未達便封存，不調 prompt、換樣本或模型再跑。逐案列出真值、原始答案、合法化狀態、是否錯收／漏收、三個樣本位置、耗時與資源，依左右投和來源分組彙總。只有三關都達標才提出正式接入範圍，仍須另確認，不能直接打開產品排名或宣告 G1／MVP PASSED。

若未達標，停止這次低資源影像語意路線，保留 12/15 既定工程原型交付與未解原因；後續的「繼續」不自動授權另一個模型試驗。

## 資源與停止上限

這些是待驗證的硬上限，不是已量到的性能：

- 最多 1 次合成＋19 次開發推論；人物偵測、RTMPose、新人工標註均為 0。任何有模型嘗試紀錄的視圖不自動重跑。
- 下載總量上限 512 MiB；載入前可用實體 RAM 至少 1,536 MiB，運行時低於 512 MiB 即停止。實測不符就結案，不要求同學另外跑一台電腦。
- 包含取格、模型冷啟動、生成、解析與關閉的單視圖上限 30 秒；整輪工作上限 600 秒，監控整個程序樹的工作集峰值上限 1,024 MiB，並另記已提交記憶體。下載時間另列。
- 固定 CPU 4 threads、單一 slot、context 4,096、batch／ubatch 128、最多生成 128 tokens、temperature 0、seed 0，關閉 GPU offload、mmproj offload 及隱藏 warmup。每個視圖重新建立模型程序，避免把暖快取當冷跑。
- 若權重、可攜執行檔、schema 或多影像能力不相容，記錄原因即停；不在本輪改走 Transformers、GPU、遠端 API 或更大的模型。

正式流程的模型、選人／追蹤、品質門檻、動作窗口、固定六人庫、raw 與 GT 保持。通過本輪僅代表這批資料的整片影像判讀可行，還需計入完整查詢時間並驗證自動選人的新片。Q06 的 260.656 秒僅供整合預算參考，不能直接加上尚未量到的模型秒數宣告五分鐘通過。

## 此刻的狀態與下一步

本輪只準備提案和來源可用性資料，未下載／載入新模型，未執行試驗，也未改產品程式。核准後才實作隔離 runner、用合成測試核對來源／格式／呼叫預算／停止，再依表只跑一次。待確認是因為[主計畫第 8 節](PROJECT_PLAN.md#8-固定順序里程碑與完成定義)要求新 G1 方法先有明確方案，第 10 節規定「新模型、追蹤政策改動或資料契約範圍改動先提出具體方案」。

12/15 維持工程距離原型；本提案不改期、不改驗收，也不啟動 G5。
