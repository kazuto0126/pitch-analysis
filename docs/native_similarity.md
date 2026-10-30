# 原生動作距離：G1 開發入口

2026-10-30。這是[主計畫](PROJECT_PLAN.md)第5節的第一版可執行基線，revision 0；
先寫定方法，再讀取本輪實際距離。不是已驗收的相似度、百分比或人體精確度。

## 固定方法

- 使用 COCO17 的雙側肩、肘、腕、髖、膝、踝 XY，共十二點。只用原始 model_observed 座標；有座標不等於可見或可靠。
- 每格減雙髖中心；尺度為整片有效雙肩中心到雙髖中心正長度的中位數。不旋轉、不鏡射、不插值，也不改 raw。
- 動作窗口沿用 query/motion.py revision 0；參考與查詢相同。參考投球側用已驗證 metadata，自動側別另列診斷；查詢側別仍自動判定。
- 比較副本以30 Hz選最近原格，同距離取較早原格。24 FPS可能重複來源格；原格覆蓋分母不受重複選樣增加。
- 六組等權、組內兩側等權。每組原窗口正規化原始座標覆蓋至少80%；至少四組，含肩、髖、膝與肘／腕至少一組。
- query與全部同側、非自身、已具備特徵的參考片取同一組別交集；不按投手挑選較有利遮罩。原生模型分數沒有新增為可靠性門檻。
- 局部距離是每組兩點平方XY差平均後開根號，再平均有效組；每個對齊格至少四組且含上述必要組。缺值不填0。
- DTW帶寬15%，格數寬度為 max(abs(N-M), ceil(max(N,M)*0.15))，與既有索引帶寬慣例一致。最小累積成本路徑最後除路徑長度；同成本依對角、上、左決定。保存每一步雙方原格、秒數及各組有效分母。
- 每位至少三球成功對齊，才提供有效逐球距離的中位數；各組亦列各自有效球數。相同投球側三位均具備時，底層演算法才可建立完整分組結果，精確同距離並列。
- 同來源SHA不與自身比較；重複來源或投手／球號拒絕。異側不適用，缺球不補造。

## 資料與結果界線

開發 bank 只收通過既有 accepted native loader 的結果；不放寬原入口、不自動提升候選或未覆核query。
保存六人名單、來源／review／骨架／特徵SHA及版本；未知來源或session仍為null，不從資料夾日期推測。
山本003保持排除。新bank僅為development_only，不等於正式六人庫發布。

本入口一律抑制產品排名與 compared 成功狀態，即使底層有足夠數字；逐點可靠性unknown、可用性null。
活動窗口完整性未確認、觸邊與來源限制另列。沒有警告不等於完整投球；準備或收尾缺失尚未自動解決。
既有GT、人工作業事件、模型／追蹤政策與Phase2門檻不修改。

## 指令

在專案根目錄，以已安裝的pitch-analysis CLI執行：

```text
pitch-analysis build-native-development-bank config/native_similarity/development_references_v1.json --output analysis_results/<new_bank>
pitch-analysis compare-automatic-query analysis_results/<completed_query> --reference-bank analysis_results/<new_bank>/native_reference_manifest.json --output analysis_results/<new_distances>
pitch-analysis run-automatic-query <single_pitch.mp4> --development-reference-bank analysis_results/<new_bank>/native_reference_manifest.json --output analysis_results/<new_job>
```

前兩項不呼叫模型。第三項讓新MP4經同一自動選人／pose／動作流程再產生開發距離；bank是部署設定，不是每次查詢的人工作業。
不提供左右投、框號、事件或人工接受參數。已完成query可用第二項續算，來源job不改寫、不重跑推論。
所有輸出必須為新的analysis_results目錄，拒絕覆寫；來源SHA變化會拒絕。

狀態 initial_distances_prepared 僅代表至少一位具備開發距離，不能當成產品成功。
缺三人完整覆蓋保留 incomplete_reference_coverage；無可比較距離回 insufficient_evidence；資料／環境錯誤回 failed。
CLI只有對應的中間步驟完成時退出0，其餘退出1，JSON保留實際原因。

下一步仍依G1完成動作完整性及左右投自拍開發檢查，再進入G2／G3；不因本文件新增驗收輪次。
