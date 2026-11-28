# 期末demo錄影（11/28定稿版）

[觀看 demo.mp4](../analysis_results/demo_recording_20261128_02/demo.mp4)：4分26秒，H.264、1440×900、25 FPS，無音訊，31,876,490 bytes，SHA-256 `3fde4180aefe7efd7a1240b5dad40fc0d7242178da60c7d34fe434a8b9e62e9c`。FFmpeg完整解碼無錯誤。取代先前各版作為備案錄影；`start_demo.cmd /backup`播放這支。

包含至11/28的所有介面：

- 首頁三步驟導引（開場字幕指出）。
- 比較表「各球範圍」欄（字幕說明範圍重疊代表差距不明確）。
- demo工作以「★ Paul Skenes（大聯盟，Q07）」「★ Logan Starnes（高中選手）」排在清單最前。
- 範本Tyler Glasnow；第73、141、151組的練習建議（只有前導膝角給方向）。
- 大字版面（最小17px），片尾捲到「使用限制與說明」。

錄製方式同前：獨立背景Chrome只錄本機網頁，全片為已保存結果回放；擋下所有上傳，錄影前後工作清單相同。重錄：

```powershell
node analysis_results\demo_recording_20261128_02\record_demo.cjs http://127.0.0.1:<port> <輸出資料夾>
```

影片只存本機`analysis_results/`，不進Git。
