@echo off
chcp 65001 >nul
rem 더블클릭으로 수정 제안 서버를 켠다. 처음이면 uv를 받아 이 폴더에 넣는다. 안내: docs\user-guide.md
title LLM Test Advisor
cd /d "%~dp0"

rem 회사 프록시가 인증서를 바꿔 끼워도 받을 수 있게 Windows 인증서 저장소를 쓴다 (새 uv / 예전 uv 이름)
if not defined UV_SYSTEM_CERTS set "UV_SYSTEM_CERTS=true"
if not defined UV_NATIVE_TLS set "UV_NATIVE_TLS=true"

call :find_uv
if not defined UV call :install_uv
if not defined UV goto no_uv

echo.
echo  서버를 켭니다. 처음 한 번은 Python과 필요한 부품을 내려받느라 몇 분 걸릴 수 있습니다.
echo  준비되면 브라우저가 저절로 열립니다. 다 쓰면 이 창을 닫으면 꺼집니다.
echo.
"%UV%" run llm-fix-server %*
if errorlevel 1 goto failed
exit /b 0

rem uv는 이 폴더의 uv.exe, PATH, 기본 설치 위치 순서로 찾는다. 늘 전체 경로로 기억한다
:find_uv
set "UV="
if exist "%~dp0uv.exe" set "UV=%~dp0uv.exe"
if not defined UV for /f "delims=" %%i in ('where uv.exe 2^>nul') do if not defined UV set "UV=%%i"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
exit /b 0

rem PowerShell 없이 Windows에 들어 있는 curl·tar만 쓴다. 인증서 폐기 확인이 막힌 사내망이면 그 확인만 느슨하게 다시 받는다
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
echo.
echo  서버가 켜지지 않았습니다. 위에 나온 메시지를 보고 아래에서 맞는 것을 고르세요.
echo  - 10048 이 보이면 서버가 이미 켜져 있습니다. 브라우저에서 http://127.0.0.1:8000/ 을 여세요.
echo  - 내려받기 오류면 인터넷이나 사내망 설정 문제입니다. 담당 개발자에게 알리세요.
echo  - 그 밖의 오류는 docs\user-guide.md 의 "문제가 생기면"을 보세요.
echo.
pause
exit /b 1
