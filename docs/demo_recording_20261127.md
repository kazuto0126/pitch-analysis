# 期末demo錄影（11/27，新版面）

[觀看 demo.mp4](../analysis_results/demo_recording_20261127_01/demo.mp4)：4分09秒，H.264、1440×900、25 FPS，無音訊，29,398,143 bytes，SHA-256 `e920860e6c650b826433b9b3a752ebeb25b5dc4f368af7d536021556b30cd9e2`。FFmpeg完整解碼無錯誤。取代[11/26版](demo_recording_20261126.md)作為備案錄影；`start_demo.cmd /backup`播放這支。

內容與11/26版相同（大聯盟投手Paul Skenes、高中選手Logan Starnes，範本Tyler Glasnow；第73、141、151組的練習建議），差別是使用11/27新版面：

- 字體全面加大（最小14px）。
- 頁首限制框、角度說明、建議卡內說明等免責內容移到頁面最下方「使用限制與說明」；建議卡肘角一列改為短句。
- 片尾多一段捲到「使用限制與說明」區塊。

錄製方式同前：獨立背景Chrome只錄本機網頁，全片為已保存結果回放；錄影瀏覽器擋下所有上傳，錄影前後工作清單相同。重錄：

```powershell
node analysis_results\demo_recording_20261127_01\record_demo.cjs http://127.0.0.1:<port> <輸出資料夾>
```

影片只存本機`analysis_results/`，不進Git。
