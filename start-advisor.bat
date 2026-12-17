@echo off
chcp 65001 >nul
rem Double-click launcher for llm-fix-server; on first run it fetches uv into this folder. Guide: docs\user-guide.md
rem Comments stay ASCII: cmd misreads multibyte text in rem lines of a UTF-8 batch file.
title LLM Test Advisor
cd /d "%~dp0"

rem Use the Windows certificate store so a company proxy that re-signs TLS still works (uv 0.11+).
if not defined UV_SYSTEM_CERTS set "UV_SYSTEM_CERTS=true"

call :find_uv
if not defined UV call :install_uv
if not defined UV goto no_uv

rem Show progress live but drop lines with profile paths, which hold the account name.
rem findstr cannot match a Korean account name, so filter on the Users path; a pipe hides the exit code, so failure leaves a flag file.
rem Unbuffered UTF-8 output so lines appear at once through the pipe and Korean is readable in this window.
set "PYTHONUNBUFFERED=1"
set "PYTHONIOENCODING=utf-8"
set "FAIL=%TEMP%\llm-advisor-failed.flag"
if exist "%FAIL%" del "%FAIL%"
echo.
echo  준비하고 서버를 켭니다. 처음 한 번은 Python과 필요한 부품을 받느라 몇 분 걸립니다.
echo  브라우저가 저절로 열리면 준비된 것입니다. 다 쓰면 이 창을 닫으면 꺼집니다.
echo.
("%UV%" run llm-fix-server %* || type nul > "%FAIL%") 2>&1 | findstr /v /i /l /c:"\Users" /c:"/Users" /c:"%USERNAME%"
if exist "%FAIL%" goto failed
exit /b 0

rem Find uv: this folder, then PATH, then the default install folder. Always keep a full path.
:find_uv
set "UV="
if exist "%~dp0uv.exe" set "UV=%~dp0uv.exe"
if not defined UV for /f "delims=" %%i in ('where uv.exe 2^>nul') do if not defined UV set "UV=%%i"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
exit /b 0

rem Built-in curl and tar only, no PowerShell. Retry with relaxed revocation checks where the network blocks them.
:install_uv
set "UV_URL=https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
set "UV_ZIP=%TEMP%\uv-download-%RANDOM%.zip"
echo.
echo  처음 실행이라 uv 프로그램을 인터넷에서 받아 이 폴더에 넣습니다. 잠시 기다리세요.
echo.
curl.exe -fSL -o "%UV_ZIP%" "%UV_URL%" || curl.exe -fSL --ssl-revoke-best-effort -o "%UV_ZIP%" "%UV_URL%"
if errorlevel 1 goto install_done
tar.exe -xf "%UV_ZIP%" -C "%~dp0." uv.exe uvx.exe uvw.exe
:install_done
if exist "%UV_ZIP%" del "%UV_ZIP%"
call :find_uv
exit /b 0

:no_uv
echo.
echo  uv 프로그램을 받지 못했습니다.
echo  - 인터넷이나 사내망 연결을 확인하고 이 파일을 다시 실행하세요.
echo  - 계속 안 되면 docs\user-guide.md 의 "uv를 손으로 넣기"를 따르거나 담당 개발자에게 알리세요.
echo.
pause
exit /b 1

:failed
del "%FAIL%"
echo.
echo  서버가 켜지지 않았습니다. 위 기록에서 아래 낱말을 찾아 맞는 것을 고르세요.
echo  - 10048 : 서버가 이미 켜져 있습니다. 브라우저에서 http://127.0.0.1:8000/ 을 여세요.
echo  - link.exe, maturin : 이 PC에 없는 빌드 도구가 필요합니다. 최신 프로그램 폴더를 받아 다시 실행하세요.
echo  - 내려받기나 연결 오류 : 인터넷이나 사내망을 확인하고 다시 실행하세요.
echo  - 그 밖의 오류 : docs\user-guide.md 의 "문제가 생기면"을 보거나 담당 개발자에게 알리세요.
echo  이 화면을 보낼 때는 경로, 주소, 모델 이름이 보이지 않는지 먼저 확인하세요.
echo.
pause
exit /b 1
