@echo off
setlocal
set "browser_option=--open-browser"
set "reuse_qualified="
set "detector_option="
:options
if "%~1"=="" goto start
if /i "%~1"=="/no-browser" (
    set "browser_option="
) else if /i "%~1"=="/reuse-qualified" (
    set "reuse_qualified=1"
) else if /i "%~1"=="/four-thread-detector" (
    set "detector_option=--detector-threads 4"
) else (
    goto usage
)
shift /1
goto options

:start
pushd "%~dp0.." || exit /b 1
set "app_python=.venv-analysis\Scripts\python.exe"
set "app_reference=analysis_results\native_reference_releases\native-six-pitchers-v1-20261106\native_reference_release.json"
set "app_qualification=analysis_results\g1_reference_qualification_20261115_01\qualification.json"
set "app_qualification_sha256=b845f76521cea1c6e18971060262052f3851779a798508da0c0654ff5cd79f7a"
if not exist "%app_python%" goto missing_python
if not exist "%app_reference%" goto missing_reference
if defined reuse_qualified goto qualified

"%app_python%" -B -m pitch_analysis.cli serve-local-app --reference-release "%app_reference%" %browser_option% %detector_option%
set "app_exit=%ERRORLEVEL%"
goto done

:qualified
if not exist "%app_qualification%" goto missing_qualification
"%app_python%" -B -m pitch_analysis.cli serve-local-app --reference-release "%app_reference%" --reference-qualification "%app_qualification%" --reference-qualification-sha256 "%app_qualification_sha256%" %browser_option% %detector_option%
set "app_exit=%ERRORLEVEL%"
goto done

:missing_python
echo Project Python is missing. See the setup instructions in README.md.
set "app_exit=1"
goto done

:missing_reference
echo The local reference catalog is missing. See docs\local_app.md.
set "app_exit=1"
goto done

:missing_qualification
echo The pinned reference qualification is missing. See docs\local_app.md.
set "app_exit=1"

:done
popd
if not "%app_exit%"=="0" if defined browser_option pause
exit /b %app_exit%

:usage
echo Usage: start_local_app.cmd [/no-browser] [/reuse-qualified] [/four-thread-detector]
exit /b 2
