@echo off
setlocal
set "browser_option=--open-browser"
if /i "%~1"=="/no-browser" set "browser_option="
if not "%~2"=="" goto usage
if not "%~1"=="" if /i not "%~1"=="/no-browser" goto usage

pushd "%~dp0.." || exit /b 1
set "app_python=.venv-analysis\Scripts\python.exe"
set "app_reference=analysis_results\native_reference_releases\native-six-pitchers-v1-20261106\native_reference_release.json"
if not exist "%app_python%" goto missing_python
if not exist "%app_reference%" goto missing_reference

"%app_python%" -B -m pitch_analysis.cli serve-local-app --reference-release "%app_reference%" %browser_option%
set "app_exit=%ERRORLEVEL%"
goto done

:missing_python
echo Project Python is missing. See the setup instructions in README.md.
set "app_exit=1"
goto done

:missing_reference
echo The local reference catalog is missing. See docs\local_app.md.
set "app_exit=1"

:done
popd
if not "%app_exit%"=="0" if defined browser_option pause
exit /b %app_exit%

:usage
echo Usage: start_local_app.cmd [/no-browser]
exit /b 2
