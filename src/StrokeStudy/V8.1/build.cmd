@echo off
setlocal
if "%~1"=="" exit /b 2
if exist "%~1" exit /b 3
set "vcvars=%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
if not exist "%vcvars%" (
    echo Missing MSVC x64 tools for Visual Studio 2022 Community 1>&2
    exit /b 4
)
call "%vcvars%" >nul
if errorlevel 1 exit /b 5
mkdir "%~1" || exit /b 6
pushd "%~1" || exit /b 7
set "stages=LineStudy Polish\Polish Polish\Pressure\Pressure Glaze\Glaze"
if /i not "%~2"=="portable" set "stages=%stages% Light\V5 Illumination\V6 Inlay\V7 Evidence\V8"
for %%S in (%stages%) do (
    cl /nologo /std:c++17 /O2 /EHsc /MT /utf-8 /openmp "%~dp0src\%%S.cpp" /Fe:%%~nS.exe
    if errorlevel 1 goto failed
)
popd
exit /b 0
:failed
popd
exit /b 8
