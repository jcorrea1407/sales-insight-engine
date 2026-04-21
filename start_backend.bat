@echo off
REM Sales Insight Engine - Phase 5 Backend Startup Script (Windows)
REM Starts the Python FastAPI server for LangGraph backend integration

echo =========================================
echo Sales Insight Engine - Phase 5 Backend
echo =========================================

REM Check if Python virtual environment exists
if not exist ".venv" (
    echo Creating Python virtual environment...
    python -m venv .venv
)

REM Activate virtual environment
echo Activating virtual environment...
call .venv\Scripts\activate.bat

REM Install/upgrade dependencies
echo Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt

REM Check environment variables
echo Checking environment variables...
if "%SUPABASE_URL%"=="" (
    echo Warning: SUPABASE_URL environment variable may not be set.
)
if "%SUPABASE_KEY%"=="" (
    echo Warning: SUPABASE_KEY environment variable may not be set.
)
if "%OPENAI_API_KEY%"=="" (
    echo Warning: OPENAI_API_KEY environment variable may not be set.
)

echo.
echo Starting FastAPI server on http://localhost:8000
echo Press Ctrl+C to stop the server
echo.
echo API Endpoints:
echo   - GET  /                    Health check
echo   - GET  /health              Detailed health check
echo   - POST /api/agent/query     Agent query with streaming
echo   - GET  /api/customers       List customers
echo   - GET  /api/churn-risk/proactive  Proactive insights
echo   - POST /api/outreach/send   Send outreach
echo.
echo Next.js frontend should be configured to proxy to this backend.
echo Frontend URL: http://localhost:3000
echo.

REM Run the server
python server.py