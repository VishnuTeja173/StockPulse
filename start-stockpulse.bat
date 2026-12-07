@echo off
echo Starting StockPulse (backend :8000, frontend :5173)...
start "StockPulse API" cmd /k "cd backend && python -m app.db.migrate && python -m uvicorn main:app --reload --port 8000"
start "StockPulse UI" cmd /k "cd frontend && npm run dev"
