# G1 人物偵測的 DirectML 單次試驗方案

2026-11-13（台灣）。**已核准，11/15 依記憶體前置條件停止。** 這輪原定判斷同一份人物偵測模型能否在本機 Windows 筆電加速。[前置結果](#1115-前置結果)

## 為何先測這個

既有量測顯示，人物偵測回應等待佔一支左投開發片比較前耗時的 78.9%。已結案的雙執行緒試驗平均每格只省 0.187 秒。加入約 11 秒的參考庫比較後，較長的 Q06 仍估計超時 99.422 秒。Q06 共 367 格，現有 321 格上限使它需要啟動兩個偵測程序。[耗時與既有試驗](g1_query_latency_20261108.md) · [參考庫接入量測](g1_reference_reuse_plan_20261107.md#1113-接入結果)

本機為 Ryzen 7 PRO 5850U、AMD Radeon 內顯，可見實體 RAM 7,514 MiB。兩次唯讀取樣可用 RAM 約 911–1,050 MiB。系統有 DirectML DLL，既有 Python 環境只列出 `CPUExecutionProvider` 與 `AzureExecutionProvider`。GPU session、模型相容性及加速幅度尚未量測。[AMD 硬體規格](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-pro/ryzen-pro-5000-series/amd-ryzen-7-pro-5850u.html) · [ONNX Runtime DirectML 文件](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html)

## 試驗範圍

- 使用現有 YOLOX-m HumanArt 640×640 ONNX，SHA-256 `3dea6513388889f0fff4b77bf7a26013600321b9eb9ceb0e9a400a82572f5f23`，檔案約 96.7 MiB。沿用全畫面前處理、逐格輸出、既有候選門檻與選人政策。
- 只在隔離環境使用 `onnxruntime-directml==1.24.4` 的 CPython 3.12 Windows x64 wheel，25.1 MB，SHA-256 `f2ecb68b7b7b259d2ef3112ae760149f9b5a1e7c0fbb73d539da6250a648a614`。保留既有 NumPy 2.2.6。先確認 DirectX 12 裝置與實際 Radeon adapter，記下版本、裝置 ID 和驅動。採循序執行及停用 memory pattern，沿用一次一個請求。既有 CPU 1.23.2 環境和正式啟動入口維持原設定。[固定 wheel](https://pypi.org/project/onnxruntime-directml/1.24.4/#files) · [DirectML session 選項](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html#configuration-options)
- 先在無模型 session 的程序核對軟體與來源，再分開執行一次既有 CPU worker、一次 DirectML worker。每組 48 次人物偵測，合計最多 96 次。兩組重建同樣的保存影格張量。人物偵測以外的模型推論與新增人工標註皆為 0。
- 一次只保留一個 worker 和當前影格張量。每組啟動前可用實體 RAM 須至少 1,024 MiB，執行中每秒抽樣低於 512 MiB 即停，另記錄程序峰值工作集與最低可用 RAM。兩組量測共用 150 秒上限，含啟動、逐格請求和寫入證據。環境或裝置不符、模型載入失敗、超時或超出記憶體預算時，保存原因後結案。

## 固定樣本

兩支是已保存的 G1 開發片，各取 24 格。前 15 格涵蓋原有選人的觀察窗，另外 9 格涵蓋各片不同動作位置。Q06 只用來估算所需加速，原型獨立資料留在原評估集合。

| 開發片 | 原始格號，從 0 起算 | `preparation/job.json` SHA-256 |
|---|---|---|
| Cook 右投，251 格 | 0–14、33、75、109、156、175、191、218、239、250 | `ae06e4e9977fc1f1055576034b92ed6024beb0436399f79c1ec1cb8e2beff1ac` |
| Edling 左投，204 格 | 0–14、26、45、54、70、86、127、154、187、203 | `2ed9649cff8cd27cf5805174707dc578e67a56311ed78e62136c810d5441a555` |

保存來源位於 `analysis_results/g1_controlled_capture_baseline_20261112_01/{right_001,left_001}/preparation/`。已核對 48 筆保存回應切片的 SHA。CPU 對照須重現 48 筆保存輸出位元組；兩組輸入皆須重現保存 BGR、前處理幾何及張量 SHA。試驗前固定兩份原片、候選紀錄、呼叫日誌、原始回應及執行碼雜湊。

## 一次篩查的判定

1. **實際加速。** 由 ONNX Runtime profile 確認模型的卷積主幹在 DML 執行，逐項列出仍用 CPU 的算子。整個模型走 CPU 或無法判別執行裝置時，停止。兩組使用同等的計時、記錄與同步寫入設定；把 session 啟動與首格暖機另列，其餘用父程序請求耗時評分。
2. **可填平時間缺口。** 取兩支開發片各自的平均每格節省量（排除各片第 0 格），再取較小者。每組以 Cook 第 0 格作首格暖機，並把其請求時間加到該組啟動時間。用 `365 × 每格節省量 + 2 × (CPU 啟動加首格 − DML 啟動加首格)` 估算 367 格、兩個 worker 的保守節省量，須至少 **99.422 秒**。估算只決定是否值得跑整片，正式 300 秒條件以單一新 MP4 從提交到結果的實測判定。
3. **選人一致。** 48 格的合格人框數與候選狀態須一致；每個合格框以同格唯一一對一配對核對，原畫面四邊各差至多 **1 像素**，IoU 至少 **0.98**，分數差至多 **0.005**。每支前 15 格用原 selector 重播，要求初始化選中同一人，所有可見關聯、空格及處置一致。保留原生輸出和差異。兩段前窗只能檢查初始化，整片追蹤和歧義拒絕留到後續獨立測試。

任一項未達即封存本輪。三項全達才提出第二階段的整片接入範圍。屆時用事先指定、未用於本輪的新 MP4 核對完整追蹤、拒絕狀態、overlay、有效骨架與比較輸出，量實際 300 秒及 RAM。正式發佈仍需 G1 動作完整性和 G5 獨立驗收，12/15 交付依既有本機工程原型。

## 11/15 前置結果

隔離環境載入 DirectML 1.24.4、NumPy 2.2.6，兩個 execution provider 均可列舉。官方 wheel SHA-256 與計畫一致。DXGI adapter 0 是 AMD Radeon 內顯（裝置 `0x1638`，驅動 `31.0.21923.1000`），Direct3D 12 裝置檢查成功。

啟動前每秒量一次可用實體 RAM，12 次為 **708.09–802.82 MiB**，全部低於 1,024 MiB。依核准方案停止。模型 session、CPU／DirectML 偵測和 pose 推論各為 0。模型的 GPU 算子配置、省時效果和選人一致性均未評估。正式流程沿用 CPU，G1 與正式 MVP 門檻照主計畫。

前置結果及 12 筆取樣保存在 `analysis_results/g1_detector_directml_trial_20261113_01/`。`preflight_result_20261115.json` 的 SHA-256 為 `3688013c08094da0e5f2eef774438c98c80f33c7b9f1b29fcb698e9691140dd5`，其中 `plan_ref` 綁定核准方案原版 `7efa2c7`。
