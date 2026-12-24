@echo off
chcp 65001 >nul
rem Вход в админку reduction.uz через SSH. Впишите два значения после знака = (без пробелов и кавычек).
rem ADMIN_PATH - адрес админки без косых черт. SERVER_IP - IP-адрес сервера из кабинета хостинга:
rem имя reduction.uz не подходит, оно может вести на внешнюю защиту сайта, а не на сам сервер.
rem Заполненный файл храните только на своём компьютере.
set "ADMIN_PATH="
set "SERVER_IP="
rem Менять, только если порт занят другой программой
set "LOCAL_PORT=8443"

if "%ADMIN_PATH%"=="" goto empty
if "%SERVER_IP%"=="" goto empty
if "%~1"=="browser" goto browser

title Админка reduction.uz
echo Окно админки откроется само. Закончив работу, закройте это окно.
start "" /b cmd /c ""%~f0" browser"
rem HostKeyAlias: сервер проверяется по ключу, который запомнен при подключении к reduction.uz
ssh -N -o HostKeyAlias=reduction.uz -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:%LOCAL_PORT%:127.0.0.1:8443 deploy@%SERVER_IP%
echo Соединение с сервером закрыто.
pause
exit /b

:browser
powershell -NoProfile -Command "for($i=0;$i -lt 180;$i++){try{(New-Object Net.Sockets.TcpClient('127.0.0.1',%LOCAL_PORT%)).Close();exit 0}catch{Start-Sleep 1}};exit 1"
if errorlevel 1 exit /b 1
start "" msedge --user-data-dir="%LOCALAPPDATA%\reduction-admin" --no-first-run --host-resolver-rules="MAP reduction.uz:443 127.0.0.1:%LOCAL_PORT%" "https://reduction.uz/%ADMIN_PATH%/"
exit /b

:empty
echo Откройте этот файл в Блокноте и впишите значения ADMIN_PATH и SERVER_IP.
pause
exit /b 1
