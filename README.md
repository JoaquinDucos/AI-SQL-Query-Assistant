# SQL Query Application

> **Natural Language to SQL** - Ask questions in plain English, get database answers instantly.

A production-ready system that translates natural language queries into SQL, executes them, and returns human-readable answers. Built with modern AI inference, model management, and comprehensive evaluation tools.

---

## Quick Start

```bash
# Start everything (first run downloads model ~6GB)
docker compose up --build

# Open the UI
open http://localhost:3000
```

That's it! Ask questions like:
- "What is the most bought product?"
- "Which waiter has the highest sales?"
- "What are the peak hours for sales?"
- "Show me products never sold on weekends"

---

## Features

### Core Features
- **Natural Language to SQL** - Transform questions into precise SQL queries
- **Smart Response Generation** - Human-readable answers with key insights highlighted
- **Multi-model Support** - Switch between models based on speed vs accuracy needs
- **Persistent Chat History** - SQLite-backed conversation storage
- **Query Router** - Intelligently routes conversational vs database queries

### Advanced Features
- **Model Management UI** - Download, activate, and compare models from the interface
- **Evaluation Dashboard** - Run benchmarks, compare models, track accuracy
- **Custom Test Cases** - Add your own tests to the evaluation suite
- **Export & Copy** - Export results to CSV, copy SQL queries
- **Query Suggestions** - Smart suggestions based on your data

---

## Architecture Overview

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Docker Compose                                   │
├────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   ┌─────────────────┐         ┌──────────────────────────────────────┐ │
│   │   Next.js 15    │────────▶│   FastAPI Backend                    │ │
│   │   Frontend      │         │   + Multi-Model LLM Support          │ │
│   │   :3000         │         │   :8000                              │ │
│   │                 │         │                                      │ │
│   │  • Chat UI      │         │   ┌─────────────┐ ┌───────────────┐  │ │
│   │  • Model Mgmt   │         │   │   SQLite    │ │  Text-to-SQL  │  │ │
│   │  • Evaluation   │         │   │   Database  │ │  Models       │  │ │
│   │  • Export CSV   │         │   │   24K rows  │ │  (HuggingFace)│  │ │
│   └─────────────────┘         │   └─────────────┘ └───────────────┘  │ │
│                               └──────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Supported Models

| Model | Size | Speed | Accuracy | Use Case |
|-------|------|-------|----------|----------|
| **Qwen 0.5B** | 1GB | ⚡⚡⚡ | ~60% | Development, testing |
| **Qwen Coder 1.5B** | 3GB | ⚡⚡ | ~70% | Light production |
| **Qwen Coder 3B** | 6GB | ⚡⚡ | ~80% | **Default** - balanced |
| **Arctic SQL 7B** ⭐ | 14GB | ⚡ | ~90% | **Best SQL** - #1 on BIRD benchmark |
| **SQLCoder 7B** | 14GB | ⚡ | ~85% | Complex queries |
| **DuckDB NSQL 7B** | 14GB | ⚡ | ~80% | Analytics queries |

**Recommendation**: Start with Qwen Coder 3B for development, upgrade to Arctic SQL 7B for production.

---

## API Reference

### Query Endpoint
```bash
POST /api/query
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the most bought product on Fridays?"}'
```

**Response:**
```json
{
  "success": true,
  "sql": "SELECT product_name, SUM(quantity) as total FROM sales WHERE week_day='Friday' GROUP BY product_name ORDER BY total DESC LIMIT 1",
  "results": [{"product_name": "Alfajor Sin Azucar", "total": 850}],
  "natural_response": "**Alfajor Sin Azucar** with 850 units sold.",
  "row_count": 1,
  "execution_time_ms": 2341,
  "query_type": "database"
}
```

### Other Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/overview` | GET | Database statistics |
| `/api/suggestions` | GET | Smart query suggestions |
| `/api/history` | GET | Chat history |
| `/api/models` | GET | Available models |
| `/api/models/{key}/activate` | POST | Switch active model |
| `/api/evaluation/start` | POST | Start benchmark |
| `/api/evaluation/status` | GET | Evaluation progress |
| `/api/evaluation/tests` | GET | Test cases |
| `/health` | GET | Health check |

---

## Configuration

### Environment Variables

```bash
# Model Configuration
MODEL_NAME=Qwen/Qwen2.5-Coder-3B-Instruct  # Default model
FALLBACK_MODEL=Qwen/Qwen2.5-0.5B-Instruct  # Fallback if primary fails
MODEL_COMPRESSION=4bit                      # Quantization (4bit/8bit)

# Database
DATABASE_PATH=./data/sales.db
CSV_PATH=../data.csv

# Features
USE_AIRLLM=true     # Enable AirLLM for large models
LOG_LEVEL=INFO
```

### Using a Different Model

```bash
# Edit backend/.env
MODEL_NAME=Snowflake/Arctic-Text2SQL-R1-7B

# Or set via environment
export MODEL_NAME=defog/sqlcoder-7b-2
docker compose up
```

---

## Development

### Local Development (without Docker)

```bash
# Backend
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Running Evaluations

```bash
# Via API
curl -X POST "http://localhost:8000/api/evaluation/start?max_tests=10"

# Check status
curl http://localhost:8000/api/evaluation/status

# Or via CLI
cd backend
python run_evaluation.py --model qwen-3b --tests 20
```

### Adding Custom Tests

Via the UI (Evaluation Panel → Test Suite → Add Custom Test) or API:

```bash
curl -X POST http://localhost:8000/api/evaluation/tests \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the average price per product?",
    "expected_sql_patterns": ["SELECT", "AVG", "unitary_price"],
    "category": "aggregation",
    "difficulty": "easy"
  }'
```

---

## Project Structure

```
.
├── docker-compose.yml          # Orchestration
├── README.md                   # This file
├── data.csv                    # Sales dataset (24K rows)
│
├── backend/                    # FastAPI + LLM
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py             # Application entry
│       ├── config.py           # Settings
│       ├── database/           # SQLite operations
│       │   ├── loader.py       # CSV → SQLite
│       │   ├── executor.py     # SQL execution
│       │   ├── schema.py       # Schema introspection
│       │   └── chat_history.py # Persistent chat storage
│       ├── llm/                # Model integration
│       │   ├── client.py       # Transformers/AirLLM
│       │   ├── prompts.py      # Prompt templates
│       │   └── parser.py       # SQL extraction
│       ├── api/                # REST endpoints
│       │   ├── routes.py       # All endpoints
│       │   └── models.py       # Pydantic schemas
│       ├── models/             # Model management
│       │   └── manager.py      # Download/activate models
│       ├── evaluation/         # Benchmarking
│       │   ├── real_evaluator.py   # Test runner
│       │   ├── test_cases.json     # Built-in tests
│       │   └── custom_tests.py     # User tests
│       └── utils/              # Helpers
│           ├── query_analyzer.py   # Complexity detection
│           ├── query_router.py     # Route queries
│           └── sql_validator.py    # Safety checks
│
└── frontend/                   # Next.js 15
    ├── Dockerfile
    ├── package.json
    └── app/
        └── page.tsx            # Full-featured UI
```

---

## Key Architectural Decisions

### 1. Multi-Model Architecture
Instead of a fixed model, we support runtime model switching:
- **Fast models** (0.5B-3B) for development and quick queries
- **Accurate models** (7B) for production and complex queries
- Hot-swap via API without restart

### 2. Quality Mitigation Pipeline
```
User Query
    │
    ▼
┌─────────────────┐     ┌─────────────────┐
│  Query Router   │────▶│ Generate SQL    │
│  (DB vs Chat)   │     │  with retries   │
└─────────────────┘     └────────┬────────┘
                                 │
                        ┌────────▼────────┐
                        │ Validate SQL    │
                        │ (Safety + Schema)│
                        └────────┬────────┘
                                 │
                        ┌────────▼────────┐
                        │ Execute + Retry │
                        │ (Error feedback)│
                        └────────┬────────┘
                                 │
                        ┌────────▼────────┐
                        │ Smart Response  │
                        │ (Rule + LLM)    │
                        └─────────────────┘
```

### 3. Evaluation-Driven Development
Built-in benchmarking allows:
- Compare models objectively
- Track accuracy across versions
- Custom tests for domain-specific queries

### 4. Embedded vs External LLM

| Approach | Pros | Cons |
|----------|------|------|
| **Ollama** | Easy model mgmt | Extra container, latency |
| **Embedded (chosen)** | Single container, fast | Larger image |
| **External API** | Scalable | Requires network |

We chose **embedded** for simplicity and KISS compliance.

---

## Security

- **SQL Injection Prevention**: Blocklist dangerous keywords, SELECT-only
- **No External APIs**: All inference runs locally
- **Read-Only DB**: Queries cannot modify data
- **Input Validation**: Query length limits, character filtering

---

## Scaling Architecture

This section explains how to scale the application for **more data**, **more tables**, and **high traffic** scenarios.

### Current Architecture (Single-Node)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Current Setup (24K rows, 1 table)                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   User → Next.js (3000) → FastAPI (8000) → SQLite + LLM (in-process)       │
│                                                                             │
│   Throughput: ~10 queries/second                                            │
│   Latency: 2-8 seconds per query (model inference)                          │
│   Memory: 4-16GB depending on model                                         │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### Scaling for More Rows (Millions of Records)

| Strategy | When to Use | Implementation |
|----------|-------------|----------------|
| **Index Optimization** | 100K-1M rows | Add indexes on frequently queried columns |
| **PostgreSQL Migration** | 1M+ rows | Replace SQLite with PostgreSQL for better concurrency |
| **Read Replicas** | High read load | Add read replicas for SELECT queries |
| **Partitioning** | 10M+ rows | Partition tables by date/region |

**Example: PostgreSQL Migration**
```yaml
# docker-compose.yml
services:
  database:
    image: postgres:16
    volumes:
      - pgdata:/var/lib/postgresql/data
    environment:
      POSTGRES_DB: sales
      POSTGRES_USER: app
      POSTGRES_PASSWORD: ${DB_PASSWORD}
```

---

### Scaling for More Tables (100+ Tables)

**Problem**: With 100+ tables, the entire schema won't fit in the LLM's context window.

**Solution: Semantic Table Routing**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        Multi-Table Architecture                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   User Query: "What are our top customers by lifetime value?"               │
│         │                                                                   │
│         ▼                                                                   │
│   ┌───────────────────┐                                                     │
│   │ Table Selector    │  ← Embeddings of table descriptions                 │
│   │ (Vector Search)   │    "customers", "orders", "products"...             │
│   └─────────┬─────────┘                                                     │
│             │ Returns: [customers, orders]                                  │
│             ▼                                                               │
│   ┌───────────────────┐                                                     │
│   │ Schema Injector   │  ← Only injects relevant schemas                    │
│   │ (2-3 tables max)  │    into the LLM prompt                              │
│   └─────────┬─────────┘                                                     │
│             │                                                               │
│             ▼                                                               │
│   ┌───────────────────┐                                                     │
│   │ Text-to-SQL LLM   │  ← Generates SQL with JOINs                         │
│   └─────────┬─────────┘                                                     │
│             │                                                               │
│             ▼                                                               │
│   SELECT c.name, SUM(o.total) FROM customers c                              │
│   JOIN orders o ON c.id = o.customer_id                                     │
│   GROUP BY c.id ORDER BY 2 DESC LIMIT 10                                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Implementation Steps:**
1. Store table descriptions as embeddings (e.g., using `sentence-transformers`)
2. On query, find top-3 relevant tables via cosine similarity
3. Inject only those schemas into the prompt
4. Use few-shot examples for multi-table JOINs

---

### Scaling for High Traffic (1000+ req/s)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        High-Traffic Architecture                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌─────────┐     ┌─────────────┐     ┌─────────────────────────────────┐   │
│   │  Users  │────▶│   NGINX     │────▶│   API Gateway (Kong/Traefik)    │   │
│   │         │     │   (TLS)     │     │   Rate Limiting, Auth           │   │
│   └─────────┘     └─────────────┘     └──────────────┬──────────────────┘   │
│                                                      │                      │
│                                          ┌───────────┴───────────┐          │
│                                          ▼                       ▼          │
│                                   ┌────────────┐          ┌────────────┐    │
│                                   │ Frontend   │          │ Frontend   │    │
│                                   │ Pod 1      │          │ Pod N      │    │
│                                   └────────────┘          └────────────┘    │
│                                          │                       │          │
│                                          └───────────┬───────────┘          │
│                                                      ▼                      │
│                                   ┌─────────────────────────────────┐       │
│                                   │        Redis Cache              │       │
│                                   │   (Query → SQL memoization)     │       │
│                                   └──────────────┬──────────────────┘       │
│                                                  │ Cache Miss               │
│                                          ┌───────┴───────┐                  │
│                                          ▼               ▼                  │
│                                   ┌────────────┐  ┌────────────┐            │
│                                   │ Backend    │  │ Backend    │            │
│                                   │ Pod 1      │  │ Pod N      │            │
│                                   │ (LLM)      │  │ (LLM)      │            │
│                                   └─────┬──────┘  └─────┬──────┘            │
│                                         │               │                   │
│                                         └───────┬───────┘                   │
│                                                 ▼                           │
│                                   ┌─────────────────────────────────┐       │
│                                   │    PostgreSQL (Primary + Read) │       │
│                                   └─────────────────────────────────┘       │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Key Scaling Strategies:**

| Strategy | Benefit | Implementation |
|----------|---------|----------------|
| **Query Caching (Redis)** | 10x throughput | Cache SQL for identical questions |
| **Horizontal Scaling** | Linear scalability | Run multiple backend pods |
| **Model Serving (vLLM/TGI)** | GPU efficiency | Batch inference, KV-cache |
| **Async Queue (Celery/RQ)** | Handle bursts | Queue long-running queries |
| **CDN for Frontend** | Reduce latency | Serve static assets globally |

**Example: Kubernetes Deployment**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sql-query-backend
spec:
  replicas: 3
  template:
    spec:
      containers:
      - name: backend
        image: sql-query-backend:latest
        resources:
          limits:
            memory: "16Gi"
            nvidia.com/gpu: "1"  # For GPU inference
```

---

### Scaling the LLM Layer

| Approach | Throughput | Latency | Cost |
|----------|-----------|---------|------|
| **Current (Transformers)** | 1 req/s | 2-8s | Low |
| **vLLM** | 10+ req/s | 200-500ms | Medium |
| **TensorRT-LLM** | 50+ req/s | 100-200ms | High |
| **External API (OpenAI)** | 100+ req/s | 500ms | Variable |

**Recommendation for Production:**
1. Deploy model with **vLLM** for batched inference
2. Use **Redis** to cache frequent queries (80% hit rate typical)
3. Fall back to smaller model during traffic spikes

---

### Summary: Scaling Roadmap

| Stage | Data Size | Traffic | Architecture |
|-------|-----------|---------|--------------|
| **MVP** (current) | 24K rows | 10 req/s | Single container |
| **Growth** | 1M rows | 100 req/s | PostgreSQL + Redis cache |
| **Scale** | 10M rows | 1K req/s | K8s + vLLM + Read replicas |
| **Enterprise** | 100M+ rows | 10K req/s | Sharded DB + ML routing + CDN |

---

## Troubleshooting

### Model download is slow
First run downloads ~6GB. Use `MODEL_NAME=Qwen/Qwen2.5-0.5B-Instruct` for faster testing.

### Out of memory
Use smaller model or enable `USE_AIRLLM=true` for layer sharding.

### SQL generation fails
System retries 3x with error feedback. Check logs: `docker compose logs backend`

### Frontend not connecting
Ensure backend is healthy: `curl http://localhost:8000/health`

### Model switching is slow
Large models (7B+) take ~20-30 seconds to load. Progress shown in UI.

---

## License

MIT

---

## Acknowledgments

- [Snowflake Arctic-Text2SQL](https://huggingface.co/Snowflake/Arctic-Text2SQL-R1-7B) - Best SQL model
- [HuggingFace Transformers](https://huggingface.co/transformers/)
- [Defog SQLCoder](https://github.com/defog-ai/sqlcoder)
- [AirLLM](https://github.com/lyogavin/airllm)
- [BMAD Methodology](https://github.com/bmad-code-org/BMAD-METHOD)
