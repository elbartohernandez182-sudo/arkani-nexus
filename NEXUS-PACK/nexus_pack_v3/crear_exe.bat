@echo off
REM NEXUS-PACK v3 - crear el .exe para Windows (solo quien compila necesita Python)
pip install pyinstaller cryptography
pyinstaller --onefile --windowed --name NEXUS-PACK nexus_pack_gui.py
echo.
echo Listo: dist\NEXUS-PACK.exe  (ese unico archivo es el que compartes)
pause
