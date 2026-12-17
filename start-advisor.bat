@echo off
chcp 65001 >nul
rem 더블클릭으로 수정 제안 서버를 켠다. 비개발자용 안내: docs\user-guide.md
title LLM Test Advisor
cd /d "%~dp0"

rem uv는 PATH, 이 폴더의 uv.exe, 기본 설치 위치 순서로 찾는다
set "UV="
where uv >nul 2>nul && set "UV=uv"
if not defined UV if exist "%~dp0uv.exe" set "UV=%~dp0uv.exe"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not defined UV goto no_uv

echo.
echo  서버를 켭니다. 처음 한 번은 필요한 것을 내려받느라 몇 분 걸릴 수 있습니다.
echo  준비되면 브라우저가 저절로 열립니다. 다 쓰면 이 창을 닫으면 꺼집니다.
echo.
"%UV%" run llm-fix-server %*
if errorlevel 1 goto failed
exit /b 0

:no_uv
echo.
echo  uv 프로그램을 찾지 못했습니다.
echo  docs\user-guide.md 의 "처음 한 번 준비" 2번을 따라 uv.exe 를 이 폴더에 넣은 뒤 다시 실행하세요.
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
