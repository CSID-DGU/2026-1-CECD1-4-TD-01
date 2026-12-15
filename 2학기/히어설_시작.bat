@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Hearsal
rem 히어설을 켜는 파일 하나(11/26). 처음이면 설치까지 하고, AI 내담자(외부 API)로 켠다. API에 연결되지 않으면 켜지 않는다.
rem 키 찾는 순서: 환경 변수 ANTHROPIC_API_KEY, setx로 넣은 값, 이 폴더의 키.txt (lab/cloud_llm.py)
set OPENBLAS_NUM_THREADS=1

rem 이미 켜져 있으면 브라우저만 연다
powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue){exit 1}" >nul 2>nul
if errorlevel 1 (
  echo 히어설이 이미 켜져 있어 브라우저만 엽니다.
  start "" http://127.0.0.1:8000
  timeout /t 3 >nul
  exit /b 0
)

rem 처음이거나 설치가 덜 됐으면 설치부터
set "NEED="
if not exist ".venv\Scripts\python.exe" set NEED=1
if not defined NEED (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, kiwipiepy, yaml, sklearn" >nul 2>nul
  if errorlevel 1 set NEED=1
)
if defined NEED (
  echo 처음 실행이라 설치부터 합니다. 몇 분 걸립니다.
  echo.
  call "%~dp0설치.bat" /auto
  if errorlevel 1 exit /b 1
)

rem AI 내담자용 패키지(없으면 한 번 설치)
".venv\Scripts\python.exe" -c "import anthropic" >nul 2>nul
if errorlevel 1 (
  echo AI 내담자용 패키지를 설치합니다...
  ".venv\Scripts\python.exe" -m pip install -q "anthropic>=1.8"
)

powershell -NoProfile -Command "if((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory -lt 1500000){exit 1}" >nul 2>nul
if errorlevel 1 echo [주의] 남은 메모리가 1.5GB보다 적습니다. 다른 프로그램을 닫으면 더 안정적입니다.

rem AI 내담자(외부 API)로만 켠다. 키·크레딧·인터넷을 먼저 확인하고, 안 되면 켜지 않는다(11/26: 로컬 모델로 대신하면 연습이 엉망이 된다)
echo AI 내담자 연결을 확인합니다...
echo.
echo 잠시 뒤 브라우저가 열립니다: http://127.0.0.1:8000
echo 끝낼 때는 이 검은 창을 닫으세요.
echo.
if not defined HEARSAL_NO_BROWSER start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 90;$i++){try{(New-Object Net.Sockets.TcpClient('127.0.0.1',8000)).Close();Start-Process 'http://127.0.0.1:8000';break}catch{Start-Sleep 1}}"
".venv\Scripts\python.exe" -m lab.server --cloud
if errorlevel 1 (
  echo.
  echo 히어설이 켜지지 않았거나 멈췄습니다. 위 안내를 확인하세요. 모르겠으면 이 창을 캡처해 팀 채팅에 올려 주세요.
  pause
)
