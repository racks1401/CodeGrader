# CodeGrader — Programming Assignment & Automated Grading Portal

Self-hosted coding lab evaluator built with **Python + FastAPI + SQLAlchemy 2.x + React + TypeScript**.

Supports isolated multi-language execution (**Python 3**, **Java 21+**, **Node.js 22+**), configurable output comparators, late-penalty scoring, batch re-grading with score diff audit logs, AST/token code similarity checking, manual rubric adjustments & inline code comments, bulk ZIP test-case uploads, CSV/JSON gradebook exports, per-test analytics, and public dry-run testing.

## Quick Start

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run build
```

FastAPI serves the built SPA from `frontend/dist` at `http://localhost:8000`.

### Tests
```bash
cd backend
pytest -v
```
