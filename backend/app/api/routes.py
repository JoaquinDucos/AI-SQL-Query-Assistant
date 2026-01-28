"""
API Routes for the SQL Query Application.
Implements robust error handling, validation, and retry logic.
"""

import time
import asyncio
import logging
from fastapi import APIRouter, HTTPException, Request

from app.api.models import (
    QueryRequest, QueryResponse,
    SchemaResponse, HealthResponse, ModelInfoResponse
)
from app.database.schema import get_schema, get_schema_as_sql, get_sample_data_as_table
from app.database.executor import execute_sql, SQLExecutionError, SQLValidationError
from app.llm.prompts import build_text_to_sql_prompt, build_result_to_nl_prompt, format_results_for_prompt, generate_smart_response
from app.llm.parser import extract_sql, fix_common_sql_issues, SQLParseError
from app.utils.query_analyzer import analyze_query_complexity, QueryComplexity, should_use_llm_for_response, truncate_for_context
from app.utils.sql_validator import validate_sql as validate_sql_safety, validate_schema_references, fix_common_errors, generate_error_feedback
from app.utils.query_router import route_query, QueryIntent, RouterResult
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

# Query timeout in seconds
QUERY_TIMEOUT = 60

# In-memory query history (use Redis in production)
QUERY_HISTORY: list = []
MAX_HISTORY = 100


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH & INFO ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request):
    """
    Health check endpoint.
    Verifies database and model are operational.
    """
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    # Check database
    db_status = "healthy"
    try:
        schema = get_schema()
        if not schema.get("tables"):
            db_status = "unhealthy"
    except Exception as e:
        db_status = f"error: {str(e)}"
    
    # Check model
    model_status = "healthy" if llm_client and llm_client.is_initialized else "unavailable"
    model_info = llm_client.get_model_info() if llm_client else None
    
    return HealthResponse(
        status="healthy" if db_status == "healthy" and model_status == "healthy" else "degraded",
        database=db_status,
        model=model_status,
        model_info=model_info
    )


@router.get("/api/model", response_model=ModelInfoResponse)
async def get_model_info(request: Request):
    """Get information about the loaded model."""
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    if not llm_client:
        return ModelInfoResponse(
            model_name=None,
            compression=None,
            initialized=False,
            device="unknown",
            cuda_available=False
        )
    
    info = llm_client.get_model_info()
    return ModelInfoResponse(**info)


# ═══════════════════════════════════════════════════════════════════════════════
# SCHEMA ENDPOINT
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/schema", response_model=SchemaResponse)
async def get_database_schema():
    """
    Get database schema information.
    Useful for understanding the data structure.
    """
    schema = get_schema()
    return SchemaResponse(tables=schema.get("tables", []))


# ═══════════════════════════════════════════════════════════════════════════════
# DATA OVERVIEW ENDPOINT (Smart feature: show key stats on startup)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/overview")
async def get_data_overview():
    """
    Get a smart overview of the database.
    Shows key statistics that help users understand the data.
    """
    overview = {}
    
    try:
        # Total transactions
        result = execute_sql("SELECT COUNT(*) as total FROM sales")
        overview["total_transactions"] = result[0]["total"]
        
        # Date range
        result = execute_sql("SELECT MIN(date) as start_date, MAX(date) as end_date FROM sales")
        overview["date_range"] = {"start": result[0]["start_date"], "end": result[0]["end_date"]}
        
        # Total revenue (data is in full currency units, not cents)
        result = execute_sql("SELECT SUM(total) as revenue FROM sales")
        overview["total_revenue_raw"] = result[0]["revenue"]
        overview["total_revenue"] = f"${result[0]['revenue']:,.2f}"
        
        # Unique products
        result = execute_sql("SELECT COUNT(DISTINCT product_name) as count FROM sales")
        overview["unique_products"] = result[0]["count"]
        
        # Unique waiters
        result = execute_sql("SELECT COUNT(DISTINCT waiter) as count FROM sales")
        overview["unique_waiters"] = result[0]["count"]
        
        # Top product
        result = execute_sql("""
            SELECT product_name, SUM(quantity) as total 
            FROM sales GROUP BY product_name 
            ORDER BY total DESC LIMIT 1
        """)
        overview["top_product"] = {"name": result[0]["product_name"], "quantity": result[0]["total"]}
        
        # Busiest day
        result = execute_sql("""
            SELECT week_day, COUNT(*) as transactions 
            FROM sales GROUP BY week_day 
            ORDER BY transactions DESC LIMIT 1
        """)
        overview["busiest_day"] = {"day": result[0]["week_day"], "transactions": result[0]["transactions"]}
        
    except Exception as e:
        logger.error(f"Error getting overview: {e}")
        overview["error"] = str(e)
    
    return overview


@router.get("/api/suggestions")
async def get_query_suggestions():
    """
    Get smart query suggestions based on the data.
    Helps users discover insights they didn't know to ask for.
    """
    suggestions = [
        {
            "category": "Top Performers",
            "queries": [
                "What is the most bought product?",
                "Which waiter has the highest sales?",
                "What are the top 5 products by revenue?",
            ]
        },
        {
            "category": "Time Analysis",
            "queries": [
                "Which day of the week has the most sales?",
                "What are the peak hours for sales?",
                "How do Friday sales compare to Monday?",
            ]
        },
        {
            "category": "Product Insights",
            "queries": [
                "What is the average price per product?",
                "Which products are never sold on weekends?",
                "What is the most expensive product sold?",
            ]
        },
        {
            "category": "Business Metrics",
            "queries": [
                "What is the average transaction value?",
                "How many transactions happen per day on average?",
                "What is the total revenue?",
            ]
        }
    ]
    return {"suggestions": suggestions}


# ═══════════════════════════════════════════════════════════════════════════════
# QUERY HISTORY ENDPOINT (Persistent in SQLite!)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/history")
async def get_query_history(limit: int = 20):
    """
    Get recent query history from database.
    Returns FULL message data - no re-querying needed!
    """
    from app.database.chat_history import get_history
    
    try:
        messages = get_history(limit=limit)
        return {
            "history": messages,
            "total": len(messages)
        }
    except Exception as e:
        logger.error(f"Failed to get history: {e}")
        # Fallback to in-memory
        return {
            "history": QUERY_HISTORY[-limit:][::-1],
            "total": len(QUERY_HISTORY)
        }


@router.get("/api/history/{message_id}")
async def get_history_message(message_id: int):
    """
    Get a specific message by ID.
    No re-querying - returns cached results!
    """
    from app.database.chat_history import get_message_by_id
    
    message = get_message_by_id(message_id)
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    return message


@router.delete("/api/history")
async def clear_query_history():
    """Clear query history."""
    from app.database.chat_history import clear_history
    
    global QUERY_HISTORY
    QUERY_HISTORY = []
    clear_history()
    return {"status": "cleared"}


# ═══════════════════════════════════════════════════════════════════════════════
# CONVERSATIONS (CHAT SESSIONS) - one entry per chat, multi-turn support
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/conversations/new")
async def create_new_conversation():
    """Create a new conversation to group multiple turns under one chat."""
    from app.database.chat_history import create_conversation
    conversation_id = create_conversation()
    return {"conversation_id": conversation_id}


@router.get("/api/conversations")
async def list_conversations(limit: int = 20):
    """List conversations (one row per chat) with last message + counts."""
    from app.database.chat_history import list_conversations as list_conversations_db
    conversations = list_conversations_db(limit=limit)
    return {"conversations": conversations, "total": len(conversations)}


@router.get("/api/conversations/{conversation_id}")
async def get_conversation(conversation_id: int):
    """Get all messages for a conversation (chronological)."""
    from app.database.chat_history import get_conversation_messages
    messages = get_conversation_messages(conversation_id=conversation_id)
    return {"conversation_id": conversation_id, "messages": messages, "total": len(messages)}


# ═══════════════════════════════════════════════════════════════════════════════
# EVALUATION & BENCHMARK ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/evaluate")
async def run_evaluation(request: Request, category: str = None, difficulty: str = None, 
                        quick: bool = False, max_tests: int = 5):
    """
    Run FAST model evaluation (optimized for speed).
    
    Args:
        category: Filter tests by category
        difficulty: Filter tests by difficulty
        quick: Run only 3 easy tests
        max_tests: Maximum tests to run (default 5 for speed)
    """
    from app.evaluation.benchmark import FastEvaluator
    
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    if not llm_client or not llm_client.is_initialized:
        raise HTTPException(status_code=503, detail="Model not available")
    
    # Create optimized query function
    schema_sql = get_schema_as_sql()  # Cache once!
    sample_data = get_sample_data_as_table()  # Cache once!
    
    def query_func(question: str):
        prompt = build_text_to_sql_prompt(
            question=question,
            schema=schema_sql,
            sample_data=sample_data
        )
        
        try:
            llm_output = llm_client.generate(prompt, max_new_tokens=settings.max_new_tokens, temperature=0.0)
            sql = extract_sql(llm_output)
            sql = fix_common_sql_issues(sql)
            results = execute_sql(sql)
            return sql, results, None
        except Exception as e:
            return None, None, str(e)
    
    # Run FAST evaluation
    evaluator = FastEvaluator(query_func, model_name=llm_client.active_model or "unknown")
    
    tests_to_run = 3 if quick else max_tests
    result = evaluator.run_fast_eval(
        max_tests=tests_to_run,
        category=category,
        difficulty=difficulty
    )
    
    return {
        "model": result.model_name,
        "total_tests": result.total_tests,
        "passed": result.passed,
        "failed": result.failed,
        "metrics": {
            "accuracy": round(result.accuracy, 3),
            "sql_precision": round(result.sql_precision, 3),
            "avg_time_ms": round(result.avg_time_ms, 0)
        },
        "by_category": result.by_category,
        "by_difficulty": result.by_difficulty,
        "timestamp": result.timestamp
    }


@router.get("/api/benchmarks")
async def get_benchmarks():
    """
    Get all benchmark results for model comparison.
    Perfect for the dashboard!
    """
    from app.evaluation.benchmark import get_model_comparison, load_all_benchmarks
    
    comparison = get_model_comparison()
    all_results = load_all_benchmarks()
    
    return {
        "comparison": comparison,
        "all_results": all_results[-20:],  # Last 20 benchmarks
        "total_benchmarks": len(all_results)
    }


@router.get("/api/test-cases")
async def get_test_cases():
    """
    Get available test cases from JSON file.
    Allows frontend to show available tests.
    """
    from app.evaluation.benchmark import load_test_cases, load_benchmark_models
    
    cases = load_test_cases()
    models = load_benchmark_models()
    
    # Group by category
    by_category = {}
    for case in cases:
        cat = case.get("category", "unknown")
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(case)
    
    return {
        "test_cases": cases,
        "by_category": by_category,
        "total": len(cases),
        "benchmark_models": models
    }


# ═══════════════════════════════════════════════════════════════════════════════
# ASYNC EVALUATION ENDPOINTS (Non-blocking!)
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/evaluate/start")
async def start_async_evaluation(request: Request, max_tests: int = 5):
    """
    Start background evaluation (non-blocking).
    Returns immediately - check /api/evaluate/status for progress.
    """
    from app.evaluation.async_evaluator import AsyncEvaluator, get_eval_status
    from app.evaluation.benchmark import load_test_cases
    
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    if not llm_client or not llm_client.is_initialized:
        raise HTTPException(status_code=503, detail="Model not available")
    
    evaluator = AsyncEvaluator.get_instance()
    
    if evaluator.is_running():
        return {
            "status": "already_running",
            "current_status": get_eval_status().__dict__
        }
    
    # Cache schema for all tests
    schema_sql = get_schema_as_sql()
    sample_data = get_sample_data_as_table()
    
    def query_func(question: str):
        prompt = build_text_to_sql_prompt(
            question=question,
            schema=schema_sql,
            sample_data=sample_data
        )
        
        try:
            llm_output = llm_client.generate(prompt, max_new_tokens=settings.max_new_tokens, temperature=0.0)
            sql = extract_sql(llm_output)
            sql = fix_common_sql_issues(sql)
            results = execute_sql(sql)
            return sql, results, None
        except Exception as e:
            return None, None, str(e)
    
    test_cases = load_test_cases()
    
    evaluator.start_evaluation(
        query_func=query_func,
        model_name=llm_client.active_model or "unknown",
        test_cases=test_cases,
        max_tests=max_tests
    )
    
    return {
        "status": "started",
        "total_tests": min(max_tests, len(test_cases)),
        "model": llm_client.active_model
    }


@router.get("/api/evaluate/status")
async def get_evaluation_status():
    """
    Get current evaluation status.
    Poll this endpoint to track progress.
    """
    from app.evaluation.async_evaluator import get_eval_status
    
    status = get_eval_status()
    return {
        "running": status.running,
        "model_name": status.model_name,
        "progress": f"{status.current_test}/{status.total_tests}" if status.total_tests else "0/0",
        "current_test": status.current_test,
        "total_tests": status.total_tests,
        "started_at": status.started_at,
        "results": status.results,
        "error": status.error
    }


@router.post("/api/evaluate/cancel")
async def cancel_evaluation():
    """Cancel running evaluation."""
    from app.evaluation.async_evaluator import AsyncEvaluator
    
    evaluator = AsyncEvaluator.get_instance()
    evaluator.cancel()
    
    return {"status": "cancelled"}


# ═══════════════════════════════════════════════════════════════════════════════
# MODEL MANAGEMENT ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/models")
async def list_models(request: Request):
    """
    List all available models with their status.
    Shows: name, size, downloaded status, download progress, active model, etc.
    """
    from app.models.manager import model_manager, MODEL_REGISTRY
    from dataclasses import asdict
    
    models = model_manager.get_all_models()
    models_list = [asdict(m) for m in models]
    
    # Find active model info
    active_model = None
    active_model_key = None
    for m in models_list:
        if m.get("is_active"):
            active_model = m
            active_model_key = m.get("model_key")
            break
    
    # If no active model from manager, try to infer from LLM client
    llm_client = getattr(request.app.state, "llm_client", None)
    if not active_model and llm_client and llm_client.active_model:
        active_model_id = llm_client.active_model
        for key, info in MODEL_REGISTRY.items():
            if info["id"] == active_model_id:
                active_model_key = key
                # Find in models list
                for m in models_list:
                    if m.get("model_key") == key:
                        active_model = m
                        m["is_active"] = True
                        break
                break

    return {
        "models": models_list,
        "total": len(models_list),
        "active_model": active_model,
        "active_model_key": active_model_key,
        "active_model_name": llm_client.active_model if llm_client else None
    }


@router.post("/api/models/{model_key}/download")
async def download_model(model_key: str):
    """
    Start downloading a model.
    Returns immediately - poll /api/models/{model_key}/status for progress.
    """
    from app.models.manager import model_manager
    
    success = model_manager.start_download(model_key)
    
    if not success:
        info = model_manager.get_model_info(model_key)
        if info and info.get("downloaded"):
            return {"status": "already_downloaded", "model_key": model_key}
        
        progress = model_manager.get_download_progress(model_key)
        if progress and progress.status == "downloading":
            return {"status": "already_downloading", "model_key": model_key, "progress": progress.progress}
        
        raise HTTPException(status_code=400, detail="Invalid model key or download already in progress")
    
    return {
        "status": "started",
        "model_key": model_key,
        "message": "Download started. Poll /api/models/{model_key}/status for progress."
    }


@router.get("/api/models/{model_key}/status")
async def get_model_status(model_key: str):
    """Get download status of a specific model."""
    from app.models.manager import model_manager
    from dataclasses import asdict
    
    info = model_manager.get_model_info(model_key)
    if not info:
        raise HTTPException(status_code=404, detail="Model not found")
    
    progress = model_manager.get_download_progress(model_key)
    
    return {
        "model_key": model_key,
        "model_id": info["id"],
        "name": info["name"],
        "downloaded": info["downloaded"],
        "download_progress": asdict(progress) if progress else None
    }


@router.post("/api/models/{model_key}/activate")
async def activate_model(request: Request, model_key: str, background_tasks=None):
    """
    Switch to a different model.
    Returns immediately with "loading" status, poll /api/models/loading for progress.
    """
    from app.models.manager import model_manager, MODEL_REGISTRY
    from app.llm.client import LLMClient
    import threading
    
    if model_key not in MODEL_REGISTRY:
        raise HTTPException(status_code=404, detail="Model not found")
    
    model_info = MODEL_REGISTRY[model_key]
    
    # Check if downloaded
    if not model_manager._is_model_downloaded(model_info["id"]):
        raise HTTPException(status_code=400, detail="Model not downloaded. Download it first.")
    
    # Set loading state
    request.app.state.model_loading = {
        "status": "loading",
        "model_key": model_key,
        "model_name": model_info["name"],
        "progress": 0,
        "message": "Initializing model..."
    }
    
    def load_model_async():
        try:
            request.app.state.model_loading["progress"] = 10
            request.app.state.model_loading["message"] = "Loading tokenizer..."
            
            new_client = LLMClient(
                model_name=model_info["id"],
                fallback_model=settings.fallback_model,
                compression=settings.model_compression,
                hf_token=settings.hf_token
            )
            
            request.app.state.model_loading["progress"] = 30
            request.app.state.model_loading["message"] = "Loading model weights..."
            
            new_client.initialize()
            
            request.app.state.model_loading["progress"] = 90
            request.app.state.model_loading["message"] = "Finalizing..."
            
            # Replace the current client
            request.app.state.llm_client = new_client
            model_manager.set_active_model(model_key)
            
            request.app.state.model_loading = {
                "status": "ready",
                "model_key": model_key,
                "model_name": model_info["name"],
                "progress": 100,
                "message": "Model ready!"
            }
            
        except Exception as e:
            request.app.state.model_loading = {
                "status": "error",
                "model_key": model_key,
                "error": str(e),
                "progress": 0,
                "message": f"Failed: {str(e)}"
            }
    
    # Start loading in background
    thread = threading.Thread(target=load_model_async, daemon=True)
    thread.start()
    
    return {
        "status": "loading",
        "model_key": model_key,
        "model_name": model_info["name"],
        "message": "Model loading started. Poll /api/models/loading for progress."
    }


@router.get("/api/models/loading")
async def get_model_loading_status(request: Request):
    """Get current model loading status."""
    loading_state = getattr(request.app.state, 'model_loading', None)
    
    if not loading_state:
        return {"status": "idle"}
    
    return loading_state


# ═══════════════════════════════════════════════════════════════════════════════
# REAL EVALUATION ENDPOINTS (Full test suite with detailed results)
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/evaluation/start")
async def start_real_evaluation(
    request: Request,
    model_key: str = None,
    categories: str = None,
    difficulties: str = None,
    max_tests: int = None
):
    """
    Start a comprehensive evaluation run.
    
    Args:
        model_key: Optional model to use (uses active model if not specified)
        categories: Comma-separated list of categories to test
        difficulties: Comma-separated list of difficulties to test
        max_tests: Maximum number of tests to run
    """
    from app.evaluation.real_evaluator import real_evaluator, load_test_cases
    
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    if not llm_client or not llm_client.is_initialized:
        raise HTTPException(status_code=503, detail="Model not available")
    
    if real_evaluator.is_running():
        return {
            "status": "already_running",
            "current_run": real_evaluator.get_status()
        }
    
    # Parse filters
    cat_list = categories.split(",") if categories else None
    diff_list = difficulties.split(",") if difficulties else None
    
    # Cache schema for all tests
    schema_sql = get_schema_as_sql()
    sample_data = get_sample_data_as_table()
    
    def query_func(question: str):
        prompt = build_text_to_sql_prompt(
            question=question,
            schema=schema_sql,
            sample_data=sample_data
        )
        
        try:
            llm_output = llm_client.generate(prompt, max_new_tokens=settings.max_new_tokens, temperature=0.0)
            sql = extract_sql(llm_output)
            sql = fix_common_sql_issues(sql)
            results = execute_sql(sql)
            return sql, results, None
        except Exception as e:
            return None, None, str(e)
    
    # Determine model key
    active_model_key = model_key or "unknown"
    if not model_key:
        # Try to find key from active model name
        from app.models.manager import MODEL_REGISTRY
        for key, info in MODEL_REGISTRY.items():
            if info["id"] == llm_client.active_model:
                active_model_key = key
                break
    
    try:
        run_id = real_evaluator.start_evaluation(
            query_func=query_func,
            model_name=llm_client.active_model or "unknown",
            model_key=active_model_key,
            categories=cat_list,
            difficulties=diff_list,
            max_tests=max_tests
        )
        
        return {
            "status": "started",
            "run_id": run_id,
            "model": llm_client.active_model,
            "total_tests": real_evaluator.get_current_run().total_tests if real_evaluator.get_current_run() else 0
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/evaluation/status")
async def get_real_evaluation_status():
    """
    Get detailed status of current evaluation.
    Includes individual test results as they complete.
    """
    from app.evaluation.real_evaluator import real_evaluator
    from dataclasses import asdict
    
    status = real_evaluator.get_status()
    
    # Include recent test results
    current_run = real_evaluator.get_current_run()
    if current_run and current_run.test_results:
        status["recent_tests"] = [
            asdict(t) for t in current_run.test_results[-5:]  # Last 5 tests
        ]
    
    return status


@router.post("/api/evaluation/cancel")
async def cancel_real_evaluation():
    """Cancel the current evaluation."""
    from app.evaluation.real_evaluator import real_evaluator
    
    real_evaluator.cancel()
    return {"status": "cancelled"}


@router.get("/api/evaluation/runs")
async def get_evaluation_runs(limit: int = 20):
    """
    Get all past evaluation runs.
    Useful for comparing models and tracking progress.
    """
    from app.evaluation.real_evaluator import load_all_runs
    
    runs = load_all_runs()
    
    # Return summary without full test results
    summaries = []
    for run in runs[-limit:]:
        summary = {k: v for k, v in run.items() if k != "test_results"}
        summary["test_count"] = len(run.get("test_results", []))
        summaries.append(summary)
    
    return {
        "runs": summaries[::-1],  # Most recent first
        "total": len(runs)
    }


@router.get("/api/evaluation/runs/{run_id}")
async def get_evaluation_run(run_id: str):
    """Get full details of a specific evaluation run including all test results."""
    from app.evaluation.real_evaluator import load_all_runs
    
    runs = load_all_runs()
    
    for run in runs:
        if run.get("run_id") == run_id:
            return run
    
    raise HTTPException(status_code=404, detail="Run not found")


@router.get("/api/evaluation/tests")
async def get_available_tests():
    """
    Get all available test cases (built-in + custom).
    Allows UI to show what tests will be run.
    """
    from app.evaluation.real_evaluator import load_test_cases
    from app.evaluation.custom_tests import load_custom_tests
    
    # Load both built-in and custom tests
    builtin_tests = load_test_cases()
    custom_tests = load_custom_tests()
    
    # Combine
    all_tests = builtin_tests + custom_tests
    
    # Group by category and difficulty
    by_category = {}
    by_difficulty = {}
    
    for test in all_tests:
        cat = test.get("category", "unknown")
        diff = test.get("difficulty", "unknown")
        
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(test)
        
        if diff not in by_difficulty:
            by_difficulty[diff] = []
        by_difficulty[diff].append(test)
    
    return {
        "tests": all_tests,
        "builtin_count": len(builtin_tests),
        "custom_count": len(custom_tests),
        "total": len(all_tests),
        "by_category": {k: len(v) for k, v in by_category.items()},
        "by_difficulty": {k: len(v) for k, v in by_difficulty.items()},
        "categories": list(by_category.keys()),
        "difficulties": list(by_difficulty.keys())
    }


@router.post("/api/evaluation/tests")
async def add_custom_test(
    question: str,
    expected_patterns: str,
    expected_row_count: int = None,
    category: str = "custom",
    difficulty: str = "medium",
    description: str = ""
):
    """
    Add a new custom test case.
    
    Args:
        question: The natural language question
        expected_patterns: Comma-separated SQL patterns to match
        expected_row_count: Optional expected number of rows
        category: Test category (default: custom)
        difficulty: easy/medium/hard (default: medium)
        description: Optional description
    """
    from app.evaluation.custom_tests import save_custom_test
    
    patterns = [p.strip() for p in expected_patterns.split(",") if p.strip()]
    
    if not question or not patterns:
        raise HTTPException(status_code=400, detail="Question and patterns are required")
    
    test = save_custom_test(
        question=question,
        expected_sql_patterns=patterns,
        expected_row_count=expected_row_count,
        category=category,
        difficulty=difficulty,
        description=description
    )
    
    return {"status": "created", "test": test}


@router.delete("/api/evaluation/tests/{test_id}")
async def delete_custom_test(test_id: str):
    """Delete a custom test case."""
    from app.evaluation.custom_tests import delete_custom_test
    
    if not test_id.startswith("custom_"):
        raise HTTPException(status_code=400, detail="Can only delete custom tests")
    
    success = delete_custom_test(test_id)
    if not success:
        raise HTTPException(status_code=404, detail="Test not found")
    
    return {"status": "deleted", "test_id": test_id}


@router.get("/api/evaluation/comparison")
async def get_model_comparison():
    """
    Get comparison of all evaluated models.
    Perfect for the benchmark dashboard!
    """
    from app.evaluation.real_evaluator import load_all_runs
    
    runs = load_all_runs()
    
    # Get best result per model
    best_by_model = {}
    for run in runs:
        if run.get("status") != "completed":
            continue
        
        model = run.get("model_key", run.get("model_name", "unknown"))
        accuracy = run.get("accuracy", 0)
        
        if model not in best_by_model or accuracy > best_by_model[model]["accuracy"]:
            best_by_model[model] = {
                "model_key": model,
                "model_name": run.get("model_name", model),
                "accuracy": accuracy,
                "sql_precision": run.get("sql_precision", 0),
                "execution_rate": run.get("execution_rate", 0),
                "avg_time_ms": run.get("avg_time_ms", 0),
                "total_tests": run.get("total_tests", 0),
                "passed": run.get("passed_tests", 0),
                "run_id": run.get("run_id"),
                "timestamp": run.get("completed_at")
            }
    
    # Sort by accuracy
    models = sorted(best_by_model.values(), key=lambda x: x["accuracy"], reverse=True)
    
    return {
        "models": models,
        "best_model": models[0] if models else None,
        "total_models": len(models)
    }


# ═══════════════════════════════════════════════════════════════════════════════
# EXPORT ENDPOINT (Smart feature: download results)
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/export")
async def export_results(request: Request, body: QueryRequest):
    """
    Execute query and return results in CSV format for download.
    """
    from fastapi.responses import StreamingResponse
    import io
    import csv
    
    # First execute the query
    response = await execute_query(request, body)
    
    if not response.success or not response.results:
        raise HTTPException(status_code=400, detail="Query failed or returned no results")
    
    # Convert to CSV
    output = io.StringIO()
    if response.results:
        writer = csv.DictWriter(output, fieldnames=response.results[0].keys())
        writer.writeheader()
        writer.writerows(response.results)
    
    output.seek(0)
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=query_results.csv"}
    )


# ═══════════════════════════════════════════════════════════════════════════════
# QUERY ENDPOINT (Main functionality)
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/query", response_model=QueryResponse)
async def execute_query(request: Request, body: QueryRequest):
    """
    Execute a natural language query with smart routing and robust error handling.
    
    Pipeline:
    0. **ROUTE QUERY** - Check if DB-related or conversational (FAST guardrail)
    1. Analyze query complexity
    2. Build optimized prompt with schema context
    3. Generate SQL with validation and retry logic
    4. Execute with timeout protection
    5. Generate smart natural language response
    """
    start_time = time.time()
    # Conversation threading: group multiple turns under one chat
    from app.database.chat_history import create_conversation
    conversation_id = body.conversation_id or create_conversation()
    
    logger.info(f"Processing query: {body.query}")
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 0: FAST ROUTE - Check if this is a DB query or conversation
    # This is a critical optimization - skip expensive SQL pipeline for chat
    # ─────────────────────────────────────────────────────────────────────────
    router_result = route_query(body.query)
    logger.info(f"Query routed: {router_result.intent.value} (confidence: {router_result.confidence:.2f})")
    
    # Handle non-database queries immediately (no SQL needed!)
    if router_result.intent != QueryIntent.DATABASE:
        execution_time = int((time.time() - start_time) * 1000)

        # Persist user+assistant into the same conversation
        try:
            from app.database.chat_history import save_message
            save_message(role="user", content=body.query, conversation_id=conversation_id)
            save_message(
                role="assistant",
                content=router_result.suggested_response or "",
                natural_response=router_result.suggested_response or "",
                execution_time_ms=execution_time,
                query_type=router_result.intent.value,
                conversation_id=conversation_id,
            )
        except Exception as e:
            logger.warning(f"Failed to save conversational history: {e}")
        
        return QueryResponse(
            success=True,
            sql=None,  # No SQL for conversational queries
            results=[],
            natural_response=router_result.suggested_response or "I'm here to help with sales data queries. Try asking something like 'What is the most bought product?'",
            row_count=0,
            execution_time_ms=execution_time,
            error=None,
            query_type=router_result.intent.value,  # "conversation" or "off_topic"
            conversation_id=conversation_id
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Continue with database query pipeline...
    # ─────────────────────────────────────────────────────────────────────────
    
    llm_client = getattr(request.app.state, 'llm_client', None)
    
    if not llm_client or not llm_client.is_initialized:
        raise HTTPException(
            status_code=503,
            detail="Model is not available. Please wait for initialization or restart the service."
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 0: Analyze query complexity (for future model selection)
    # ─────────────────────────────────────────────────────────────────────────
    complexity, confidence = analyze_query_complexity(body.query)
    logger.info(f"Query complexity: {complexity.value} (confidence: {confidence:.2f})")
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 1: Build prompt with schema context (truncated if needed)
    # ─────────────────────────────────────────────────────────────────────────
    schema_sql = get_schema_as_sql()
    sample_data = get_sample_data_as_table()
    
    # Truncate to fit context window
    sample_data = truncate_for_context(sample_data, max_tokens=500)
    
    prompt = build_text_to_sql_prompt(
        question=body.query,
        schema=schema_sql,
        sample_data=sample_data
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 2: Generate SQL with validation and retry logic
    # ─────────────────────────────────────────────────────────────────────────
    sql = None
    results = []
    last_error = None
    attempts_log = []
    
    for attempt in range(settings.max_retries):
        attempt_start = time.time()
        try:
            logger.info(f"SQL generation attempt {attempt + 1}/{settings.max_retries}")
            
            # Generate SQL
            llm_output = llm_client.generate(
                prompt,
                max_new_tokens=settings.max_new_tokens,
                temperature=0.0  # Deterministic for SQL
            )
            
            logger.debug(f"LLM output: {llm_output[:200]}...")
            
            # Extract SQL from output
            sql = extract_sql(llm_output)
            
            # Apply automatic fixes
            sql = fix_common_sql_issues(sql)
            sql = fix_common_errors(sql)
            
            # Validate SQL safety
            is_safe, safety_error = validate_sql_safety(sql)
            if not is_safe:
                raise SQLValidationError(safety_error)
            
            # Check schema references (warnings only)
            schema_issues = validate_schema_references(sql)
            if schema_issues:
                logger.warning(f"Schema warnings: {schema_issues}")
            
            # Execute with implicit timeout from database
            results = execute_sql(sql)
            
            # Success!
            attempts_log.append({
                "attempt": attempt + 1,
                "status": "success",
                "time_ms": int((time.time() - attempt_start) * 1000)
            })
            break
            
        except SQLParseError as e:
            last_error = f"Could not extract SQL: {str(e)}"
            logger.warning(f"Attempt {attempt + 1} failed: {last_error}")
            attempts_log.append({"attempt": attempt + 1, "status": "parse_error", "error": str(e)})
            
        except SQLValidationError as e:
            last_error = f"SQL validation failed: {str(e)}"
            logger.warning(f"Attempt {attempt + 1} failed: {last_error}")
            attempts_log.append({"attempt": attempt + 1, "status": "validation_error", "error": str(e)})
            
            # Add detailed feedback for retry
            if sql:
                prompt += generate_error_feedback(sql, str(e))
            
        except SQLExecutionError as e:
            last_error = f"SQL execution failed: {str(e)}"
            logger.warning(f"Attempt {attempt + 1} failed: {last_error}")
            attempts_log.append({"attempt": attempt + 1, "status": "execution_error", "error": str(e)})
            
            # Add detailed feedback for retry
            if sql:
                prompt += generate_error_feedback(sql, str(e))
            
        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            logger.error(f"Attempt {attempt + 1} failed: {last_error}")
            attempts_log.append({"attempt": attempt + 1, "status": "unexpected_error", "error": str(e)})
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 3: Check if we got a valid result
    # ─────────────────────────────────────────────────────────────────────────
    if sql is None or (last_error and not results):
        return QueryResponse(
            success=False,
            sql=sql,
            results=[],
            natural_response=None,
            row_count=0,
            execution_time_ms=int((time.time() - start_time) * 1000),
            error=f"Failed after {len(attempts_log)} attempts. Last error: {last_error}"
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 4: Generate natural language response (smart + optional LLM)
    # ─────────────────────────────────────────────────────────────────────────
    natural_response = None
    
    if body.natural_response:
        # Use smart response (fast, deterministic) even for empty results.
        # This keeps responses helpful while staying strictly grounded in executed SQL output.
        natural_response = generate_smart_response(body.query, results or [], sql or "")

        # Only use LLM for complex queries where smart response is insufficient
        use_llm = should_use_llm_for_response(results, body.query)

        if use_llm and complexity == QueryComplexity.COMPLEX and results:
            try:
                result_str = format_results_for_prompt(results[:10])
                result_str = truncate_for_context(result_str, max_tokens=500)

                nl_prompt = build_result_to_nl_prompt(
                    question=body.query,
                    sql=sql,
                    result=result_str
                )

                llm_response = llm_client.generate(
                    nl_prompt,
                    max_new_tokens=100,
                    temperature=0.1
                )

                # Use LLM response only if concise and non-repetitive
                if llm_response and len(llm_response) < 250:
                    # Check for repetition (common with small models)
                    words = llm_response.split()
                    unique_ratio = len(set(words)) / len(words) if words else 0
                    if unique_ratio > 0.4:  # At least 40% unique words
                        natural_response = llm_response.strip()

            except Exception as e:
                logger.warning(f"LLM response failed, using smart response: {e}")
    
    # ─────────────────────────────────────────────────────────────────────────
    # Return response and save to persistent history
    # ─────────────────────────────────────────────────────────────────────────
    execution_time = int((time.time() - start_time) * 1000)
    
    # Save to PERSISTENT database history (grouped by conversation_id)
    try:
        from app.database.chat_history import save_message
        
        # Save user message
        save_message(
            role="user",
            content=body.query,
            conversation_id=conversation_id
        )
        
        # Save assistant response with FULL DATA (no re-querying needed!)
        save_message(
            role="assistant",
            content=natural_response or "Query executed successfully.",
            sql_query=sql,
            results=results,  # Store actual results!
            natural_response=natural_response,
            execution_time_ms=execution_time,
            query_type="database",
            conversation_id=conversation_id
        )
    except Exception as e:
        logger.warning(f"Failed to save to persistent history: {e}")
    
    # Also keep in-memory for quick access
    global QUERY_HISTORY
    QUERY_HISTORY.append({
        "query": body.query,
        "sql": sql,
        "row_count": len(results),
        "time_ms": execution_time,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    })
    if len(QUERY_HISTORY) > MAX_HISTORY:
        QUERY_HISTORY = QUERY_HISTORY[-MAX_HISTORY:]
    
    return QueryResponse(
        success=True,
        sql=sql if body.include_sql else None,
        results=results,
        natural_response=natural_response,
        row_count=len(results),
        execution_time_ms=execution_time,
        error=None,
        query_type="database",
        conversation_id=conversation_id
    )
