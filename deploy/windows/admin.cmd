@echo off
chcp 65001 >nul
rem Вход в админку reduction.uz через SSH. Впишите адрес админки (без косых черт) после знака =
rem Заполненный файл храните только на своём компьютере.
set "ADMIN_PATH="
set "SERVER=deploy@reduction.uz"

if "%ADMIN_PATH%"=="" (
  echo Откройте этот файл в Блокноте и впишите адрес админки в строку ADMIN_PATH.
  pause
  exit /b 1
)
if "%~1"=="browser" goto browser

title Админка reduction.uz
echo Окно админки откроется само. Закончив работу, закройте это окно.
start "" /b cmd /c ""%~f0" browser"
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8443:127.0.0.1:8443 %SERVER%
echo Соединение с сервером закрыто.
pause
exit /b

:browser
powershell -NoProfile -Command "for($i=0;$i -lt 180;$i++){try{(New-Object Net.Sockets.TcpClient('127.0.0.1',8443)).Close();exit 0}catch{Start-Sleep 1}};exit 1"
if errorlevel 1 exit /b 1
start "" msedge --user-data-dir="%LOCALAPPDATA%\reduction-admin" --no-first-run --host-resolver-rules="MAP reduction.uz:443 127.0.0.1:8443" "https://reduction.uz/%ADMIN_PATH%/"
exit /b
