
@echo off

REM Resolve project root directory
for %%I in ("%~dp0..") do set "NEXUSFLOW_ROOT=%%~fI"

REM Project working directory
cd /d "%NEXUSFLOW_ROOT%"

REM Development caches
set "PIP_CACHE_DIR=%NEXUSFLOW_ROOT%\_local\cache\pip"
set "HF_HOME=%NEXUSFLOW_ROOT%\_local\cache\huggingface"
set "TORCH_HOME=%NEXUSFLOW_ROOT%\_local\cache\torch"
set "NPM_CONFIG_CACHE=%NEXUSFLOW_ROOT%\_local\cache\npm"

REM Temporary files
set "TEMP=%NEXUSFLOW_ROOT%\_local\temp"
set "TMP=%NEXUSFLOW_ROOT%\_local\temp"

REM Activate project Python environment
if not exist "%NEXUSFLOW_ROOT%\.venv\Scripts\activate.bat" (
    echo Python virtual environment not found.
    exit /b 1
)

call "%NEXUSFLOW_ROOT%\.venv\Scripts\activate.bat"

REM Configure Git executable
if exist "%NEXUSFLOW_ROOT%\_local\tools\Git\cmd\git.exe" (
    set "PATH=%NEXUSFLOW_ROOT%\_local\tools\Git\cmd;%PATH%"
)

echo.
echo ======================================
echo NexusFlow Development Environment
echo ======================================
echo Project Root: %NEXUSFLOW_ROOT%
echo Python Environment: %VIRTUAL_ENV%
echo HuggingFace Cache: %HF_HOME%
echo Pip Cache: %PIP_CACHE_DIR%
echo ======================================

python --version

REM Check Git
where git >nul 2>&1
if errorlevel 1 (
    echo WARNING: Git executable not found.
) else (
    git --version
)