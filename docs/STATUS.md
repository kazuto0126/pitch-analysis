# 進度摘要

**11/18，已備妥單程序四執行緒人物偵測篩查。** 同權重與同一組保存的 12 格均通過預查，新增偵測 0 次。待確認是否執行，沿用每格省 0.272 秒及輸出逐位元組一致的條件。預查可用 RAM 為 845.71 MiB。[一次試驗範圍與停止條件](g1_four_thread_detector_screen_20261118.md)

**11/18，已省去查詢準備中的重複雜湊。** Q06 保存資料的分段核對由 62 次讀取減為 41 次，少讀約 399 MiB。五次配對量測中位數由 1.558 秒降為 0.856 秒，來源與準備輸出一致。新增推論 0 次。正式 G1 仍有動作完整性及端到端時間缺口。[分段量測](g1_query_latency_20261108.md#1118-合併查詢準備的重複雜湊)

**11/18，已凍結包含同步對照的 12/15 工程原型展示。** 版本 `f763e61` 的 42 筆展示引用及六人庫的 442 筆引用通過 SHA-256 核對。從空白工作資料夾復原 Q02／Q04 的 202／180 組配對與六個影片端點。Q10 保留前景人物歧義的拒絕，原片驗得 285 格。新增推論 0 次。[展示與復原方式](local_app.md#1215-工程原型展示)

**11/18，本機比較結果新增「同步動作對照」。** 依保存的工程距離選出同側參考投手與一支代表球，沿既有動作配對影格慢放或逐組回看。Chrome 已核對 Q02 與 Tarik Skubal、Q04 與 Tyler Glasnow 的實際畫面。25 項 Python 與 24 項 JavaScript 相關測試通過。新增推論 0 次。[操作方式](local_app.md#同步動作對照)

**11/18，固定參考庫重用已接上 Windows 啟動器。** 使用 `scripts\start_local_app.cmd /reuse-qualified` 可直接帶入已驗證資格及可信 SHA，省去手動輸入長指令。從腳本子目錄實際啟動，首頁 HTTP 200、六位名單及七筆保存工作可讀。37 項相關測試均已通過，新增推論 0 次。[使用方法與資格失效處理](local_app.md#重啟服務後重用固定參考庫)

**11/18，G1 全片短窗試驗已結案。** 候選格能涵蓋所有人工端點，模型在九支完整片上正確定位兩端為 0/9，截短片誤收 1/18。這個方法不採用。共 41.625 秒，資源監控的保守峰值上界為 254.87 MiB，兩支留出片推論 0 次。12/15 維持六投手工程距離原型。[結果、誤收格號與停止依據](TEST_PLAN.md#g1-全片動作辨識短窗)

**11/18，已修正 G1 拒絕比較時的側別顯示。** Q01 與 Logan Starnes 分別恢復顯示已判定的左投、右投，並說明全身活動分段造成比較停止。Q11 仍為側別未知，E08 保留側別與持續活動皆不足。已用六案原型與 Starnes 的兩組保存輸出核對，新增推論 0 次。52 項相關 Python 測試及 20 項 JavaScript 測試通過。G1 完整性仍待解決。[結果判讀與格號](local_app.md#判讀中途停止的結果)

**11/18，固定六人庫重用已核對九支成功比較的原型影片。** 從保存骨架重算距離實測 6.966–12.534 秒，各片的三位同側投手、六組分項和 467 筆來源引用與原結果一致。與原查詢分段相加，五支在 300 秒內，四支超時，最慢 Q06 估為 397.834 秒。G1 動作完整性與整趟冷跑效能仍是正式發佈的阻礙。[逐案計時](g1_query_latency_20261108.md#九支已完成比較的影片重用固定參考庫)

**11/18，已定位 DirectML 骨架差異。** 投手框小數差異改變 276 格的 RTMPose 取樣，19 個關節的原始峰值位置因此改變。整數框在這支配對片產生 352 格相同輸入，但會改變全部既有 CPU 張量。新增推論 0 次。[取樣重建與結果](g1_query_latency_20261108.md#1118-directml-姿態取樣差異)

**11/17，雙程序 CPU 偵測篩查已封存。** 24 次回應與保存 CPU 結果一致，每格省 0.166667 秒，低於原定 0.272 秒。16 項相關測試通過，未進整片驗證。[單次量測](g1_query_latency_20261108.md#1117-雙程序-cpu-單次篩查)

**11/17，已核對出手附近的投球側證據。** 9 支有人工出手的右投片，用全片為 6 對、3 不明、0 錯。縮到人工出手前後為 6 對、2 不明、1 錯，出手縮窗做法不採用。無新增推論。[原格與比較](TEST_PLAN.md#已知出手附近的投球側核對)

**11/17，已定位 G1 投球側不明的原因。** 11 支完整開發片中 8 支判對、3 支不明。三案均來自同一批大谷影片，雙側座標覆蓋 100%，雙側速度差未達門檻。用人工區間排除投前、投後畫面後，三案仍未解。[保存骨架核對](TEST_PLAN.md#投球側不明的資料核對)

**11/17，12/15 工程原型完成現行版本回歸。** 全跑與環境受限的定向補驗合併為 Python 1,718 通過、0 失敗、2 檔案符號連結跳過，JavaScript 40 通過。`pip check` 成功。固定展示的 36 筆檔案和六人庫的 442 筆引用 SHA 一致。[完整跑、補驗與限制](TEST_PLAN.md#1215-工程原型檢查點測試)

**11/17，G1 鞋部影像試驗已結案。** 完整片兩端定位 0/9，截短保留端定位 0/18，截短錯收 0/18。單次評分 68.688 秒，峰值工作集 126.95 MiB，51 項 G1 相關測試通過，新增模型呼叫 0 次。方法不採用，兩個留出來源未評分。[方法與結果](g1_shoe_motion_plan_20261117.md#1117-單次評分結果)

**11/17，已固定兩支 G1 開發片的截短對照。** 兩支原片各有完整、缺啟動、缺收尾視圖，共 6 個視圖及 1,026 筆原格對應。四個截短視圖各保留另一端人工事件與第一段主要手臂活動。新增推論 0 次。[固定範圍與驗證](TEST_PLAN.md#兩支開發片的截短對照)

**11/17，G1 已保存四個人工事件。** 左投 Blake Edling 啟動／收尾為 29／103 格，右投 Matt Cook 為 106／206 格。兩片的第二段自動手臂活動都發生在人工收尾之後，舊邊界仍未解。雙端標註開發片增至 11 支，新增推論 0 次。[人工與保存結果對照](TEST_PLAN.md#g1-兩支開發片的啟動與收尾覆核)

**11/17，G1 投手裁圖的啟動／收尾試驗已結案。** 9 支完整片正確 0/9，18 個截短視圖錯收 0/18，留存的另一端正確 0/18。27 個視圖都無候選達到固定分數。單次耗時 23.734 秒，峰值工作集 131.87 MiB，17 項相關測試通過。結果為 `no_adoption`。[判定與逐案結果](g1_boundary_appearance_plan_20261115.md#1117-單次結果)

**11/15，G1 直接驗證啟動及收尾的試驗範圍已備妥。** 九支原片 2,263 格均有保存投手框，27 格抽解碼雜湊全數吻合。下一輪用原片裁圖輪廓，按投手與來源留出，對九支完整片及 18 個截短視圖評分。尚未執行真實素材的特徵抽取。[固定素材與停止條件](g1_boundary_appearance_plan_20261115.md)

**11/15，保存查詢的邊界拒絕訊息已修正。** Q10 現在回報人物歧義及缺少骨架／動作證據；22 項邊界與流程測試通過。另以保存資料核對腳跟和腳尖，山本兩個收尾對照方向不一致，七支其他 G1 開發片無此點位。重複計算每案可省的估算上限為 1.6–2.3 秒，新增推論 0 次。[原格與耗時核對](TEST_PLAN.md#g1-腳部原生點與可省耗時核對)

**11/15，12/15 工程原型的展示資料已固定並完成恢復測試。** 本機核對 36 個展示檔與 442 個參考庫引用。從空白紀錄恢復 Q02／Q04 並通過四個影片範圍請求，另確認 Q10 原片 285 格及拒絕原因。新增推論 0 次，正式 G5 尚未啟動。[展示核對與恢復](local_app.md#展示前核對檔案)

**11/15，定位自動出球試驗超限原因。** 五支原片都重現初次超限。Starnes 有 45 個人框內亮點，R04 由 20 個亮點分出 146 個連結假設；單格亮點也同時出現在出球和回球。新增模型呼叫與完整視圖重跑均為 0。[局部實驗結果](g1_ball_flight_trial_plan_20261115.md#首次超限定位)

**11/15，G1 自動出球單次試驗結案。** 13 個視圖均在開頭因候選超量回傳 `unknown`，原片 0/5、裁切 0/8。逐案計時合計 22.109 秒，精確記憶體峰值未成功保存。14 項相關測試通過，新增模型呼叫 0 次，灰階點跡方法不採用。[試驗結果](g1_ball_flight_trial_plan_20261115.md#1115-單次結果)

**11/15，G1 出手畫面檢查完成。** 四支開發原片都能在局部原格看見球離手，八個截短視圖都保留對應格。Starnes 的三段手臂活動中，只有首段出現從投手朝捕手的球路，第三段可見回球朝投手移動。後續可獨立測試自動出手取證，準備和收尾仍待解，新增推論 0 次。[素材與結果](g1_release_image_evidence_plan_20261115.md#單次結果)

**11/15，修正整片試驗的拒絕報表。** 保存的 CPU／DirectML 輸出均能直接顯示 `multiple_activity_windows`，沒有距離也能保留選人與骨架核對。16 項相關測試通過，新增推論 0 次。兩邊另找到相同的三段後半部手臂活動，G1 完整性仍需新的判斷證據。[試驗紀錄與下一步](PROJECT_PLAN.md#directml-整片試驗紀錄)

**11/15，DirectML 整片重跑完成單球配對，未達採用標準。** CPU／DirectML 各完成 352 格人物偵測與姿態擷取，耗時 341.313／127.531 秒。兩邊選人一致，皆因多段活動未產出比較距離，且有 19 個骨架點超過 1 像素差異門檻。依方案停止於單球，多人對照未執行。12/15 工程原型維持 CPU。[整片試驗紀錄](PROJECT_PLAN.md#directml-整片試驗紀錄)

**11/15，DirectML 人物偵測開發篩查通過。** CPU／DirectML 各跑 48 格，192 個合格框與兩支初始化結果通過一致性條件。每格請求平均 0.841／0.156 秒，Q06 規劃估算可省 246.162 秒。正式流程目前使用 CPU。[配對結果](g1_detector_directml_plan_20261113.md#1115-配對結果) · [整片方案](g1_detector_directml_full_clip_plan_20261115.md)

**11/13，本機原片與骨架可同步回看。** 共用播放、暫停、拖曳和逐格控制，格號從 0 起算。Chrome 核對 Q02、Q04 的兩段影片同格定位，以及 Q10 的原片播放。既有保存工作 SHA 一致，新增推論 0 次。[同步回看](local_app.md#同步回看原片與骨架)

**11/13，12/15 原型介面已調整首頁與比較結果。** 首頁可直接開啟保存工作，結果先顯示同側可比較人數或停止原因。Q02／Q04 各顯示三位同側投手，Q10 的保存拒絕紀錄在瀏覽器顯示前景人物不唯一。新增推論 0 次。[本機操作](local_app.md#1215-工程原型展示)

**11/13，12/15 本機展示已補上 Windows 雙擊啟動。** 從專案子目錄用新入口成功啟動，保存工作 API 回傳 HTTP 200，Q02／Q04 均可讀。Q10 有直接覆核連結。既有七筆工作 SHA 一致，新增推論 0 次。[展示與操作](local_app.md#1215-工程原型展示)

**11/13 最新，G1 啟動與收尾的單次試驗已封存。** 9 支完整片雙端定位 0/9，18 支截短片錯收 0/18，27 個視圖均因多個候選區段回傳 `unknown`。17 項合成測試全過，新增推論 0 次。G1 完整性仍未解，12/15 維持本機工程原型。[單次結果](TEST_PLAN.md#g1-啟動與收尾變化的單次結果)

**11/13 最新，本機服務已可選擇跨程序重用固定六人庫。** 以可信資格 SHA 啟用，Cook 保存查詢在新程序的距離階段由 133.348 秒降至 10.946 秒，低於 30 秒接入目標。數值、排除狀態及 467 筆引用一致，新增推論 0 次。G1 完整性與 300 秒端到端驗收仍待完成。[接入驗收](g1_reference_reuse_plan_20261107.md#1113-接入結果) · [啟動方式](local_app.md#重啟服務後重用固定參考庫)

**11/13，固定六人庫重用已完成跨程序離線量測。** 同一筆 Cook 保存查詢的距離階段由 133.348 秒降至 10.137 秒，輸出數值與 467 筆來源引用一致。新增推論 0 次，尚未接入本機服務。[量測與接入條件](g1_reference_reuse_plan_20261107.md#1113-固定版本的跨程序重用可行性)

**11/13，已核對隔格試驗的關節取樣範圍。** 501 個省略格的 8,517 個保存點中心均在推估取樣範圍內，包括 8 個原框未完整涵蓋的影格。不同取樣的姿態輸出尚未驗證，原試驗依條件封存。[保存骨架核對](TEST_PLAN.md#保存骨架的取樣範圍核對)

**11/13，人物偵測隔格篩查未達標，已封存。** 六支開發片初始框 6/6 一致、保留格 590/590 同框，無關聯中斷。省略格 501/501 指向同一候選，取樣範圍 493/501 涵蓋基線框。新增推論 0 次。[逐案結果](TEST_PLAN.md#g1-隔格人物偵測離線篩查)

**11/13，兩支新片均取得同側三位的工程距離。** 保存骨架到距離首次載入用 133.348 秒，同程序第二筆用 9.861 秒。Cook 人物準備 270.933 秒，到動作證據已超過 300 秒。兩案均無產品排名，G1 完整性仍未解。[分段耗時](g1_query_latency_20261108.md#1113-兩支新候選的分段耗時)

**11/13，G1 兩支新片的邊界失敗原因已核對。** 兩個第二活動段均在投後轉身，伴隨腕點在遮擋交界跳動。Cook 另缺符合舊規則的片首與片尾支撐區段。12/15 交付維持工程原型，正式 MVP 續做需先定新的完整性及耗時方案。[逐格核對](TEST_PLAN.md#第二段手臂活動的畫面核對)

**11/12，G1 兩支新片自動基線完成，邊界支持 0/2。** 兩案自動側別一致、455 格骨架及 overlay 完成。兩案各有兩段高幅度手臂活動，附加邊界回傳 `unresolved`。G1 完整性仍阻擋正式發佈。[實跑結果](TEST_PLAN.md#g1-新片一次自動基線)

**11/12，G1 一左一右新候選到件。** Blake Edling 204 格、Matt Cook 251 格，MP4 技術檢查、來源格對應抽驗及兩端畫面抽查完成。保存為開發候選。[到件檢查](TEST_PLAN.md#g1-受控畫面候選到件)

**11/12，已備妥 G1 受控錄影需求。** 九支開發片中，人工啟動前和收尾後各至少有一秒的右投 3/7、左投 0/2。12/15 工程原型可用現有展示結果。[影片需求與交付位置](video_requests/20261112_g1_controlled_capture.md)

**11/12，G1 局部序列比對未達標，已封存。** 右投原片定位啟動 2/7、收尾 1/7，左投為 1/2、0/2。54 次掃描均有可比中心，耗時 1.429 秒，峰值工作集 58.5 MiB。G1 完整性仍阻擋正式發佈。[試驗結果](TEST_PLAN.md#g1-局部序列比對結果)

**11/12，G1 左投邊界覆核已完成 2/2。** R04 人工確認第 44 格啟動、第 145 格收尾，R10 為第 11 格啟動、第 89 格收尾。四支裁切對照均與人工時間一致。新增推論 0 次。[覆核結果](TEST_PLAN.md#g1-邊界證據準備)

**11/12，12/15 工程原型檢查點完成。** Windows 啟動器的快速與完整模式皆退出 0。Python 1,637 通過（含山本正式五球 E2E）、0 失敗、2 跳過。JavaScript 35 通過。G1 完整性仍阻擋正式發佈，G5 尚未啟動。[測試紀錄](TEST_PLAN.md#1215-工程原型檢查點測試)

**11/12，12/15 展示可直接辨認 Q02 左投與 Q04 右投。** 本機清單從已保存的案例目錄和投球側顯示標籤。核對兩筆實際案例、7 筆保存工作雜湊，14 項本機 HTTP 測試及 12 項 JavaScript 介面測試通過。新分析 0 次。[展示步驟](local_app.md#1215-工程原型展示)

**11/12，G1 投球階段順序試驗未達標，已封存。** 右投完整、缺準備、缺收尾各判對 0/7，14 支截短錯收 3 支。左投判對 0/4。27 個視圖用保存骨架在本機 CPU 跑完，耗時 1.114 秒，峰值工作集 55.6 MiB。G1 完整性仍阻擋正式發佈。[試驗結果](TEST_PLAN.md#投球階段順序試驗結果)

**11/12：G1 後腳下降順序試驗未達標，已封存。** 19 支視圖耗時 1.064 秒，程序峰值工作集 21.4 MiB。有收尾判對 10/13，6 支缺收尾全為證據不足。模型呼叫 0 次。[試驗結果](TEST_PLAN.md#後腳下降順序試驗結果)

**11/11：G1 已核對收尾姿勢與 7 組截短對照。** 手腕高度方向符合 4/7。後腳踝下降符合 5/5 個可計算對照，均為大谷；兩組山本有腳踝座標出框。4 支左投末段共 30 格可量兩腳踝。[收尾結果](TEST_PLAN.md#收尾姿勢與截短對照)

**11/11：G1 已核對人工事件附近的保存骨架。** 山本與大谷九球共 62 個已標註原格有模型量測。落地後前腳踝減速 8/9，收尾後軀幹角度變化減速僅 4/9。[逐事件結果](TEST_PLAN.md#人工事件附近的骨架訊號)

**11/11：G1 本機光流試驗未達標，已封存。** 19 個視圖於 16.818 秒完成，程序峰值工作集 101.7 MiB。完整片僅接受 2/7，截短片錯收 0/12，新增模型推論 0 次。[逐組結果](TEST_PLAN.md#投手區域影像移動結果)

**11/11：G1 四支左投片長對照已備妥。** L01／L02 完整，HSU 確認 L03 缺收尾、L04 缺準備。已核對 843 格保存投手框及 64 個取樣位置，新增模型推論 0 次。[左投對照](TEST_PLAN.md#左投片長對照)

**11/11：G1 結構化輸出試驗已封存。** 精簡免安裝包成功載入模型並核對 561 種合法輸出。唯一一次合成推論超過 30 秒，依既定條件停止，真人開發視圖 0/15。[單次結果](g1_structured_output_plan_20261110.md#2026-11-11-單次結果)

**11/10：12/15 工程原型展示流程已固定。** 本機介面可讀取 Q02 左投與 Q04 右投的保存結果，四個影片端點回傳 HTTP 206；Q10 可由原覆核頁觀看拒絕原因。新推論 0 次。[展示步驟](local_app.md#1215-工程原型展示)

**11/10：G1 影像試驗在合成相容性關停止。** 同學的電腦成功載入模型，唯一合成樣本耗時 25.433 秒，回應格式未通過解析。依既定規則封存，開發影片推論 0/15；正式發佈仍受 G1 完整性阻擋。[合成相容性結果](g1_visual_completeness_plan_20261107.md#2026-11-10-合成相容性結果)

**11/8：同支開發片冷跑低於 300 秒。** 移除來源載入時 7,224 次快照重複檢查後，提交到工程距離實測 296.412 秒，含啟動 297.307 秒。與既有骨架及距離證據一致。正式獨立效能驗收仍待處理。[最新冷跑](g1_reference_reuse_plan_20261107.md#直接接收通過驗證的骨架快照)

**11/8：前一版的本機開發片冷跑。** 同一支 168 格左投開發片從 MP4 提交到工程距離用 326.317 秒，比 300 秒多 26.317 秒。骨架、特徵與工程距離通過既有結果核對。[前一次冷跑](g1_query_latency_20261108.md#本機工作管理器完整冷跑)

**11/8：首次固定參考庫衍生改善。** 省下骨架匯出時 21,672 次重複驗證。保存查詢的首次距離階段由前次紀錄 339.501 秒降至本次 142.325 秒。原有來源驗證完整執行，距離及特徵與 G3 結果一致。[首次衍生實測](g1_reference_reuse_plan_20261107.md#首次衍生的逐格匯出改善)

**11/8：偵測器執行緒試驗已判定。** 補測單執行緒的同一批 12 格後，雙執行緒的請求平均每格省 0.187 秒，原始回應 12/12 相同。低於 0.272 秒篩選線，本輪不採用雙執行緒。[補測與判定](g1_query_latency_20261108.md#單執行緒補測與判定)

**11/8：已定位距離前的耗時。** 一支 168 格開發片從 MP4 到動作證據用 183.379 秒，其中偵測回應等待 144.772 秒。候選框、追蹤、骨架及動作與保存基準相同。G1 完整性和新 MP4 的端到端效能仍待解。[查詢耗時拆解](g1_query_latency_20261108.md)

**11/8：本機介面完成固定參考庫重用。** 兩筆保存查詢的首次距離階段為 339.501 秒，同程序第二筆為 11.457 秒，低於 30 秒預算。兩筆的數值、特徵和來源引用與 G3 一致，計算前後仍驗證來源，量測未跑新推論。排名關閉，未開始 G5。[參考庫重用實測](g1_reference_reuse_plan_20261107.md#2026-11-08-實測)

**11/7：單次工程原型驗證結案，原定門檻未達。** HSU 確認有骨架的 11/11 支未見整組換人或明顯中斷。Q07–Q09、Q11–Q12 保留投球側手部偏移，Q10 未產生骨架。Q02、Q04 介面回看完成。原片完整工程距離 9/12，錯誤案預期原因 7/8，最慢完整案例 614.454 秒，左右投盲評均未達門檻。G1 完整性仍未解，產品排名關閉，正式 MVP 未評估。[原型驗證](prototype_independent_evaluation.md#原型結果)

**11/7最新：G1有限方案完成，不採用並停止。** HSU的12項整片答案已保存：4完整／4缺準備／4缺收尾。唯一一輪568配對與10分組校準都無法分離完整／不完整：參考正例0/28、自拍完整0/4、事件窗口0/7；56項全unknown，0錯收不代表辨識成功。依原規則封存，不調參、不新增模型／補標或接入正式流程；G1仍未解，未進G5。完整1617 passed／0 failed／2 skipped、exit0，含五球E2E。六人庫30／22／8及本機工程距離保持。已到11/7風險點，先決定12/15交付範圍，不能靠繼續調這一組規則宣稱通過。[結果與期限選項](g1_completeness_trial_20261107.md)／[版本化證據](dataset_selections/g1_completeness_execution_20261107.json)。

更新於 2026-11-13（台灣）。[唯一主計畫與下一步](PROJECT_PLAN.md) · [既有描述性成果](MOTION_ANALYSIS_V1.md) · [完整歷史紀錄](current_status.md)

**11/6最新：G4最小本機介面可操作。** 使用者已核准G4接線先行；可選MP4、自動建立單一背景工作、查看狀態、六人同側工程距離／分項，以及原片與overlay。保存左右結果與無效影片拒絕已實際檢查；沒有新增真人推論或GT。完整Python1571 passed／0 failed／2 skipped，程序退出0（舊退出異常本輪未重現，原因仍未定位）；Node33項及34斷言通過，另補跑受CSP修正影響的HTTP13項通過。G4整體仍IN PROGRESS，G1完整性、產品排名關閉與MVP未驗收保持。[開啟與使用](local_app.md)／[本輪紀錄](dataset_selections/g4_local_app_20261106.json)。

**11/6最新：G3本機固定參考版本已建立。** `native-six-pitchers-v1-20261106` 保留六位各5球、共30球／7224格；22球有特徵、8球排除，方法與數值政策保持。442個SHA綁定輸入、骨架、影片、覆核與特徵；26球原球號／批次／來源區段可追溯，舊山本四球與30球session未知值照存。新入口拒絕覆寫版本；左右保存query各11球讀取成功，距離／分母保持，僅解除參考庫未發布阻斷；動作完整性、排名關閉與MVP未驗收保持。完整Python案例1558 passed／0 failed／2 skipped，五片MediaPipe E2E實際執行；完整程序退出3221225480（32位有號-1073741816）原因未解。Node22項與34項斷言通過。本輪沒有新RTMPose推論或人工標註。[發布與測試紀錄](dataset_selections/g3_reference_release_20261106.json)。

**11/5前一檢查點：六位各五球，三十球人工接受與原生接入完成。** HSU接受本機Y01整片overlay，新增449原格／7633關節槽原值一致，合計30球／7224格。開發bank v5有30來源／22有特徵／8排除，山本增為4球可比較，原29球保持；新模型呼叫0，003不恢復。正式manifest／固定版本發布資格仍未評估，G3不冒稱正式發布或MVP通過。完整測試1535 passed／0 failed／2 skipped；五片MediaPipe E2E實際執行，但完整程序退出-1073741816原因未解（junction補跑退出0）；Node22項＋34項斷言通過。下一步完成G3正式參考版本封存。[本輪紀錄](dataset_selections/g3_thirty_reference_admission_20261105.json)。

**11/5前一檢查點：山本Y01完整骨架已產生，等待整片覆核。** HSU回覆「1號框正確，繼續處理 p01」後，固定流程各格執行一次，共449格／448次新人物偵測／449次pose，首格重用，447.184秒。追蹤seeded1／linked448，中斷／missing／插值0；完整H.264 overlay、12格對照及本機觀看頁完成，449格來源像素與時間核對，4個頁面資源引用有效，後處理推論0。這是技術紀錄，HSU尚未接受整片骨架；HSU後續選擇「不上傳，改用電腦本機觀看」，這兩份新附件改採本機覆核。accepted仍29球／6775格、v4bank29來源／21有特徵／8排除，003排除、Phase2／MVP與發佈阻斷保持。既有來源、core、模型／政策及GT不變，未重跑suite。[骨架結果與待覆核範圍](dataset_selections/g3_yamamoto_fifth_skeleton_20261105.json)。

**11/5前一檢查點：山本Y01來源接受，14個首格候選待選。** HSU在p01原片與明確條件清單後回覆「正確」，七項來源覆核各記一筆pass，獨立不重複確認另存；p01→Y01／yamamoto_y01。依覆核建立合法pitch-input-v1工作副本，前一pending紀錄另行封存，原MP4／JSON／provenance／timeline保持。既有prepare成功：449格、首格人物偵測1次完成、pose0、seed未選，狀態awaiting_operator_seed。下步只待HSU確認候選圖1號投手初始化，再依固定流程處理單球並重用首格；尚未跑整片骨架。accepted仍29球／6775格、v4bank29來源／21有特徵／8排除，003排除、Phase2／MVP及發佈阻斷保持。未改核心、raw或GT，未重跑suite。[來源接受與首格證據](dataset_selections/g3_yamamoto_fifth_source_acceptance_20261105.json)。

**11/5前一交付檢查點：山本p01原片與兩圖已公開，當時等待來源覆核。** 使用者明確回覆「核准這三份附件公開上傳」，三份附件已成功發布至[GitHub來源覆核頁](https://github.com/kazuto0126/pitch-analysis/releases/tag/g3-yamamoto-fifth-source-review-20261105-01)。p01維持449格／60000/1001 FPS、1280×720、H.264／yuv420p；既有timeline最大PTS差0.000666667 ms，第0格為0，未以container_start平移。發布授權已解決，HSU對身分、不重複與七項來源條件仍pending；未造pitch-input-v1、未跑人物偵測／pose、未選seed，尚不能先套骨架。accepted仍29球／6775格、v4bank29來源／21有特徵／8排除、山本003排除，Phase2／MVP與完整性／未發布bank阻斷保持。本輪僅交付、技術紀錄及文件更新，原程式與資料不變，未重跑相同suite。[交付與待覆核範圍](dataset_selections/g3_yamamoto_fifth_delivery_20261105.json)。

**11/5前一準備檢查點：山本p01原片覆核。** 從現有八支候選依來源順序先取p01，449格／60000/1001 FPS，原片位元相同副本約2.2 MiB，加兩張對照圖供手機觀看。舊四球缺原始場次對照，仍待人工確認p01不是重複球及素材完整；未跑模型或填入接受。新原片公開上傳遭自動審核擋下，需明確核准這三份附件的GitHub發布；尚未上傳。40份既有來源SHA保持，accepted仍29球／6775格。[準備與待確認範圍](dataset_selections/g3_yamamoto_fifth_preparation_20261105.json)。此處保留當時拒絕紀錄，後續核准及上傳成功見上段。

**11/5最新接受：Kershaw／Skubal十球已完整觀看並獲HSU接受。** HSU觀看GitHub手機ZIP的K01–K05、S01–S05十支overlay後回覆「都正確」，已記整片定性接受，沒有新增逐點GT。2689原格／45713原生關節槽沿用嚴格native loader接入，已接受native共29球／6775格（山本4、其餘五人各5）；山本003仍排除且缺第五球。新development bank v4有29來源／21有特徵／8排除；Kershaw4、Skubal3有特徵，K05及S01／S03因多活動窗口排除，舊19球保持。兩份保存query續算皆exit0、numerical_coverage_status=compared，六組共同mask保持；右投10球／左投11球對齊，左右各三位已具開發工程距離。原三位右投及Snell距離／各組分母不變；Kershaw中位距離0.2859691671447331（4球）、Skubal0.330621121664863（3球）。145個來源綁定refs通過SHA比對，產品ranking=null、product_ranking_available=false、formal_acceptance=false，正式發布保持關閉。素材仍candidate、正式提升0，G1完整性及未發布bank阻斷、Phase2自動可靠性NOT_PASSED、MVP NOT_EVALUATED保持。新模型呼叫與追蹤重放0，產品碼／模型／追蹤／門檻／raw／GT／人工事件不變，未重跑相同完整suite。下步從既有候選補山本不同的第5球，003不恢復，不新增搜片或調規則。[接受與接入證據](dataset_selections/g3_kershaw_skubal_admission_20261105.json)。以下同日骨架產生紀錄保留為接受前歷史。

**11/5前一檢查點：Kershaw／Skubal十球完整骨架已產生，等待整片覆核。** HSU「都正確」只保存為兩組初始投手框確認；Kershaw1702格、Skubal987格各跑一次，共2679次新偵測／2689次pose，十份首格偵測重用，追蹤紀錄無中斷／missing，插值0。完整H.264 overlay及120組原片／骨架抽樣對照已檢查，抽樣未見明顯整體換人；不當逐點GT或整片接受。原19球及開發bank來源SHA保持，已接受native仍19球／4086格，等待這十球完整觀看及山本補一球。產品碼／模型／門檻／raw／GT不變，未重跑相同suite；完整性仍阻擋發布。[十球結果與觀看入口紀錄](dataset_selections/g3_kershaw_skubal_skeleton_20261105.json)。

**11/5前一檢查點：Glasnow五球人工接受，已接入新版開發庫。** HSU「都正確」保存為G03／G05／G06／G07／G08整片定性接受，1021原格／17357關節槽逐值保持，沒有新增逐點GT或推論。已接受native共19球／4086格；bank v3有19來源／14有特徵／5排除，Glasnow G06／G07因多活動窗口排除，G03／G05／G08可比較。右投保存query首次與三位投手共10球對齊，舊山本／大谷數字不變；產品排名與正式發布仍關閉。山本仍缺第五顆，完整性仍阻擋發布。產品碼／模型／門檻／raw／GT保持，未重跑相同suite。[最新進度](native_reference_database.md)／[接受與比較證據](dataset_selections/g3_glasnow_admission_20261105.json)。

**11/4最新：Snell五球人工接受，已接入分析與開發庫。** HSU「都正確」只記N01–N05整片定性接受，904原格／15368關節槽原值保持，逐點可靠性仍unknown。新bank14來源／11有特徵／3排除；Snell4球可比較，N03因多個活動窗口排除，規則不變。保存左投query首次與四球對齊，中位工程距離0.29409971523662265，僅1／3左投參考、排名關閉；右投原距離／各組分母不變。這輪推論0，已接受native共14球／3065格，正式六人庫未發布。其餘13球待選框、Glasnow舊問題與G03／G05待覆核保持，產品碼／模型／門檻／raw／GT不變，未重跑相同suite。[目前G3進度](native_reference_database.md)／[接受與比較證據](dataset_selections/g3_snell_admission_20261104.json)。

**後續補片規則：先建立需求檔，由使用者交給其他程式取得；本專案不自行搜尋或下載額外影片。** 已取得素材保留，現有開發順序不變，詳見[主計畫第9節](PROJECT_PLAN.md#9-外部資料與人力依賴)。

**10/30取材要求修正：** 依使用者回饋，720p／30或60 FPS、完全正後方、固定0.5秒留白改回偏好；24 FPS、字幕／浮水印、輕微後方側偏及無攝影原檔可先開發，記錄限制。已交兩片足夠這輪，不再為這些條件重找。動作中切鏡、主要身體不可判讀或真正缺準備／收尾仍不能冒充完整比較；窗口unknown由分析端處理。只改[取材文件](video_requests/20261030_g1_self_recorded_development.md)，不改模型、品質門檻或凍結的驗收數字。

**Phase 1 = PASSED；Native interface integration = PASSED；Phase 2 自動可靠性仍 NOT PASSED。**
**Phase3第一個描述性曲線交付 = COMPLETE；Phase3整體尚未驗收。**

**已核准的新順序：先推進G2動作比較與G3六人資料庫，完整性保留為正式發佈阻斷項。** 不改品質／數值驗收門檻，G1不宣告通過；不再追加這組邊界訊號規則。

**10/30：G2技術基線完成；G3新候選匯入。** 比較結果補齊六組證據與全部九支參考來源，兩支續算的數值保持；原DTW必要組漏檢已修正。後四人新增26候選、6591格，26成功／0拒收，重跑26全跳過，本地共8批44候選。已排出各五球共20球原片覆核與6備選；當時全pending、未跑新骨架、未正式提升。11/4五球原片覆核更新見上段。[G3原片覆核說明](native_reference_database.md)。
本輪新增8項測試，完整1537項suite含junction補跑後**1535 passed／0 failed／2 skipped**，含正式五球E2E；兩項為檔案symlink限制。完整報告OK但外層退出1的既有異常仍保留；junction補跑退出0。[本輪結果與證據](dataset_selections/g2_g3_checkpoint_20261030.json)。一次直接handoff子集測試遇到沙箱預設TEMP權限錯誤；完整suite改用專案內TEMP後涵蓋同批案例且全數通過，沒有因此修改產品碼。

**G1邊界工作已收束：** 完成一次凍結規則的附加判讀，新增boundaries.json與保存query的唯讀續算入口。五片中兩片有前後脈絡支持，三片未解；不是準確率或退片結論。只保留附加證據，不改原窗口／距離或增加拒絕。[規則與結果](g1_motion_boundary_revision1.md)。
新增14項測試，完整1529項suite含八項junction補跑後**1527 passed／0 failed／2 skipped**，含正式五球E2E；兩項為檔案symlink能力限制。完整報告OK／successful=true，但外層仍退出1，原因未解；補跑退出0。[本輪來源與測試紀錄](dataset_selections/g1_motion_boundary_revision1_20261030.json)。

## 目前：六投手資料庫與全自動相似度主計畫

使用者已確認六位：山本、大谷、Tyler Glasnow、Blake Snell、Clayton Kershaw、Tarik Skubal。
左右投各三位、只與同慣用手比較；每人目標五顆，合計三十顆參考球。
使用者查詢是固定後方／全身完整的單球 MP4，包含自拍；整次不能要求人工選框、標事件、選左右投或填 JSON。
參考庫管理與開發驗收可以人工覆核，與每次查詢的全自動要求分開。

[PROJECT_PLAN](PROJECT_PLAN.md)已寫定 G0–G6、12/15 目標、11/7 自動路徑檢查點、
11/21 方法／測試清單凍結、12＋8 獨立輸入與十八題有限盲評，以及不達標的停止／變更規則。
G0 COMPLETE；G1完整性未解；G2技術基線完成；G3素材覆核中；G4–G6尚未開始。[G1入口](automatic_query.md)已實作MP4-only完整技術檢查、全畫面偵測、自動初始化與幾何追蹤，並接上RTMPose原生17點、overlay、自動投球側與活動窗口。
九片2161格技術檢查9/9；八片1840格完整候選重放8/8起始框與先前接受相同，軌跡框差異0。
大谷002舊人物候選帶人工crop，拒絕作全自動重放證據。這輪新模型呼叫0，不算陌生片完整query驗收。
10/29山本005 cold實跑101格，各101次人物偵測／pose，118.110秒；自動判右投、活動窗口0–100格、101格overlay生成。歷史軌跡只在自動決策後核對，選框差異0、來源SHA保持；抽看九格仍在投手附近，不當逐點GT或整片人工接受。
新入口run-automatic-query只收MP4與輸出位置，獨立automatic_unreviewed封套不偽造人工接受。狀態motion_prepared而非compared；窗口觸邊、完整性仍未知。
目前先完善G2比較結果與G3參考候選，G1完整性仍阻擋正式發佈；不能用人工seed或review把查詢補成自動通過。
六人庫尚未完成；自拍適用性、相似度與全自動仍待實作及驗收，不能沿用既有人工接受來宣稱已通過。

G0規劃檢查點沒有修改產品碼或重跑suite。後續G1新增獨立query模組與CLI；既有模型、追蹤政策、gate、raw與GT不變。
10/28 G1新增38項測試、完整suite八項junction補跑後1379 passed／0 failed／2 skipped，含正式五球E2E。[前輪紀錄](dataset_selections/g1_automatic_query_20261028.json)。
10/29再新增38項測試，query相關76項通過。完整suite共1419項，八項junction補跑後1417 passed／0 failed／2 skipped，含正式五球E2E；兩項skip為Windows檔案symlink能力限制。[本次測試與來源SHA](dataset_selections/g1_automatic_query_20261029.json)。
使用者10/29確認目前沒有左右投自拍開發片，列為G1待補素材；初步距離可先用既有轉播開發來源推進，不能替代自拍驗收。
其後提供left and right picher資料夾的兩支螢幕錄影：技術檢查皆通過（30 FPS、557／708格），但畫面包含多段投球、切鏡與播放介面，不能直接當連續單球或自拍樣本。保留為供片端待整理來源；本次未跑模型、未改原片。[素材檢查紀錄](dataset_selections/g1_supplied_videos_20261029.json)。
使用者再授權自行上網找片，已取得[公開後方牛棚開發候選](public_development_sources.md)：左投Zac122格／24 FPS、右投Baily151格／30 FPS，各從MP4自動跑到motion_prepared與overlay，123.754／143.447秒，判LEFT／RIGHT；來源側沒有送入query。
左投低於建議30FPS、右投帽頂接近上緣，原始裝置格率／鏡像與再散布授權仍未獨立確認，僅留本機候選。另支最初誤列右投的來源已撤回分類並保留原始執行，不計入符合數。
這輪主候選各273次人物／pose，加上分類未定候選各259次，共各532次；模型、政策與核心程式SHA保持，未重跑相同完整suite。[來源／結果紀錄](dataset_selections/g1_public_sources_20261029.json)。G1仍IN PROGRESS，下一項為初步距離與完整性／來源資格處理。
原JS未改，最近Node23 passed。
測試執行器已知問題：完整suite輸出successful=true、0 failures/errors且log為OK，工具最後回報該次外層退出碼1，原因尚未定位；八項junction補跑退出0。上述測試數字依完整逐項報告，不把原始命令寫成退出0。
Phase 2 自動可靠性與 Phase 3 整體狀態保持，不以新 MVP 計畫改寫。

### 10/30：已有實際初步動作距離

[原生距離入口](native_similarity.md)完成十二點正規化、30Hz最近原格選樣、共同組別、受限DTW與逐投手中位距離。
九支既有accepted native來源共2161格不重跑模型；七球可產生特徵（山本3／大谷4），山本002與大谷003因多個活動窗口而排除，不用人工事件補足。
右投Baily開發query與七球皆完成六組對齊；山本中位距離0.3084838501（3球）、大谷0.5881571708（4球）。這是目前模型XY工程距離，不是經驗證的相似度或百分比；缺Tyler，維持incomplete_reference_coverage、ranking=null。
左投Zac開發query因沒有左投參考而回insufficient_evidence，0次對齊、0個投手距離；沒有假排名。
左投24FPS的122原格選出152個比較樣本，但唯一來源格與覆蓋分母仍為122；沒有新增觀測或插值。
本輪距離計算新增人物偵測／RTMPose呼叫皆0；只讀前輪已完成的真實自動query接續計算，並非新增cold-run時間驗收。原query、raw、GT、門檻及追蹤核心保持。下述完整suite仍包含原MediaPipe五球E2E。
結果：analysis_results/g1_native_similarity_20261030_01/。G1仍IN PROGRESS，G2–G6尚未開始；活動窗口觸邊、完整性未知，六人庫與正式自拍適用性尚未完成。
已先建立[兩支左右投自拍需求](video_requests/20261030_g1_self_recorded_development.md)，交由使用者安排其他程式取材；本專案沒有新搜尋下載。
新增96項測試；完整1515項suite含八項junction補跑後，**1513 passed／0 failed／2 skipped**，含正式五球E2E。兩項skip為檔案symlink能力限制。完整log為OK、successful=true，外層命令仍退出1，原因未定位；junction補跑退出0，未把退出1改寫成0。[本輪結果與SHA](dataset_selections/g1_native_similarity_20261030.json)。

### 10/30：兩支新交付片已走完自動路徑

右投取自pitch-query-handoff原批次，左投取自其_02補交批次；SHA與說明一致，兩片皆1080p、30000/1001 FPS，逐格PTS最大偏差0.000333ms。交付原片／README保持，已保存本地副本。
兩片各執行一次真實自動query，合計363次人物偵測與363次RTMPose，沒有人工框、側別、事件輸入或重試。
右投195格，279.338秒；左投168格，245.013秒，自動判RIGHT／LEFT。各片追蹤為1格初始化加194／167格linked，track break為0；這是追蹤紀錄，不是人工identity-switch GT。
兩份完整overlay已產生，各抽看12個原格對照，骨架維持前景投手，未見轉到其他人；不當成整片人工接受或逐點準確率。
右片與七球皆對齊，山本3球中位距離0.2747003512、大谷4球0.5016436903；缺第三位右投，完整排名關閉。左片完成骨架後因左投參考0球，回insufficient_evidence，沒有跨側比較或假距離。
活動窗口右1–194格、左32–167格，兩片均觸片尾，完整性仍unknown；原始拍攝格率／速度未獨立確認，左片腳踝字幕限制保留，沒有把供片AI審片或文件中的核准主張改成人工GT。
本次僅使用既有程式處理新資料，未修改模型、追蹤、門檻、raw或GT，也未重跑相同完整suite；最近測試數字及外層退出碼異常仍見上段。
結果：analysis_results/g1_delivered_queries_20261030_01/；[執行、來源與SHA紀錄](dataset_selections/g1_delivered_queries_20261030.json)。兩片只是開發候選，非正式參考或G5獨立驗收。G1仍IN PROGRESS，下一項是既有動作窗口／完整性問題；不重複索取本次兩片，不新增模型或逐格標註。

## 已完成：描述性交付已收束為可攜03包

[03單一入口與ZIP](phase3_portable_review_20261026.md#最新整合交付03)包含九球原片／overlay、
單投手整合報告／摘要、區段內讀值、兩投手並列曲線、時距對照與全部回看頁。
約35.1 MiB、281檔；從ZIP內核對檔案雜湊／大小與6673個呈現路徑，原片／GT／預測／CSV／JS保持。
只有副本呈現路徑重定向，數字、人工標籤、未知與素材資格不變；01／02包及原分析結果保留。
本輪無產品碼修改、新分析／GT或完整suite重跑，最近仍1341 passed／0 failed／2 skipped，Node23 passed。
實際播放未覆核、Phase狀態保持；[交付／ZIP SHA紀錄](dataset_selections/phase3_portable_review_20261027_03.json)。
描述性第一版的功能與觀看交付已完成；後續相似度設計與驗收依上列新主計畫，尚未實作。

## 前段：兩投手完整曲線可同刻度並列回看

新增[review-native-cohort-curves](native_cohort_curves.md)，把大谷5／山本啟用4球的完整肘／膝模型曲線，
依人工落地候選作顯示平移，兩組共用秒數與0–180°刻度；另有±0.5秒放大。
九球2161來源格保持，7片exact／2片bounded共11個原點，不當成新增觀測；CSV每來源格仍只有一列。
每張SVG的原樣本圓點連回自己的球號、原點與原格；原影格播放器／adapter保持，PNG已檢視，瀏覽器互動仍未覆核。
沒有跨球平均、插值、重取樣、時間拉伸、相似度或排名，逐點unknown與Phase狀態保持。
入口：`analysis_results/phase3_cohort_curve_review_20261027_01/review/report.html`。

兩圖5686個樣本連結核對正確，CSV2161列唯一來源樣本及原值保留。
新增10項測試；完整Python suite1343項，含八項junction補跑後為
**1341 passed／0 failed／2 skipped**，含正式五球E2E。兩項跳過仍為檔案符號連結能力限制。
原JS未改，最近Node23項通過；[交付／測試紀錄](dataset_selections/phase3_cohort_curve_review_20261027.json)。

## 前段：可回看人工區段內的模型極值

新增[區段內模型讀值](native_stage_curves.md)，保留所有合法起終事件選格，列出可能／共同影格、
肘／膝內部極值、全部並列原格號、缺值分母與逐區間樣本跨度，直接連到既有影格播放器。
大谷20段皆已確認；山本16段中13段已確認／3段未定，原候選事件不參與計算，003仍排除。
大谷001啟動→抬腿的肘模型極值在32／45格，提供端點之外可查核的保存讀值，不把極值當成新事件。
`build-native-motion-report --include-stage-curves`可選加入；預設三步、既有數據／GT與門檻保持。
本輪九球只新增區段曲線輸出，四產生器串接使用小型端到端資料驗證，未重做整批原報告。
輸出：`analysis_results/phase3_stage_curves_20261027_01/{ohtani,yamamoto}/report.html`。

九球2161格，144筆窗口／154筆區間讀值；600個本地連結存在，585個極值原格號均有效。
新增15項測試；完整Python suite1333項，含八項junction補跑後為
**1331 passed／0 failed／2 skipped**，含正式五球E2E。兩項跳過仍為檔案符號連結能力限制。
JS未改；最近Node23項通過。播放未覆核、逐點unknown及Phase狀態保持。
[交付／測試紀錄](dataset_selections/phase3_stage_curves_20261027.json)。

## 前段：三個描述性入口整合為一個交付指令

新增[build-native-motion-report](native_descriptive_profile.md#建議入口一個指令整合三步)，
從已保存曲線＋已覆核人工事件設定，串接事件報告、單投手摘要、回看頁，產生單一START_HERE入口。
三個原指令與既有算法保持；預檢失敗不建立目錄，中途失敗停止後續並保留incomplete紀錄，既有目錄不覆寫。
本機：`analysis_results/phase3_native_motion_delivery_20261027_01/{ohtani,yamamoto}/START_HERE.html`。
沒有新推論／追蹤／GT或素材升格，原媒體仍在專案來源，並非新的可攜包；Phase狀態保持。

兩位投手的摘要與逐球紀錄和前次逐值一致；各10個入口連結均在交付目錄內。
新增7項測試；完整Python suite1318項，含八項junction補跑後為
**1316 passed／0 failed／2 skipped**，含正式五球E2E。兩項跳過為檔案符號連結能力限制。
JS未更動，沿用前次Node23項通過。[交付／測試紀錄](dataset_selections/phase3_native_motion_delivery_20261027.json)。

## 前段：單投手摘要可直接回看影片證據

新增[review-native-profile](native_descriptive_profile.md#從摘要直接回看影片證據)，可選原區段與球對，
查看時距、肘／膝端點讀值，再從已確認事件界線跳回兩側獨立原片／曲線播放器。
大谷5球40組、山本啟用4球24組原球對保持，未加入反向或自比；單球改為單播放器且無跨球比較。
未確認事件不提供定位按鈕；原影格播放器與跳格adapter保持，來源／摘要改動時拒收。
本機入口：`analysis_results/phase3_native_profile_review_20261027_01/{ohtani,yamamoto}/review_profile.html`。
零新推論／追蹤／GT，逐點可靠性及Phase驗收狀態保持；瀏覽器實際播放尚未覆核。

新增8項Python與5項Node測試。完整Python suite1311項，含八項junction補跑後，不重複計為
**1309 passed／0 failed／2 skipped**，含正式五球E2E；兩項跳過仍為檔案符號連結能力限制。
Node23項及既有34項事件helper斷言通過。[交付／測試紀錄](dataset_selections/phase3_native_profile_review_20261027.json)。

## 前段：單投手動作摘要可自動重跑

新增[describe-native-profile](native_descriptive_profile.md)，直接讀取來源綁定的原事件報告，
自動整理四段同投手時距球對、肘／膝模型端點差方向及逐球例外，後續投手可沿用相同入口。
大谷5球1684格：40組時距全部可比、40筆關節摘要有可算端點；
山本啟用4球477格：24組時距中16可比／8未定，32筆關節摘要中26可算／6未定。
全部72筆關節摘要與原四段讀值一致，CSV共64列時距、16列方向分組；未定原因與來源SHA保留。
山本003仍排除，005前兩事件保持uncertain，001膝收尾微小負值仍列含零。
零新推論／追蹤／GT；可算不是可信，逐點unknown與可用性null保持，沒有品質分數或reference提升。
本機輸出：`analysis_results/phase3_native_profiles_20261027_01/{ohtani,yamamoto}/`。

新增12項測試。完整Python suite1303項，含八項junction補跑後，不重複計為
**1301 passed／0 failed／2 skipped**，含正式五球E2E；兩項跳過為檔案符號連結能力限制。
Node18項及既有34項事件helper斷言通過。[交付／測試紀錄](dataset_selections/phase3_native_profiles_20261027.json)。

## 前段：最新觀看成果已整合為可攜02包

[新版單一入口與ZIP](phase3_portable_review_20261026.md)已整合兩份可閱讀草案、最新四段資料、80組人工時距對照及雙側回看頁，
附九球原片／overlay與原GT／預測。約32.7 MiB、183檔，169個HTML／媒體連結均在包內；171份來源SHA及ZIP CRC已核對。
只改寫包內副本連結，數值／標籤／未知狀態保持；原影片、GT、CSV及JS逐bytes複製，舊01包保持原樣。
本輪無產品／測試碼變更、新推論或GT；未重跑相同suite，最近仍為Python1289 passed／0 failed／2 skipped、Node18 passed。
新包實際瀏覽器播放尚未覆核，沒有新增人工接受或Phase通過結論。
[交付與ZIP SHA](dataset_selections/phase3_portable_review_20261026_02.json)。

## 前段：時距差值已接上雙側原片影格回看

新增[review-native-timing](native_timing_comparison.md#直接從差值回看兩側影片)，可選區段、A／B球，
查看原差值後用已確認事件界線定位。兩側各用獨立原播放器，保留原FPS／格號；範圍分下界／上界，未知事件不自動定位。
原播放器JS逐bytes沿用，九球2161格、80組對照（65可比／15未定）及三個未確認事件保持。
零新推論／GT；既有骨架、時距比較、門檻與原始資料保持。

新增六項Python與七項Node測試。完整Python suite1291項，含八項junction環境案例補跑後，
不重複計數為**1289 passed／0 failed／2 skipped**，含正式五球E2E；另Node18項及34項既有事件helper斷言通過。
兩項跳過仍為Windows檔案符號連結能力限制。載入等待、最新要求、重複同格與越界處理已測；實際瀏覽器播放未覆核，不新增人工接受紀錄。
本機入口：`analysis_results/phase3_manual_timing_viewer_20261026_01/review_timing.html`；
[交付與測試紀錄](dataset_selections/phase3_manual_timing_viewer_20261026.json)。Phase整體狀態保持。

## 前段：可重跑的兩投手人工事件時距對照

新增[compare-native-timing](native_timing_comparison.md)，讀取兩份既有單投手報告，沿用原來源／人工事件驗證。
不同FPS各用分數秒計算區段差值，保留原格號、時距範圍、來源與未定原因，不使用顯示小數判斷。
大谷5／山本啟用4共9球2161格，四段產生80組對照：65可比較、15事件不足且保留空值，003仍排除。
沒有骨架角度比較、相似度／品質分數或排名，不提升候選資格；原pose／tracking、門檻及GT保持。

新增15項測試。完整suite1285項初跑1275 passed／0 failed／10 skipped，八項junction環境案例已補跑全部通過；
合併不重複測試結果為**1283 passed／0 failed／2 skipped**，含正式五球E2E，剩餘兩項為檔案符號連結限制。
實際80組分數差值及15筆CSV空值已核對，既有輸出重跑拒絕覆寫。
輸出：`analysis_results/phase3_manual_timing_comparison_20261026_02/`；
[交付與測試紀錄](dataset_selections/phase3_manual_timing_comparison_20261026.json)。
這是有限的人工時距描述功能，Phase 2自動可靠性及Phase 3整體驗收結論保持。

## 前段：兩份單投手motion profile草案已交付

[山本四球草案](profiles/yoshinobu_yamamoto_descriptive_v1.md)已完成，與
[大谷五球草案](profiles/shohei_ohtani_descriptive_v1.md)分開呈現各自的時序關係與模型端點變化。
山本002落地→出手短於001／004；001／004出手→收尾短於002／005，均在既有人工範圍下成立。
最高抬腿→落地的三球已確認範圍互相重疊，不能嚴格排序；005前段兩事件仍未確認，三段時距及六筆關節摘要保留空值。
001膝出手→收尾的原界線−0.0406°至+6.2788°跨0，沒有因顯示為−0.0而改判方向；005肘的例外也不解讀成人體反向或標錯。

本批兩份單投手描述草案已交付，附事件格、原片／曲線與人工來源。
本輪僅解讀既有資料及更新文件，沒有改產品程式、重跑模型／suite、新增GT或跨投手評分。
最新產品程式測試仍為**1268 passed／0 failed／2 skipped**；Phase整體狀態保持。

## 前段：大谷五球motion profile草案

[單投手草案](profiles/shohei_ohtani_descriptive_v1.md)已整合現有四段時距、兩關節模型端點變化、
落地對齊曲線、事件格號及原片回看入口。001／004前段時距較長、005抬腿→落地較短的關係，
在既有事件範圍下均成立；005部分時距重疊及膝模型端點差跨0保留不確定，003的膝變化保留為例外。
未依模型讀值宣稱人體角度真值、整體穩定度或動作品質；metadata球種未提供，不能按球種解釋差異。
這是本批可閱讀的分析草案，不是正式reference／`pitcher-profile-v1`輸出，也不是Phase整體通過。
本輪只有文件與既有結果解讀，未改產品程式、重跑模型／suite或新增標註。
最新產品程式測試仍為**1268 passed／0 failed／2 skipped**；後續山本套用已於上列交付完成。

## 前段：投球動作描述第一版已收束

已檢視九張曲線、兩份四段報告、既有摘要及出手逐格讀值。大谷五球與山本啟用四球共2161格，
已可描述人工事件時距與肘／前導膝的模型XY端點差；33／36段可描述，三段事件未確認保留空值。
山本005出手58／59格的肘投影角相差60.7°；大谷005抬腿→落地的前導膝端點差跨0，
說明不能任選單格作精確人體角度或確定差異方向。骨架方式與原逐點unknown／usable null保持。

[第一版入口](MOTION_ANALYSIS_V1.md)集中最新兩份報告、觀看頁及已知限制。
既有可攜ZIP為較早觀看快照，沒有後來四段摘要；其內容版本已明確區分，沒有重新打包。
README改為目前主線與使用入口，移除過時「仍等五球人工GT」的接續指引；詳細交付歷史保留於本檔下方、current_status及Git。

此輪安排的下一工作單位為大谷五球motion profile草案，已於上列目前交付完成；原範圍集中於第一版文件。
第一版收束當時只整理文件，沒有新增模型／標註或重開Phase 2試驗。
本輪未重跑相同suite；最新產品程式紀錄仍為**1268 passed／0 failed／2 skipped**。
不把本批描述性交付完成等同Phase 2自動可靠性或Phase 3整體通過。

## 歷史交付：四段人工事件讀值已補齊

同一報告依啟動→最高抬腿→落地→大致出手→收尾分四段，附原時距與肘／膝模型XY端點差。
九球36段共72摘要；33段可描述、3段事件未定（六筆關節摘要null），保留77合法事件配對／154關節讀值。
相鄰段共用事件，不把獨立上下界相加成一條動作；無自動事件判定、重標或品質評分。
舊落地→出手單段API、18摘要與40配對保持，八份舊CSV逐bytes相同；585份保護來源SHA未變。
新增八項測試，相關43項全部通過；完整suite **1268 passed／0 failed／2 skipped**，含正式五球E2E。
兩項跳過為Windows檔案符號連結能力不足；[來源與測試紀錄](dataset_selections/phase3_manual_stages_20261026.json)。
骨架、raw／GT、門檻與播放器保持，逐點unknown／usable null不變。
輸出：`analysis_results/phase3_manual_stages_20261026_01/`；[兩位投手分開的報告與CSV](phase3_manual_stages_20261026.md)。
本輪人工四段描述性交付收尾後停止，不改Phase整體驗收結論。

## 前段：落地到大致出手的模型角度變化

正式事件報告新增「出手角度−落地角度」；兩關節各保留全部合法端點配對，不取事件中點。
九球共18摘要、20事件配對／40關節差值；附原格號、分數時距與兩端狀態，unknown/null保持。
例：大谷前導膝002為+4.1°、003為−7.3°、005為+38.6至+44.7°，只描述模型投影讀值。
原九球clip欄位、90視窗、36時距及四份CSV保持，564份受保護檔案SHA相同。
新增11項測試；完整suite **1260 passed／0 failed／2 skipped**，包含正式五球E2E。
兩項跳過為Windows檔案符號連結能力不足；[來源與測試紀錄](dataset_selections/phase3_event_transition_20261026.json)。
沒有新推論／GT或pose、tracking、門檻、播放器改動；本輪未重跑相同JS的Node測試。
輸出：`analysis_results/phase3_event_transition_20261026_01/`。
[兩位投手各自結果與CSV](phase3_event_transition_20261026.md)。本輪收尾後停止，Phase整體結論保持。

## 前段：正式事件報告自動列出角度讀值

原指令現在輸出Markdown角度表、CSV與觀看頁讀值，明確區分單格、多格及事件未確認。
單格跨度為null；多格若有缺值只描述可計算樣本，不當作完整視窗；完整分母與缺失／退化數量保留。
大谷5／山本啟用4球共90窗：60單格、24多格、6未確認；舊720個視窗欄位及36段時距保持。
545份受保護來源SHA未變；沒有新推論／GT或pose、tracking、門檻改動，可靠性仍unknown／usable null。
新增8項Python測試與16項事件helper斷言；完整suite **1249 passed／0 failed／2 skipped**，含正式五球E2E。
兩項跳過為Windows檔案符號連結能力不足；另純Node **11 passed／0 failed／0 skipped**。
輸出：`analysis_results/phase3_event_readout_integration_20261026_01/`，新頁實際瀏覽器操作尚未驗證。
[結果與輸出連結](phase3_event_readout_integration_20261026.md)；[來源與測試紀錄](dataset_selections/phase3_event_readout_integration_20261026.json)。
本輪收尾後停止，不追加功能或更改Phase整體結論。

## 前段：事件角度讀值保留影格選擇的不確定性

45事件×2關節共90窗：60單格只顯示當格值、敏感度留空；24多格保留min–max與跨度；6未確認事件不取候選角度。
例：山本005出手58–59的肘模型XY角73.2–133.9°，窗內跨度60.7°；不據此判定真實動作、定位誤差或可靠性。
84窗min/max與全部90列均經原CSV及獨立唯讀核對；65份使用來源、9份GT及原ZIP保持。
附兩位投手分開的圖與完整CSV。無產品／測試碼變更、新推論或GT，本輪未重跑suite；最近1241 passed／0 failed／2 skipped。
入口：`analysis_results/phase3_event_angle_readout_20261026_01/index.html`。
[解讀](phase3_event_angle_readout_20261026.md)；[來源紀錄](dataset_selections/phase3_event_angle_readout_20261026.json)。

## 前段：成果包可完整解壓後離線觀看

9支2161格（大谷5／山本啟用4）的原片、overlay、原生預測、追蹤、曲線、GT與頁面已打包。
ZIP約32.4 MiB、136檔；完整解壓後開START_HERE.html，兩位投手分別觀看，003不恢復。
GT／raw／CSV逐bytes保持，頁面副本只重整overlay_url；原JS不改，沒有新增人工接受紀錄。
來源SHA、79個包內連結與ZIP完整性檢查完成；無產品／測試碼變更、新推論或新GT。
最近相同程式碼1241 passed／0 failed／2 skipped，本輪未重跑suite；新包瀏覽器操作未驗證。
[下載與內容](phase3_portable_review_20261026.md)；[交付紀錄](dataset_selections/phase3_portable_review_20261026.json)。

## 前段：四球都可比較，落地範圍保留

新增可選`--retain-anchor-ranges`：001保留34／35、004保留65／66作可能原點；002／005仍為精確140／55。
原始477列無重複、原CSV欄位差異0；候選平移不是額外觀測，也不選中點或分配機率。
出手相對落地維持4–6／1–3／4–6／3–4格；005其他uncertain候選不升格。
兩張圖已實際檢查，539份保護檔案SHA不變；原精確模式、播放器、骨架、門檻與GT保持。
新增10項測試，完整suite **1241 passed／0 failed／2 skipped**（含正式五球E2E）。
兩項跳過仍是環境不支援檔案符號連結；詳見[來源與測試紀錄](dataset_selections/phase3_yamamoto_anchor_bounds_20261025.json)。
入口：`analysis_results/phase3_yamamoto_anchor_bounds_20261025_01/index.html`。
[操作與結果](phase3_yamamoto_anchor_bounds_20261025.md)。

## 前段：同套工具已套用山本兩球，觀看入口整理完成

山本002／005精確落地140／55格，276格資料完成疊圖與回看頁，原欄位差異0、552個角度值保持。
001落地34–35、004落地65–66仍保留範圍，留在四球事件頁；未要求重新標註或恢復歷史003。
005啟動與最高抬腿候選仍uncertain。出手相對落地為002的+1–3格、005的+3–4格，在+3格相接。
共同入口：`analysis_results/phase3_yamamoto_exact_alignment_20261025_01/index.html`，兩位投手分別觀看。
524份保護檔案SHA無變更；沒有產品／測試碼變更、推論／追蹤或人工答案變更，未重跑suite。
最近相同程式碼1231 passed／0 failed／2 skipped；新頁實際瀏覽器操作尚未確認。
[結果與開啟方式](phase3_yamamoto_exact_alignment_20261025.md)；[來源紀錄](dataset_selections/phase3_yamamoto_exact_alignment_20261025.json)。

## 前段：落地對齊曲線可點選回看影片

新增`review-native-motion-alignment`，沿用原播放器與1684格曲線；點選某球曲線可回看其最近原片影格。
新增部分處理對齊圖、選球、載入來源核對與最新跳格要求；原`native_motion_viewer.js`逐bytes不變。
1684格映射差異0、3368角度值保持，缺值斷線與人工範圍保留；521份保護檔案SHA不變。
新增8項Python及5項純Node測試；完整suite **1231 passed／0 failed／2 skipped**（含正式五球E2E）。
兩項跳過仍為環境不支援檔案符號連結；詳見[來源與測試紀錄](dataset_selections/phase3_ohtani_alignment_viewer_20261025.json)。
實際瀏覽器／DOM操作未驗證，新頁人工接受尚未記錄；沒有因此補填GT或改變Phase結論。
輸出：`analysis_results/phase3_ohtani_alignment_viewer_20261025_01/viewer/review_alignment.html`。
[開啟與操作](phase3_ohtani_alignment_viewer_20261025.md)。

## 前段：大谷五球落地對齊的曲線比較

新增`align-native-motion`，以五球人工落地110／129／156／124／124格作顯示零點。
肘／前導膝各一張疊圖，含完整原片範圍、±0.5秒放大與人工出手單格／區間。
1684列所有原CSV欄位逐格比較差異0；只新增相對格號與分數時間，不重取樣、平滑、補點或重算角度。
出手相對落地為9–10／8／8／5／10–11格，未選中點；逐點unknown／usable=null保持。
無新推論／追蹤／GT標註；513份保護檔案SHA不變，來源校驗沿用既有工具。
新增11項測試，完整suite **1223 passed／0 failed／2 skipped**（含正式五球E2E）。
兩項跳過為環境不支援檔案符號連結；詳見[來源與測試紀錄](dataset_selections/phase3_ohtani_foot_plant_alignment_20261025.json)。
輸出：`analysis_results/phase3_ohtani_foot_plant_alignment_20261025_01/alignment/`。
[結果與操作](phase3_ohtani_foot_plant_alignment_20261025.md)。本輪交付後停止。

## 前段：大谷五事件原片／骨架對照與角度解讀

25筆事件包含31個影格，全部匯出原片／既有骨架共62張圖，整理為5張事件圖與模型角度表。
已實看5張圖的配對、格號與排版；不取範圍中點，不新增人工判斷或標註任務。
摘要保留逐球節奏與姿勢差異，並說明001／002落地時約1.0°／0.3°的肘XY角不可直接當作人體屈曲角。
515份保護檔案SHA未變；無產品／測試碼變更、模型推論或追蹤重跑。
本輪未重跑suite；相同程式碼最近1212 passed／0 failed／2 skipped。
輸出：`analysis_results/phase3_ohtani_event_readout_20261025_01/`。
[圖表與解讀](phase3_ohtani_event_readout_20261025.md)；[來源紀錄](dataset_selections/phase3_ohtani_event_readout_20261025.json)。

## 前段：大谷五球事件與曲線對照交付

五球1684格，25筆人工事件（21精確／4範圍），20筆時距（14精確／6上下界）全部可計算。
新增可選事件完成紀錄的讀取，核對原片與GT來源；完整GT仍in_progress，未覆核欄位不填。
原骨架、曲線、播放器、模型與門檻保持；512份保護檔案SHA無變更，新推論／追蹤／標註皆0。
完整suite為1204 passed／0 failed／10 skipped；8項junction測試因sandbox限制跳過，補跑8/8通過。
合併不重複結果 **1212 passed／0 failed／2 skipped**，另原播放器5項Node測試與事件helper18項斷言全過。
輸出：`analysis_results/phase3_ohtani_event_timing_20261025_01/`，含對照頁、CSV、JSON、摘要及時距圖。
下一步查看對照頁；新頁人工觀看尚未記錄。本輪交付後停止，不擴增功能或改變Phase2／Phase3整體結論。
[結果與操作](phase3_ohtani_event_timing_20261025.md)；[來源與測試紀錄](dataset_selections/phase3_ohtani_event_timing_20261025.json)。

## 前段：大谷五球事件已由HSU確認，進度5/5

005：啟動81–82、最高抬腿96–99、前腳落地124、出手134–135、收尾169。
001：啟動28、最高抬腿59、前腳落地110、出手119–120、收尾160；收尾經連續影格確認。
002：啟動78、最高抬腿95、前腳落地129、出手137、收尾203；概覽收尾候選208依連續格回答修正。
003：啟動105、最高抬腿119、前腳落地156、出手164、收尾208；收尾經連續影格確認。
004：啟動39、最高抬腿71、前腳落地124、出手129、收尾180；概覽候選40／192修正為39／180。
範圍原樣保留，沒有取中點；概覽中的88／176已依連續影格回答修正，原話與修正歷程保留。
格式、原片來源與事件順序檢查通過；checkpoint只保存事件範圍完成，不宣稱完整pose GT已完成。
GT仍in_progress、reviewed_at_utc=null；未覆核的身份、關節、pose failure等欄位仍null。
五球共25筆事件：21筆精確影格、4筆影格範圍、未填0筆；504份保護檔案SHA無變更。
本輪無產品／測試碼變更，未重跑suite或骨架；最近相同程式碼1201 passed／0 failed／2 skipped。
該輪預定的事件範圍接入已於上方最新交付完成，未假填完整pose GT。
[人工進度與來源](dataset_selections/phase3_ohtani_event_review_progress_20261024.json)。

## 前段：大谷五球空白事件模板與005查看圖片備妥

依「繼續」準備五個事件的人工判讀，先005再001／002／003／004，不重標骨架。
五支原片實際解碼共1684格，建立同一ground-truth-v1的五份空白模板；人工答案全null。
005的321張原片固定裁切、27張連續12格表、每8格概覽與逐格查看頁已完成。
只使用既有已確認觀看裁切，原MP4／骨架／曲線／接受紀錄保持；504份保護檔案SHA不變。
事件完成不同於完整pose GT；其他未覆核欄位保持null，之後再處理限定事件範圍接入。
無產品／測試碼變更、無新模型或人工判斷，未重跑suite；最近同程式碼1201 passed／0 failed／2 skipped。
[模板與判讀流程](phase3_ohtani_event_review_20261024.md)。等待人工回答005，不自行填事件。

## 前段：山本時距圖與逐球解讀完成

依「繼續」將前輪已算好的16筆時距整理成可匯出PNG、中文MD與24筆配對清單。
每種時距各6組配對，合計7筆區間分開、9筆重疊／相接、8筆無法比較；不省略缺值。
最高抬腿→落地：001／002／004三球範圍均重疊；落地→出手：002範圍與001／004分開。
圖中的界線來自人工事件，不是統計信賴區間；沒有品質排名、顯著性推論或整體投手profile。
圖表已實看，標籤與數值可讀；504份資料／來源／程式／測試SHA變更0。
本輪無產品／測試碼變更，未重跑suite；相同程式碼最近1201 passed／0 failed／2 skipped。
兩位投手的骨架方式與九支既有接受紀錄保持，003仍為歷史對照。
下一項資料缺口是大谷五球尚無同類已確認人工事件；本輪不猜測、不建立新GT或新review工具。
輸出：`analysis_results/phase3_yamamoto_timing_readout_20261024_01/timing_intervals.png`。
[解讀摘要](phase3_yamamoto_timing_readout_20261024.md)。本輪commit／push後停止。

## 前段：山本四球人工事件／曲線與時距對照完成

依HSU「好進行」授權，新增`compare-native-motion-events`，只讀保存曲線及同源人工事件。
四球477格、20筆事件逐欄保留；16筆時距13筆可界定、3筆保留空值與原因。
曲線有精確線／範圍色帶／不確定候選虛線，附事件視窗模型角度、完整缺值分母與逐球時距表。
005啟動及最高抬腿仍不確定；001啟動仍不可觀測，不取中點或自動補事件。
003仍排除；大谷與山本既有九支人工接受、骨架方式、原CSV／PNG／觀看頁保持。
新推論、tracking replay、角度重算、新GT皆0；未作精確出手對齊、跨投手比較或評分。
新觀看頁可使用，自動瀏覽器互動未驗證；本輪不追加逐格人工標註或新通過條件。
完整suite **1201 passed／0 failed／0 errors／2 skipped**（1203項、135.796秒，新增19項，含正式五球E2E）。
另5項純Node時間測試與18項事件helper斷言全過；233份保護資料SHA變更0，20筆事件差異0。
輸出：`analysis_results/phase3_yamamoto_event_timing_20261024_01/comparison/viewer/review_motion_events.html`。
[區間公式與使用](native_motion_events.md)、[本輪結果](phase3_yamamoto_event_timing_20261024.md)。
本輪commit／push後停止，不開始下一功能。

## 前段：山本四支曲線／連動頁已獲HSU人工接受4/4

沿用現有`describe-native-motion`及`review-native-motion`，直接讀取已接受的山本骨架。
001／002／004／005共477格、954個可計算2D投影角，CSV、PNG、來源摘要與連動頁皆完成。
003保持歷史對照；大谷五球既有結果保持。兩位投手各自觀看，沒有跨投手比較。
415份受保護來源／結果／程式SHA變更0；新模型、tracking replay、新GT及產品／測試碼變更皆0。
實看四張曲線圖，保留局部突變、unknown及null，沒有新增自動品質判定。
HSU回覆「都正確一樣是5表現最好」，四支新觀看頁已記為人工整體接受4/4，005為偏好示範。
原話、reviewer、時間、頁面／JS／四支輸出與overlay SHA另存獨立人工紀錄，原pending快照保留。
連同大谷5/5，九支觀看結果皆已接受；工具自動瀏覽器檢查未執行，未新增逐點精度GT。
本輪未重跑suite；同程式碼最近結果1182 passed／0 failed／2 skipped，另5項Node測試全過。
輸出：`analysis_results/phase3_yamamoto_native_motion_20261024_01/viewer/review_motion.html`。
[逐球結果與限制](phase3_yamamoto_native_motion_20261024.md)。本輪提交／推送後停止。

## 前段：大谷影片／曲線連動頁獲HSU人工接受5/5

新增`review-native-motion`，只讀大谷五球既有曲線及已接受overlay，共1684格。
可播放連動游標／格號／肘膝角、逐格、格號前往、滑桿及點曲線跳轉。
優先使用實際呈現畫格的mediaTime；fallback明示時間估計，要求目標與實際呈現格分開顯示。
觀看速度只影響播放器，原骨架、CSV、PNG、逐點unknown/null與Phase2 NOT PASSED保持。

來源／CSV與完整時間軸檢查、6項新增Python測試及5項純Node時間測試已完成；
完整Python suite **1182 passed／0 failed／0 errors／2 skipped**（1184項、130.406秒），
含正式五球E2E；另5項Node測試全過。詳細來源見[交付紀錄](phase3_motion_sync_20261024.md)。
379份受保護來源與既有結果不變，新增模型推論／角度重算／GT皆0。
HSU在本機開啟後回覆「都正確尤其是5最完美」，五球已記為人工整體接受，
005作為使用者偏好的示範樣本；沒有因此調參、加總分或替換其他四球。
原話、reviewer、時間及頁面／JS／五球輸出SHA另存
`annotations/motion_reviews/HSU_20261024/ohtani_motion_sync_acceptance.json`。
**HUMAN ACCEPTED（5/5）**；原CODE COMPLETE／UI PENDING保留為交付時快照。
工具自動瀏覽器驗證仍未執行；整體接受未轉成逐點可靠性或精度GT。
本次僅保存覆核與文件，無產品／測試碼變更，未重跑模型或測試。
輸出：`analysis_results/phase3_motion_sync_20261024_01/viewer/review_motion.html`。
[操作與同步定義](native_motion_viewer.md)。本輪commit／push後停止，不開始新功能。

## 前段：依使用者授權完成Phase3第一步，大谷五球2D投影曲線

在確認保留大谷／山本骨架模式後，使用者授權「可以繼續下步驟」。
新分支`codex/phase3-native-motion`，Phase2 checkpoint`48ac5bc`保留。
新增`describe-native-motion`，讀取既有已接受原生資料，輸出投球肘及前導膝的逐格2D夾角。
大谷五球1684格／3368個可計算投影角，CSV、PNG、來源摘要與原overlay觀看頁皆完成。
模型推論／tracking replay／新GT皆0；363份保護檔案在完整測試後SHA不變。

實看五張曲線圖，標籤及座標軸可讀；肘的局部突變保持，沒有平滑、補點或判為動作差異。
model_xy_deg用於描述，逐點可靠性unknown、usable_deg空值；未作事件對齊／偵測或跨投手比較。
完整suite：**1176 passed／0 failed／0 errors／2 skipped**（1178項、99.172秒，新增13項）；
兩skip為Windows檔案symlink能力，正式五球E2E已執行。

**本輪Phase3第一個交付 = COMPLETE；Phase3整體尚未驗收。**
Phase2原自動可靠性仍NOT PASSED；這次有限前進由使用者另行授權，沒有回改舊驗收。
輸出：`analysis_results/phase3_ohtani_native_motion_20261024_01/review_motion.html`。
[欄位與限制](native_motion.md)、[逐球結果](phase3_ohtani_native_motion_20261024.md)。
本輪commit／push後停止，不自動擴充下一功能。

## 前段：山本四片接受完成，啟用九片人工輔助交付收尾

HSU回覆「都正確」，已保存山本001／002／004／005四片的原話、reviewer、時間及來源SHA。
四片477格／8109點的原生資料入口與報告皆由既有CLI建立並經loader逐格核對，差異0、break0。
003保持歷史對照；原rollout pending快照不覆寫，最新狀態以新獨立接受紀錄為準。

連同大谷先前五片，**啟用九片2161格／36737點皆已完成人工整片接受、資料接入與描述報告**。
大谷報告沿用，沒有重跑；323份保護來源／程式／測試SHA不變。
本輪新增模型推論、tracking replay、插值、逐點GT與正式素材替換皆0。

本輪無產品／測試碼修改，不重跑suite；相同程式碼前輪完整結果：
**1163 passed／0 failed／2 skipped**，含正式五球E2E。
**Phase2人工輔助骨架交付 = COMPLETE；原自動可靠性／Phase2總驗收 = NOT PASSED。**
逐點可靠性／可見性仍unknown、usable_for_analysis=null；沒有新分類器、通過線或Phase3。
啟用集合的整片人工覆核已全部完成，本輪commit／push後停止。
[接受紀錄與輸出位置](phase2_active_cohort_closeout_20261024.md)、
[版本化證據](dataset_selections/phase2_active_cohort_closeout_20261024.json)。

## 前段：原生逐關節與追蹤連續性報告完成

新增`report-native-reliability`，直接讀取已接受的原生資料入口，補齊17點相鄰位移、
缺值區段、左右影像順序，以及人物框／雙髖中心／軀幹尺度連續性。
每球提供中文`report.md`、pose／tracking JSON與完整逐格JSONL，可依格號／時間回看overlay。

大谷五球**1684格／28628關節影格**皆已由實際CLI產生報告；
幾何break0，原XY／狀態／分數／缺值原因差異0，158份保護來源在完整測試後SHA不變。
新增推論、tracking replay、插值及人工標註皆0。
位移只比較相鄰兩格，缺值不跨越；大位移／左右順序改變沒有自動當成錯誤或identity switch。

完整suite：**1163 passed／0 failed／0 errors／2 skipped**（1165項，104.141秒，新增10項）；
兩skip為Windows檔案symlink能力。正式山本五球E2E已執行，major提示仍2／0／19／5／3。
五球人工接受維持5/5，逐點可靠性／可見性unknown、usable_for_analysis=null。
**本輪描述報告 = COMPLETE；Phase2自動可靠性仍NOT PASSED。**
這次補齊資料診斷，沒有新增自動品質分類器或通過標準；本輪commit／push後停止，未進Phase3。
輸出：`analysis_results/phase2_native_reliability_20261024_01/`。
[使用與公式](native_reliability.md)、[逐球結果](native_reliability_results_20261024.md)、
[版本化證據](dataset_selections/native_reliability_20261024.json)。

## 前段：原生骨架接入完成

新增`prepare-analysis-input`與`load_native_analysis_input`，後續程式可讀取已保存的RTMPose17點、
同源人物追蹤、metadata及人工overlay接受證據。輸出為reference-only manifest＋使用摘要，來源SHA綁定。
大谷五球皆由實際CLI建立bundle、再由loader逐格讀取：**1684格／28628關節影格，原影格／追蹤差異0**。
002保留原結果；新人物偵測、pose、tracking replay及GT皆0。

五球影片人工接受仍為5/5；逐點可靠性與可見性均unknown，usable_for_analysis=null，
原model_observed／missing及不支援的visibility／presence／Z保留原樣。完整分母保留，沒有靠移除資料提高分數。
本輪**Native analysis input integration = PASSED**。

完整測試：**1153 passed／0 failed／2 skipped**（1155項，98.953秒，14項新增必要測試）；
正式山本五球舊E2E有執行，major提示仍2／0／19／5／3。初輪沙箱額外8項junction skip已由一般權限重跑補齊。
2068個保護來源SHA不變，既有產品檔案僅CLI新增命令；模型、selector、pose／tracking核心、
confidence gate、門檻、平滑／插值、raw及人工GT保持。

**本輪授權交付 = COMPLETE WITH KNOWN LIMITATIONS；Phase2 = NOT PASSED（自動關節可靠性未驗證通過）。**
這次接入與整片人工接受並未建立逐點正確率，也沒有新增驗收分數、標註或小規則試驗。
本輪完成後停止，未進Phase3。使用者若要繼續，應依已保留限制另行決定工作範圍。
輸出：`analysis_results/phase2_native_analysis_input_20261023_01/`，五球入口在`bundles/`。
[使用方式](native_analysis_input.md)、[結果／收尾判定](native_analysis_input_results_20261023.md)、
[版本化證據](dataset_selections/native_analysis_input_20261023.json)。

## 前段：大谷五球共用骨架已補齊

依HSU「後續投手沿用」授權，已將同批大谷001／003／004／005套用已採用流程。
HSU確認起始框001＝1號、003＝1號、004＝1號、005＝2號；四片各跑一次，
335／369／338／321格共1363格。4次首格＋1359次其餘人物偵測、1363次pose，
整格missing0、幾何track break0；002沿用已接受321格結果，本輪0次重跑。
對話中斷期間模型已全部完成，恢復後僅補輸出及檢查，沒有重複推論。

已實看12張比較圖、35組原片／舊／新骨架：005第128格舊骨架混到打者、
003第158格舊手臂伸向背景的問題有可見改善，取樣骨架留在投手附近。
完整五球overlay及原片已整理在`analysis_results/phase2_ohtani_seeded_skeleton_20261023_01/review_all.html`。
2052個保護來源SHA不變，2722份新worker binary核對；原GT、山本素材與所有舊結果保留。

本輪只新增設定／4份人工seed／文件，沒有修改產品碼或測試，未重跑完整suite；
相同程式碼最新完整測試仍為1139 passed／0 failed／2 skipped（前輪結果）。
HSU隨後回覆「可以都正確」，001／003／004／005已記為影片層人工接受；
加上先前002，**大谷五球overlay人工接受完成5/5，共1684格**。
原話、reviewer、紀錄時間及四份來源／overlay／原生座標SHA保存於
`annotations/skeleton_reviews/HSU_20261023/ohtani_shared_skeleton_acceptance.json`。
執行時的rollout JSON保留pending歷史快照，最新人工狀態以此獨立review紀錄為準。
這是整片目視接受，沒有新增逐點XY／可見性GT或校準分數。
**Phase2自動可靠性仍NOT PASSED**，未進Phase3。
[結果](ohtani_shared_skeleton_rollout_20261023.md)、[版本化證據](dataset_selections/ohtani_shared_skeleton_rollout_20261023.json)。

## 前段：共用骨架標準採用，山本五片完成

HSU在新結果交付後再次確認這是目前最成功的方法，授權後續投手沿用。
後續新骨架固定使用本共用流程，每片確認初始投手；確認原話與來源另存獨立方法授權紀錄。

HSU已完整觀看大谷`supplement_002`的321格新overlay，確認沒有追到其他人、關節整體對位正確，
並授權山本與後續投手沿用。新骨架共同入口已提供：`prepare-skeleton`準備首格編號框，
人工選定投手後，以`extract-skeleton`連續追蹤人物框並輸出RTMPose原生17點。
首格不重複偵測，失去唯一連結後保留missing；固定政策及模型保持，不按投手姓名調參。

HSU確認山本001首格2號、其餘1號；五片各跑一次，影格數87/175/115/114/101，合計592格。
首格detector5次＋其餘587次，pose 592次；
整格missing 0、幾何track break 0。003仍是歷史對照，啟用素材維持001／002／004／005。
已檢查五片新舊骨架比較圖，完整新overlay可由下方入口觀看；山本新結果的全片人工覆核仍待進行。
既有003的1,205個可見人工XY同點平均誤差 22.21→10.11px；
87–104歷史重大錯位段 76.90→10.50px，逐關節差異與缺值另列，沒有新增GT或新驗收門檻。

完整suite **1139 passed／0 failed／0 errors／2 skipped**（1141項，98.391秒）。
正式山本五球舊E2E提示仍2／0／19／5／3；727個保護來源SHA不變。
Git另保存5份HSU初始投手選擇，原始seed不改寫。
新入口保留17點原生score，沒有Z／visibility／presence則為null；不能冒充舊33點特徵／gate資料。
舊核心、門檻、raw、人工GT及Phase1素材保持；未做Phase3。

**骨架方法 = ADOPTED；Phase2自動可靠性仍NOT PASSED。**
已完成共用骨架接入及本次五片輸出；仍待山本新overlay的人工檢查，以及新模型可靠性／原生特徵的後續工作。
採用一支人工接受的結果與共同方法，不等於所有未來關節已量化通過。
本機：`analysis_results/phase2_yamamoto_seeded_skeleton_20261023_01/review_all.html`。
[結果](standard_skeleton_rollout_20261023.md)、[操作流程](standard_skeleton_workflow.md)、
[版本化證據](dataset_selections/standard_skeleton_rollout_20261023.json)。本輪commit／push後停止。

## 前段：106格續跑完成，原生座標321／321

使用者續行後，已完成同一球第215–320格106次pose；前215份prediction逐值不變。
兩段合計319次新pose＋193／194兩格cache＝321格，整格missing106→0。
沿用已保存321格框關聯，本次0detector／0tracking replay，原claim與中斷輸出全保留。
新增不可變逐事件進度檔，108筆均完成，不覆寫舊snapshot；本次無I/O中斷或模型重試。

實看25組原片／舊／新對照，準備段舊手臂混入打者的改善保留，續跑交界／尾段骨架在投手附近。
這是代理抽樣，沒有新人工GT；局部精度及遮擋肘／腕仍未校準，不能以有座標宣告可靠。
完整suite **1126 passed／0 failed／0 errors／2 skipped**（1128項，82.719秒，新增11項）。
正式山本五球E2E提示仍2／0／19／5／3；672保護檔案SHA不變、106份新binary核對。
**本次補完 = COMPLETED；尚未正式採用，Phase2自動可靠性仍NOT PASSED。**
輸出：`analysis_results/phase2_seeded_resume_native_20261023_01/`，先開`review_all.html`。
[結果與保存證據](phase2_seeded_resume_results_20261023.md)、[版本化數字](dataset_selections/ohtani_seeded_resume_results_20261023.json)。
本輪完成commit／push後停止，不擴跑其他球、加新標註、改既有驗收或進Phase3。

## 前段：人工初始化追蹤部分結果已保存，I/O中斷後停止

HSU已核准[單球方案](phase2_seeded_native_track_plan_20261021.md)，指定第0格1號框。
新增獨立native關聯／cache／producer與CLI；321格關聯只跑一次，1seeded＋320linked、無幾何break。
0新detector、213新pose、193／194完整幾何相同重用，共215格骨架；剩餘106格未執行。
Windows在214格後替換執行紀錄失敗，錯誤處理又遇暫存檔存在，依方案不重試。
保留原receipt／tmp、partial／binary／journal／claim；另存中斷說明，不改原紀錄為成功。
匯出完整321格overlay，215–320標missing（執行中斷，並非追蹤／遮擋結論）。

實看22組原片／舊／新對照，準備段舊手臂線回到投手附近；未新增GT或宣稱全片可靠。
完整suite **1115 passed／0 failed／0 errors／2 skipped**（1117項，81.922秒，新增24項）。
正式山本五球E2E提示仍2／0／19／5／3；615保護檔案、8中斷原artifact SHA不變，213份binary核對。
完整推論未完成，**本輪未正式採用，Phase2仍NOT PASSED**；既有核心／門檻／raw／GT保持。
輸出：`analysis_results/phase2_seeded_track_native_20261021_01/`，先開`review_all.html`。
[結果與已知問題](phase2_seeded_native_track_results_20261021.md)、[版本化數字](dataset_selections/ohtani_seeded_track_results_20261021.json)。
本輪保存並停止；沒有claim reset、補跑剩餘106格、政策調整、擴跑或Phase3。

## 最新：人物框單球修正完成，政策不採用

HSU已核准[單球方案](phase2_person_box_native_plan_20261021.md)，新人物偵測模型與既有RTMPose接點已完成。
第2球321格只跑一次：detector321次，pose2次（193／194格），319格因兩框都合格而missing。
原native有座標321格→2格，最長missing193格；這不是可靠性改善，**本政策NOT ADOPTED**。
實看22組原片／舊／新對照：人物框分別包圍投手與打者，但框中心條件仍無法排除打者。
不調整ROI／分數或追加小規則；Phase2仍NOT PASSED，沒有新GT、正式提升或擴跑。

新增36項無模型測試；完整suite **1091 passed／0 failed／0 errors／2 skipped**（1093項，83.812秒）。
正式山本五球E2E提示仍2／0／19／5／3；541個保護檔案SHA不變，323份binary payload吻合。
正式核心／selector／gate保持；native僅增加當格bbox、嚴格not_run與overlay狀態。
輸出：`analysis_results/phase2_person_box_native_20261021_01/`，先看`review_all.html`。
[結果／停止決定](phase2_person_box_native_results_20261021.md)、[使用說明](phase2_person_box_native_usage.md)。
本輪已完成並停止，不換模型、重跑、擴大素材或進Phase3。

## 前段：可選 live RTMPose 入口與五球一次性交付完成

HSU已核准並完成新MP4入口；沿用既有權重／隔離環境、已確認的固定crop。
五球335／321／369／338／321格各推論一次，共1684次，0執行失敗；
輸出原生17點、完整SimCC、逐格journal及五支H264 overlay。正式MediaPipe預設與核心／門檻保持。

實看90張overlay取樣與9組原片／舊／新對照：部分舊錯例回到投手附近，
但新後端第2球準備段、第5球第128格仍混合／錯位；座標齊全不代表可靠。
新結果未校準、accuracy未量測、usable_for_analysis=null；五球仍候選，沒有新人工GT。
**工程接入完成，Phase2自動可靠性仍NOT PASSED。**

完整suite **1055 passed／0 failed／0 errors／2 skipped**（1057項，新增39項，64.453秒）；
正式山本五球E2E提示仍2／0／19／5／3，475保護檔案SHA不變。
輸出：`analysis_results/phase2_ohtani_live_native_20261020_01/`，先看`review_all.html`。
[結果／停止狀態](phase2_live_native_pose_results_20261021.md)、[使用方式](phase2_live_native_pose_usage.md)。
本輪已完成並停止，沒有自行開始新推論、校準、正式模型替換或Phase3。

## 前段：原因分解完成，提出可選live後端方案

只讀新補片已保存資料：85個未選中格皆無eligible候選；14格沒有模型候選，
其餘71格有輸出但被原ROI／投影尺度／confidence拒絕，不能統稱完全漏偵測。
p02第159／245、p05第251格也沒有其他eligible骨架可直接換上。
前導膝起始低visibility段p02／p03／p05分別81／107／82格，不能由模型分數斷言真人被遮住。

[原因分解](phase2_ohtani_supplement_diagnosis_20261020.md)；
[可選live RTMPose最小實作方案](phase2_live_native_pose_plan_20261020.md)在該checkpoint備妥，後續已核准並完成，見上節。
原因分解當時的RTMPose介面僅讀封存；該checkpoint未改程式或推論，沒有重跑suite或進Phase3。
方案限定現有權重／隔離環境、新補片1684格各一次、原生17點與五支overlay，正式核心及門檻保持。

## 前段：大谷新補片5球分析完成，仍有追蹤與前導膝限制

HSU已確認新來源五球軀幹框與完整動作crop，五球各跑一次，0執行異常。
合計選中1599/1684格（94.95%）；最長gap9／13／5／12／2格，
肘角raw coverage59.10／59.19／75.34／57.40／63.86%，全部超過原50%條件。
仍5 degraded、0通過原pose gate：p01／p04因長缺口，p02另有pose<90%與前導膝角不足，
p03／p05前導膝角raw也<80%；門檻保持。

實查五球90張overlay取樣與6組警示原片對照；p02第159／245格有錯位／混合，
p05第251格混合捕手附近上身與投手下身，原警示保留，不宣稱追蹤已可靠。
五球仍candidate，沒有新人工逐格GT、正式提升／替換或Phase3。
305個保護檔案SHA不變；五支H264 overlay全解碼1684格。

輸出：`analysis_results/phase2_ohtani_supplement_20261020_01/`，先看`review_all.html`。
[逐球結果](phase2_ohtani_supplement_results_20261020.md)、[版本化數字](dataset_selections/ohtani_supplement_analysis_20261020.json)。
本輪無產品／測試程式變更，未重跑suite；最近同版紀錄1016 passed／0 failed／2 skipped。
固定素材試用完成，Phase2自動可靠性仍NOT PASSED；下一步應針對混合骨架與關節漏偵測提出有限修正方案。

## 前段：大谷新補片5球匯入與人工輸入覆核完成

只處理指定批次`20261020T073530Z_6gyr6IC2e0Q`：成功5、拒收0、衝突0；重跑新增0／跳過5。
五球1280×720、60000/1001 FPS，完整解碼335／321／369／338／321格，共1684格；
逐格分數時間最大偏差每球0.000666667ms。SQLite2批13球→3批18球，重跑球數不變。
五球均candidate；HSU已在本對話逐球確認補片p01–p05的七項輸入條件，
五球共35項已轉錄pass，輸入覆核**5/5完成**。這是輸入覆核，不是逐格關節GT；尚未執行分析或提升／替換正式素材。
交付區14檔SHA／mtime及33個既有review／input SHA不變；來源排除紀錄6顆重疊較多、3顆不完整／無投球保留。

輸出：`analysis_results/phase2_ohtani_supplement_intake_20261020_01/`，
`review_all.html`提供五球原片與清單。下一步設定這批來源的投手範圍，再沿用現有模型與門檻各分析一次；本輪尚未開始。
本輪無產品碼變更，不重跑完整suite、不自動分析；Phase2自動可靠性仍NOT PASSED。

## 前段：23格缺失復原未解決主要限制，未接入正式流程

使用者要求繼續修正後，完成003／004資料鏈查核及004／005共23個原missing格的同模型獨立重新偵測。
003／004肘角缺失中，97.19%／95.40%涉及右腕低visibility；時間、側別、座標與原gate計算沒有發現bug。
23格重新偵測的原selector重播僅多找回5格，最長gap仍3／13，沒有解除原失敗原因。
因此不接入正式capture、不改正式數字、不追加crop／門檻搜尋；來源raw與GT保留。
正式結果仍001／002 pose gate通過，003／004／005 degraded，Phase2自動可靠性仍NOT PASSED。

輸出：`analysis_results/phase2_ohtani_recovery_20261020_01/`；
[處理結果與停止決定](phase2_ohtani_remaining_limits_20261020.md)、[同投手替代素材需求](phase2_ohtani_replacement_input_needs_20261020.md)。
本輪無產品／測試碼變更，未重跑suite；同版最近結果1016 passed／0 failed／2 skipped。
使用者已明確選定「先補較清楚的大谷素材」。本次目標新增至少3顆不同完整投球，依
[明確供片需求](phase2_ohtani_replacement_input_needs_20261020.md)及contract v2交付。
當時索引只有已分析的5球批次；其後新交付的5球候選匯入與人工輸入覆核狀態見上節。
001／002與全部歷史結果保留；可選live後端不在本次路線，未開始新模型或Phase3。

## 前段：大谷五球固定範圍試用完成，兩球通過 pose gate

001–004各推論一次、005沿用前次，產品程式／模型／門檻與GT不變。
相較全畫面＋軀幹限制，五球選中1448→1842/1873，missing425→31；
最長gap依序1／1／1／3／13，肘角raw coverage59.12／62.58／41.00／41.71／59.49%。
001、002品質success但仍needs_event_review；003／004肘角不足，004另有3格gap，005保留13格收尾缺口。
001自動input quality仍因followthrough_unverified而degraded，002為accepted，未自動升格素材。

實際檢查57格前後overlay（114張），原錯人／missing例子有改善；局部關節準確度仍有限，未新增人工GT。
新四片overlay全解碼，504保護檔案SHA不變；五球觀看入口在
`analysis_results/phase2_ohtani_crop_cohort_20261019_01/before_after.html`。
本輪只改設定／結果文件，**未重跑完整suite**；同版程式最近紀錄仍1016 passed／0 failed／2 skipped。
已完成本輪固定試用；Phase2自動可靠性仍NOT PASSED，未進Phase3，不追加裁切大小搜尋。

## 前段：大谷第5球有實際主體改善

使用者同意單球完整動作範圍輸入。新增可選 `input_crop`，保存 crop-native 候選及轉回原圖的座標；
未指定時維持舊流程。模型、selector、gate／門檻與人工GT保持。
同一球僅跑一次：位置限制版215/353→裁切版338/353（95.75%），missing138→15，最長gap54→13；
肘角raw coverage36.83%→59.49%。固定14格實際對照，原裁判／打者例子回到投手，仍有局部關節限制。
196–208格缺失未補，依原gate仍degraded；沒有宣告Phase2通過。

新增17項測試；完整suite **1016 passed、0 failed、0 errors、2 skipped**（1018項，82.720秒）。
正式山本五球E2E提示仍2／0／19／5／3，160個保護來源／標註／舊輸出SHA不變。
輸出：`analysis_results/phase2_ohtani_p05_crop_20261019_01/`，包含可直接看的 `before_after.html`。
本輪停在單球交付；下一步才是其餘四球的固定範圍試用，不做倍率搜尋或Phase3。

## 前段：可選投手範圍修正已交付，部分錯人改善

使用者已核准有限selector／capture修改並確認五球橘框。新增可選`subject_roi`：
左右肩／髖原點必須在操作範圍內，手腳可伸出；無匹配候選就missing。無設定時維持原預設。
模型仍看原完整畫面，既有信心與品質門檻、插值／平滑不變；所有模型候選另存逐格側檔。

大谷五球各重跑一次：0執行異常、5 degraded。原第2球177／266格錯人改missing；第5球多個抽樣改選投手，
但2／5仍有框內軀幹搭配跨人手臂。選中格數1677→1448，missing196→425；不可把減少數量當準確率改善。
完整suite **999 passed、0 failed、0 errors、2 skipped**（1001項，新增32項，含正式五球E2E），89.641秒。
原山本major提示仍2／0／19／5／3。候選保存核對0錯誤：1873格、2801副候選／92433點，47784選中raw點逐值相等。

輸出：`analysis_results/phase2_ohtani_subject_lock_20261019_01/`；先看`START_HERE.md`。
本輪已完成並停止，未改成全自動辨識或正式reference；Phase2自動可靠性仍NOT PASSED。
詳細數字、實際overlay抽樣與使用方式見[結果報告](phase2_pitcher_lock_results_20261019.md)。

## 前段：大谷翔平五球試用完成，五球 degraded

使用者已選定大谷翔平的一批五球。後續山本工作集合只含 `001`、`002`、`004`、`005`，
四對工作副本已建立於 `input/yoshinobu_yamamoto/phase2_active_20261019/`。
`003` 原影片與全部人工／模型證據保留，退出新試用集合；原五球評估分母與 NOT PASSED 結論不變。

本次只處理交付索引中的 `20261010T110737Z_RObvkuHpkSo`。HSU 已確認五球所有七項輸入需求（35項），
既有 MediaPipe 流程各跑一次，五球均完成輸出、0 執行異常；依原品質 gate 全為 degraded。
不重開已結束的警示試驗，不新增逐格 GT，不進 Phase 3。
當前進度與停止條件見[本批工作紀錄](phase2_next_dataset_20261019.md)。

大谷五球已成功匯入、0 拒收，重跑新增 0／跳過 5；人工輸入覆核 5/5 完成，未升為正式 reference。
1,873 格已完成分析與 overlay 全解碼；實際檢查每球 14 格 source／overlay 圖（共70格）。
有效 pose 比例依序 91.99／92.02／94.08／84.15／85.55%；肘角raw coverage 59.12／56.44／36.49／38.78／78.19%。
**重要限制：第2球部分抽樣轉到打者，第5球多處骨架落在裁判／打者；高coverage不能當成抓對投手。**
五球均有超過2格pose gap，另有膝角coverage不足／肘角coverage不足；詳見結果報告。
已交付本批結果後停止；下一個具體問題是主體選取／跨人骨架，尚未修改正式核心或開始新的修復試驗。
本輪 handoff 測試 **73 passed、0 failed、2 skipped**（75 項，含新增 6 項）。
上述為匯入 checkpoint 測試；本次只準備素材並實跑，無產品程式變更，未重跑全suite。
分析輸出：`analysis_results/phase2_ohtani_pilot_20261019_01/`，先看 `START_HERE.md`。
候選與人工輸入覆核紀錄仍在 `analysis_results/phase2_ohtani_intake_20261019_01/` 與各候選 `review.json`。

## 前段：原生17／33點接入第一版完成

使用者核准「第一版接入實作」後，已在`codex/phase2-native-pose-interface`完成獨立原生contract、
封存來源adapter、資料保存、五支RTMPose overlay及003十二關節比較；每後端完整592格。
沒有padding33或fake visibility／presence／Z，原生score保留；新路徑未校準、不套用原gate。
原MediaPipe99個missing欄位完整保留；新RTMPose推論／tracker／校準／標註皆0。
五支overlay已全解碼驗證，並實際檢查每片6個sample frame的繪圖／對齊，不新增人工GT。

45項新測試；完整suite **961 passed、0 failed、0 errors、2 skipped**（963項，76.699秒，含正式五球E2E）。
原重大提示維持2／0／19／5／3；467保護來源與62上游SHA不變。
獨立核對29,600個原生欄位、592份SimCC及003的1,380人工列，座標／score最大差異0。
原core、正式MediaPipe預設、門檻、raw與GT維持；8顆候選未分析或升格。
輸出：`analysis_results/phase2_native_interface_20261018_01/`。

工程接入PASSED，不代表原錯點接受問題已修好；Phase2自動可靠性仍NOT PASSED。
已依核准範圍收尾，不開始live RTMPose、正式模型替換、gate校準或Phase3。

## 前段：原生後端介面方案（後續已核准並實作）

使用者確認「允許規劃後端介面改動」後，已完成接入與驗收方案；這是規劃授權，尚未實作。
建議第一版只接已封存五球的MediaPipe33／RTMPose17資料，新增原生contract、來源adapter、
獨立overlay與比較報告。正式MediaPipe、33點舊流程、selector、gate及人工GT保持。
新模型推論／校準／標註皆0；不padding33或把native score當visibility／presence。
介面接入驗收與Phase2自動可靠性分開；本版完成也不會自動讓Phase2 PASSED。
最小版不需修改既有正式核心；live RTMPose及正式模型替換不在第一版範圍。
本次只修改文件，未重跑測試；最近完整suite仍916 passed／0 failed／2 skipped。
等待使用者確認方案後才實作，未進Phase3。

## 前段：十二關節與漏報原因核對完成

只讀既有輸出完成003全部115格×12關節的對照，沒有重開已拒絕訊號或再跑RTMPose。
十二關節全片平均XY誤差均下降，但左髖67/114格、右髖72/114格退步。
原major hold以外，左髖平均9.1535→13.3563px、右髖7.4754→11.7197px；不能宣稱全面改善。
肘84個漏報中81個有可量測訊號，腕68個中59個有訊號；主要不是都缺座標或都被遮擋。
十個既定界線的訓練來源已追查，沒有重校準、刪可靠列或改用分位數。

1,380列／十二關節統計獨立重算一致；1,205可見／173不可觀測／2不確定維持。
該輪完整suite為**916 passed、0 failed、0 errors、2 skipped**（918項，60.560秒，含正式五球E2E）。
原trial決策、正式core／gate／raw／GT及8顆pending候選保持；Phase2仍NOT PASSED，未進Phase3。
輸出：`analysis_results/phase2_rtmpose_coordinate_diagnosis_20261017_01/`。
若下一段要使用原生17點座標，需先確認新的後端／contract工作範圍，不能偽裝成現行33點輸出。

## 前段：RTMPose原生回應單次驗證完成，不採用

已完成使用者核准的隔離相容性、五球592格原生SimCC量測、整片五折及獨立核對。
相容性guard誤拒ONNX符號維度已在推論前修正並另存凍結；實際17點shape仍嚴格驗證。
肘TP/FN/FP **0/84/4**、腕 **3/68/1**；gate通過錯點只抓回0／3，
未達固定採用條件，依規則停止此訊號，不接正式流程或追加調參。

003可見XY同集合：肘平均27.7461→7.3101px，腕26.6556→16.8405px。
這是單片座標的局部改善；自動識別原錯點仍失敗，其他四片精確誤差保持null。
003/104及[可見性來源差異](phase2_visibility_gap_audit_20261016.md)保留，沒有修改人工GT。

該輪完整suite：**916 passed、0 failed、0 errors、2 skipped**（918項，54.701秒，含正式五球E2E）。
34項新合成測試；467目前保護來源及62上游SHA不變。
正式MediaPipe／pose／tracking／gate／raw／GT與五球保持；8交付候選仍pending、未分析。
輸出：`analysis_results/phase2_rtmpose_response_20261016_01/`。
**Phase2 evaluation已完成；自動可靠性仍NOT PASSED。** 本輪到此停止，未進Phase3。

## 前輪：Heavy新資訊單次驗證已完成，不採用

使用者要求「繼續修正直到phase2通過」後，已按[固定範圍](phase2_new_information_proposal_20261016.md)
完成五球592格單次MediaPipe Heavy離線量測與整片五折；沒有更換正式模型。
肘TP/FN/FP **2/82/1**、腕 **2/69/1**，皆未達事先規則。
原gate通過錯點只抓回1／2，同時各提示1個好點，少於原sample-maximum的7／8。
003/104仍漏報；新資訊不足以讓Phase2通過，依規則停止本輪，不追加界線或模型搜尋。

該輪完整suite：**882 passed、0 failed、0 errors、2 skipped**（884項，含正式五球E2E）。
436保護來源及62上游SHA維持；原13特徵分類器、raw、GT、core與8顆候選保持。
新輸出：`analysis_results/phase2_heavy_information_20261016_01/`。
歷史提案保留原SHA；核准與實際執行另存manifest，不再待核准。

## 已交付

- 正式五球592格baseline、5/5人工定性覆核、003完整人工XY及品質／追蹤評估。
- 第一步：分析輸出新增重大錯位覆核提示，維持major TP20/FN1/FP9；003/104仍為已知漏報。
- 第二步：固定13特徵＋9missing indicators、L2邏輯迴歸、整片五折一次驗證；10模型均正常收斂，未調參或重FIT。
- 第一階段提示繼續提供；第二步分類器只保存離線結果，不接正式流程。

## 前輪13特徵分類器決策：兩關節皆不採用

肘TP/FN/FP **13/71/13**，腕 **20/51/24**。
肘未達TP≥17／FP≤1，改善也未分布兩支非003；腕未達TP≥27／FP≤1／非003TP≥23。
依核准規則停止調整這組訊號，缺口記為 **需要更好的影像或模型資訊**。

在原gate已通過的點中，新提示抓回肘13／腕16錯點，同時額外提示肘9／腕21好點。
原gate支持中未被新提示標出的數目為453/477、309/350；人工可靠保留376、245。
這是覆核負擔試算，原資料、座標與可用狀態未被修改。

## 前輪13特徵分類器驗證與保存

- **842 passed、0 failed、0 errors、2 skipped**；844項／56.411秒／exit0，含正式五球E2E。
- 55項新增合成測試；2skip為Windows符號連結能力。
- 獨立核對1184特徵列、15392值、10模型、1168有效OOF分數與3522筆screen計數。
- FEATURE讀GT0、APPLY讀人工檔0，每fold FIT只讀另外4片GT。
- 380目前保護來源及62上游SHA維持；原pose/tracking、gate、raw、GT、正式五球與第一步證據保留。
- 8交付候選仍candidate/pending，未分析／升格。
- 前輪輸出：`analysis_results/phase2_joint_quality_classifier_20261016_01/`。

## 尚未通過與停止點

自動提示仍會漏掉已知關節錯位，003/104也仍未修復；無提示不能當成可靠。
依既有Phase2要求維持NOT PASSED，沒有新增零錯誤、更多標註或新資料集的收尾條件。
本次兩步工作及後續核准的單次Heavy試驗均已收尾，沒有降低門檻或冒稱通過。
不再調整這些訊號或追加小規則，未進Phase3。
