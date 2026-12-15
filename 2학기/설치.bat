@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [히어설] 처음 한 번만 실행하는 설치입니다.
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (
  echo 파이썬이 없습니다.
  where winget >nul 2>nul
  if errorlevel 1 (
    echo https://www.python.org/downloads/ 에서 3.11 이상을 설치하고
    echo 설치 화면의 "Add python.exe to PATH"를 꼭 체크한 뒤 다시 실행하세요.
    pause
    exit /b 1
  )
  choice /c YN /m "winget으로 Python 3.12를 이 사용자 계정에 설치할까요"
  if errorlevel 2 (
    echo https://www.python.org/downloads/ 에서 3.11 이상을 직접 설치한 뒤 다시 실행하세요.
    pause
    exit /b 1
  )
  winget install -e --id Python.Python.3.12 --scope user
  if not exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    echo 설치한 파이썬을 찾지 못했습니다. 이 창을 닫고 다시 실행하세요.
    pause
    exit /b 1
  )
  set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo 파이썬 버전이 낮습니다. 3.11 이상이 필요합니다.
  %PY% --version
  pause
  exit /b 1
)

rem 폴더를 옮기거나 복사하면 .venv가 깨질 수 있다(다른 PC·드라이브에서 만든 것, 복사 중 빠진 파일). 확인하고 깨졌으면 새로 만든다
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip --version >nul 2>nul
  if errorlevel 1 (
    echo 이 폴더의 가상환경^(.venv^)이 깨져 있어 지우고 새로 만듭니다^(폴더를 옮기거나 복사하면 생깁니다^)...
    rmdir /s /q ".venv"
    if exist ".venv" ( echo .venv 폴더를 지우지 못했습니다. 실행 중인 창을 모두 닫고 .venv 폴더를 직접 지운 뒤 다시 실행하세요. & pause & exit /b 1 )
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo [1/2] 이 폴더 안에 가상환경^(.venv^)을 만듭니다...
  %PY% -m venv .venv
  if errorlevel 1 ( echo 가상환경을 만들지 못했습니다. & pause & exit /b 1 )
)

echo [2/2] 필요한 패키지를 설치합니다(처음엔 몇 분 걸립니다)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo 패키지 설치에 실패했습니다. 위 오류를 팀 채팅에 올려 주세요. & pause & exit /b 1 )

rem 히어설_시작.bat이 부를 때(/auto)는 여기서 멈추지 않고 바로 켠다
if /i "%~1"=="/auto" exit /b 0
echo.
echo 설치 끝. 이제 히어설_시작.bat 을 더블클릭하세요.
pause
