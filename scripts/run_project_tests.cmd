@echo off
setlocal
pushd "%~dp0.." || exit /b 1
set "test_python=.venv-analysis\Scripts\python.exe"
set "test_status=0"
set "full_suite="
set "pause_on_exit="
if /i "%~1"=="/quick" goto prepare
if /i "%~1"=="/full" goto prepare
if not "%~1"=="" goto usage
set "pause_on_exit=1"
choice /c QFE /n /m "Q: quick tests, F: full suite, E: exit [Q/F/E] "
if errorlevel 3 goto done
if errorlevel 2 goto prepare_full
if not errorlevel 1 goto done
goto prepare

:prepare_full
set "full_suite=1"

:prepare
if /i "%~1"=="/full" set "full_suite=1"
if not exist "%test_python%" goto missing_python
set "test_temp=%CD%\analysis_results\project_test_tmp"
if not exist "%test_temp%\" mkdir "%test_temp%"
if not exist "%test_temp%\" goto failure
set "TEMP=%test_temp%"
set "TMP=%test_temp%"
if defined full_suite goto full

:quick
for %%F in (test_native_similarity_dtw.py test_prototype_independent_evaluation.py) do (
    "%test_python%" -B -m unittest discover -s tests -p "%%F" -v
    if errorlevel 1 set "test_status=1"
)
goto javascript

:full
set "PITCH_ANALYSIS_REAL_BASELINE_DIR="
set "baseline=%CD%\input\yoshinobu_yamamoto\phase1_final"
set "baseline_present=1"
for %%P in (001 002 003 004 005) do (
    if not exist "%baseline%\pitch_%%P.mp4" set "baseline_present="
    if not exist "%baseline%\pitch_%%P.json" set "baseline_present="
)
if defined baseline_present (
    set "PITCH_ANALYSIS_REAL_BASELINE_DIR=%baseline%"
) else (
    echo The five Phase 1 MP4/JSON pairs are missing. The real-video E2E case will skip.
)
"%test_python%" -B -m unittest discover -s tests -v
if errorlevel 1 set "test_status=1"
"%test_python%" -B -m pip check
if errorlevel 1 set "test_status=1"

:javascript
where node.exe >nul 2>&1
if errorlevel 1 (
    echo Node.js was not found. JavaScript tests did not run.
    goto failure
)
for %%F in (tests\test_*.js) do (
    node.exe --test "%%F"
    if errorlevel 1 set "test_status=1"
)
goto done

:missing_python
echo Project Python was not found. See the setup instructions in README.md.
goto failure

:usage
echo Usage: run_project_tests.cmd [/quick ^| /full]

:failure
set "test_status=1"

:done
echo Test runner exit status %test_status%
if defined pause_on_exit pause
popd
exit /b %test_status%
