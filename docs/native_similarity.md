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

固定六人參考版本使用下列入口，仍不開啟產品排名：

```text
pitch-analysis compare-automatic-query <completed_query> --reference-bank analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json --output analysis_results/<new_distances>
pitch-analysis run-automatic-query <single_pitch.mp4> --reference-release analysis_results/native_reference_releases/native-six-pitchers-v1-20261106/native_reference_release.json --output analysis_results/<new_job>
```

`--reference-release` 與 `--development-reference-bank` 互斥。固定版本讀取器驗證來源、覆核及方法後才提供相同數值；失敗不改用其他版本。此版本只解除參考庫未發布的阻斷，`motion_completeness_unresolved`、產品排名關閉及 formal_acceptance=false 保持。詳見[固定參考版本](native_reference_database.md)。

2026-11-06實際續算：right_001與left_001都成功讀取固定版本並退出0，各完成11球對齊、各涵蓋三位同慣用手投手。所有投手距離、各組分母、共同mask、來源清單及排除數均與v5完全一致；下面v5數值表繼續適用。兩份新輸出位於analysis_results/g3_reference_release_20261106_01/comparisons/，原query及原v5結果保持，模型呼叫0。[發布接線證據](dataset_selections/g3_reference_release_20261106.json)。

狀態 initial_distances_prepared 僅代表至少一位具備開發距離，不能當成產品成功。
缺三人完整覆蓋保留 incomplete_reference_coverage；無可比較距離回 insufficient_evidence；資料／環境錯誤回 failed。
CLI只有對應的中間步驟完成時退出0，其餘退出1，JSON保留實際原因。

現行順序依主計畫2026-10-30的使用者核准：G2／G3先行，完整性保留為正式發佈阻斷項；不新增驗收輪次。

## G2 比較與結果基線完成（2026-10-30）

2026-11-05三十球更新：新Y01整片已獲HSU接受，449原格原值保持；v5設定config/native_similarity/development_references_v5_thirty_20261105.json、bank位於analysis_results/g3_thirty_reference_admission_20261105_01/development_bank/。六位各5來源，總30來源／22有特徵／8排除；山本4、大谷4、Glasnow3、Snell4、Kershaw4、Skubal3，Y01 ready，舊29球動作／特徵／排除原因不變。方法／窗口／共同組門檻保持，沒有新推論或GT。三十球資料接入完成不等於正式manifest／固定發布版本完成；formal_release=false、reference_release_qualification=not_evaluated，產品排名與G1完整性阻斷保持。[新接入與比較證據](dataset_selections/g3_thirty_reference_admission_20261105.json)。

v5兩份保存query皆退出0、job_status=initial_distances_prepared，左右投各完成11球對齊，分別涵蓋三位同慣用手投手；六組共同mask保持。山本加入Y01後有效球數從3增至4，中位距離相應改變，其餘五位的距離與分母保持。以下按固定名單列出開發工程距離，沒有相似度百分比或產品排名：

| 保存query | 同側參考投手 | 有效對齊球數 | 中位工程距離 |
|---|---|---:|---:|
| right_001 | 山本由伸 | 4 | 0.27675594646044305 |
| right_001 | 大谷翔平 | 4 | 0.5016436902508011 |
| right_001 | Tyler Glasnow | 3 | 0.4731811117367792 |
| left_001 | Blake Snell | 4 | 0.29409971523662265 |
| left_001 | Clayton Kershaw | 4 | 0.2859691671447331 |
| left_001 | Tarik Skubal | 3 | 0.330621121664863 |

ranking=null、product_ranking_available=false、formal_acceptance=false。完整性未解與參考版本未發布仍阻擋正式交付；下一步完成原計畫中的固定參考版本與manifest。

### 歷史檢查點：v4（加入Y01之前）

2026-11-05前一資料更新：HSU完整觀看手機ZIP的Kershaw K01–K05、Skubal S01–S05十支overlay後回覆「都正確」，2689原格／45713原生關節槽沿用既有嚴格native loader接入，已接受native共29球／6775格。新設定為config/native_similarity/development_references_v4_left_cohort_20261105.json；development bank v4與兩份保存query的固定規則續算已完成，輸出位於analysis_results/g3_kershaw_skubal_admission_20261105_01/。v4為29來源／21有特徵／8排除，各投手有特徵數為山本3、大谷4、Glasnow3、Snell4、Kershaw4、Skubal3。K01–K04、S02／S04／S05有特徵；K05、S01／S03皆以no_single_automatic_activity_window及multiple_activity_windows排除，舊19球動作／特徵及排除狀態／原因保持。六位皆達至少三球特徵只表示開發數值覆蓋條件，不構成正式發布或MVP通過。整片定性接受不建立逐點GT；未修改窗口／特徵／距離方法、補人工事件或重跑模型，產品排名仍關閉。素材仍candidate、正式提升0，山本003仍排除且缺第五球；G1完整性與未發布bank阻斷、Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED保持。[接受與比較證據](dataset_selections/g3_kershaw_skubal_admission_20261105.json)。

兩份保存query唯讀續算皆exit0、job_status=initial_distances_prepared、numerical_coverage_status=compared。right_001完成10次對齊，left_001完成11次對齊；六組共同mask保持，左右各三位現可取得開發工程距離。以下按固定名單列數值，沒有產品排名：

| 保存query | 同側參考投手 | 有效對齊球數 | 中位工程距離 |
|---|---|---:|---:|
| right_001 | 山本由伸 | 3 | 0.27470035119479386 |
| right_001 | 大谷翔平 | 4 | 0.5016436902508011 |
| right_001 | Tyler Glasnow | 3 | 0.4731811117367792 |
| left_001 | Blake Snell | 4 | 0.29409971523662265 |
| left_001 | Clayton Kershaw | 4 | 0.2859691671447331 |
| left_001 | Tarik Skubal | 3 | 0.330621121664863 |

原三位右投及Snell距離／各組有效分母均保持，原19球動作／特徵保持，145個來源綁定refs通過SHA比對。產品ranking=null、product_ranking_available=false、formal_acceptance=false；motion_completeness_unresolved與reference_bank_not_released仍阻擋正式發佈。下步從既有候選補山本不同的第5球，003不恢復，不新增搜片或調整規則。以下保留v3及較早檢查點。

2026-11-05資料更新：Glasnow五球已獲HSU整片接受，新增config/native_similarity/development_references_v3_glasnow_20261105.json；bank位於analysis_results/g3_glasnow_admission_20261105_01/development_bank/。共19來源／14有特徵／5排除；Glasnow G03／G05／G08可比較，G06／G07多窗口排除。保存右投query首次對齊三位右投共10球，中位工程距離為山本0.27470035119479386（3球）、大谷0.5016436902508011（4球）、Glasnow0.4731811117367792（3球）；山本／大谷原數值及各組分母保持。底層numerical_coverage_status=compared，對外仍development_diagnostic、ranking=null，完整性未解與bank未發布的阻斷保持。這不是已驗收的相似度或產品排名；未改方法、補人工事件或重跑模型。[接受與比較證據](dataset_selections/g3_glasnow_admission_20261105.json)。

2026-11-04資料更新：Snell五球已獲HSU整片接受，新config為config/native_similarity/development_references_v2_snell_20261104.json；bank位於analysis_results/g3_snell_admission_20261104_01/development_bank/。14來源中11有特徵／3排除，Snell4有特徵、N03因多窗口排除。保存左投query與四球對齊，中位工程距離0.29409971523662265；尚缺兩位左投參考，產品排名為null，不當相似度百分比。原方法、舊九球特徵及右投距離不變，沒有新推論、調參或人工事件。canonical source_video_id仍null，已知供片sourceID／原時間另由來源綁定sidecar保存，不冒充session。[本輪接受與比較證據](dataset_selections/g3_snell_admission_20261104.json)。

使用者已核准比較與六人庫先行，完整性保留為正式發佈阻斷項。G2技術基線完成不代表相似度準確性或MVP驗收通過。

comparison.json新增evidence_contract_version=native-comparison-evidence-v1，原數值政策與欄位保持：

- query_feature_evidence及逐球feature_evidence帶原窗口、秒數、來源格數、比較樣本數、唯一來源格數，六組原格座標／正規化覆蓋與分母。不從重複選樣回推原格覆蓋；沒有量測的欄位保持null。
- common_group_evidence與每位per_group_evidence始終列六組；未納入共同mask、異側、未足三球或沒有對齊樣本都有明確原因，不把缺值當0距離。
- 未產生窗口的來源不再從比較輸入消失。reference_count為全部來源，另列feature_reference_count、feature_ready_reference_count與valid_reference_count；排除原因、原影片格數／FPS仍保留。
- 修正DTW局部cell的既有規則漏實作：每格也必須有肩／髖／膝與肘或腕，不能只靠其他四／五組湊數。門檻、成本、帶寬與同成本處理不變；缺必要點時路徑改道或無法對齊。

兩支新交付query唯讀續算，新輸出保存在analysis_results/g2_native_comparison_20261030_01/：來源由舊輸出的7支補列為實際9支，7支可對齊／2支無窗口。山本為總4／有效3、大谷總5／有效4；右投中位距離0.27470035119479386、0.5016436902508011及各組距離／有效分母與舊輸出完全相同。左投仍因沒有左投參考而insufficient_evidence，不做跨側比較。
另核對先前四份比較中的14條路徑、2512個cell，全部滿足已寫定的必要組條件，因此這次局部修正未影響其已保存路徑。舊輸出保持，不覆寫。
產品排名仍關閉；release_blockers明列motion_completeness_unresolved與reference_bank_not_released。新邊界候選窗口不混入本版比較。

新增8項回歸測試；完整1537項suite含八項junction補跑後1535 passed／0 failed／2 skipped，含原MediaPipe正式五球E2E。兩項skip為檔案symlink能力限制。完整報告OK／successful=true但外層仍退出1，原因未解；補跑退出0。[程式、資料與測試證據](dataset_selections/g2_g3_checkpoint_20261030.json)。原生新模型呼叫0。
