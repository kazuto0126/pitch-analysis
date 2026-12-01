# 同投手、不在資料庫的球：逐球測試（12/1–12/2）

## 目的

檢查上傳參考庫六位投手「沒放進參考庫」的另一球時，最接近的是否是本人，以及結果是否明確。明確的定義是：第一名和第二名的各球範圍不重疊。

## 做法

- 測試對象：供片資料夾`D:\project\pitch-video-handoff\`（唯讀）中，SHA-256不在`native-six-pitchers-v1-20261106`參考版本內的球。
  - Snell、Skubal已沒有這種球，改用登錄後被排除（`excluded`）、不參與比較的球（Snell p03、Skubal p01、p03）。
- 上傳方式：qualified本機服務（`start_local_app.cmd /reuse-qualified /four-thread-detector`），透過實際網頁逐支上傳，一次一支。
- 閾值與模型都沒有調整。

## 結果（20球）

| 投手 | 球 | 結果 |
|---|---|---|
| 山本由伸 | p07 | ✅ 本人第一 0.241（範圍0.161–0.286）；第二 Glasnow 0.275（0.256–0.288）。**範圍重疊，不明確** |
| 山本由伸 | p02、p03、p04、p05、p06、p08 | 停下：前景人物不唯一（多人入鏡） |
| 大谷翔平 | p01、p05 | 停下：分不出投球側 |
| 大谷翔平 | p02、p03、p04 | 停下：前景人物不唯一 |
| Tyler Glasnow | p01、p02、p04 | 停下：片尾追蹤中斷 |
| Clayton Kershaw | p06 | ✅ 本人第一 0.171（0.113–0.217）；第二 Snell 0.313（0.276–0.459）。**範圍不重疊，明確** |
| Blake Snell | p03（被排除）、p06 | 停下：多段身體活動 |
| Tarik Skubal | p01（被排除）、p03（被排除） | 停下：多段身體活動 |

每支處理約1.5–4分鐘（89–238秒）。

## 解讀

- 比出結果的2球，最接近的都是本人；沒有一球給出錯誤排名。
- 通過率只有2/20。卡住的原因多和同一段影片有關，例如轉播鏡頭有打者或捕手入鏡、片段含多次動作、追蹤在片尾中斷。參考庫的球是人工選定投手、檢查後才收錄；上傳流程全自動，條件較嚴。
- 這不是正式驗收；MVP仍是NOT_EVALUATED。

## 檔案

`analysis_results/same_pitcher_test_20261202/`（不進Git）：

- `same_pitcher_test.mp4`：逐球回放錄影，4分47秒，1440×900，H.264，6,728,783 bytes，SHA-256 `19d36d5f08d4daf27ae4fdb54b932b278c07c1154c4be6ed8ce2886f018e3888`。錄影期間擋下所有上傳，錄影前後工作清單相同。
- `same_pitcher_results.json`：每球的job_id、停下原因、距離與各球範圍。
- `same_pitcher_upload.cjs`：上傳腳本。
- `record_same_pitcher.cjs`：錄影腳本。
- `recording_receipt.json`：錄影紀錄。

重錄：

```powershell
node analysis_results\same_pitcher_test_20261202\record_same_pitcher.cjs http://127.0.0.1:<port> analysis_results\same_pitcher_test_20261202\same_pitcher_results.json <輸出資料夾>
```
