@echo off
chcp 65001 >nul
echo Removing AgriStore shortcuts...
if exist "C:\Users\Engineer\Desktop\AgriStore.lnk" del /f /q "C:\Users\Engineer\Desktop\AgriStore.lnk"
if exist "C:\Users\Engineer\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\AgriStore" rmdir /s /q "C:\Users\Engineer\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\AgriStore"
echo Note: Customer database and license in %LOCALAPPDATA%\AgriStore are safely preserved.
start /b "" cmd /c "ping 127.0.0.1 -n 2 >nul & rmdir /s /q "D:\AgriStore""
