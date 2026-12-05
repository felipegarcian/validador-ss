@echo off
cd /d "%~dp0"
echo Abriendo Inspector Pila...
echo Ventana principal:     http://127.0.0.1:8510
echo Panel del presentador: http://127.0.0.1:8510/?control=1
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8510"
"%~dp0..\.venv\Scripts\python.exe" -m streamlit run app.py --server.port 8510 --server.address 127.0.0.1
