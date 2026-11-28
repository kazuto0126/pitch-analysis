# 期末demo錄影（11/28，大字版）

[觀看 demo.mp4](../analysis_results/demo_recording_20261128_01/demo.mp4)：4分09秒，H.264、1440×900、25 FPS，無音訊，30,104,837 bytes，SHA-256 `55ddcf001ea1d16b0e230064ffad837a5231a10a21ad831099c70758c05c853a`。FFmpeg完整解碼無錯誤。取代[11/27版](demo_recording_20261127.md)作為備案錄影；`start_demo.cmd /backup`播放這支。

內容與11/27版相同（Skenes／Starnes，範本Glasnow，第73、141、151組練習建議，片尾捲到「使用限制與說明」），差別只有字體再放大：最小17px、標題最大39px。

錄製方式同前：獨立背景Chrome只錄本機網頁，全片為已保存結果回放；擋下所有上傳，錄影前後工作清單相同。重錄：

```powershell
node analysis_results\demo_recording_20261128_01\record_demo.cjs http://127.0.0.1:<port> <輸出資料夾>
```

影片只存本機`analysis_results/`，不進Git。
