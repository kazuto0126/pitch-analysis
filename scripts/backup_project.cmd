@echo off
chcp 65001 >nul
setlocal
rem 把整個專案（含 Git 歷史、analysis_results、模型與 .venv-analysis）複製到指定資料夾，例如隨身碟。
rem 不刪除目的地既有檔案；略過 .claude（Claude 工作區）、.cache、__pycache__。
if "%~1"=="" goto usage
pushd "%~dp0.." || exit /b 1
set "root=%CD%"
set "dest=%~f1"
powershell -NoProfile -Command "$r=[IO.Path]::GetFullPath($env:root).TrimEnd('\')+'\'; $d=[IO.Path]::GetFullPath($env:dest).TrimEnd('\')+'\'; if ($d.StartsWith($r,[StringComparison]::OrdinalIgnoreCase)) { exit 1 }"
if errorlevel 1 (
    echo 不能備份到專案資料夾裡：%dest%
    popd
    exit /b 2
)
if not exist "%dest%" mkdir "%dest%" || (popd & exit /b 1)
echo 正在把 %root%
echo 備份到 %dest%
echo 約 17 GB，視磁碟速度可能需要十幾分鐘；過程中請勿拔除隨身碟。
robocopy "%root%" "%dest%" /E /COPY:DAT /R:1 /W:1 /MT:8 /NP /NFL /NDL /XD .claude .cache __pycache__ /LOG:"%dest%\backup_log.txt" /TEE
set "rc=%ERRORLEVEL%"
popd
if %rc% GEQ 8 (
    echo 備份失敗（robocopy 代碼 %rc%），請看 %dest%\backup_log.txt
    exit /b 1
)
echo.
echo 備份完成：%dest%
echo 復原方式見 docs\backup_and_restore.md
exit /b 0

:usage
echo 用法：scripts\backup_project.cmd 目的地資料夾
echo 例如：scripts\backup_project.cmd E:\pitch-analysis-backup
exit /b 2
