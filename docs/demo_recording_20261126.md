# 期末demo錄影（11/26，含練習建議）

[觀看 demo.mp4](../analysis_results/demo_recording_20261126_01/demo.mp4)：4分00秒，H.264、1440×900、25 FPS，無音訊，25,895,601 bytes，SHA-256 `4f23ce124b635cde6cd0fb71db2310979e98a00b2af0de9117bb96b0006789a8`。FFmpeg完整解碼無錯誤。取代[11/24版](demo_recording_20261124.md)作為備案錄影；`start_demo.cmd /backup`播放這支。

錄製方式與11/24相同：獨立背景Chrome只錄本機網頁，全片為已保存結果回放；錄影瀏覽器擋下所有上傳，錄影前後工作清單相同（34筆）。字幕與字卡只加在錄影瀏覽器頁面上。

## 與11/24版的差別

每位投手在同步對照之後，多一段「自選時刻的練習建議」：

| 投手（範本 Tyler Glasnow） | 時刻 | 前導膝角 | 建議卡 |
|---|---|---|---|
| Paul Skenes（大聯盟，Q07） | 第73組（本次第82格・範本第32格，兩人跨步落地） | 你123.5°；範本3球145–150° | 你的前腳膝蓋比範本彎得更多約22°。可以試試看：這個時刻前腳撐得更穩、更直一點，對照範本畫面練習。 |
| Logan Starnes（高中） | 第141組（本次第140格・範本第61格） | 你139.2°；範本3球156–177° | 你的前腳膝蓋比範本彎得更多約17°。（同上練習方向） |
| Logan Starnes（高中） | 第151組（本次第150格・範本第71格） | 你177.8°；範本3球175–180° | 在範本的正常範圍內。 |

投球側肘角各卡只顯示數字與範本範圍，比較句固定為「從後方拍攝時，肘角容易因手臂朝向鏡頭而失真，僅供參考。」（11/26使用者決定，見[設計](superpowers/specs/2026-11-26-pick-a-moment-suggestions-design.md)6.1節）。

## 重錄

```powershell
node analysis_results\demo_recording_20261126_01\record_demo.cjs http://127.0.0.1:<port> <輸出資料夾>
```

先以`scripts\start_local_app.cmd /reuse-qualified /four-thread-detector /no-browser`啟動並記下port。輸出`demo_raw.webm`與`recording_receipt.json`（含前後工作清單比對與三張建議卡全文），再用FFmpeg轉成H.264 MP4。影片只存本機`analysis_results/`，不進Git。
