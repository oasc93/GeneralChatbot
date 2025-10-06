# AI Chat Platform

**Production-ready conversational AI with streaming responses, intelligent memory, and cost analytics**

Python 3.12+ | FastAPI | PostgreSQL

---

## Tech Stack

**Backend:** FastAPI, SQLAlchemy 2.0 (async), Pydantic, AsyncPG  
**AI:** Google Generative AI (Gemini)  
**Database:** PostgreSQL 14+  
**Frontend:** React 19, Vite

---

## Technical Highlights

- **Async throughout** - All I/O operations use async/await for scalability
- **Token-aware memory** - Intelligent context pruning within 8K token budget
- **Real-time streaming** - Server-Sent Events for low-latency responses
- **Abstract AI layer** - Provider-agnostic architecture (swap Gemini ↔ Claude ↔ GPT)
- **Cost observability** - Per-request token tracking and analytics
- **Production-ready** - Health checks, connection pooling, comprehensive error handling

---

## What This Demonstrates

**LLM Engineering:**
- Streaming chat with conversation memory
- Production cost tracking ($0.10/1M input, $0.40/1M output tokens)
- Token-aware context management
- Provider abstraction for easy model swapping

**System Design:**
- Service layer pattern for clean architecture
- Async PostgreSQL with optimized indexes
- RESTful API with auto-generated docs
- Supports 1000+ concurrent streaming connections

![Demo](GIF/Demo.gif)

---

## Architecture

```
React Frontend ──HTTP──> FastAPI ──API──> Gemini AI
                 <──SSE──           <──Stream──
                         │
                         └──SQL──> PostgreSQL
```

**Core Components:**
- `src/ai/` - Abstract AI provider interface
- `src/services/memory_service.py` - Token-aware context loading
- `src/services/token_service.py` - Cost calculation & tracking
- `src/database/models.py` - Conversation + Message + TokenUsage schema

---

## Key Features

**1. Real-Time Streaming**  
Server-Sent Events deliver AI responses with sub-second latency

**2. Intelligent Memory**  
Loads recent conversation history within configurable token limits (8K default)

**3. Cost Analytics**  
Tracks input/output tokens, costs, and response times per request

**4. Scalable Architecture**  
Async operations, connection pooling, and efficient database queries

---

## Quick Start

```bash
# Backend
cd backend
pip install uv && uv sync
python scripts/setup_db.py create
uvicorn src.main:app --reload

# Frontend
cd frontend
npm install && npm run dev
```

**Environment:**
```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/chatdb
GEMINI_API_KEY=your_key_here
```

---

## API Endpoints

```
POST   /api/v1/chat/stream              # Stream chat (SSE)
GET    /api/v1/chat/conversations/      # List conversations
GET    /api/v1/chat/usage/users/{id}    # Usage analytics
GET    /health/detailed                 # System health
```

Interactive docs: `http://localhost:8000/docs`

---

## Project Structure

```
backend/src/
├── ai/              # AI provider abstraction
├── services/        # Business logic (memory, tokens, CRUD)
├── routes/          # API endpoints
├── database/        # Models & connection
└── config/          # Settings & AI factory
```

---

**Built to demonstrate production LLM engineering practices**

