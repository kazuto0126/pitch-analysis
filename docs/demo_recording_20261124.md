# 期末demo錄影（11/24）

[觀看 demo.mp4](../analysis_results/demo_recording_20261124_01/demo.mp4)：3分18秒，H.264、1440×900、25 FPS，無音訊，21,982,966 bytes，SHA-256 `a702a2de59a4101525dd8f057dc592c7143fa97a83110fd2fe82bb49c6cae91d`。FFmpeg完整解碼無錯誤。

用獨立的背景Chrome錄本機網頁，不錄桌面。全片是**已保存結果回放**：錄影瀏覽器擋下所有上傳，錄影前後工作清單相同（34筆），沒有新增分析。片中的說明字卡與字幕只加在錄影瀏覽器頁面上，產品程式沒有修改。

## 兩支示範影片

| 示範 | 投手 | 影片 | 保存工作 | 範本 Tyler Glasnow |
|---|---|---|---|---|
| 一：大聯盟投手 | Paul Skenes（右投） | MLB轉播，2026-07-19海盜對守護者；不在六人參考庫內（11/7批次Q07） | `7fefc267cbab4d668f6f082b4822212f` | 工程距離0.3989；參考球`glasnow_g05`，179組配對 |
| 二：高中選手 | Logan Starnes（右投） | 2026 Area Code Games選拔牛棚，固定鏡頭；片中字幕標示2028屆 Dripping Springs | `adf06f15da674ebca90f0d9229e0bfbf` | 工程距離0.2326；參考球`glasnow_g08`，352組配對 |

兩人都是右投，所以選同一位範本，方便對照。Glasnow正好是兩支影片同側三人中工程距離最小的。Starnes的數字較小只表示這個方法量到的二維軌跡差較小，**不代表動作比較好**。

## 片段順序

1. 0:00 開頭字卡與首頁：上傳一支後方單球MP4，其餘自動。
2. 約0:20 示範一：開啟Skenes → 原片與骨架同步播放 → 同側三人比較表與Glasnow六組分項 → 自選範本Glasnow → 同步動作對照從第46組慢放到出手後，再示範上一組／下一組與角度表。
3. 約1:40 示範二：Starnes，同樣流程，從第121組慢放到出手。
4. 約3:00 輸入檢查：把`.txt`拖進上傳框，頁面提示「請選擇 MP4 影片。」，開始按鈕停用。
5. 結尾字卡：參考庫每人3–4球、二維投影、逐點可靠性未驗證；不是好壞或相似度百分比。

## 重錄

先用`scripts\start_local_app.cmd /reuse-qualified /four-thread-detector /no-browser`啟動，記下網址的port，再執行：

```powershell
node analysis_results\demo_recording_20261124_01\record_demo.cjs http://127.0.0.1:<port> <輸出資料夾>
```

腳本沿用`analysis_results/operation_demo_20261119_01/recorder_tool/`的Playwright與本機Chrome。輸出`demo_raw.webm`與`recording_receipt.json`（含前後工作清單比對、比較表與角度讀值），再用FFmpeg轉成H.264 MP4。

影片與錄影原檔只存本機`analysis_results/`，不進Git。
