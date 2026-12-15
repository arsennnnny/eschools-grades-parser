@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title e-schools Grades Parser — Установка для Windows

echo.
echo  ============================================================
echo   e-schools Grades Parser — Автоматическая установка (Windows)
echo  ============================================================
echo.

set "RELEASE_ZIP=https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-windows-x64.zip"
set "REPO_ZIP=https://github.com/arsennnnny/eschools-grades-parser/archive/refs/heads/main.zip"
set "INSTALL_DIR=%LOCALAPPDATA%\eschools-grades-parser"
set "BIN_EXE=%INSTALL_DIR%\eschools-grades.exe"

set "IS_X64=0"
if /I "%PROCESSOR_ARCHITECTURE%"=="AMD64" set "IS_X64=1"
if /I "%PROCESSOR_ARCHITEW6432%"=="AMD64" set "IS_X64=1"

if "!IS_X64!"=="1" (
    echo [1/3] Скачиваем готовую сборку для Windows x64 ^(Python не нужен^)...
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference = 'Stop'; " ^
      "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; " ^
      "$zip = Join-Path $env:TEMP 'eschools-win-x64.zip'; " ^
      "$tmp = Join-Path $env:TEMP 'eschools-win-extract'; " ^
      "if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }; " ^
      "Invoke-WebRequest -Uri $env:RELEASE_ZIP -OutFile $zip -UseBasicParsing; " ^
      "Expand-Archive -Path $zip -DestinationPath $tmp -Force; " ^
      "$exe = Get-ChildItem -Path $tmp -Filter 'eschools-grades.exe' -Recurse | Select-Object -First 1; " ^
      "if (-not $exe) { throw 'eschools-grades.exe not found in archive' }; " ^
      "New-Item -ItemType Directory -Path $env:INSTALL_DIR -Force | Out-Null; " ^
      "Copy-Item -Force $exe.FullName $env:BIN_EXE; " ^
      "Remove-Item -Force $zip; Remove-Item -Recurse -Force $tmp"

    if not errorlevel 1 if exist "%BIN_EXE%" (
        echo [2/3] Создаём ярлык «Дневник Оценки» на рабочем столе и в меню Пуск...
        powershell -NoProfile -ExecutionPolicy Bypass -Command ^
          "$ErrorActionPreference = 'Stop'; " ^
          "$ws = New-Object -ComObject WScript.Shell; " ^
          "$targets = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')); " ^
          "foreach ($dir in $targets) { " ^
          "  if ($dir -and (Test-Path $dir)) { " ^
          "    $s = $ws.CreateShortcut((Join-Path $dir 'Дневник Оценки.lnk')); " ^
          "    $s.TargetPath = $env:BIN_EXE; " ^
          "    $s.WorkingDirectory = $env:INSTALL_DIR; " ^
          "    $s.IconLocation = $env:BIN_EXE + ',0'; " ^
          "    $s.Description = 'Парсер оценок diary.e-schools.by'; " ^
          "    $s.Save(); " ^
          "  } " ^
          "}"
        echo [3/3] Запускаем приложение!
        echo.
        echo  Готово! Приложение установлено в: %INSTALL_DIR%
        echo  Ярлык «Дневник Оценки» создан на рабочем столе и в меню Пуск.
        echo.
        start "" "%BIN_EXE%"
        timeout /t 3 >nul
        exit /b 0
    )
    echo.
    echo [!] Не удалось скачать готовую сборку — переключаемся на установку через Python...
    echo.
)

set "PY_CMD="
call :find_python
if defined PY_CMD goto :have_python

echo [1/5] Python 3.10+ не найден. Пробуем установить Python 3.12 через winget...
where winget >nul 2>&1
if not errorlevel 1 (
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo Обновляем переменные окружения...
    for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"`) do set "PATH=%%P"
    call :find_python
)

if not defined PY_CMD (
    echo.
    echo [ОШИБКА] Не удалось автоматически найти или установить Python 3.10+.
    echo Установите Python с https://www.python.org/downloads/
    echo ^(поставьте галочку "Add python.exe to PATH"^) и запустите этот файл снова.
    start "" "https://www.python.org/downloads/"
    pause
    exit /b 1
)

:have_python
echo [1/5] Найден Python: %PY_CMD%

echo [2/5] Скачиваем исходники парсера с GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop'; " ^
  "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; " ^
  "$zip = Join-Path $env:TEMP 'eschools-parser-main.zip'; " ^
  "$tmp = Join-Path $env:TEMP 'eschools-parser-extract'; " ^
  "if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }; " ^
  "Invoke-WebRequest -Uri $env:REPO_ZIP -OutFile $zip -UseBasicParsing; " ^
  "Expand-Archive -Path $zip -DestinationPath $tmp -Force; " ^
  "$src = Get-ChildItem -Directory $tmp | Select-Object -First 1; " ^
  "New-Item -ItemType Directory -Path $env:INSTALL_DIR -Force | Out-Null; " ^
  "Get-ChildItem -Force $src.FullName | ForEach-Object { Copy-Item -Recurse -Force $_.FullName $env:INSTALL_DIR }; " ^
  "Remove-Item -Force $zip; Remove-Item -Recurse -Force $tmp"

if errorlevel 1 (
    echo [ОШИБКА] Не удалось скачать файлы с GitHub. Проверьте интернет-соединение.
    pause
    exit /b 1
)

echo [3/5] Создаём виртуальное окружение и ставим зависимости...
cd /d "%INSTALL_DIR%"
if not exist ".venv\Scripts\python.exe" (
    if "%PY_CMD%"=="py -3" (
        py -3 -m venv .venv
    ) else (
        "%PY_CMD%" -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" (
    echo [ОШИБКА] Не удалось создать .venv.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить зависимости Python.
    pause
    exit /b 1
)

echo [4/5] Создаём ярлык «Дневник Оценки» на рабочем столе...
".venv\Scripts\python.exe" install_shortcut.py

echo [5/5] Запускаем приложение!
echo.
echo  Готово! Приложение установлено в: %INSTALL_DIR%
echo  Ярлык «Дневник Оценки» создан на рабочем столе.
echo.
if exist ".venv\Scripts\pythonw.exe" (
    start "" "%INSTALL_DIR%\.venv\Scripts\pythonw.exe" "%INSTALL_DIR%\run.py" --gui
) else (
    start "" "%INSTALL_DIR%\.venv\Scripts\python.exe" "%INSTALL_DIR%\run.py" --gui
)
timeout /t 3 >nul
exit /b 0

:find_python
set "PY_CMD="
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=py -3"
    exit /b 0
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    exit /b 0
)
for %%V in (313 312 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
        exit /b 0
    )
)
exit /b 1
