@echo off
title Zycus Project Health Dashboard

echo ============================================
echo   Zycus Project Health Reporting Agent
echo ============================================
echo.

cd /d "e:\Job\Zycus\Project health Report"

echo [1/2] Starting Backend (FastAPI)...
start "Backend - FastAPI" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8080"

echo Waiting for backend to start...
timeout /t 5 /nobreak >nul

echo [2/2] Starting Frontend (Streamlit)...
start "Frontend - Streamlit" cmd /k ".venv\Scripts\python.exe -m streamlit run frontend/main.py --server.port 8501"

echo Waiting for frontend to start...
timeout /t 6 /nobreak >nul

echo.
echo ============================================
echo   Both servers are running!
echo.
echo   Dashboard : http://localhost:8501
echo   API Docs  : http://localhost:8080/docs
echo   Login     : admin / Admin@123
echo ============================================
echo.
echo Press any key to open the dashboard in browser...
pause >nul

start http://localhost:8501
