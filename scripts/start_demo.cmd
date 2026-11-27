@echo off
chcp 65001 >nul
setlocal
rem 期末 demo 一鍵啟動：檢查已保存工作 → 準備拒絕示範檔 → 正式模式啟動本機介面
pushd "%~dp0.." || exit /b 1
set "jobs=analysis_results\local_app\jobs"
set "backup=analysis_results\demo_recording_20261127_01\demo.mp4"
set "sample=analysis_results\demo_recording_20261127_01\not_a_video.txt"
set "mode=start"
if /i "%~1"=="/check" set "mode=check"
if /i "%~1"=="/backup" set "mode=backup"
if not "%~1"=="" if "%mode%"=="start" goto usage

echo.
echo ===== 期末 demo 檢查 =====
set "missing=0"
call :job Q12 8eff8458e6dc4cc0a2de5a4e3b2eff96 "左投轉播（Kershaw 本人）"
call :job Q07 7fefc267cbab4d668f6f082b4822212f "右投轉播（Paul Skenes）"
call :job Q02 66961ac9741a441a8f4891960914376c "左投牛棚"
call :job Q04 10bf0af6263a424ca39b3989b24864b2 "右投牛棚"
call :job Starnes adf06f15da674ebca90f0d9229e0bfbf "高中選手 Logan Starnes"
if exist "%backup%" (
    echo [OK] 備案錄影
) else (
    echo [缺] 備案錄影：%backup%
    set "missing=1"
)
if "%missing%"=="1" echo 有缺少的項目，補救方式見 docs\demo_script_20261215.md 第 1 節。
echo.

if "%mode%"=="check" goto done_check
if "%mode%"=="backup" goto play_backup

if not exist "%sample%" (
    if not exist "analysis_results\demo_recording_20261127_01" mkdir "analysis_results\demo_recording_20261127_01"
    > "%sample%" echo 這不是影片，只用來示範：非 MP4 檔會被拒絕。
)
echo 拒絕示範用檔案：%CD%\%sample%
echo （已開啟所在資料夾，台上把它拖進「選擇或拖入 MP4 影片」的框）
if not defined PITCH_DEMO_NO_EXPLORER start "" explorer /select,"%CD%\%sample%"
echo.
echo 正在啟動本機介面，瀏覽器會自動開啟。demo 結束後關閉這個視窗即可。
echo 台上流程：docs\demo_script_20261215.md
echo.
call scripts\start_local_app.cmd /reuse-qualified /four-thread-detector
set "app_exit=%ERRORLEVEL%"
popd
exit /b %app_exit%

:play_backup
if not exist "%backup%" (
    popd
    exit /b 1
)
echo 正在播放備案錄影……
start "" "%CD%\%backup%"
popd
exit /b 0

:done_check
popd
exit /b %missing%

:job
if exist "%jobs%\%~2\ui_job.json" (
    echo [OK] %~1  %~3
) else (
    echo [缺] %~1  %~3：找不到工作 %~2
    set "missing=1"
)
exit /b 0

:usage
echo 用法：scripts\start_demo.cmd [/check ^| /backup]
echo   不加參數：檢查後啟動 demo
echo   /check  ：只檢查，不啟動
echo   /backup ：直接播放備案錄影
popd
exit /b 2
