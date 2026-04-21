#!/bin/bash
# Sales Insight Engine - Phase 5 Backend Startup Script
# Starts the Python FastAPI server for LangGraph backend integration

echo "========================================="
echo "Sales Insight Engine - Phase 5 Backend"
echo "========================================="

# Check if Python virtual environment exists
if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    python -m venv .venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
if [ "$OS" = "Windows_NT" ]; then
    source .venv/Scripts/activate
else
    source .venv/bin/activate
fi

# Install/upgrade dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Check environment variables
echo "Checking environment variables..."
if [ -z "$SUPABASE_URL" ] || [ -z "$SUPABASE_KEY" ] || [ -z "$OPENAI_API_KEY" ]; then
    echo "Warning: Some environment variables may not be set."
    echo "Please ensure the following are set in your .env file:"
    echo "  - SUPABASE_URL"
    echo "  - SUPABASE_KEY" 
    echo "  - OPENAI_API_KEY"
    echo "  - PYTHON_BACKEND_URL (optional, defaults to http://localhost:8000)"
    echo ""
    echo "Current .env file:"
    cat .env 2>/dev/null || echo ".env file not found"
    echo ""
fi

# Start the FastAPI server
echo "Starting FastAPI server on http://localhost:8000"
echo "Press Ctrl+C to stop the server"
echo ""
echo "API Endpoints:"
echo "  - GET  /                    Health check"
echo "  - GET  /health              Detailed health check"
echo "  - POST /api/agent/query     Agent query with streaming"
echo "  - GET  /api/customers       List customers"
echo "  - GET  /api/churn-risk/proactive  Proactive insights"
echo "  - POST /api/outreach/send   Send outreach"
echo ""
echo "Next.js frontend should be configured to proxy to this backend."
echo "Frontend URL: http://localhost:3000"
echo ""

# Run the server
python server.py